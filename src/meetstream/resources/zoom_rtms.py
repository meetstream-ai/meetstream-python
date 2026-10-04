"""Zoom RTMS (botless recording): registered Zoom apps and Meeting Direct Connect.

Zoom Realtime Media Streams (RTMS) lets a Zoom app receive a meeting's audio,
video, screen share and Zoom's own live transcript with no bot participant in
the meeting. MeetStream connects to the stream and records it like a bot: a
session is stored as a bot with ``platform: "ZoomRTMS"``, so every
``bots.*`` read method, webhook and dashboard page works for it.

RTMS is receive-only. Write calls on a session (``bots.send_message``,
``send_image``, ``pause_recording``, ``resume_recording`` and the other
in-meeting commands) return 400 with ``code: "unsupported_on_zoom_rtms"``.

Two ways to start a session:

1. **Registered Zoom app** (no server of your own). Register the app with
   :meth:`ZoomApps.create` and paste the returned ``webhook_url`` into the
   Zoom app's Event Subscription. MeetStream then receives
   ``meeting.rtms_started`` and starts sessions with the app's ``rtms``
   defaults.
2. **Self-forward.** Your server receives ``meeting.rtms_started``, signs the
   stream with :func:`rtms_signature` and calls
   :meth:`MeetingDirectConnect.create`. MeetStream never sees the client
   secret.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Any, Dict, List, Literal, Optional, TypedDict, Union
from urllib.parse import quote


def _p(value: str) -> str:
    return quote(str(value), safe="")


def rtms_signature(client_id: str, client_secret: str, meeting_uuid: str, rtms_stream_id: str) -> str:
    """Sign a Zoom RTMS stream for :meth:`MeetingDirectConnect.create`.

    Returns the lowercase hex HMAC-SHA256 of ``"{client_id},{meeting_uuid},{rtms_stream_id}"``
    keyed by your Zoom app's client secret. ``meeting_uuid`` and
    ``rtms_stream_id`` come from the ``meeting.rtms_started`` webhook payload.
    Compute it on your server; the client secret never goes to MeetStream.
    """
    message = f"{client_id},{meeting_uuid},{rtms_stream_id}"
    return hmac.new(client_secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


# --------------------------------------------------------------- types ---

ZoomAppKind = Literal["user_level", "account_level"]


class ZoomAppRtmsSettings(TypedDict, total=False):
    """Defaults for RTMS sessions that MeetStream starts from a registered app.

    Unknown keys are rejected with 400. ``callback_url`` must be https.
    """

    enabled: bool  # defaults to True; False pauses RTMS for the app
    video_required: bool
    video_separate_streams: bool  # lists screen shares in get_recording_streams; needs video_required
    callback_url: str
    bot_name: str
    custom_attributes: Dict[str, Any]
    recording_config: Dict[str, Any]
    live_transcription_required: Dict[str, Any]
    live_audio_required: Dict[str, Any]
    live_video_required: Dict[str, Any]
    automatic_leave: Dict[str, Any]


class ZoomApp(TypedDict):
    """A Zoom app registered with MeetStream. Secrets are never returned."""

    zoom_oauth_app_id: str
    label: str
    client_id: str
    kind: ZoomAppKind
    webhook_url: Optional[str]  # paste into the Zoom app's Event Subscription endpoint URL
    rtms: ZoomAppRtmsSettings
    is_legacy: bool
    created_at: Optional[str]
    updated_at: Optional[str]


class ZoomAppList(TypedDict):
    apps: List[ZoomApp]
    count: int


class ZoomRtmsStream(TypedDict):
    """The ``zoom_rtms`` block of :meth:`MeetingDirectConnect.create`."""

    meeting_uuid: str
    rtms_stream_id: str
    server_urls: Union[str, List[str]]  # Zoom's comma-separated string or a list of wss URLs
    signature: str  # rtms_signature(...) output


class MeetingDirectConnectStatus(TypedDict, total=False):
    code: str  # joining, in_meeting, leaving, stopped, processing, done or fatal
    bot_status: str
    message: str
    updated_at: str


class MeetingDirectConnectStatusChange(TypedDict, total=False):
    code: str
    bot_status: str
    message: str
    created_at: str


class MediaShortcut(TypedDict, total=False):
    status: Dict[str, Any]
    data: Optional[Dict[str, Any]]


class MediaShortcuts(TypedDict, total=False):
    audio_mixed: MediaShortcut
    transcript: MediaShortcut
    participant_events: MediaShortcut
    video_mixed: MediaShortcut  # only when the session was created with video_required


class MeetingDirectConnectRecording(TypedDict, total=False):
    id: str
    started_at: Optional[str]
    completed_at: Optional[str]
    media_shortcuts: MediaShortcuts


class MeetingDirectConnectTranscript(TypedDict, total=False):
    id: str
    provider: str
    status: Dict[str, Any]
    get_transcript_path: str


class MeetingDirectConnectLinks(TypedDict, total=False):
    bot: str
    status: str
    audio: str
    video: str
    recording_streams: str
    speaker_timeline: str
    participants: str
    leave: str


class MeetingDirectConnectSession(TypedDict, total=False):
    """A Zoom RTMS session.

    ``create`` returns ``id``, ``bot_id``, ``platform``, ``status``,
    ``zoom_rtms``, ``transcript_id``, ``meeting_url`` and ``created_at``.
    ``get`` adds ``status_changes``, ``custom_attributes``, ``recordings``,
    ``transcripts`` and ``links``. ``meeting_url`` is a synthetic
    ``zoom-rtms://`` value, not a joinable link.
    """

    id: str
    bot_id: str
    platform: str  # always "ZoomRTMS"
    status: MeetingDirectConnectStatus
    status_changes: List[MeetingDirectConnectStatusChange]
    zoom_rtms: Dict[str, str]
    transcript_id: Optional[str]
    meeting_url: str
    created_at: str
    custom_attributes: Dict[str, Any]
    recordings: List[MeetingDirectConnectRecording]
    transcripts: List[MeetingDirectConnectTranscript]
    links: MeetingDirectConnectLinks


# ----------------------------------------------------------- resources ---

def _app_body(
    client_id: str,
    client_secret: str,
    webhook_secret: Optional[str],
    label: str,
    kind: str,
    rtms: Optional[ZoomAppRtmsSettings],
) -> Dict[str, Any]:
    body: Dict[str, Any] = {"client_id": client_id, "client_secret": client_secret, "label": label, "kind": kind}
    if webhook_secret is not None:
        body["webhook_secret"] = webhook_secret
    if rtms is not None:
        body["rtms"] = rtms
    return body


class ZoomApps:
    """Zoom apps registered with MeetStream for Zoom RTMS.

    In Zoom Marketplace, create a General app with the RTMS scopes, turn on
    Event Subscription with the **RTMS started** and **RTMS stopped** events,
    and copy the Client ID, Client Secret and Secret Token. Register them with
    :meth:`create`, then paste the returned ``webhook_url`` into the Zoom app's
    Event Subscription endpoint URL. Zoom validates it, and from then on
    MeetStream receives ``meeting.rtms_started`` and starts a session for every
    meeting the app is set to auto-start on.
    """

    def __init__(self, transport: Any) -> None:
        self._t = transport

    def list(self, **kw: Any) -> ZoomAppList:
        """Returns ``{"apps": [...], "count": n}``."""
        return self._t.get("/zoom/oauth/apps", **kw)

    def create(
        self,
        client_id: str,
        client_secret: str,
        webhook_secret: Optional[str] = None,
        label: str = "",
        kind: ZoomAppKind = "user_level",
        rtms: Optional[ZoomAppRtmsSettings] = None,
        **kw: Any,
    ) -> ZoomApp:
        """Register a Zoom app.

        ``webhook_secret`` is the Event Subscription **Secret Token**. It is
        optional on the API but required in practice for RTMS, because Zoom's
        webhooks are verified with it. ``kind`` is ``"user_level"`` or
        ``"account_level"``. ``rtms`` sets the session defaults (see
        :class:`ZoomAppRtmsSettings`).

        The response ``webhook_url`` is the endpoint to paste into the Zoom
        app's Event Subscription. Secrets are write-only and never returned.
        """
        body = _app_body(client_id, client_secret, webhook_secret, label, kind, rtms)
        return self._t.post("/zoom/oauth/apps", body, **kw)

    def get(self, app_id: str, **kw: Any) -> ZoomApp:
        return self._t.get(f"/zoom/oauth/apps/{_p(app_id)}", **kw)

    def update(self, app_id: str, rtms: ZoomAppRtmsSettings, **kw: Any) -> ZoomApp:
        """Replace the app's RTMS defaults. ``{"enabled": False}`` pauses RTMS.

        Credentials are not editable: delete and re-register to rotate them.
        """
        return self._t.patch(f"/zoom/oauth/apps/{_p(app_id)}", {"rtms": rtms}, **kw)

    def delete(self, app_id: str, **kw: Any) -> Any:
        """Returns ``None`` (204). Raises ``ConflictError`` (409) while the app is in use."""
        return self._t.delete(f"/zoom/oauth/apps/{_p(app_id)}", **kw)


def _mdc_body(zoom_rtms: ZoomRtmsStream, options: Dict[str, Any]) -> Dict[str, Any]:
    body: Dict[str, Any] = {"zoom_rtms": zoom_rtms}
    body.update({k: v for k, v in options.items() if v is not None})
    return body


class MeetingDirectConnect:
    """Self-forwarded Zoom RTMS sessions.

    Your server receives Zoom's ``meeting.rtms_started`` webhook, signs the
    stream with :func:`rtms_signature`, and calls :meth:`create`. The session
    is a bot with ``platform: "ZoomRTMS"``: read it with ``bots.*`` and receive
    the usual ``callback_url`` webhooks. It is receive-only, so write calls
    such as ``bots.send_message`` return 400.
    """

    def __init__(self, transport: Any) -> None:
        self._t = transport

    def create(
        self,
        zoom_rtms: ZoomRtmsStream,
        *,
        bot_name: Optional[str] = None,
        callback_url: Optional[str] = None,
        custom_attributes: Optional[Dict[str, Any]] = None,
        recording_config: Optional[Dict[str, Any]] = None,
        live_transcription_required: Optional[Dict[str, Any]] = None,
        live_audio_required: Optional[Dict[str, Any]] = None,
        live_video_required: Optional[Dict[str, Any]] = None,
        video_required: Optional[bool] = None,
        video_separate_streams: Optional[bool] = None,
        automatic_leave: Optional[Dict[str, Any]] = None,
        **kw: Any,
    ) -> MeetingDirectConnectSession:
        """Start recording a Zoom RTMS stream.

        ``zoom_rtms`` is ``{"meeting_uuid", "rtms_stream_id", "server_urls",
        "signature"}`` from the ``meeting.rtms_started`` payload plus
        :func:`rtms_signature`. Options left as ``None`` are not sent.
        ``video_required`` defaults to ``False`` on the API;
        ``video_separate_streams`` needs it. Bot-only fields (``meeting_link``,
        ``join_at``, ``agent_config_id``, ``audio_separate_streams``,
        ``recording_config.video_layout`` and similar) are rejected with 400.

        Raises ``ConflictError`` (409) while a session for the same
        ``rtms_stream_id`` is still active; its ``body["id"]`` is the existing
        session.
        """
        body = _mdc_body(zoom_rtms, {
            "bot_name": bot_name,
            "callback_url": callback_url,
            "custom_attributes": custom_attributes,
            "recording_config": recording_config,
            "live_transcription_required": live_transcription_required,
            "live_audio_required": live_audio_required,
            "live_video_required": live_video_required,
            "video_required": video_required,
            "video_separate_streams": video_separate_streams,
            "automatic_leave": automatic_leave,
        })
        return self._t.post("/meeting_direct_connect", body, **kw)

    def get(self, session_id: str, **kw: Any) -> MeetingDirectConnectSession:
        """Session view: status, status_changes, recordings, transcripts, links."""
        return self._t.get(f"/meeting_direct_connect/{_p(session_id)}", **kw)

    def leave(self, session_id: str, **kw: Any) -> Any:
        """Stop a live session. Same as ``bots.remove``; a finished session stays done."""
        return self._t.post(f"/meeting_direct_connect/{_p(session_id)}/leave", **kw)


class AsyncZoomApps(ZoomApps):
    """Asynchronous Zoom app registry operations. See :class:`ZoomApps`."""

    async def list(self, **kw: Any) -> ZoomAppList:  # type: ignore[override]
        return await self._t.get("/zoom/oauth/apps", **kw)

    async def create(  # type: ignore[override]
        self,
        client_id: str,
        client_secret: str,
        webhook_secret: Optional[str] = None,
        label: str = "",
        kind: ZoomAppKind = "user_level",
        rtms: Optional[ZoomAppRtmsSettings] = None,
        **kw: Any,
    ) -> ZoomApp:
        body = _app_body(client_id, client_secret, webhook_secret, label, kind, rtms)
        return await self._t.post("/zoom/oauth/apps", body, **kw)

    async def get(self, app_id: str, **kw: Any) -> ZoomApp:  # type: ignore[override]
        return await self._t.get(f"/zoom/oauth/apps/{_p(app_id)}", **kw)

    async def update(self, app_id: str, rtms: ZoomAppRtmsSettings, **kw: Any) -> ZoomApp:  # type: ignore[override]
        return await self._t.patch(f"/zoom/oauth/apps/{_p(app_id)}", {"rtms": rtms}, **kw)

    async def delete(self, app_id: str, **kw: Any) -> Any:
        return await self._t.delete(f"/zoom/oauth/apps/{_p(app_id)}", **kw)


class AsyncMeetingDirectConnect(MeetingDirectConnect):
    """Asynchronous Zoom RTMS sessions. See :class:`MeetingDirectConnect`."""

    async def create(  # type: ignore[override]
        self,
        zoom_rtms: ZoomRtmsStream,
        *,
        bot_name: Optional[str] = None,
        callback_url: Optional[str] = None,
        custom_attributes: Optional[Dict[str, Any]] = None,
        recording_config: Optional[Dict[str, Any]] = None,
        live_transcription_required: Optional[Dict[str, Any]] = None,
        live_audio_required: Optional[Dict[str, Any]] = None,
        live_video_required: Optional[Dict[str, Any]] = None,
        video_required: Optional[bool] = None,
        video_separate_streams: Optional[bool] = None,
        automatic_leave: Optional[Dict[str, Any]] = None,
        **kw: Any,
    ) -> MeetingDirectConnectSession:
        body = _mdc_body(zoom_rtms, {
            "bot_name": bot_name,
            "callback_url": callback_url,
            "custom_attributes": custom_attributes,
            "recording_config": recording_config,
            "live_transcription_required": live_transcription_required,
            "live_audio_required": live_audio_required,
            "live_video_required": live_video_required,
            "video_required": video_required,
            "video_separate_streams": video_separate_streams,
            "automatic_leave": automatic_leave,
        })
        return await self._t.post("/meeting_direct_connect", body, **kw)

    async def get(self, session_id: str, **kw: Any) -> MeetingDirectConnectSession:  # type: ignore[override]
        return await self._t.get(f"/meeting_direct_connect/{_p(session_id)}", **kw)

    async def leave(self, session_id: str, **kw: Any) -> Any:
        return await self._t.post(f"/meeting_direct_connect/{_p(session_id)}/leave", **kw)
