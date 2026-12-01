"""Checks for the M-CORE HUD contract, tokens and truthful state model.

These tests do not need Qt, so they run on a build machine and in CI
without a display stack. They cover the rules that keep the HUD honest:
the tokens are the published ones, the motion modes change decoration only,
and nothing on screen is ever invented.
"""
import json
from pathlib import Path

import pytest

from desktop import mcore_contract as contract
from desktop import mcore_design as design
from desktop import mcore_hud_state as hud

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets' / 'hud'


# -- the published design tokens -----------------------------------------

def test_reference_tokens_are_the_published_ones():
    """The palette in the code is exactly the palette in the design files."""
    published = json.loads((ASSETS / 'design_tokens.json').read_text(encoding='utf-8'))
    colours = published['colors']
    assert design.REFERENCE_TOKENS == {
        'ground': colours['ground'],
        'panel': colours['panel'],
        'raised': colours['raised'],
        'cyan': colours['cyan'],
        'text': colours['text'],
        'muted': colours['muted'],
        'blue': colours['blue'],
        'amber': colours['amber'],
        'stop': colours['stop'],
        'success': colours['success'],
        'control': colours['control'],
        'divider': colours['divider'],
        'disabled': colours['disabled'],
    }


def test_motion_modes_are_the_published_ones():
    published = json.loads((ASSETS / 'design_tokens.json').read_text(encoding='utf-8'))
    assert list(design.MOTION_MODES) == published['motion_modes']


@pytest.mark.parametrize('name', ['text', 'muted', 'cyan', 'blue', 'amber',
                                  'stop', 'success', 'disabled'])
def test_semantic_tokens_keep_the_published_contrast(name):
    """The contrast the design file claims is the contrast the code gets."""
    published = json.loads((ASSETS / 'design_tokens.json').read_text(encoding='utf-8'))
    spec = json.loads((ASSETS / 'interaction_spec.json').read_text(encoding='utf-8'))
    foreground = design.REFERENCE_TOKENS[name]
    for surface in ('panel', 'raised', 'ground'):
        expected = spec['contrast']['ratios'][name][surface]
        actual = design.contrast_ratio(foreground, design.REFERENCE_TOKENS[surface])
        assert actual == pytest.approx(expected, rel=1e-6), (name, surface)


def test_control_border_keeps_its_published_contrast():
    published = json.loads((ASSETS / 'interaction_spec.json').read_text(encoding='utf-8'))
    expected = published['contrast']['ratios']['control_border']['panel']
    actual = design.contrast_ratio(design.CONTROL, design.PANEL)
    assert actual == pytest.approx(expected, rel=1e-6)


# -- motion modes ---------------------------------------------------------

@pytest.mark.parametrize('mode', ['Normal', 'normal', 'NORMAL'])
def test_normal_mode_is_recognised(mode):
    assert design.normalise_motion_mode(mode) == design.NORMAL


def test_an_unknown_mode_falls_back_to_normal():
    assert design.normalise_motion_mode('Disco') == design.NORMAL
    assert design.normalise_motion_mode(None) == design.NORMAL


def test_a_legacy_reduced_preference_is_migrated_not_lost():
    assert design.normalise_motion_mode(None, legacy_reduced=True) == design.REDUCED
    assert design.normalise_motion_mode('Economy', legacy_reduced=True) == design.ECONOMY


@pytest.mark.parametrize('state,expected', [
    ('idle', 83), ('standby', 83), ('approval', 83), ('listening', 33),
    ('speaking', 33), ('working', 33), ('thinking', 33), ('responding', 33),
])
def test_normal_mode_keeps_the_shipped_cadence(state, expected):
    """Normal must feel exactly like the HUD that already shipped."""
    assert design.motion_profile(state, design.NORMAL).interval == expected
    assert design.motion_profile(state, design.NORMAL).interval == \
        design.motion_interval(state, True, True)


def test_economy_is_slower_and_paints_fewer_layers():
    normal = design.motion_profile('working', design.NORMAL)
    economy = design.motion_profile('working', design.ECONOMY)
    assert economy.interval > normal.interval
    assert economy.layers < normal.layers
    assert economy.orbit is True
    assert economy.pulse is False
    assert economy.sweep is False


def test_reduced_removes_the_decoration_and_nothing_else():
    profile = design.motion_profile('listening', design.REDUCED)
    assert profile.interval is None
    assert profile.layers == 0
    assert profile.orbit is False
    assert profile.pulse is False
    assert profile.sweep is False
    assert profile.parallax is False
    # The state itself is still reported — decoration is not authority.
    assert profile.mode == design.REDUCED


@pytest.mark.parametrize('state', ['stopped', 'error'])
def test_a_stopped_or_failed_task_never_animates(state):
    for mode in design.MOTION_MODES:
        assert design.motion_profile(state, mode).interval is None


def test_a_hidden_window_never_animates():
    for mode in design.MOTION_MODES:
        assert design.motion_profile('working', mode, visible=False).interval is None


def test_every_motion_mode_explains_itself():
    for mode in design.MOTION_MODES:
        assert design.motion_profile('idle', mode).reason


# -- the truthful state model ---------------------------------------------

def test_an_unmeasured_reading_is_unavailable_not_zero():
    facts = hud.HudFacts()
    snapshot = hud.derive(facts)
    assert snapshot.metrics['cpu'] == hud.UNAVAILABLE
    assert snapshot.metrics['ram'] == hud.UNAVAILABLE
    assert snapshot.metrics['gpu'] == hud.UNAVAILABLE
    assert snapshot.metrics['temperature'] == hud.UNAVAILABLE
    assert '0' not in snapshot.metrics.values()


def test_an_observed_reading_is_shown_with_its_unit():
    facts = hud.HudFacts(cpu_percent=24.0, ram_percent=61.5)
    snapshot = hud.derive(facts)
    assert snapshot.metrics['cpu'] == '24%'
    assert snapshot.metrics['ram'] == '61.5%'


def test_a_pending_review_is_the_state_the_owner_sees():
    facts = hud.HudFacts(approval_pending=True, task_label='Open example.com',
                         approval_version='v3')
    snapshot = hud.derive(facts)
    assert snapshot.state == 'review_required'
    assert snapshot.label == 'REVIEW REQUIRED'


def test_an_unconfirmed_submission_is_never_offered_as_a_resend():
    facts = hud.HudFacts(outcome_unknown=True, task_state='working')
    snapshot = hud.derive(facts)
    assert snapshot.state == 'outcome_unknown'
    assert snapshot.label == 'OUTCOME UNKNOWN'
    assert any('resend is locked' in warning for warning in snapshot.warnings)


def test_a_stopped_task_does_not_claim_the_work_was_undone():
    facts = hud.HudFacts(task_state='cancelled')
    snapshot = hud.derive(facts)
    assert snapshot.state == 'stopped'
    assert any('were not undone' in warning for warning in snapshot.warnings)


def test_the_live_session_is_only_active_when_it_really_is():
    idle = hud.derive(hud.HudFacts(live_session_active=False, live_session_state='Disconnected'))
    assert idle.indicator(hud.INDICATOR_LIVE) == 'Disconnected'
    live = hud.derive(hud.HudFacts(live_session_active=True, live_session_state='Active'))
    assert live.indicator(hud.INDICATOR_LIVE) == 'Active'


def test_the_microphone_indicator_reflects_the_real_capture_state():
    assert hud.derive(hud.HudFacts(mic_state='off')).indicator(hud.INDICATOR_MIC) == 'Mic off'
    assert hud.derive(hud.HudFacts(mic_state='muted')).indicator(hud.INDICATOR_MIC) == 'Mic muted'
    live = hud.derive(hud.HudFacts(mic_state='live', mic_device='Studio Mic'))
    assert 'Studio Mic' in live.indicator(hud.INDICATOR_MIC)


def test_speaker_mute_and_microphone_mute_are_separate():
    facts = hud.HudFacts(mic_state='live', speaker_muted=True)
    snapshot = hud.derive(facts)
    assert snapshot.speaker_text == 'Speaker muted'
    assert 'Mic live' in snapshot.mic_text


def test_the_phone_and_the_robot_are_only_planned():
    snapshot = hud.derive(hud.HudFacts())
    assert 'Planned' in snapshot.indicator(hud.INDICATOR_FUTURE)
    for identifier in ('phone', 'robot'):
        panel = snapshot.panel(identifier)
        assert panel.state == hud.PANEL_PLANNED


def test_every_named_surface_has_a_panel_state():
    facts = hud.HudFacts()
    snapshot = hud.derive(facts)
    available = {panel.id for panel in snapshot.panels}
    for needed in ('system', 'status', 'task', 'voice', 'news', 'communications',
                   'command', 'files', 'settings'):
        assert needed in available, needed


def test_a_provider_without_a_key_is_not_shown_as_ready():
    facts = hud.HudFacts(provider_name='OpenAI', provider_state=hud.PROVIDER_SIGNIN,
                         provider_reason='Add a key in the provider manager.')
    snapshot = hud.derive(facts)
    assert 'Sign-in required' in snapshot.provider_text
    assert 'Add a key' in snapshot.provider_text


# -- the control contract -------------------------------------------------

def test_the_contract_holds_the_published_number_of_controls():
    published = json.loads((ASSETS / 'interaction_spec.json').read_text(encoding='utf-8'))
    assert len(contract.CONTROLS) == len(published['buttons']) == 38
    assert [control.id for control in contract.CONTROLS] == \
        [button['id'] for button in published['buttons']]


def test_the_contract_covers_every_published_surface():
    published = json.loads((ASSETS / 'interaction_spec.json').read_text(encoding='utf-8'))
    assert set(contract.surfaces()) == set(published['surfaces'])


def test_every_control_carries_a_purpose_a_spoken_form_and_an_authority_scope():
    for control in contract.CONTROLS:
        assert control.function.strip(), control.id
        assert control.spoken_equivalent.strip(), control.id
        assert control.authority_scope.strip(), control.id
        assert control.enabled_rule.strip(), control.id


def test_a_disabled_control_always_says_why():
    facts = hud.HudFacts()
    for status in contract.evaluate_all(facts):
        if not status.enabled:
            assert status.reason.strip(), status.id


def test_approving_is_only_possible_with_a_pending_review():
    facts = hud.HudFacts()
    assert contract.status_for('T02', facts).enabled is False
    facts.approval_pending = True
    assert contract.status_for('T02', facts).enabled is True


def test_interrupt_is_playback_only_and_needs_speech():
    control = contract.CONTROLS_BY_ID['G02']
    assert control.authority_scope == contract.SCOPE_PLAYBACK
    facts = hud.HudFacts()
    assert contract.status_for('G02', facts).enabled is False
    facts.voice_state = 'speaking'
    assert contract.status_for('G02', facts).enabled is True


def test_interrupt_never_claims_to_cancel_a_task():
    control = contract.CONTROLS_BY_ID['G02']
    assert 'without undoing a submitted task' in control.function
    stop = contract.CONTROLS_BY_ID['G03']
    assert stop.authority_scope == contract.SCOPE_CANCEL


def test_a_mic_control_can_never_claim_capture_while_it_is_off():
    facts = hud.HudFacts(mic_state='off')
    status = contract.status_for('G01', facts)
    assert status.authority_scope == contract.SCOPE_CAPTURE
    snapshot = hud.derive(facts)
    assert snapshot.mic_text == 'Mic off'


def test_the_provider_control_refuses_an_unavailable_provider():
    facts = hud.HudFacts(provider_state=hud.PROVIDER_UNAVAILABLE,
                         provider_reason='The endpoint did not answer.')
    status = contract.status_for('G05', facts)
    assert status.enabled is False
    assert 'did not answer' in status.reason


def test_the_download_control_never_follows_the_prompt_approval():
    review = contract.CONTROLS_BY_ID['F05']
    save = contract.CONTROLS_BY_ID['F06']
    assert review.authority_scope == contract.SCOPE_DOWNLOAD_REVIEW
    assert save.authority_scope == contract.SCOPE_DOWNLOAD
    assert review.id != save.id


def test_the_settings_reset_only_stages_a_diff():
    control = contract.CONTROLS_BY_ID['P03']
    assert control.authority_scope == contract.SCOPE_PREF_REVIEW
    assert 'Save changes applies the reviewed scope' in control.visual_state


def test_the_response_language_control_does_not_claim_recognition_is_validated():
    control = contract.CONTROLS_BY_ID['P05']
    assert 'does not claim that microphone recognition has been validated' in control.visual_state
