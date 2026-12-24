from xefm.dir_scan import is_hidden_path  # ty: ignore[import-not-found]

from ._utils import focus_by_name, fzf_filter, is_nfd


# https://github.com/crftwr/xefm/wiki/Spot-NFD-File-Names
def select_nfd_names(ctx):
    """Select the items whose names are stored decomposed (NFD)."""
    n = ctx.pane.select(is_nfd)
    ctx.message(f"Selected {n} NFD name(s)")


def select_under_cursor(ctx) -> None:
    ctx.pane.select(lambda ent: ent.path == ctx.pane.focused.path)


def unselect_hidden_items(ctx) -> None:
    ctx.pane.unselect(lambda ent: is_hidden_path(ent.path))


def unselect_files(ctx) -> None:
    ctx.pane.unselect(lambda ent: not ent.is_dir)


def unselect_dirs(ctx) -> None:
    ctx.pane.unselect(lambda ent: ent.is_dir)


def sync_selection_to_other(ctx) -> None:
    """Sync this pane's selection to items with matching names in the other pane."""
    other_selected = ctx.other.selected()
    if not other_selected:
        return

    names = {item.name for item in other_selected}
    ctx.pane.unselect(lambda _: True)
    ctx.pane.select(lambda ent: ent.name in names)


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
