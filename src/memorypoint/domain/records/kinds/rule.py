"""Binding obligations and prohibitions."""

from memorypoint.domain.records.fields import Field, Kind

from .common import WHEN, WHY

RULE = Kind(
    name="rule",
    label="Правило",
    meaning="binding obligation or prohibition",
    new="Новое правило",
    edit="Изменение правила",
    save="Сохранить правило",
    fields=(
        Field(
            "type",
            "enum",
            "Тип правила",
            required=True,
            choices={"required": "Требование", "forbidden": "Запрет"},
            hint="forbidden: name the action only. Memory Point adds 'Forbidden:'.",
        ),
        WHEN,
        WHY,
        Field(
            "how_to_verify",
            "text",
            "Как проверить",
            group="details",
            action="Указать способ проверки",
        ),
    ),
    example={
        "title": "Secrets",
        "statement": "Committing secrets.",
        "type": "forbidden",
    },
)
