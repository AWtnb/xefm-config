import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

from ._utils import get_git_root


def _is_skippable(dir_name: str) -> bool:
    return dir_name in {
        "node_modules",
        ".git",
        ".venv",
        ".cache",
        ".ruff_cache",
    } or dir_name.startswith("__")


def traverse_file(root: str | Path) -> Iterator[str]:
    for dir_path, dir_names, file_names in os.walk(root):
        dir_names[:] = [d for d in dir_names if not _is_skippable(d)]
        for f in file_names:
            yield os.path.join(dir_path, f)


def tree_info_of(ctx, root) -> list[str]:
    lines = [p for p in traverse_file(root)]
    selected = {str(ent.path) for ent in ctx.pane.selected()}
    if selected:
        lines = [l for l in lines if any(l.startswith(s) for s in selected)]
    return [str(Path(l).relative_to(root).as_posix()) for l in lines]


TREE_FILE_SUFFIX = ".tree.txt"


def write_dir_tree(ctx) -> None:
    root = get_git_root(str(ctx.pane.path))
    rel_paths = tree_info_of(ctx, root)
    out_name = f"{Path(root).stem}{TREE_FILE_SUFFIX}"
    out_path = Path(ctx.other.path) / out_name
    out_path.write_text("\n".join(rel_paths), encoding="utf-8")
    ctx.other.cd(ctx.other.path, out_name)


def _write_context(ctx, root: Path, rel_paths: list[str]) -> str | None:
    root_path = Path(root).resolve()
    targets = []
    for rel in rel_paths:
        candidate = Path(rel)
        if candidate.is_absolute():
            ctx.message(f"Skipping absolute path in tree: {rel}")
            continue

        path = (root_path / candidate).resolve()
        try:
            path.relative_to(root_path)
        except ValueError:
            ctx.message(f"Skipping path outside summary root: {rel}")
            continue

        if path.is_file():
            targets.append((rel, path))

    if not targets:
        return None

    _, root_name = os.path.split(root_path)
    if not root_name:
        root_name = root_path.anchor
    border = "````"  # for nested codeblock

    lines: list[str] = [f"# CONTEXT of `{root_name}` dir\n"]
    lines.append("## DIRECTORY TREE (excerpt)\n")
    lines.append(border)
    lines.extend([str(Path(root_name, p).as_posix()) for p in rel_paths])
    lines.append(f"{border}\n")
    lines.append("## FILE CONTENTS\n")

    for rel, path in targets:
        try:
            content = (
                "(env file)"
                if ".env" in path.name
                else path.read_text(encoding="utf-8")
            )
        except (OSError, UnicodeError) as exc:
            ctx.message(f"Could not read {rel}: {exc}")
            continue

        lines.append(f"### `{rel}`:\n")
        lines.append(f"{border}")
        lines.append(content)
        lines.append(f"{border}\n")

    out_name = f"{root_name}.context.md"
    out_path = Path(ctx.other.path) / out_name
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_name


def _create_items(ctx, root: Path, rel_paths: list[str]) -> list[str]:
    """Create files and directories described by relative path lines."""
    root_path = root.resolve()
    created: list[str] = []

    for raw_rel in rel_paths:
        rel = raw_rel.strip().replace("\\", "/")
        if not rel:
            continue

        candidate = Path(rel)
        if candidate.is_absolute():
            ctx.message(f"Skipping absolute path: {rel}")
            continue

        path = (root_path / candidate).resolve()
        try:
            path.relative_to(root_path)
        except ValueError:
            ctx.message(f"Skipping path outside active pane: {rel}")
            continue

        try:
            if candidate.suffix:
                if path.exists() and path.is_dir():
                    ctx.message(f"Cannot create file where directory exists: {rel}")
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.exists():
                    path.touch()
                    created.append(rel)
                continue

            if path.exists() and path.is_file():
                ctx.message(f"Cannot create directory where file exists: {rel}")
                continue
            path.mkdir(parents=True, exist_ok=True)
            if rel not in created:
                created.append(rel)
        except OSError as exc:
            ctx.message(f"Could not create {rel}: {exc}")

    return created


def create_items(ctx, editor: str | list[str]) -> None:
    """Create files and directories by editing one path per line."""
    root = Path(ctx.pane.path)
    temp_dir = tempfile.TemporaryDirectory(prefix="xefm-create-items-")
    src_path = Path(temp_dir.name) / "create-items.txt"
    src_path.write_text("", encoding="utf-8")
    command = [editor] if isinstance(editor, str) else editor

    def _on_editor_done(c, code: int | None) -> None:
        try:
            if code not in (None, 0):
                c.message(f"Editor exited with code {code}; item creation cancelled.")
                return

            try:
                rel_paths = src_path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeError) as exc:
                c.message(f"Could not read item list: {exc}")
                return

            created = _create_items(c, root, rel_paths)
            if created:
                c.message(f"Created {len(created)} item(s).")
                c.invoke("reread")
        finally:
            temp_dir.cleanup()

    try:
        ctx.start_terminal_session(
            [*command, str(src_path)],
            cwd=str(root),
            on_done=_on_editor_done,
        )
    except Exception:
        temp_dir.cleanup()
        raise


def _summarize(ctx, editor: str | list[str]) -> None:
    root = get_git_root(str(ctx.pane.path))
    rel_paths = tree_info_of(ctx, root)
    temp_dir = tempfile.TemporaryDirectory(prefix="xefm-summarize-")
    tree_path = Path(temp_dir.name) / f"{root.name}.tree.txt"
    tree_path.write_text("\n".join(rel_paths), encoding="utf-8")
    command = [editor] if isinstance(editor, str) else editor

    def _on_editor_done(c, code: int | None) -> None:
        try:
            if code not in (None, 0):
                c.message(f"Editor exited with code {code}; summary cancelled.")
                return

            try:
                edited_paths = tree_path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeError) as error:
                c.message(f"Could not read edited tree: {error}")
                return

            out_name = _write_context(c, root, edited_paths)
            if out_name is None:
                c.message("No files to summarize.")
                return
            c.other.cd(c.other.path, out_name)
        finally:
            temp_dir.cleanup()

    try:
        ctx.start_terminal_session(
            [*command, str(tree_path)],
            cwd=str(root),
            on_done=_on_editor_done,
        )
    except Exception:
        temp_dir.cleanup()
        raise


def _summarize_from_src(ctx, src_path: Path) -> None:
    rel_paths = src_path.read_text(encoding="utf-8").splitlines()
    root = get_git_root(str(ctx.other.path))
    out_name = _write_context(ctx, root, rel_paths)
    if out_name is None:
        ctx.message("No files to summarize.")
        return

    ctx.other.cd(ctx.other.path, out_name)


def summarize(ctx, editor: str | list[str]) -> None:
    sels = ctx.pane.selected()
    if not sels:
        ctx.message("Select at least 1 file.")
        return

    if len(sels) == 1:
        p = Path(sels[0].path)
        if p.name.endswith(TREE_FILE_SUFFIX) and p.is_file():
            _summarize_from_src(ctx, p)
            return
    _summarize(ctx, editor)
