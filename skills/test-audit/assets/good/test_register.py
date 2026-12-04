from src.auth.service import register
from unittest import mock


def test_T014_S1_created_201(client):
    resp = client.post("/users", json={"email": "a@b.c"})
    assert resp.status_code == 201
    assert "id" in resp.json()


def test_T014_S2_duplicate_409(client):
    client.post("/users", json={"email": "a@b.c"})
    with mock.patch("src.notify.mailer.send") as send:
        resp = client.post("/users", json={"email": "a@b.c"})
    assert resp.status_code == 409
    assert resp.json()["error"] == "email_taken"
    send.assert_not_called()
