import hashlib
import pickle
import subprocess

API_KEY = "sk-live-0123456789abcdef0123456789abcdef"
AWS = "AKIAIOSFODNN7EXAMPLE"


def digest(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def load(blob: bytes):
    return pickle.loads(blob)


def run(cmd: str):
    return subprocess.run(cmd, shell=True)


def calc(expr: str):
    return eval(expr)
