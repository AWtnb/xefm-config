from xefm.dir_scan import is_hidden_path  # ty: ignore[import-not-found]

from ._utils import focus_by_name, fzf_filter, is_nfd


# https://github.com/crftwr/xefm/wiki/Spot-NFD-File-Names
def select_nfd_names(ctx):
    """Select the items whose names are stored decomposed (NFD)."""
    n = ctx.pane.select(is_nfd)
    ctx.message(f"Selected {n} NFD name(s)")


def select_under_cursor(ctx) -> None:
    ctx.pane.select(lambda ent: ent.path == ctx.pane.focused.path)


def _toggle_selection(ctx, predicate) -> None:
    """Toggle the selection of entries matching predicate."""
    selected_paths = {ent.path for ent in ctx.pane.selected()}
    matching_paths = {ent.path for ent in ctx.pane.entries if predicate(ent)}

    paths_to_select = matching_paths - selected_paths
    paths_to_unselect = matching_paths & selected_paths

    ctx.pane.select(lambda ent: ent.path in paths_to_select)
    ctx.pane.unselect(lambda ent: ent.path in paths_to_unselect)


def select_hidden_items(ctx) -> None:
    _toggle_selection(ctx, lambda ent: is_hidden_path(ent.path))


def select_files(ctx) -> None:
    _toggle_selection(ctx, lambda ent: not ent.is_dir)


def select_dirs(ctx) -> None:
    _toggle_selection(ctx, lambda ent: ent.is_dir)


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
