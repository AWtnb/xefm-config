import os
import tomllib
from datetime import datetime
from pathlib import Path

TEMPLATE_TOML_PATH = os.path.expanduser("~/xefm_daily_folder.toml")
"""
toml such as:

```toml
[[daily_folder]]
base = "~"
prefix = "%Y%m%d_"
names = [ "aaa", "bbb", "ccc" ]
```
"""


def create_daily_folder(ctx) -> None:
    template_path = Path(TEMPLATE_TOML_PATH)
    if not template_path.exists():
        ctx.message(f"Daily folder template file not found: '{template_path}'")
        return

    pane = ctx.pane
    current_path = Path(str(pane.path)).resolve()
    templates = tomllib.loads(template_path.read_text(encoding="utf-8")).get(
        "daily_folder", []
    )

    for template in templates:
        if not isinstance(template, dict):
            raise TypeError("Each daily_folder entry must be a table.")

        configured_base = template.get("base")
        prefix = template.get("prefix")
        names = template.get("names")
        if (
            not isinstance(configured_base, str)
            or not isinstance(prefix, str)
            or not isinstance(names, list)
            or not all(isinstance(name, str) for name in names)
        ):
            raise ValueError(
                "Each daily_folder entry needs string base and prefix values "
                "and a list of string names."
            )

        if Path(configured_base).expanduser().resolve() != current_path:
            continue

        if not names:
            ctx.message(f"No folder names configured for '{current_path}'.")
            return

        def _create(selected: int | None) -> None:
            if selected is None:
                return

            name = names[selected]  # noqa: B023
            if not name or name in {".", ".."} or "/" in name or "\\" in name:
                ctx.message(f"Invalid folder name: '{name}'")
                return

            folder_name = f"{datetime.now().strftime(prefix)}{name}"  # noqa: B023
            new_path = current_path / folder_name
            if new_path.exists():
                ctx.message(f"Path already exists: '{new_path}'")
                return

            new_path.mkdir()
            pane.cd(current_path, focus_name=folder_name)

        ctx.choose(title="Create daily folder:", items=names, on_result=_create)
        return

    ctx.message(f"No daily folder configuration matches '{current_path}'.")
