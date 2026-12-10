# Changelog

All notable changes to `meetstream-sdk`.

## 1.6.2 (2026-12-11)

### Fixed

- `meetstream._telemetry.send()` sent an event whenever it was called, even with telemetry off. A tool that imported the package and called it with made-up values put 34 junk `sdk_request` events in our analytics on 3 and 9 December. `send()` now sends nothing unless telemetry is on (`MEETSTREAM_TELEMETRY=1` or a client built with `telemetry=True`). No API call was ever affected.
- Telemetry stays off under test and fuzz runners (`pytest`, `hypothesis`, `atheris`) and when `CI` is set, even when turned on. Set `MEETSTREAM_TELEMETRY_TEST=1` to test the sender itself.

### Changed

- Opt-in telemetry (still off by default): every `sdk_request` property is checked against a fixed allow-list before sending. `method` is always an SDK method name or `other`, never an attribute name or caller input; `status_class` is one of `2xx`, `3xx`, `4xx`, `5xx`, `network`, `timeout` or `unknown`. Events now also carry `ok`, `error_type`, `http_status`, `duration_ms` and a per-client random `trace_id`, and network and timeout failures are recorded. Nothing else is sent (MS-2675).

## 1.6.1 (2026-12-11)

### Changed

- README and changelog wording only. No code change.

## 1.6.0 (2026-12-08)

### Added

- `zoom_rtms.create`, `get` and `leave` (sync and async): the Zoom RTMS connection, on `POST /api/v1/zoom_rtms`, `GET /api/v1/zoom_rtms/{bot_id}` and `POST /api/v1/zoom_rtms/{bot_id}/leave`. The request body is unchanged (`zoom_rtms` block plus session options).
- `ZoomRtms` and `AsyncZoomRtms` in `meetstream.resources`; `ZoomRtmsStream`, `ZoomRtmsStartParams` and `ZoomRtmsSession` in `meetstream.types`.

### Deprecated

- `meeting_direct_connect`. It is now an alias of `zoom_rtms`: it calls the new `/api/v1/zoom_rtms` routes instead of the deprecated `/api/v1/meeting_direct_connect` routes, and every call emits `DeprecationWarning`. Same methods, arguments and return values, so existing code keeps working. `MeetingDirectConnect` and `AsyncMeetingDirectConnect` stay importable. Rename to `zoom_rtms`; the alias will be removed in a future major version.

## 1.5.1 (2026-12-03)

### Added

- Anonymous usage telemetry (PostHog), **off by default**. Turn it on with `MEETSTREAM_TELEMETRY=1` (or `true` / `on`) or `MeetStream(telemetry=True)` / `AsyncMeetStream(telemetry=True)`; `DO_NOT_TRACK=1` always turns it off. When on, the first call of each resource method in a process sends one `sdk_request` event with only `sdk`, `sdk_version`, `runtime_version`, `os`, `method`, `status_class` and `$lib`, and an anonymous `distinct_id`. No bodies, URLs, ids, keys, meeting links, transcripts or headers. Sent with `urllib` on a daemon thread, 2 second timeout, never raises. No new dependency. When off, resources are not wrapped and nothing changes.
- `meetstream.USER_AGENT`.

### Changed

- The `User-Agent` header is now `meetstream-sdk/<version> python/<major.minor.micro> (<sys.platform>)` instead of `meetstream-python`. A caller's `User-Agent` (in `default_headers` or per call, any letter case) still replaces it.
- The version lives only in `src/meetstream/_version.py`; `pyproject.toml` reads it (`dynamic = ["version"]`).

## 1.5.0 (2026-11-27)

### Added

- `verify_webhook_signature` and `parse_webhook` take optional keyword arguments `timestamp`, `tolerance_seconds` and `now`. With `tolerance_seconds` set, the delivery is rejected when the signed body's `timestamp` field (ISO 8601 UTC) is missing, cannot be parsed, or is outside the window, or when the `X-MeetStream-Timestamp` header is passed as `timestamp` and does not match it. The window uses the body because the HMAC covers the body, not the header. Off by default; existing calls are unchanged.
- Live transcription types: `jigsawstack_streaming`, `meetstream_streaming`, `sarvam_streaming` and `aws_transcribe` in `TranscriptionProvider` and `TranscriptProvider`; `TranscriptionMode` (`raw` | `sentence` | `word_level`), `StreamingTranscriptionOptions`, `transcription_mode` on `SmallestStreamingOptions`; `LiveTranscriptPayload` and `LiveCaptionPayload` (`meeting_captions`).
- `is_final_segment(payload)`: true for `sentence` and `word_level` POSTs and for `raw` POSTs with `is_final` or `end_of_turn` true; false for interim results.
- MIA custom functions: `CustomFunction`, `CustomFunctionCall` and `CustomFunctionCallBot` types, `BOT_ID_HEADER` (`X-Bot-ID`) and `AGENT_ID_HEADER` (`X-Agent-ID`), and `parse_custom_function_call(body, headers, payload_args_only=False)`, which returns `{"name", "bot_id", "agent_id", "args"}`. The caller states the body shape (envelope by default); it is never guessed from the content. `bot_id` comes from `X-Bot-ID` first, and from `bot.bot_id` only in envelope mode. Every field, `X-Bot-ID` included, is unauthenticated unless the endpoint checks its own secret.
- `bots.send_message(..., metadata=...)` and `bots.send_image(..., img=..., metadata=...)` (sync and async), matching the Node SDK. `img` is base64 (up to 5 MiB); `img_url` is now optional, but one of the two is required (`ValueError` otherwise). Existing calls send the same body as before.

### Changed

- README: only workspace webhook endpoints are signed. Per-bot `callback_url` deliveries and live transcript POSTs are never signed; the README shows the token-in-URL pattern (`MEETSTREAM_WEBHOOK_SECRET`) for them, the optional timestamp window, live `transcription_mode` with `is_final_segment`, and custom function calls.

## 1.4.4 (2026-11-23)

### Changed

- `bots.summary()` (sync and async) warning and docstring now say what to use instead: fetch the transcript (`transcripts.get_by_bot()`, `transcripts.get()` with the `transcript_id` from `bots.detail()`, or `GET /bots/{bot_id}/get_transcript`) and summarize it with your own LLM. The API has no summary endpoint (it is not in https://docs.meetstream.ai/openapi.json). The method still emits `DeprecationWarning` and its HTTP call is unchanged.
- Docstrings for `model.provider: "local_agent"` no longer name the Agent Kit. The local agent (your own coding agent as MIA's brain) runs through the `meetstream` CLI (`meetstream setup` and `meetstream agent serve`) over the MeetStream relay: coming soon. `local_agent.url` is documented as the tunnel address used by the legacy tunnel transport. No type or behaviour change.

## 1.4.3 (2026-11-23)

### Changed

- README and AGENTS.md point to the new `meetstream` CLI (one binary from github.com/meetstream-ai/cli; install with `npm install -g @meetstream/cli`, `pipx install meetstream-cli` or `brew install meetstream-ai/tap/meetstream`). Track 3d (coming soon) now names `meetstream setup` and `meetstream agent serve` over the MeetStream relay instead of the Agent Kit. No code change.

## 1.4.2 (2026-11-22)

### Changed

- README and AGENTS.md use the build tracks: 1. recording bot (1a post-call, 1b live), 2. bridge server (your own stack, local, with free local speech-to-text, LLM and text-to-speech options and a tunnel note), 3. Agents API infra (3a MeetStream's own default keys, 3b bring your own agent infra with LiveKit: coming soon, 3c bring your own keys, 3d local agent: coming soon). The local agent (`model.provider: "local_agent"`, Agent Kit) is no longer shown as available, and the README has no setup steps for it. No code change.

## 1.4.1 (2026-11-21)

### Fixed

- Transcript shape. `get_transcript` segments name the speaker in `participant.name` and hold the text in `words[].text`; the docs said `speaker` / `transcript`. New `TranscriptSegment`, `TranscriptWord`, `TranscriptParticipant` and `TranscriptTimestamp` types, and `segment_speaker()`, `segment_text()` and `segment_start()` helpers, which read this shape and the flat `speaker` / `transcript` shape. Tests cover both.
- Zoom wording in docstrings and type comments: Zoom bots join through your Zoom app (Meeting SDK) with an OBF token (`obf_url`) or a ZAK token (`zak_url`). The text no longer says Zoom needs no setup. `zoom.use_own_app` is unchanged.
- README and AGENTS.md state: "Inbuilt keys work in pipeline mode only: Deepgram (speech-to-text) and OpenAI (LLM and voice). Realtime mode runs on OpenAI and needs your own OpenAI key. Any other provider: bring your own key." `key_source: "meetstream"` works in pipeline mode only.

## 1.4.0 (2026-11-21)

Matches MeetStream API v1.10.0. Same surface as `@meetstream/sdk` 1.4.0.

### Added

- Agents API: `mia.get(agent_config_id)`, `mia.check_local_agent(agent_config_id)` (`GET /mia?check=local_agent`), and `mia.update_live(bot_id, params, wait_for_ack=...)` (same call as `bots.update_mia`). Sync and async.
- `key_source` (`"meetstream"` | `"user"`) on `transcriber`, `model` and `voice` (`KeySource`), for MeetStream's inbuilt keys or your own keys. `is_inbuilt_keys_unavailable(e)` detects the `400` the API returns while inbuilt keys are not on for an account.
- `model.provider: "local_agent"` (needs the local agent feature on for the account) with `MiaLocalAgentConfig` (`url`, `label`, `access`, `require_code`, `owner_only`, `owner_names`, `owner_ids`, `timeout_s`).
- Agent options in `MiaAgentOptions`: `tools` (`current_time`, `weather_now`, `screen`), `desktop`, `chat_input`, `quiet_actions`, `speak_only_when_asked`. `MiaTranscriberConfig.language` (unset, `multi` or `auto` = automatic detection), `MiaVoiceConfig`, `CreateMiaParams`, `LocalAgentCheck`. `UpdateMiaParams` gains `wait_for_ack`.
- `TranscriptFailedError`: a `422` from `get_transcript` carries `status`, `transcript_status`, `transcript_id` and `reason`. It is not retried, and `transcripts.wait_for` stops at once.
- `billing.balance()` for `GET /billing/balance` (`BillingBalance`: `customer_type`, `balance_usd`, `currency`). Available when the endpoint is on for the account; a `404` raises `BalanceUnavailableError` (with `billing_url`), not retried.

### Changed

- README opens with the two ways to integrate (Bot API, Agents API), a fastest path for each, the voice agent setups with prices, and a "Latest docs" section.

## 1.3.0 (2026-11-18)

- `bots.raise_hand`, `bots.lower_hand`, `bots.send_command`, and `bots.update_mia` with `wait_for_ack`.
- `bots.get`, `bots.stop_status`, `bots.screenshot`, `bots.speaker_timeline(download=True)`, `transcripts.get_by_bot`.
- `meeting_direct_connect.create`, `get`, `leave` (Zoom RTMS connection; renamed to `zoom_rtms` in 1.6.0).
- New create fields and providers typed in `meetstream.types`; errors carry `retry_after` and `code`; an in-progress `409` on create is retried with the same key.
- Deprecated: `bots.summary()` and `calendar.toggle_recurrence()`. The API has no route for either.

## 1.2.1 and earlier

See the git history.
