"""Qt-level acceptance for the upgraded vector M and activity timer.

Run with the project's pinned PySide6 installation. These checks do not need
provider credentials, network access, or a microphone.
"""
from PySide6.QtWidgets import QApplication

from desktop.mcore_design import MCORE_PALETTE, AUDIO_STALE_MS
from desktop.omega_visuals import DEFAULT_THEME, THEMES
from desktop.prime_ui import PrimeOrb, PrimePalette


def make_orb():
    app = QApplication.instance() or QApplication([])
    orb = PrimeOrb(PrimePalette(theme=THEMES[DEFAULT_THEME]))
    orb.resize(220, 220)
    orb.show()
    app.processEvents()
    return app, orb


def test_default_palette_is_shared_by_the_painted_core():
    app, orb = make_orb()
    try:
        assert THEMES[DEFAULT_THEME] == MCORE_PALETTE
        assert orb.palette_.accent.name().lower() == MCORE_PALETTE[5].lower()
        assert not orb.grab().isNull()
    finally:
        orb.close()


def test_reduced_motion_and_stop_cancel_pending_wake_animation():
    app, orb = make_orb()
    try:
        assert orb._timer.isActive() and orb._timer.interval() == 83
        orb.pulse_wake()
        assert orb._wake_timer.isActive()
        orb.set_motion(False)
        assert not orb._timer.isActive() and not orb._wake_timer.isActive()
        orb.pulse_wake()
        assert not orb._wake_timer.isActive()
        orb.set_motion(True)
        orb.set_state('working')
        assert orb._timer.isActive() and orb._timer.interval() == 33
        orb.pulse_wake()
        orb.set_state('stopped')
        assert not orb._timer.isActive() and not orb._wake_timer.isActive()
        orb.set_motion(True)
        orb.set_level(90)
        assert not orb._timer.isActive() and orb._target_level == 0
        orb.set_state('idle')
        assert orb._timer.isActive()
    finally:
        orb.close()


def test_audio_level_is_reset_on_state_change_hide_and_expiry():
    app, orb = make_orb()
    try:
        orb.set_state('listening')
        orb.set_level(80)
        assert orb._level == 80 and orb._audio_timer.isActive()
        assert orb._audio_timer.interval() == AUDIO_STALE_MS
        orb.set_state('speaking')
        assert orb._level == orb._target_level == 0
        orb.set_motion(False)
        orb.set_level(55)
        orb._expire_audio()
        assert orb._level == orb._target_level == 0
        orb.set_level(90)
        orb.hide()
        assert not orb._timer.isActive() and not orb._audio_timer.isActive()
        assert orb._level == 0
        orb.set_level(95)
        assert orb._level == 0
    finally:
        orb.close()
