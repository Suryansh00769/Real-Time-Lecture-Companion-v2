import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.websockets import WebSocketDisconnect

from app.database.connection import Base, get_db
from app.database.migrations import (
    migrate_lecture_ownership,
    migrate_lecture_youtube_video_id,
)
from app.main import app
from app.models.lecture import Lecture


@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = testing_session()
    db.add(Lecture(id=1, title="Legacy lecture"))
    db.commit()
    monkeypatch.setattr(
        "app.api.auth.settings.jwt_secret_key",
        "test-secret-for-authentication-tests-32",
    )

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.app.state.test_db = db
        yield test_client
    del test_client.app.state.test_db
    app.dependency_overrides.clear()
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def register(client, email):
    return client.post(
        "/auth/register",
        json={"email": email, "password": "correct horse battery"},
    )


def test_registration_login_and_legacy_lecture_ownership(
    client,
    monkeypatch,
    tmp_path,
):
    first = register(client, "First@example.com")
    assert first.status_code == 201
    first_token = first.json()["access_token"]

    profile = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {first_token}"},
    )
    assert profile.status_code == 200
    assert profile.json()["email"] == "first@example.com"

    lectures = client.get(
        "/lectures",
        headers={"Authorization": f"Bearer {first_token}"},
    )
    assert [lecture["id"] for lecture in lectures.json()] == [1]

    second = register(client, "second@example.com")
    assert second.status_code == 201
    second_token = second.json()["access_token"]

    second_library = client.get(
        "/lectures",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert second_library.status_code == 200
    assert second_library.json() == []

    foreign_lecture = client.get(
        "/lectures/1",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert foreign_lecture.status_code == 404

    asset = tmp_path / "lecture.mp4"
    asset.write_bytes(b"private media")
    db = client.app.state.test_db
    lecture = db.query(Lecture).filter(Lecture.id == 1).one()
    lecture.video_path = str(asset)
    db.commit()
    monkeypatch.setattr("app.main.STORAGE_DIR", tmp_path)

    owned_media = client.get(
        "/storage/lecture.mp4",
        headers={"Authorization": f"Bearer {first_token}"},
    )
    assert owned_media.status_code == 200
    assert owned_media.content == b"private media"

    foreign_media = client.get(
        "/storage/lecture.mp4",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert foreign_media.status_code == 404
    assert client.get("/storage/lecture.mp4").status_code == 401

    with pytest.raises(WebSocketDisconnect) as disconnect:
        with client.websocket_connect("/live/transcription/1") as websocket:
            websocket.send_json(
                {"type": "authenticate", "token": second_token}
            )
            assert websocket.receive_json()["type"] == "error"
            websocket.receive_json()
    assert disconnect.value.code == 4404


def test_duplicate_registration_and_invalid_credentials_are_rejected(client):
    assert register(client, "user@example.com").status_code == 201
    duplicate = register(client, "USER@example.com")
    assert duplicate.status_code == 409

    invalid_login = client.post(
        "/auth/login",
        json={"email": "user@example.com", "password": "wrong password"},
    )
    assert invalid_login.status_code == 401


def test_registration_requires_a_strong_jwt_secret(client, monkeypatch):
    monkeypatch.setattr("app.api.auth.settings.jwt_secret_key", "too-short")

    response = register(client, "user@example.com")

    assert response.status_code == 503


def test_legacy_database_migration_adds_lecture_owner_column():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE lectures (id INTEGER PRIMARY KEY, title VARCHAR(200))"
        )

    migrate_lecture_ownership(engine)
    migrate_lecture_youtube_video_id(engine)

    inspector = inspect(engine)
    columns = {
        column["name"] for column in inspector.get_columns("lectures")
    }
    assert "owner_id" in columns
    assert "youtube_video_id" in columns
    assert any(
        index["name"] == "ix_lectures_owner_id"
        for index in inspector.get_indexes("lectures")
    )
    engine.dispose()
