import pathlib
import sys

import pytest

# let the tests find data_gen/pipeline_utils.py
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "data_gen"))

import pipeline_utils  # noqa: E402
from pipeline_utils import retry  # noqa: E402


def _use_temp_log(tmp_path, monkeypatch):
    log = tmp_path / "logs" / "failures.log"
    monkeypatch.setattr(pipeline_utils, "LOG_FILE", log)
    return log


def test_succeeds_after_two_failures(tmp_path, monkeypatch):
    log = _use_temp_log(tmp_path, monkeypatch)
    calls = {"n": 0}

    @retry(tries=3, wait=0, step="demo")
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("network blip")
        return "ok"

    assert flaky() == "ok"
    assert calls["n"] == 3
    assert len(log.read_text().splitlines()) == 2  # two failures were logged


def test_gives_up_and_raises(tmp_path, monkeypatch):
    log = _use_temp_log(tmp_path, monkeypatch)
    calls = {"n": 0}

    @retry(tries=2, wait=0, step="demo")
    def always_fails():
        calls["n"] += 1
        raise ValueError("bad data")

    with pytest.raises(ValueError):
        always_fails()
    assert calls["n"] == 2
    text = log.read_text()
    assert "demo (try 2/2)" in text
    assert "ValueError: bad data" in text


def test_no_log_when_it_works(tmp_path, monkeypatch):
    log = _use_temp_log(tmp_path, monkeypatch)

    @retry(tries=3, wait=0)
    def fine():
        return 42

    assert fine() == 42
    assert not log.exists()