"""Bind the M-CORE contract and the truthful state model to the running window.

The control contract in :mod:`desktop.mcore_contract` and the state model in
:mod:`desktop.mcore_hud_state` were written as standalone data so that they
could be checked without a display stack. Nothing in the running application
used them, so the HUD kept drawing its own state and its buttons kept their
own idea of when they may be pressed.

This module is the seam between the two. It reads only what the window
actually observed, builds the facts the model expects, and hands the result
back to the window:

* :func:`build_facts` collects the observed facts. A value that was never
  measured stays ``None`` and is reported as unknown.
* :func:`MCoreBinding.snapshot` resolves those facts into the one state the
  HUD is allowed to draw.
* :func:`MCoreBinding.controls` resolves all thirty-eight controls against
  the same facts, so a control that cannot run right now carries the reason
  that can be read aloud.
* :func:`MCoreBinding.apply` writes the result back onto the window without
  widening any permission: a control that the contract refuses stays
  unusable, and the reason travels with it.

Nothing here grants authority. A visible button is not an approval.
"""
from __future__ import annotations

from datetime import datetime
import time

from desktop.mcore_contract import ControlStatus, evaluate_all, status_for
from desktop.mcore_hud_state import (
    PROVIDER_AVAILABLE,
    PROVIDER_SIGNIN,
    PROVIDER_UNAVAILABLE,
    PROVIDER_UNKNOWN,
    HudFacts,
    HudSnapshot,
    derive,
)

#: How long a provider fact is trusted before the vault is read again.
#:
#: The vault is the Windows Credential Manager, and the HUD repaints many
#: times a second. A credential does not change between two repaints, so
#: reading one on every refresh would spend the owner's machine on a value
#: that cannot have moved.
PROVIDER_CHECK_SECONDS = 5.0

#: What the window's own microphone label means in the state model.
MIC_FROM_LABEL = {
    'MUTED': 'muted',
    'LIVE': 'live',
    'ACTIVE': 'live',
    'OFF': 'off',
    'STANDBY': 'ready',
    'READY': 'ready',
    'UNAVAILABLE': 'unavailable',
}


def _safe(call, default=None):
    """Call something that may not exist yet, or may fail, without breaking the HUD."""
    try:
        value = call()
    except Exception:
        return default
    return default if value is None else value


def _widget_enabled(widget) -> bool:
    """Whether a control is enabled now, however this tree spells it."""
    getter = getattr(widget, 'isEnabled', None)
    if callable(getter):
        return bool(_safe(getter, True))
    return bool(getattr(widget, 'enabled', True))


def _widget_tooltip(widget) -> str:
    """The tooltip a control carries now, however this tree spells it."""
    getter = getattr(widget, 'toolTip', None)
    if callable(getter):
        return str(_safe(getter, '') or '')
    return str(getattr(widget, 'tooltip', '') or '')


def voice_state(window) -> str:
    """The voice state the window is really in right now."""
    policy = getattr(window, 'policy', None)
    if policy is not None and getattr(policy, 'stopped', False):
        return 'stopped'
    panel = getattr(window, 'voice_panel', None)
    if panel is not None and getattr(panel, 'speaking', False):
        return 'speaking'
    ai_state = getattr(window, 'ai_visual_state', 'idle')
    if ai_state and ai_state != 'idle':
        return str(ai_state)
    if panel is not None and getattr(panel, 'listening', False):
        return 'listening'
    return 'idle'


def mic_facts(window) -> tuple:
    """``(state, device, reason)`` for the microphone, as the window sees it."""
    label = 'READY'
    getter = getattr(window, 'mic_status_label', None)
    if callable(getter):
        label = str(_safe(getter, 'READY') or 'READY').upper()
    state = MIC_FROM_LABEL.get(label, 'ready')
    device = ''
    panel = getattr(window, 'voice_panel', None)
    for attribute in ('input_device', 'device', 'device_combo'):
        combo = getattr(panel, attribute, None)
        if combo is None:
            continue
        text = _safe(getattr(combo, 'currentText', None), '')
        if text:
            device = str(text).strip()
            break
    reason = '' if state != 'unavailable' else 'The microphone is unavailable.'
    return state, device, reason


def motion_mode(window) -> str:
    """The motion mode, read from the control that owns it.

    The window keeps the choice in a control, so the mode is taken from
    there. The setting is not read again on every refresh, because the HUD
    repaints many times a second and a setting lookup on each repaint is
    work the owner does not need.
    """
    choice = getattr(window, 'motion_mode_choice', None)
    if choice is not None:
        text = _safe(getattr(choice, 'currentText', None), '')
        if text:
            return str(text)
    getter = getattr(window, 'motion_mode', None)
    if callable(getter):
        return str(_safe(getter, '') or '')
    return ''


def provider_name(window) -> str:
    """The provider the owner chose, as the window shows it."""
    name = ''
    combo = getattr(window, 'chat_provider', None)
    if combo is not None:
        text = _safe(getattr(combo, 'currentText', None), '')
        if text:
            name = str(text).strip()
    if not name:
        getter = getattr(window, 'conversation_provider', None)
        if callable(getter):
            name = str(_safe(getter, '') or '')
    return name


def provider_facts(window) -> tuple:
    """``(name, state, reason)`` for the provider the owner chose."""
    name = provider_name(window)
    if not name:
        return '', PROVIDER_UNKNOWN, 'No provider has been chosen yet.'
    router = getattr(window, 'router', None)
    spec = None
    if router is not None:
        spec = _safe(lambda: router.spec(name))
    if spec is not None and getattr(spec, 'local', False):
        return name, PROVIDER_AVAILABLE, 'This model runs on this computer.'
    vault = getattr(window, 'vault', None)
    if vault is not None:
        try:
            if vault.get(name):
                return name, PROVIDER_AVAILABLE, ''
        except Exception:
            return name, PROVIDER_UNAVAILABLE, 'Windows Credential Manager is unavailable on this system.'
    return name, PROVIDER_SIGNIN, f'Add a key for {name} in API Providers before it can answer.'


def status_label(window):
    """The label that carries the ENGINE line, wherever this tree keeps it.

    The delivery's tree keeps it on the window itself. The live tree keeps
    it on the chat column of the prime shell, so both are looked for and the
    first one that exists is used.
    """
    label = getattr(window, 'status_detail', None)
    if label is not None:
        return label
    for holder in (getattr(window, 'prime_chat', None),
                   getattr(window, 'prime_shell', None)):
        label = getattr(holder, 'status_detail', None)
        if label is not None:
            return label
    return None


def task_facts(window) -> tuple:
    """``(state, label)`` for the work the window is carrying out."""
    if getattr(window, 'chat_launch', None) is not None:
        return 'awaiting_result', 'A review is waiting for a decision.'
    if getattr(window, 'coding_pending', None) is not None:
        return 'awaiting_result', 'A coding change is waiting for a decision.'
    if getattr(window, 'worker', None) is not None:
        return 'working', 'JARVIS is working on the request.'
    return 'none', ''


def approval_pending(window) -> bool:
    """True when an exact action is waiting for the owner's decision."""
    return (getattr(window, 'chat_launch', None) is not None
            or getattr(window, 'coding_pending', None) is not None)


def build_facts(window, provider=None) -> HudFacts:
    """Collect what the window actually observed."""
    voice = voice_state(window)
    mic_state, mic_device, mic_reason = mic_facts(window)
    provider_name_value, provider_state, provider_reason = provider or provider_facts(window)
    task_state, task_label = task_facts(window)

    panel = getattr(window, 'voice_panel', None)
    speaker_muted = bool(getattr(panel, 'muted', False))
    # The desktop always has a speech path, so playback is available unless
    # the window has no voice panel at all.
    speaker_available = panel is not None

    metrics = getattr(window, 'system_metrics_data', None) or {}
    now = datetime.now()

    staged = ()
    upload_list = getattr(window, 'upload_list', None)
    if upload_list is not None:
        try:
            count = upload_list.count()
        except Exception:
            count = 0
        if count:
            staged = (count,)

    return HudFacts(
        motion_mode=motion_mode(window),
        legacy_reduced=False,
        voice_state=voice,
        mic_state=mic_state,
        mic_device=mic_device,
        mic_reason=mic_reason,
        speaker_muted=speaker_muted,
        speaker_available=speaker_available,
        provider_name=provider_name_value,
        provider_state=provider_state,
        provider_reason=provider_reason,
        live_session_active=bool(_safe(lambda: window.live_voice.active, False)),
        live_session_state=str(_safe(lambda: window.live_voice.state, '') or 'Not configured'),
        task_state=task_state,
        task_label=task_label,
        approval_pending=approval_pending(window),
        cpu_percent=metrics.get('cpu_usage_percent'),
        ram_percent=metrics.get('ram_usage_percent'),
        gpu_percent=metrics.get('gpu_usage_percent'),
        temperature_c=metrics.get('cpu_temperature_c'),
        metrics_updated_at=_safe(lambda: window.system_metrics_updated_at, None),
        system_detail=str(getattr(window, 'system_summary', '') or ''),
        clock_text=now.strftime('%H:%M:%S'),
        date_text=now.strftime('%A, %d %B %Y'),
    )


class MCoreBinding:
    """The live binding between the window and the M-CORE contract."""

    def __init__(self, window):
        self.window = window
        self._provider_cache = None
        self._provider_checked_at = 0.0

    # -- the data ---------------------------------------------------------
    def provider(self) -> tuple:
        """The provider facts, read from the vault only when they can differ.

        The provider name is read every time, because the owner can change
        it at any moment. The credential behind it is read at most once per
        :data:`PROVIDER_CHECK_SECONDS`, so a repainting HUD does not read
        the Windows Credential Manager several times a second.
        """
        name = provider_name(self.window)
        cached = self._provider_cache
        now = time.monotonic()
        if (cached is not None and cached[0] == name
                and now - self._provider_checked_at < PROVIDER_CHECK_SECONDS):
            return cached[1], cached[2], cached[3]
        facts = provider_facts(self.window)
        self._provider_cache = (name, facts[0], facts[1], facts[2])
        self._provider_checked_at = now
        return facts

    def facts(self) -> HudFacts:
        return build_facts(self.window, provider=self.provider())

    def snapshot(self) -> HudSnapshot:
        return derive(self.facts())

    def controls(self) -> tuple:
        return evaluate_all(self.facts())

    def control(self, identifier: str) -> ControlStatus:
        return status_for(identifier, self.facts())

    # -- the window -------------------------------------------------------
    def apply(self) -> HudSnapshot:
        """Resolve everything once and write it back onto the window."""
        facts = self.facts()
        snapshot = derive(facts)
        controls = {status.id: status for status in evaluate_all(facts)}
        window = self.window
        window.mcore_snapshot = snapshot
        window.mcore_controls = controls
        window.mcore_facts = facts
        self._apply_controls(window, controls, snapshot)
        return snapshot

    def _apply_controls(self, window, controls, snapshot) -> None:
        """Let the contract decide what a control may do, and say why."""
        approve = controls.get('T02')
        decline = controls.get('T03')
        for attribute, status in (('chat_approve_button', approve),
                                  ('chat_task_approve', approve),
                                  ('chat_decline_button', decline),
                                  ('chat_task_decline', decline)):
            button = getattr(window, attribute, None)
            if button is None or status is None:
                continue
            try:
                if _widget_enabled(button) != status.enabled:
                    button.setEnabled(status.enabled)
                if _widget_tooltip(button) != status.reason:
                    button.setToolTip(status.reason)
            except Exception:
                continue

        provider = controls.get('G05')
        combo = getattr(window, 'chat_provider', None)
        if combo is not None and provider is not None:
            try:
                reason = provider.reason or 'Choose the provider for the next proposal.'
                if _widget_tooltip(combo) != reason:
                    combo.setToolTip(reason)
            except Exception:
                pass

        # The engine line in the status panel must not read as a live
        # connection when the provider cannot answer yet.
        status_text = status_label(window)
        if status_text is not None:
            try:
                self._write_engine_line(status_text, snapshot.provider_text)
            except Exception:
                pass

    @staticmethod
    def _write_engine_line(label, provider_text) -> None:
        """Rewrite the ENGINE line so it always carries the real provider state.

        The line is rebuilt from the engine name alone, so applying the
        binding twice never leaves two states behind. A line that already
        says the right thing is left alone, because setting the text of a
        label makes the window repaint it.
        """
        text = label.text()
        if 'ENGINE   ' not in text:
            return
        lines = text.split('\n')
        rebuilt = []
        for line in lines:
            if line.startswith('ENGINE   '):
                engine = line[len('ENGINE   '):].split(' · ')[0].strip()
                updated = 'ENGINE   ' + engine
                if provider_text:
                    updated += ' · ' + provider_text
                rebuilt.append(updated)
            else:
                rebuilt.append(line)
        rebuilt_text = '\n'.join(rebuilt)
        if rebuilt_text != text:
            label.setText(rebuilt_text)
