from storyfactory import secrets


class FakeKeyring:
    def __init__(self):
        self.values = {}

    def get_password(self, service, name):
        return self.values.get((service, name))

    def set_password(self, service, name, value):
        self.values[(service, name)] = value

    def delete_password(self, service, name):
        self.values.pop((service, name), None)


def test_secret_storage_uses_os_keyring(monkeypatch):
    fake = FakeKeyring()
    import sys
    monkeypatch.setitem(sys.modules, "keyring", fake)
    secrets.set_secret("gemini", "test-secret")
    assert secrets.get_secret("gemini") == "test-secret"
    secrets.delete_secret("gemini")
    assert secrets.get_secret("gemini") is None
