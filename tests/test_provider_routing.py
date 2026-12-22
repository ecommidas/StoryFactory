from storyfactory import providers, writer


def test_writer_uses_selected_provider(monkeypatch):
    calls = {}

    def fake_generate(provider_id, model, prompt, api_key, **kwargs):
        calls.update(provider=provider_id, model=model, key=api_key)
        return "generated"

    monkeypatch.setattr(providers, "generate", fake_generate)
    result = writer._generate(
        "prompt", "provider-key", model="sample-model",
        provider_id="groq",
    )
    assert result == "generated"
    assert calls == {
        "provider": "groq",
        "model": "sample-model",
        "key": "provider-key",
    }
