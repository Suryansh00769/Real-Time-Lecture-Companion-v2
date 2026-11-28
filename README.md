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
| AI transcription | Planned |
| Slide matching | Planned |
| Temporal Q&A | Planned |
| Notes generation | Planned |
| Quiz generation | Planned |
| Live WebSocket mode | Planned |
| Retry worker | Planned |
| Metrics | Planned |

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

Backend: `http://localhost:8000`

Swagger docs: `http://localhost:8000/docs`

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:3000`

## Environment
Copy `.env.example` to `.env` and configure the values.

## Roadmap
- [ ] Lecture upload workflow
- [ ] FFmpeg audio extraction
- [ ] Audio chunk processing
- [ ] Speech-to-text integration
- [ ] Transcript timeline
- [ ] Slide extraction
- [ ] Slide/frame matching
- [ ] Temporal retrieval
- [ ] Lecture Q&A
- [ ] Timestamped notes
- [ ] Quiz generation
- [ ] Live audio streaming
- [ ] Retry queue
- [ ] Performance dashboard
- [ ] Docker deployment

## License
MIT
