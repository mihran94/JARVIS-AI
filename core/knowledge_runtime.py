"""The live knowledge of the projects the owner registered.

The search index in :mod:`core.knowledge` knows how to read a source and find
the pieces that best answer a question. This module connects it to the running
application: it notices which saved project a request talks about, indexes the
sources that project registered, and returns the passage that answers the
question together with the name of the source it came from.

WHY A REQUEST HAS TO NAME THE PROJECT
    A source is the owner's own work. It is placed in front of a provider only
    when the owner asked a question about that project, and only when the
    owner allowed local context to be used for this turn. A request that names
    no project gets no project source at all, so nothing is ever shared by
    accident.

WHAT THIS WILL NOT DO
    * It never sends a source anywhere on its own. The passage joins the
      conversation the owner is already having.
    * It never indexes a folder the owner did not save as a project.
    * It never guesses. A request that names nothing returns nothing.
"""
from __future__ import annotations

from core.knowledge import ProjectIndex, ProjectProfile

#: How much source text one request may carry.
DEFAULT_BUDGET = 2400

#: A project name shorter than this is not matched against a request, because
#: a short name is too easy to find inside an ordinary word.
MINIMUM_NAME_LENGTH = 3


def _normalise(text: str) -> str:
    """The comparable form of a name: letters and digits only."""
    return ''.join(char for char in str(text or '').casefold() if char.isalnum())


def mentions(query: str, name: str) -> bool:
    """Whether a request talks about the project with that name."""
    wanted = _normalise(name)
    if len(wanted) < MINIMUM_NAME_LENGTH:
        return False
    return wanted in _normalise(query)


class KnowledgeRuntime:
    """The searchable knowledge of the projects the owner saved."""

    def __init__(self, store):
        self.store = store
        self._indexes: dict = {}

    # -- what the request is about ----------------------------------------
    def named_projects(self, query: str) -> tuple:
        """The saved projects the request names, in the order they were saved."""
        from developer_studio.projects import load_projects

        found = []
        for project in load_projects(self.store):
            if mentions(query, project.name):
                found.append(project)
        return tuple(found)

    # -- the index ---------------------------------------------------------
    def index_for(self, project) -> ProjectIndex:
        """The index of one project's sources, built once and kept."""
        key = str(project.path)
        index = self._indexes.get(key)
        if index is None:
            profile = ProjectProfile(name=project.name, source_folders=(project.path,))
            index = ProjectIndex(profile)
            index.index_registered_sources(profile)
            self._indexes[key] = index
        return index

    def forget(self, project=None) -> None:
        """Drop a cached index so the sources are read again."""
        if project is None:
            self._indexes.clear()
            return
        self._indexes.pop(str(project.path), None)

    # -- the answer --------------------------------------------------------
    def context_for(self, query: str, budget: int = DEFAULT_BUDGET) -> str:
        """The source passage that answers a request about a named project.

        An empty string means no project was named, or the project has no
        source that answers the question. Nothing is invented to fill it.
        """
        parts = []
        for project in self.named_projects(query):
            index = self.index_for(project)
            passage = index.answer_context(query, budget=budget)
            if not passage:
                continue
            parts.append(f'Project {project.name}:\n{passage}')
        if not parts:
            return ''
        return '\n\n'.join(parts)[:budget]
