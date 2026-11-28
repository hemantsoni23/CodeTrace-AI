import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .config import Settings
from .errors import ServiceError

COOKIE_NAME = "codetrace_session"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class BrowserSession:
    csrf_token: str = field(repr=False)
    expires_at: float


class AuthManager:
    def __init__(self, token: str, settings: Settings, clock: Callable[[], float] = time.monotonic):
        self._token_digest = digest(token)
        self.settings = settings
        self._clock = clock
        self.sessions: dict[str, BrowserSession] = {}

    def valid_token(self, value: str) -> bool:
        return hmac.compare_digest(digest(value), self._token_digest)

    def issue_session(self, previous: str | None = None) -> tuple[str, BrowserSession]:
        current = self._clock()
        self.sessions = {
            key: session for key, session in self.sessions.items() if session.expires_at > current
        }
        if previous:
            self.sessions.pop(digest(previous), None)
        if len(self.sessions) >= self.settings.max_sessions:
            raise ServiceError(
                "SESSION_LIMIT",
                "The local session limit was reached. Sign out or wait for expiry.",
                429,
            )
        session_id = secrets.token_urlsafe(32)
        session = BrowserSession(secrets.token_urlsafe(32), current + self.settings.session_ttl)
        self.sessions[digest(session_id)] = session
        return session_id, session

    def session(self, value: str | None) -> BrowserSession:
        session = self.sessions.get(digest(value)) if value else None
        if not session or session.expires_at <= self._clock():
            if value:
                self.sessions.pop(digest(value), None)
            raise ServiceError(
                "UNAUTHENTICATED", "A valid local token or session is required.", 401
            )
        return session

    def revoke(self, value: str) -> None:
        self.sessions.pop(digest(value), None)

    def valid_csrf(self, session: BrowserSession, value: str | None) -> bool:
        return isinstance(value, str) and hmac.compare_digest(
            digest(value), digest(session.csrf_token)
        )
