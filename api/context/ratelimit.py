# Limits how many requests the same IP or the same sid can make within a time
# window. In memory for now

import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from config import RATE_LIMIT_PER_IP, RATE_LIMIT_PER_SID, RATE_LIMIT_WINDOW # 60,10,60

# same message whether the limit is per IP or per sid
RATE_LIMIT_DETAIL = "too many requests"


class RateLimiter:
    """
    At most 'limit' requests per key in the last 'window' seconds (sliding window).

    Attributes:
        limit: maximum number of requests within the window
        window: window size, in seconds
    """
    # constructor
    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window

        self._hits: dict[str, deque[float]] = {} # {IP or sid: queue of request timestamps}
        self._lock = threading.Lock()

    def _purge_unlocked(self, now: float) -> None:
        """
        Removes keys with no request inside the window. The caller must
        hold the lock
        """
        old = [
            key for key, hits in self._hits.items()
                if not hits or hits[-1] <= now - self.window] # empty queue, or last request outside the window
        for key in old:
            del self._hits[key]

    def hit(self, key: str, now: float | None = None) -> bool:
        """
        Counts one request for this key, if there is still room.

        Params:
            key: who makes the request (an IP or a sid)
            now: current time (default: time.time())
        Returns:
            True if the request may pass, False if the limit has been reached
        """
        if now is None:
            now = time.time()
        with self._lock:
            self._purge_unlocked(now) # drop stale keys
            hits = self._hits.setdefault(key, deque()) # creates the key if it did not exist
            # drops the requests that have already left the window
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def clear(self) -> None:
        """Forgets every key"""
        with self._lock:
            self._hits.clear()


# one limiter per key type, shared by the whole app
ip_limiter = RateLimiter(RATE_LIMIT_PER_IP, RATE_LIMIT_WINDOW)
sid_limiter = RateLimiter(RATE_LIMIT_PER_SID, RATE_LIMIT_WINDOW)


def _too_many_requests() -> HTTPException:
    """
    Builds the 429 error. Retry-After tells the client the maximum number of seconds to wait.

    Returns:
        HTTPException 429 with the Retry-After header
    """
    return HTTPException(
        status_code=429,
        detail=RATE_LIMIT_DETAIL,
        headers={"Retry-After": str(RATE_LIMIT_WINDOW)},
    )


def limit_ip(request: Request) -> None:
    """
    FastAPI dependency: only lets the request through if the IP has not reached the limit.

    Params:
        request: HTTP request; behind Traefik, uvicorn has already put the client's
                 real IP in it (--proxy-headers, see the Dockerfile)
    Raises:
        HTTPException 429: too many requests from this IP
    """
    ip = request.client.host if request.client else "unknown"
    if not ip_limiter.hit(ip):
        raise _too_many_requests()


def limit_sid(sid: str) -> None:
    """
    Only lets the request through if the session has not reached the attempt limit.

    Params:
        sid: SDK session identifier
    Raises:
        HTTPException 429: too many attempts from this session
    """
    if not sid_limiter.hit(sid):
        raise _too_many_requests()
