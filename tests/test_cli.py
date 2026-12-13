import subprocess
import sys

import pytest

from nai_watermark_remover.cli import main


def test_module_version_from_another_directory(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "nai_watermark_remover", "--version"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "0.1.0" in result.stdout


def test_cli_reports_each_missing_file_and_returns_failure(tmp_path, capsys):
    assert main([str(tmp_path / "one.jpg"), str(tmp_path / "two.jpg")]) == 1
    errors = capsys.readouterr().err
    assert "one.jpg" in errors and "two.jpg" in errors


@pytest.mark.parametrize("single_file", [False, True])
def test_cli_validates_correlation_cutoff(tmp_path, small_reference, capsys, single_file):
    source, _, _, _ = small_reference
    output = tmp_path / "out.png" if single_file else tmp_path / "out"
    arguments = (
        ["clean", str(source), str(output)] if single_file else [str(source), "-o", str(output)]
    )
    arguments += ["--profile", str(tmp_path / "profile.json"), "--min-correlation", "0"]
    assert main(arguments) == 1
    assert "min_correlation" in capsys.readouterr().err
    assert not output.exists()
