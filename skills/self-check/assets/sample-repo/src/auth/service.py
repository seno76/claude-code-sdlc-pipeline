import os  # noqa: F401  # os нужен для monkeypatch в тестах, см. ADR-004


def register(email: str) -> dict:
    return {"id": 1, "email": email}
