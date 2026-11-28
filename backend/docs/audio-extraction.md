# Real-Time Lecture Companion
## Technical Documentation: Audio Extraction Pipeline

**Technology:** Python, FastAPI, FFmpeg, PostgreSQL  
**Module:** Backend — Audio Processing  
**Current stage:** Manual FFmpeg extraction and Python automation function

---

## 1. Objective

The objective of this stage is to extract audio from an uploaded lecture video and convert it into a format suitable for speech recognition.

The original video is in MP4 format. Its audio stream is encoded using AAC.

We use FFmpeg to extract the audio and convert it into WAV format containing 16-bit PCM audio, with a 16 kHz sample rate and mono channel.

### Expected workflow

1. Receive an uploaded lecture video.
2. Locate the video file.
3. Extract its audio using FFmpeg.
4. Convert the audio into WAV format.
5. Make the extracted audio available for speech-to-text processing.

---

## 2. Project directory structure

Relevant backend structure:

```text
real-time-lecture-companion/
│
├── backend/
│   ├── .venv/
│   ├── .env
│   ├── .env.example
│   │
│   └── app/
│       ├── api/
│       │   └── lectures.py
│       │
│       ├── database/
│       │   └── connection.py
│       │
│       ├── models/
│       │
│       ├── services/
│       │   └── audio.py
│       │
│       ├── config.py
│       └── main.py
│
└── storage/
```

Note: Our current upload endpoint uses a relative `storage` directory. Since Uvicorn is started from the backend directory, uploaded files are currently stored in `backend/storage/`.

---

## 3. Python installation and virtual environment

### Python version

We installed Python 3.13.17.

Command used to verify:

```powershell
py -3.13 --version
```

### Creating the virtual environment

Run from the backend directory:

```powershell
py -3.13 -m venv .venv
```

Explanation:

- `py -3.13` selects Python 3.13.
- `-m venv` runs Python's virtual environment module.
- `.venv` is the environment directory.

### Activating the environment

```powershell
.\.venv\Scripts\Activate.ps1
```

After activation, the terminal displays:

```text
(.venv) PS ...\backend>
```

The virtual environment isolates project dependencies from the system-wide Python installation.

### Installing dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

We also installed the PostgreSQL Python driver:

```powershell
python -m pip install psycopg2-binary
```

---

## 4. Installing FFmpeg

FFmpeg is a multimedia framework used to process audio and video.

We installed it using Windows Package Manager:

```powershell
winget install --id Gyan.FFmpeg -e
```

We verified the installation using:

```powershell
winget list --id Gyan.FFmpeg -e
```

Installed version: FFmpeg 9.1.

### FFmpeg PATH issue

Although FFmpeg was installed, PowerShell initially did not recognize:

```powershell
ffmpeg -version
```

We located the executable at:

```text
C:\Users\surya\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe
```

We verified it directly:

```powershell
& "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe" -version
```

The executable worked even though the `ffmpeg` command was not recognized through PATH.

We added its `bin` directory to the user PATH, but the terminal still did not resolve the command. Therefore, we used the executable's absolute path.

Important: The application does not depend on the `ffmpeg` command being globally recognized because we configure the executable path explicitly.

---

## 5. Understanding the input video

Our first uploaded video did not contain an audio stream.

FFmpeg reported:

```text
Output file does not contain any stream
```

This happened because the video contained only a video stream.

An MP4 file is a container. It can contain:

- Video
- Audio
- Subtitles
- Metadata

It does not necessarily contain all these streams.

We selected another video:

```text
VID20240122185830.mp4
```

We inspected it using:

```powershell
& $ffmpeg -i "storage/df438aee-d1dd-410b-bf1c-4ba0f92971a5/VID20240122185830.mp4"
```

FFmpeg showed:

```text
Video: h264, 3840x2160, 30 fps
Audio: aac, 48000 Hz, stereo
```

This confirmed that the video contained an audio stream.

The message `At least one output file must be specified` was expected because we were inspecting the input rather than converting it.

---

## 6. Manual audio extraction using FFmpeg

We extracted audio using:

```powershell
& $ffmpeg -i "storage/df438aee-d1dd-410b-bf1c-4ba0f92971a5/VID20240122185830.mp4" -vn -ac 1 -ar 16000 -c:a pcm_s16le "storage/df438aee-d1dd-410b-bf1c-4ba0f92971a5/audio.wav"
```

### Explanation of parameters

| Parameter | Purpose |
|---|---|
| `-i` | Specifies the input video |
| `-vn` | Excludes the video stream |
| `-ac 1` | Converts audio to one channel (mono) |
| `-ar 16000` | Sets sample rate to 16,000 Hz |
| `-c:a pcm_s16le` | Encodes audio as signed 16-bit little-endian PCM |
| Final path | Specifies the output WAV file |

### Understanding PCM

PCM stands for Pulse-Code Modulation.

It represents audio digitally using numerical samples.

Our output uses:

- PCM audio encoding
- 16-bit sample depth
- 16,000 samples per second
- One audio channel

### Why WAV and PCM?

WAV is an audio file container. PCM is the audio encoding stored inside it.

This combination gives us a straightforward, predictable audio format for subsequent speech-processing tasks.

---

## 7. Verifying the extracted audio

We verified the output file using:

```powershell
Get-Item "storage/df438aee-d1dd-410b-bf1c-4ba0f92971a5/audio.wav" | Select-Object Name, Length, Extension
```

Output:

```text
Name       Length    Extension
----       ------    ---------
audio.wav  1029044   .wav
```

This confirmed that the file existed and had a size of 1,029,044 bytes.

FFmpeg also reported:

```text
Audio: pcm_s16le, 16000 Hz, mono, s16
```

The extraction completed successfully.

---

## 8. Creating the Python audio service

Instead of manually executing FFmpeg commands every time, we created a reusable Python function.

File created:

```text
backend/app/services/audio.py
```

### Required imports

```python
import subprocess
from pathlib import Path
from app.config import settings
```

Explanation:

**subprocess**

Allows Python to execute external applications such as FFmpeg.

**Path**

Provides convenient and reliable file-path operations.

**settings**

Allows our audio service to access configuration values loaded from `.env`.

### Audio extraction function

```python
def extract_audio(video_path: str) -> str:
    video = Path(video_path)
    audio_path = video.with_suffix(".wav")

    command = [
        settings.ffmpeg_path,
        "-i", str(video),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(audio_path)
    ]

    subprocess.run(command, check=True)

    return str(audio_path)
```

### Understanding the function

**1. Function definition**

```python
def extract_audio(video_path: str) -> str:
```

Accepts a video file path as input and returns the generated audio file path as a string.

**2. Creating a Path object**

```python
video = Path(video_path)
```

Converts the supplied file path into a Python Path object.

**3. Creating the output filename**

```python
audio_path = video.with_suffix(".wav")
```

Replaces the original file extension with `.wav`.

For example:

```text
lecture.mp4 → lecture.wav
```

**4. Preparing the FFmpeg command**

```python
command = [
    settings.ffmpeg_path,
    "-i", str(video),
    "-vn",
    "-ac", "1",
    "-ar", "16000",
    "-c:a", "pcm_s16le",
    str(audio_path)
]
```

We use a Python list to pass the executable and its arguments separately to the operating system.

**5. Executing FFmpeg**

```python
subprocess.run(command, check=True)
```

Runs FFmpeg and waits for the process to finish.

`check=True` raises a `CalledProcessError` if FFmpeg exits with a non-zero status.

**6. Returning the output path**

```python
return str(audio_path)
```

Returns the generated WAV file path to the calling part of our application.

---

## 9. Configuring FFmpeg using environment variables

We did not hardcode the FFmpeg executable path inside the audio-processing function.

Instead, we created a `.env` file by copying `.env.example`.

Location:

```text
backend/.env
```

We added:

```env
FFMPEG_PATH=C:\Users\surya\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe
```

### Updating config.py

File:

```text
backend/app/config.py
```

Added the setting inside the `Settings` class:

```python
ffmpeg_path: str = ""
```

Our configuration uses:

```python
model_config = SettingsConfigDict(
    env_file=".env",
    extra="ignore"
)
```

Pydantic Settings reads values from the `.env` file and maps `FFMPEG_PATH` to `settings.ffmpeg_path`.

### Testing configuration

Command:

```powershell
python -c "from app.config import settings; print(settings.ffmpeg_path)"
```

Output:

```text
C:\Users\surya\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe
```

This confirmed that Python successfully loaded the FFmpeg path.

---

## 10. Testing the Python function

We tested the audio extraction function directly from the backend terminal.

Command:

```powershell
python -c "from app.services.audio import extract_audio; print(extract_audio(r'storage/df438aee-d1dd-410b-bf1c-4ba0f92971a5/VID20240122185830.mp4'))"
```

### Understanding the command

`python -c`

Executes Python code directly from the terminal.

```python
from app.services.audio import extract_audio
```

Imports the function from our audio service.

```python
extract_audio(r'storage/.../VID20240122185830.mp4')
```

Calls the function and supplies the input video path.

The `r` prefix creates a raw string, which is useful when working with Windows paths containing backslashes.

```python
print(...)
```

Displays the returned WAV file path.

This test lets us verify the function independently before integrating it into FastAPI.

---

## 11. Important concepts learned

| Concept | Meaning |
|---|---|
| FFmpeg | Multimedia processing framework |
| MP4 | Multimedia container format |
| AAC | Compressed audio encoding |
| WAV | Audio file container |
| PCM | Digital audio representation |
| Sample rate | Number of audio samples per second |
| Mono | Single audio channel |
| subprocess | Python module for executing external programs |
| Path | Python file-path utility |
| Environment variable | Configuration value stored outside application code |
| Pydantic Settings | Loads and validates application configuration |

---

## 12. Current implementation status

### Completed

- Python 3.13 environment setup.
- Virtual environment creation and activation.
- PostgreSQL connection and database initialization.
- FastAPI health endpoint.
- Video and PDF upload endpoint.
- Uploaded file storage.
- Database record creation for uploaded lectures.
- FFmpeg installation.
- Manual audio extraction from an MP4 file.
- Audio output verification.
- Python audio extraction function.
- FFmpeg path configuration through `.env`.
- Configuration loading test.
- Direct Python function test command.

### Not yet implemented

- Automatic audio extraction inside the FastAPI upload endpoint.
- File-format and file-size validation.
- Better handling of FFmpeg errors.
- Speech-to-text transcription.
- Timestamped transcript storage.
- Live audio streaming.

These are future implementation stages, not completed features.

---

## 13. Next development stage

The next step is to integrate:

```python
extract_audio(video_path)
```

into the existing lecture upload API.

The intended workflow will be:

```text
User uploads lecture video
          |
          v
FastAPI receives video
          |
          v
Video saved to storage
          |
          v
Python calls extract_audio()
          |
          v
FFmpeg extracts audio
          |
          v
WAV file saved to storage
          |
          v
Audio ready for transcription
```

After that, we can implement speech-to-text processing and store the resulting transcript in PostgreSQL.

---

## 14. Security and maintenance notes

1. Never upload `.env` to GitHub.
2. Keep `.env.example` free of real passwords, API keys, and machine-specific secrets.
3. Include `.env` in `.gitignore`.
4. Do not expose database passwords or API keys in source code or screenshots.
5. For production, configure FFmpeg through deployment environment variables rather than relying on a personal Windows installation path.
6. Eventually add file-size limits, file-type validation, safe filenames, and subprocess timeouts.
7. The current function assumes the input video exists and that the output can be written to its directory.

**Documentation purpose:** This document records the actual work completed during audio extraction development. Update the implementation status whenever a new feature is finished.





# Automatic Audio Extraction Pipeline

## 1. Overview

The Real-Time Lecture Companion backend now automatically extracts audio whenever a user uploads a lecture video and its corresponding PDF slides.

The pipeline uses:
- **FastAPI:** Handles video and PDF uploads.
- **FFmpeg:** Extracts audio from the uploaded video.
- **Python subprocess:** Executes the FFmpeg command.
- **PostgreSQL:** Stores lecture metadata and file paths.
- **SQLAlchemy:** Communicates with PostgreSQL.

### Objective

Convert uploaded lecture videos into WAV audio files that can later be processed by a speech-to-text system.

---

## 2. Complete workflow

When a user uploads a lecture:

1. FastAPI receives the lecture title, video and PDF.
2. Python generates a unique UUID for the lecture.
3. A separate folder is created for that lecture.
4. The uploaded video and PDF are saved in that folder.
5. The video path is passed to the `extract_audio()` function.
6. FFmpeg extracts the audio stream.
7. The audio is converted into WAV format.
8. SQLAlchemy saves the lecture information in PostgreSQL.
9. The API returns the lecture ID, title and status.

### Architecture

```text
User
 |
 | Upload MP4 + PDF + Title
 v
FastAPI Upload Endpoint
 |
 v
Generate Unique Lecture ID (UUID)
 |
 v
Create Lecture Storage Folder
 |
 +----------------------+
 |                      |
 v                      v
Save Video             Save PDF
 |
 v
extract_audio()
 |
 v
Python subprocess
 |
 v
FFmpeg
 |
 v
Generate WAV Audio
 |
 v
Save Lecture Record
 |
 v
PostgreSQL
 |
 v
Return API Response
```

---

## 3. Project file structure

Relevant backend structure:

```text
backend/
│
├── app/
│   ├── api/
│   │   └── lectures.py
│   │
│   ├── services/
│   │   └── audio.py
│   │
│   ├── config.py
│   │
│   ├── database/
│   │   └── connection.py
│   │
│   └── models/
│       └── lecture.py
│
├── storage/
│   └── <lecture-uuid>/
│       ├── lecture.mp4
│       ├── slides.pdf
│       └── lecture.wav
│
├── .env
└── requirements.txt
```

The storage directory is relative to the backend working directory because the application is started from `backend`.

---

## 4. Audio extraction service

**File:** `backend/app/services/audio.py`

```python
from app.config import settings
import subprocess
from pathlib import Path


def extract_audio(video_path: str) -> str:
    video = Path(video_path)
    audio_path = video.with_suffix(".wav")

    command = [
        settings.ffmpeg_path,
        "-i", str(video),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(audio_path)
    ]

    subprocess.run(command, check=True)

    return str(audio_path)
```

### Explanation

**1. Import configuration**

```python
from app.config import settings
```

Loads application settings, including the configured FFmpeg executable path.

**2. Import required modules**

```python
import subprocess
from pathlib import Path
```

- `subprocess` executes external programs from Python.
- `Path` provides convenient filesystem path handling.

**3. Define the extraction function**

```python
def extract_audio(video_path: str) -> str:
```

Accepts the video file path and returns the generated audio file path.

**4. Create video and audio paths**

```python
video = Path(video_path)
audio_path = video.with_suffix(".wav")
```

`with_suffix()` replaces the original extension with `.wav`.

For example:

```text
lecture.mp4 → lecture.wav
```

The output is created in the same directory as the source video.

**5. Construct the FFmpeg command**

```python
command = [
    settings.ffmpeg_path,
    "-i", str(video),
    "-vn",
    "-ac", "1",
    "-ar", "16000",
    "-c:a", "pcm_s16le",
    str(audio_path)
]
```

| Argument | Purpose |
|---|---|
| FFmpeg path | Identifies the FFmpeg executable |
| `-i` | Specifies input video |
| `-vn` | Disables video output |
| `-ac 1` | Converts audio to mono |
| `-ar 16000` | Sets sample rate to 16,000 Hz |
| `-c:a pcm_s16le` | Uses 16-bit signed little-endian PCM |
| Output path | Specifies generated WAV file |

**6. Execute FFmpeg**

```python
subprocess.run(command, check=True)
```

Python executes FFmpeg.

`check=True` raises an exception if FFmpeg exits with a non-zero status.

**7. Return the output path**

```python
return str(audio_path)
```

Returns the generated WAV file path to the calling function.

---

## 5. FFmpeg configuration

**File:** `backend/app/config.py`

The application uses a configurable FFmpeg executable path:

```python
ffmpeg_path: str = ""
```

The actual path is supplied through the backend `.env` file:

```env
FFMPEG_PATH=C:\path\to\ffmpeg.exe
```

The actual local path should remain private to your machine.

Configuration loading:

```python
model_config = SettingsConfigDict(
    env_file=".env",
    extra="ignore"
)
```

This allows Pydantic Settings to load environment variables from `.env`.

Never commit the actual `.env` file or database credentials to GitHub.

---

## 6. Integration with FastAPI

**File:** `backend/app/api/lectures.py`

The following import makes the extraction function available to the API:

```python
from app.services.audio import extract_audio
```

The relevant upload workflow:

```python
video_path.write_bytes(await video.read())
slides_path.write_bytes(await slides.read())

audio_path = extract_audio(str(video_path))
```

### Why is extraction performed here?

FFmpeg requires the video to exist on disk.

Therefore, the correct order is:

1. Save the uploaded video.
2. Save the uploaded slides.
3. Extract audio from the saved video.

Calling the function before saving the video would mean FFmpeg could not find the input file at the expected path.

**Important:** The current `Lecture` database model does not contain an `audio_path` column. The generated WAV file exists on disk, but its path is not yet persisted in the database.

The current API response also continues to return the status `uploaded`.

---

## 7. Audio format and technical concepts

The extracted audio uses:

| Property | Value |
|---|---|
| Container | WAV |
| Encoding | PCM signed 16-bit little-endian |
| Sample rate | 16,000 Hz |
| Channels | 1 (Mono) |
| Bit depth | 16-bit |

### What is PCM?

PCM stands for Pulse-Code Modulation.

It represents audio as a sequence of digital samples.

AAC is a compressed audio encoding, whereas PCM can store uncompressed audio samples.

WAV is the container format; PCM is the audio encoding used inside the generated WAV file.

### Why mono?

Mono audio contains one channel instead of separate left and right channels.

For speech recognition, a single channel is often sufficient and reduces unnecessary audio data.

### Why 16 kHz?

A 16 kHz sample rate represents 16,000 audio samples per second.

It is a commonly used input format for speech-processing systems.

---

## 8. Errors encountered and their solutions

### Error 1: Video contains no audio stream

FFmpeg reported:

```text
Output file does not contain any stream
Error opening output files: Invalid argument
```

**Cause:** The original MP4 contained a video stream but no audio stream.

**Solution:** Inspected another MP4 using FFmpeg and confirmed that it contained an AAC audio stream.

### Error 2: FFmpeg command did not specify an output file

FFmpeg reported:

```text
At least one output file must be specified
```

**Cause:** The command was used to inspect the input video without specifying an output file.

**Solution:** This was an expected message during inspection. The actual extraction command included a WAV output path.

### Error 3: PostgreSQL password authentication failed

Error:

```text
FATAL: password authentication failed for user "postgres"
```

**Cause:** The database password in `.env` did not match the PostgreSQL user's current password.

**Solution:** Corrected `DATABASE_URL` with the actual PostgreSQL password and verified the connection before restarting FastAPI.

### Error 4: PowerShell path containing spaces

An unquoted path caused PowerShell to interpret parts of the path as separate arguments.

**Solution:** Used quotation marks:

```powershell
Set-Location "C:\Users\surya\OneDrive\Desktop\Lecture Companion\real-time-lecture-companion"
```

---

## 9. Testing and verification

### Test 1: Verify FFmpeg configuration

```powershell
python -c "from app.config import settings; print(settings.ffmpeg_path)"
```

**Result:** The configured FFmpeg executable path was printed successfully.

### Test 2: Test extraction independently

```powershell
python -c "from app.services.audio import extract_audio; print(extract_audio(r'storage/df438aee-d1dd-410b-bf1c-4ba0f92971a5/VID20240122185830.mp4'))"
```

**Result:** FFmpeg successfully generated a WAV file.

The output showed:

```text
Audio: pcm_s16le, 16000 Hz, mono, s16
```

The generated file was approximately 1,005 KiB.

### Test 3: Verify database connectivity

```powershell
python -c "from app.database.connection import engine; conn = engine.connect(); print('Database connected successfully!'); conn.close()"
```

**Result:** Database connectivity was verified after correcting the password configuration.

### Test 4: Start FastAPI

```powershell
python -m uvicorn app.main:app --reload
```

**Result:** FastAPI started successfully without the previous database authentication error.

### Test 5: Test upload endpoint

Swagger URL:

```text
http://127.0.0.1:8000/docs
```

Endpoint:

```text
POST /lectures/upload
```

Uploaded:
- `VID20240211022709.mp4`
- `30_Day_English_Communication_Workbook.pdf`

API response:

```json
{
  "id": 3,
  "title": "string",
  "status": "uploaded"
}
```

HTTP status:

```text
200 OK
```

The newly created lecture folder was checked for the generated WAV file.

**Result:** Upload and automatic audio extraction were verified successfully.

---

## 10. Current limitations

The current implementation is functional but still needs improvements:

1. No explicit validation that the uploaded video contains audio.
2. No file-size or file-type validation.
3. No explicit FFmpeg timeout.
4. No custom handling of FFmpeg failures.
5. The generated audio path is not stored in the database.
6. Audio extraction runs synchronously inside an asynchronous endpoint and can block the event loop during processing.
7. Failed extraction may leave uploaded files behind.
8. No background job system for processing large lectures.

These are future improvements, not features that have already been implemented.

---

## 11. Security considerations

- Keep `.env` out of Git.
- Never expose database passwords or API keys in source code.
- Validate uploaded files before processing them.
- Restrict file sizes to prevent excessive resource consumption.
- Consider safe handling of uploaded filenames.
- Use appropriate processing timeouts.
- Avoid exposing internal filesystem paths in public API responses.

---

## 12. Next development steps

The next logical stages are:

1. Persist the generated WAV path in the lecture database.
2. Add robust FFmpeg error handling.
3. Add speech-to-text transcription.
4. Store the transcript in PostgreSQL.
5. Associate transcript segments with timestamps.
6. Build lecture notes and question-answering features.

---

## 13. Current achievement

**Completed and tested:**
- FastAPI lecture upload endpoint.
- Local video and PDF storage.
- FFmpeg configuration through `.env`.
- Reusable Python audio extraction service.
- Automatic audio extraction during upload.
- PostgreSQL lecture record creation.
- Successful API upload test.

**Not yet implemented:**
- Speech-to-text transcription.
- Timestamped transcript storage.
- AI-generated lecture notes.
- Lecture question answering.

This milestone establishes the audio-processing foundation for the Real-Time Lecture Companion project.




# Stage: Saving Extracted Audio Path in PostgreSQL

## 1. Objective

Previously, the application successfully:
- Accepted video and PDF uploads.
- Saved uploaded files in local storage.
- Extracted audio from the uploaded video using FFmpeg.
- Generated a WAV audio file.

However, the generated audio file path was not stored in PostgreSQL.

The objective of this stage was to save the generated WAV file path in the `lectures` table so that the application can retrieve the audio file location whenever required.

## 2. Updated Architecture

The upload pipeline now follows this workflow:

1. User uploads a lecture video and PDF slides.
2. FastAPI receives the uploaded files.
3. Both files are saved in local storage.
4. FFmpeg extracts audio from the video.
5. The extracted audio is saved as a WAV file.
6. SQLAlchemy creates a lecture record in PostgreSQL.
7. PostgreSQL stores the video, PDF, and WAV file paths along with the lecture metadata.

## 3. Updating the SQLAlchemy Model

**File:** `backend/app/models/lecture.py`

Added the following field to the `Lecture` model:

```python
audio_path: Mapped[str | None] = mapped_column(Text, nullable=True)
```

The updated model:

```python
from datetime import datetime
from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database.connection import Base

class Lecture(Base):
    __tablename__ = "lectures"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    slides_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="uploaded")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
```

### Why nullable=True?

The field is optional because:
- Existing lecture records do not have an audio path.
- Audio extraction might not be available for every uploaded video.
- A database record can exist even when an audio path is not available.

This allows older records to remain valid.

## 4. Updating the PostgreSQL Schema

Adding a field to a SQLAlchemy model does not automatically add a column to an existing PostgreSQL table.

The existing database table therefore needed a schema update.

Executed the following SQL in pgAdmin Query Tool:

```sql
ALTER TABLE public.lectures
ADD COLUMN IF NOT EXISTS audio_path TEXT;
```

**Result:**

```text
ALTER TABLE

Query returned successfully.
```

The `IF NOT EXISTS` condition prevents an error if the column already exists.

## 5. Integrating Audio Path into the Upload Endpoint

**File:** `backend/app/api/lectures.py`

The audio extraction function was already called after saving the uploaded video and PDF:

```python
audio_path = extract_audio(str(video_path))
```

The lecture database record was updated to include the generated audio path:

```python
lecture = Lecture(
    title=title,
    video_path=str(video_path),
    slides_path=str(slides_path),
    audio_path=audio_path,
    status="uploaded",
)
```

### Explanation

- `audio_path` contains the path returned by the `extract_audio()` function.
- `audio_path=audio_path` assigns this value to the SQLAlchemy model.
- `db.add(lecture)` adds the new record to the database session.
- `db.commit()` saves the record in PostgreSQL.
- `db.refresh(lecture)` retrieves the updated database record.

The existing database commit workflow remains unchanged.

## 6. Testing and Verification

### Step 1: Restart FastAPI

From the backend directory, with the virtual environment activated:

```powershell
python -m uvicorn app.main:app --reload
```

### Step 2: Upload a Lecture

Opened Swagger



# Stage: Audio Extraction, Speech-to-Text and Transcript Persistence

## 1. Objective

The objective of this stage was to build an automated speech-to-text pipeline for the Real-Time Lecture Companion.

Whenever a user uploads a lecture video, the backend:
- Extracts audio from the video using FFmpeg.
- Converts the audio into a suitable WAV format.
- Sends the audio to Groq's Whisper model.
- Generates a transcript with timestamps.
- Saves the transcript and timestamped segments in PostgreSQL.

## 2. Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| FastAPI | Upload API |
| FFmpeg | Audio extraction and conversion |
| Groq SDK | Communication with Groq API |
| whisper-large-v3-turbo | Speech recognition |
| SQLAlchemy | Database ORM |
| PostgreSQL | Transcript storage |
| WAV / PCM | Extracted audio format |

## 3. Architecture and Workflow

Video upload → FastAPI → FFmpeg → WAV audio → Groq Whisper → Transcript and timestamps → PostgreSQL

### Step 1: Audio extraction

File: `backend/app/services/audio.py`

```python
from app.config import settings
import subprocess
from pathlib import Path

def extract_audio(video_path: str) -> str:
    video = Path(video_path)
    audio_path = video.with_suffix(".wav")

    command = [
        settings.ffmpeg_path,
        "-i", str(video),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(audio_path)
    ]

    subprocess.run(command, check=True)

    return str(audio_path)
```

### Explanation

- `Path(video_path)` handles the video file path.
- `with_suffix(".wav")` creates the output audio filename.
- `-i` specifies the input video.
- `-vn` disables video output.
- `-ac 1` converts audio to mono.
- `-ar 16000` sets the sample rate to 16,000 Hz.
- `-c:a pcm_s16le` enc


# Stage 7: Lecture Retrieval API (GET Endpoint)

## 1. Objective

The purpose of this stage was to create an API endpoint that retrieves previously uploaded lecture information from PostgreSQL using its lecture ID.

The endpoint returns:
- Lecture details
- Video, PDF and audio file paths
- Complete transcript
- Timestamped transcript segments
- Lecture creation timestamp

It also handles requests for lecture IDs that do not exist.

## 2. API Endpoint

**Method:** GET

**Route:** `/lectures/{lecture_id}`

**Example:**
`http://127.0.0.1:8000/lectures/6`

The `lecture_id` is a dynamic path parameter. For example, `6` identifies lecture number 6 in the database.

## 3. File Modified

Location:

`backend/app/api/lectures.py`

The following import was added:

```python
from fastapi import HTTPException
```

The following endpoint was added below the existing upload endpoint:

```python
@router.get("/{lecture_id}")
def get_lecture(
    lecture_id: int,
    db: Session = Depends(get_db),
):
    lecture = db.query(Lecture).filter(
        Lecture.id == lecture_id
    ).first()

    if lecture is None:
        raise HTTPException(
            status_code=404,
            detail="Lecture not found"
        )

    return {
        "id": lecture.id,
        "title": lecture.title,
        "status": lecture.status,
        "video_path": lecture.video_path,
        "slides_path": lecture.slides_path,
        "audio_path": lecture.audio_path,
        "transcript": lecture.transcript_text,
        "segments": lecture.transcript_segments,
        "created_at": lecture.created_at,
    }
```

## 4. How the Endpoint Works

### Step 1: Receive the lecture ID

```python
lecture_id: int
```

FastAPI extracts the lecture ID from the URL and converts it into an integer.

### Step 2: Get the database session

```python
db: Session = Depends(get_db)
```

FastAPI uses the existing `get_db()` dependency to provide a PostgreSQL database session.

### Step 3: Query PostgreSQL

```python
lecture = db.query(Lecture).filter(
    Lecture.id == lecture_id
).first()
```

- `query(Lecture)` creates a query for the Lecture model.
- `filter()` applies the condition that the database ID must match the requested ID.
- `first()` returns the first matching record or `None` if no record exists.

### Step 4: Handle missing lectures

```python
if lecture is None:
    raise HTTPException(
        status_code=404,
        detail="Lecture not found"
    )
```

If the requested lecture doesn't exist, the API returns HTTP 404 instead of trying to access missing data.

### Step 5: Return lecture information

The endpoint returns the lecture's database fields as JSON, including the transcript and its timestamped segments.

## 5. Testing and Verification

Testing was performed using FastAPI Swagger UI:

`http://127.0.0.1:8000/docs`

### Test 1: Existing lecture

**Request:**

`GET /lectures/6`

**Result:** HTTP 200 OK

The response successfully returned:

- Lecture ID: 6
- Video path
- PDF slides path
- Extracted WAV audio path
- Saved transcript
- Two timestamped transcript segments
- Creation timestamp

**Transcript returned:**

"Happy birthday to you, Shakshi. Thank you."

The segments contained:
- Segment 1: 0–2 seconds
- Segment 2: 30–32.16 seconds

This confirmed that the endpoint retrieves previously stored transcript data without performing speech-to-text processing again.

### Test 2: Non-existing lecture

**Request:**

`GET /lectures/99999`

**Expected response:**

```json
{
  "detail": "Lecture not found"
}
```

**Result:** HTTP 404 Not Found

This confirmed that the endpoint correctly handles invalid lecture IDs.

## 6. Architecture and Data Flow

```text
Client / Swagger UI
        |
        | GET /lectures/6
        v
FastAPI Router
        |
        v
get_lecture()
        |
        v
SQLAlchemy Query
        |
        v
PostgreSQL Database
        |
        v
Retrieve Lecture Record
        |
        v
Return JSON Response
        |
        v
Client
```

The retrieval endpoint does not call FFmpeg or Groq. It reads information already stored in PostgreSQL.

## 7. Important Concepts Learned

- HTTP GET requests
- Dynamic path parameters
- SQLAlchemy database queries
- FastAPI dependency injection
- HTTP status codes 200 and 404
- JSON API responses
- Retrieving JSON transcript segments from PostgreSQL

## 8. Current Limitations and Security Considerations

- The endpoint currently returns local file paths rather than downloadable media URLs.
- Authentication and authorization have not yet been implemented.
- There is no pagination or filtering for listing multiple lectures.
- The endpoint does not verify whether the referenced media files still exist.
- The transcript is returned as stored; no transcript editing functionality exists yet.

## 9. Stage Completion

**Status: Completed and tested.**

The backend can now upload lectures, extract audio, transcribe speech, save timestamped transcripts in PostgreSQL, and retrieve saved lecture information through a GET endpoint.

## 10. Next Stage

**Stage 8: Frontend Setup**

The next development stage is to establish the frontend using React/Next.js and connect it to the FastAPI backend.

The frontend will eventually provide an interface for:
- Uploading lecture videos and PDF slides
- Viewing saved lectures
- Playing lecture videos
- Displaying synchronized transcripts
- Accessing AI-powered lecture assistance




# Development Documentation — Frontend–Backend Upload Integration

## 1. Objective

Connect the Next.js frontend to the existing FastAPI backend so users can upload lecture recordings and presentation slides through the browser.

The backend processes the uploaded video, extracts its audio, generates a transcript using Groq Whisper, and stores the lecture information in PostgreSQL.

## 2. Technology used

- Frontend: Next.js 15.5.29, React 19
- Backend: FastAPI
- HTTP communication: Fetch API
- File submission: FormData / multipart/form-data
- Audio processing: FFmpeg
- Speech recognition: Groq Whisper (`whisper-large-v3-turbo`)
- Database: PostgreSQL
- Environment configuration: `.env.local`

## 3. Files created or modified

### Created
`frontend/app/upload/page.jsx`

This file implements the lecture upload page at:

`http://localhost:3000/upload`

### Modified
`frontend/app/globals.css`

Added styling for:
- Upload form layout
- Input fields
- File selectors
- Labels
- Upload button

### Existing configuration verified

`frontend/.env.local`

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

`backend/app/main.py`

Existing CORS middleware allows requests from:

```python
allow_origins=["http://localhost:3000"]
```

No backend CORS changes were necessary.

## 4. Frontend implementation

The upload page uses React state to store:

```jsx
const [title, setTitle] = useState("");
const [video, setVideo] = useState(null);
const [slides, setSlides] = useState(null);

const [loading, setLoading] = useState(false);
const [result, setResult] = useState(null);
const [error, setError] = useState("");
```

### Upload process

The `handleUpload` function:

1. Prevents the browser's default form submission.
2. Checks whether all three fields are provided.
3. Creates a FormData object.
4. Adds the title, video, and PDF.
5. Sends a POST request to the backend.
6. Checks the HTTP response.
7. Stores the returned data in React state.
8. Displays the lecture ID and transcript.

Important implementation:

```jsx
const formData = new FormData();

formData.append("title", title);
formData.append("video", video);
formData.append("slides", slides);

const response = await fetch(
  `${process.env.NEXT_PUBLIC_API_URL}/lectures/upload`,
  {
    method: "POST",
    body: formData,
  }
);

const data = await response.json();
```

**Important:** We do not manually set the `Content-Type` header. The browser automatically generates the multipart boundary for FormData.

The button uses the form's submit event:

```jsx
<form onSubmit={handleUpload}>
```

It also displays a loading state:

```jsx
<button type="submit" disabled={loading}>
  {loading ? "Uploading..." : "Upload Lecture"}
</button>
```

## 5. Complete processing architecture

The implemented workflow is:

```text
User selects lecture title
        |
        v
Selects MP4 video and PDF slides
        |
        v
Next.js creates FormData
        |
        v
POST /lectures/upload
        |
        v
FastAPI receives files
        |
        v
Files saved in UUID storage folder
        |
        v
FFmpeg extracts audio
        |
        v
Converts audio to 16 kHz mono WAV
        |
        v
Groq Whisper generates transcription
        |
        v
Lecture and transcript saved in PostgreSQL
        |
        v
FastAPI returns JSON response
        |
        v
Next.js displays lecture ID and transcript
```

## 6. Testing and verification

### Frontend

URL:

`http://localhost:3000/upload`

Result:
- Upload page loaded successfully.
- Title field worked.
- MP4 selection worked.
- PDF selection worked.
- Upload request completed.

### Backend

Endpoint:

`POST http://localhost:8000/lectures/upload`

Actual response status:

`200 OK`

FFmpeg successfully extracted audio from the uploaded MP4.

Output:
- Format: WAV
- Codec: PCM signed 16-bit little-endian
- Sample rate: 16,000 Hz
- Channels: Mono
- Duration: Approximately 18.05 seconds
- File size: Approximately 563 KB

### Actual uploaded lecture

```text
Lecture ID: 7
Title: ram
Status: uploaded
```

Generated transcript:

```text
I I
```

Two timestamped segments were returned:

| Start | End | Text |
|---|---|---|
| 0 | 2 | I |
| 16 | 18 | I |

### Database retrieval

Endpoint:

`GET http://127.0.0.1:8000/lectures/7`

Result: HTTP 200 OK.

Verified database fields:
- `id`
- `title`
- `status`
- `video_path`
- `slides_path`
- `audio_path`
- `transcript`
- `segments`
- `created_at`

This confirms that the information is persisted and retrievable, rather than existing only in frontend state.

## 7. Important concepts learned

**FormData:** A browser API for packaging text fields and files into a multipart request.

**Fetch API:** Sends HTTP requests from the frontend to the backend.

**CORS:** Browser security mechanism controlling communication between different origins.

**React state:** Stores form values, loading status, errors, and backend responses.

**JSON response:** Allows the frontend to access the lecture ID and transcription returned by FastAPI.

**End-to-end integration:** The frontend, backend, processing services, and database now work together in one tested workflow.

## 8. Current limitations

1. Transcript accuracy depends on audio quality and speech recognition.
2. Transcript is currently displayed as plain text, not as an interactive timestamped transcript.
3. The frontend does not yet show a dedicated processing progress indicator.
4. There is no lecture dashboard listing previously uploaded lectures.
5. The backend upload endpoint currently processes the video synchronously.
6. File size and file content validation need improvement.
7. The API returns local storage paths rather than browser-accessible media URLs.
8. Authentication and authorization are not implemented.

## 9. Next development stage

Improve the frontend upload experience and begin building the lecture workspace.

Planned work:
- Display timestamped transcript segments.
- Improve upload status and error handling.
- Build a lecture details/dashboard page.
- Retrieve lecture information using its ID.
- Prepare the interface for slide synchronization.

**Milestone status: COMPLETE AND TESTED.**