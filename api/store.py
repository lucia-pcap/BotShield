# Remembers which JTIs have already been used. In memory for now, later in Redis
import threading
import time


# -------- Private globals --------
# 1. dictionary: {jti: exp}. Once exp has passed, the jti is forgotten
_used: dict[str, float] = {}
# 2. lock: avoids race conditions, since FastAPI runs each request in its own thread
_lock = threading.Lock()


def _purge_expired_unlocked(now: float) -> int:
    """Deletes expired jtis. The caller must hold _lock."""
    expired = [jti for jti, exp in _used.items() if exp <= now]
    for jti in expired:
        del _used[jti]
    return len(expired)


def check_and_mark(jti: str, exp: float, now: float | None = None) -> bool:
    """
    Marks a jti as used if it had not been used before.

    Params:
        jti: token identifier, already verified by security.tokens
        exp: token expiry (unix seconds); the jti is kept until then
        now: current time, only for tests (default: time.time())
    Returns:
        True on first use, False if the jti had already been used
    """
    if now is None:
        now = time.time()
    with _lock:
        _purge_expired_unlocked(now)
        if jti in _used:
            return False
        _used[jti] = exp
        return True


def purge_expired(now: float | None = None) -> int:
    """
    Forgets the jtis whose token has already expired.

    Params:
        now: current time, only for tests (default: time.time())
    Returns:
        number of jtis deleted
    """
    if now is None:
        now = time.time()
    with _lock:
        return _purge_expired_unlocked(now)


def clear() -> None:
    """Forgets every jti. Only for tests."""
    with _lock:
        _used.clear()
