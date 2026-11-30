import secrets
import time
from collections import defaultdict

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .config import get_config

_hasher = (
    PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    if get_config().env == "test"
    else PasswordHasher()
)
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        # always run a verify so unknown users take the same time as wrong passwords
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and bool(password_hash)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_config().secret_key, salt="session")


def make_session(user_id: int, mfa: bool) -> tuple[str, str]:
    csrf = secrets.token_urlsafe(24)
    return _serializer().dumps({"uid": user_id, "mfa": mfa, "csrf": csrf, "iat": time.time()}), csrf


def read_session(token: str | None) -> dict | None:
    if not token:
        return None
    try:
        return _serializer().loads(token, max_age=get_config().session_hours * 3600)
    except (BadSignature, SignatureExpired):
        return None


class LoginThrottle:
    """5 failures in 15 minutes locks that email + client for the rest of the window."""

    def __init__(self, limit: int = 5, window: int = 900):
        self.limit, self.window = limit, window
        self.fails: dict[str, list[float]] = defaultdict(list)

    def _recent(self, key: str) -> list[float]:
        cutoff = time.time() - self.window
        self.fails[key] = [t for t in self.fails[key] if t > cutoff]
        return self.fails[key]

    def blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.limit

    def record_failure(self, key: str) -> None:
        self._recent(key).append(time.time())

    def reset(self, key: str) -> None:
        self.fails.pop(key, None)


throttle = LoginThrottle()
