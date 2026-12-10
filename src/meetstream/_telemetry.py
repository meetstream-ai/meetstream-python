"""Anonymous usage telemetry (PostHog). OFF by default.

Turn it on with ``MEETSTREAM_TELEMETRY=1`` (or ``true`` / ``on``) or
``MeetStream(telemetry=True)``. ``DO_NOT_TRACK=1`` always turns it off.

When on, the SDK sends one ``sdk_request`` event per resource method per
process (for example the first ``bots.create``), with only the SDK and runtime
versions, the OS, the method name, the status class, the HTTP status, whether
the call succeeded, a coarse error type, the duration and a random per-client
trace id. Every value is checked against a fixed allow-list before it is sent;
anything else becomes ``other`` / ``unknown``. It never sends request or
response bodies, URLs, ids, API keys, meeting links, transcripts, headers or
error messages. The send runs on a daemon thread with a 2 second timeout and
never raises.

``send`` itself sends nothing unless telemetry is on (the environment variable,
or a client built with ``telemetry=True``). It also stays off under test and
fuzz runners and in CI. So a tool that imports the package and calls ``send``
with made-up values sends nothing.
"""
from __future__ import annotations

import contextvars
import functools
import getpass
import hashlib
import inspect
import json
import os
import platform
import re
import secrets
import socket
import sys
import threading
import time
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple, TypeVar

from ._errors import ConnectionError as MSConnectionError
from ._errors import TimeoutError as MSTimeoutError
from ._version import __version__

#: The PostHog project's public key (write-only, safe to ship).
KEY = "phc_oFCXdmvQVdgxSwQoCG2GCwupkmt3UqGovj4feMp5ZuCq"
#: PostHog capture endpoint. A module attribute so tests can point it elsewhere.
ENDPOINT = "https://us.i.posthog.com/capture/"
TIMEOUT = 2.0

_sent: Set[str] = set()
_lock = threading.Lock()
#: True once a client was built with telemetry on (the ``telemetry`` argument).
_opted_in = False
#: Test and fuzz runners. When one is loaded, the process is not real SDK use.
_TEST_MODULES = ("pytest", "hypothesis", "atheris")

T = TypeVar("T")

#: The SDK's own resource methods. ``method`` is always one of these as
#: ``resource.method``, or ``other``. Never built from caller input.
_METHODS: Dict[str, Tuple[str, ...]] = {
    "bots": (
        "audio", "audio_streams", "chats", "create", "delete_data", "detail", "get", "list",
        "lower_hand", "participants", "pause_recording", "raise_hand", "recording_streams",
        "remove", "resume_recording", "screenshot", "screenshots", "send_command", "send_image",
        "send_message", "speaker_timeline", "status", "stop_status", "summary", "update_mia",
        "video", "wait_for_audio", "wait_for_video",
    ),
    "transcripts": ("get", "get_by_bot", "list_for_bot", "transcribe_bot_audio", "wait_for"),
    "calendar": (
        "auto_schedule_settings", "connect_google", "connect_outlook", "delete_connection",
        "delete_scheduled_bot", "disable_auto_schedule", "disconnect", "enable_auto_schedule",
        "events", "get_connection", "list", "list_connections", "list_scheduled_bots",
        "reschedule_bot", "schedule_event", "toggle_recurrence", "unschedule_event",
    ),
    "mia": ("check_local_agent", "create", "delete", "get", "list", "update", "update_live"),
    "google_logins": (
        "create", "create_domain", "delete", "delete_domain", "get", "get_domain", "list",
        "list_domains", "update", "update_domain",
    ),
    "teams_logins": (
        "create", "create_domain", "delete", "delete_domain", "get", "get_domain", "list",
        "list_domains", "update", "update_domain",
    ),
    "zoom": ("authorize_url", "create_connection", "delete_connection", "get_connection", "list_connections"),
    "storage": ("delete", "get", "set"),
    "zoom_rtms": ("create", "get", "leave"),
    "meeting_direct_connect": ("create", "get", "leave"),
    "billing": ("balance",),
}
KNOWN_METHODS = frozenset("{}.{}".format(r, m) for r, ms in _METHODS.items() for m in ms)
STATUS_CLASSES = frozenset({"2xx", "3xx", "4xx", "5xx", "network", "timeout"})
ERROR_TYPES = frozenset({"auth", "not_found", "validation", "rate_limited", "server", "network", "timeout", "unknown"})
_TRACE_ID = re.compile(r"[0-9a-f]{16}")
_MAX_DURATION_MS = 24 * 60 * 60 * 1000

#: Set by a tracked call; the transport writes each HTTP status into it so the
#: event can carry the last one. ``None`` (no tracked call) makes it a no-op.
_response: "contextvars.ContextVar[Optional[List[int]]]" = contextvars.ContextVar(
    "meetstream_telemetry_response", default=None
)


def _env_in(name: str, values: tuple) -> bool:
    return os.environ.get(name, "").strip().lower() in values


def enabled(option: Optional[bool] = None) -> bool:
    """Whether events may be sent. ``option`` is the client's ``telemetry`` argument.

    Under a test or fuzz runner and in CI it stays off unless
    ``MEETSTREAM_TELEMETRY_TEST`` is set, so test suites never send events by
    accident.
    """
    if _env_in("DO_NOT_TRACK", ("1", "true", "yes", "on")):
        return False
    if _under_test():
        return False
    return option is True or _env_in("MEETSTREAM_TELEMETRY", ("1", "true", "on"))


def _under_test() -> bool:
    """True in a test or fuzz run, or in CI, unless ``MEETSTREAM_TELEMETRY_TEST`` is set."""
    if os.environ.get("MEETSTREAM_TELEMETRY_TEST"):
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") or _env_in("CI", ("1", "true", "yes", "on")):
        return True
    return any(name in sys.modules for name in _TEST_MODULES)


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


def new_trace_id() -> str:
    """A random 16-hex-character id for one client instance."""
    return secrets.token_hex(8)


def note_status(status: int) -> None:
    """Called by the transport with each HTTP status. A no-op outside a tracked call."""
    holder = _response.get()
    if holder is not None:
        holder[:] = [status]


def _http_status(value: Any) -> Optional[int]:
    if isinstance(value, int) and not isinstance(value, bool) and 100 <= value <= 599:
        return value
    return None


def _error_type_for_status(status: int) -> str:
    if status in (401, 403):
        return "auth"
    if status == 404:
        return "not_found"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "server"
    if 400 <= status < 500:
        return "validation"
    return "unknown"


def _outcome(exc: Optional[BaseException], last_status: Optional[int]) -> Tuple[str, bool, str, Optional[int]]:
    """``(status_class, ok, error_type, http_status)`` for a finished call.

    Built from the HTTP status and the exception class only, never from the
    exception message.
    """
    if exc is None:
        return status_class(last_status) or "2xx", True, "", _http_status(last_status)
    status = _http_status(_status_of(exc))
    if status is not None:
        return status_class(status) or "unknown", False, _error_type_for_status(status), status
    if isinstance(exc, MSTimeoutError):
        return "timeout", False, "timeout", None
    if isinstance(exc, MSConnectionError):
        return "network", False, "network", None
    if isinstance(exc, (ValueError, TypeError)):
        return "unknown", False, "validation", None
    return "unknown", False, "unknown", None


def event_properties(
    method: str,
    status: str,
    *,
    ok: Optional[bool] = None,
    duration_ms: Any = None,
    error_type: Any = "",
    http_status: Any = None,
    trace_id: Any = "",
) -> Dict[str, Any]:
    """The event properties. Only these keys are ever sent, and every value is
    checked against an allow-list: an unknown ``method`` becomes ``other``, an
    unknown ``status_class`` or ``error_type`` becomes ``unknown``, a bad
    duration becomes 0, a bad trace id becomes empty and a bad HTTP status is
    left out.
    """
    status = status if isinstance(status, str) and status in STATUS_CLASSES else "unknown"
    if not isinstance(ok, bool):
        ok = status == "2xx"
    if ok:
        error_type = ""
    elif not (isinstance(error_type, str) and error_type in ERROR_TYPES):
        error_type = "unknown"
    duration = 0
    if isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool) and duration_ms == duration_ms:
        duration = int(min(max(duration_ms, 0), _MAX_DURATION_MS))
    props: Dict[str, Any] = {
        "$lib": "meetstream-sdk-python",
        "sdk": "python",
        "sdk_version": __version__,
        "runtime_version": platform.python_version(),
        "os": sys.platform,
        "method": method if isinstance(method, str) and method in KNOWN_METHODS else "other",
        "status_class": status,
        "ok": ok,
        "error_type": error_type,
        "duration_ms": duration,
        "trace_id": trace_id if isinstance(trace_id, str) and _TRACE_ID.fullmatch(trace_id) else "",
    }
    code = _http_status(http_status)
    if code is not None:
        props["http_status"] = code
    return props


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


def send(method: str, status: str, **trace: Any) -> None:
    """Send one event on a daemon thread without waiting for it. Never raises.

    ``trace`` takes the keyword arguments of :func:`event_properties`; every
    value is validated there, so nothing outside the allow-list is sent.
    Sends nothing unless telemetry is on (see :func:`enabled`).
    """
    try:
        if not enabled(_opted_in or None):
            return
        body = json.dumps(
            {
                "api_key": KEY,
                "event": "sdk_request",
                "distinct_id": anon_id(),
                "properties": event_properties(method, status, **trace),
            }
        ).encode()
        threading.Thread(target=_post, args=(body,), name="meetstream-telemetry", daemon=True).start()
    except Exception:
        pass


def _record(
    method: str, started: float, holder: List[int], exc: Optional[BaseException], trace_id: str
) -> None:
    """Send the first call of ``method`` in this process. Never raises."""
    try:
        if method not in KNOWN_METHODS:
            method = "other"
        with _lock:
            if method in _sent:
                return
            _sent.add(method)
        cls, ok, error_type, http_status = _outcome(exc, holder[-1] if holder else None)
        send(
            method,
            cls,
            ok=ok,
            duration_ms=(time.monotonic() - started) * 1000,
            error_type=error_type,
            http_status=http_status,
            trace_id=trace_id,
        )
    except Exception:
        pass


def _status_of(exc: BaseException) -> Optional[int]:
    status = getattr(exc, "status", None)
    return status if isinstance(status, int) else None


class _Tracked:
    """Wraps a resource so the first call of each public method records one event."""

    def __init__(self, target: Any, name: str, trace_id: str = "") -> None:
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_trace_id", trace_id)

    def __getattr__(self, attr: str) -> Any:
        value = getattr(self._target, attr)
        if attr.startswith("_") or not callable(value):
            return value
        # The name comes from the SDK's own list, never from the attribute
        # string: anything not on the list is reported as "other".
        method = "{}.{}".format(self._name, attr)
        if method not in KNOWN_METHODS:
            method = "other"
        trace_id = self._trace_id

        if inspect.iscoroutinefunction(value):

            @functools.wraps(value)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                holder: List[int] = []
                token = _response.set(holder)
                started = time.monotonic()
                try:
                    result = await value(*args, **kwargs)
                except Exception as exc:
                    _record(method, started, holder, exc, trace_id)
                    raise
                finally:
                    _response.reset(token)
                _record(method, started, holder, None, trace_id)
                return result

            return async_wrapper

        @functools.wraps(value)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            holder: List[int] = []
            token = _response.set(holder)
            started = time.monotonic()
            try:
                result = value(*args, **kwargs)
            except Exception as exc:
                _record(method, started, holder, exc, trace_id)
                raise
            finally:
                _response.reset(token)
            _record(method, started, holder, None, trace_id)
            return result

        return wrapper

    def __setattr__(self, attr: str, value: Any) -> None:
        setattr(self._target, attr, value)

    def __repr__(self) -> str:
        return repr(self._target)


def track(resource: T, name: str, on: bool, trace_id: str = "") -> T:
    """Return ``resource`` unchanged when telemetry is off, else a tracking wrapper."""
    global _opted_in
    if on:
        _opted_in = True
    return _Tracked(resource, name, trace_id) if on else resource  # type: ignore[return-value]


def _reset() -> None:
    """Test helper: forget which methods were already sent."""
    global _opted_in
    with _lock:
        _sent.clear()
    _opted_in = False
