"""Pure design-token and animation policy checks, independent of Qt."""
import pytest
from desktop import mcore_design as design
from desktop import prime_theme


@pytest.mark.parametrize('state,interval', [
    ('idle', 83), ('standby', 83), ('approval', 83), ('listening', 33),
    ('speaking', 33), ('working', 33), ('thinking', 33), ('responding', 33),
    ('stopped', None), ('error', None),
])
def test_state_controls_the_motion_rate(state, interval):
    assert design.motion_interval(state, True, True) == interval
    assert design.motion_interval(state, False, True) is None
    assert design.motion_interval(state, True, False) is None


@pytest.mark.parametrize('sample,expected', [(0, 0), (100, 100), (48.5, 48.5),
    (-4, 0), (102, 100), (float('nan'), 0), (float('inf'), 0), (None, 0), ('bad', 0)])
def test_audio_meter_uses_finite_clamped_samples(sample, expected):
    assert design.measured_level(sample) == expected


def test_shared_dark_theme_uses_the_mcore_tokens():
    assert prime_theme.DARK_PALETTE == design.MCORE_PALETTE
    for token in (design.GROUND, design.PANEL, design.INK, design.MUTED, design.CYAN, design.DANGER):
        assert token.lower() in prime_theme.PRIME_DARK.lower()
    assert design.AUTHOR == 'M. Mihran'


def luminance(color):
    rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
    return sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))


@pytest.mark.parametrize('foreground', [design.INK, design.MUTED, design.CYAN,
    design.SUCCESS, design.ATTENTION, design.DANGER])
@pytest.mark.parametrize('background', [design.GROUND, design.PANEL, design.RAISED])
def test_semantic_text_tokens_have_normal_text_contrast(foreground, background):
    high, low = sorted((luminance(foreground), luminance(background)), reverse=True)
    assert (high + .05) / (low + .05) >= 4.5

