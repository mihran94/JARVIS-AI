"""The M-CORE control contract.

The HUD v2 design reference describes 38 controls across ten named surfaces.
Each control has a purpose, an enable rule, an authority scope, a spoken
equivalent and a visible state. This module holds that contract as data and
evaluates it against the facts the runtime actually observed.

Two rules are enforced here, because they are the rules that keep the HUD
honest:

* A control is never enabled because it would look good. It is enabled only
  when the runtime can carry it out, and otherwise it carries a reason that
  can be read aloud.
* A control never carries authority of its own. Opening a review is not
  approving it; a visible button grants nothing beyond the existing
  permission boundary.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from desktop.mcore_hud_state import (
    PROVIDER_AVAILABLE, PROVIDER_DISCONNECTED, PROVIDER_SIGNIN,
    PROVIDER_UNAVAILABLE, PROVIDER_UNKNOWN, HudFacts,
)

#: Authority scopes. These mirror the existing permission boundary; the HUD
#: never widens them.
SCOPE_CAPTURE = 'capture consent only'
SCOPE_PLAYBACK = 'playback only'
SCOPE_CANCEL = 'existing cancellation boundary'
SCOPE_LOCAL = 'local'
SCOPE_READ_ONLY = 'read only'
SCOPE_PROPOSAL = 'proposal destination only'
SCOPE_REVIEW = 'review only'
SCOPE_ONE_ACTION = 'one exact admitted action'
SCOPE_REFUSAL = 'refusal only'
SCOPE_NO_EXECUTION = 'no execution'
SCOPE_EDIT = 'proposal editing'
SCOPE_PLAYBACK_PREF = 'playback preference'
SCOPE_DEVICE = 'device selection under existing consent'
SCOPE_EXTERNAL_READ = 'read-only external request'
SCOPE_SOURCE_NAV = 'explicit source navigation'
SCOPE_AUTH_READ = 'authorized read only'
SCOPE_SEND = 'one exact separately authorized send'
SCOPE_PLANNING = 'planning only'
SCOPE_DRAFT = 'unsent input only'
SCOPE_STAGING = 'local staging only'
SCOPE_STAGING_REMOVE = 'staging only'
SCOPE_DOWNLOAD_REVIEW = 'download review only'
SCOPE_DOWNLOAD = 'one exact approved download'
SCOPE_PREF_DIFF = 'reviewed preference diff'
SCOPE_PREF_REVIEW = 'local preference review'
SCOPE_VISUAL_PREF = 'visual preference'
SCOPE_RESPONSE_PREF = 'response preference'


@dataclass(frozen=True)
class Control:
    """One control of the HUD contract."""

    id: str
    surface: str
    label: str
    function: str
    enabled_rule: str
    spoken_equivalent: str
    visual_state: str
    authority_scope: str


@dataclass(frozen=True)
class ControlStatus:
    """Whether a control may be used right now, and why."""

    id: str
    label: str
    surface: str
    enabled: bool
    reason: str
    spoken_reason: str
    authority_scope: str


def _c(identifier, surface, label, function, enabled_rule, spoken, visual, scope):
    return Control(identifier, surface, label, function, enabled_rule, spoken, visual, scope)


#: The complete contract, transcribed from the HUD v2 interaction reference.
CONTROLS = (
    _c('G01', 'Global', 'Mic',
       'Turn capture off, or request the existing consented microphone start path.',
       'Off is available during capture. On requires the selected device, current consent and a supported start path.',
       'Microphone off. Microphone on is possible by voice only if a separate consented wake input remains active.',
       'On: cyan icon plus Mic active label. Off: slashed icon plus Mic off. Unavailable: reason text; never a false animated waveform.',
       SCOPE_CAPTURE),
    _c('G02', 'Global', 'Interrupt',
       'Stop current and queued speech playback without undoing a submitted task.',
       'Speech is playing or queued.',
       'Interrupt / Stop speaking.',
       'Outlined control; active during playback. Acknowledgement becomes static. Does not use task-complete styling.',
       SCOPE_PLAYBACK),
    _c('G03', 'Global', 'Stop',
       'Request immediate cancellation of further actionable work through the existing Stop boundary.',
       'Always visible. Active while capture, planning, review, execution or playback can be stopped; idle activation is a harmless status acknowledgement.',
       'Stop JARVIS / Stop task.',
       'Persistent stop-color icon and text. Never hidden by dialogs. Show Stopping until cancellation is observed, then the actual result.',
       SCOPE_CANCEL),
    _c('G04', 'Global', 'Settings',
       'Open preferences without applying changes.',
       'Available unless the native application cannot display a dialog.',
       'Open settings.',
       'Icon plus label; visible focus. Dirty settings are not applied by opening the sheet.',
       SCOPE_LOCAL),
    _c('G05', 'Global', 'Provider',
       'Choose a supported provider for the next proposal; show connection status.',
       'Provider list is available. Changing the current target retires existing review; unavailable providers cannot be selected as ready.',
       'Choose ChatGPT / Choose Gemini.',
       'Selection includes provider name and Available, Sign-in required or Unavailable. No active-session glow unless observed.',
       SCOPE_PROPOSAL),

    _c('Y01', 'System', 'Details',
       'Show current device and component diagnostics already collected by the app.',
       'A diagnostic snapshot or an explicit unavailable state exists.',
       'Show system details.',
       'Neutral outline. Present source timestamp; unknown fields use Unknown, not zero.',
       SCOPE_LOCAL),
    _c('Y02', 'System', 'Refresh status',
       'Refresh read-only component health through existing diagnostic calls.',
       'No refresh is running and the diagnostic capability is supported.',
       'Refresh system status.',
       'Busy indicator while real request runs; disable duplicate refresh. No repair, installation or shell action.',
       SCOPE_READ_ONLY),

    _c('S01', 'Status', 'Explain status',
       'Read the current state, cause and supported next action.',
       'A current status or failure reason exists.',
       'Explain status / Why are you blocked?',
       'Neutral text control; error context stays visible while read aloud.',
       SCOPE_READ_ONLY),

    _c('T01', 'Task', 'Review',
       'Open the exact current task proposal, target, prompt and selected inputs.',
       'A versioned proposal is ready; opening review does not grant authority.',
       'Review task.',
       'Amber review marker with task/version. Show expiry if the runtime has one.',
       SCOPE_REVIEW),
    _c('T02', 'Task', 'Approve',
       'Consume the existing one-use authority for the exact reviewed action.',
       'Current task version, target, session/consent and expiry are valid; revalidate again at dispatch.',
       'Approve task [current spoken code]. Accept only the tested exact approval grammar.',
       'Dark text on amber fill; disabled reason shown for stale/expired review. Immediately lock against duplicate activation.',
       SCOPE_ONE_ACTION),
    _c('T03', 'Task', 'Decline',
       'Refuse the current reviewed action without executing it.',
       'A matching review is pending and unconsumed.',
       'Decline task [current code].',
       'Neutral outlined label; declined receipt is distinct from completed work.',
       SCOPE_REFUSAL),
    _c('T04', 'Task', 'Defer',
       'Leave the current action unexecuted for later review.',
       'A pending action supports deferral. It must not extend or preserve expired authority.',
       'Defer this task.',
       'Outlined amber label; Deferred state shows no execution. Resuming requires fresh valid review.',
       SCOPE_NO_EXECUTION),
    _c('T05', 'Task', 'Correct',
       'Revise the goal or proposed inputs and produce a new action version.',
       'A task is reviewable or planning can accept correction. After dispatch, affect only unsent future steps.',
       'Correct the task / Change the prompt.',
       'Pencil icon plus label; show New review needed after changes.',
       SCOPE_EDIT),
    _c('T06', 'Task', 'Read review',
       'Speak the exact destination, prompt, attachments and relevant path.',
       'The current review is available and speech output is usable.',
       'Read the full review.',
       'Read/Pause playback state is visible; reading does not extend expiry or consume approval.',
       SCOPE_READ_ONLY),
    _c('T07', 'Task', 'Previous',
       'Move to the previous spoken/visual review page.',
       'A previous page exists.',
       'Previous review page.',
       'Neutral outline; disabled at first page; show page number.',
       SCOPE_LOCAL),
    _c('T08', 'Task', 'Next',
       'Move to the next spoken/visual review page.',
       'A next page exists.',
       'Next review page.',
       'Neutral outline; disabled at last page; full content remains accessible.',
       SCOPE_LOCAL),
    _c('T09', 'Task', 'Evidence',
       'Show the task receipt and supporting result observations.',
       'At least one receipt or an explicit evidence-gap record exists.',
       'Show task evidence.',
       'Document icon plus label. Completed uses success color only when verification passed.',
       SCOPE_READ_ONLY),

    _c('V01', 'Voice', 'Replay reply',
       'Replay the selected assistant reply without repeating its tools.',
       'A reply exists and playback is available.',
       'Repeat your answer.',
       'Speaker icon; real playback state. Never invokes the original action again.',
       SCOPE_PLAYBACK),
    _c('V02', 'Voice', 'Speaker mute',
       'Mute/unmute playback only.',
       'A playback component is available.',
       'Mute speaker / Unmute speaker.',
       'Slashed speaker with Muted text when on; microphone indicator remains independent.',
       SCOPE_PLAYBACK_PREF),
    _c('V03', 'Voice', 'Input device',
       'Choose from detected input devices using the existing consent flow.',
       'Device enumeration is supported; active capture is safely stopped before a device change.',
       'Choose microphone [device name].',
       'Device name plus capture/consent state. No silent fallback after device loss.',
       SCOPE_DEVICE),

    _c('N01', 'News', 'Refresh news',
       'Fetch the selected news scope using the supported read-only source adapter.',
       'A supported source is configured and no refresh is active.',
       'Refresh news.',
       'Loading state belongs to this panel; show source/time on success and cached age if stale.',
       SCOPE_EXTERNAL_READ),
    _c('N02', 'News', 'Open source',
       'Open the exact source URL for the selected item.',
       'Selected item has a known usable URL and supported navigation is available.',
       'Open source for item [number].',
       'External-link icon and readable source name. No hidden destination change.',
       SCOPE_SOURCE_NAV),

    _c('C01', 'Communication', 'Read inbox',
       'Show or read an already connected, supported inbox scope.',
       'Authenticated integration and authorized read scope exist.',
       'Read my selected inbox.',
       'Connected source label; empty/loading/error states are specific to that source.',
       SCOPE_AUTH_READ),
    _c('C02', 'Communication', 'Review draft',
       'Show exact recipients, content and attachments for a prepared draft.',
       'A draft and resolved recipients exist; ambiguous identities must be resolved first.',
       'Review this message.',
       'Amber review marker; content is not sent by opening this view.',
       SCOPE_REVIEW),
    _c('C03', 'Communication', 'Send reviewed',
       'Send only the exact separately approved message through a supported adapter.',
       'Explicit send authorization, resolved recipients, current content and valid review all match.',
       'Send this reviewed message using its current approval code.',
       'Dark text on cyan only when eligible. Pending outcome locks resend and shows Outcome unknown if unconfirmed.',
       SCOPE_SEND),

    _c('Q01', 'Command', 'Prepare task',
       'Turn the typed or final spoken request into a proposal.',
       'Nonempty validated input exists and planning can accept a request.',
       'Prepare this task / Use this request.',
       'Primary outline. Busy means planning; it never means external submission.',
       SCOPE_PLANNING),
    _c('Q02', 'Command', 'Clear draft',
       'Clear the unsent command input.',
       'Unsent input exists; completed receipts and files are unaffected.',
       'Clear command draft.',
       'Neutral text control; no destructive styling or history deletion.',
       SCOPE_DRAFT),

    _c('F01', 'File and folder', 'Attach file',
       'Stage an explicitly selected file for review.',
       'Supported picker/voice path resolution is available and the file can be identified.',
       'Attach file [name or path].',
       'File icon; show staged name and type. Staging is not upload permission.',
       SCOPE_STAGING),
    _c('F02', 'File and folder', 'Attach folder',
       'Stage an explicitly selected folder and its declared scope.',
       'Supported folder selection is available; no automatic recursive upload or whole-PC scan.',
       'Attach folder [name or path].',
       'Folder icon; show scope and item count when observed, otherwise Unknown.',
       SCOPE_STAGING),
    _c('F03', 'File and folder', 'Remove',
       'Remove the selected item from this task\'s staging list.',
       'A staged item is selected. If reviewed, invalidate that action version.',
       'Remove [item] from this task.',
       'Remove icon plus label; never labelled Delete. Original file remains intact.',
       SCOPE_STAGING_REMOVE),
    _c('F04', 'File and folder', 'View',
       'Open the selected item in a supported non-executing preview.',
       'Selected file type has a safe supported viewer.',
       'View [item].',
       'Preview icon; unsupported type gives a reason. Do not execute scripts.',
       SCOPE_READ_ONLY),
    _c('F05', 'File and folder', 'Review download',
       'Show the proposed fresh absolute output path and expected type.',
       'A supported task-correlated artifact is available and destination can be proposed.',
       'Review the download destination.',
       'Amber download review; names exact path/type. Independent from prompt approval.',
       SCOPE_DOWNLOAD_REVIEW),
    _c('F06', 'File and folder', 'Save approved file',
       'Run the scoped download and verification for the reviewed artifact.',
       'Separate current download approval, artifact identity and fresh destination are valid; recheck collision.',
       'Save this file using the current download approval code.',
       'Dark text on cyan; then Downloading and Verifying. Green receipt only after content validation.',
       SCOPE_DOWNLOAD),

    _c('P01', 'Settings', 'Save changes',
       'Apply the visible preference diff through existing settings boundaries.',
       'A valid changed draft exists. Permission-sensitive changes require their specific existing review.',
       'Save these settings.',
       'Primary button with changed-count summary; no silent new grants.',
       SCOPE_PREF_DIFF),
    _c('P02', 'Settings', 'Cancel',
       'Discard uncommitted settings edits and close the sheet.',
       'Settings sheet is open.',
       'Cancel settings changes.',
       'Neutral outline; return focus to the invoker. Existing Stop shortcut remains unchanged.',
       SCOPE_LOCAL),
    _c('P03', 'Settings', 'Review reset',
       'Show the exact local preference defaults proposed for reset.',
       'Resettable preference scope is known. Reset does not erase files, memory, credentials or grants.',
       'Review default settings reset.',
       'Outlined control; stages a diff only. Save changes applies the reviewed scope.',
       SCOPE_PREF_REVIEW),
    _c('P04', 'Settings', 'Reduce motion',
       'Disable nonessential orbit, pulse, sweep and spatial transitions.',
       'Preference can be changed locally; also honor an available OS preference.',
       'Reduce motion / Turn off HUD animation.',
       'Text toggle with On/Off, never color alone. State changes still appear immediately.',
       SCOPE_VISUAL_PREF),
    _c('P05', 'Settings', 'Response language',
       'Set Auto, Tamil, Tanglish or English for responses; preserve English UI.',
       'The language mode is supported. Artifact language remains a separate task choice.',
       'Answer in Tamil / Tanglish / English / Use automatic language.',
       'Selected value is text. It does not claim that microphone recognition has been validated.',
       SCOPE_RESPONSE_PREF),
)

#: The controls by their identifier.
CONTROLS_BY_ID = {control.id: control for control in CONTROLS}


def controls_for(surface: str) -> tuple:
    """Every control on one named surface."""
    return tuple(control for control in CONTROLS if control.surface == surface)


def surfaces() -> tuple:
    """The named surfaces, in the order the HUD presents them."""
    ordered = []
    for control in CONTROLS:
        if control.surface not in ordered:
            ordered.append(control.surface)
    return tuple(ordered)


def _enabled(identifier: str, facts: HudFacts):
    """Return ``(enabled, reason)`` for one control against real facts.

    A control that cannot run right now always returns a reason that can be
    read aloud, so the owner is never left with a dead button and no
    explanation.
    """
    task_busy = facts.task_state in ('working', 'awaiting_result')
    speaking = (facts.voice_state or '').lower() == 'speaking'
    listening = (facts.voice_state or '').lower() == 'listening'

    if identifier == 'G01':
        if facts.mic_state in ('live', 'listening'):
            return True, 'The microphone is capturing; this turns capture off.'
        if facts.mic_state == 'unavailable':
            return False, facts.mic_reason or 'The microphone is unavailable.'
        return True, 'Start capture through the existing consented microphone path.'
    if identifier == 'G02':
        if speaking:
            return True, 'Speech is playing; this stops playback only.'
        return False, 'No speech is playing right now.'
    if identifier == 'G03':
        return True, 'Stop is always available; it cancels further work.'
    if identifier == 'G04':
        return True, 'Open the settings sheet without applying anything.'
    if identifier == 'G05':
        if facts.provider_state in (PROVIDER_AVAILABLE, PROVIDER_UNKNOWN):
            return True, 'Choose the provider for the next proposal.'
        return False, facts.provider_reason or 'The provider list is not available.'
    if identifier == 'Y01':
        return True, 'Show the diagnostics this application already collected.'
    if identifier == 'Y02':
        return True, 'Refresh read-only component health.'
    if identifier == 'S01':
        if facts.provider_state == PROVIDER_UNKNOWN and not facts.provider_name:
            return False, 'There is no status to explain yet.'
        return True, 'Read the current state, cause and next step.'
    if identifier == 'T01':
        if facts.approval_pending:
            return True, 'Open the exact proposal without granting authority.'
        return False, 'There is no proposal waiting for review.'
    if identifier == 'T02':
        if not facts.approval_pending:
            return False, 'There is no review to approve.'
        return True, 'Consume the one-use authority for the exact reviewed action.'
    if identifier == 'T03':
        if not facts.approval_pending:
            return False, 'There is no pending review to decline.'
        return True, 'Refuse the reviewed action without executing it.'
    if identifier == 'T04':
        if not facts.approval_pending:
            return False, 'There is no pending review to defer.'
        return True, 'Leave the action unexecuted; a fresh review is needed later.'
    if identifier == 'T05':
        if facts.approval_pending or facts.task_state in ('working', 'none'):
            return True, 'Revise the goal and produce a new action version.'
        return False, 'The task cannot be corrected at this point.'
    if identifier == 'T06':
        if not facts.approval_pending:
            return False, 'There is no review to read.'
        return True, 'Speak the exact destination, prompt and attachments.'
    if identifier == 'T07':
        if facts.review_page > 1:
            return True, 'Go to the previous review page.'
        return False, 'This is the first review page.'
    if identifier == 'T08':
        if facts.review_pages and facts.review_page < facts.review_pages:
            return True, 'Go to the next review page.'
        return False, 'This is the last review page.'
    if identifier == 'T09':
        if facts.verified or facts.outcome_unknown or task_busy or facts.task_state in ('completed', 'failed', 'cancelled'):
            return True, 'Show the receipts and observations for this task.'
        return False, 'No receipt has been recorded for this task yet.'
    if identifier == 'V01':
        if facts.speaker_available:
            return True, 'Replay the reply without repeating its tools.'
        return False, 'No playback component is available.'
    if identifier == 'V02':
        if facts.speaker_available:
            return True, 'Mute or unmute playback only.'
        return False, 'No playback component is available.'
    if identifier == 'V03':
        if listening:
            return True, 'Capture stops safely before the input device changes.'
        return True, 'Choose from the detected input devices.'
    if identifier == 'N01':
        if facts.news_loading:
            return False, 'A news refresh is already running.'
        return True, 'Fetch the configured news scope.'
    if identifier == 'N02':
        if facts.news_count:
            return True, 'Open the exact source URL for the selected item.'
        return False, 'There is no news item to open yet.'
    if identifier == 'C01':
        if facts.comms_error:
            return False, facts.comms_error
        if facts.comms_connected:
            return True, 'Read the connected inbox scope.'
        return False, 'No communication source is connected.'
    if identifier == 'C02':
        if facts.comms_connected:
            return True, 'Show the exact recipients, content and attachments.'
        return False, 'There is no prepared draft to review.'
    if identifier == 'C03':
        if facts.comms_connected:
            return True, 'Send the exact separately approved message.'
        return False, 'No message is authorised for sending.'
    if identifier == 'Q01':
        return True, 'Turn this request into a proposal.'
    if identifier == 'Q02':
        return True, 'Clear the unsent command input.'
    if identifier == 'F01':
        return True, 'Stage a file for review.'
    if identifier == 'F02':
        return True, 'Stage a folder and its declared scope.'
    if identifier == 'F03':
        if facts.staged_files:
            return True, 'Remove the selected item from this task.'
        return False, 'No item is staged.'
    if identifier == 'F04':
        if facts.staged_files:
            return True, 'Open the selected item in a safe preview.'
        return False, 'No item is staged.'
    if identifier == 'F05':
        if facts.staged_files:
            return True, 'Show the proposed fresh output path and type.'
        return False, 'No task-correlated artifact is available yet.'
    if identifier == 'F06':
        if facts.staged_files:
            return True, 'Run the scoped download and verification.'
        return False, 'No artifact has been approved for download.'
    if identifier == 'P01':
        return True, 'Apply the visible preference diff.'
    if identifier == 'P02':
        return True, 'Discard uncommitted settings edits.'
    if identifier == 'P03':
        return True, 'Show the defaults proposed for reset.'
    if identifier == 'P04':
        return True, 'Change the HUD motion mode.'
    if identifier == 'P05':
        return True, 'Set the response language; the interface stays English.'
    return False, 'This control has no runtime binding yet.'


def evaluate(control: Control, facts: HudFacts) -> ControlStatus:
    """Resolve one control against the current facts."""
    enabled, reason = _enabled(control.id, facts)
    return ControlStatus(
        id=control.id,
        label=control.label,
        surface=control.surface,
        enabled=enabled,
        reason=reason,
        spoken_reason=reason,
        authority_scope=control.authority_scope,
    )


def evaluate_all(facts: HudFacts) -> tuple:
    """Resolve every control against the current facts."""
    return tuple(evaluate(control, facts) for control in CONTROLS)


def status_for(identifier: str, facts: HudFacts) -> ControlStatus:
    """Resolve one control by identifier."""
    control = CONTROLS_BY_ID.get(identifier)
    if control is None:
        raise KeyError(identifier)
    return evaluate(control, facts)
