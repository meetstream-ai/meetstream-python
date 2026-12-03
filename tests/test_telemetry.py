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
ALLOWED = {"$lib", "sdk", "sdk_version", "runtime_version", "os", "method", "status_class"}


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
    monkeypatch.setattr(_telemetry, "send", lambda method, status: sent.append((method, status)))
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
    client.bots.create({"meeting_link": "https://meet.google.com/abc-defg-hij"})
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
    _telemetry.send("bots.detail", "4xx")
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
