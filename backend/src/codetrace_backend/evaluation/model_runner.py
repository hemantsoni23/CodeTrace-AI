import asyncio
import tempfile
from pathlib import Path

from ..context_models import ContextOptions
from ..errors import ServiceError
from ..indexing.builder import IndexBuilder
from ..indexing.schemas import IndexCreate
from ..indexing.store import IndexStore
from ..providers import LocalModelProvider
from ..repositories import RepositoryService
from ..review_context import ReviewContext
from ..schemas import LocalModelOptions, RepositoryCreate
from ..storage import Database


def prepare_context(root, snapshot, context, budget, cancel, check):
    if context.mode != "related":
        return ReviewContext(None, None).prepare(None, snapshot, context, budget, cancel)
    # Retrieval uses only this case's tracked synthetic files, in a disposable database.
    with tempfile.TemporaryDirectory(prefix="codetrace-eval-index-") as temporary:
        database = Database(Path(temporary) / "index.sqlite3")
        database.initialise()
        repositories = RepositoryService(database)
        record = database.register(
            repositories.registration(RepositoryCreate(root=str(root), trusted=True)), False
        )
        store = IndexStore(database)
        options = IndexCreate().model_dump(mode="json")
        options["limits"].update(
            max_files=5, max_file_bytes=65536, max_total_bytes=327680, timeout_seconds=15
        )
        store.create(record, options, None, "synthetic-evaluation")
        job = store.claim()
        result = IndexBuilder(store, repositories).build(job, cancel)
        check()
        store.finish(job["id"], "completed", result=result)
        return ReviewContext(store, repositories).prepare(
            record["id"], snapshot, context, budget, cancel
        )


def review_case(root, snapshot, options, cancel, check, remaining):
    model = LocalModelOptions.model_validate(options["local_model"])
    context = ContextOptions.model_validate(options["context"])
    prepared = prepare_context(root, snapshot, context, model.max_context_bytes, cancel, check)
    check()

    async def execute():
        async def stage(_):
            check()

        try:
            async with asyncio.timeout(remaining()):
                return await LocalModelProvider(model).review(snapshot, cancel, stage, prepared)
        except TimeoutError as error:
            raise ServiceError(
                "EVALUATION_TIMEOUT", "The total evaluation deadline expired."
            ) from error

    return asyncio.run(execute())
