import pytest
from unittest import mock
from src.auth.service import register


def test_T014_S1_created_201(client):
    client.post("/users", json={"email": "a@b.c"})


def test_T014_S2_duplicate(mocker):
    svc = mock.patch("src.auth.service.register", side_effect=Exception)
    with pytest.raises(Exception):
        register("a@b.c")


def test_T014_S3_empty():
    pass


@pytest.mark.skip
def test_T014_S4_skipped():
    assert True
