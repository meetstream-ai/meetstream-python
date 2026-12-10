"""Official MeetStream SDK for Python.

Send AI meeting bots into Zoom, Google Meet and Microsoft Teams. Record,
transcribe, summarize and stream meetings, and run MIA voice agents.

    from meetstream import MeetStream, segment_speaker, segment_text

    meetstream = MeetStream()  # reads MEETSTREAM_API_KEY

    bot = meetstream.bots.create({
        "meeting_link": "https://meet.google.com/qhv-rnzw-ktp",
        "bot_name": "Notetaker",
        "recording_config": {
            "transcript": {"provider": {"deepgram": {"model": "nova-3", "language": "en"}}}
        },
    })

    for segment in meetstream.transcripts.wait_for(bot["transcript_id"]):
        print(segment_speaker(segment), segment_text(segment))

Docs: https://docs.meetstream.ai
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import httpx

from ._client import (
    DEFAULT_BASE_URL,
    USER_AGENT,
    AsyncMeetStreamTransport,
    MeetStreamTransport,
)
from ._errors import (
    AuthenticationError,
    BadRequestError,
    BalanceUnavailableError,
    ConflictError,
    ConnectionError,
    MeetStreamError,
    NotFoundError,
    NotReadyError,
    PermissionError,
    RateLimitError,
    ServerError,
    TimeoutError,
    TranscriptFailedError,
    is_inbuilt_keys_unavailable,
)
from .resources import (
    AsyncBilling,
    AsyncBots,
    AsyncCalendar,
    AsyncGoogleLogins,
    AsyncMeetingDirectConnect,
    AsyncMia,
    AsyncStorage,
    AsyncTeamsLogins,
    AsyncTranscripts,
    AsyncZoom,
    AsyncZoomRtms,
    Billing,
    Bots,
    Calendar,
    GoogleLogins,
    MeetingDirectConnect,
    Mia,
    Storage,
    TeamsLogins,
    Transcripts,
    Zoom,
    ZoomRtms,
)
from .transcript import segment_speaker, segment_start, segment_text
from .webhooks import (
    AGENT_ID_HEADER,
    BOT_ID_HEADER,
    PARTICIPANT_HAND_EVENTS,
    describe_stop,
    hand_event,
    is_final_segment,
    is_terminal,
    parse_custom_function_call,
    parse_webhook,
    stop_reason,
    verify_webhook_signature,
)

from ._version import __version__
from . import _telemetry

__all__ = [
    "MeetStream", "AsyncMeetStream", "__version__", "DEFAULT_BASE_URL", "USER_AGENT",
    "MeetStreamError", "ConnectionError", "TimeoutError", "BadRequestError",
    "AuthenticationError", "PermissionError", "NotFoundError", "ConflictError",
    "RateLimitError", "ServerError", "NotReadyError", "TranscriptFailedError", "BalanceUnavailableError",
    "is_inbuilt_keys_unavailable",
    "verify_webhook_signature", "parse_webhook", "is_terminal", "stop_reason", "describe_stop",
    "PARTICIPANT_HAND_EVENTS", "hand_event", "is_final_segment",
    "BOT_ID_HEADER", "AGENT_ID_HEADER", "parse_custom_function_call",
    "segment_speaker", "segment_text", "segment_start",
]


class MeetStream:
    """Synchronous MeetStream client.

    Usable as a context manager, which closes the underlying HTTP connection
    pool on exit.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 60.0,
        max_retries: int = 2,
        default_headers: Optional[Dict[str, str]] = None,
        http_client: Optional[httpx.Client] = None,
        telemetry: Optional[bool] = None,
    ) -> None:
        """``telemetry=True`` turns on anonymous usage telemetry (off by default;
        also ``MEETSTREAM_TELEMETRY=1``; ``DO_NOT_TRACK=1`` always wins). See the
        README's Telemetry section for exactly what is sent.
        """
        self.http = MeetStreamTransport(
            api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            default_headers=default_headers,
            http_client=http_client,
        )
        # Off unless turned on; when off, resources are not wrapped.
        on = _telemetry.enabled(telemetry)
        trace = _telemetry.new_trace_id() if on else ""
        self.bots = _telemetry.track(Bots(self.http), "bots", on, trace)
        self.transcripts = _telemetry.track(Transcripts(self.http), "transcripts", on, trace)
        self.calendar = _telemetry.track(Calendar(self.http), "calendar", on, trace)
        self.mia = _telemetry.track(Mia(self.http), "mia", on, trace)
        self.google_logins = _telemetry.track(GoogleLogins(self.http), "google_logins", on, trace)
        self.teams_logins = _telemetry.track(TeamsLogins(self.http), "teams_logins", on, trace)
        self.zoom = _telemetry.track(Zoom(self.http), "zoom", on, trace)
        self.storage = _telemetry.track(Storage(self.http), "storage", on, trace)
        self.zoom_rtms = _telemetry.track(ZoomRtms(self.http), "zoom_rtms", on, trace)
        # Deprecated alias of zoom_rtms: same /zoom_rtms routes, warns on every call.
        self.meeting_direct_connect = _telemetry.track(MeetingDirectConnect(self.http), "meeting_direct_connect", on, trace)
        self.billing = _telemetry.track(Billing(self.http), "billing", on, trace)

    def close(self) -> None:
        self.http.close()

    def __enter__(self) -> "MeetStream":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class AsyncMeetStream:
    """Asynchronous MeetStream client. Same surface, awaited."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 60.0,
        max_retries: int = 2,
        default_headers: Optional[Dict[str, str]] = None,
        http_client: Optional[httpx.AsyncClient] = None,
        telemetry: Optional[bool] = None,
    ) -> None:
        """``telemetry=True`` turns on anonymous usage telemetry (off by default;
        also ``MEETSTREAM_TELEMETRY=1``; ``DO_NOT_TRACK=1`` always wins). See the
        README's Telemetry section for exactly what is sent.
        """
        self.http = AsyncMeetStreamTransport(
            api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            default_headers=default_headers,
            http_client=http_client,
        )
        # Off unless turned on; when off, resources are not wrapped.
        on = _telemetry.enabled(telemetry)
        trace = _telemetry.new_trace_id() if on else ""
        self.bots = _telemetry.track(AsyncBots(self.http), "bots", on, trace)
        self.transcripts = _telemetry.track(AsyncTranscripts(self.http), "transcripts", on, trace)
        self.calendar = _telemetry.track(AsyncCalendar(self.http), "calendar", on, trace)
        self.mia = _telemetry.track(AsyncMia(self.http), "mia", on, trace)
        self.google_logins = _telemetry.track(AsyncGoogleLogins(self.http), "google_logins", on, trace)
        self.teams_logins = _telemetry.track(AsyncTeamsLogins(self.http), "teams_logins", on, trace)
        self.zoom = _telemetry.track(AsyncZoom(self.http), "zoom", on, trace)
        self.storage = _telemetry.track(AsyncStorage(self.http), "storage", on, trace)
        self.zoom_rtms = _telemetry.track(AsyncZoomRtms(self.http), "zoom_rtms", on, trace)
        # Deprecated alias of zoom_rtms: same /zoom_rtms routes, warns on every call.
        self.meeting_direct_connect = _telemetry.track(AsyncMeetingDirectConnect(self.http), "meeting_direct_connect", on, trace)
        self.billing = _telemetry.track(AsyncBilling(self.http), "billing", on, trace)

    async def aclose(self) -> None:
        await self.http.aclose()

    async def __aenter__(self) -> "AsyncMeetStream":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
