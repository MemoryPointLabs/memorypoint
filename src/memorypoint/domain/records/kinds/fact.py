"""Observations and the grounds for them."""

from collections.abc import Mapping

from memorypoint.domain.records.fields import Field, Kind

OBSERVED_AT = Field(
    "observed_at",
    "boundary",
    "Дата проверки",
    required_when=("known_how", "verified"),
    action="Указать дату проверки",
)


def _errors(record: Mapping[str, object]) -> list[str]:
    if OBSERVED_AT.needs_value(record) and not record.get(OBSERVED_AT.name):
        return [
            "observed_at: required when known_how is verified. "
            "Fix: add the date it was checked."
        ]
    return []


FACT = Kind(
    check=_errors,
    name="fact",
    label="Факт",
    meaning="observation",
    new="Новый факт",
    edit="Изменение факта",
    save="Сохранить факт",
    fields=(
        Field(
            "known_how",
            "enum",
            "Источник",
            required=True,
            choices={
                "verified": "Проверено",
                "user-stated": "Со слов пользователя",
                "agent-inferred": "Вывод агента",
                "assumption": "Предположение",
                "source-stated": "Из источника",
            },
            hint="verified requires observed_at",
        ),
        OBSERVED_AT,
        Field(
            "key",
            "text",
            "Ключ",
            action="Указать ключ",
            hint="same key with different values flags conflict",
        ),
        Field("value", "text", "Значение", action="Указать значение"),
    ),
    example={
        "title": "Runtime",
        "statement": "Uses Python 3.12.",
        "known_how": "user-stated",
    },
)
