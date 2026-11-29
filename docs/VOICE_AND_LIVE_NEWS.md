# Voice recovery and current news

Gemini Live remains the online conversation voice. The app retrieves current
public-news sources and supplies the verified bulletin to the voice session.
The model briefly acknowledges a new news request, then the app fetches it
after the turn has finished playing. Sources appear in Terminal and the short
Tamil bulletin stays in Chat. No action tools are granted to the model.
Provider quota and network failures are
reported separately. A quota close pauses automatic attempts for 15 minutes;
ordinary connection failures retry with a backoff capped at one minute.

The offline fallback setting authorizes local Ollama for conversations when
Gemini disconnects. It never sends a key to Ollama, retries a partially emitted
answer, or changes the saved preferred chat provider. Native Tamil/Tanglish
capture requires the optional runtime and multilingual weights documented in
`LOCAL_FIRST_ASSISTANT.md`. Offline speech uses the installed Windows Tamil
voice. Gemini's successful reconnect ends local capture before cloud listening
resumes. Connecting again does not interrupt an ongoing local capture until the
cloud handshake succeeds. Mute, Stop and microphone permission still apply.

The optional inference runtime registers only the desktop's own PySide6 DLL
directory on Windows. It does not modify system DLLs or Windows permissions.

## Local service configuration

`JARVIS_OLLAMA_PORT` selects a TCP port, default `11434`, within `1024..65535`.
The host is always `127.0.0.1`. Registry, model supervisor, listing and chat
requests use the same port. Set `OLLAMA_MODELS` to a writable directory when
starting an independently owned model service. An existing service is never
stopped or its model permissions changed by this feature. The normal model
supervisor can start the local service on the selected port.

The exact selected model must be installed and able to answer. A model listing
alone is not successful generation. Models are downloaded only during explicit
setup, never by the wake listener. Slow first model loads have a bounded
90-second read wait and a 180-second generation limit.

## News checks

The News panel remembers region, interval, automatic checking and speech.
The default interval is 30 minutes. Automatic checks deduplicate source URLs,
retain at most 200 fingerprints, and notify for at most six new important
headlines. An unchanged check does not call an AI summarizer or speak again.
News is checked only while JARVIS is running and Stop cancels the schedule.

Public sources include EconomyNext, BBC Tamil, BBC Business and FXStreet.
Each report retains publisher, link and publication time. Live checks exclude
undated, future-dated or older-than-48-hour reports; unavailable/stale feeds are
identified. A fresh fetch time is shown separately from publication time.
Financial headlines are not live currency or gold quotes.

An explicit query such as `வவுனியா நியூஸ் சொல்லு` searches public Tamil news
RSS. Only that bounded topic is sent, without files or conversation history.
Tamil vowel marks are preserved. A detailed request can explain source
summaries, but cannot invent the unseen article body.

When enabled, a new briefing can show the M overlay and read through Gemini
without opening a cloud microphone. It then returns to local wake standby.
An active spoken answer or a partly heard user request is not interrupted by a
briefing. If Gemini is unavailable, authorized local speech is used instead.
