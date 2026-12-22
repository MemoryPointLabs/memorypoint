"""Per-checkout archive work. An index rebuild must not reset completed work."""

import hashlib
import re
import shutil
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from memorypoint.domain.documents.citations import Digest
from memorypoint.domain.extraction.lifecycle import reconcile
from memorypoint.domain.extraction.models import JOB_ID, ArchiveRevision, Manifest
from memorypoint.domain.workspace.models import Store

from .filesystem import directory_lock, write_json

COMPLETED = TypeAdapter(set[Digest])


class ExtractionQueue:
    """Serialize index observations, concurrent claims and acknowledgement."""

    def __init__(self, root: Path, store: Store) -> None:
        key = hashlib.sha256(f"{store.name}\0{store.directory}".encode()).hexdigest()
        self.store = store.name
        self.directory = root / key
        self.pending = self.directory / "pending.json"
        self.completed = self.directory / "completed.json"

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with directory_lock(self.directory):
            yield

    def path(self, job: str) -> Path:
        if not re.fullmatch(JOB_ID, job):
            raise ValueError("Invalid archive extraction ID")
        return self.directory / f"{job}_extracting.json"

    def instructions(self, job: str) -> Path:
        """Keep the original instructions accessible beside the assignment."""
        return self.directory / job / "instructions.md"

    def jobs(self) -> list[str]:
        return sorted(
            path.name.removesuffix("_extracting.json")
            for path in self.directory.glob("*_extracting.json")
        )

    def read(self, path: Path) -> Manifest:
        if not path.is_file() or path.is_symlink():
            raise ValueError(
                f"Missing or invalid manifest {path.name} for {self.store}"
            )
        try:
            manifest = Manifest.model_validate_json(path.read_bytes())
        except ValidationError as error:
            raise ValueError(
                f"Invalid archive manifest {path.name} for {self.store}"
            ) from error
        if manifest.store != self.store:
            raise ValueError(f"Wrong store in {path.name}, expected {self.store}")
        return manifest

    def refresh(
        self, current: Iterable[ArchiveRevision], *, finish: str | None = None
    ) -> int:
        """While locked, derive pending work from live files and pinned revisions."""
        completed: set[str] = set()
        if self.completed.exists():
            try:
                completed = COMPLETED.validate_json(self.completed.read_bytes())
            except ValidationError as error:
                raise ValueError(
                    f"Invalid completed revisions for {self.store}"
                ) from error
        active = (self.read(self.path(job)) for job in self.jobs() if job != finish)
        previous = self.read(self.pending) if self.pending.exists() else None
        finishing = self.read(self.path(finish)) if finish else None
        result = reconcile(
            current,
            previous or Manifest(store=self.store, files=()),
            completed,
            active,
            finishing,
        )
        if result.completed != completed:
            write_json(self.completed, sorted(result.completed))
        if result.pending != previous:
            write_json(
                self.pending, result.pending.model_dump(mode="json", exclude_none=True)
            )
        if finish:
            folder = self.directory / finish
            if folder.exists():
                shutil.rmtree(folder)
            self.path(finish).unlink()
        return result.changed_or_removed

    def claim(
        self,
        instructions: Path,
        read_view: Callable[[ArchiveRevision], tuple[str, tuple[str, ...]] | None],
    ) -> str | None:
        """Publish the job only once its instructions and text views are ready."""
        pending = self.read(self.pending)
        if not pending.files:
            return None
        job = uuid4().hex
        target = self.path(job)
        folder = self.directory / job
        folder.mkdir(mode=0o700)
        try:
            shutil.copyfile(instructions, self.instructions(job))
            files = []
            for number, doc in enumerate(pending.files, 1):
                view = read_view(doc)
                if view is not None:
                    text, warnings = view
                    path = folder / f"{number}.txt"
                    path.write_text(text, encoding="utf-8", newline="")
                    doc = doc.model_copy(
                        update={
                            "text_url": path.as_uri(),
                            "warning": " ".join(warnings) or None,
                        }
                    )
                files.append(doc)
            assigned = Manifest(store=self.store, files=tuple(files))
            if assigned != pending:
                write_json(
                    self.pending, assigned.model_dump(mode="json", exclude_none=True)
                )
            self.pending.rename(target)
        finally:
            if not target.exists():
                shutil.rmtree(folder)
        write_json(
            self.pending, Manifest(store=self.store, files=()).model_dump(mode="json")
        )
        return job
