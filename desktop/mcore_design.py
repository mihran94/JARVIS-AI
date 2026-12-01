"""M-CORE sci-fi design tokens shared by the existing desktop renderers.

The palette is a visual choice only: semantic states still come from the
application's existing state machine and owner-controlled permission policy.

This module is deliberately free of Qt so that every rule here — motion
cadence, colour contrast, token identity — can be checked by an ordinary
unit test on a machine that has no display stack installed.

MOTION MODES
    The HUD v2 reference defines three motion modes instead of the older
    on/off "reduce motion" switch:

        Normal   restrained ring/light motion, full decoration budget
        Economy  lower decorative cadence, fewer painted layers
        Reduced  no orbit, pulse, sweep or parallax at all

    The three modes change *decoration* only. Text, semantic state, consent
    changes and Stop remain immediate in every mode, and a reduced HUD never
    slows down the part that carries authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

AUTHOR = 'M. Mihran'
GROUND = '#030810'
PANEL = '#081522'
RAISED = '#0C2030'
EDGE = '#23475B'
INK = '#EAF7FF'
MUTED = '#9CB5C6'
CYAN = '#39E7FF'
BLUE = '#6E8CFF'
SUCCESS = '#6EE7BC'
ATTENTION = '#FFCA72'
DANGER = '#FF7B91'

#: The HUD v2 control-surface tokens, kept apart from the panel palette.
CONTROL = '#4B7185'
DIVIDER = '#173348'
DISABLED = '#748B9A'

# The order is the existing Omega theme tuple contract.
MCORE_PALETTE = (GROUND, PANEL, EDGE, INK, MUTED, CYAN, BLUE)
AUDIO_STATES = frozenset(('listening', 'speaking'))
STATIC_STATES = frozenset(('stopped', 'error'))
AUDIO_STALE_MS = 300

#: The exact token set published in the HUD v2 design reference.
REFERENCE_TOKENS = {
    'ground': GROUND,
    'panel': PANEL,
    'raised': RAISED,
    'cyan': CYAN,
    'text': INK,
    'muted': MUTED,
    'blue': BLUE,
    'amber': ATTENTION,
    'stop': DANGER,
    'success': SUCCESS,
    'control': CONTROL,
    'divider': DIVIDER,
    'disabled': DISABLED,
}

#: Motion mode names, exactly as the Settings sheet shows them.
NORMAL = 'Normal'
ECONOMY = 'Economy'
REDUCED = 'Reduced'
MOTION_MODES = (NORMAL, ECONOMY, REDUCED)

#: The store key that persists the chosen motion mode.
MOTION_MODE_KEY = 'appearance:motion_mode'

#: The legacy store key kept for compatibility with older preferences.
LEGACY_REDUCED_KEY = 'omega:reduced'


@dataclass(frozen=True)
class MotionProfile:
    """How much decoration a mode allows, and at what cadence."""

    mode: str
    interval: int | None
    layers: int
    orbit: bool
    pulse: bool
    sweep: bool
    parallax: bool
    reason: str

    @property
    def animated(self) -> bool:
        return self.interval is not None


#: Ambient states — nothing is happening, so the HUD may breathe slowly.
AMBIENT_STATES = frozenset(('idle', 'standby', 'approval'))

#: Repaint cadence per mode. The Normal column keeps the values the existing
#: HUD already shipped, so turning motion on behaves exactly as before.
_CADENCE = {
    NORMAL: {True: 33, False: 83},
    ECONOMY: {True: 66, False: 166},
    REDUCED: {True: None, False: None},
}

#: Painted holographic layers per mode: outer ring, inner ring, tick ring.
_LAYERS = {NORMAL: 3, ECONOMY: 2, REDUCED: 0}


def normalise_motion_mode(mode, legacy_reduced: bool = False) -> str:
    """Resolve any stored or user-supplied motion preference to a real mode.

    A preference written by an older build — a boolean under
    ``omega:reduced`` — is migrated instead of being thrown away: reduced
    motion stays reduced motion, and everything else becomes Normal.
    """
    if isinstance(mode, str):
        wanted = mode.strip().casefold()
        for name in MOTION_MODES:
            if wanted == name.casefold():
                return name
    if legacy_reduced:
        return REDUCED
    return NORMAL


def motion_interval(state, enabled, visible):
    """Return a repaint interval (ms), or None when decorative motion must stop.

    Kept for compatibility with the existing callers and tests: ``enabled``
    is the old on/off switch and corresponds to the Normal mode.
    """
    if not enabled or not visible or state in STATIC_STATES:
        return None
    if state in AMBIENT_STATES:
        return 83  # Approximately 12 frames/s for ambient motion.
    return 33      # Approximately 30 frames/s for active interaction.


def motion_profile(state, mode, visible=True) -> MotionProfile:
    """Describe the decoration a state may use under a motion mode.

    The result is what the renderer should obey. It never changes the
    semantic state, never slows a Stop, and never hides a reading.
    """
    resolved = normalise_motion_mode(mode)
    if resolved == REDUCED:
        return MotionProfile(
            mode=REDUCED, interval=None, layers=0, orbit=False, pulse=False,
            sweep=False, parallax=False,
            reason='Reduced motion: decoration is switched off; text and state stay live.')
    if not visible:
        return MotionProfile(
            mode=resolved, interval=None, layers=0, orbit=False, pulse=False,
            sweep=False, parallax=False,
            reason='The window is hidden or minimised, so decorative repaints are stopped.')
    if state in STATIC_STATES:
        return MotionProfile(
            mode=resolved, interval=None, layers=0, orbit=False, pulse=False,
            sweep=False, parallax=False,
            reason='The task is stopped or failed, so the core holds a still state.')
    active = state not in AMBIENT_STATES
    interval = _CADENCE[resolved][active]
    layers = _LAYERS[resolved]
    if resolved == ECONOMY:
        return MotionProfile(
            mode=ECONOMY, interval=interval, layers=layers, orbit=True,
            pulse=False, sweep=False, parallax=False,
            reason='Economy motion: fewer layers and a slower decorative cadence.')
    return MotionProfile(
        mode=NORMAL, interval=interval, layers=layers, orbit=True, pulse=True,
        sweep=True, parallax=True,
        reason='Normal motion: full decoration budget.')


def measured_level(value):
    """Clamp a real input/output sample, rejecting invalid or non-finite data."""
    try:
        level = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return max(0.0, min(100.0, level)) if isfinite(level) else 0.0


def _channels(color: str):
    value = color.strip().lstrip('#')
    if len(value) == 3:
        value = ''.join(channel * 2 for channel in value)
    if len(value) != 6:
        raise ValueError(f'not a hex colour: {color!r}')
    return tuple(int(value[index:index + 2], 16) / 255 for index in (0, 2, 4))


def relative_luminance(color: str) -> float:
    """WCAG sRGB relative luminance of a hex colour."""
    linear = []
    for channel in _channels(color):
        linear.append(channel / 12.92 if channel <= .04045
                      else ((channel + .055) / 1.055) ** 2.4)
    red, green, blue = linear
    return .2126 * red + .7152 * green + .0722 * blue


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two hex colours."""
    high, low = sorted((relative_luminance(foreground),
                        relative_luminance(background)), reverse=True)
    return (high + .05) / (low + .05)
