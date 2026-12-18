import importlib

import app.config as config


def _reload(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("CORS_ORIGINS", raising=False)
    else:
        monkeypatch.setenv("CORS_ORIGINS", value)
    return importlib.reload(config).CORS_ORIGINS


def test_cors_default_keeps_localhost(monkeypatch):
    assert _reload(monkeypatch, None) == ["http://localhost:5173", "http://127.0.0.1:5173"]
    importlib.reload(config)


def test_cors_env_adds_origins(monkeypatch):
    origins = _reload(monkeypatch, " https://a.example.com/ ,https://b.example.com,, http://localhost:5173")
    assert origins == ["http://localhost:5173", "http://127.0.0.1:5173",
                       "https://a.example.com", "https://b.example.com"]
    monkeypatch.delenv("CORS_ORIGINS")
    importlib.reload(config)
