import os
from datetime import datetime
from pathlib import Path

from PIL import (  # ty: ignore[import-not-found]
    Image,
    ImageGrab,
)

from ._utils import get_git_root, get_selected_or_focused
from .tree import tree_info_of


def _as_codeblock(root: Path, path: Path) -> str:
    content = path.read_text(encoding="utf-8")
    border = "```"
    return f"\n\n{border}{path.relative_to(root)}\n{content}\n{border}\n\n"


def smart_copy(ctx) -> None:
    target = get_selected_or_focused(ctx)

    options = ["Path", "Name"]

    if not all(e.is_dir for e in target):
        options.append("Basename")

    git_root = get_git_root(ctx.pane.path)
    if str(git_root) != ctx.pane.path:
        options.append("Relative path")

    if all(not e.is_dir for e in target):
        options.append("Codeblock")

    options.append("Tree")
    options.append("Entry")

    def _copy(i: int | None) -> None:
        if i is None:
            return

        sel = options[i]
        if sel == "Path":
            ctx.copy_text("\n".join(str(e.path) for e in target))
            return

        if sel == "Name":
            ctx.copy_text("\n".join(e.name for e in target))
            return

        if sel == "Basename":
            ctx.copy_text("\n".join(e.path.stem for e in target))
            return

        if sel == "Relative path":
            ctx.copy_text(
                "\n".join(str(e.path.relative_to(git_root).as_posix()) for e in target)
            )
            return

        if sel == "Codeblock":
            ctx.copy_text(
                "\n".join(
                    _as_codeblock(git_root, e.path) for e in target if not e.is_dir
                )
            )
            return

        if sel == "Tree":
            rel_paths = tree_info_of(ctx, git_root)
            ctx.copy_text("\n".join(rel_paths))
            return

        ctx.invoke("clipboard_copy")

    ctx.choose(title="Copy:", items=options, on_result=_copy)


def _save_image(ctx, img: Image.Image) -> None:
    pane = ctx.pane
    base = pane.path
    save_name = datetime.now().strftime("%Y%m%d-%H%M%S") + ".png"
    save_path = Path(base) / save_name
    img.save(save_path)
    ctx.pane.cd(base, focus_name=save_name)


def save_image_on_clipboard(ctx) -> None:
    """Save an image from the clipboard to the current directory."""
    img = ImageGrab.grabclipboard()
    if not isinstance(img, Image.Image):
        ctx.message("No image data on clipboard")
        return

    _save_image(ctx, img)


def _clipboard_path(text: str, base: Path) -> Path | None:
    value = text.strip()
    if not value or len(value.splitlines()) != 1:
        return None

    if 1 < len(value) and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1]

    value = os.path.expandvars(os.path.expanduser(value))
    path = Path(value)
    if not path.is_absolute():
        path = base / path
    if not path.exists():
        return None
    return path


def smart_paste(ctx) -> None:
    """Paste files, navigate to a clipboard path, or save a clipboard image."""
    clipboard = ImageGrab.grabclipboard()

    if isinstance(clipboard, Image.Image):
        _save_image(ctx, clipboard)
        return

    if isinstance(clipboard, (list, tuple)):
        ctx.invoke("clipboard_paste")
        return

    if isinstance(clipboard, str):
        path = _clipboard_path(clipboard, Path(ctx.pane.path))
        if path is not None:
            if path.is_dir():
                ctx.pane.cd(path)
                return

            ctx.pane.cd(path.parent, focus_name=path.name)
            return

    ctx.invoke("clipboard_paste")
