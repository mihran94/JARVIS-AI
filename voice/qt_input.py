"""Bounded worker-thread recording from the exact Qt endpoint chosen in Settings."""
from contextlib import closing
from time import monotonic, sleep

from voice.errors import VoiceUnavailable


class SelectedMicrophone:
    def __init__(self, device):
        self.device = device

    def blocks(self, seconds, consent, cancelled):
        import numpy as np
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSource, QMediaDevices

        consent.require_listening()
        if cancelled():
            return
        if self.device.isNull() or not any(d.id() == self.device.id() for d in QMediaDevices.audioInputs()):
            raise VoiceUnavailable('The selected microphone is disconnected. Check Audio devices.')
        fmt = self.device.preferredFormat()
        types = {QAudioFormat.SampleFormat.Float: ('<f4', 1),
                 QAudioFormat.SampleFormat.Int16: ('<i2', 32768),
                 QAudioFormat.SampleFormat.Int32: ('<i4', 2147483648)}
        if fmt.sampleFormat() not in types or not fmt.isValid():
            raise VoiceUnavailable('The selected microphone has an unsupported audio format.')
        dtype, scale = types[fmt.sampleFormat()]
        rate = fmt.sampleRate()
        frames = max(1, rate // 20)
        size = fmt.bytesForFrames(frames)
        source = QAudioSource(self.device, fmt)
        try:
            stream = source.start()
            until = monotonic() + seconds
            while monotonic() < until and not cancelled():
                consent.require_listening()
                QCoreApplication.processEvents()  # Only this capture thread's Qt events.
                if stream is None or source.error() != QAudio.Error.NoError:
                    raise VoiceUnavailable('The selected microphone stopped delivering audio.')
                if stream.bytesAvailable() < size:
                    sleep(0.01)
                    continue
                raw = bytes(stream.read(size))
                if len(raw) != size:
                    raise VoiceUnavailable('The selected microphone returned an incomplete audio block.')
                data = np.frombuffer(raw, dtype=dtype).reshape(frames, fmt.channelCount())
                mono = data.mean(axis=1, dtype=np.float32) / scale
                yield np.interp(np.arange(800) * rate / 16000, np.arange(frames), mono).astype('float32')
        finally:
            source.stop()

    def utterance(self, seconds, consent, cancelled, level=None):
        import numpy as np
        blocks = []
        last_voice = None
        with closing(self.blocks(seconds, consent, cancelled)) as capture:
            for samples in capture:
                energy = float(np.sqrt(np.mean(samples ** 2)))
                if level:
                    level(min(100, round(energy * 400)))
                blocks.append(samples)
                if energy >= 0.006:
                    last_voice = monotonic()
                elif last_voice is not None and monotonic() - last_voice >= 0.8:
                    break
        consent.require_listening()
        return np.concatenate(blocks) if last_voice is not None and not cancelled() else None
