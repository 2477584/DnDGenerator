import re
import subprocess
import sys

import dnd_creator


def test_version_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", dnd_creator.__version__)


def test_main_prints_version() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "dnd_creator"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0
    assert result.stdout.strip() == dnd_creator.__version__
