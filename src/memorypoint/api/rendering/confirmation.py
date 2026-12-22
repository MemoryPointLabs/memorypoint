"""Render one validated proposal for the available confirmation channels."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

from memorypoint.application.confirmation.models import (
    DEFAULT_WINDOW_SCALE,
    Change,
    ConfirmationMode,
    ConfirmationRequest,
    Corrections,
    RejectedConfirmation,
    RevisionReview,
)
from memorypoint.domain.records.form import editable_card

from .window import RecordReview


@dataclass(frozen=True)
class ReviewCard:
    """Editable knowledge and its predecessors, without internal service fields."""

    proposed: Mapping[str, object]
    previous: tuple[Mapping[str, object], ...]
    notice: str = ""


@dataclass(frozen=True)
class Window:
    """A proposal with ordered answer codes and labels, or a free-text request."""

    text: str
    title: str
    options: Mapping[str, str] = field(default_factory=dict)
    details: str = ""
    destination: str = ""
    evidence: str = ""
    project: str = ""
    root: str = ""
    store: str = ""
    stores: tuple[str, ...] = ()
    cards: tuple[ReviewCard, ...] = ()
    scale: int = DEFAULT_WINDOW_SCALE
    revise: Callable[[str, Corrections], str] | None = None

    @property
    def heading(self) -> str:
        return f"{self.text} → {self.destination}" if self.destination else self.text

    @property
    def summary(self) -> str:
        return f"{self.title}\n\n{self.details}"


def window_for(request: ConfirmationRequest) -> Window:
    """Encode only the choices allowed by the operation for this proposal."""
    change = request.change
    if change is None:
        return Window(
            text="Requested changes",
            title="What should the agent change before asking again?",
        )
    review = RecordReview(request.scope_keys, request.records)
    labels = {"approve": "Apply changes", "change": "Request changes", "cancel": "Skip"}
    if isinstance(change, Change):
        window = _metadata(change, review)
    else:
        window = _revisions(review, change, request.project_key)
        if request.revise is None:
            labels.update(approve="Save", cancel="Cancel")
        elif len(change.revisions) > 1:
            labels["approve"] = "Apply all"
        elif not change.revisions[0].targets:
            labels["approve"] = "Save"
    revise = request.revise

    def preview(name: str, changes: Corrections) -> str:
        assert revise is not None
        revised = revise(name, changes)
        updated = window_for(revised)
        return f"{updated.destination} · {revised.language}\n\n{updated.summary}"

    return replace(
        window,
        options={key: labels[key] for key in request.choices},
        destination=f"{request.project} → Store {request.store}",
        project=request.project,
        root=str(request.root),
        store=request.store,
        stores=request.stores,
        scale=request.scale,
        evidence=request.evidence,
        revise=preview if revise else None,
    )


def rejection_text(error: RejectedConfirmation) -> str:
    heading = window_for(error.request).heading.splitlines()[0].rstrip(".")
    if error.status == "timeout":
        next_step = (
            "Ask for the requested corrections later before proposing the change again."
            if error.request.change is None
            else "Try proposing this change again later."
        )
        return (
            f"Confirmation timeout: {heading}. Nothing was saved. "
            "No answer arrived in time. The user did not reject the proposal. "
            f"{next_step}\n"
        )
    if error.status == "unavailable":
        reason = (
            "Memory Point cannot open a Tk window on this desktop"
            if error.mode == ConfirmationMode.GUI
            else "the client cannot show confirmation forms"
        )
    elif error.status == "declined":
        reason = "the client declined the request and may not have shown a window"
    elif error.status == "cancelled":
        reason = "the client cancelled the confirmation request"
    else:
        reason = "invalid confirmation response"
        if error.detail:
            reason += f": {error.detail}"
    return (
        f"Not applied: {heading}. {reason}. "
        "Direct user confirmation is required. Do not retry unless the user asks.\n"
    )


def _revisions(
    review: RecordReview, request: RevisionReview, project_key: str
) -> Window:
    cards: list[ReviewCard] = []
    panels: list[tuple[str, str, str]] = []
    for revision in request.revisions:
        body, targets = revision.contents, revision.targets
        title = body["title"]
        if not targets:
            operation = f"NEW {body['kind'].upper()}"
            details = review.contents(body)
        elif len(targets) == 1:
            operation = f"EDIT {targets[0]['kind'].upper()}"
            title = review.title(targets[0]["id"])
            details = review.changes(targets[0], body)
        else:
            operation = f"MERGE INTO {body['kind'].upper()}"
            details = (
                "Replaces\n" + review.targets(targets) + "\n\n" + review.contents(body)
            )
        notice = ""
        if start := revision.scheduled_start(request.at):
            notice = (
                f"The previous version remains current until {start}, "
                "unless its own validity ends earlier."
            )
            details += f"\n\n{notice}"
        cards.append(
            ReviewCard(
                proposed=editable_card(body, project_key),
                previous=tuple(editable_card(t, project_key) for t in targets),
                notice=notice,
            )
        )
        panels.append((operation, title, details))
    if len(panels) == 1:
        operation, title, details = panels[0]
    else:
        operation = "UPDATE KNOWLEDGE"
        title = f"{len(panels)} changes together"
        details = "\n\n".join(
            f"{index}. {action} · {name}\n{body}"
            for index, (action, name, body) in enumerate(panels, 1)
        )
    if request.kept:
        unchanged = "Unchanged after review\n" + review.targets(request.kept)
        details += "\n\n" + unchanged
        cards[0] = replace(
            cards[0], notice="\n".join(filter(None, (cards[0].notice, unchanged)))
        )
    return Window(
        text=operation,
        title=title,
        details=details,
        cards=tuple(cards),
    )


def _metadata(change: Change, review: RecordReview) -> Window:
    target = change.targets[0]
    kind = target["kind"].upper()
    title = review.title(target["id"])
    fields = change.fields
    if change.action == "rename_area":
        operation = "RENAME TAG"
        title = f"{fields['area']} → {fields['new_area']}"
        details = "Affected records\n" + review.targets(change.targets)
    else:
        operation = f"{change.action.upper()} {kind}"
        details = review.contents(target)
        if change.action == "delete":
            details += (
                "\n\nAgents will stop receiving this record. History is retained."
            )
        elif change.action == "close":
            details += "\n\nAnswered by  " + review.title(fields["answer_id"])
        elif change.action == "link":
            details += "\n\nLink to  " + review.title(fields["other_id"])
        elif change.action == "not_conflict":
            operation = "DISMISS CONFLICT"
            details += "\n\nDoes not conflict with  " + review.title(fields["other_id"])
    return Window(
        text=operation,
        title=title,
        details=details,
    )
