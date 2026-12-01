import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.connection import Base, get_db
from app.main import app
from app.models.lecture import Lecture
from app.models.user import User
from app.api.auth import _issue_token


@pytest.fixture
def client(monkeypatch):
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
    user = User(email="test@example.com", password_hash="test-hash")
    db.add(user)
    db.flush()
    db.add(
        Lecture(
            id=1,
            owner_id=user.id,
            title="Test lecture",
            transcript_text="A functional dependency links attributes.",
            transcript_segments=[
                {
                    "start": 10.0,
                    "end": 14.0,
                    "text": "A functional dependency links attributes.",
                }
            ],
        )
    )
    db.commit()

    def override_get_db():
        yield db

    def fake_answer_question(segments, question, slide_text="", pdf_pages=None):
        assert question == "What is a functional dependency?"
        assert pdf_pages == []
        return {
            "answer": "It links attributes.",
            "sources": [segments[0]],
        }

    monkeypatch.setattr("app.api.lectures.answer_question", fake_answer_question)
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


def test_lecture_question_returns_answer_and_sources(client):
    response = client.post(
        "/lectures/1/ask",
        json={"question": "What is a functional dependency?"},
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "It links attributes."
    assert response.json()["sources"][0]["start"] == 10.0


def test_lecture_question_rejects_missing_lecture(client):
    response = client.post(
        "/lectures/999/ask",
        json={"question": "What is a functional dependency?"},
    )

    assert response.status_code == 404


def test_visual_slide_detection_saves_detected_events(client, monkeypatch, tmp_path):
    db = client.app.state.test_db
    video_path = tmp_path / "lecture.mp4"
    slides_path = tmp_path / "slides.pdf"
    video_path.write_bytes(b"video")
    slides_path.write_bytes(b"pdf")
    lecture = db.query(Lecture).filter(Lecture.id == 1).one()
    lecture.video_path = str(video_path)
    lecture.slides_path = str(slides_path)
    db.commit()
    monkeypatch.setattr(
        "app.api.lectures.detect_visual_slide_events",
        lambda video, pdf: [
            {
                "slide_number": 1,
                "start_time": 0.0,
                "end_time": 12.0,
                "confidence": 0.95,
            }
        ],
    )

    response = client.post("/lectures/1/slides/detect-visual")

    assert response.status_code == 200
    assert response.json()[0]["slide_number"] == 1
    assert response.json()[0]["confidence"] == 0.95


def test_temporal_segments_prioritize_window_around_video_timestamp():
    from app.api.lectures import _lecture_temporal_segments

    segments = [
        {"start": 0.0, "end": 10.0, "text": "Earlier topic"},
        {"start": 90.0, "end": 100.0, "text": "Current topic"},
        {"start": 300.0, "end": 310.0, "text": "Later topic"},
    ]

    temporal = _lecture_temporal_segments(segments, timestamp=95.0)

    assert temporal[0]["text"] == "Current topic"
    assert all(segment["text"] != "Later topic" for segment in temporal)


def test_slide_events_replace_and_reject_overlaps(client):
    response = client.post(
        "/lectures/1/slides",
        json=[
            {"slide_number": 1, "start_time": 0, "end_time": 10},
            {"slide_number": 2, "start_time": 10, "end_time": 20},
        ],
    )

    assert response.status_code == 200
    assert [item["slide_number"] for item in response.json()] == [1, 2]

    response = client.post(
        "/lectures/1/slides",
        json=[
            {"slide_number": 1, "start_time": 0, "end_time": 15},
            {"slide_number": 2, "start_time": 10, "end_time": 20},
        ],
    )
    assert response.status_code == 422
    assert "overlap" in response.json()["detail"].lower()


def test_lecture_question_uses_slide_at_current_timestamp(client, monkeypatch):
    slide_source = {
        "slide_number": 2,
        "start_time": 10.0,
        "text": "Functional dependency: A determines B.",
    }

    def fake_answer_question(segments, question, slide_text="", pdf_pages=None):
        assert slide_text == slide_source["text"]
        return {
            "answer": "A determines B.",
            "sources": [segments[0]],
        }

    monkeypatch.setattr("app.api.lectures.answer_question", fake_answer_question)
    monkeypatch.setattr(
        "app.api.lectures._lecture_slide_context",
        lambda lecture, db, timestamp, pdf_pages: slide_source,
    )

    response = client.post(
        "/lectures/1/ask",
        json={
            "question": "What is shown on the slide?",
            "timestamp": 12.0,
        },
    )

    assert response.status_code == 200
    assert response.json()["slide_source"]["slide_number"] == 2


def test_lecture_question_uses_extracted_pdf_text(client, monkeypatch):
    pdf_pages = [
        {
            "page_number": 1,
            "text": "The second paragraph explains functional dependencies.",
        }
    ]

    def fake_answer_question(segments, question, slide_text="", pdf_pages=None):
        assert segments == []
        assert pdf_pages == [
            {
                "page_number": 1,
                "text": "The second paragraph explains functional dependencies.",
            }
        ]
        return {
            "answer": "It explains functional dependencies.",
            "sources": [],
            "pdf_sources": pdf_pages,
        }

    monkeypatch.setattr("app.api.lectures._lecture_transcript_segments", lambda lecture: [])
    monkeypatch.setattr("app.api.lectures._lecture_pdf_pages", lambda lecture: pdf_pages)
    monkeypatch.setattr("app.api.lectures.answer_question", fake_answer_question)

    response = client.post(
        "/lectures/1/ask",
        json={"question": "What does the second paragraph explain?"},
    )

    assert response.status_code == 200
    assert response.json()["pdf_sources"][0]["page_number"] == 1


def test_lecture_notes_returns_timestamped_notes(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.lectures.generate_notes",
        lambda segments: [
            {"start": segments[0]["start"], "end": segments[0]["end"], "text": "Key point"}
        ],
    )

    response = client.post("/lectures/1/notes")

    assert response.status_code == 200
    assert response.json()["notes"][0]["start"] == 10.0
    assert response.json()["notes"][0]["text"] == "Key point"
    saved_response = client.get("/lectures/1/notes")
    assert saved_response.status_code == 200
    assert saved_response.json()["notes"] == response.json()["notes"]


def test_lecture_quiz_returns_questions(client, monkeypatch):
    question = {
        "question": "What does a dependency link?",
        "options": ["Attributes", "Tables", "Indexes", "Rows"],
        "answer_index": 0,
        "explanation": "It links attributes.",
        "start": 10.0,
        "end": 14.0,
    }
    monkeypatch.setattr(
        "app.api.lectures.generate_quiz",
        lambda segments: [question],
    )

    response = client.post("/lectures/1/quiz")

    assert response.status_code == 200
    assert response.json()["questions"] == [question]
    saved_response = client.get("/lectures/1/quiz")
    assert saved_response.status_code == 200
    assert saved_response.json()["questions"] == [question]


def test_live_transcription_websocket_returns_chunk_transcript(client, monkeypatch):
    monkeypatch.setattr("app.api.live.settings.groq_api_key", "test-key")
    monkeypatch.setattr(
        "app.api.live.transcribe_live_chunk",
        lambda audio_bytes, mime_type: "Recognized words",
    )

    with client.websocket_connect("/live/transcription/1") as websocket:
        websocket.send_json(
            {
                "type": "authenticate",
                "token": client.headers["authorization"].split()[1],
            }
        )
        started = websocket.receive_json()
        assert started["type"] == "session_started"
        websocket.send_json(
            {
                "type": "audio_chunk",
                "start_time": 0.0,
                "end_time": 5.0,
                "mime_type": "audio/webm;codecs=opus",
            }
        )
        websocket.send_bytes(b"test audio")

        result = websocket.receive_json()
        assert result == {
            "type": "transcript",
            "start_time": 0.0,
            "end_time": 5.0,
            "text": "Recognized words",
            "session_id": started["session_id"],
            "id": 1,
        }

        websocket.send_json({"type": "stop"})
        assert websocket.receive_json() == {"type": "stopped"}

    saved_response = client.get("/lectures/1/live-transcript")
    assert saved_response.status_code == 200
    assert saved_response.json()[0]["text"] == "Recognized words"
