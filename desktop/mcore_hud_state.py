"""The truthful state of the M-CORE HUD.

The HUD is allowed to show only what the application actually knows. This
module takes the authoritative runtime facts and works out what may be put
on screen. It contains no Qt, so the rules can be tested on a machine with
no display stack.

Two ideas carry the whole file:

``HudFacts``
    What the runtime observed. Every field is optional, and a missing field
    means *unknown* — never zero.

``HudSnapshot``
    What the HUD may therefore display. An unknown reading becomes the word
    ``Unavailable``; a disconnected provider becomes ``Disconnected``; an
    unconfirmed submission becomes ``Outcome unknown``. There is no code path
    here that turns a missing fact into a pleasant-looking number.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from desktop.mcore_design import (
    ECONOMY, MOTION_MODES, NORMAL, REDUCED, normalise_motion_mode,
)

#: The word shown wherever a value was not observed.
UNAVAILABLE = 'Unavailable'
#: The word shown where a value is genuinely not known yet.
UNKNOWN = 'Unknown'

#: Provider availability, as the HUD may display it.
PROVIDER_AVAILABLE = 'Available'
PROVIDER_SIGNIN = 'Sign-in required'
PROVIDER_UNAVAILABLE = 'Unavailable'
PROVIDER_DISCONNECTED = 'Disconnected'
PROVIDER_UNKNOWN = 'Unknown'

#: The seven global indicators of the HUD v2 reference.
INDICATOR_IDENTITY = 'identity'
INDICATOR_AUTHOR = 'author'
INDICATOR_LIVE = 'live_session'
INDICATOR_CLOCK = 'clock'
INDICATOR_MIC = 'microphone'
INDICATOR_TASK = 'task'
INDICATOR_FUTURE = 'future'

#: Panel states from the HUD v2 reference.
PANEL_DATA = 'Data'
PANEL_EMPTY = 'Empty'
PANEL_LOADING = 'Loading'
PANEL_ERROR = 'Error'
PANEL_DISCONNECTED = 'Disconnected'
PANEL_UNKNOWN_OUTCOME = 'Outcome unknown'
PANEL_PLANNED = 'Planned'

#: The states the HUD itself can be in, with the label the owner sees.
STATE_LABELS = {
    'mic_off': 'MIC OFF',
    'ready': 'READY',
    'listening': 'LISTENING',
    'interpreting': 'INTERPRETING',
    'review_required': 'REVIEW REQUIRED',
    'working': 'WORKING',
    'waiting_result': 'WAITING FOR RESULT',
    'speaking': 'SPEAKING',
    'verified': 'VERIFIED',
    'stopped': 'STOPPED',
    'blocked': 'BLOCKED',
    'failed': 'FAILED',
    'outcome_unknown': 'OUTCOME UNKNOWN',
}

#: The surfaces the HUD must be able to reach.
SURFACES = (
    'Global', 'System', 'Status', 'Task', 'Voice', 'News',
    'Communication', 'Command', 'File and folder', 'Settings',
)


@dataclass
class HudFacts:
    """What the runtime actually observed.

    Every field is optional. A field that was never measured stays ``None``
    and is reported as unknown; it is never back-filled with a plausible
    value.
    """

    # Motion and appearance.
    motion_mode: Optional[str] = None
    legacy_reduced: bool = False
    theme: str = 'Dark'

    # Voice and capture.
    voice_state: str = 'idle'
    mic_state: str = 'off'            # off | ready | live | muted | unavailable
    mic_device: str = ''
    mic_reason: str = ''
    speaker_muted: bool = False
    speaker_available: bool = True
    input_level: Optional[float] = None
    output_level: Optional[float] = None

    # Provider.
    provider_name: str = ''
    provider_state: str = PROVIDER_UNKNOWN
    provider_reason: str = ''
    live_session_active: bool = False
    live_session_state: str = 'Not configured'

    # Task and approval.
    task_state: str = 'none'          # none | working | awaiting_result | completed | cancelled | failed
    task_label: str = ''
    task_steps: Optional[int] = None
    task_budget: Optional[int] = None
    task_elapsed_seconds: Optional[float] = None
    outcome_unknown: bool = False
    verified: bool = False
    verified_detail: str = ''
    approval_pending: bool = False
    approval_expiry_epoch_ms: Optional[int] = None
    approval_version: str = ''
    review_page: int = 1
    review_pages: int = 1

    # System measurements.
    cpu_percent: Optional[float] = None
    ram_percent: Optional[float] = None
    gpu_percent: Optional[float] = None
    temperature_c: Optional[float] = None
    metrics_updated_at: Optional[str] = None
    system_detail: str = ''

    # Clock, weather, news, research.
    clock_text: str = ''
    date_text: str = ''
    weather_text: str = ''
    weather_detail: str = ''
    news_loading: bool = False
    news_error: str = ''
    news_source: str = ''
    news_updated_at: str = ''
    news_count: Optional[int] = None

    # Files and communication.
    staged_files: tuple = ()
    staged_note: str = ''
    comms_connected: bool = False
    comms_detail: str = ''
    comms_error: str = ''

    # Future capabilities. These are labelled Planned and never execute.
    phone_paired: bool = False
    phone_state: str = 'Planned'
    robot_state: str = 'Planned'


@dataclass
class Indicator:
    """One persistent global indicator and what it may honestly say."""

    id: str
    label: str
    surface: str
    text: str
    rule: str


@dataclass
class PanelState:
    """The state of one HUD panel."""

    id: str
    state: str
    detail: str
    action: str = ''


@dataclass
class HudSnapshot:
    """Everything the HUD is allowed to draw right now."""

    state: str
    label: str
    visual: str
    evidence: str
    motion_mode: str
    provider_text: str
    live_text: str
    mic_text: str
    speaker_text: str
    task_text: str
    indicators: tuple = ()
    panels: tuple = ()
    metrics: dict = field(default_factory=dict)
    warnings: tuple = ()

    def indicator(self, identifier: str) -> str:
        for item in self.indicators:
            if item.id == identifier:
                return item.text
        return UNKNOWN

    def panel(self, identifier: str) -> Optional[PanelState]:
        for item in self.panels:
            if item.id == identifier:
                return item
        return None


def reading(value, unit: str = '') -> str:
    """Format an observed measurement, or say plainly that it is unavailable."""
    if value is None:
        return UNAVAILABLE
    try:
        number = float(value)
    except (TypeError, ValueError):
        return UNAVAILABLE
    text = f'{number:g}'
    return f'{text}{unit}' if unit else text


def provider_text(state: str, reason: str = '') -> str:
    """Describe provider availability without inventing a session."""
    label = {
        PROVIDER_AVAILABLE: PROVIDER_AVAILABLE,
        PROVIDER_SIGNIN: PROVIDER_SIGNIN,
        PROVIDER_UNAVAILABLE: PROVIDER_UNAVAILABLE,
        PROVIDER_DISCONNECTED: PROVIDER_DISCONNECTED,
    }.get(state, PROVIDER_UNKNOWN)
    if reason and state in (PROVIDER_SIGNIN, PROVIDER_UNAVAILABLE):
        return f'{label} · {reason}'
    return label


def _voice_state(facts: HudFacts) -> str:
    """Map the runtime voice state onto the HUD's own vocabulary."""
    state = (facts.voice_state or 'idle').strip().lower()
    if state in ('listening', 'speaking', 'thinking', 'working', 'responding',
                 'approval', 'stopped', 'error'):
        return state
    if state in ('standby', 'ready', 'idle'):
        return 'standby'
    return 'idle'


def derive_state(facts: HudFacts) -> str:
    """Decide which HUD state the owner is looking at.

    The order matters: a cancelled task outranks a live microphone, because
    the task outcome is what the owner has to act on.
    """
    voice = _voice_state(facts)
    if facts.task_state in ('cancelled', 'stopped'):
        return 'stopped'
    if facts.task_state == 'failed':
        return 'failed'
    if facts.outcome_unknown:
        return 'outcome_unknown'
    if facts.approval_pending:
        return 'review_required'
    if voice == 'speaking':
        return 'speaking'
    if voice == 'listening':
        return 'listening'
    if voice == 'thinking':
        return 'interpreting'
    if facts.task_state == 'working':
        return 'working'
    if facts.task_state == 'awaiting_result':
        return 'waiting_result'
    if facts.verified:
        return 'verified'
    if facts.mic_state in ('off', 'unavailable'):
        return 'mic_off'
    return 'ready'


#: What each state looks like, taken from the HUD v2 state matrix.
_STATE_VISUAL = {
    'mic_off': 'Static slashed mic; no audio waveform.',
    'ready': 'Static core; provider and device availability labels.',
    'listening': 'Cyan waveform driven only by current consented audio.',
    'interpreting': 'Optional bounded progress arc; transcript remains readable.',
    'review_required': 'Static amber frame; exact version, destination and expiry.',
    'working': 'Blue progress marker; operation name and observed elapsed time.',
    'waiting_result': 'Blue progress marker; operation name and observed elapsed time.',
    'speaking': 'Playback waveform driven by actual output level.',
    'verified': 'Success check plus verified result/path.',
    'stopped': 'Static label, reason and supported next step; no flashing.',
    'blocked': 'Static label, reason and supported next step; no flashing.',
    'failed': 'Static label, reason and supported next step; no flashing.',
    'outcome_unknown': 'Amber uncertainty label and last observed event.',
}

_STATE_EVIDENCE = {
    'mic_off': 'Capture is actually stopped; no claim that a fully off input can hear a wake command.',
    'ready': 'Readiness comes from component health, not decorative animation.',
    'listening': 'Current device, capture consent and timestamp.',
    'interpreting': 'Final transcript and current planning job; never invented percentages.',
    'review_required': 'Current proposal and eligibility. Review expires honestly.',
    'working': 'Dispatch receipt plus response correlation. No duplicate Submit/Send.',
    'waiting_result': 'Dispatch receipt plus response correlation. No duplicate Submit/Send.',
    'speaking': 'Playback state is separate from task execution and microphone state.',
    'verified': 'Independent completion checks passed.',
    'stopped': 'Do not claim an already submitted action was undone.',
    'blocked': 'Do not claim an already submitted action was undone.',
    'failed': 'Do not claim an already submitted action was undone.',
    'outcome_unknown': 'Lock resend. Reconcile or ask for a new explicit decision; never automatic retry.',
}


def _mic_text(facts: HudFacts) -> str:
    state = facts.mic_state
    if state == 'live':
        device = facts.mic_device.strip()
        return f'Mic live · {device}' if device else 'Mic live'
    if state == 'muted':
        return 'Mic muted'
    if state == 'ready':
        device = facts.mic_device.strip()
        return f'Mic ready · {device}' if device else 'Mic ready'
    if state == 'unavailable':
        reason = facts.mic_reason.strip()
        return f'Mic unavailable · {reason}' if reason else 'Mic unavailable'
    return 'Mic off'


def _speaker_text(facts: HudFacts) -> str:
    if not facts.speaker_available:
        return 'Speaker unavailable'
    return 'Speaker muted' if facts.speaker_muted else 'Replies on'


def _task_text(facts: HudFacts) -> str:
    label = facts.task_label.strip()
    if facts.approval_pending:
        expiry = facts.approval_expiry_epoch_ms
        suffix = f' · expires {expiry}' if expiry else ''
        version = facts.approval_version.strip()
        prefix = f'Review {version} · ' if version else 'Review · '
        return f'{prefix}{label or "action pending"}{suffix}'
    if facts.task_steps is not None and facts.task_budget:
        return f'{label or "Task"} · step {facts.task_steps} of {facts.task_budget}'
    if facts.verified:
        return label or 'Verified'
    return label or 'No task running'


def _panel_states(facts: HudFacts) -> tuple:
    """Work out the state of each panel from what was really observed."""
    panels = []

    if facts.metrics_updated_at is None and facts.cpu_percent is None:
        system = PanelState('system', PANEL_DATA, 'System readings unavailable',
                            'Refresh system status')
    else:
        system = PanelState('system', PANEL_DATA, facts.system_detail or 'Live readings',
                            'Show system details')
    panels.append(system)

    if facts.provider_state == PROVIDER_UNKNOWN and not facts.provider_name:
        status = PanelState('status', PANEL_EMPTY, 'No provider selected', 'Choose a provider')
    elif facts.provider_state in (PROVIDER_UNAVAILABLE, PROVIDER_SIGNIN):
        status = PanelState('status', PANEL_ERROR,
                            provider_text(facts.provider_state, facts.provider_reason),
                            'Open settings')
    elif facts.provider_state == PROVIDER_DISCONNECTED:
        status = PanelState('status', PANEL_DISCONNECTED, 'Provider disconnected', 'Retry connection')
    else:
        status = PanelState('status', PANEL_DATA,
                            provider_text(facts.provider_state, facts.provider_reason), 'Choose a provider')
    panels.append(status)

    if facts.approval_pending:
        panels.append(PanelState('task', PANEL_DATA, _task_text(facts), 'Review task'))
    elif facts.outcome_unknown:
        panels.append(PanelState('task', PANEL_UNKNOWN_OUTCOME,
                                 'Submission status unknown · inspect evidence', 'Show task evidence'))
    elif facts.verified:
        panels.append(PanelState('task', PANEL_DATA, facts.verified_detail or 'Verified', 'Show task evidence'))
    elif facts.task_state in ('working', 'awaiting_result'):
        panels.append(PanelState('task', PANEL_LOADING, _task_text(facts), 'Explain status'))
    elif facts.task_state in ('cancelled', 'stopped', 'failed'):
        panels.append(PanelState('task', PANEL_ERROR, _task_text(facts) or 'Task did not complete',
                                 'Explain status'))
    else:
        panels.append(PanelState('task', PANEL_EMPTY, 'No task running', 'Prepare task'))

    if facts.mic_state == 'unavailable':
        panels.append(PanelState('voice', PANEL_ERROR,
                                 facts.mic_reason or 'Microphone unavailable',
                                 'Choose an available device'))
    elif facts.mic_state in ('live', 'listening'):
        panels.append(PanelState('voice', PANEL_DATA, _mic_text(facts), 'Microphone off'))
    else:
        panels.append(PanelState('voice', PANEL_EMPTY, 'Microphone is off', 'Start microphone'))

    if facts.news_loading:
        panels.append(PanelState('news', PANEL_LOADING, 'Refreshing news', 'Refresh news'))
    elif facts.news_error:
        panels.append(PanelState('news', PANEL_ERROR, facts.news_error, 'Refresh news'))
    elif facts.news_count is None:
        panels.append(PanelState('news', PANEL_EMPTY, 'No news loaded yet', 'Refresh news'))
    else:
        panels.append(PanelState('news', PANEL_DATA,
                                 f'{facts.news_count} items · {facts.news_source}',
                                 'Open source'))

    if facts.comms_error:
        panels.append(PanelState('communications', PANEL_ERROR, facts.comms_error, 'Read inbox'))
    elif not facts.comms_connected:
        panels.append(PanelState('communications', PANEL_EMPTY,
                                 facts.comms_detail or 'No communication source connected',
                                 'Read inbox'))
    else:
        panels.append(PanelState('communications', PANEL_DATA, facts.comms_detail or 'Connected', 'Read inbox'))

    panels.append(PanelState('command', PANEL_EMPTY, 'Ready for a request', 'Prepare task'))

    if facts.staged_files:
        note = facts.staged_note or f'{len(facts.staged_files)} item(s) staged'
        panels.append(PanelState('files', PANEL_DATA, note, 'Review download'))
    else:
        panels.append(PanelState('files', PANEL_EMPTY, 'No files staged', 'Attach file'))

    panels.append(PanelState('settings', PANEL_DATA, f'Motion: {facts.motion_mode}', 'Save changes'))

    panels.append(PanelState('phone', PANEL_PLANNED,
                             'Phone task review · planned integration', ''))
    panels.append(PanelState('robot', PANEL_PLANNED,
                             'Robot control · planned integration', ''))
    return tuple(panels)


def _indicators(facts: HudFacts) -> tuple:
    """The seven persistent global indicators."""
    live = facts.live_session_state
    if facts.live_session_active:
        live = 'Active'
    elif live in ('', 'Not configured'):
        live = 'Not configured'
    indicators = [
        Indicator(INDICATOR_IDENTITY, 'JARVIS M-CORE', 'Global identity',
                  'JARVIS M-CORE', 'Persistent product identity; no fake activity badge.'),
        Indicator(INDICATOR_AUTHOR, 'M. Mihran', 'Identity/settings/about',
                  'M. Mihran', 'Author credit; not an authenticated session.'),
        Indicator(INDICATOR_LIVE, 'Gemini Live', 'Provider identity',
                  live, 'Active only when the actual session is active.'),
        Indicator(INDICATOR_CLOCK, 'Clock date and year', 'Global status',
                  ' · '.join(part for part in (facts.clock_text, facts.date_text) if part) or UNAVAILABLE,
                  'Local configured timezone plus full date/year.'),
        Indicator(INDICATOR_MIC, 'Microphone state', 'Voice/global',
                  _mic_text(facts), 'Reflect actual capture and selected input.'),
        Indicator(INDICATOR_TASK, 'Task state and approval expiry', 'Task',
                  _task_text(facts), 'Runtime state/version; never an animation-derived claim.'),
        Indicator(INDICATOR_FUTURE, 'Phone and robot', 'Future capability area',
                  'Phone: Planned · Robot: Planned',
                  'Optional noninteractive Planned labels; no connected badge.'),
    ]
    return tuple(indicators)


def derive(facts: HudFacts) -> HudSnapshot:
    """Build the snapshot the HUD may draw."""
    state = derive_state(facts)
    mode = normalise_motion_mode(facts.motion_mode, facts.legacy_reduced)

    metrics = {
        'cpu': reading(facts.cpu_percent, '%'),
        'ram': reading(facts.ram_percent, '%'),
        'gpu': reading(facts.gpu_percent, '%'),
        'temperature': reading(facts.temperature_c, ' °C'),
    }

    warnings = []
    if facts.mic_state == 'unavailable':
        warnings.append(facts.mic_reason or 'Microphone unavailable')
    if facts.provider_state == PROVIDER_SIGNIN:
        warnings.append(facts.provider_reason or 'Provider sign-in required')
    if facts.outcome_unknown:
        warnings.append('The last submission could not be confirmed; resend is locked.')
    if state == 'stopped':
        warnings.append('Work was stopped. Actions already sent were not undone.')

    return HudSnapshot(
        state=state,
        label=STATE_LABELS.get(state, state.upper()),
        visual=_STATE_VISUAL.get(state, ''),
        evidence=_STATE_EVIDENCE.get(state, ''),
        motion_mode=mode,
        provider_text=provider_text(facts.provider_state, facts.provider_reason),
        live_text=facts.live_session_state if facts.live_session_active else (
            facts.live_session_state or 'Not configured'),
        mic_text=_mic_text(facts),
        speaker_text=_speaker_text(facts),
        task_text=_task_text(facts),
        indicators=_indicators(facts),
        panels=_panel_states(facts),
        metrics=metrics,
        warnings=tuple(warnings),
    )
