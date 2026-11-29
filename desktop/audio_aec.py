"""Local, full-duplex echo cancellation using the actual speaker reference."""
from collections import deque

import numpy as np

try:
    from pywebrtc_audio import AudioProcessor
except ImportError:
    AudioProcessor = None


class AcousticEchoFilter:
    """Keep WebRTC's 10 ms framing across arbitrary Qt capture callbacks.

    The reference is audio accepted by QAudioSink, not audio arriving from the
    network. Its queue therefore includes the sink's measured playback delay.
    No microphone gate is used: simultaneous user speech stays in the output.
    """

    def __init__(self, rate, delay_ms=0, *, noise_reduction=False):
        self.rate = rate
        self.frame = rate // 100
        self.processor = (AudioProcessor(sample_rate=rate, echo_cancellation=True,
                                         stream_delay_ms=delay_ms,
                                         noise_suppression=noise_reduction, ns_level=1)
                          if AudioProcessor is not None and rate >= 8000 and rate % 100 == 0 else None)
        self.clear()

    @property
    def available(self):
        return self.processor is not None

    def clear(self):
        self.near = np.empty(0, dtype=np.int16)
        self.far = deque()
        self.far_count = 0
        if self.processor is not None:
            self.processor.reset()

    def played(self, samples, rate):
        if not self.available or not len(samples):
            return
        if rate != self.rate:
            positions = np.arange(round(len(samples) * self.rate / rate)) * rate / self.rate
            samples = np.interp(positions, np.arange(len(samples)), samples).astype(np.int16)
        self.far.append(samples.copy())
        self.far_count += len(samples)
        # Bound reference memory if capture pauses or a device disconnects.
        while self.far_count > self.rate and self.far:
            self.far_count -= len(self.far.popleft())

    def take_reference(self):
        result = np.zeros(self.frame, dtype=np.int16)
        offset = 0
        while self.far and offset < self.frame:
            part = self.far.popleft()
            count = min(len(part), self.frame - offset)
            result[offset:offset + count] = part[:count]
            if count < len(part):
                self.far.appendleft(part[count:])
            self.far_count -= count
            offset += count
        return result

    def filter(self, samples, rate):
        if not self.available or rate != self.rate:
            return samples
        self.near = np.concatenate((self.near, samples))
        output = []
        while len(self.near) >= self.frame:
            near, self.near = self.near[:self.frame], self.near[self.frame:]
            output.append(self.processor.process(near, self.take_reference()))
        return np.concatenate(output) if output else np.empty(0, dtype=np.int16)
