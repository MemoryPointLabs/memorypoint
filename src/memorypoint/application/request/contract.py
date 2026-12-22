"""Validation policy shared by operation contracts."""

from pydantic import BaseModel, ConfigDict

STRICT_CONTRACT = ConfigDict(
    strict=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True
)


class Contract(BaseModel):
    """Validate contract fields without coercion and reject unknown fields."""

    model_config = ConfigDict(**STRICT_CONTRACT, frozen=True)
