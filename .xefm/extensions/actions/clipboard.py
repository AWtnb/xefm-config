from datetime import datetime
from enum import StrEnum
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


class CopyMode(StrEnum):
    PATH = "Path"
    NAME = "Name"
    TEXT_CONTENT = "Text content (utf-8)"
    BASENAME = "Basename"
    RELATIVE_PATH = "Relative path"
    CODEBLOCK = "Codeblock (utf-8)"
    TREE = "Tree"
    ENTRY = "Entry"


def smart_copy(ctx) -> None:
    target = get_selected_or_focused(ctx)

    options = [CopyMode.PATH, CopyMode.NAME]

    if len(target) == 1 and not target[0].is_dir:
        options.append(CopyMode.TEXT_CONTENT)

    if not all(e.is_dir for e in target):
        options.append(CopyMode.BASENAME)

    git_root = get_git_root(ctx.pane.path)
    if str(git_root) != ctx.pane.path:
        options.append(CopyMode.RELATIVE_PATH)

    if all(not e.is_dir for e in target):
        options.append(CopyMode.CODEBLOCK)

    options.append(CopyMode.TREE)
    options.append(CopyMode.ENTRY)

    def _copy(i: int | None) -> None:
        if i is None:
            return

        sel = options[i]
        if sel == CopyMode.PATH:
            ctx.copy_text("\n".join(str(e.path) for e in target))
            return

        if sel == CopyMode.NAME:
            ctx.copy_text("\n".join(e.name for e in target))
            return

        if sel == CopyMode.TEXT_CONTENT:
            ctx.copy_text(Path(target[0].path).read_text(encoding="utf-8"))
            return

        if sel == CopyMode.BASENAME:
            ctx.copy_text("\n".join(e.path.stem for e in target))
            return

        if sel == CopyMode.RELATIVE_PATH:
            ctx.copy_text(
                "\n".join(str(e.path.relative_to(git_root).as_posix()) for e in target)
            )
            return

        if sel == CopyMode.CODEBLOCK:
            ctx.copy_text(
                "\n".join(
                    _as_codeblock(git_root, e.path) for e in target if not e.is_dir
                )
            )
            return

        if sel == CopyMode.TREE:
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
