"""The ordered catalog of supported record kinds."""

from .adr import ADR
from .common import HEAD, TAIL
from .decision import DECISION
from .fact import FACT
from .procedure import PROCEDURE
from .profile import PROFILE
from .question import QUESTION
from .recommendation import RECOMMENDATION
from .risk import RISK
from .rule import RULE

CATALOG = {
    kind.name: kind
    for kind in (
        RULE,
        RECOMMENDATION,
        DECISION,
        ADR,
        FACT,
        RISK,
        PROCEDURE,
        QUESTION,
        PROFILE,
    )
}
FORM = {name: HEAD + kind.fields + TAIL for name, kind in CATALOG.items()}
