"""Checks of a record before it is stored, shared by save_record and edit_record."""

from memorypoint.domain.knowledge import secrets_in
from memorypoint.domain.knowledge.links import link_problems
from memorypoint.domain.records.models import Record, RecordContent
from memorypoint.domain.workspace.models import Project
from memorypoint.interfaces.storage.projects import missing_paths


def record_problems(
    project: Project, record: RecordContent, every: dict[str, Record]
) -> list[str]:
    """Secrets, the set-up, paths and links of a record valid in form."""
    problems = secrets_in(record)
    for name, paths in (
        ("scopes", record["scopes"]),
        ("exclusions", record.get("exclusions")),
    ):
        for number, path in missing_paths(project, paths or []):
            problems.append(
                f'{name}[{number}]: path "{path}" does not exist in '
                f'project "{project.key}" (root: {project.root}). '
                "Fix: check the project and use an existing project-relative "
                "path or a pattern matching the intended scope."
            )
    return problems + link_problems(record, every)
