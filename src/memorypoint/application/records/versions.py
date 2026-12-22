"""Store complete approved versions and the metadata needed for earlier views."""

from memorypoint.domain.knowledge import Lifecycle
from memorypoint.domain.knowledge.related import with_initial_review
from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.records.models import Record
from memorypoint.domain.records.transitions import Transition
from memorypoint.domain.records.versions import Revision
from memorypoint.domain.workspace.models import Store
from memorypoint.interfaces.storage.records import publish_records

from .identities import new_id


def publish(
    store: Store,
    records: list[Record],
    revisions: list[Revision],
    producer: str | None,
    change: Transition,
    evidence: dict[str, JSONValue] | None,
) -> list[Record]:
    """Commit a confirmed set under one lock, timestamp and recovery journal."""
    current = {record["id"]: record for record in records}
    taken = {identity.partition("~")[2] for identity in current}
    created: list[Record] = []
    retired: list[Record] = []
    for revision in revisions:
        record = revision.contents
        suffix = new_id(record["kind"], record["title"], taken)
        taken.add(suffix)
        identity = store.name + "~" + suffix
        saved = revision.create(identity, producer, change, evidence)
        created.append(saved)
        current[identity] = saved
        for target in revision.targets:
            previous = change.replace(target, identity)
            retired.append(previous)
            current[target["id"]] = previous
    # Each new record must see the final versions of its peers.
    lifecycle = Lifecycle(current.values(), change.at)
    created = [with_initial_review(record, lifecycle) for record in created]
    publish_records(store, [*created, *retired])
    return created
