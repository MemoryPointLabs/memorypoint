"""Portable project selectors and short project names."""

NAME = r"[\w-][\w.-]*"
PROJECT_NAME = rf"{NAME}(?:/{NAME})?"
SELECTOR = rf"(?:{PROJECT_NAME}|{NAME}/\*|\*)"


def scope_family(selectors: tuple[str, ...], project: str | None) -> str | None:
    """Find the family for short project names in this store."""
    families = {selector.partition("/")[0] for selector in selectors}
    if len(families) == 1 and all("/" in selector for selector in selectors):
        return next(iter(families))
    if selectors:
        return None
    return project.partition("/")[0] if project and "/" in project else None


def matches(selectors: tuple[str, ...], project: str | None) -> bool:
    return "*" in selectors or (
        project is not None
        and any(
            selector == project
            or (selector.endswith("/*") and project.startswith(selector[:-1]))
            for selector in selectors
        )
    )
