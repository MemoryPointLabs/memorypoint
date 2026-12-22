"""Approved choices."""

from memorypoint.domain.records.fields import Kind

from .common import DECIDED_BY

DECISION = Kind(
    name="decision",
    label="Решение",
    meaning="approved choice. Keep the stated reason if relevant",
    new="Новое решение",
    edit="Изменение решения",
    save="Сохранить решение",
    fields=(DECIDED_BY,),
    example={"title": "Cache TTL", "statement": "Use a 10 minute TTL."},
)
