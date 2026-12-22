"""Record model: kinds, fields, form check, ids and scopes."""

from .form import FORM, form_errors, normalized
from .models import Record, RecordContent
from .scope import applies

__all__ = ["FORM", "applies", "form_errors", "Record", "RecordContent", "normalized"]
