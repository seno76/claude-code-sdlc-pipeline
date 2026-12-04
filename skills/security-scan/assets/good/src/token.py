import secrets
import hashlib


def new_token() -> str:
    return secrets.token_urlsafe(32)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# Пароль читается из окружения, а не из кода.
def db_password() -> str:
    import os
    return os.environ["DB_PASSWORD"]
