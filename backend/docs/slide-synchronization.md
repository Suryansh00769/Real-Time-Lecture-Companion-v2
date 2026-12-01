# Manual Slide Synchronization

## Feature purpose

The lecture workspace must associate PDF pages with video timestamps.
This milestone provides manual slide mappings and synchronizes the PDF
viewer with the video without pretending that automatic detection exists.

## Architecture

```text
Video currentTime
      |
      v
Lecture workspace
      |
      v
GET /lectures/{lecture_id}/slides
      |
      v
SlideEvent records in PostgreSQL
      |
      v
Active slide number
      |
      v
PDF iframe opened at #page=N
```

## Files modified

- `backend/app/api/lectures.py`
  - validates and replaces slide events
  - retrieves slide events for a lecture
- `backend/app/models/slide.py`
  - supplies the existing slide-event ORM model
- `backend/requirements.txt`
  - declares the Groq SDK used by transcription
  - declares `pypdf` for PDF page-count validation
- `frontend/app/lectures/[id]/page.jsx`
  - loads slide events
  - identifies the active slide
  - navigates the PDF viewer

## API

### Create or replace mappings

```text
POST /lectures/{lecture_id}/slides
```

Example body:

```json
[
  {
    "slide_number": 1,
    "start_time": 0,
    "end_time": 30,
    "confidence": 1
  },
  {
    "slide_number": 2,
    "start_time": 30,
    "end_time": 75,
    "confidence": 1
  }
]
```

This endpoint replaces all existing mappings for the lecture.
It returns 404 when the lecture does not exist and 422 for invalid or
overlapping time intervals.

### Retrieve mappings

```text
GET /lectures/{lecture_id}/slides
```

The result is ordered by `start_time`.

## Example synchronization logic

The frontend compares the active video time with each event:

```javascript
const activeSlideEvent = slideEvents.find((event) => {
  const afterStart = currentTime >= event.start_time;
  const beforeEnd =
    event.end_time === null || currentTime <= event.end_time;

  return afterStart && beforeEnd;
});
```

The PDF viewer receives the page fragment:

```javascript
const slidesUrl = `${apiUrl}/${slidesPath}#page=${slideNumber}`;
```

## Validation

Before testing, start PostgreSQL and the backend:

```powershell
docker-compose up -d postgres
cd backend
uvicorn app.main:app --reload
```

Open Swagger at `http://localhost:8000/docs`, upload a lecture, and use
the returned lecture ID.

Then:

1. Send a slide mapping list to `POST /lectures/{id}/slides`.
2. Verify the returned records.
3. Open `/lectures/{id}` in the frontend.
4. Play or seek the video.
5. Verify that the PDF page changes at the configured boundaries.

## Automatic detection

The lecture workspace provides two automatic mapping options:

- Text matching compares transcript segments with selectable PDF page text.
- Visual matching samples up to 300 video frames and compares grayscale
  perceptual hashes with rendered PDF pages. It reports confidence values and
  may miss slides with heavy animation, overlays, camera views, or large crops.

Visual matching uses FFmpeg/ffprobe and PyMuPDF. Review detected mappings and
use the manual editor to correct them; detection replaces the existing mapping
list.

## Known limitations

- Visual matches are approximate and should be reviewed.
- PDF page validation requires the PDF file to remain available on disk.
- Overlapping mappings are rejected.
- There is no authentication or authorization.
