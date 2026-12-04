from ._utils import is_image_file


def _handle_selected(ctx) -> bool:
    sels = ctx.pane.selected()
    if not sels:
        return False

    focus_item = ctx.pane.focused
    if any(not s.is_file for s in sels):
        return False

    if focus_item.name not in (s.name for s in sels):
        return False

    def _open(ok: bool) -> None:
        if ok:
            ctx.invoke("open_items_with_os")

    if 3 < len(sels):
        ctx.confirm(f"Open {len(sels)} items with associated app?", on_result=_open)
        return True

    sel_exts = {s.suffix for s in sels}
    if 1 < len(sel_exts):
        ctx.confirm(
            f"Open several type items ({', '.join(sel_exts)}) with associated app?",
            on_result=_open,
        )
        return True

    _open(True)
    return True


def smart_enter(ctx) -> None:
    if not ctx.pane.focused:
        return

    if _handle_selected(ctx):
        return

    focus_path = ctx.pane.focused.path
    ext = focus_path.suffix.lower()
    if focus_path.is_dir() or ext == ".zip":
        ctx.invoke("open_item")
        return

    if ext in [".pdf", ".tbx", ".cmx", ".pptx", ".mp3", ".mp4"] or is_image_file(
        focus_path.name
    ):
        ctx.invoke("open_with_os")
        return

    if ext in [".docx", ".xlsx"]:
        size = ctx.pane.focused.size
        if 1024 * 1024 < size:

            def _open(ok: bool) -> None:
                if ok:
                    ctx.invoke("open_with_os")

            ctx.confirm(
                f"Open large {ext} file ({size}) with associated app?",
                on_result=_open,
            )
            return

        ctx.invoke("view_file")
        return

    if ctx._app._quick_view:
        ctx._app._close_quick_view()
        ctx.invoke("open_item")
        return

    ctx.invoke("quick_view")
