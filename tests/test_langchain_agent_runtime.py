import importlib

import pytest


@pytest.fixture(autouse=True)
def restore_config_module():
    yield

    import app.config as config

    importlib.reload(config)


def test_langchain_runtime_config_defaults(monkeypatch):
    monkeypatch.delenv("AGENT_RUNTIME", raising=False)
    monkeypatch.delenv("AGENT_CHECKPOINT_BACKEND", raising=False)
    monkeypatch.delenv("AGENT_STORE_BACKEND", raising=False)
    monkeypatch.delenv("AGENT_SUMMARY_TRIGGER_MESSAGES", raising=False)
    monkeypatch.delenv("AGENT_SUMMARY_KEEP_MESSAGES", raising=False)

    import app.config as config

    importlib.reload(config)

    assert config.settings.AGENT_RUNTIME == "legacy"
    assert config.settings.AGENT_CHECKPOINT_BACKEND == "mysql"
    assert config.settings.AGENT_STORE_BACKEND == "mysql"
    assert config.settings.AGENT_SUMMARY_TRIGGER_MESSAGES == 30
    assert config.settings.AGENT_SUMMARY_KEEP_MESSAGES == 20


def test_langchain_runtime_config_accepts_override(monkeypatch):
    monkeypatch.setenv("AGENT_RUNTIME", "langchain")
    monkeypatch.setenv("AGENT_CHECKPOINT_BACKEND", "memory")
    monkeypatch.setenv("AGENT_STORE_BACKEND", "memory")
    monkeypatch.setenv("AGENT_SUMMARY_TRIGGER_MESSAGES", "45")
    monkeypatch.setenv("AGENT_SUMMARY_KEEP_MESSAGES", "15")

    import app.config as config

    importlib.reload(config)

    assert config.settings.AGENT_RUNTIME == "langchain"
    assert config.settings.AGENT_CHECKPOINT_BACKEND == "memory"
    assert config.settings.AGENT_STORE_BACKEND == "memory"
    assert config.settings.AGENT_SUMMARY_TRIGGER_MESSAGES == 45
    assert config.settings.AGENT_SUMMARY_KEEP_MESSAGES == 15
