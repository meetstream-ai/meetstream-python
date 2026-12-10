"""User-Agent and opt-in telemetry (1.5.1).

No event leaves the machine: every test replaces the sender with a recorder
or points the endpoint at a closed local port.
"""
from __future__ import annotations

import platform
import sys
import threading

import httpx
import pytest

import meetstream
from meetstream import AsyncMeetStream, MeetStream, NotFoundError, USER_AGENT, __version__
from meetstream import _telemetry

EXPECTED_UA = "meetstream-sdk/{} python/{} ({})".format(__version__, platform.python_version(), sys.platform)
REAL_SEND = _telemetry.send
ALLOWED = {
    "$lib", "sdk", "sdk_version", "runtime_version", "os", "method", "status_class",
    "ok", "error_type", "duration_ms", "trace_id", "http_status",
}


def make_client(body=None, status=200, cls=MeetStream, **kwargs):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status, json=body if body is not None else [])

    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(transport=transport) if cls is AsyncMeetStream else httpx.Client(transport=transport)
    return cls("ms_test", http_client=http, max_retries=0, **kwargs), calls


@pytest.fixture
def events(monkeypatch):
    """Clean telemetry env, a recorder in place of the network, fresh dedupe state."""
    for name in ("MEETSTREAM_TELEMETRY", "DO_NOT_TRACK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MEETSTREAM_TELEMETRY_TEST", "1")
    sent = []
    monkeypatch.setattr(_telemetry, "send", lambda method, status, **trace: sent.append((method, status)))
    _telemetry._reset()
    yield sent
    _telemetry._reset()


def test_version_single_source():
    from importlib import metadata

    assert meetstream.__version__ == metadata.version("meetstream-sdk")


def test_user_agent_has_version_python_and_platform():
    assert USER_AGENT == EXPECTED_UA
    client, calls = make_client()
    client.bots.list()
    assert calls[0].headers["user-agent"] == EXPECTED_UA


def test_caller_user_agent_still_wins():
    client, calls = make_client(default_headers={"User-Agent": "my-app/2"})
    client.bots.list()
    assert calls[0].headers.get_list("user-agent") == ["my-app/2"]
    client, calls = make_client()
    client.bots.list(headers={"user-agent": "my-app/3"})
    assert calls[0].headers.get_list("user-agent") == ["my-app/3"]


def test_off_by_default_no_network_call(events, monkeypatch):
    posts = []
    monkeypatch.setattr(_telemetry, "_post", lambda body: posts.append(body))
    client, _ = make_client()
    client.bots.list()
    assert events == [] and posts == []
    assert not isinstance(client.bots, _telemetry._Tracked)


def test_off_inside_pytest_without_test_flag(events, monkeypatch):
    monkeypatch.delenv("MEETSTREAM_TELEMETRY_TEST")
    monkeypatch.setenv("MEETSTREAM_TELEMETRY", "1")
    client, _ = make_client(telemetry=True)
    client.bots.list()
    assert events == []


@pytest.mark.parametrize("value", ["1", "true", "on", "TRUE"])
def test_env_var_turns_it_on(events, monkeypatch, value):
    monkeypatch.setenv("MEETSTREAM_TELEMETRY", value)
    client, _ = make_client()
    client.bots.list()
    assert events == [("bots.list", "2xx")]


def test_option_turns_it_on(events):
    client, _ = make_client(body={"bot_id": "b1"}, telemetry=True)
    client.bots.create({"meeting_link": "https://meet.google.com/qhv-rnzw-ktp"})
    assert events == [("bots.create", "2xx")]


async def test_option_turns_it_on_async(events):
    client, _ = make_client(cls=AsyncMeetStream, telemetry=True, status=500, body={"message": "x"})
    with pytest.raises(meetstream.ServerError):
        await client.bots.list()
    assert events == [("bots.list", "5xx")]


def test_do_not_track_wins(events, monkeypatch):
    monkeypatch.setenv("MEETSTREAM_TELEMETRY", "1")
    monkeypatch.setenv("DO_NOT_TRACK", "1")
    client, _ = make_client(telemetry=True)
    client.bots.list()
    assert events == []


def test_properties_are_only_the_allowed_keys(monkeypatch):
    # send() sends only with telemetry on, so the test opts in.
    monkeypatch.delenv("DO_NOT_TRACK", raising=False)
    monkeypatch.setenv("MEETSTREAM_TELEMETRY", "1")
    monkeypatch.setenv("MEETSTREAM_TELEMETRY_TEST", "1")
    monkeypatch.setattr(_telemetry, "anon_id", lambda: "anon_0123456789abcdef")
    bodies = []
    monkeypatch.setattr(_telemetry, "_post", lambda body: bodies.append(body))
    started = []
    real_thread = threading.Thread

    def fake_thread(*args, **kwargs):
        t = real_thread(*args, **kwargs)
        started.append(t)
        return t

    monkeypatch.setattr(_telemetry.threading, "Thread", fake_thread)
    _telemetry.send(
        "bots.detail", "4xx", ok=False, duration_ms=12.7, error_type="not_found",
        http_status=404, trace_id="0123456789abcdef",
    )
    started[0].join(1)
    assert started[0].daemon is True
    import json

    payload = json.loads(bodies[0])
    assert set(payload) == {"api_key", "event", "distinct_id", "properties"}
    assert payload["event"] == "sdk_request"
    assert set(payload["properties"]) == ALLOWED
    assert payload["properties"] == {
        "$lib": "meetstream-sdk-python",
        "sdk": "python",
        "sdk_version": __version__,
        "runtime_version": platform.python_version(),
        "os": sys.platform,
        "method": "bots.detail",
        "status_class": "4xx",
        "ok": False,
        "error_type": "not_found",
        "duration_ms": 12,
        "trace_id": "0123456789abcdef",
        "http_status": 404,
    }


def test_no_ids_or_keys_in_the_event(events):
    client, _ = make_client(status=404, body={"message": "nope"}, telemetry=True)
    with pytest.raises(NotFoundError):
        client.bots.detail("bot_secret_123")
    assert events == [("bots.detail", "4xx")]


def test_anon_id_shape():
    assert _telemetry.anon_id().startswith("anon_")
    assert len(_telemetry.anon_id()) == len("anon_") + 16


def test_dedupe_once_per_method_per_process(events):
    client, _ = make_client(telemetry=True)
    client.bots.list()
    client.bots.list()
    client.bots.status("b1")
    other, _ = make_client(telemetry=True)
    other.bots.list()
    assert sorted(events) == [("bots.list", "2xx"), ("bots.status", "2xx")]


def test_failing_endpoint_does_not_raise(monkeypatch):
    monkeypatch.setattr(_telemetry, "ENDPOINT", "http://127.0.0.1:9/capture/")
    monkeypatch.setattr(_telemetry, "TIMEOUT", 0.5)
    _telemetry._post(b"{}")  # connection refused, swallowed
    monkeypatch.setattr(_telemetry, "ENDPOINT", "not a url")
    _telemetry._post(b"{}")
    _telemetry.send("bots.get", "2xx")  # background thread, returns at once


def test_failing_sender_does_not_break_the_call(events, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("thread start failed")

    monkeypatch.setattr(_telemetry, "send", REAL_SEND)
    monkeypatch.setattr(_telemetry.threading, "Thread", boom)
    client, _ = make_client(telemetry=True)
    assert client.bots.list() == []


# ---- Allow-listed values and trace fields (MS-2675) ----

import http.server
import json
import re


class _CaptureHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 - http.server naming
        size = int(self.headers.get("Content-Length", 0))
        self.server.bodies.append(json.loads(self.rfile.read(size)))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_args):
        pass


class _InlineThread:
    """Runs the sender at start() so the event has arrived when the call returns."""

    def __init__(self, target=None, args=(), **_kwargs):
        self._target, self._args = target, args

    def start(self):
        self._target(*self._args)


@pytest.fixture
def captured(monkeypatch):
    """The real sender, posting to a local capture server instead of PostHog."""
    for name in ("MEETSTREAM_TELEMETRY", "DO_NOT_TRACK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MEETSTREAM_TELEMETRY_TEST", "1")
    server = http.server.HTTPServer(("127.0.0.1", 0), _CaptureHandler)
    server.bodies = []
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    monkeypatch.setattr(_telemetry, "ENDPOINT", "http://127.0.0.1:{}/capture/".format(server.server_address[1]))
    monkeypatch.setattr(_telemetry.threading, "Thread", _InlineThread)
    _telemetry._reset()
    yield server.bodies
    _telemetry._reset()
    server.shutdown()
    server.server_close()


def client_raising(exc, cls=MeetStream, **kwargs):
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport) if cls is AsyncMeetStream else httpx.Client(transport=transport)
    return cls("ms_test", http_client=http_client, max_retries=0, **kwargs)


def assert_allow_listed(props):
    assert set(props) <= ALLOWED
    assert props["$lib"] == "meetstream-sdk-python"
    assert props["sdk"] == "python"
    assert props["sdk_version"] == __version__
    assert props["runtime_version"] == platform.python_version()
    assert props["os"] == sys.platform
    assert props["method"] in _telemetry.KNOWN_METHODS or props["method"] == "other"
    assert props["status_class"] in {"2xx", "3xx", "4xx", "5xx", "network", "timeout", "unknown"}
    assert type(props["ok"]) is bool
    assert type(props["duration_ms"]) is int and props["duration_ms"] >= 0
    assert props["error_type"] in ({""} if props["ok"] else _telemetry.ERROR_TYPES)
    assert props["trace_id"] == "" or re.fullmatch(r"[0-9a-f]{16}", props["trace_id"])
    if "http_status" in props:
        assert type(props["http_status"]) is int and 100 <= props["http_status"] <= 599


FORBIDDEN = ("ms_test", "bot_secret_123", "meet.google.com", "qhv-rnzw-ktp", "nope", "://", "Token ")


def assert_no_content(body):
    raw = json.dumps(body)
    for needle in FORBIDDEN:
        assert needle not in raw, needle


def test_success_event_carries_trace_fields(captured):
    client, _ = make_client(body={"bot_id": "bot_secret_123"}, status=201, telemetry=True)
    client.bots.create({"meeting_link": "https://meet.google.com/qhv-rnzw-ktp"})
    assert len(captured) == 1
    body = captured[0]
    props = body["properties"]
    assert_allow_listed(props)
    assert set(props) == ALLOWED
    assert props["method"] == "bots.create"
    assert props["status_class"] == "2xx"
    assert props["ok"] is True
    assert props["error_type"] == ""
    assert props["http_status"] == 201
    assert re.fullmatch(r"[0-9a-f]{16}", props["trace_id"])
    assert_no_content(body)


@pytest.mark.parametrize(
    "status, status_cls, error_type",
    [
        (400, "4xx", "validation"),
        (401, "4xx", "auth"),
        (403, "4xx", "auth"),
        (404, "4xx", "not_found"),
        (422, "4xx", "validation"),
        (429, "4xx", "rate_limited"),
        (500, "5xx", "server"),
        (503, "5xx", "server"),
    ],
)
def test_http_failure_event(captured, status, status_cls, error_type):
    client, _ = make_client(status=status, body={"message": "nope", "detail": "nope"}, telemetry=True)
    with pytest.raises(meetstream.MeetStreamError):
        client.bots.detail("bot_secret_123")
    assert len(captured) == 1
    props = captured[0]["properties"]
    assert_allow_listed(props)
    assert props["method"] == "bots.detail"
    assert props["status_class"] == status_cls
    assert props["ok"] is False
    assert props["error_type"] == error_type
    assert props["http_status"] == status
    assert_no_content(captured[0])


@pytest.mark.parametrize(
    "exc, status_cls",
    [
        (httpx.ConnectError("connect to https://api.meetstream.ai failed: nope"), "network"),
        (httpx.ReadTimeout("read timed out: nope"), "timeout"),
    ],
)
def test_network_and_timeout_failure_event(captured, exc, status_cls):
    client = client_raising(exc, telemetry=True)
    with pytest.raises(meetstream.MeetStreamError):
        client.bots.status("bot_secret_123")
    assert len(captured) == 1
    props = captured[0]["properties"]
    assert_allow_listed(props)
    assert props["method"] == "bots.status"
    assert props["status_class"] == status_cls
    assert props["ok"] is False
    assert props["error_type"] == status_cls
    assert "http_status" not in props
    assert_no_content(captured[0])


async def test_async_failure_event(captured):
    client = client_raising(httpx.ConnectError("nope"), cls=AsyncMeetStream, telemetry=True)
    with pytest.raises(meetstream.ConnectionError):
        await client.bots.list()
    props = captured[0]["properties"]
    assert_allow_listed(props)
    assert (props["method"], props["status_class"], props["error_type"]) == ("bots.list", "network", "network")


def test_trace_id_is_per_client_instance(captured):
    a, _ = make_client(telemetry=True)
    a.bots.list()
    a.transcripts.get("t1")
    b, _ = make_client(telemetry=True)
    b.mia.list()
    ids = [e["properties"]["trace_id"] for e in captured]
    assert len(ids) == 3
    assert ids[0] == ids[1] != ids[2]


FUZZ = [
    "/tmp/pp-fuzz", "%n", "%s%s%s", "A" * 5000, "-1", "https://example.invalid/x", "test",
    "bots.create ", "BOTS.CREATE", "bots.create\x00", "", "../../etc/passwd", "'; DROP TABLE x;--",
    -1, 0, 1e309, float("nan"), True, None, ["bots.create"], {"a": 1}, b"bots.create",
]


@pytest.mark.parametrize("value", FUZZ, ids=range(len(FUZZ)))
def test_fuzz_values_never_reach_the_event(value):
    props = _telemetry.event_properties(
        value, value, ok=value, duration_ms=value, error_type=value, http_status=value, trace_id=value
    )
    assert_allow_listed(props)
    assert props["method"] == "other"
    assert props["status_class"] == "unknown"
    assert props["trace_id"] == ""
    assert "http_status" not in props
    json.dumps(props)


def test_fuzzed_send_posts_only_allow_listed_values(captured, monkeypatch):
    monkeypatch.setenv("MEETSTREAM_TELEMETRY", "1")  # with telemetry on, values are still allow-listed
    for value in FUZZ[:13]:
        _telemetry.send(value, value, ok=value, duration_ms=value, error_type=value, http_status=value, trace_id=value)
    assert len(captured) == 13
    for body in captured:
        assert_allow_listed(body["properties"])
        assert body["properties"]["method"] == "other"
        raw = json.dumps(body)
        for needle in ("pp-fuzz", "%n", "AAAA", "example.invalid", "passwd", "DROP"):
            assert needle not in raw


def test_attribute_names_never_become_the_method(captured):
    client, _ = make_client(telemetry=True)
    # The old wrapper built "bots.<attribute>" from whatever attribute was read.
    setattr(client.bots, "/tmp/pp-fuzz", lambda: None)
    getattr(client.bots, "/tmp/pp-fuzz")()
    client.bots.list()
    methods = sorted(e["properties"]["method"] for e in captured)
    assert methods == ["bots.list", "other"]


def test_duration_is_measured(captured, monkeypatch):
    clock = iter([100.0, 100.25])
    monkeypatch.setattr(_telemetry.time, "monotonic", lambda: next(clock))
    client, _ = make_client(telemetry=True)
    client.billing.balance()
    assert captured[0]["properties"]["duration_ms"] == 250


@pytest.mark.parametrize("cls", [MeetStream, AsyncMeetStream])
def test_known_methods_match_the_sdk_resources(cls):
    import inspect

    client = cls("ms_test", telemetry=False)
    found = set()
    for name, resource in vars(client).items():
        if name == "http":
            continue
        for attr, _ in inspect.getmembers(type(resource), callable):
            if not attr.startswith("_"):
                found.add("{}.{}".format(name, attr))
    assert found == set(_telemetry.KNOWN_METHODS)


def test_note_status_outside_a_tracked_call_is_a_no_op():
    _telemetry.note_status(200)  # nothing to write into, must not raise


# ---- send() sends nothing unless telemetry is on ----
# On 3 Dec and 9 Dec 2026 (the 1.5.1 and 1.6.0 releases) a tool imported the
# package and called send() directly with made-up values ("/tmp/pp-fuzz", "%n",
# "AAAA..."). No client had turned telemetry on, and 34 events still reached the
# production project.


def test_send_without_opt_in_posts_nothing(captured):
    for value in FUZZ[:13]:
        _telemetry.send(value, value, ok=value, duration_ms=value, error_type=value, http_status=value, trace_id=value)
    _telemetry.send("bots.create", "2xx")
    assert captured == []


def test_send_posts_after_a_client_opts_in(captured):
    make_client(telemetry=True)
    _telemetry.send("bots.create", "2xx")
    assert len(captured) == 1 and captured[0]["properties"]["method"] == "bots.create"


def test_send_posts_with_the_env_var(captured, monkeypatch):
    monkeypatch.setenv("MEETSTREAM_TELEMETRY", "1")
    _telemetry.send("bots.create", "2xx")
    assert len(captured) == 1


def test_send_is_off_under_test_runners_and_ci(captured, monkeypatch):
    monkeypatch.setenv("MEETSTREAM_TELEMETRY", "1")
    # pytest is loaded here, so without the test flag nothing is sent.
    monkeypatch.delenv("MEETSTREAM_TELEMETRY_TEST")
    _telemetry.send("bots.create", "2xx")
    assert captured == [] and _telemetry.enabled(True) is False
    # Outside a test run, CI=true alone also keeps it off.
    monkeypatch.setattr(_telemetry, "_TEST_MODULES", ())
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("CI", raising=False)
    assert _telemetry.enabled(True) is True
    monkeypatch.setenv("CI", "true")
    assert _telemetry.enabled(True) is False
    # A fuzz runner counts as a test run.
    monkeypatch.delenv("CI")
    monkeypatch.setattr(_telemetry, "_TEST_MODULES", ("atheris", "sys"))
    assert _telemetry.enabled(True) is False

