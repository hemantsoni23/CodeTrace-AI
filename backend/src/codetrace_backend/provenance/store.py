import json
from uuid import uuid4

from ..errors import ServiceError
from ..jobs_store import fingerprint
from ..storage import now
from .schemas import ProvenanceEvidence, SourceLabel

CAPACITY = 500


def require_repository(connection, repository_id):
    if not connection.execute("SELECT 1 FROM repositories WHERE id=?", (repository_id,)).fetchone():
        raise ServiceError("REPOSITORY_NOT_FOUND", "Repository registration was removed.", 404)


class ProvenanceStore:
    def __init__(self, database):
        self.database = database

    def create(self, payload, digest):
        value = payload.model_dump(mode="json")
        key = fingerprint(value)
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            require_repository(connection, value["repository_id"])
            existing = connection.execute(
                "SELECT payload_json FROM provenance_labels WHERE target_key=?", (key,)
            ).fetchone()
            if existing:
                return json.loads(existing[0])
            if (
                connection.execute(
                    "SELECT count(*) FROM provenance_labels WHERE repository_id=?",
                    (value["repository_id"],),
                ).fetchone()[0]
                >= CAPACITY
            ):
                raise ServiceError(
                    "PROVENANCE_LIMIT",
                    "This repository retains 500 labels; remove older labels before adding more.",
                    409,
                )
            value.update(
                id=str(uuid4()), content_hash=digest, created_at=now(), source="user_action"
            )
            value = SourceLabel.model_validate(value).model_dump(mode="json")
            connection.execute(
                "INSERT INTO provenance_labels VALUES(?,?,?,?,?)",
                (
                    value["id"],
                    value["repository_id"],
                    value["snapshot_hash"],
                    key,
                    json.dumps(value),
                ),
            )
            connection.commit()
            return value

    def labels(self, repository_id, limit=50, offset=0, snapshot_hash=None):
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            require_repository(connection, repository_id)
            clause, params = "repository_id=?", [repository_id]
            if snapshot_hash:
                clause += " AND snapshot_hash=?"
                params.append(snapshot_hash)
            total = connection.execute(
                "SELECT count(*) FROM provenance_labels WHERE " + clause, params
            ).fetchone()[0]
            rows = connection.execute(
                "SELECT payload_json FROM provenance_labels WHERE "
                + clause
                + " ORDER BY rowid DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
            return dict(
                repository_id=repository_id,
                items=[json.loads(row[0]) for row in rows],
                total=total,
                limit=limit,
                offset=offset,
            )

    def remove(self, identifier):
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute(
                "DELETE FROM provenance_labels WHERE id=?", (identifier,)
            ).rowcount:
                raise ServiceError("LABEL_NOT_FOUND", "The source label no longer exists.", 404)
            connection.commit()
            return dict(id=identifier, deleted=True)

    def record_fixture(self, evidence: ProvenanceEvidence):
        if evidence.origin != "fixture":
            raise ServiceError(
                "ADAPTER_UNAVAILABLE", "No real adapter is enabled in this checkpoint.", 409
            )
        value = evidence.model_dump(mode="json")
        event = value["event"]
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            require_repository(connection, event["workspace_id"])
            previous = connection.execute(
                "SELECT payload_json FROM provenance_events WHERE id=?", (event["event_id"],)
            ).fetchone()
            if previous:
                if json.loads(previous[0]) != value:
                    raise ServiceError(
                        "EVENT_CONFLICT",
                        "Event identifier is already bound to other evidence.",
                        409,
                    )
                return value
            if (
                connection.execute(
                    "SELECT count(*) FROM provenance_events WHERE repository_id=?",
                    (event["workspace_id"],),
                ).fetchone()[0]
                >= CAPACITY
            ):
                raise ServiceError("PROVENANCE_LIMIT", "Fixture event capacity reached.", 409)
            connection.execute(
                "INSERT INTO provenance_events VALUES(?,?,?,?)",
                (
                    event["event_id"],
                    event["workspace_id"],
                    value["snapshot_hash"],
                    json.dumps(value),
                ),
            )
            connection.commit()
        return value

    def events(self, repository_id, snapshot_hash):
        with self.database.connection() as connection:
            return [
                json.loads(row[0])
                for row in connection.execute(
                    "SELECT payload_json FROM provenance_events WHERE repository_id=? AND snapshot_hash=? ORDER BY rowid",
                    (repository_id, snapshot_hash),
                )
            ]
