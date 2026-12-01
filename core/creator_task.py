"""One durable creator task, shared by every stage of a creator workflow.

WHAT THIS IS
    A research run, a plan, an asset selection, an edit, a revision and a
    delivery are stages of *one* job, not six unrelated conversations. This
    module keeps that job as a single record that survives a restart:

        request, constraints, project, assets, evidence, plan, approvals,
        expected outputs, per-stage status and verification receipts.

    The record lives in its own JSON file next to the local database. It is
    deliberately *not* a new table in the existing database, so the owner's
    history needs no migration and no backup before the first run.

WHAT THIS IS NOT
    * It does not run anything. It records what was asked, what was approved
      and what was actually observed.
    * It does not replay work. A stage that already completed stays
      completed; a stage that needs the owner's approval is never marked
      approved by this module.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

#: The stages of a creator task, in the order they normally happen.
STAGES = ('planning', 'research', 'assets', 'editing', 'revision', 'delivery')

#: The states a stage can be in. The names are the ones the owner sees.
PLANNING = 'Planning'
WAITING_FOR_APPROVAL = 'Waiting for approval'
WORKING = 'Working'
VERIFYING = 'Verifying'
COMPLETED = 'Completed'
INTERRUPTED = 'Interrupted'
BLOCKED = 'Blocked'
FAILED = 'Failed'
CANCELLED = 'Cancelled'

STAGE_STATUSES = (PLANNING, WAITING_FOR_APPROVAL, WORKING, VERIFYING, COMPLETED,
                  INTERRUPTED, BLOCKED, FAILED, CANCELLED)

#: The statuses that mean the stage still has work left for the owner.
OPEN_STATUSES = (PLANNING, WAITING_FOR_APPROVAL, WORKING, VERIFYING, INTERRUPTED,
                 BLOCKED)

#: Stages that must never be replayed without a fresh approval, because
#: they can spend money or produce a finished file.
REPLAY_FORBIDDEN = ('delivery',)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Stage:
    """One stage of the task."""

    name: str
    status: str = PLANNING
    detail: str = ''
    updated_at: str = field(default_factory=_now)
    receipt: dict = field(default_factory=dict)

    def as_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, value):
        return cls(name=str(value.get('name') or ''),
                   status=str(value.get('status') or PLANNING),
                   detail=str(value.get('detail') or ''),
                   updated_at=str(value.get('updated_at') or _now()),
                   receipt=dict(value.get('receipt') or {}))


@dataclass
class CreatorTask:
    """The whole creator task, as it is stored."""

    id: str
    request: str = ''
    constraints: list = field(default_factory=list)
    project: str = ''
    assets: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    plan: list = field(default_factory=list)
    approvals: list = field(default_factory=list)
    expected_outputs: list = field(default_factory=list)
    stages: list = field(default_factory=list)
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def stage(self, name):
        """One stage by name, or None."""
        for item in self.stages:
            if item.name == name:
                return item
        return None

    def remaining(self):
        """The stages that still have work left, in order."""
        return [item for item in self.stages
                if item.status in OPEN_STATUSES and item.status != COMPLETED]

    def completed(self):
        """The stages that are finished."""
        return [item for item in self.stages if item.status == COMPLETED]

    def as_dict(self):
        return {
            'id': self.id, 'request': self.request,
            'constraints': list(self.constraints), 'project': self.project,
            'assets': list(self.assets), 'evidence': list(self.evidence),
            'plan': list(self.plan), 'approvals': list(self.approvals),
            'expected_outputs': list(self.expected_outputs),
            'stages': [item.as_dict() for item in self.stages],
            'created_at': self.created_at, 'updated_at': self.updated_at,
        }

    @classmethod
    def from_dict(cls, value):
        return cls(
            id=str(value.get('id') or ''),
            request=str(value.get('request') or ''),
            constraints=list(value.get('constraints') or []),
            project=str(value.get('project') or ''),
            assets=list(value.get('assets') or []),
            evidence=list(value.get('evidence') or []),
            plan=list(value.get('plan') or []),
            approvals=list(value.get('approvals') or []),
            expected_outputs=list(value.get('expected_outputs') or []),
            stages=[Stage.from_dict(item) for item in value.get('stages') or []],
            created_at=str(value.get('created_at') or _now()),
            updated_at=str(value.get('updated_at') or _now()))


class CreatorTaskStore:
    """The durable file that holds the creator tasks."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # -- reading and writing -------------------------------------------------

    def _read(self):
        if not self.path.is_file():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []
        tasks = raw.get('tasks') if isinstance(raw, dict) else raw
        return list(tasks) if isinstance(tasks, list) else []

    def _write(self, tasks):
        """Write the file atomically, so a crash cannot truncate it."""
        handle, temporary = tempfile.mkstemp(dir=str(self.path.parent),
                                             prefix='.creator-tasks-', suffix='.json')
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                json.dump({'version': 1, 'tasks': tasks}, stream,
                          ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    # -- the task record ------------------------------------------------------

    def create(self, request, *, stages=STAGES, constraints=(), project='',
               assets=(), evidence=(), plan=(), expected_outputs=()):
        """Start one creator task with its stages."""
        import uuid
        task = CreatorTask(
            id=uuid.uuid4().hex,
            request=str(request or ''),
            constraints=list(constraints),
            project=str(project or ''),
            assets=list(assets),
            evidence=list(evidence),
            plan=list(plan),
            expected_outputs=list(expected_outputs),
            stages=[Stage(name=name, status=PLANNING) for name in stages])
        self.save(task)
        return task

    def save(self, task):
        """Store the task, keeping the other tasks untouched."""
        with self._lock:
            tasks = [item for item in self._read() if item.get('id') != task.id]
            tasks.append(task.as_dict())
            self._write(tasks)
        return task

    def get(self, task_id):
        """One task, or None."""
        for item in self._read():
            if item.get('id') == task_id:
                return CreatorTask.from_dict(item)
        return None

    def all(self):
        """Every task, newest first."""
        tasks = [CreatorTask.from_dict(item) for item in self._read()]
        tasks.sort(key=lambda task: task.created_at, reverse=True)
        return tasks

    # -- the stages -----------------------------------------------------------

    def set_stage(self, task, name, status, *, detail='', receipt=None):
        """Record the state of one stage."""
        if status not in STAGE_STATUSES:
            raise ValueError(f'Unknown stage status: {status}')
        stage = task.stage(name)
        if stage is None:
            stage = Stage(name=name)
            task.stages.append(stage)
        stage.status = status
        stage.detail = detail or stage.detail
        if receipt:
            stage.receipt = dict(receipt)
        stage.updated_at = _now()
        task.updated_at = stage.updated_at
        self.save(task)
        return stage

    def add_approval(self, task, approval):
        """Record what the owner approved, and when."""
        task.approvals.append(dict(approval))
        task.updated_at = _now()
        self.save(task)
        return task

    def add_evidence(self, task, reference):
        """Record a source that the task used."""
        task.evidence.append(dict(reference))
        task.updated_at = _now()
        self.save(task)
        return task

    # -- resuming -------------------------------------------------------------

    def resume_plan(self, task):
        """The reviewed work that is still left after a restart.

        A stage that already completed stays completed. A stage that can
        spend money or produce a finished file is never offered for a
        silent replay: it needs a fresh approval from the owner.
        """
        remaining = []
        for stage in task.remaining():
            if stage.name in REPLAY_FORBIDDEN and stage.status == COMPLETED:
                continue
            if stage.name in REPLAY_FORBIDDEN:
                stage.status = WAITING_FOR_APPROVAL
                stage.detail = 'Needs a fresh approval before it is run again.'
                remaining.append(stage)
                continue
            remaining.append(stage)
        task.updated_at = _now()
        self.save(task)
        return remaining

    def interrupted(self):
        """The tasks that were left in the middle of something."""
        return [task for task in self.all()
                if any(stage.status in (WORKING, VERIFYING, INTERRUPTED)
                       for stage in task.stages)]


def task_progress(task):
    """A short, honest summary of how far the task has come."""
    done = len(task.completed())
    total = len(task.stages)
    return {'done': done, 'total': total,
            'remaining': [stage.name for stage in task.remaining()],
            'status': task.stages[-1].status if task.stages else PLANNING}


__all__ = ['BLOCKED', 'CANCELLED', 'COMPLETED', 'CreatorTask', 'CreatorTaskStore',
           'FAILED', 'INTERRUPTED', 'OPEN_STATUSES', 'PLANNING', 'REPLAY_FORBIDDEN',
           'STAGES', 'STAGE_STATUSES', 'Stage', 'VERIFYING', 'WAITING_FOR_APPROVAL',
           'WORKING', 'task_progress']
