# Real-Time Lecture Companion — Engineering Handoff

## 1. Project Summary

Real-Time Lecture Companion is a full-stack study application that lets a user:

- Upload a lecture video or import a public direct video, YouTube embed, or Google Drive video.
- Optionally attach a PDF with lecture slides.
- Transcribe uploaded audio with Groq.
- Import captions from uploaded subtitle files or editable YouTube videos through Google OAuth.
- Map PDF slides to lecture timestamps manually or automatically.
- Ask transcript-grounded and PDF-grounded questions.
- Generate timestamped notes and quizzes.
- Record chunked live microphone transcription.
- Retry failed transcription work.
- View processing and retry metrics.
- Keep lectures isolated by authenticated user.

The current implementation is feature-complete as a local/demo application, but it is not yet production-hardened.

## 2. Verified Current State

- Git repository root: `real-time-lecture-companion`
- Current working tree: clean
- Backend tests: 63 passed
- Frontend production build: passed
- Primary current commit: `285aac4 Complete lecture companion and deployment setup`
- Database default: SQLite
- Production/container database: PostgreSQL
- Deployment template: Render Blueprint

## 3. Architecture

```text
Next.js 15 / React 19
        |
        | REST + WebSocket + bearer JWT
        v
FastAPI
        |
        +-- SQLAlchemy / SQLite or PostgreSQL
        +-- Files under storage/
        +-- FFmpeg audio extraction
        +-- Groq transcription and structured generation
        +-- PyMuPDF / pypdf PDF processing
        +-- Google OAuth / Drive / YouTube APIs
        +-- In-process FastAPI background tasks
        +-- Live WebSocket audio chunks
        +-- Retry jobs
```

### Frontend

Located in `frontend/`.

- `app/page.jsx`: authenticated dashboard and lecture library.
- `app/login/page.jsx`: registration and login.
- `app/upload/page.jsx`: file upload, direct/YouTube/Google Drive link import, and Google connection.
- `app/lectures/[id]/page.jsx`: lecture workspace.
- `app/demo/page.jsx`: demo page.
- `app/performance/page.jsx`: processing metrics and retry dashboard.
- `app/google/callback/page.jsx`: Google OAuth callback.
- `app/lib/api.js`: API URL and session-storage bearer-token handling.
- `app/components/`: shared header and pointer effects.
- `app/globals.css`: application styling.

The frontend uses session storage for JWTs. Tokens are 12-hour bearer tokens.

### Backend

Located in `backend/app/`.

Main modules:

- `main.py`: application setup, CORS, routers, health endpoint, and protected storage serving.
- `api/auth.py`: registration, login, JWT issuance and validation.
- `api/lectures.py`: upload/import, library, processing, Q&A, notes, quizzes, and slide mappings.
- `api/live.py`: authenticated WebSocket live transcription.
- `api/metrics.py`: processing metrics and retry/live-transcript summaries.
- `api/providers.py`: Google OAuth status/connect/complete.
- `workers/lecture_worker.py`: extraction, transcription, status and metrics.
- `workers/retry_worker.py`: retry queue listing, processing and backoff.
- `database/connection.py`: SQLAlchemy engine/session setup.
- `database/migrations.py`: additive migrations for legacy ownership and YouTube IDs.
- `services/`: media download, FFmpeg, transcription, RAG, notes, quizzes, slides, live audio and Google integration.

## 4. Data Model

The SQLAlchemy models are in `backend/app/models/`.

Key entities:

- `User`: email and Argon2 password hash.
- `Lecture`: title, owner, video/audio/PDF paths, YouTube ID, status, transcript text, transcript segments.
- `Transcript`: legacy/alternate timestamped transcript records.
- `SlideEvent`: lecture/slide number/start/end/confidence.
- `LectureArtifact`: JSON payload for saved notes or quizzes.
- `LiveTranscriptChunk`: persisted chunks from live microphone sessions.
- `RetryJob`: failed chunk retry state, backoff, base64 audio payload and error.
- `ProcessingMetric`: operation, status, duration and JSON metadata.
- `GoogleConnection`: encrypted provider refresh token.
- `GoogleOAuthState`: short-lived PKCE OAuth state.

Lecture status values currently include:

- `uploaded`
- `queued`
- `processing`
- `failed`

## 5. Implemented User Flows

### Authentication

- Email/password registration and login.
- Minimum password length: 12 characters.
- JWT validity: 12 hours.
- JWT secret must be at least 32 UTF-8 bytes.
- Every lecture route requires authentication.
- The first registered account claims existing unowned lectures.
- Subsequent accounts only see their owned lectures.

### Lecture Upload

- File upload supports MP4/MOV/M4V/WebM.
- Maximum video size: 500 MB.
- Optional PDF slides have a 50 MB limit.
- Upload creates a UUID storage directory and queues background processing.
- Processing extracts audio through FFmpeg and transcribes it through Groq.
- Failed processing can be retried.

### Link Import

- Direct public HTTPS MP4/WebM links are downloaded and validated.
- YouTube watch/share/embed links become embedded YouTube lectures.
- Google Drive share links require a connected Google account.
- Private/local-network URL targets are rejected.
- Redirect targets are revalidated.
- Slides remain optional.
- Uploaded SRT/VTT or connected Google-managed YouTube captions can provide a transcript.

### Lecture Workspace

- Shows video or YouTube embed.
- Polls processing status every two seconds.
- Shows transcript segments and active transcript/slide context.
- Allows manual slide mappings.
- Supports transcript/PDF text automatic slide detection.
- Supports visual frame-to-PDF slide detection for uploaded/direct video files.
- Allows timestamped transcript, PDF and slide-grounded Q&A.
- Generates and persists timestamped notes.
- Generates and persists quiz questions and answer explanations.
- Provides live chunked microphone transcription.
- Persists and reloads live transcript chunks.

### Live Transcription

- Browser uses `MediaRecorder`.
- It sends 5-second WebM/MP4 audio chunks over a WebSocket.
- Maximum chunk size: 8 MB.
- WebSocket authentication is the first JSON message.
- The server validates lecture ownership and Groq configuration.
- Transcription failures create retry jobs.

### Metrics

- Records lecture processing and live transcription operations.
- Reports totals, success/failure counts, average duration and operations.
- Filters processing metrics and retry jobs to the current user's lectures.
- Shows recent operation history.

## 6. API Surface

Authentication:

- `POST /auth/register`
- `POST /auth/login`
- `GET /auth/me`

Lectures:

- `GET /lectures`
- `POST /lectures/upload`
- `POST /lectures/upload-link`
- `POST /lectures/{lecture_id}/process`
- `GET /lectures/{lecture_id}`
- `GET /lectures/{lecture_id}/live-transcript`
- `POST /lectures/{lecture_id}/ask`
- `POST /lectures/{lecture_id}/notes`
- `GET /lectures/{lecture_id}/notes`
- `POST /lectures/{lecture_id}/quiz`
- `GET /lectures/{lecture_id}/quiz`
- `GET /lectures/{lecture_id}/slides`
- `POST /lectures/{lecture_id}/slides`
- `POST /lectures/{lecture_id}/slides/detect`
- `POST /lectures/{lecture_id}/slides/detect-visual`

WebSocket:

- `WS /live/transcription/{lecture_id}`

Retry:

- `GET /retry-jobs`
- `POST /retry-jobs/process`
- `POST /retry-jobs/{job_id}/retry`

Metrics:

- `GET /metrics`

Google:

- `GET /providers/google/status`
- `POST /providers/google/connect`
- `POST /providers/google/complete`

Other:

- `GET /health`
- `GET /storage/{asset_path}`
- Swagger: `http://localhost:8000/docs`

## 7. Configuration

Required for normal local authentication:

- `JWT_SECRET_KEY`: random value of at least 32 bytes.

Required for AI transcription/generation:

- `GROQ_API_KEY`
- `GROQ_CHAT_MODEL`, default: `openai/gpt-oss-120b`

Required for Docker:

- `POSTGRES_PASSWORD`
- `JWT_SECRET_KEY`

Optional Google integration:

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_OAUTH_REDIRECT_URI`
- `GOOGLE_TOKEN_ENCRYPTION_KEY`

Generate a Fernet encryption key with:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

The Google OAuth callback must remain `http://localhost:3000/google/callback` for local development, or match the deployed frontend callback. Enable Google Drive and YouTube APIs and configure test users if needed.

## 8. Local Commands

Backend:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

Tests:

```powershell
python -m pytest -q
cd frontend
npm run build
```

Docker:

```powershell
copy .env.example .env
# Set POSTGRES_PASSWORD and JWT_SECRET_KEY
docker compose up --build
```

## 9. Deployment State

- `render.yaml` contains a Render Blueprint for frontend, backend and PostgreSQL.
- The backend Dockerfile is in `backend/Dockerfile`.
- The frontend Dockerfile is in `frontend/Dockerfile`.
- `docker-compose.yml` uses PostgreSQL 16, FastAPI and Next.js.
- Render free services sleep and uploaded files on the backend are not durable.
- Free PostgreSQL is temporary.
- The repository has no `.env` commit; use `.env.example` and Render environment variables.

Do not expose secrets in:

- Frontend environment variables.
- Browser code.
- Git.
- Example logs or screenshots.

## 10. Test Coverage

The backend test suite covers:

- Auth, ownership and JWT behavior.
- Legacy database ownership migration.
- Direct upload validation and background queue behavior.
- YouTube, Google Drive and direct-link imports.
- Public-link SSRF protections.
- SRT/VTT parsing.
- Lecture processing success/failure.
- RAG question selection and answer formatting.
- PDF text and slide temporal context.
- Manual and visual slide mappings.
- Notes and quiz generation.
- Live WebSocket transcription.
- Retry queue behavior and permanent failure.
- Metrics.

Notable gaps in test coverage:

- No frontend automated test suite.
- No end-to-end browser test suite.
- Limited real external-provider testing.
- Limited real FFmpeg/Groq/Google integration smoke testing.
- No load test or WebSocket stress test.
- No database migration framework; migration logic is bespoke SQLAlchemy startup code.

## 11. Known Limitations and Risks

1. Background jobs run inside the FastAPI process. They do not survive restarts or scale across workers.
2. Uploaded media and PDF files use local disk storage. Container/storage replacement loses files.
3. The SQLite/PostgreSQL model has no formal migration framework.
4. The storage path endpoint prevents access outside owned lecture paths, but asset authorization depends on lecture database ownership.
5. The JWT is stored in `sessionStorage`, making it unavailable across tabs and cleared when the browser session ends.
6. The frontend has no refresh-token flow or explicit logout UI; logout behavior depends on clearing session state.
7. The live retry queue stores raw audio in a JSON/base64 database field.
8. Retry workers are only processed through API calls or tests, not an independent scheduler.
9. YouTube-only lectures may have no transcript unless captions are supplied or available through Google.
10. Visual slide detection can be expensive and requires the video/PDF files plus FFmpeg/PDF dependencies.
11. The metrics implementation has room to improve filtering and indexing for large datasets.
12. No file deletion endpoint exists.
13. No lecture rename/edit/delete/share/organization workflow exists.
14. No refresh of expired JWT handling beyond automatic 401 redirect.
15. No formal observability, tracing or structured log pipeline exists.
16. No CSRF protection is needed for the current bearer-only API, but cookie/session security would require reevaluation if auth changes.
17. There is no account recovery, email verification or role system.
18. Docker image/runtime smoke testing requires a Docker daemon.

## 12. Recommended Next Work

### Priority 1: Stabilize Deployment and Long-Running Processing

- Replace in-process background tasks with a real worker queue (Celery, RQ or a managed task queue).
- Add persistent object storage for videos, PDFs, audio and generated artifacts.
- Add a scheduler for due retry jobs.
- Add worker health, liveness and job observability.
- Perform Docker and production smoke tests.

### Priority 2: Add Core Product Features

- Lecture rename, delete and bulk operations.
- Lecture folders/tags/search.
- Share links or shared study groups.
- User-visible upload progress and resumable uploads.
- Export notes and quizzes to PDF, Markdown or LMS formats.
- Transcript search and richer timestamp navigation.
- Editable generated notes and quizzes.
- Regenerate or improve individual AI results.

### Priority 3: Security and Account Hardening

- Move to short-lived access tokens plus secure refresh-token cookies or equivalent.
- Add CSRF protection if switching to cookies.
- Add password reset and email verification.
- Add rate limiting and stronger abuse controls.
- Add account deletion and data export.
- Rotate and validate encryption/configuration secrets.
- Add audit logs for authentication and provider connections.

### Priority 4: Reliability

- Introduce Alembic migrations.
- Add scheduled cleanup for abandoned uploads and temporary files.
- Add storage quota limits and per-user limits.
- Add provider circuit breakers and retries.
- Add idempotency for uploads and processing.
- Make media serving and live WebSockets resilient to restarts.

### Priority 5: Quality and Developer Experience

- Add frontend unit/component tests.
- Add Playwright end-to-end tests.
- Add CI for backend tests, frontend build and Docker build.
- Add real integration smoke tests behind explicit secrets.
- Add linting and formatting for Python and JavaScript.
- Add OpenAPI documentation summaries/examples.
- Add structured backend logs and frontend error tracking.

## 13. Suggested First Task for the Next Model

Before adding new features, complete a deployment-readiness pass:

1. Introduce persistent media storage and remove assumptions that local `storage/` survives restarts.
2. Add a real background worker or scheduler for lecture processing and retry jobs.
3. Add Alembic migrations.
4. Add CI for `python -m pytest -q`, `npm run build`, and Docker builds.
5. Then run an end-to-end test against PostgreSQL and a real FFmpeg/Groq configuration.

If the goal is primarily a demo, the first reasonable task is simpler:

- Deploy the existing Render Blueprint.
- Configure `GROQ_API_KEY`.
- Configure `JWT_SECRET_KEY`.
- Create a test account.
- Upload a small MP4 and PDF.
- Verify transcription, slide matching, Q&A, notes, quiz and live transcription.
