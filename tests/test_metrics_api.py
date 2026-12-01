import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.connection import Base, get_db
from app.main import app
from app.models.lecture import Lecture
from app.models.processing_metric import ProcessingMetric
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
    user = User(email="metrics@example.com", password_hash="test-hash")
    db.add(user)
    db.flush()
    db.add(Lecture(id=1, title="Metrics lecture", owner_id=user.id))
    db.add_all(
        [
            ProcessingMetric(
                operation="live_transcription",
                status="completed",
                duration_ms=120,
                metadata_json={"lecture_id": 1},
            ),
            ProcessingMetric(
                operation="live_transcription",
                status="failed",
                duration_ms=80,
                metadata_json={"lecture_id": 1},
            ),
        ]
    )
    db.commit()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    token = _issue_token(user).access_token
    with TestClient(
        app,
        headers={"Authorization": f"Bearer {token}"},
    ) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_metrics_returns_processing_totals(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    body = response.json()
    assert body["total_operations"] == 2
    assert body["successful_operations"] == 1
    assert body["failed_operations"] == 1
    assert body["average_duration_ms"] == 100
    assert body["operations"][0]["operation"] == "live_transcription"
