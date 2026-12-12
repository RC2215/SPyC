import importlib
import importlib.metadata
import sys
from importlib.metadata import PackageNotFoundError, version

import pytest

from rc_spyc.cli import main


def test_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(['--version'])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f'spyc {version("rc-spyc")}\n'


def test_no_arguments_prints_help(capsys):
    assert main([]) == 0
    assert capsys.readouterr().out.startswith('usage: spyc')


def test_package_imports_without_metadata(monkeypatch):
    def missing(name):
        raise PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, 'version', missing)
    for name in ('rc_spyc', 'rc_spyc.exceptions'):
        monkeypatch.delitem(sys.modules, name, raising=False)
    assert importlib.import_module('rc_spyc.exceptions').SpycException.__name__ == 'SpycException'
