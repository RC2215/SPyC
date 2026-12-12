import subprocess
import sys
from importlib.metadata import version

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


def test_package_imports_without_metadata(pytestconfig):
    code = 'import rc_spyc.exceptions; print(rc_spyc.exceptions.SpycException.__name__)'
    root = pytestconfig.rootpath
    command = [sys.executable, '-S', '-c', code]
    result = subprocess.run(command, check=False, capture_output=True, text=True, cwd=root)
    assert result.stdout == 'SpycException\n', result.stderr
