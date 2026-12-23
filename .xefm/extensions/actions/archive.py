import stat
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

from ._utils import is_network_path


def _archive_member_path(destination: Path, name: str) -> Path:
    member = PurePosixPath(name.replace("\\", "/"))
    if (
        member.is_absolute()
        or not member.parts
        or ".." in member.parts
        or ":" in member.parts[0]
    ):
        raise ValueError(f"Unsafe archive member path: {name}")

    path = destination.joinpath(*member.parts)
    if not path.resolve().is_relative_to(destination.resolve()):
        raise ValueError(f"Unsafe archive member path: {name}")
    return path


def _copy_archive_member(source, destination: Path, size: int, job) -> None:
    written = 0
    with source, destination.open("wb") as output:
        while chunk := source.read(1024 * 1024):
            job.checkpoint()
            output.write(chunk)
            written += len(chunk)
            if size:
                job.item_progress(written, size)


def _extract_archive_contents(archive_path: Path, destination: Path, job) -> None:
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path) as archive:
            members = archive.infolist()
            for index, member in enumerate(members, 1):
                job.checkpoint()
                path = _archive_member_path(destination, member.filename)
                mode = member.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise ValueError(
                        f"Archive contains a symbolic link: {member.filename}"
                    )
                if member.is_dir():
                    path.mkdir(parents=True, exist_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    _copy_archive_member(
                        archive.open(member), path, member.file_size, job
                    )
                job.progress(index, len(members), detail=member.filename)
        return

    with tarfile.open(archive_path, mode="r:*") as archive:
        members = archive.getmembers()
        for index, member in enumerate(members, 1):
            job.checkpoint()
            path = _archive_member_path(destination, member.name)
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                path.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError(f"Could not read archive member: {member.name}")
                _copy_archive_member(source, path, member.size, job)
            else:
                raise ValueError(f"Unsupported archive member type: {member.name}")
            job.progress(index, len(members), detail=member.name)


def extract_archive(ctx) -> None:
    pane = ctx.pane
    selected = pane.selected()
    targets = selected or ([pane.focused] if pane.focused is not None else [])
    if len(targets) != 1:
        ctx.message("Select one archive to extract.")
        return

    archive_path_text = str(targets[0].path)
    if is_network_path(archive_path_text):
        ctx.message("Only local archives can be extracted.")
        return

    archive_path = Path(archive_path_text)
    if not archive_path.is_file():
        ctx.message(f"Archive not found: '{archive_path}'")
        return

    if not zipfile.is_zipfile(archive_path) and not tarfile.is_tarfile(archive_path):
        ctx.message(f"Unsupported archive: '{archive_path.name}' (ZIP and TAR only).")
        return

    archive_name = archive_path.name
    lower_name = archive_name.lower()
    for suffix in (
        ".tar.zst",
        ".tar.bz2",
        ".tar.gz",
        ".tar.xz",
        ".tbz2",
        ".tbz",
        ".tgz",
        ".txz",
        ".tar",
        ".zip",
    ):
        if lower_name.endswith(suffix):
            default_name = archive_name[: -len(suffix)]
            break
    else:
        default_name = archive_path.stem

    pane_path = Path(str(pane.path))

    def _start(name: str) -> None:
        name = name.strip()
        if not name or name in {".", ".."} or any(char in name for char in "/\\"):
            ctx.message("Enter a valid extraction folder name.")
            return

        destination = pane_path / name
        if destination.exists():
            ctx.message(f"Path already exists: '{destination}'")
            return

        def _work(job) -> None:
            destination.mkdir()
            _extract_archive_contents(archive_path, destination, job)

        def _done(c, outcome) -> None:
            if outcome.ok:
                pane.refresh()
                c.message(f"Extracted '{archive_path.name}' to '{destination}'.")
                c.pane.cd(pane_path, focus_name=name)
            elif outcome.status == "cancelled":
                c.message(
                    f"Extraction cancelled; partial files may remain in '{destination}'."
                )
            else:
                c.message(
                    f"Extraction failed: {outcome.error}. "
                    f"Partial files may remain in '{destination}'."
                )

        ctx.run_task("Extract archive", _work, on_done=_done)

    ctx.input(
        prompt="Extraction folder name:",
        default=default_name,
        title="Extract archive",
        on_accept=_start,
    )
