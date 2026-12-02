import re
import runpy

import pytest

import dnd_creator


def test_version_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", dnd_creator.__version__)


def test_main_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("dnd_creator", run_name="__main__")
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == dnd_creator.__version__
