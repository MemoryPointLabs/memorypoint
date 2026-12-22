"""An open question and any interim instructions."""

from memorypoint.domain.records.fields import Field, Kind

QUESTION = Kind(
    name="question",
    label="Вопрос",
    meaning="unresolved issue, grants no permission",
    new="Новый вопрос",
    edit="Изменение вопроса",
    save="Сохранить вопрос",
    fields=(
        Field(
            "until_answered",
            "text",
            "Что делать до ответа",
            action="Указать действия до ответа",
        ),
        Field(
            "resolution_criteria",
            "text",
            "Критерии решения",
            action="Добавить критерии решения",
        ),
        Field("ask", "text", "Кого спросить", action="Указать адресата"),
    ),
    instructions="Only include explicit interim instructions.",
    example={"title": "Owner", "statement": "Who approves exports?"},
)
