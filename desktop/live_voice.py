"""Explicit, session-only Gemini Live audio chat for the desktop."""
import base64
import binascii
import json
from time import monotonic

import numpy as np
from PySide6.QtCore import QObject, QTimer, QUrl, QUrlQuery, Signal
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QAudioSource, QMediaDevices
from PySide6.QtWebSockets import QWebSocket

from desktop.audio_test import AudioTest
from desktop.audio_echo import PlaybackEchoFilter
from desktop.audio_aec import AcousticEchoFilter
from desktop.audio_noise import MicrophoneRumbleFilter


MODEL = 'gemini-3.8-live'
VOICE = 'Achird'
ENDPOINT = (
    'wss://generativelanguage.googleapis.com/ws/'
    'google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent'
)
OUTPUT_RATE = 24000
MAX_AUDIO_QUEUE = 16_000_000
MAX_QUEUED_AUDIO_MS = 60_000
SPEAKER_TAIL_MS = 450
PLAYBACK_LEAD_MS = 180
SPEAKER_BUFFER_MS = 250


#: The reply languages the Live session can be told to use.
REPLY_LANGUAGE_CODES = {'en': ['en-IN'], 'ta': ['ta-IN', 'en-IN'],
                        'fr': ['fr-FR', 'en-IN']}

#: The instruction that makes the session match the owner's language.
AUTO_LANGUAGE_GUIDANCE = (
    'Reply in the same language the owner just used. English, Tamil and French '
    'are supported, and the owner may switch between them at any time in the '
    'same conversation. When the owner mixes languages in one sentence, reply '
    'in the main language of that sentence and keep the other words exactly '
    'as they were spoken. When the owner asks for another language in words, '
    'use that language for that reply and keep the language of the '
    'conversation unchanged. Keep app names, numbers, filenames and technical '
    'terms exactly as they are. A short unclear word is not a reason to change '
    'language; ask one short question instead.'
)


def setup_message(guidance, *, tamil_tanglish=False, preferred_name='', reply_language='auto'):
    transcription = {}
    language = (reply_language or 'auto')
    if language == 'auto':
        # Automatic mode must not restrict the input language. The model
        # decides the language of each turn, and the guidance tells it how
        # to reply (LANG-03, LANG-04).
        guidance = AUTO_LANGUAGE_GUIDANCE + ' ' + guidance
    elif language == 'ta':
        transcription = {'languageCodes': list(REPLY_LANGUAGE_CODES['ta'])}
    if tamil_tanglish:
        transcription = {'languageCodes': list(REPLY_LANGUAGE_CODES['ta']),
                         'customVocabulary': ['வவுனியா', 'Vavuniya', 'இலங்கை', 'Sri Lanka',
                                              'யாழ்ப்பாணம்', 'Jaffna', 'முல்லைத்தீவு', 'Mullaitivu']}
        guidance += (' Sri Lankan Tamil place names include வவுனியா (Vavuniya), யாழ்ப்பாணம் (Jaffna), '
                     'முல்லைத்தீவு (Mullaitivu). Preserve the requested town distinctly from the country '
                     'இலங்கை (Sri Lanka). Ask which place if the audio is unclear.')
        guidance += (
            ' The speaker regularly switches between conversational Tamil and English '
            'within one sentence. Treat the whole utterance as one turn. Preserve English '
            'words, app names and numbers in their original form. In Match My Message mode, '
            'reply naturally in spoken Tamil with English words where they fit, following '
            'the speaker’s own mix. Honor an explicit request for another reply language. '
            'If a detail is unclear, ask about only that detail instead of guessing.'
        )
    if preferred_name:
        transcription.setdefault('customVocabulary', []).append(preferred_name)
    setup = {
        'model': f'models/{MODEL}',
        'generationConfig': {
            'responseModalities': ['AUDIO'],
            'speechConfig': {'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': VOICE}}},
        },
        'inputAudioTranscription': transcription,
        'outputAudioTranscription': {},
        'systemInstruction': {'parts': [{'text': guidance}]},
    }
    setup['realtimeInputConfig'] = {
        'activityHandling': 'START_OF_ACTIVITY_INTERRUPTS',
        'automaticActivityDetection': {
            # Quiet background must not repeatedly cancel the model's answer.
            # Keep real speech barge-in and allow Tamil/Tanglish pauses.
            'startOfSpeechSensitivity': 'START_SENSITIVITY_LOW',
            'endOfSpeechSensitivity': 'END_SENSITIVITY_LOW',
            'silenceDurationMs': 1000,
            'prefixPaddingMs': 300,
        },
    }
    return {'setup': setup}


def playback_pcm(raw, rate_hz, channels):
    samples = np.frombuffer(raw, dtype='<i2')
    if rate_hz != OUTPUT_RATE and len(samples):
        positions = np.arange(round(len(samples) * rate_hz / OUTPUT_RATE)) * OUTPUT_RATE / rate_hz
        samples = np.interp(positions, np.arange(len(samples)), samples).astype('<i2')
    return np.repeat(samples, channels).tobytes()


def microphone_pcm(raw, channels, sample_format):
    is_float = sample_format == QAudioFormat.SampleFormat.Float
    dtype = np.dtype('<f4' if is_float else '<i2')
    frame_bytes = channels * dtype.itemsize
    usable = len(raw) - len(raw) % frame_bytes
    samples = np.frombuffer(raw[:usable], dtype=dtype)
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if is_float:
        samples = np.nan_to_num(samples, nan=0.0)
        samples = np.clip(samples, -1.0, 32767 / 32768) * 32768
    return samples.astype('<i2', copy=False)


class LiveVoice(QObject):
    reconnect_requested = Signal()
    audio_device_lost = Signal()
    state_changed = Signal(str)
    status = Signal(str)
    turn_finished = Signal(str, str)
    heard_changed = Signal(str)
    reply_changed = Signal(str)
    audio_level = Signal(int)
    output_level = Signal(int)
    diagnostics = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = 'idle'
        self.socket = None
        self.capture = self.player = None
        self.input = self.output = None
        self.pending = bytearray()
        self.buffer_until = None
        self.completed_turns = []
        # Valid only during a final user-turn signal from this exact socket.
        self.final_turn_socket = None
        self.echo_filter = PlaybackEchoFilter()
        self.noise_filter = MicrophoneRumbleFilter()
        self.noise_reduction = True
        self.transcript = ['', '']
        self.ignore_reply = False
        self.reply_complete = False
        self.overlapping_input = ''
        self.muted = False
        self.readout = ''
        self.readout_finished = False
        self.input_audio_bytes = 0
        self.received_audio_bytes = 0
        self.written_audio_bytes = 0
        self.playback_underruns = 0
        self.interruptions = 0
        self.audio_events = []
        self.frame_provider = None
        self.retry_pending = False
        self.retry_after_ms = 0
        self.retry_not_before = 0.0
        self.look_request = None
        self.look_timer = QTimer(self, singleShot=True, interval=200)
        self.look_timer.timeout.connect(self.finish_look)
        self.video_timer = QTimer(self, interval=1000)
        self.video_timer.timeout.connect(self.send_camera_frame)
        self.connection_timer = QTimer(self, singleShot=True, interval=12000)
        self.connection_timer.timeout.connect(
            self.connection_timed_out)
        self.play_timer = QTimer(self, interval=20)
        self.play_timer.timeout.connect(self.flush_audio)
        self.speaker_tail = QTimer(self, singleShot=True, interval=SPEAKER_TAIL_MS)
        self.speaker_tail.timeout.connect(self.finish_playback)

    @property
    def active(self):
        return self.state != 'idle'

    def set_state(self, value):
        if value != self.state:
            self.state = value
            self.state_changed.emit(value)

    def set_muted(self, muted):
        if muted != self.muted:
            self.muted = muted
            if self.player is not None:
                self.player.setVolume(0.0 if muted else 1.0)

    def report_audio(self, event):
        # Counts only: never retain microphone samples, transcripts or keys.
        self.audio_events.append({'event': event, 'state': self.state,
                                  'received': self.received_audio_bytes,
                                  'written': self.written_audio_bytes,
                                  'pending': len(self.pending)})
        self.audio_events = self.audio_events[-16:]
        self.diagnostics.emit({
            'event': event, 'state': self.state, 'muted': self.muted,
            'input_bytes': self.input_audio_bytes,
            'received_bytes': self.received_audio_bytes,
            'written_bytes': self.written_audio_bytes,
            'underruns': self.playback_underruns,
            'pending_bytes': len(self.pending), 'speaker_open': self.output is not None,
            'interruptions': self.interruptions, 'events': list(self.audio_events),
            'echo_cancellation': isinstance(self.echo_filter, AcousticEchoFilter)
                                 and self.echo_filter.available,
        })

    def start(self, key, guidance, *, tamil_tanglish=False, preferred_name='', readout='',
              microphone=None, output_device=None, reply_language='auto'):
        if self.active:
            return
        self.retry_pending = False
        self.retry_after_ms = 0
        self.retry_not_before = 0.0
        mic = microphone if microphone is not None else QMediaDevices.defaultAudioInput()
        speaker = output_device if output_device is not None else QMediaDevices.defaultAudioOutput()
        input_format = mic.preferredFormat()
        usable_input = (not mic.isNull() and mic.isFormatSupported(input_format)
                        and input_format.sampleFormat() in (
                            QAudioFormat.SampleFormat.Int16, QAudioFormat.SampleFormat.Float))
        self.input_format = input_format if usable_input else None
        self.output_format = None if speaker.isNull() else AudioTest.pcm_format(speaker)
        if self.output_format is None or (not readout and self.input_format is None):
            self.status.emit('Live Voice needs a working selected Windows microphone and speaker.')
            return
        self.readout = readout
        self.readout_finished = False
        if not readout:
            self.capture = QAudioSource(mic, self.input_format, self)
            self.capture.stateChanged.connect(self.audio_state_changed)
        self.output_device = speaker
        self.player = self.create_speaker()
        self.echo_filter.clear()
        if not readout:
            # Buffer capacity is not the acoustic delay. Let AEC estimate the
            # actual render/capture latency instead of treating 250 ms as delay.
            aec = AcousticEchoFilter(self.input_format.sampleRate(), noise_reduction=self.noise_reduction)
            self.echo_filter = aec if aec.available else PlaybackEchoFilter()
        socket = self.socket = QWebSocket(parent=self)
        setup = setup_message(guidance, tamil_tanglish=tamil_tanglish,
                              preferred_name=preferred_name, reply_language=reply_language)
        socket.connected.connect(lambda: self.send(setup) if self.socket is socket else None)
        socket.textMessageReceived.connect(lambda data: self.receive_from(socket, data))
        socket.binaryMessageReceived.connect(lambda data: self.receive_from(socket, bytes(data)))
        socket.errorOccurred.connect(self.connection_lost)
        socket.disconnected.connect(self.connection_lost)
        url = QUrl(ENDPOINT)
        query = QUrlQuery()
        query.addQueryItem('key', key)
        url.setQuery(query)
        self.set_state('connecting')
        self.connection_timer.start()
        socket.open(url)

    def create_speaker(self):
        player = QAudioSink(self.output_device, self.output_format, self)
        # The GUI pumps PCM every 20 ms. A device's very small default buffer
        # can drain between ticks or while a popup paints on Windows.
        player.setBufferSize(self.output_format.bytesForDuration(SPEAKER_BUFFER_MS * 1000))
        player.setVolume(0.0 if self.muted else 1.0)
        player.stateChanged.connect(self.audio_state_changed)
        return player

    def send(self, payload):
        if self.socket is not None:
            self.socket.sendTextMessage(json.dumps(payload, separators=(',', ':')))

    def look_at(self, image, question):
        socket = self.socket
        if not self.active or socket is None or self.readout or not image:
            return False
        self.look_request = (socket, image, question)
        self.look_timer.start()
        self.status.emit('Looking at the current camera view…')
        return True

    def finish_look(self):
        request, self.look_request = self.look_request, None
        if request is None:
            return
        socket, image, question = request
        if self.socket is not socket or not self.active or self.readout:
            return
        if self.frame_provider is not None:
            image = self.frame_provider()
        if not image:
            self.status.emit('Camera view is unavailable. Turn on Camera and wait for a fresh frame.')
            return
        # Bind the question to this exact frame; realtime modality streams
        # do not guarantee ordering between video and text.
        self.send({'clientContent': {'turns': [{'role': 'user', 'parts': [
            {'inlineData': {'mimeType': 'image/jpeg',
                            'data': base64.b64encode(image).decode('ascii')}},
            {'text': question},
        ]}], 'turnComplete': True}})

    def connection_lost(self, *_):
        if self.sender() is self.socket:
            reconnect = not self.readout
            reason = self.socket.closeReason().casefold()
            quota = any(word in reason for word in ('quota', 'resource_exhausted', 'billing'))
            self.retry_after_ms = 900000 if quota else 0
            self.retry_not_before = monotonic() + self.retry_after_ms / 1000
            self.retry_pending = reconnect
            self.stop('Gemini voice quota is unavailable. Automatic retry in 15 minutes.' if quota else
                      'Gemini Live disconnected. Check Gemini access or start Live Voice again.')
            if reconnect:
                self.reconnect_requested.emit()
            self.retry_pending = False

    def connection_timed_out(self):
        reconnect = not self.readout and self.state == 'connecting'
        self.retry_pending = reconnect
        self.stop('Gemini Live did not connect. Check your provider and network.')
        if reconnect:
            self.reconnect_requested.emit()
        self.retry_pending = False

    def audio_state_changed(self, state):
        if (self.sender() is self.player and state == QAudio.State.IdleState
                and self.state == 'speaking' and not self.reply_complete):
            self.playback_underruns += 1
        if (state == QAudio.State.StoppedState and self.active
                and self.sender() in (self.capture, self.player)
                and self.sender().error() != QAudio.Error.NoError):
            self.audio_device_lost.emit()
            if self.active:
                self.stop('Live Voice lost the microphone or speaker. Check Windows audio settings.')

    def open_audio(self):
        self.connection_timer.stop()
        self.output = self.player.start()
        if self.player is None:
            return
        if self.readout:
            if self.output is None:
                self.stop('Could not open the speaker for Gemini.')
                return
            self.play_timer.start()
            self.set_state('speaking')
            self.send({'clientContent': {'turns': [{'role': 'user', 'parts': [
                {'text': self.readout}]}], 'turnComplete': True}})
            self.connection_timer.start(45000)
            return
        self.input = self.capture.start()
        if self.capture is None:
            return
        if self.input is None or self.output is None:
            self.stop('Could not open the Windows audio devices for Live Voice.')
            return
        self.input.readyRead.connect(self.send_audio)
        self.play_timer.start()
        self.set_state('listening')
        self.send_camera_frame()
        self.video_timer.start()
        self.status.emit('Live Voice is listening. Speak naturally, or select Stop Live Voice to close the mic.')

    def send_audio(self):
        if self.input is None:
            return
        pcm = bytes(self.input.readAll())
        if not pcm or self.state not in ('listening', 'speaking', 'thinking'):
            return
        samples = microphone_pcm(pcm, self.input_format.channelCount(), self.input_format.sampleFormat())
        if not len(samples):
            return
        samples = self.echo_filter.filter(samples, self.input_format.sampleRate())
        if not len(samples):
            return
        if self.noise_reduction:
            samples = self.noise_filter.process(samples, self.input_format.sampleRate())
        peak = max(abs(int(samples.min())), abs(int(samples.max())))
        self.audio_level.emit(round(peak * 100 / 32768))
        if self.socket is not None and self.socket.bytesToWrite() > 128_000:
            self.stop('Live Voice connection is too slow to keep up with microphone audio.')
            return
        rate = self.input_format.sampleRate()
        self.input_audio_bytes += samples.nbytes
        self.send({'realtimeInput': {'audio': {
            'mimeType': f'audio/pcm;rate={rate}',
            'data': base64.b64encode(samples.tobytes()).decode('ascii'),
        }}})

    def send_camera_frame(self):
        if (self.state not in ('listening', 'speaking', 'thinking') or self.readout
                or self.socket is None or self.frame_provider is None
                or self.socket.bytesToWrite() > 128_000):
            return
        frame = self.frame_provider()
        if frame:
            self.send({'realtimeInput': {'video': {
                'mimeType': 'image/jpeg', 'data': base64.b64encode(frame).decode('ascii'),
            }}})

    def receive_from(self, socket, raw):
        # abort/deleteLater can leave queued messages from the previous session.
        if self.socket is socket:
            self.receive(raw)

    def emit_finished_turn(self, turn, socket):
        if not self.active or self.socket is not socket:
            return
        self.final_turn_socket = socket if not self.readout else None
        try:
            self.turn_finished.emit(*turn)
        finally:
            self.final_turn_socket = None

    def receive(self, raw):
        if not self.active:
            return
        socket = self.socket
        try:
            packet = json.loads(raw)
            if packet.get('error'):
                self.stop('Gemini Live could not complete the request. Check the model and connection in AI Providers.')
                return
            if 'setupComplete' in packet and self.state == 'connecting':
                self.open_audio()
                return
            if 'goAway' in packet:
                reconnect = not self.readout
                self.retry_pending = reconnect
                self.stop('Gemini Live ended this session. Start Live Voice to continue.')
                if reconnect:
                    self.reconnect_requested.emit()
                self.retry_pending = False
                return
            content = packet.get('serverContent', {})
            interrupted = bool(content.get('interrupted'))
            new_speech = bool(content.get('inputTranscription', {}).get('text', '').strip())
            if new_speech and self.state == 'thinking':
                self.set_state('listening')
            # Input transcripts may arrive after the first reply audio chunk.
            # Only an explicit interruption cancels queued playback.
            cutoff = interrupted
            previous_overlap = self.overlapping_input
            if new_speech and self.state == 'speaking' and not interrupted:
                fragment = content['inputTranscription']['text']
                self.overlapping_input = (previous_overlap + fragment)[:16000]
            if interrupted:
                self.interruptions += 1
                self.report_audio('interrupted')
                self.transcript = ['', '']
                self.ignore_reply = True
                self.interrupt()
                if not self.active or self.socket is not socket:
                    return
                if previous_overlap:
                    self.transcript[0] = previous_overlap
                self.overlapping_input = ''
            if new_speech or (interrupted and previous_overlap):
                self.ignore_reply = False
            for index, field in enumerate(('inputTranscription', 'outputTranscription')):
                if index == 0 or (not self.ignore_reply and not cutoff):
                    first_input = index == 0 and not self.transcript[0]
                    fragment = content.get(field, {}).get('text', '')
                    self.transcript[index] = (self.transcript[index] + fragment)[:16000]
                    if index == 0 and fragment:
                        if first_input:
                            self.report_audio('input_heard')
                        self.heard_changed.emit(self.transcript[0].strip())
                        if not self.active or self.socket is not socket:
                            return
                    elif index == 1 and fragment and not self.readout:
                        if self.state == 'listening':
                            self.set_state('thinking')
                        self.reply_changed.emit(self.transcript[1].strip())
                        if not self.active or self.socket is not socket:
                            return
            if not self.ignore_reply and not cutoff:
                for part in content.get('modelTurn', {}).get('parts', []):
                    data = part.get('inlineData', {})
                    if data.get('mimeType', '').startswith('audio/pcm'):
                        raw_audio = base64.b64decode(data['data'], validate=True)
                        if self.readout:
                            self.connection_timer.stop()
                        self.received_audio_bytes += len(raw_audio)
                        self.queue_audio(raw_audio)
                        if not self.active or self.socket is not socket:
                            return
            if content.get('generationComplete') and not self.ignore_reply and not cutoff:
                # Audio generation can finish before the server closes the
                # conversation turn. Release short buffered audio and the
                # Speaking state without dispatching an unfinished command.
                self.reply_complete = True
                self.flush_audio()
                self.report_audio('generation_complete')
            if content.get('turnComplete') and not (cutoff and (new_speech or previous_overlap)):
                if self.state == 'thinking':
                    self.set_state('listening')
                self.overlapping_input = ''
                self.reply_complete = True
                self.report_audio('turn_complete')
                completed = self.transcript
                self.transcript = ['', '']
                self.ignore_reply = False
                if self.readout:
                    self.readout_finished = True
                    self.connection_timer.stop()
                    self.flush_audio()
                elif any(line.strip() for line in completed):
                    turn = tuple(line.strip() for line in completed)
                    if self.state == 'speaking':
                        if len(self.completed_turns) >= 8:
                            self.stop('Live Voice could not finish playing the buffered replies.')
                            return
                        self.completed_turns.append(turn)
                    else:
                        self.emit_finished_turn(turn, socket)
        except (AttributeError, KeyError, ValueError, TypeError, binascii.Error):
            self.stop('Gemini Live returned an unsupported audio response.')

    def queue_audio(self, raw):
        if self.output is None:
            return
        self.speaker_tail.stop()
        self.reply_complete = False
        if self.readout:
            self.connection_timer.start(12000)
        # When the sink has drained, briefly accumulate network packets before playback.
        if raw and not self.pending and self.player.state() == QAudio.State.IdleState:
            self.buffer_until = monotonic() + PLAYBACK_LEAD_MS / 1000
        self.pending.extend(playback_pcm(raw, self.output_format.sampleRate(),
                                         self.output_format.channelCount()))
        limit = min(MAX_AUDIO_QUEUE, self.output_format.bytesForDuration(MAX_QUEUED_AUDIO_MS * 1000))
        if len(self.pending) > limit:
            self.stop('Live Voice exceeded the one-minute buffered reply limit. Ask for a shorter reply.')
            return
        self.set_state('speaking')
        self.flush_audio()

    def flush_audio(self):
        if self.output is None:
            return
        if self.pending:
            if self.buffer_until is not None:
                target = self.output_format.bytesForDuration(PLAYBACK_LEAD_MS * 1000)
                if (not self.reply_complete and len(self.pending) < target
                        and monotonic() < self.buffer_until):
                    return
                self.buffer_until = None
            available = min(len(self.pending), self.player.bytesFree())
            if available > 0:
                chunk = bytes(self.pending[:available])
                written = self.output.write(chunk)
                if written < 0:
                    self.stop('Live Voice could not write to the speaker.')
                else:
                    self.written_audio_bytes += written
                    played = microphone_pcm(chunk[:written], self.output_format.channelCount(),
                                            self.output_format.sampleFormat())
                    if len(played):
                        if not self.muted:
                            self.echo_filter.played(played, self.output_format.sampleRate())
                        peak = max(abs(int(played.min())), abs(int(played.max())))
                        self.output_level.emit(0 if self.muted else round(peak * 100 / 32768))
                    del self.pending[:written]
        elif self.readout:
            if self.readout_finished and self.player.state() == QAudio.State.IdleState:
                self.stop('Gemini finished reading aloud.')
        elif (self.reply_complete and self.state == 'speaking' and self.player.state() == QAudio.State.IdleState
              and not self.speaker_tail.isActive()):
            self.output_level.emit(0)
            # Windows can finish playback before the speaker echo has reached the mic.
            self.speaker_tail.start()

    def finish_playback(self):
        if (self.state != 'speaking' or self.readout or not self.reply_complete
                or self.pending or self.player is None or self.player.state() != QAudio.State.IdleState):
            return
        socket = self.socket
        turns, self.completed_turns = self.completed_turns, []
        self.set_state('listening')
        self.report_audio('playback_finished')
        for turn in turns:
            if self.state != 'listening' or self.socket is not socket:
                break
            self.emit_finished_turn(turn, socket)

    def interrupt(self):
        if self.state != 'speaking':
            return
        if self.readout:
            self.stop()
            return
        self.transcript = ['', '']
        self.ignore_reply = True
        self.overlapping_input = ''
        self.speaker_tail.stop()
        self.buffer_until = None
        self.pending.clear()
        self.echo_filter.clear()
        self.completed_turns.clear()
        self.output_level.emit(0)
        player, self.player = self.player, None
        self.output = None
        player.reset()
        player.deleteLater()
        if not self.active:
            return
        # A reset Windows sink can report Idle yet accept no further writes.
        # A fresh sink also guarantees that no abandoned reply remains queued.
        player = self.player = self.create_speaker()
        output = player.start()
        if not self.active or self.player is not player:
            return
        self.output = output
        if self.output is None:
            self.stop('Live Voice could not reopen the speaker.')
            return
        self.reply_changed.emit('')
        self.set_state('listening')


    def stop(self, message='Live Voice stopped. The microphone is closed.'):
        self.final_turn_socket = None
        self.look_timer.stop()
        self.look_request = None
        if not self.active:
            return
        self.report_audio('stopped')
        self.connection_timer.stop()
        self.play_timer.stop()
        self.video_timer.stop()
        self.speaker_tail.stop()
        socket, self.socket = self.socket, None
        capture, self.capture = self.capture, None
        player, self.player = self.player, None
        self.input = self.output = None
        self.buffer_until = None
        self.pending.clear()
        self.completed_turns.clear()
        self.echo_filter.clear()
        self.noise_filter.clear()
        self.transcript = ['', '']
        self.ignore_reply = False
        self.reply_complete = False
        self.overlapping_input = ''
        self.readout = ''
        self.readout_finished = False
        if socket is not None:
            socket.abort()
            socket.deleteLater()
        if capture is not None:
            capture.stop()
            capture.deleteLater()
        if player is not None:
            player.reset()
            player.deleteLater()
        self.audio_level.emit(0)
        self.output_level.emit(0)
        self.set_state('idle')
        self.status.emit(message)
