import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

_INVALID_WINDOWS_CHARS = set('<>:"/\\|?*')
_RESERVED_WINDOWS_NAMES = (
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
    }
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


class _MonolithError(Exception):
    pass


def _output_path(url: str, root: Path) -> Path:
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Enter an absolute HTTP or HTTPS URL.")

    is_directory = parsed.path.endswith("/")
    parts = []
    for raw_part in parsed.path.split("/"):
        if not raw_part:
            continue
        part = unquote(raw_part, errors="strict")
        if (
            part in {".", ".."}
            or any(char in _INVALID_WINDOWS_CHARS or ord(char) < 32 for char in part)
            or part.endswith((" ", "."))
            or part.split(".", 1)[0].upper() in _RESERVED_WINDOWS_NAMES
        ):
            raise ValueError(f"URL path contains an invalid file name: {part!r}")
        parts.append(part)

    if (
        is_directory
        or not parts
        or Path(parts[-1]).suffix.lower()
        not in {
            ".htm",
            ".html",
        }
    ):
        parts.append("index.html")
    return root.joinpath(*parts)


def _archive_urls(urls: list[str], root: Path, executable: str, job):
    saved = 0
    skipped = 0
    errors = []

    for index, url in enumerate(urls):
        job.checkpoint()
        job.progress(index, len(urls), detail=url)
        try:
            target = _output_path(url, root)
            if target.exists():
                skipped += 1
                continue

            with tempfile.TemporaryFile() as output:
                result = subprocess.run(
                    [executable, "--no-video", "--quiet", url],
                    stdout=output,
                    stderr=subprocess.PIPE,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    check=False,
                )
                if result.returncode:
                    detail = result.stderr.decode("utf-8", errors="replace").strip()
                    reason = detail or f"monolith exited with code {result.returncode}"
                    raise _MonolithError(reason)

                target.parent.mkdir(parents=True, exist_ok=True)
                output.seek(0)
                created_target = False
                try:
                    with target.open("xb") as page:
                        created_target = True
                        shutil.copyfileobj(output, page)
                except FileExistsError:
                    skipped += 1
                    continue
                except OSError:
                    if created_target:
                        target.unlink(missing_ok=True)
                    raise
            saved += 1
        except (OSError, ValueError, _MonolithError) as error:
            errors.append(f"{url}: {error}")

    if urls:
        job.progress(len(urls), len(urls))
    return saved, skipped, errors


def _monolith_executable(ctx) -> str | None:
    executable = shutil.which("monolith")
    if executable is None:
        ctx.message("monolith not found on PATH.")
    return executable


def _other_pane_directory(ctx) -> Path | None:
    destination_text = str(ctx.other.path)
    if "://" in destination_text:
        ctx.message("The other pane must show a local folder.")
        return None

    destination = Path(destination_text)
    if not destination.is_dir():
        ctx.message(f"The other pane folder does not exist: '{destination}'.")
        return None
    return destination


def _finish_archive(ctx, outcome) -> None:
    if outcome.status == "cancelled":
        ctx.message("Monolith archiving cancelled.")
        return
    if not outcome.ok:
        ctx.message(f"Monolith archiving failed: {outcome.error}")
        return

    saved, skipped, errors = outcome.value
    if saved:
        ctx.other.refresh()
    for error in errors:
        ctx.message(f"Monolith failed: {error}")
    ctx.message(
        f"Monolith: saved {saved}, skipped {skipped}, failed {len(errors)} URL(s)."
    )


def archive_urls(ctx, editor: str | list[str]) -> None:
    """Edit a list of URLs and archive them with monolith."""
    executable = _monolith_executable(ctx)
    if executable is None:
        return

    destination = _other_pane_directory(ctx)
    if destination is None:
        return

    temp_dir = tempfile.TemporaryDirectory(prefix="xefm-monolith-")
    url_file = Path(temp_dir.name) / "urls.txt"
    url_file.write_text("", encoding="utf-8")
    command = [editor] if isinstance(editor, str) else editor

    def _on_editor_done(c, code: int | None) -> None:
        try:
            if code not in (None, 0):
                c.message(f"Editor exited with code {code}; archiving cancelled.")
                return

            try:
                urls = url_file.read_text(encoding="utf-8-sig").splitlines()
            except (OSError, UnicodeError) as error:
                c.message(f"Could not read URL list: {error}")
                return

            urls = [url.strip() for url in urls if url.strip()]
            if not urls:
                c.message("No URLs to archive.")
                return

            def _work(job):
                return _archive_urls(urls, destination, executable, job)

            c.run_task("Archive URLs with monolith", _work, on_done=_finish_archive)
        finally:
            temp_dir.cleanup()

    try:
        ctx.start_terminal_session(
            [*command, str(url_file)],
            cwd=str(destination),
            on_done=_on_editor_done,
        )
    except Exception:
        temp_dir.cleanup()
        raise
