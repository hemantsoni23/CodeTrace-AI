import hashlib
from difflib import SequenceMatcher
from typing import Protocol

from .schemas import ProvenanceEvidence, RecordedEvent


def content_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


class ProvenanceAdapter(Protocol):
    name: str

    def supported(self) -> bool: ...
    def validate_event(self, raw: dict) -> RecordedEvent: ...
    def normalise_event(self, event: RecordedEvent, **target) -> ProvenanceEvidence: ...


class FixtureAdapter:
    name = "fixture"

    def supported(self):
        return False

    def validate_event(self, raw):
        return RecordedEvent.model_validate(raw)

    def normalise_event(self, event, *, scope, snapshot_hash, before, after):
        status, note = (
            "unmapped",
            "Only exact pre/post snapshots are mapped; edits and moves are not guessed.",
        )
        if scope == "staged":
            note = "Working-tree events do not establish staged provenance."
        elif event.event_kind == "rename":
            note = "Rename identity is unsupported by this contract mapper."
        elif not event.before_hash or not event.after_hash:
            note = "Missing pre/post fingerprints; no line attribution is available."
        elif event.before_hash != content_hash(before) or event.after_hash != content_hash(after):
            note = "Target pre/post fingerprints differ; subsequent edits, moves or undo remain unknown."
        elif before == after:
            status, note = "ambiguous", "No surviving change exists between these snapshots."
        elif (
            max(len(before.encode()), len(after.encode())) > 65536
            or max(len(before.splitlines()), len(after.splitlines())) > 1000
        ):
            note = "Fixture mapping exceeds 64 KiB or 1000 lines per side."
        elif event.range_old is None and event.range_new is None:
            status, note = (
                "exact_file",
                "Exact file transition; no line-level authorship is established.",
            )
        else:
            for kind, old_start, old_end, new_start, new_end in SequenceMatcher(
                None, before.splitlines(), after.splitlines(), autojunk=False
            ).get_opcodes():
                if kind == "equal" or kind != event.event_kind:
                    continue
                old = {"start": old_start + 1, "end": old_end} if old_end > old_start else None
                new = {"start": new_start + 1, "end": new_end} if new_end > new_start else None
                if old == (event.range_old.model_dump() if event.range_old else None) and new == (
                    event.range_new.model_dump() if event.range_new else None
                ):
                    status, note = (
                        "exact_hunk",
                        "Exact transition and operation/ranges match; hashes alone do not prove authorship.",
                    )
                    break
            else:
                status, note = (
                    "ambiguous",
                    "Claimed operation/ranges do not match a unique exact changed hunk.",
                )
        return ProvenanceEvidence(
            event=event,
            origin="fixture",
            scope=scope,
            snapshot_hash=snapshot_hash,
            mapping_status=status,
            notes=[note, "Synthetic fixture evidence is never recorded_ai attribution."],
        )


def changed_ranges(lines):
    ranges = []
    for line in sorted(set(lines)):
        if ranges and line == ranges[-1]["end"] + 1:
            ranges[-1]["end"] = line
        else:
            ranges.append(dict(start=line, end=line))
    return ranges


def resolve_ranges(added, labels):
    output = []
    for changed in changed_ranges(added):
        boundaries = {changed["start"], changed["end"] + 1}
        for label in labels:
            span = label["range"]
            if span:
                boundaries.update(
                    (
                        max(changed["start"], min(changed["end"] + 1, span["start"])),
                        max(changed["start"], min(changed["end"] + 1, span["end"] + 1)),
                    )
                )
        points = sorted(boundaries)
        for start, stop in zip(points, points[1:]):
            matches = [
                label
                for label in labels
                if not label["range"] or label["range"]["start"] <= start <= label["range"]["end"]
            ]
            kinds = {label["label"] for label in matches}
            output.append(
                dict(
                    start=start,
                    end=stop - 1,
                    source_attribution=next(iter(kinds)) if len(kinds) == 1 else "unknown",
                    status="conflicting"
                    if len(kinds) > 1
                    else "user_labelled"
                    if kinds
                    else "unknown",
                    label_ids=[label["id"] for label in matches],
                )
            )
            if len(output) > 200:
                return (
                    [],
                    "unknown",
                    "unknown",
                    [
                        "Changed-range resolution exceeded 200 segments; attribution remains unknown."
                    ],
                )
    kinds = {item["source_attribution"] for item in output}
    status = (
        "conflicting"
        if any(item["status"] == "conflicting" for item in output)
        else "partial"
        if "unknown" in kinds and len(kinds) > 1
        else "mixed_labels"
        if len(kinds) > 1
        else "user_labelled"
        if kinds and kinds != {"unknown"}
        else "unknown"
    )
    return output, next(iter(kinds)) if len(kinds) == 1 else "unknown", status, []
