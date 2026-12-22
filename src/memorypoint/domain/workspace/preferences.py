"""Confirmation preferences shared by saved settings and approval requests."""

from enum import StrEnum

DEFAULT_WINDOW_SCALE = 100


class ConfirmationMode(StrEnum):
    """User policy for accepting proposed knowledge changes."""

    AUTO = "auto"
    GUI = "gui"
    ELICITATION = "elicitation"
    AGENT = "agent"
