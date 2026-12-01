import hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from cryptography.fernet import Fernet

from app.database.connection import Base, get_db
from app.main import app
from app.models.lecture import Lecture
from app.models.google_connection import GoogleConnection
from app.models.google_oauth_state import GoogleOAuthState
from app.api.lectures import _lecture_transcript_segments
from app.models.user import User
from app.api.auth import _issue_token


@pytest.fixture
def client(monkeypatch, tmp_path):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    monkeypatch.setattr(
        "app.api.auth.settings.jwt_secret_key",
        "test-secret-for-authentication-tests-32",
    )
    user = User(email="upload@example.com", password_hash="test-hash")
    db.add(user)
    db.commit()
    db.refresh(user)

    def override_get_db():
        yield db

    monkeypatch.setattr("app.api.lectures.STORAGE", tmp_path)
    monkeypatch.setattr("app.api.lectures.process_lecture", lambda lecture_id: None)
    app.dependency_overrides[get_db] = override_get_db
    token = _issue_token(user).access_token
    with TestClient(
        app,
        headers={"Authorization": f"Bearer {token}"},
    ) as test_client:
        test_client.app.state.test_db = db
        yield test_client
    del test_client.app.state.test_db
    app.dependency_overrides.clear()
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_upload_rejects_missing_title(client):
    response = client.post(
        "/lectures/upload",
        data={"title": "   "},
        files={
            "video": ("lecture.mp4", b"video", "video/mp4"),
            "slides": ("slides.pdf", b"pdf", "application/pdf"),
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "The lecture title is required"


def test_upload_rejects_wrong_file_extensions(client):
    response = client.post(
        "/lectures/upload",
        data={"title": "Lecture"},
        files={
            "video": ("lecture.txt", b"video", "text/plain"),
            "slides": ("slides.txt", b"pdf", "text/plain"),
        },
    )

    assert response.status_code == 422
    assert "lecture video" in response.json()["detail"].lower()


def test_upload_queues_trimmed_title_for_background_processing(client):
    response = client.post(
        "/lectures/upload",
        data={"title": "  Uploaded Lecture  "},
        files={
            "video": ("lecture.mp4", b"video", "video/mp4"),
            "slides": ("slides.pdf", b"%PDF-1.4", "application/pdf"),
        },
    )

    assert response.status_code == 202
    assert response.json()["title"] == "Uploaded Lecture"
    assert response.json()["status"] == "queued"
    assert response.json()["transcript"] is None


def test_upload_does_not_require_pdf_slides(client):
    response = client.post(
        "/lectures/upload",
        data={"title": "Lecture without slides"},
        files={"video": ("lecture.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 202
    lecture = client.app.state.test_db.get(Lecture, response.json()["id"])
    assert lecture.slides_path is None


def test_link_upload_queues_a_public_direct_video(client, monkeypatch):
    def fake_download(source_url, destination_directory):
        assert source_url == "https://media.example/lecture.mp4"
        destination_directory.mkdir(parents=True, exist_ok=True)
        video_path = destination_directory / "lecture.mp4"
        video_path.write_bytes(b"\x00\x00\x00\x18ftypisom")
        return video_path

    monkeypatch.setattr(
        "app.api.lectures.download_public_video",
        fake_download,
    )
    response = client.post(
        "/lectures/upload-link",
        data={
            "title": "Linked Lecture",
            "source_url": "https://media.example/lecture.mp4",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    lecture = client.app.state.test_db.get(Lecture, response.json()["id"])
    assert lecture.video_path.endswith("lecture.mp4")
    assert lecture.youtube_video_id is None
    assert lecture.slides_path is None


def test_youtube_link_does_not_require_subtitles_or_slides(client):
    response = client.post(
        "/lectures/upload-link",
        data={
            "title": "YouTube Lecture",
            "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "uploaded"
    assert response.json()["youtube_video_id"] == "dQw4w9WgXcQ"
    assert response.json()["transcript"] is None
    lecture = client.app.state.test_db.get(Lecture, response.json()["id"])
    assert lecture.slides_path is None


def test_youtube_link_imports_captions_from_connected_google_account(
    client,
    monkeypatch,
):
    user = client.app.state.test_db.query(User).first()
    client.app.state.test_db.add(
        GoogleConnection(
            user_id=user.id,
            refresh_token_encrypted="encrypted-refresh-token",
        )
    )
    client.app.state.test_db.commit()

    async def fake_access_token(db, user_id):
        assert user_id == user.id
        return "google-access-token"

    async def fake_captions(video_id, access_token):
        assert video_id == "dQw4w9WgXcQ"
        assert access_token == "google-access-token"
        return [{"start": 0.0, "end": 2.0, "text": "Managed video caption."}]

    monkeypatch.setattr("app.api.lectures.get_google_access_token", fake_access_token)
    monkeypatch.setattr("app.api.lectures.get_youtube_captions", fake_captions)
    response = client.post(
        "/lectures/upload-link",
        data={
            "title": "Managed YouTube Lecture",
            "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        },
    )

    assert response.status_code == 202
    assert response.json()["transcript"] == "Managed video caption."
    assert response.json()["segments"] == [
        {"start": 0.0, "end": 2.0, "text": "Managed video caption."}
    ]


def test_drive_link_requires_google_connection(client):
    response = client.post(
        "/lectures/upload-link",
        data={
            "title": "Drive Lecture",
            "source_url": "https://drive.google.com/file/d/abcdefghijk12345/view",
        },
    )

    assert response.status_code == 409
    assert "Connect a Google account" in response.json()["detail"]


def test_drive_link_uses_connected_google_account(client, monkeypatch, tmp_path):
    user = client.app.state.test_db.query(User).first()
    client.app.state.test_db.add(
        GoogleConnection(
            user_id=user.id,
            refresh_token_encrypted="encrypted-refresh-token",
        )
    )
    client.app.state.test_db.commit()

    async def fake_access_token(db, user_id):
        assert user_id == user.id
        return "google-access-token"

    async def fake_download(file_id, access_token, destination, resource_key):
        assert file_id == "abcdefghijk12345"
        assert access_token == "google-access-token"
        assert resource_key is None
        destination.mkdir(parents=True, exist_ok=True)
        path = destination / "drive-video.mp4"
        path.write_bytes(b"\x00\x00\x00\x18ftypisom")
        return path

    monkeypatch.setattr("app.api.lectures.get_google_access_token", fake_access_token)
    monkeypatch.setattr("app.api.lectures.download_drive_video", fake_download)
    response = client.post(
        "/lectures/upload-link",
        data={
            "title": "Drive Lecture",
            "source_url": "https://drive.google.com/file/d/abcdefghijk12345/view",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    lecture = client.app.state.test_db.get(Lecture, response.json()["id"])
    assert lecture.video_path.endswith("drive-video.mp4")


def test_google_connect_creates_a_short_lived_pkce_state(client, monkeypatch):
    monkeypatch.setattr("app.services.google_integration.settings.google_client_id", "client-id")
    monkeypatch.setattr(
        "app.services.google_integration.settings.google_client_secret",
        "client-secret",
    )
    monkeypatch.setattr(
        "app.services.google_integration.settings.google_token_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    response = client.post("/providers/google/connect")

    assert response.status_code == 200
    params = parse_qs(urlsplit(response.json()["authorization_url"]).query)
    state = params["state"][0]
    saved_state = (
        client.app.state.test_db.query(GoogleOAuthState)
        .filter_by(state_hash=hashlib.sha256(state.encode()).hexdigest())
        .one()
    )
    assert params["code_challenge_method"] == ["S256"]
    assert "https://www.googleapis.com/auth/drive.readonly" in params["scope"][0]
    assert "https://www.googleapis.com/auth/youtube.force-ssl" in params["scope"][0]
    assert saved_state.expires_at > datetime.now(timezone.utc).replace(tzinfo=None)
    assert state not in saved_state.state_hash


def test_google_oauth_state_cannot_be_completed_by_another_user(client):
    state = "opaque-oauth-state"
    first_user = client.app.state.test_db.query(User).first()
    second_user = User(email="other@example.com", password_hash="test-hash")
    client.app.state.test_db.add(second_user)
    client.app.state.test_db.commit()
    client.app.state.test_db.refresh(second_user)
    client.app.state.test_db.add(
        GoogleOAuthState(
            state_hash=hashlib.sha256(state.encode()).hexdigest(),
            code_verifier="verifier",
            user_id=first_user.id,
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
            + timedelta(minutes=5),
        )
    )
    client.app.state.test_db.commit()
    other_token = _issue_token(second_user).access_token

    response = client.post(
        "/providers/google/complete",
        json={"code": "authorization-code", "state": state},
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 400
    assert "did not match this account" in response.json()["detail"]


def test_google_oauth_completion_encrypts_the_refresh_token(client, monkeypatch):
    user = client.app.state.test_db.query(User).first()
    state = "single-use-state"
    verifier = "pkce-verifier"
    client.app.state.test_db.add(
        GoogleOAuthState(
            state_hash=hashlib.sha256(state.encode()).hexdigest(),
            code_verifier=verifier,
            user_id=user.id,
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
            + timedelta(minutes=5),
        )
    )
    client.app.state.test_db.commit()
    encryption_key = Fernet.generate_key()
    monkeypatch.setattr("app.services.google_integration.settings.google_client_id", "client-id")
    monkeypatch.setattr(
        "app.services.google_integration.settings.google_client_secret",
        "client-secret",
    )
    monkeypatch.setattr(
        "app.services.google_integration.settings.google_token_encryption_key",
        encryption_key.decode("ascii"),
    )

    class FakeResponse:
        status_code = 200

        @staticmethod
        def json():
            return {
                "refresh_token": "private-refresh-token",
                "scope": (
                    "https://www.googleapis.com/auth/drive.readonly "
                    "https://www.googleapis.com/auth/youtube.force-ssl"
                ),
            }

    class FakeAsyncClient:
        def __init__(self, timeout):
            assert timeout == 20

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return None

        async def post(self, url, data):
            assert data["code"] == "authorization-code"
            assert data["code_verifier"] == verifier
            return FakeResponse()

    monkeypatch.setattr(
        "app.services.google_integration.httpx.AsyncClient",
        FakeAsyncClient,
    )
    response = client.post(
        "/providers/google/complete",
        json={"code": "authorization-code", "state": state},
    )

    assert response.status_code == 200
    connection = client.app.state.test_db.query(GoogleConnection).one()
    encrypted_token = connection.refresh_token_encrypted.encode("ascii")
    assert encrypted_token != b"private-refresh-token"
    assert Fernet(encryption_key).decrypt(encrypted_token) == b"private-refresh-token"


def test_youtube_link_imports_captions_and_stores_video_id(client):
    captions = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:02.500\n"
        "Welcome to the lecture.\n"
    )
    response = client.post(
        "/lectures/upload-link",
        data={
            "title": "YouTube Lecture",
            "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        },
        files={
            "slides": ("slides.pdf", b"%PDF-1.4", "application/pdf"),
            "captions": ("lecture.vtt", captions.encode(), "text/vtt"),
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "uploaded"
    assert response.json()["youtube_video_id"] == "dQw4w9WgXcQ"
    assert response.json()["segments"] == [
        {"start": 1.0, "end": 2.5, "text": "Welcome to the lecture."}
    ]
    detail = client.get(f"/lectures/{response.json()['id']}")
    assert detail.json()["youtube_video_id"] == "dQw4w9WgXcQ"
    lecture = client.app.state.test_db.get(Lecture, response.json()["id"])
    assert lecture.video_path is None
    assert lecture.transcript_text == "Welcome to the lecture."


def test_link_upload_rejects_private_video_addresses(client):
    response = client.post(
        "/lectures/upload-link",
        data={
            "title": "Private Link",
            "source_url": "https://127.0.0.1/lecture.mp4",
        },
        files={"slides": ("slides.pdf", b"%PDF-1.4", "application/pdf")},
    )

    assert response.status_code == 422
    assert "public address" in response.json()["detail"]


def test_library_lists_queued_lectures(client):
    uploaded = client.post(
        "/lectures/upload",
        data={"title": "Library Lecture"},
        files={
            "video": ("lecture.mp4", b"video", "video/mp4"),
            "slides": ("slides.pdf", b"%PDF-1.4", "application/pdf"),
        },
    )
    assert uploaded.status_code == 202

    response = client.get("/lectures")

    assert response.status_code == 200
    lectures = response.json()
    assert len(lectures) == 1
    assert lectures[0]["title"] == "Library Lecture"
    assert lectures[0]["status"] == "queued"


def test_failed_lecture_processing_can_be_retried(client):
    db = client.app.state.test_db
    lecture = Lecture(
        title="Failed Lecture",
        status="failed",
        owner_id=1,
        video_path="failed.mp4",
        slides_path="slides.pdf",
    )
    db.add(lecture)
    db.commit()
    db.refresh(lecture)

    response = client.post(f"/lectures/{lecture.id}/process")

    assert response.status_code == 202
    assert response.json() == {"id": lecture.id, "status": "queued"}


def test_non_failed_lecture_processing_cannot_be_retried(client):
    db = client.app.state.test_db
    lecture = Lecture(title="Ready Lecture", status="uploaded", owner_id=1)
    db.add(lecture)
    db.commit()
    db.refresh(lecture)

    response = client.post(f"/lectures/{lecture.id}/process")

    assert response.status_code == 409


def test_processing_failure_message_is_not_used_as_transcript():
    lecture = Lecture(
        title="Failed Lecture",
        transcript_text="Automatic transcription failed. Check the key and retry.",
        transcript_segments=[],
    )

    assert _lecture_transcript_segments(lecture) == []
