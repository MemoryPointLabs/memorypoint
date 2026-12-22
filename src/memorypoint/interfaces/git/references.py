"""Literal path references in the current project's tracked working files."""

import os
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

MAX_REFERENCES = 100
MAX_LINE_BYTES = 65536
GIT_TIMEOUT_SECONDS = 10
_PRIVATE = re.compile(
    r"(^|/)(\.env[^/]*|\.git|\.ssh|\.aws|\.gnupg|\.netrc|\.npmrc|\.pypirc|"
    r"id_(rsa|ed25519|ecdsa|dsa)|[^/]*\.(pem|key|p12|pfx|jks)|"
    r"(?:[^/]*[._-])?(?:credentials?|secrets?|passwords?|tokens?)(?:[._-][^/]*)?)(/|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Reference:
    """A copyable location without the surrounding source text."""

    path: Path
    line: int
    target: Path


@dataclass(frozen=True)
class References:
    """Visible tracked targets, their literal mentions and gaps in coverage."""

    targets: tuple[Path, ...] = ()
    locations: tuple[Reference, ...] = ()
    unavailable: bool = False
    skipped: int = 0
    truncated: bool = False


def _git(root: Path, *args: str, needles: bytes | None = None) -> bytes:
    # Ignore inherited repository overrides, index paths and command-line config.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    command = [
        "git",
        "--no-pager",
        "--literal-pathspecs",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "submodule.recurse=false",
        "-c",
        "grep.fullName=false",
    ]
    try:
        completed = subprocess.run(
            [*command, *args],
            cwd=root,
            env=env,
            input=needles,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise TimeoutError(f"git {args[0]} at {root} timed out") from error
    if completed.stderr or (
        completed.returncode and not (args[0] == "grep" and completed.returncode == 1)
    ):
        raise OSError(f"git {args[0]} at {root} exited with {completed.returncode}")
    return completed.stdout


def _local_file(root: Path, relative: Path, marker: Path) -> bool:
    """Exclude links, missing files and directories owned by a nested project."""
    path = root / relative
    try:
        if path.resolve(strict=True) != path or not path.is_file():
            return False
        for directory in path.parents:
            if directory == root:
                break
            if (directory / marker).is_file():
                return False
    except (OSError, RuntimeError):
        return False
    return True


def _batches(paths: set[Path]) -> Iterator[list[str]]:
    """Bound literal pathspec arguments below the Windows command line ceiling."""
    batch: list[str] = []
    size = 0
    for path in sorted(paths):
        name = path.as_posix()
        cost = len(name.encode()) + 3
        if batch and size + cost > 24000:
            yield batch
            batch = []
            size = 0
        batch.append(name)
        size += cost
    if batch:
        yield batch


def _matching_files(root: Path, tracked: set[Path], needles: bytes) -> Iterator[Path]:
    for batch in _batches(tracked):
        output = _git(
            root,
            "grep",
            "-I",
            "-l",
            "-z",
            "-F",
            "--no-color",
            "--no-textconv",
            "--no-recurse-submodules",
            "-f",
            "-",
            "--",
            *batch,
            needles=needles,
        )
        for raw in output.split(b"\0"):
            if raw:
                path = Path(raw.decode())
                if path not in tracked:
                    raise OSError(f"Unexpected git grep path in {root}")
                yield path


def _tracked_files(
    root: Path, excluded: set[Path], marker: Path
) -> tuple[set[Path], int]:
    index = _git(root, "ls-files", "--stage", "-z", "--", ".")
    tracked: set[Path] = set()
    skipped = 0
    for raw in index.split(b"\0"):
        # Regular, unconflicted index entries exclude symlinks and submodules.
        metadata, _, encoded = raw.partition(b"\t")
        if not metadata.startswith(b"100") or not metadata.endswith(b" 0"):
            continue
        try:
            name = encoded.decode()
        except UnicodeDecodeError:
            skipped += 1
            continue
        path = Path(name)
        if (
            path.anchor
            or not name.isprintable()
            or {"..", marker.parts[0]}.intersection(path.parts)
            or _PRIVATE.search(name)
            or any((root / path).is_relative_to(folder) for folder in excluded)
        ):
            continue
        if not _local_file(root, path, marker):
            skipped += 1
            continue
        tracked.add(path)
    return tracked, skipped


def git_references(
    root: Path, mentions: set[Path], excluded: set[Path], marker: Path
) -> References:
    """Find tracked candidates with Git, then verify literal path boundaries."""
    try:
        tracked, skipped = _tracked_files(root, excluded, marker)
    except OSError:
        return References(unavailable=True)

    targets = tuple(sorted(mentions & tracked))
    if not targets:
        return References(skipped=skipped)
    needles = [p.as_posix().encode() for p in targets]
    escaped = b"|".join(re.escape(token) for token in needles)
    pattern = re.compile(rb"(?<![\w./\\-])(?:\./)?(" + escaped + rb")(?![\w/\\-]|\.\w)")
    locations: list[Reference] = []
    try:
        for path in _matching_files(root, tracked, b"\n".join(needles) + b"\n"):
            if not _local_file(root, path, marker):
                skipped += 1
                continue
            with (root / path).open("rb") as source:
                line = 0
                while text := source.readline(MAX_LINE_BYTES + 1):
                    if len(text) > MAX_LINE_BYTES:
                        skipped += 1
                        break
                    line += 1
                    for match in sorted(set(pattern.findall(text))):
                        if len(locations) == MAX_REFERENCES:
                            return References(
                                targets,
                                tuple(locations),
                                skipped=skipped,
                                truncated=True,
                            )
                        locations.append(Reference(path, line, Path(match.decode())))
    except (OSError, UnicodeDecodeError):
        return References(targets, tuple(locations), unavailable=True, skipped=skipped)
    return References(targets, tuple(locations), skipped=skipped)
