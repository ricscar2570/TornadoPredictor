"""Protect the original exercise without contacting any provider or recipient."""
import hashlib
import importlib
from pathlib import Path
import runpy
import sys
from unittest.mock import MagicMock

import pandas as pd
import pytest


def test_baseline():
    lines = Path("evidence/legacy.txt").read_text().splitlines()
    assert len(lines) == 12
    for line in lines:
        sha, path = line.split()
        raw = Path(path).read_bytes()
        assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() == sha


@pytest.mark.parametrize("prefix", ["", "src."])
def test_fetch(prefix, monkeypatch, tmp_path):
    module = importlib.import_module(prefix+"data_pipeline")
    get = MagicMock()
    monkeypatch.setattr(module.requests, "get", get)
    sample = dict(main={}, weather=[], wind={})
    get.return_value.status_code = 200
    get.return_value.json.return_value = sample
    assert module.validate_data(module.fetch_weather_data("fake", "test")) == sample
    for key in sample:
        assert module.validate_data({k: v for k, v in sample.items() if k != key}) is None
    get.return_value.status_code = 500
    assert not module.fetch_weather_data("fake", "test")
    module.save_data_to_csv(sample, tmp_path/"data.csv")
    assert len(pd.read_csv(tmp_path/"data.csv")) == 1


@pytest.mark.parametrize("prefix", ["", "src."])
def test_xgb(prefix, tmp_path):
    module = importlib.import_module(prefix+"model_training")
    frame = pd.DataFrame({"value": [0, 1]*30, "tornado": [0, 1]*30})
    path = tmp_path/"input.csv"
    frame.to_csv(path, index=False)
    x, y = module.load_data(path)
    assert "tornado" not in x.columns
    assert module.evaluate_model(module.train_model(x, y), x, y) == 1


@pytest.mark.parametrize("prefix", ["", "src."])
def test_notifications(prefix, monkeypatch):
    module = importlib.import_module(prefix+"notifications")
    post, smtp = MagicMock(), MagicMock()
    monkeypatch.setattr(module.requests, "post", post)
    monkeypatch.setattr(module.smtplib, "SMTP", smtp)
    module.send_slack_notification("mock", "test")
    post.assert_called_once_with("mock", json={"text": "test"})
    module.send_email_notification("mock", 123, "a@example.org", "b@example.org", "mock", "test", "test")
    smtp.return_value.__enter__.return_value.send_message.assert_called_once()


@pytest.mark.parametrize("path", ["dashboard.py", "src/dashboard.py"])
def test_dashboard(path, tmp_path, monkeypatch):
    entry = Path(path).resolve()
    monkeypatch.chdir(tmp_path)
    pd.DataFrame({"latitude": [35.], "longitude": [-95.]}).to_csv("weather_data.csv", index=False)
    st, bridge = MagicMock(), MagicMock()
    st.sidebar.slider.return_value = .7
    monkeypatch.setitem(sys.modules, "streamlit", st)
    monkeypatch.setitem(sys.modules, "streamlit_folium", bridge)
    runpy.run_path(str(entry))
    bridge.st_folium.assert_called_once()


def test_monitoring_and_map():
    import monitoring
    from src.map_utils import create_map
    before = monitoring.requests_total._value.get()
    monitoring.increment_requests()
    monitoring.increment_errors()
    assert monitoring.requests_total._value.get() == before+1
    assert create_map([35, -95]).location == [35, -95]
