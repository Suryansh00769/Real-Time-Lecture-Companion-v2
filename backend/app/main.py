from fastapi.staticfiles import StaticFiles
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database.connection import Base, engine
from app.models.lecture import Lecture
from app.models.transcript import Transcript
from app.models.slide import SlideEvent
from app.api.lectures import router as lecture_router

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Real-Time Lecture Companion API", version="0.1.0")
STORAGE_DIR = Path("storage")
STORAGE_DIR.mkdir(exist_ok=True)

app.mount(
    "/storage",
    StaticFiles(directory=STORAGE_DIR),
    name="storage"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(lecture_router)

@app.get("/health")
def health():
    return {"status": "ok"}
