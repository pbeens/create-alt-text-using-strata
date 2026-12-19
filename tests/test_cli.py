"""
Tests of the command line with the fake Strata server.
"""

from __future__ import annotations

import pytest

from create_alt_text.cli import duration, main
from test_processor import KEY, add_photo, strata, texts  # noqa: F401  (strata is a fixture)


def test_run_status_and_resume(tmp_path, strata, monkeypatch, capsys):  # noqa: F811
    """
    A limited run continues later, and status reports both stages without writing.
    """
    monkeypatch.setenv("STRATA_API_KEY", KEY)
    for number in range(5):
        add_photo(tmp_path / f"{number}.jpg", number)
    before = sorted(tmp_path.iterdir())
    assert main(["status", str(tmp_path)]) == 0
    assert "0 of 5 described | 5 left" in capsys.readouterr().out
    assert sorted(tmp_path.iterdir()) == before

    assert main(["run", str(tmp_path), "--url", strata.url, "--limit", "2"]) == 0
    assert "500 tokens/s in, 20 out" in capsys.readouterr().out
    assert main(["status", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "2 of 5 described | 3 left" in output and "images/hour" in output
    assert main(["run", str(tmp_path), "--url", strata.url, "--quiet"]) == 0
    assert "5 of 5 described" in capsys.readouterr().out
    assert len(texts(tmp_path)) == 5


def test_problems_give_a_message_and_exit_code(tmp_path, strata, monkeypatch, capsys):  # noqa: F811
    """
    Expected problems never show a traceback.
    """
    monkeypatch.setenv("STRATA_API_KEY", "wrong")
    assert main(["check", "--url", strata.url]) == 1
    assert "did not accept the API key" in capsys.readouterr().err
    assert main(["status", str(tmp_path / "missing")]) == 1
    assert "does not exist" in capsys.readouterr().err
    assert main(["check", "--url", "http://example.com/v1"]) == 1
    assert "not on this computer" in capsys.readouterr().err
    monkeypatch.setenv("STRATA_API_KEY", KEY)
    assert main(["check", "--url", strata.url]) == 0
    assert "fake-model" in capsys.readouterr().out


@pytest.mark.parametrize("seconds, text", [(5, "under a minute"), (600, "10 min"), (3599, "1 h 0 min"),
                                            (5400, "1 h 30 min"), (180000, "2 days 2 h")])
def test_duration(seconds, text):
    """
    Durations read naturally at every scale.
    """
    assert duration(seconds) == text
