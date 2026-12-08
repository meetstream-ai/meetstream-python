"""Optional type hints for request and response shapes.

Every method still takes and returns plain dicts, so nothing here is required.
Annotate your own dicts with these to get editor completion and type checking:

    from meetstream.types import CreateBotParams

    params: CreateBotParams = {
        "meeting_link": "https://zoom.us/j/123",
        "zoom": {"obf_url": "https://your-server.example/zoom/obf"},
    }
    meetstream.bots.create(params)

The ``TypedDict`` classes are ``total=False``: they list the fields this SDK
knows about, and the API may accept or return more. String values that come
from the API (statuses, reasons, event names) are not a closed set; treat an
unknown value as a normal case.
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, TypedDict, Union

__all__ = [
    "VideoLayout", "TranscriptionProvider", "RealtimeEvent", "BotStatus", "HandCommand",
    "ZoomOptions", "BotCameraStream", "AutomaticLeave", "SmallestOptions", "SmallestStreamingOptions",
    "TranscriptProvider", "TranscriptConfig", "RealtimeEndpoint", "RecordingConfig", "CreateBotParams",
    "SpeakerTimelineDownload", "HandCommandResponse", "UpdateMiaParams", "UpdateMiaResponse",
    "MiaModelConfig", "RateLimitBody",
    "KeySource", "LocalAgentAccess", "MiaLocalAgentConfig", "MiaTranscriberConfig", "MiaVoiceConfig",
    "MiaBuiltInTool", "MiaAgentOptions", "CreateMiaParams", "LocalAgentCheck", "BillingBalance",
    "FailedTranscriptBody", "TranscriptTimestamp", "TranscriptWord", "TranscriptParticipant",
    "TranscriptSegment",
    "TranscriptionMode", "StreamingTranscriptionOptions", "LiveTranscriptPayload", "LiveCaption",
    "LiveCaptionPayload", "CustomFunctionResponseVariable", "CustomFunction", "CustomFunctionCallBot",
    "CustomFunctionCall",
    "ZoomRtmsStream", "ZoomRtmsStartParams", "ZoomRtmsSession",
]

VideoLayout = Literal["speaker_view", "grid_view", "speaker_view_default", "grid_view_default"]
"""``recording_config.video_layout``.

``speaker_view_default`` and ``grid_view_default`` record the meeting with the
platform's own default view and are Google Meet and Teams only; Zoom accepts
``speaker_view`` and ``grid_view``.
"""

TranscriptionProvider = Literal[
    "deepgram", "deepgram_streaming", "assemblyai", "assemblyai_streaming", "jigsawstack",
    "sarvam", "meetstream", "meeting_captions", "smallest", "smallest_streaming",
    "jigsawstack_streaming", "meetstream_streaming", "sarvam_streaming", "aws_transcribe",
]
"""Keys of ``recording_config.transcript.provider``.

The ``*_streaming`` keys and ``meeting_captions`` are live providers: they
POST to ``live_transcription_required.webhook_url`` and make no post-call
transcript.
"""

TranscriptionMode = Literal["raw", "sentence", "word_level"]
"""``transcription_mode`` on a ``*_streaming`` provider.

- ``raw`` (default): interim results (``is_final: False``), then the final one
  (``is_final: True``; AssemblyAI marks it with ``end_of_turn``).
- ``sentence``: finals only, each with ``end_of_turn: True``.
- ``word_level``: one word per POST; ``transcript`` is the word and
  ``utterance`` is ``""``.

:func:`meetstream.is_final_segment` skips interim results in ``raw`` mode.
"""

RealtimeEvent = Union[
    Literal[
        "participant_events.join",
        "participant_events.leave",
        "participant_events.chat_message",
        "participant_events.raise_hand",
        "participant_events.lower_hand",
    ],
    str,
]
"""Values for ``recording_config.realtime_endpoints[].events``.

The hand events are opt-in per bot: they go only to realtime endpoints that
list them, never to workspace webhooks.
"""

BotStatus = Union[
    Literal[
        "Scheduled", "Joining", "InWaitingRoom", "InMeeting", "RecordingPermissionAllowed",
        "RecordingPermissionDenied", "Leaving", "Stopped", "Kicked", "NotAllowed", "Denied",
        "Failed", "Error", "MediaProcessing", "Done", "MediaExpired", "Cancelled",
    ],
    str,
]
"""A bot's ``status``. Not a closed set; compare case-insensitively."""

HandCommand = Literal["raise_hand", "lower_hand"]


class ZoomOptions(TypedDict, total=False):
    """``zoom`` on create_bot.

    Zoom bots join through your Zoom app (Meeting SDK) with an OBF token
    (``obf_url``, on behalf of a user who is in the meeting) or a ZAK token
    (``zak_url``, a signed-in bot).

    ``use_own_app`` is an API field: ``True`` requires your connected Zoom app
    (400 without one); ``False`` cannot be combined with ``zak_url`` or
    ``obf_url``; omitted or ``None`` uses your connected Zoom app.
    """

    use_own_app: Union[bool, None]
    zak_url: str
    obf_url: str


class BotCameraStream(TypedDict, total=False):
    """``bot_camera_stream``: video (and optional audio) you publish through the bot's camera.

    Google Meet accepts ``ws://`` or ``wss://``; Teams and Zoom need ``wss://``.
    On Zoom it cannot be combined with ``agent_config_id``.
    """

    websocket_url: str


class AutomaticLeave(TypedDict, total=False):
    """``automatic_leave`` timeouts, in whole seconds."""

    waiting_room_timeout: int
    no_one_joined_timeout: int
    everyone_left_timeout: int
    voice_inactivity_timeout: int
    in_call_recording_timeout: int
    recording_permission_denied_timeout: int
    """Zoom only. 60 to 600, default 600."""
    bot_detection: Dict[str, Any]


class SmallestOptions(TypedDict, total=False):
    """Smallest AI post-call transcription. Needs your Smallest AI key saved in the dashboard."""

    model: Literal["pulse", "pulse-pro"]
    language: str
    diarize: bool
    keywords: Union[str, List[str]]
    redact_pii: bool
    redact_pci: bool
    emotion_detection: bool
    gender_detection: bool


class SmallestStreamingOptions(TypedDict, total=False):
    """Smallest AI live transcription. Needs your Smallest AI key saved in the dashboard."""

    model: Literal["pulse", "pulse-2"]
    language: str
    transcription_mode: TranscriptionMode


class StreamingTranscriptionOptions(TypedDict, total=False):
    """Options shared by the ``*_streaming`` providers.

    The provider keys stay typed as ``Dict[str, Any]`` so provider-specific
    options keep working; annotate with this class when you only set these.
    """

    transcription_mode: TranscriptionMode
    language: str
    model: str


class TranscriptProvider(TypedDict, total=False):
    """``recording_config.transcript.provider``: set exactly one key."""

    deepgram: Dict[str, Any]
    deepgram_streaming: Dict[str, Any]
    assemblyai: Dict[str, Any]
    assemblyai_streaming: Dict[str, Any]
    jigsawstack: Dict[str, Any]
    sarvam: Dict[str, Any]
    meetstream: Dict[str, Any]
    meeting_captions: Dict[str, Any]
    smallest: SmallestOptions
    smallest_streaming: SmallestStreamingOptions
    jigsawstack_streaming: Dict[str, Any]
    meetstream_streaming: Dict[str, Any]
    sarvam_streaming: Dict[str, Any]
    aws_transcribe: Dict[str, Any]


class TranscriptConfig(TypedDict, total=False):
    provider: TranscriptProvider


class RealtimeEndpoint(TypedDict, total=False):
    type: str
    url: str
    events: List[RealtimeEvent]


class RecordingConfig(TypedDict, total=False):
    video_layout: VideoLayout
    video_quality: Literal["standard", "hd"]
    retention: Dict[str, Any]
    transcript: TranscriptConfig
    realtime_endpoints: List[RealtimeEndpoint]


class CreateBotParams(TypedDict, total=False):
    """Body of ``bots.create``. Only ``meeting_link`` is required."""

    meeting_link: str
    bot_name: str
    storage_id: str
    """A storage destination saved in the dashboard: 1-80 letters, numbers, ``_`` or ``-``."""
    audio_required: bool
    video_required: bool
    audio_mixed_mp3: bool
    audio_separate_mp3: bool
    audio_separate_streams: bool
    video_separate_streams: bool
    deduplication_key: str
    initial_audio: Dict[str, Any]
    agent_config_id: str
    agent_config_params: Dict[str, Any]
    zoom: ZoomOptions
    google_meet: Dict[str, Any]
    teams: Dict[str, Any]
    bot_message: str
    bot_image_url: str
    callback_url: str
    join_at: str
    custom_attributes: Dict[str, Any]
    socket_connection_url: Dict[str, Any]
    live_audio_required: Dict[str, Any]
    live_transcription_required: Dict[str, Any]
    bot_camera_stream: BotCameraStream
    automatic_leave: AutomaticLeave
    recording_config: RecordingConfig


class SpeakerTimelineDownload(TypedDict):
    """``get_speaker_timeline`` answer for a large timeline.

    ``speaker_timeline_url`` is a pre-signed download link, valid for one hour,
    that needs no API key. The file has the same format as the inline answer.
    """

    bot_id: str
    speaker_timeline_url: str
    size_bytes: int
    truncated: bool


class HandCommandResponse(TypedDict, total=False):
    status: str
    bot_id: str
    command: HandCommand
    hand_raised: bool
    """The hand state the bot read back from the meeting after it acted."""


class UpdateMiaParams(TypedDict, total=False):
    """Body of ``bots.update_mia`` / ``mia.update_live``. Send at least one field."""

    agent_config_params: Dict[str, Any]
    """Up to 50 keys. Scalars only."""
    system_prompt: str
    """Up to 32,000 characters."""
    wake_word_enabled: bool
    wake_words: List[str]
    """Up to 10."""
    wait_for_ack: bool
    """Wait for the agent's result (``applied``, ``partially_applied``, ``failed``) instead of ``accepted``."""


class UpdateMiaResponse(TypedDict, total=False):
    """``status`` is ``applied``, ``partially_applied``, ``failed`` or ``accepted`` with ``wait_for_ack``."""

    status: str
    bot_id: str
    command: str
    applied: Any
    errors: Any
    ack_timeout: bool


KeySource = Literal["meetstream", "user"]
"""``key_source`` on ``transcriber``, ``model`` and ``voice`` (pipeline mode).

``"meetstream"``: MeetStream's inbuilt keys, with no ``api_key``. Pipeline mode
only: inbuilt keys cover Deepgram (speech-to-text) and OpenAI (LLM and voice).
Realtime mode runs on OpenAI and needs your own OpenAI key. Any other provider:
bring your own key. The per-hour price of the model you pick is added to the
agent price; the dashboard agent editor shows the rate. While inbuilt keys are not on for your
account, the API answers 400 ``MeetStream-managed keys are not available for
<section>. Use your own key.``: use your own key for that section.
``"user"`` (or omitted): your own provider key. See
https://docs.meetstream.ai/guides/mia/pricing-and-keys.
"""

LocalAgentAccess = Literal["readonly", "confirm", "full"]
"""Access level of a local agent. ``readonly`` is the default."""

MiaBuiltInTool = Union[Literal["current_time", "weather_now", "screen"], str]
"""``agent.tools``. ``screen``: Google Meet, a vision-capable model."""


class MiaLocalAgentConfig(TypedDict, total=False):
    """``model.local_agent`` with ``model.provider: "local_agent"`` (pipeline mode).

    Your own coding agent (Claude Code, Codex, Hermes and others) is MIA's
    brain, on your own computer and subscription, through the ``meetstream``
    CLI (``meetstream setup`` and ``meetstream agent serve``) over the
    MeetStream relay. Coming soon. Needs the local agent feature on for your
    account. Meeting speech reaches an agent that can
    use your computer: keep the lowest access level, keep the activation code
    on, and keep the computer, agent and bridge on for the whole call. See
    https://docs.meetstream.ai/guides/features/mia-screen-sharing-and-custom-agents.
    """

    url: str
    """Public HTTPS tunnel address of your local agent bridge, used by the legacy
    tunnel transport. Required. Up to 300 characters."""
    label: str
    access: LocalAgentAccess
    require_code: bool
    owner_only: bool
    owner_names: List[str]
    owner_ids: List[str]
    timeout_s: int
    """10 to 600. Default 120."""


class MiaModelConfig(TypedDict, total=False):
    """``model`` in an agent config.

    With ``provider: "anthropic"`` (pipeline mode), save your Anthropic key in
    the dashboard. ``tool_choice`` must be ``auto`` or ``none``, and ``top_p``,
    ``frequency_penalty``, ``presence_penalty`` and ``logit_bias`` are rejected.
    With ``provider: "local_agent"``, send ``local_agent``; ``model`` and
    ``system_prompt`` are optional.
    """

    provider: Union[Literal["openai", "anthropic", "xai", "google", "local_agent"], str]
    model: str
    key_source: KeySource
    api_key: str
    system_prompt: str
    first_message: str
    temperature: float
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]
    tool_choice: str
    max_tokens: int
    local_agent: MiaLocalAgentConfig


class MiaTranscriberConfig(TypedDict, total=False):
    """``transcriber`` (speech-to-text). Pipeline mode."""

    provider: str
    model: str
    language: str
    """For example ``en`` (default) or ``es``. Unset, ``multi`` or ``auto`` = automatic detection."""
    key_source: KeySource
    api_key: str
    boostwords: List[str]


class MiaVoiceConfig(TypedDict, total=False):
    """``voice`` (text-to-speech). Pipeline mode. ``provider`` and ``voice_id`` are required."""

    provider: str
    voice_id: str
    model: str
    speed: float
    key_source: KeySource
    api_key: str


class MiaAgentOptions(TypedDict, total=False):
    """``agent`` block of an agent config. Options from API v1.10.0 default to ``False``."""

    tools: List[MiaBuiltInTool]
    custom_functions: List[Dict[str, Any]]
    """Up to 20. Annotate each entry with :class:`CustomFunction`."""
    mcp_servers: List[Dict[str, Any]]
    mcp_fail_open: bool
    desktop: bool
    """Google Meet, with ``tools: ["screen"]``: present the bot's own desktop."""
    chat_input: bool
    """Chat messages that name the agent are requests; it answers in the chat."""
    quiet_actions: bool
    """Do the task without talking through each step."""
    speak_only_when_asked: bool
    """Act during the meeting, but speak only when addressed by name. Pipeline mode."""
    enable_interruptions: bool


class _CreateMiaRequired(TypedDict):
    agent_name: str


class CreateMiaParams(_CreateMiaRequired, total=False):
    """Body of ``mia.create``."""

    mode: Literal["pipeline", "realtime"]
    model: MiaModelConfig
    transcriber: MiaTranscriberConfig
    voice: MiaVoiceConfig
    agent: MiaAgentOptions
    wake_word: Dict[str, Any]


class LocalAgentCheck(TypedDict, total=False):
    """Result of ``mia.check_local_agent``: ``{"local_agent": {"status": "ok", ...}}``."""

    local_agent: Dict[str, Any]


class BillingBalance(TypedDict):
    """``billing.balance()``. ``balance_usd`` is a decimal string, or ``None`` for invoice accounts."""

    customer_type: str
    balance_usd: Union[str, None]
    currency: str


class FailedTranscriptBody(TypedDict, total=False):
    """Body of a 422 from ``get_transcript``. Also on ``TranscriptFailedError.body``."""

    message: str
    transcript_status: str
    transcript_id: str


class TranscriptTimestamp(TypedDict, total=False):
    relative: float
    """Seconds from the start of the recording."""
    absolute: Any


class TranscriptWord(TypedDict, total=False):
    """One entry of ``TranscriptSegment.words``: a token or a whole phrase."""

    text: str
    start_timestamp: TranscriptTimestamp
    end_timestamp: TranscriptTimestamp


class TranscriptParticipant(TypedDict, total=False):
    id: Any
    name: str
    platform: str


class TranscriptSegment(TypedDict, total=False):
    """One item of the ``get_transcript`` list.

    The speaker is ``participant.name`` and the text is ``words[].text``.
    Some providers also send flat ``speaker`` / ``transcript`` fields.
    :func:`meetstream.segment_text` and :func:`meetstream.segment_speaker`
    read either shape.
    """

    participant: TranscriptParticipant
    words: List[TranscriptWord]
    language_code: str
    speaker: str
    transcript: str
    start_time: float
    end_time: float


class RateLimitBody(TypedDict, total=False):
    """Body of a 429 from create_bot. Also on ``RateLimitError.body``."""

    error: str
    message: str
    limit: int
    window: Literal["minute", "hour"]
    retry_after: int


# live transcripts --------------------------------------------------------------

class LiveTranscriptPayload(TypedDict, total=False):
    """A live transcript POST from a ``*_streaming`` provider.

    These POSTs are **not signed**: put a secret token in the webhook URL and
    check it. ``meeting_captions`` uses :class:`LiveCaptionPayload` instead.
    """

    bot_id: str
    speakerName: str
    speakerId: str
    timestamp: str
    transcript: str
    """The text. In ``word_level`` mode, the single word."""
    utterance: str
    """The utterance so far. ``""`` in ``word_level`` mode."""
    words: List[Dict[str, Any]]
    is_final: bool
    """``raw`` mode: ``False`` on interim results, ``True`` on the final one."""
    end_of_turn: bool
    """``True`` when the speaker's turn ended (AssemblyAI finals, and every ``sentence`` POST)."""
    turn_order: int
    transcription_mode: Union[TranscriptionMode, str]


class LiveCaption(TypedDict, total=False):
    text: str
    speakerName: str


class LiveCaptionPayload(TypedDict, total=False):
    """A live POST from the ``meeting_captions`` provider."""

    type: Literal["caption"]
    bot_id: str
    caption: LiveCaption


# custom functions ---------------------------------------------------------------

class CustomFunctionResponseVariable(TypedDict):
    name: str
    path: str
    """Dot notation, for example ``data.id``."""


class _CustomFunctionRequired(TypedDict):
    name: str
    """Unique per agent."""
    description: str
    """Tells the model when to call the function. Up to 1024 characters."""
    url: str
    """Public HTTPS URL."""


class CustomFunction(_CustomFunctionRequired, total=False):
    """One entry of ``agent.custom_functions``: an HTTPS endpoint a MIA agent can call."""

    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    """Default ``POST``."""
    headers: Dict[str, str]
    query_params: Dict[str, Union[str, int, float, bool]]
    """Flat object of scalar values."""
    parameters: Dict[str, Any]
    """JSON Schema object for the arguments."""
    timeout_s: float
    """1-120. Default 30."""
    retries: int
    """0-5. Default 2."""
    response_cap_chars: int
    """1000-50000. Default 15000."""
    payload_args_only: bool
    """Send only the arguments as the body, not the :class:`CustomFunctionCall` envelope."""
    include_speaker_details: bool
    speak_during_execution: bool
    speak_after_execution: bool
    speak_during_prompt: str
    """What the agent says while the call runs. Up to 500 characters."""
    response_variables: List[CustomFunctionResponseVariable]
    """Save values from the response as dynamic variables. Up to 20."""


class _CustomFunctionCallBotRequired(TypedDict):
    bot_id: str


class CustomFunctionCallBot(_CustomFunctionCallBotRequired, total=False):
    dynamic_vars: Dict[str, Any]
    agent_id: str
    speaker: Any
    """With ``include_speaker_details``."""


class CustomFunctionCall(TypedDict):
    """The body MIA sends to a :class:`CustomFunction` URL.

    With ``payload_args_only`` the body is only ``args``. The request also
    carries the ``X-Bot-ID`` header, and ``X-Agent-ID`` when known. Read either
    shape with :func:`meetstream.parse_custom_function_call`.
    """

    name: str
    bot: CustomFunctionCallBot
    args: Dict[str, Any]


# ----------------------------------------------------------- Zoom RTMS ---

class ZoomRtmsStream(TypedDict):
    """The ``zoom_rtms`` block of ``zoom_rtms.create``.

    ``meeting_uuid``, ``rtms_stream_id`` and ``server_urls`` come from Zoom's
    ``meeting.rtms_started`` webhook. ``signature`` is the lowercase hex
    HMAC-SHA256 of ``"{client_id},{meeting_uuid},{rtms_stream_id}"`` keyed by
    your Zoom app's client secret, computed on your server.
    """

    meeting_uuid: str
    rtms_stream_id: str
    server_urls: Union[str, List[str]]
    signature: str


class _ZoomRtmsStartRequired(TypedDict):
    zoom_rtms: ZoomRtmsStream


class ZoomRtmsStartParams(_ZoomRtmsStartRequired, total=False):
    """Body of ``POST /zoom_rtms``. Bot-only fields (``meeting_link`` and
    similar) are rejected with 400."""

    bot_name: str
    callback_url: str
    custom_attributes: Dict[str, Any]
    recording_config: Dict[str, Any]
    live_transcription_required: Dict[str, Any]
    live_audio_required: Dict[str, Any]
    live_video_required: Dict[str, Any]
    video_required: bool
    video_separate_streams: bool
    audio_separate_streams: bool
    audio_separate_mp3: bool
    automatic_leave: Dict[str, Any]
    """Only ``in_call_recording_timeout`` (600 to 18000 seconds)."""


class ZoomRtmsSession(TypedDict, total=False):
    """A Zoom RTMS session (``zoom_rtms.create`` and ``zoom_rtms.get``).

    ``platform`` is ``"ZoomRTMS"``. ``links.leave`` is the leave path.
    """

    id: str
    bot_id: str
    platform: str
    status: Dict[str, Any]
    status_changes: List[Dict[str, Any]]
    recordings: List[Dict[str, Any]]
    zoom_rtms: Dict[str, Any]
    transcript_id: str
    created_at: str
    links: Dict[str, str]
