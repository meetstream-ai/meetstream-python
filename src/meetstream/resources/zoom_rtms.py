"""Zoom RTMS connection: record a Zoom meeting with no bot in it.

Zoom streams the meeting to MeetStream through your own Zoom app (Zoom's
Realtime Media Streams). A session is a normal bot with ``platform:
"ZoomRTMS"``, so every ``bots.*`` and ``transcripts.*`` read works with its
``bot_id``. Sessions are receive-only: commands, chat, images, raise hand and
MIA answer 400 with code ``unsupported_on_zoom_rtms``.

See the Zoom RTMS guide at https://docs.meetstream.ai.
"""
from __future__ import annotations

from typing import Any, Dict
from urllib.parse import quote


def _p(value: str) -> str:
    return quote(str(value), safe="")


class ZoomRtms:
    """Synchronous Zoom RTMS operations (``/zoom_rtms``)."""

    def __init__(self, transport: Any) -> None:
        self._t = transport

    def create(self, params: Dict[str, Any], **kw: Any) -> Any:
        """Start a session from Zoom's ``meeting.rtms_started`` webhook.

        ``params`` needs ``zoom_rtms``: ``meeting_uuid``, ``rtms_stream_id``,
        ``server_urls`` and your ``signature`` (see
        :class:`meetstream.types.ZoomRtmsStartParams`). Your Zoom client
        secret stays on your server.
        """
        return self._t.post("/zoom_rtms", params, **kw)

    def get(self, bot_id: str, **kw: Any) -> Any:
        """Session status, history and recording links."""
        return self._t.get(f"/zoom_rtms/{_p(bot_id)}", **kw)

    def leave(self, bot_id: str, **kw: Any) -> Any:
        """Stop recording the session. Post-call processing then runs as usual."""
        return self._t.post(f"/zoom_rtms/{_p(bot_id)}/leave", {}, **kw)


class AsyncZoomRtms(ZoomRtms):
    """Asynchronous Zoom RTMS operations (``/zoom_rtms``)."""

    async def create(self, params: Dict[str, Any], **kw: Any) -> Any:
        return await self._t.post("/zoom_rtms", params, **kw)

    async def get(self, bot_id: str, **kw: Any) -> Any:
        return await self._t.get(f"/zoom_rtms/{_p(bot_id)}", **kw)

    async def leave(self, bot_id: str, **kw: Any) -> Any:
        return await self._t.post(f"/zoom_rtms/{_p(bot_id)}/leave", {}, **kw)
