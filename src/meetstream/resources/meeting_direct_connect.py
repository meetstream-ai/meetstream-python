"""Deprecated alias of :mod:`meetstream.resources.zoom_rtms`.

``meeting_direct_connect`` was renamed to ``zoom_rtms`` in 1.6.0. These
classes call the same ``/zoom_rtms`` routes as :class:`ZoomRtms` and emit
``DeprecationWarning`` on every call. Existing code keeps working.
"""
from __future__ import annotations

import warnings
from typing import Any, Dict

from .zoom_rtms import AsyncZoomRtms, ZoomRtms

_RENAMED = (
    "meeting_direct_connect is deprecated and will be removed in a future major version; "
    "use zoom_rtms instead (same methods, calls /api/v1/zoom_rtms)."
)


def _warn() -> None:
    # stacklevel 3: point at the caller of create/get/leave, not this helper.
    warnings.warn(_RENAMED, DeprecationWarning, stacklevel=3)


class MeetingDirectConnect(ZoomRtms):
    """Deprecated: use :class:`ZoomRtms` (``client.zoom_rtms``)."""

    def create(self, params: Dict[str, Any], **kw: Any) -> Any:
        _warn()
        return super().create(params, **kw)

    def get(self, bot_id: str, **kw: Any) -> Any:
        _warn()
        return super().get(bot_id, **kw)

    def leave(self, bot_id: str, **kw: Any) -> Any:
        _warn()
        return super().leave(bot_id, **kw)


class AsyncMeetingDirectConnect(AsyncZoomRtms):
    """Deprecated: use :class:`AsyncZoomRtms` (``client.zoom_rtms``)."""

    async def create(self, params: Dict[str, Any], **kw: Any) -> Any:
        _warn()
        return await super().create(params, **kw)

    async def get(self, bot_id: str, **kw: Any) -> Any:
        _warn()
        return await super().get(bot_id, **kw)

    async def leave(self, bot_id: str, **kw: Any) -> Any:
        _warn()
        return await super().leave(bot_id, **kw)
