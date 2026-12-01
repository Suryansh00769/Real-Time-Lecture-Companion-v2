# Real-Time Lecture Companion

An AI-powered lecture companion that synchronizes lecture transcripts with slide content to help students understand and revise lectures.

## Overview
The planned system combines audio transcription, timestamp-based slide synchronization, grounded lecture Q&A, timestamped notes, quizzes, real-time transcription, failure recovery, and processing metrics.

## Architecture
```text
Lecture Video + Slides
          |
          v
      Next.js UI
          |
          v
       FastAPI
       /     \
      v       v
   FFmpeg   Slides
      |       |
      v       v
   Audio   Slide Images
      |       |
      v       v
 Speech-to-Text
      |       |
      +---+---+
          |
          v
   Timestamped Timeline
          |
          v
      PostgreSQL
          |
     +----+----+
     |    |    |
     v    v    v
    Q&A Notes Quiz
     \    |    /
          v
         LLM
```

## Tech Stack
- Frontend: Next.js, React, JavaScript
- Backend: FastAPI, Python
- Database: PostgreSQL
- Media Processing: FFmpeg
- Real-Time: WebSockets, MediaRecorder API
- AI: Speech-to-Text, LLM, embeddings/vision
- Deployment: Docker

## Planned Features
- Lecture video and slide upload
- Link-based import for public HTTPS MP4/WebM videos, YouTube embeds, and Google Drive videos (slides are optional)
- FFmpeg audio extraction and chunking
- Timestamped speech transcription
- Slide/frame matching
- Lecture-grounded Q&A
- Timestamped notes
- Automatic quizzes
- Real-time microphone transcription
- Failed-chunk retry mechanism
- Processing latency metrics

## Repository Status
This is the initial project foundation. Features will be implemented incrementally.

| Component | Status |
|---|---|
| Project structure | Ready |
| Frontend foundation | Ready |
| FastAPI foundation | Ready |
| Database schema | Ready |
| Upload API | Ready |
| Link-based lecture import | Ready (direct MP4/WebM, YouTube embeds, and Google Drive video files; slides are optional) |
| Google account integration | Ready (Drive video access and captions for YouTube videos the account can edit; requires Google OAuth configuration) |
| Background upload processing and retry | Ready (processing status is shown in the workspace) |
| User accounts and lecture access control | Ready (email/password; requires `JWT_SECRET_KEY`) |
| AI transcription | Ready (requires `GROQ_API_KEY`) |
| Slide matching | Ready (manual, transcript/PDF text, and visual frame matching) |
| Transcript-grounded Q&A | Ready (requires `GROQ_API_KEY`) |
| Slide-grounded temporal Q&A | Ready (requires manually timed slide events and `GROQ_API_KEY`) |
| Timestamped notes | Ready (requires `GROQ_API_KEY`) |
| Transcript-grounded quiz generation | Ready (requires `GROQ_API_KEY`) |
| Chunked live microphone transcription | Ready (requires `GROQ_API_KEY`) |
| Persistence for notes, quizzes, and live transcripts | Ready |
| Retry worker | Ready |
| Metrics | Ready |
| Docker Compose configuration | Validated; image/runtime verification requires an available Docker daemon |

## Local Setup

### Requirements
- Node.js 20+
- Python 3.11+
- PostgreSQL 15+
- FFmpeg

### Backend
```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

For local development, create `backend/.env` and set `GROQ_API_KEY` and a
random `JWT_SECRET_KEY` of at least 32 bytes. SQLite is used by default.
To enable Google Drive imports and managed-video captions, also set
`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`,
`GOOGLE_OAUTH_REDIRECT_URI=http://localhost:3000/google/callback`, and
`GOOGLE_TOKEN_ENCRYPTION_KEY`. Register the redirect URI in the Google Cloud
OAuth client and enable the Google Drive API and YouTube Data API. Create a
Fernet key with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
Google's OAuth consent screen may need your account added as a test user.

Backend: `http://localhost:8000`

Swagger docs: `http://localhost:8000/docs`

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:3000`

### Docker
Copy `.env.example` to `.env` and set `JWT_SECRET_KEY` and `POSTGRES_PASSWORD`.
Use a URL-safe password (letters, numbers, `_` and `-`) so it can be used in the
PostgreSQL connection URL. Do not reuse the development password in production.

```bash
docker compose up --build
```

The stack starts PostgreSQL, FastAPI, and Next.js:
- Frontend: `http://localhost:3000`
- Backend: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`

Set `GROQ_API_KEY` in `.env` before starting for transcription and AI features.
Google account integration is optional; configure the Google OAuth variables
above to enable Drive imports and captions for videos you manage.

### Free Render demo

The root `render.yaml` defines a free Render Blueprint for the frontend, API,
and PostgreSQL database. To deploy it:

1. Commit and push the project to a GitHub repository you control. Do not
   commit `.env` files, API keys, or local database files.
2. In Render, choose **New → Blueprint**, connect that repository, and apply
   the Blueprint.
3. Add `GROQ_API_KEY` to the backend service in Render if you want transcription
   and AI features. Never put the key in frontend settings or source control.
4. Once both web services are live, share the frontend service's `onrender.com`
   URL with your friend. They can create their own account there.

This is suitable only for a temporary demo: free web services sleep after
inactivity, uploaded files on the free backend are not persistent, and the free
PostgreSQL database expires after 30 days. Avoid uploading private or important
content. See [Render's free-instance limits](https://render.com/docs/free).

## Environment
For Docker, copy `.env.example` to `.env` and configure the values above. For
local backend development, set `JWT_SECRET_KEY` and `GROQ_API_KEY` in
`backend/.env`; add the Google OAuth variables there if you want to enable
Google Drive or YouTube caption imports.
The first account created claims existing unowned lectures; subsequent accounts
only see lectures they upload.

## Roadmap
- [x] Lecture upload workflow
- [x] FFmpeg audio extraction
- [x] Audio chunk processing
- [x] Speech-to-text integration
- [x] Transcript timeline
- [x] Slide extraction
- [x] Slide/frame matching
- [x] Temporal retrieval
- [x] Transcript-grounded lecture Q&A
- [x] Timestamped notes
- [x] Transcript-grounded quiz generation
- [x] Slide-grounded temporal Q&A
- [x] Chunked live audio transcription
- [x] Persist generated notes and quizzes
- [x] Persist live transcript sessions
- [x] Retry queue
- [x] Performance dashboard
- [ ] Docker image build and container runtime smoke test (requires Docker daemon)

## License
MIT
