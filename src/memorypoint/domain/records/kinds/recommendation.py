"""Preferred practice and its exceptions."""

from memorypoint.domain.records.fields import Field, Kind

from .common import WHEN, WHY

RECOMMENDATION = Kind(
    name="recommendation",
    label="Рекомендация",
    meaning="preferred practice",
    new="Новая рекомендация",
    edit="Изменение рекомендации",
    save="Сохранить рекомендацию",
    fields=(
        WHEN,
        WHY,
        Field(
            "when_to_deviate",
            "text",
            "Когда можно отступить",
            action="Добавить исключительный случай",
        ),
    ),
    example={"title": "Reviews", "statement": "Prefer small changes."},
)
