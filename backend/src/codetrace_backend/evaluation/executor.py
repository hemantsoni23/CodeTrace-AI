from .. import __version__
from ..errors import ServiceError
from .datasets import load_dataset
from .runner import run_dataset
from .scoring import MATCHING_POLICY


class EvaluationExecutor:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def outcome(report, stopping):
        outcomes = {
            "completed": ("completed", None, None),
            "cancelled": ("cancelled", None, None),
            "timed_out": (
                "failed",
                "EVALUATION_TIMEOUT",
                "The evaluation deadline expired; inspect the saved partial report.",
            ),
            "completed_with_errors": (
                "failed",
                "EVALUATION_CASE_FAILED",
                "Some evaluation cases failed; inspect the saved report.",
            ),
        }
        status, code, message = outcomes[report["status"]]
        if stopping:
            status, code, message = (
                "interrupted",
                "SERVICE_STOPPED",
                "Service stopped before evaluation completed. Retry explicitly.",
            )
        return dict(status=status, error_code=code, error_message=message)

    def run(self, job, cancel):
        try:
            dataset, digest = load_dataset(job["options"]["dataset_id"])
        except ServiceError as error:
            raise ServiceError(
                "EVALUATION_DATASET_CHANGED",
                "The pinned dataset is unavailable in this installation. Start a new evaluation explicitly.",
                409,
            ) from error
        if digest != job["dataset_sha256"] or dataset.version != job["dataset"]["version"]:
            raise ServiceError(
                "EVALUATION_DATASET_CHANGED",
                "The bundled dataset changed after submission. Start a new evaluation explicitly.",
                409,
            )
        if job["backend_version"] != __version__ or job["matching_policy"] != MATCHING_POLICY:
            raise ServiceError(
                "EVALUATION_CONFIGURATION_CHANGED",
                "The evaluator version changed after submission. Retry explicitly with the installed evaluator.",
                409,
            )
        report = run_dataset(
            dataset,
            digest,
            job["options"]["split"],
            timeout_seconds=job["options"]["timeout_seconds"],
            cancel=cancel,
            progress=lambda processed, total: self.store.progress(job["id"], processed, total),
            model_options=job["options"] if job["options"]["provider"] == "local_model" else None,
            case_ids=job["options"]["case_ids"],
        )
        report["id"] = job["id"]
        return report
