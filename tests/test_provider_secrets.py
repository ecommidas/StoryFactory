import json

import pytest

from storyfactory import providers


def test_provider_keys_use_keyring_and_remove_legacy_file(tmp_path, monkeypatch):
    values = {}
    legacy = tmp_path / "provider_keys.json"
    legacy.write_text(json.dumps({"groq": "old-groq-key", "gemini": "old-gemini-key"}), encoding="utf-8")
    monkeypatch.setattr(providers, "KEYS_PATH", legacy)
    monkeypatch.setattr(providers, "set_secret", lambda name, value: values.__setitem__(name, value))
    monkeypatch.setattr(providers, "get_secret", lambda name: values.get(name))

    loaded = providers.load_keys()
    assert loaded["groq"] == "old-groq-key"
    assert loaded["gemini"] == "old-gemini-key"

    providers.save_keys({"groq": "new-groq-key", "openai": "openai-key"})
    assert values["provider:groq"] == "new-groq-key"
    assert values["provider:openai"] == "openai-key"
    assert not legacy.exists()


def test_failed_provider_migration_keeps_legacy_file(tmp_path, monkeypatch):
    legacy = tmp_path / "provider_keys.json"
    legacy.write_text(json.dumps({"groq": "legacy"}), encoding="utf-8")
    monkeypatch.setattr(providers, "KEYS_PATH", legacy)

    def fail(name, value):
        raise RuntimeError("credential store unavailable")

    monkeypatch.setattr(providers, "set_secret", fail)
    with pytest.raises(RuntimeError):
        providers.save_keys({"groq": "new-key"})
    assert legacy.exists()
    assert json.loads(legacy.read_text(encoding="utf-8"))["groq"] == "legacy"


def test_protected_provider_key_takes_precedence(tmp_path, monkeypatch):
    legacy = tmp_path / "provider_keys.json"
    legacy.write_text(json.dumps({"groq": "legacy"}), encoding="utf-8")
    monkeypatch.setattr(providers, "KEYS_PATH", legacy)
    monkeypatch.setattr(providers, "get_secret", lambda name: "protected" if name == "provider:groq" else None)

    assert providers.load_keys()["groq"] == "protected"
