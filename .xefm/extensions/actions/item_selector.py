from xefm.dir_scan import is_hidden_path  # ty: ignore[import-not-found]

from ._utils import focus_by_name, fzf_filter, is_nfd


# https://github.com/crftwr/xefm/wiki/Spot-NFD-File-Names
def select_nfd_names(ctx):
    """Select the items whose names are stored decomposed (NFD)."""
    n = ctx.pane.select(is_nfd)
    ctx.message(f"Selected {n} NFD name(s)")


def select_under_cursor(ctx) -> None:
    ctx.pane.select(lambda ent: ent.path == ctx.pane.focused.path)


def smart_select_all(ctx) -> None:
    entries = ctx.pane.entries
    if not entries:
        return

    selected = ctx.pane.selected()
    selected_paths = [ent.path for ent in selected]
    focused_is_dir = ctx.pane.focused.is_dir
    focused_entries = [ent for ent in entries if ent.is_dir == focused_is_dir]
    focused_non_hidden = [
        ent for ent in focused_entries if not is_hidden_path(ent.path)
    ]

    if focused_non_hidden and not all(
        ent.path in selected_paths for ent in focused_non_hidden
    ):
        ctx.pane.select(
            lambda ent: ent.is_dir == focused_is_dir and not is_hidden_path(ent.path)
        )
        return

    if not all(ent.path in selected_paths for ent in focused_entries):
        ctx.pane.select(lambda ent: ent.is_dir == focused_is_dir)
        return

    if len(selected) != len(entries):
        ctx.invoke("select_all")


def select_by_extension(ctx) -> None:

    target = ctx.pane.selected() or ctx.pane.entries
    if not target:
        return

    exts = {item.suffix for item in target if item.suffix}
    if not exts:
        return

    focused = ctx.pane.focused.suffix
    exts = sorted(exts, key=lambda e: (e != focused, e))

    has_selections = 0 < len(ctx.pane.selected())

    def _select(i: int | None) -> None:
        if i is not None:
            if has_selections:
                ctx.pane.unselect(lambda ent: ent.suffix == exts[i])
            else:
                ctx.pane.select(lambda ent: ent.suffix == exts[i])

    title_prefix = "Select by" if not has_selections else "Unselect by"
    ctx.choose(title=f"{title_prefix} Extensions", items=exts, on_result=_select)


def fuzzy_selector(ctx) -> None:
    names = [e.name for e in ctx.pane.entries]
    selected = fzf_filter(ctx, names, multi=True)
    if 0 < len(selected):
        focus_by_name(ctx, selected[0])
        selected = set(selected)
        ctx.pane.select(lambda ent: ent.name in selected)
