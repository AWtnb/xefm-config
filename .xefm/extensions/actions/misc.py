import base64
import configparser
import json
import os
import shutil
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from ._utils import get_selected_or_focused, is_network_path
from .item_selector import select_under_cursor


def _create_path(ctx, *, is_directory: bool, default: str = "") -> None:
    pane = ctx.pane
    pane_path = str(pane.path)
    item_type = "directory" if is_directory else "file"
    base = Path(pane_path).resolve()

    def _create(name: str) -> None:
        name = name.strip()
        if not name:
            ctx.message(f"Enter a {item_type} name.")
            return

        relative_path = Path(name)
        if relative_path.is_absolute() or relative_path.root or relative_path.drive:
            ctx.message("Enter a path relative to the active directory.")
            return

        try:
            target = (base / relative_path).resolve()
            relative_path = target.relative_to(base)
        except (OSError, ValueError):
            ctx.message("Enter a path inside the active directory.")
            return

        if target.exists():
            ctx.message(f"Path already exists: '{relative_path}'")
            return

        try:
            if is_directory:
                target.mkdir(parents=True, exist_ok=False)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch(exist_ok=False)
        except OSError as error:
            ctx.message(f"Could not create {item_type}: {error}")
            return

        pane.cd(base, focus_name=relative_path.parts[0])
        ctx.message(f"Created '{relative_path}'")

    ctx.input(f"{item_type.title()} name", default=default, on_accept=_create)


def create_directory(ctx) -> None:
    """Create a directory and any missing parent directories."""
    today = datetime.now().strftime("%Y%m%d")
    _create_path(ctx, is_directory=True, default=today)


def create_file(ctx) -> None:
    """Create a file and any missing parent directories."""
    _create_path(ctx, is_directory=False)


def move_files_to(ctx) -> None:
    pane = ctx.pane
    items = pane.selected()
    if not items:
        ctx.message("Select at least one item to move.")
        return

    base = Path(str(pane.path))

    def _move(name: str) -> None:
        name = name.strip()
        if not name or name in {".", ".."}:
            ctx.message("Enter a valid destination folder.")
            return

        path = Path(name).expanduser()
        is_subdirectory_name = not path.is_absolute() and path.parent == Path(".")
        destination = path if path.is_absolute() else base / path

        if is_subdirectory_name:
            try:
                destination.mkdir(exist_ok=True)
            except OSError as error:
                ctx.message(f"Could not create destination folder: {error}")
                return
        elif not destination.is_dir():
            ctx.message(f"Destination folder does not exist: {destination}")
            return

        ctx.move(items, destination)

    ctx.input("Destination folder path", on_accept=_move, complete="directory")


def smart_duplicate(ctx) -> None:
    """Carefully duplicate selected items."""
    pane = ctx.pane
    if not pane.focused:
        return

    def _duplicate(ok: bool) -> None:
        if ok:
            ctx.invoke("duplicate_files")

    sel_count = len(pane.selected())
    if 1 < sel_count:
        ctx.confirm(f"Duplicate {sel_count} items?", on_result=_duplicate)
        return

    _duplicate(True)


def create_internet_shortcut(ctx) -> None:
    pane = ctx.pane
    base = Path(str(pane.path))

    def _create(url: str) -> None:
        url = url.strip()
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            ctx.message("Enter a valid HTTP or HTTPS URL.")
            return

        name = parsed.hostname or "internet"
        name = (
            "".join(
                "_" if character in '<>:"/\\|?*' or ord(character) < 32 else character
                for character in name
            )
            .strip()
            .rstrip(".")
        )
        if not name:
            name = "internet"

        shortcut = base / f"{name}.url"
        if shortcut.exists():
            ctx.message(f"Path already exists: '{shortcut.name}'")
            return

        try:
            shortcut.write_text(
                f"[InternetShortcut]\nURL={url}\n",
                encoding="utf-8",
            )
        except OSError as error:
            ctx.message(f"Could not create internet shortcut: {error}")
            return

        ctx.message(f"Created '{shortcut.name}'")

    ctx.input("URL", default="https://", on_accept=_create)


def create_shortcut(ctx) -> None:
    """Create Windows shortcuts for the selected items in the other pane."""
    if os.name != "nt":
        ctx.message("Windows shortcuts can be created only on Windows.")
        return

    source_pane = ctx.pane
    target_pane = ctx.other
    source_pane_path = str(source_pane.path)
    target_pane_path = str(target_pane.path)
    if is_network_path(source_pane_path) or is_network_path(target_pane_path):
        ctx.message("Windows shortcuts require local directories.")
        return

    targets = source_pane.selected()
    if not targets and source_pane.focused is not None:
        targets = [source_pane.focused]
    if not targets:
        ctx.message("Select at least one item.")
        return

    destination_directory = Path(target_pane_path).resolve()
    links = [
        {
            "source": str(target.path),
            "destination": str(destination_directory / f"{target.name}.lnk"),
        }
        for target in targets
    ]

    payload = base64.b64encode(
        json.dumps(links, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")
    script = f"""
$pairs = ConvertFrom-Json ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')))
$shell = New-Object -ComObject WScript.Shell
foreach ($pair in $pairs) {{
    $shortcut = $shell.CreateShortcut([string]$pair.destination)
    $source = [string]$pair.source
    $shortcut.TargetPath = $source
    $shortcut.WorkingDirectory = [IO.Path]::GetDirectoryName($source)
    $shortcut.Save()
}}
"""
    encoded_script = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-STA",
                "-EncodedCommand",
                encoded_script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except OSError as error:
        ctx.message(f"Could not create Windows shortcuts: {error}")
        return

    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        ctx.message(
            f"Could not create Windows shortcuts: {details or f'exit code {result.returncode}'}"
        )
        return

    target_pane.refresh()
    ctx.message(f"Created {len(links)} Windows shortcut(s).")


def lazygit(ctx) -> None:
    lazygit_path = shutil.which("lazygit")
    if lazygit_path is None:
        ctx.message("lazygit not found.")
        return
    ctx.run_program(
        [lazygit_path],
        terminal=True,
        cwd=str(ctx.pane.path),
    )


GITIGNORE_DEFAULTS = [
    "node_modules",
    "*.env",
    ".venv",
]


def git_init(ctx) -> None:
    path = Path(ctx.pane.path)
    if (path / ".git").exists():
        ctx.message("Already git managed")
        return

    commands = (["init"], ["add", "."], ["commit", "-m", "initial commit"])

    def _work(job) -> None:
        for i, args in enumerate(commands):
            job.checkpoint()
            job.progress(i, len(commands), detail=f"git {' '.join(args)}")
            if args == ["add", "."]:
                gitignore = path / ".gitignore"
                if not gitignore.exists():
                    gitignore.write_text(
                        "\n".join(GITIGNORE_DEFAULTS) + "\n",
                        encoding="utf-8",
                    )

            result = subprocess.run(
                ["git", *args],
                cwd=path,
                capture_output=True,
                encoding="utf-8",
                check=False,
            )
            if result.returncode:
                details = (result.stderr or result.stdout).strip()
                raise RuntimeError(
                    f"git {' '.join(args)} failed: "
                    f"{details or f'exit code {result.returncode}'}"
                )

    def _done(c, outcome) -> None:
        if outcome.ok:
            c.message("Git repository initialized and initial commit created.")
        elif outcome.status == "cancelled":
            c.message("Git initialization cancelled.")
        else:
            c.message(f"Git initialization failed: {outcome.error}")

    ctx.run_task("Initialize Git repository", _work, on_done=_done)


def _diff_targets_of(ctx) -> tuple[str, str] | None:
    l_sels = ctx.left.selected()
    r_sels = ctx.right.selected()
    if len(l_sels) == 1 and len(r_sels) == 1:
        l = l_sels[0]
        r = r_sels[0]
        if not l.is_dir and not r.is_dir:
            return str(l.path), str(r.path)

    sels = ctx.pane.selected()
    if len(sels) == 2:
        sels.sort(key=lambda e: e.mtime)
        l, r = sels
        if not l.is_dir and not r.is_dir:
            return str(l.path), str(r.path)

    return None


def diff_with_vscode(ctx) -> None:
    vscode_cmd = shutil.which("code")
    if vscode_cmd is None:
        ctx.message("VSCode not found")
        return

    paths = _diff_targets_of(ctx)
    if paths is None:
        ctx.message("Select just 2 files")
        return

    l_path, r_path = paths
    ctx.run_program([vscode_cmd, "--new-window", "--diff", l_path, r_path])


def diffinity(ctx) -> None:
    diffinity_exe = shutil.which("diffinity")
    if diffinity_exe is None:
        ctx.message("diffinity not found")
        return

    paths = _diff_targets_of(ctx)
    if paths is None:
        ctx.message("Select just 2 files")
        return

    l_path, r_path = paths
    ctx.run_program([diffinity_exe, l_path, r_path])


def open_in_vscode(ctx) -> None:
    """Open current dir in VS Code."""
    ctx.run_program(["code", str(ctx.pane.path)])


def open_with_smoothcsv(ctx) -> None:
    """Open item with SmoothCSV"""
    smooth_csv_path = "C:/Program Files/SmoothCSV/smoothcsv-cli.exe"
    if not os.path.exists(smooth_csv_path):
        ctx.message("SmoothCSV not found...")
        return

    target = get_selected_or_focused(ctx)
    for entry in target:
        if entry.path.suffix in [".csv", ".txt"]:
            ctx.run_program([smooth_csv_path, str(entry.path)])


def edit_with_os(ctx) -> None:
    """Edit the focused item with its OS default application."""
    focused = ctx.pane.focused
    if focused is None or focused.is_dir:
        return

    os.startfile(str(focused.path))


def quick_copy(ctx) -> None:
    if not ctx.pane.selected():
        select_under_cursor(ctx)
    ctx.invoke("copy_files")


def quick_move(ctx) -> None:
    if not ctx.pane.selected():
        select_under_cursor(ctx)
    ctx.invoke("move_files")


def launch_config_repo(ctx) -> None:
    config_path = Path.home() / ".xefm"
    if not config_path.exists():
        print(f"config not found: {config_path}")
        return

    dir_path = config_path
    if (real_path := config_path.resolve()) != dir_path:
        dir_path = real_path.parent

    cmd = ["explorer.exe", dir_path]
    if shutil.which("code") is not None:
        cmd[0] = "code"

    ctx.run_program(cmd)


def launch_recycle_bin(_) -> None:
    subprocess.run(["explorer.exe", "shell:RecycleBinFolder"], check=False)


def open_git_remote(ctx) -> None:
    dirs = [e for e in get_selected_or_focused(ctx) if e.is_dir]
    if not dirs:
        return

    for d in dirs:
        git_path = d.path / ".git"
        if not git_path.exists():
            continue

        config_path = git_path / "config"
        if not config_path.is_file():
            continue

        config = configparser.ConfigParser(interpolation=None)
        try:
            config.read_string(config_path.read_text(encoding="utf-8"))
        except (OSError, configparser.Error):
            continue

        remote_url = config.get('remote "origin"', "url", fallback="").strip()
        if 2 <= len(remote_url) and remote_url[0] == remote_url[-1] == '"':
            remote_url = remote_url[1:-1]

        if remote_url:
            webbrowser.open(remote_url)
