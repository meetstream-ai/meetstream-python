"""Anonymous usage telemetry (PostHog). OFF by default.

Turn it on with ``MEETSTREAM_TELEMETRY=1`` (or ``true`` / ``on``) or
``MeetStream(telemetry=True)``. ``DO_NOT_TRACK=1`` always turns it off.

When on, the SDK sends one ``sdk_request`` event per resource method per
process (for example the first ``bots.create``), with only the SDK and runtime
versions, the OS, the method name and the status class. It never sends request
or response bodies, URLs, ids, API keys, meeting links, transcripts or headers.
The send runs on a daemon thread with a 2 second timeout and never raises.
"""
from __future__ import annotations

import functools
import getpass
import hashlib
import inspect
import json
import os
import platform
import socket
import sys
import threading
import urllib.request
from typing import Any, Dict, Optional, Set, TypeVar

from ._version import __version__

#: The PostHog project's public key (write-only, safe to ship).
KEY = "phc_oFCXdmvQVdgxSwQoCG2GCwupkmt3UqGovj4feMp5ZuCq"
#: PostHog capture endpoint. A module attribute so tests can point it elsewhere.
ENDPOINT = "https://us.i.posthog.com/capture/"
TIMEOUT = 2.0

_sent: Set[str] = set()
_lock = threading.Lock()

T = TypeVar("T")


def _env_in(name: str, values: tuple) -> bool:
    return os.environ.get(name, "").strip().lower() in values


def enabled(option: Optional[bool] = None) -> bool:
    """Whether events may be sent. ``option`` is the client's ``telemetry`` argument.

    Inside pytest it stays off unless ``MEETSTREAM_TELEMETRY_TEST`` is set, so
    test suites never send events by accident.
    """
    if _env_in("DO_NOT_TRACK", ("1", "true", "yes", "on")):
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("MEETSTREAM_TELEMETRY_TEST"):
        return False
    return option is True or _env_in("MEETSTREAM_TELEMETRY", ("1", "true", "on"))


def anon_id() -> str:
    """The same hash of host, user and home directory the CLI uses."""
    try:
        try:
            user = getpass.getuser()
        except Exception:
            user = ""
        raw = "{}|{}|{}".format(socket.gethostname(), user, os.path.expanduser("~"))
        return "anon_" + hashlib.sha256(raw.encode()).hexdigest()[:16]
    except Exception:
        return "anon_unknown"


def status_class(status: Optional[int]) -> Optional[str]:
    """``2xx`` / ``4xx`` / ``5xx`` for an HTTP status, otherwise None."""
    if not isinstance(status, int) or not 200 <= status <= 599:
        return None
    return "{}xx".format(status // 100)


def event_properties(method: str, status: str) -> Dict[str, str]:
    """The event properties. Only these keys are ever sent."""
    return {
        "$lib": "meetstream-sdk-python",
        "sdk": "python",
        "sdk_version": __version__,
        "runtime_version": platform.python_version(),
        "os": sys.platform,
        "method": method,
        "status_class": status,
    }


def _post(body: bytes) -> None:
    """POST one event. Runs on the daemon thread; swallows every error."""
    try:
        req = urllib.request.Request(
            ENDPOINT, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310 - fixed https endpoint
            resp.read(0)
    except Exception:
        pass


def send(method: str, status: str) -> None:
    """Send one event on a daemon thread without waiting for it. Never raises."""
    try:
        body = json.dumps(
            {
                "api_key": KEY,
                "event": "sdk_request",
                "distinct_id": anon_id(),
                "properties": event_properties(method, status),
            }
        ).encode()
        threading.Thread(target=_post, args=(body,), name="meetstream-telemetry", daemon=True).start()
    except Exception:
        pass


def _record(method: str, status: Optional[int]) -> None:
    cls = status_class(status)
    if cls is None:
        return
    with _lock:
        if method in _sent:
            return
        _sent.add(method)
    send(method, cls)


def _status_of(exc: BaseException) -> Optional[int]:
    status = getattr(exc, "status", None)
    return status if isinstance(status, int) else None


class _Tracked:
    """Wraps a resource so the first call of each public method records one event."""

    def __init__(self, target: Any, name: str) -> None:
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "_name", name)

    def __getattr__(self, attr: str) -> Any:
        value = getattr(self._target, attr)
        if attr.startswith("_") or not callable(value):
            return value
        method = "{}.{}".format(self._name, attr)

        if inspect.iscoroutinefunction(value):

            @functools.wraps(value)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                try:
                    result = await value(*args, **kwargs)
                except Exception as exc:
                    _record(method, _status_of(exc))
                    raise
                _record(method, 200)
                return result

            return async_wrapper

        @functools.wraps(value)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                result = value(*args, **kwargs)
            except Exception as exc:
                _record(method, _status_of(exc))
                raise
            _record(method, 200)
            return result

        return wrapper

    def __setattr__(self, attr: str, value: Any) -> None:
        setattr(self._target, attr, value)

    def __repr__(self) -> str:
        return repr(self._target)


def track(resource: T, name: str, on: bool) -> T:
    """Return ``resource`` unchanged when telemetry is off, else a tracking wrapper."""
    return _Tracked(resource, name) if on else resource  # type: ignore[return-value]


def _reset() -> None:
    """Test helper: forget which methods were already sent."""
    with _lock:
        _sent.clear()
