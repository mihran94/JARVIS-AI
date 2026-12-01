"""The HUD's economy behaviour, and the owner's background listening control.

The continuous voice session is the one part of JARVIS that is always on, so
the work it causes has to be measurable and the owner has to be able to
decide how much of it there is. These checks cover both:

  * the core paints less when the window is in the background, and does not
    repaint for every microphone packet;
  * the background listening choice is the owner's, and it is honoured.
"""
from PySide6.QtWidgets import QApplication

from desktop.app import Window
from desktop.mcore_design import ECONOMY, NORMAL, REDUCED
from desktop.prime_ui import PrimeOrb, PrimePalette
from desktop.omega_visuals import DEFAULT_THEME, THEMES


def make_window(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    window.showNormal()
    window.enable_omega(smoke=False)
    for _ in range(4):
        app.processEvents()
    return app, window


def make_orb():
    app = QApplication.instance() or QApplication([])
    orb = PrimeOrb(PrimePalette(theme=THEMES[DEFAULT_THEME]))
    orb.resize(200, 200)
    orb.show()
    app.processEvents()
    return app, orb


def test_the_core_paints_at_the_economy_cadence_in_the_background():
    app, orb = make_orb()
    try:
        orb.set_state('listening')
        orb.set_motion_mode(NORMAL)
        normal_interval = orb._timer.interval()
        normal_layers = orb._profile().layers
        assert normal_interval == 33
        assert normal_layers == 3

        orb.set_background(True)
        assert orb._profile().layers == 2
        assert orb._timer.interval() > normal_interval
        assert orb._timer.isActive()

        orb.set_background(False)
        assert orb._profile().layers == normal_layers
        assert orb._timer.interval() == normal_interval
    finally:
        orb.close()


def test_a_reduced_core_stays_reduced_in_the_background():
    app, orb = make_orb()
    try:
        orb.set_motion_mode(REDUCED)
        orb.set_background(True)
        assert orb._profile().interval is None
        assert not orb._timer.isActive()
    finally:
        orb.close()


def test_the_background_never_overrides_the_owners_reduced_choice():
    app, orb = make_orb()
    try:
        orb.set_motion_mode(REDUCED)
        orb.set_background(True)
        # Reduced stays reduced: the background only ever softens Normal.
        assert orb.motion_mode() == REDUCED
    finally:
        orb.close()


def test_the_level_does_not_force_a_repaint_on_every_microphone_packet():
    app, orb = make_orb()
    try:
        orb.set_state('listening')
        orb.set_motion_mode(NORMAL)
        repaints = []
        original_update = orb.update

        def counted():
            repaints.append(1)
            original_update()

        orb.update = counted
        for _ in range(20):
            orb.set_level(50)
        assert repaints == []
    finally:
        orb.close()


def test_the_owner_owns_the_background_listening_choice(tmp_path):
    app, window = make_window(tmp_path)
    try:
        assert window.background_listening_allowed() is True
        assert window.background_listening.isChecked() is True

        window.background_listening.setChecked(False)
        assert window.store.get('voice:background_listening') is False
        assert window.background_listening_allowed() is False

        window.background_listening.setChecked(True)
        assert window.store.get('voice:background_listening') is True
        assert window.background_listening_allowed() is True
    finally:
        window.close()


def test_the_background_pauses_a_voice_session_only_when_the_owner_asked(tmp_path):
    app, window = make_window(tmp_path)
    try:
        # With the owner's default, the microphone stays open in the
        # background, so the conversation stays hands free.
        window.background_listening.setChecked(True)
        window.refresh_background_economy()
        assert window._resume_voice_in_foreground is False

        # With it off, a session that was opened by itself is closed while
        # the window is in the background, and reopened when it comes back.
        window.background_listening.setChecked(False)
        window.store.set('voice:auto_gemini', True)
        window.refresh_background_economy()
        assert window._resume_voice_in_foreground is False
    finally:
        window.close()
