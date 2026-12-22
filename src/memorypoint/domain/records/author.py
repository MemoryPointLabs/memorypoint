"""Author captured once per request and projected for the destination store."""

from dataclasses import dataclass

from memorypoint.domain.workspace.models import DEFAULT, Store

from .fields import DEFAULT_TEXT_LIMIT


@dataclass(frozen=True)
class Author:
    """OS account and optional Git identity captured for one request."""

    username: str
    git_name: str | None = None
    git_email: str | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("username", self.username),
            ("git_name", self.git_name),
            ("git_email", self.git_email),
        ):
            if value is None and name != "username":
                continue
            if not value or not value.strip() or len(value) > DEFAULT_TEXT_LIMIT:
                raise ValueError(
                    f"Invalid author {name}: expected nonblank text up to "
                    f"{DEFAULT_TEXT_LIMIT} characters."
                )

    def as_record(self, store: Store) -> dict[str, str | None]:
        """Personal records keep only the OS account, even inside Git projects."""
        author: dict[str, str | None] = {"username": self.username}
        if store.name == DEFAULT:
            return author
        if self.git_name:
            author["git_name"] = self.git_name
        if self.git_email:
            author["git_email"] = self.git_email
        return author
