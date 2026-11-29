"""AEC framing, device-rate conversion and double-talk without physical devices."""
import numpy as np

from desktop.audio_aec import AcousticEchoFilter


def test_capture_callbacks_retain_partial_frames_and_the_matching_reference(monkeypatch):
    class Processor:
        def __init__(self, **options):
            assert options['echo_cancellation']
        def reset(self):
            pass
        def process(self, near, far):
            return near - far
    monkeypatch.setattr('desktop.audio_aec.AudioProcessor', Processor)
    echo = AcousticEchoFilter(16000)
    echo.played(np.full(480, 100, np.int16), 48000)
    assert not len(echo.filter(np.full(75, 300, np.int16), 16000))
    result = echo.filter(np.full(85, 300, np.int16), 16000)
    assert np.array_equal(result, np.full(160, 200, np.int16))
    assert not echo.far_count and not len(echo.near)
    echo.played(np.ones(40000, np.int16), 16000)
    assert echo.far_count <= 16000
    echo.clear()
    assert not echo.far_count and not len(echo.near)


def test_native_echo_cancellation_reduces_delayed_echo_and_keeps_double_talk():
    rate = 16000
    random = np.random.default_rng(77)
    far = (random.standard_normal(rate * 8) * 1500).astype(np.int16)
    user = np.zeros(len(far), dtype=np.int16)
    user[rate * 5:] = (random.standard_normal(rate * 3) * 2200).astype(np.int16)
    echo = AcousticEchoFilter(rate, 40)
    assert echo.available, 'Install the pinned runtime AEC dependency before voice acceptance.'
    raw, clean = [], []
    for start in range(0, len(far), 160):
        echo.played(far[start:start + 160], rate)
        near = user[start:start + 160].astype(float)
        if start >= 640:
            near += far[start - 640:start - 480] * .5
        near = near.astype(np.int16)
        raw.extend(near)
        clean.extend(echo.filter(near, rate))
    raw, clean = np.array(raw, float), np.array(clean, float)
    region = slice(rate * 3, rate * 5)
    assert np.mean(clean[region] ** 2) < np.mean(raw[region] ** 2) / 10
    # WebRTC adds a short algorithmic delay. Independent near-end speech must
    # remain correlated with the cleaned output, rather than being hard-muted.
    lo, hi = rate * 6, len(far) - 320
    similarity = max(abs(np.corrcoef(clean[lo + lag:hi + lag], user[lo:hi])[0, 1])
                     for lag in range(320))
    assert similarity > .5
