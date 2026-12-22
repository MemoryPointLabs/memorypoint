"""Risk assessment."""

from memorypoint.domain.records.fields import Field, Kind

LEVELS = {"low": "Низкая", "medium": "Средняя", "high": "Высокая"}

RISK = Kind(
    name="risk",
    label="Риск",
    meaning="possible adverse outcome",
    new="Новый риск",
    edit="Изменение риска",
    save="Сохранить риск",
    fields=(
        Field(
            "likelihood",
            "enum",
            "Вероятность",
            choices=LEVELS,
            action="Оценить вероятность",
        ),
        Field(
            "impact",
            "enum",
            "Тяжесть последствий",
            choices=LEVELS,
            action="Оценить последствия",
        ),
        Field("mitigation", "text", "Как снизить риск", action="Добавить меры"),
    ),
    example={"title": "Quota", "statement": "Exports may exhaust disk space."},
)
