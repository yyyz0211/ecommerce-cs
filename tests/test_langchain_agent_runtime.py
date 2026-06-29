import importlib


def test_langchain_runtime_config_defaults(monkeypatch):
    monkeypatch.delenv("AGENT_RUNTIME", raising=False)
    monkeypatch.delenv("AGENT_CHECKPOINT_BACKEND", raising=False)
    monkeypatch.delenv("AGENT_STORE_BACKEND", raising=False)

    import app.config as config

    importlib.reload(config)

    assert config.settings.AGENT_RUNTIME == "legacy"
    assert config.settings.AGENT_CHECKPOINT_BACKEND == "mysql"
    assert config.settings.AGENT_STORE_BACKEND == "mysql"


def test_langchain_runtime_config_accepts_override(monkeypatch):
    monkeypatch.setenv("AGENT_RUNTIME", "langchain")
    monkeypatch.setenv("AGENT_CHECKPOINT_BACKEND", "memory")
    monkeypatch.setenv("AGENT_STORE_BACKEND", "memory")

    import app.config as config

    importlib.reload(config)

    assert config.settings.AGENT_RUNTIME == "langchain"
    assert config.settings.AGENT_CHECKPOINT_BACKEND == "memory"
    assert config.settings.AGENT_STORE_BACKEND == "memory"
