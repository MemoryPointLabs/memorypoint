"""Shared fields in their durable order, plus reusable fields of related kinds."""

from memorypoint.domain.records.fields import Field

MAX_RELATED = 10

HEAD = (
    Field(
        "title",
        "line",
        "Заголовок",
        required=True,
        limit=120,
        hint="include the key point",
    ),
    Field(
        "statement",
        "text",
        "Основной текст",
        required=True,
        limit=2000,
        hint="keep the main point, conditions and exceptions concise",
    ),
)

SCOPES = Field(
    "scopes",
    "paths",
    "Область действия",
    required=True,
    min_items=1,
    max_items=32,
    group="scope",
    action="Добавить путь",
    review_label="Applies to",
    hint=(
        "smallest scope covering every use. "
        'File, folder/, glob, "." project, "./" entire store. No !'
    ),
)
EXCLUSIONS = Field(
    "exclusions",
    "paths",
    "Исключения",
    max_items=32,
    group="scope",
    action="Добавить исключение",
    review_label="Excludes",
    hint="excluded paths or globs",
)
AREAS = Field(
    "areas",
    "texts",
    "Темы",
    max_items=5,
    group="details",
    action="Добавить тему",
    review_label="Tags",
    hint="reuse topic labels",
)

TAIL = (
    SCOPES,
    EXCLUSIONS,
    AREAS,
    Field(
        "additions",
        "text",
        "Дополнительные сведения",
        limit=20000,
        group="details",
        hint="background only",
    ),
    Field(
        "effective_from",
        "boundary",
        "Действует с",
        group="validity",
        hint="set when start is known, else registration",
    ),
    Field(
        "effective_until",
        "boundary",
        "Действует до",
        group="validity",
        hint="exclusive instant or inclusive day",
    ),
    Field(
        "question_id",
        "text",
        "Ответ на вопрос",
        group="details",
        review_label="Answers",
        hint="closes this question",
    ),
    Field(
        "related",
        "texts",
        "Связанные записи",
        max_items=MAX_RELATED,
        group="details",
        action="Добавить связь",
        hint="linked IDs",
    ),
)

WHEN = Field(
    "when", "text", "Условие", hint="condition or event", action="Добавить условие"
)
WHY = Field("why", "text", "Причина", action="Указать причину")
DECIDED_BY = Field(
    "decided_by",
    "text",
    "Кто принял решение",
    hint="if different from author",
    action="Указать автора решения",
)
