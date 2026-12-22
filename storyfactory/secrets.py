"""OS-backed credential storage. API keys are never written to a plaintext settings file."""
from __future__ import annotations

SERVICE_NAME = "StoryFactory"


def get_secret(name: str) -> str | None:
    try:
        import keyring
        return keyring.get_password(SERVICE_NAME, name)
    except Exception:
        return None


def set_secret(name: str, value: str) -> None:
    try:
        import keyring
        keyring.set_password(SERVICE_NAME, name, value)
    except Exception as exc:
        raise RuntimeError(
            "Không thể lưu API key vào Windows Credential Manager. "
            "Hãy cập nhật keyring hoặc đặt biến môi trường tương ứng."
        ) from exc


def delete_secret(name: str) -> None:
    try:
        import keyring
        keyring.delete_password(SERVICE_NAME, name)
    except Exception:
        # A missing credential is already the desired state.
        return
