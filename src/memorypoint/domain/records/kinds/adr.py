"""Architecture choices, alternatives and consequences."""

from collections.abc import Mapping

from memorypoint.domain.records.fields import Field, Kind

from .common import DECIDED_BY


def _adr_errors(record: Mapping[str, object]) -> list[str]:
    options = record.get("options")
    no_alternatives = record.get("no_alternatives_because")
    if options and no_alternatives:
        return [
            "options: set together with no_alternatives_because. "
            "Fix: keep only one of them."
        ]
    if not options and not no_alternatives:
        return [
            "options: required field is missing. "
            "Fix: add the options considered, or set no_alternatives_because."
        ]
    if isinstance(options, list) and len(options) < 2:
        return [
            f"options: {len(options)} option, at least 2 needed. "
            "Fix: add the options considered, or set no_alternatives_because."
        ]
    return []


ADR = Kind(
    name="adr",
    label="Архитектурное решение",
    meaning="architecture decision with rationale and tradeoffs",
    new="Новое архитектурное решение",
    edit="Изменение архитектурного решения",
    save="Сохранить решение",
    fields=(
        Field("context", "text", "Контекст", required=True),
        Field(
            "decision_drivers",
            "texts",
            "Критерии выбора",
            required=True,
            min_items=1,
            action="Добавить критерий",
        ),
        Field(
            "options",
            "objects",
            "Варианты",
            action="Добавить вариант",
            fields=(
                Field("name", "text", "Название", required=True),
                Field(
                    "pros",
                    "texts",
                    "Плюсы",
                    required=True,
                    min_items=1,
                    action="Добавить плюс",
                ),
                Field(
                    "cons",
                    "texts",
                    "Минусы",
                    required=True,
                    min_items=1,
                    action="Добавить минус",
                ),
            ),
        ),
        Field(
            "no_alternatives_because",
            "text",
            "Почему нет альтернатив",
            action="Объяснить отсутствие альтернатив",
        ),
        Field("chosen_option", "text", "Выбранный вариант", required=True),
        Field("rationale", "text", "Обоснование", required=True),
        Field(
            "consequences",
            "object",
            "Последствия",
            required=True,
            fields=(
                Field(
                    "positive",
                    "texts",
                    "Положительные",
                    required=True,
                    min_items=1,
                    action="Добавить последствие",
                ),
                Field(
                    "negative",
                    "texts",
                    "Отрицательные",
                    required=True,
                    min_items=1,
                    action="Добавить последствие",
                ),
            ),
        ),
        DECIDED_BY,
    ),
    check=_adr_errors,
    instructions="Give at least two options or no_alternatives_because, never both.",
    example={
        "title": "Storage",
        "statement": "Use SQLite.",
        "context": "Offline app",
        "decision_drivers": ["Portability"],
        "no_alternatives_because": "Required by client",
        "chosen_option": "SQLite",
        "rationale": "Embedded",
        "consequences": {"positive": ["Offline"], "negative": ["One writer"]},
    },
)
