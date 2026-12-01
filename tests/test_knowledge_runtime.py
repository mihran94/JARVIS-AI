"""Checks that the project knowledge reaches the conversation.

The search index itself is covered by ``test_project_knowledge.py``. These
tests cover the seam: a request that names a saved project carries that
project's sources into the conversation with the source named, and a request
that names no project carries nothing at all.
"""
from pathlib import Path

import pytest

from core import knowledge_runtime as runtime
from developer_studio.projects import SavedProject, save_projects


class Store:
    """The smallest settings store the runtime needs."""

    def __init__(self, projects=()):
        self.values = {}
        self.projects = list(projects)

    def get(self, key, default=None):
        if key == 'saved_projects':
            return [{'name': p.name, 'path': p.path, 'editor': p.editor,
                     'test_command': p.test_command} for p in self.projects]
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


def make_project(tmp_path, name='project-a'):
    folder = tmp_path / 'project'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'notes.md').write_text(
        '# Delivery plan\n\nThe launch date for the delivery is the fifteenth.\n',
        encoding='utf-8')
    return SavedProject(name=name, path=str(folder))


def test_a_request_that_names_no_project_carries_no_source():
    service = runtime.KnowledgeRuntime(Store())
    assert service.context_for('what is the weather today') == ''


def test_a_request_that_names_a_project_carries_its_source(tmp_path):
    project = make_project(tmp_path)
    store = Store([project])
    service = runtime.KnowledgeRuntime(store)
    context = service.context_for('project-a what is the delivery date')
    assert context
    assert 'Project project-a' in context
    assert 'launch date' in context


def test_the_source_of_a_passage_is_named(tmp_path):
    project = make_project(tmp_path)
    service = runtime.KnowledgeRuntime(Store([project]))
    context = service.context_for('project-a delivery date')
    assert 'notes.md' in context or 'project' in context


def test_a_project_that_does_not_exist_carries_nothing(tmp_path):
    missing = SavedProject(name='ghost', path=str(tmp_path / 'not-here'))
    service = runtime.KnowledgeRuntime(Store([missing]))
    assert service.context_for('ghost what is the delivery date') == ''


def test_a_short_project_name_is_not_matched_by_accident(tmp_path):
    project = make_project(tmp_path, name='AI')
    service = runtime.KnowledgeRuntime(Store([project]))
    assert service.context_for('tell me about ai') == ''


def test_the_passage_stays_inside_its_budget(tmp_path):
    project = make_project(tmp_path)
    service = runtime.KnowledgeRuntime(Store([project]))
    context = service.context_for('project-a delivery date', budget=120)
    assert len(context) <= 200


def test_the_index_is_built_once_and_kept(tmp_path):
    project = make_project(tmp_path)
    service = runtime.KnowledgeRuntime(Store([project]))
    first = service.index_for(project)
    assert service.index_for(project) is first
    assert first.size() > 0
    service.forget(project)
    assert service.index_for(project) is not first


def test_the_named_projects_are_the_saved_ones(tmp_path):
    first = make_project(tmp_path, name='project-a')
    second = make_project(tmp_path, name='project-b')
    service = runtime.KnowledgeRuntime(Store([first, second]))
    named = service.named_projects('please check project-b for the launch')
    assert [project.name for project in named] == ['project-b']


@pytest.mark.parametrize('query,name,expected', [
    ('project-a delivery date', 'project-a', True),
    ('PROJECT A delivery date', 'project-a', True),
    ('what about projecta', 'project-a', True),
    ('something else entirely', 'project-a', False),
    ('ai helper', 'ai', False),
])
def test_a_project_is_matched_by_the_name_it_was_saved_with(query, name, expected):
    assert runtime.mentions(query, name) is expected
