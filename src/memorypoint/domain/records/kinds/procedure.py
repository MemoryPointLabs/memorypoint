"""Ordered steps and safeguards."""

from memorypoint.domain.records.fields import Field, Kind

PROCEDURE = Kind(
    name="procedure",
    label="Процедура",
    meaning="repeatable steps and safeguards",
    new="Новая процедура",
    edit="Изменение процедуры",
    save="Сохранить процедуру",
    fields=(
        Field("trigger", "text", "Когда запускать", action="Указать условие запуска"),
        Field(
            "steps",
            "texts",
            "Шаги",
            required=True,
            limit=500,
            min_items=1,
            max_items=50,
            action="Добавить шаг",
        ),
        Field(
            "expected_result",
            "text",
            "Ожидаемый результат",
            action="Указать ожидаемый результат",
        ),
        Field("preconditions", "text", "Предварительные условия", group="details"),
        Field("abort_when", "text", "Когда остановиться", group="details"),
        Field("must_not", "text", "Что запрещено", group="details"),
        Field("rollback", "text", "Как откатить изменения", group="details"),
    ),
    instructions="Keep safeguards. Reference shared procedures instead of copying.",
    example={"title": "Build", "statement": "Build locally.", "steps": ["Run make."]},
)
