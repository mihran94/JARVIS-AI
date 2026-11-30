"""The isolated inspector must preserve non-ASCII Windows titles."""
import json
from types import SimpleNamespace

from automation import inspection
import pytest


def test_child_uses_utf8_even_when_windows_locale_is_not_utf8(monkeypatch):
    rows = [{'title': 'கணிப்பான் — Calculator', 'pid': 42}]

    def run(args, **kwargs):
        assert args[1:4] == ['-I', '-X', 'utf8']
        assert kwargs['encoding'] == 'utf-8'
        return SimpleNamespace(returncode=0, stdout=json.dumps(rows, ensure_ascii=False))

    monkeypatch.setattr(inspection.sys, 'platform', 'win32')
    monkeypatch.setattr(inspection.subprocess, 'run', run)
    assert inspection.inspect_windows() == rows


@pytest.mark.parametrize(('status', 'cloaked', 'expected'), [(0, 0, False), (0, 1, True), (-1, 0, True)])
def test_hidden_uwp_instances_and_failed_queries_are_excluded(monkeypatch, status, cloaked, expected):
    class Query:
        def __call__(self, hwnd, attribute, output, size):
            assert (hwnd, attribute) == (42, 14)
            output._obj.value = cloaked
            return status

    monkeypatch.setattr(inspection.ctypes, 'WinDLL', lambda *a, **k:
                        SimpleNamespace(DwmGetWindowAttribute=Query()), raising=False)
    assert inspection.is_cloaked(42) is expected
