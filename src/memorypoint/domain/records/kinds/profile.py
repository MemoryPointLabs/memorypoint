"""One entity with arbitrary structured properties."""

from collections.abc import Mapping

from memorypoint.domain.records.fields import Field, Kind


def _errors(record: Mapping[str, object]) -> list[str]:
    entity_type = record.get("entity_type")
    if isinstance(entity_type, str) and entity_type != entity_type.lower():
        return [f'entity_type: must be lowercase. Fix: use "{entity_type.lower()}".']
    return []


PROFILE = Kind(
    name="profile",
    label="Профиль",
    meaning="one person, organization or resource, current properties and restrictions",
    new="Новый профиль",
    edit="Изменение профиля",
    save="Сохранить профиль",
    fields=(
        Field("entity_type", "text", "Тип объекта", required=True, hint="lowercase"),
        Field("entity_name", "text", "Имя объекта", required=True),
        Field(
            "properties",
            "json_object",
            "Свойства (JSON)",
            required=True,
            min_items=1,
            hint="complete JSON object, preserve existing fields, never secrets",
        ),
    ),
    check=_errors,
    instructions=(
        "Reuse existing profiles by ID. Include name in title. "
        "Keep confirmed aliases verbatim. Link event facts via related when IDs exist."
    ),
    example={
        "title": "Server dev",
        "statement": "Development host.",
        "entity_type": "server",
        "entity_name": "dev",
        "properties": {"cpu": {"cores": 48}},
    },
)
