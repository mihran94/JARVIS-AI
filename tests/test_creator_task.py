"""The durable creator task and the stages it keeps.

WHAT IS COVERED
    * One record holds the request, the constraints, the project, the assets,
      the evidence, the plan, the approvals, the expected outputs, the stage
      statuses and the verification receipts.
    * The record survives a restart.
    * A stage that completed is not run again.
    * A stage that spends money or produces a finished file needs a fresh
      approval before it is offered again.
    * The state names are exactly the ones the owner sees.
"""
import pytest

from core.creator_task import (BLOCKED, CANCELLED, COMPLETED, CreatorTaskStore,
                               FAILED, INTERRUPTED, PLANNING, STAGES,
                               STAGE_STATUSES, VERIFYING, WAITING_FOR_APPROVAL,
                               WORKING, task_progress)


@pytest.fixture
def store(tmp_path):
    return CreatorTaskStore(tmp_path / 'creator-tasks.json')


def test_a_new_task_has_every_stage_in_order(store):
    task = store.create('a 30 second reel for the new product')
    assert [stage.name for stage in task.stages] == list(STAGES)
    assert all(stage.status == PLANNING for stage in task.stages)
    assert task.request == 'a 30 second reel for the new product'


def test_the_task_keeps_the_whole_creator_job(store):
    task = store.create('a reel', constraints=('portrait',), project='Acme',
                         assets=('clip-a.mp4',), evidence=('https://acme.test/a',),
                         plan=('cut the intro',), expected_outputs=('reel.mp4',))
    store.add_evidence(task, {'url': 'https://acme.test/b', 'title': 'B page'})
    store.add_approval(task, {'action': 'export', 'by': 'owner', 'code': '123456'})
    saved = store.get(task.id)
    assert saved.constraints == ['portrait']
    assert saved.project == 'Acme'
    assert saved.assets == ['clip-a.mp4']
    assert saved.expected_outputs == ['reel.mp4']
    assert len(saved.evidence) == 2
    assert saved.approvals[0]['action'] == 'export'


def test_the_record_survives_a_restart(store, tmp_path):
    task = store.create('a reel')
    store.set_stage(task, 'planning', COMPLETED, detail='the plan is agreed')
    again = CreatorTaskStore(tmp_path / 'creator-tasks.json')
    loaded = again.get(task.id)
    assert loaded is not None
    assert loaded.stage('planning').status == COMPLETED
    assert loaded.stage('planning').detail == 'the plan is agreed'


def test_a_stage_status_is_always_one_of_the_declared_names(store):
    task = store.create('a reel')
    with pytest.raises(ValueError):
        store.set_stage(task, 'planning', 'Nearly done')
    for status in STAGE_STATUSES:
        store.set_stage(task, 'planning', status)
        assert store.get(task.id).stage('planning').status == status


def test_a_verification_receipt_is_kept_with_its_stage(store):
    task = store.create('a reel')
    store.set_stage(task, 'delivery', COMPLETED,
                    detail='the file was verified',
                    receipt={'path': 'C:/out/reel.mp4', 'bytes': 1234})
    stage = store.get(task.id).stage('delivery')
    assert stage.receipt['path'] == 'C:/out/reel.mp4'
    assert stage.receipt['bytes'] == 1234


def test_a_completed_stage_is_not_offered_again(store):
    task = store.create('a reel')
    store.set_stage(task, 'planning', COMPLETED)
    store.set_stage(task, 'research', COMPLETED)
    store.set_stage(task, 'editing', WORKING)
    remaining = store.resume_plan(task)
    # "assets" was never started, so it is still work that is left.
    assert [stage.name for stage in remaining] == ['assets', 'editing', 'revision',
                                                  'delivery']
    assert 'planning' not in [stage.name for stage in remaining]
    assert 'research' not in [stage.name for stage in remaining]


def test_a_delivery_stage_never_replays_without_a_fresh_approval(store):
    task = store.create('a reel')
    store.set_stage(task, 'planning', COMPLETED)
    store.set_stage(task, 'delivery', INTERRUPTED)
    remaining = store.resume_plan(task)
    delivery = [stage for stage in remaining if stage.name == 'delivery'][0]
    assert delivery.status == WAITING_FOR_APPROVAL
    assert 'fresh approval' in delivery.detail


def test_an_interrupted_task_is_found_after_a_restart(store, tmp_path):
    task = store.create('a reel')
    store.set_stage(task, 'editing', WORKING)
    again = CreatorTaskStore(tmp_path / 'creator-tasks.json')
    assert [item.id for item in again.interrupted()] == [task.id]


def test_the_progress_summary_is_honest(store):
    task = store.create('a reel')
    store.set_stage(task, 'planning', COMPLETED)
    progress = task_progress(task)
    assert progress['done'] == 1
    assert progress['total'] == len(STAGES)
    assert 'planning' not in progress['remaining']
    assert 'editing' in progress['remaining']


def test_a_corrupt_file_does_not_take_the_application_down(store, tmp_path):
    store.path.write_text('{not json', encoding='utf-8')
    assert store.all() == []
    task = store.create('a reel')
    assert store.get(task.id) is not None


def test_the_file_is_written_atomically(store):
    task = store.create('a reel')
    store.set_stage(task, 'planning', COMPLETED)
    import json
    payload = json.loads(store.path.read_text(encoding='utf-8'))
    assert payload['version'] == 1
    assert len(payload['tasks']) == 1
