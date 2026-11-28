import json
import os
from contextlib import contextmanager
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from . import API_VERSION
from .config import Settings
from .errors import ServiceError
from .files import (
    ensure_private_directory,
    load_or_create_token,
    open_private,
    read_private,
    write_runtime,
)


def read_runtime(settings: Settings) -> dict:
    try:
        result = json.loads(read_private(settings.runtime_file))
        if (
            not isinstance(result, dict)
            or type(result.get("api_version")) is not int
            or result["api_version"] != API_VERSION
        ):
            raise ValueError("Unsupported runtime format")
        Settings(settings.data_dir, port=result["port"])
        UUID(result["instance_id"])
        return result
    except (KeyError, TypeError, ValueError) as exc:
        raise ServiceError(
            "INVALID_RUNTIME_FILE",
            "Service discovery data is invalid. Start the service to recreate it.",
        ) from exc


@dataclass
class ServiceInstance:
    settings: Settings
    token: str = field(repr=False)
    instance_id: str
    published: bool = False

    def publish(self) -> None:
        write_runtime(
            self.settings.runtime_file,
            {
                "api_version": API_VERSION,
                "port": self.settings.port,
                "instance_id": self.instance_id,
                "pid": os.getpid(),
            },
        )
        self.published = True

    def remove_discovery(self) -> None:
        if self.published:
            try:
                if read_runtime(self.settings)["instance_id"] == self.instance_id:
                    self.settings.runtime_file.unlink(missing_ok=True)
            except (ServiceError, OSError):
                pass


@contextmanager
def service_instance(settings: Settings):
    if os.name != "posix":
        raise ServiceError(
            "UNSUPPORTED_PLATFORM", "The initial backend supports local macOS/POSIX environments."
        )
    import fcntl

    ensure_private_directory(settings.data_dir)
    descriptor = open_private(settings.lock_file, os.O_RDWR | os.O_CREAT)
    instance = None
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ServiceError(
                "SERVICE_ALREADY_RUNNING",
                "A service already owns this data directory. Use health or stop.",
            ) from exc
        instance = ServiceInstance(
            settings, load_or_create_token(settings.token_file), str(uuid4())
        )
        yield instance
    finally:
        if instance:
            instance.remove_discovery()
        os.close(descriptor)
