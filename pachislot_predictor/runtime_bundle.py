from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile


@dataclass(frozen=True)
class RuntimeBundleResult:
    archive_path: Path
    member_names: tuple[str, ...]


@dataclass(frozen=True)
class RuntimeRestoreResult:
    archive_path: Path
    restored_files: tuple[str, ...]


def create_runtime_bundle(
    output_path: str | Path,
    seat_data_dir: str | Path = "data/runtime/batch_seats",
    event_data_dir: str | Path = "data/runtime/batch_events",
) -> RuntimeBundleResult:
    archive_path = Path(output_path)
    archive_path.parent.mkdir(parents=True, exist_ok=True)

    members: list[str] = []
    with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
        members.extend(_write_tree(archive, Path(seat_data_dir), "batch_seats"))
        members.extend(_write_tree(archive, Path(event_data_dir), "batch_events"))

    return RuntimeBundleResult(
        archive_path=archive_path,
        member_names=tuple(sorted(members)),
    )


def restore_runtime_bundle(
    input_path: str | Path,
    seat_data_dir: str | Path = "data/runtime/batch_seats",
    event_data_dir: str | Path = "data/runtime/batch_events",
) -> RuntimeRestoreResult:
    archive_path = Path(input_path)
    seat_root = Path(seat_data_dir)
    event_root = Path(event_data_dir)
    seat_root.mkdir(parents=True, exist_ok=True)
    event_root.mkdir(parents=True, exist_ok=True)

    restored: list[str] = []
    with ZipFile(archive_path, "r") as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            relative_path = PurePosixPath(member.filename)
            if relative_path.is_absolute() or ".." in relative_path.parts:
                raise ValueError(f"Unsafe bundle entry: {member.filename}")
            if not relative_path.parts:
                continue
            section = relative_path.parts[0]
            child_parts = relative_path.parts[1:]
            if not child_parts:
                continue
            if section == "batch_seats":
                target_root = seat_root
            elif section == "batch_events":
                target_root = event_root
            else:
                continue
            target_path = target_root.joinpath(*child_parts)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member, "r") as source, target_path.open("wb") as destination:
                destination.write(source.read())
            restored.append(member.filename)

    return RuntimeRestoreResult(
        archive_path=archive_path,
        restored_files=tuple(sorted(restored)),
    )


def _write_tree(archive: ZipFile, root: Path, prefix: str) -> list[str]:
    if not root.exists():
        return []

    members: list[str] = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        archive_name = PurePosixPath(prefix).joinpath(*path.relative_to(root).parts).as_posix()
        archive.write(path, archive_name)
        members.append(archive_name)
    return members
