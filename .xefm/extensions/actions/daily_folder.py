from datetime import datetime
from pathlib import Path


def create_daily_folder(ctx) -> None:
    pane = ctx.pane
    current_path = Path(str(pane.path)).resolve()
    rules_path = current_path / ".rules"
    if not rules_path.is_file():
        ctx.message(f"Rules file not found: '{rules_path}'")
        return

    lines = rules_path.read_text(encoding="utf-8").strip().splitlines()
    if not lines:
        ctx.message(f"No folder names configured in '{rules_path}'.")
        return

    prefix = ""
    if lines[0].startswith("prefix="):
        prefix = lines[0].removeprefix("prefix=")

    names = [line.strip() for line in lines[1:] if line.strip()]
    if not names:
        ctx.message(f"No folder names configured in '{rules_path}'.")
        return

    def _create(selected: int | None) -> None:
        if selected is None:
            return

        name = names[selected]
        if not name or name in {".", ".."} or "/" in name or "\\" in name:
            ctx.message(f"Invalid folder name: '{name}'")
            return

        folder_name = f"{datetime.now().strftime(prefix)}{name}"
        new_path = current_path / folder_name
        if new_path.exists():
            ctx.message(f"Path already exists: '{new_path}'")
            return

        new_path.mkdir()
        pane.cd(current_path, focus_name=folder_name)

    ctx.choose(title="Create daily folder:", items=names, on_result=_create)
