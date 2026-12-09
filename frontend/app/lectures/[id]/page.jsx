
"use client";

import { useEffect, useState, useRef } from "react";
import { useParams, useRouter } from "next/navigation";
import { apiFetch, apiUrl, getAuthToken } from "../../lib/api";

export default function LecturePage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id;

  const [lecture, setLecture] = useState(null);
const [videoUrl, setVideoUrl] = useState("");
const [slidesFileUrl, setSlidesFileUrl] = useState("");
  const [mediaError, setMediaError] = useState("");
const [loading, setLoading] = useState(true);
const [error, setError] = useState("");
const [processingError, setProcessingError] = useState("");
const [retryingProcessing, setRetryingProcessing] = useState(false);
const [currentTime, setCurrentTime] = useState(0);
const [slideEvents, setSlideEvents] = useState([]);
const [slideError, setSlideError] = useState("");
const [savingSlides, setSavingSlides] = useState(false);
const [detectingSlides, setDetectingSlides] = useState(false);
const [detectingVisualSlides, setDetectingVisualSlides] = useState(false);
const [slideDraft, setSlideDraft] = useState({
  slideNumber: "1",
  startTime: "0",
  endTime: "",
});
const [question, setQuestion] = useState("");
const [answer, setAnswer] = useState(null);
const [asking, setAsking] = useState(false);
const [questionError, setQuestionError] = useState("");
  const [uploadingCaptions, setUploadingCaptions] = useState(false);
  const [captionError, setCaptionError] = useState("");
  const [captionFilename, setCaptionFilename] = useState("");
const [notes, setNotes] = useState([]);
const [generatingNotes, setGeneratingNotes] = useState(false);
const [notesError, setNotesError] = useState("");
const [quiz, setQuiz] = useState([]);
const [generatingQuiz, setGeneratingQuiz] = useState(false);
const [quizError, setQuizError] = useState("");
const [quizAnswers, setQuizAnswers] = useState({});
const [quizSubmitted, setQuizSubmitted] = useState(false);
const [liveActive, setLiveActive] = useState(false);
const [liveConnecting, setLiveConnecting] = useState(false);
const [liveError, setLiveError] = useState("");
const [liveSegments, setLiveSegments] = useState([]);
const videoRef = useRef(null);
const youtubeFrameRef = useRef(null);
const liveSocketRef = useRef(null);
const liveRecorderRef = useRef(null);
const liveStreamRef = useRef(null);
const liveTimerRef = useRef(null);
const liveRecordingRef = useRef(false);
const liveStartedAtRef = useRef(0);

  async function addCaptions(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = new FormData(form);
    setUploadingCaptions(true);
    setCaptionError("");
    try {
      const response = await apiFetch(`${apiUrl}/lectures/${id}/captions`, {
        method: "POST",
        body,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not add captions.");
      setLecture((previous) => ({ ...previous, ...data }));
      setQuestionError("");
      form.reset();
      setCaptionFilename("");
    } catch (err) {
      setCaptionError(err.message || "Could not add captions.");
    } finally {
      setUploadingCaptions(false);
    }
  }

  async function askQuestion(event) {
    event.preventDefault();
    setAsking(true);
    setQuestionError("");
    setAnswer(null);
    try {
      const response = await apiFetch(`${apiUrl}/lectures/${id}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          timestamp:
            lecture?.youtube_video_id && currentTime === 0
              ? null
              : currentTime,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Could not answer that question.");
      }
      setAnswer(data);
      setQuestion("");
    } catch (err) {
      setQuestionError(err.message || "Could not answer that question.");
    } finally {
      setAsking(false);
    }
  }

  async function generateLectureNotes() {
    setGeneratingNotes(true);
    setNotesError("");
    try {
      const response = await apiFetch(`${apiUrl}/lectures/${id}/notes`, {
        method: "POST",
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Could not generate lecture notes.");
      }
      setNotes(data.notes);
    } catch (err) {
      setNotesError(err.message || "Could not generate lecture notes.");
    } finally {
      setGeneratingNotes(false);
    }
  }

  async function generateLectureQuiz() {
    setGeneratingQuiz(true);
    setQuizError("");
    setQuizAnswers({});
    setQuizSubmitted(false);
    try {
      const response = await apiFetch(`${apiUrl}/lectures/${id}/quiz`, {
        method: "POST",
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Could not generate the quiz.");
      }
      setQuiz(data.questions);
    } catch (err) {
      setQuizError(err.message || "Could not generate the quiz.");
    } finally {
      setGeneratingQuiz(false);
    }
  }

  async function retryLectureProcessing() {
    setRetryingProcessing(true);
    setProcessingError("");
    try {
      const response = await apiFetch(`${apiUrl}/lectures/${id}/process`, {
        method: "POST",
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Lecture processing could not be retried.");
      }
      setLecture((previous) => ({
        ...previous,
        status: data.status,
        transcript: null,
        segments: [],
      }));
    } catch (err) {
      setProcessingError(err.message || "Lecture processing could not be retried.");
    } finally {
      setRetryingProcessing(false);
    }
  }

  async function saveSlideMapping(event) {
    event.preventDefault();
    setSavingSlides(true);
    setSlideError("");

    const slideNumber = Number(slideDraft.slideNumber);
    const startTime = Number(slideDraft.startTime);
    const endTime = slideDraft.endTime === "" ? null : Number(slideDraft.endTime);

    if (!Number.isInteger(slideNumber) || slideNumber < 1) {
      setSavingSlides(false);
      setSlideError("Slide number must be a positive whole number.");
      return;
    }
    if (!Number.isFinite(startTime) || startTime < 0) {
      setSavingSlides(false);
      setSlideError("Start time must be zero or greater.");
      return;
    }
    if (endTime !== null && (!Number.isFinite(endTime) || endTime < startTime)) {
      setSavingSlides(false);
      setSlideError("End time must be greater than or equal to start time.");
      return;
    }

    try {
      const draftEvent = {
        slide_number: slideNumber,
        start_time: startTime,
        end_time: endTime,
        confidence: 1,
      };
      const response = await apiFetch(`${apiUrl}/lectures/${id}/slides`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify([...slideEvents, draftEvent]),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Slide mapping could not be saved.");
      }
      setSlideEvents(data);
      setSlideDraft({
        slideNumber: String(slideNumber),
        startTime: endTime === null ? String(startTime) : String(endTime),
        endTime: "",
      });
    } catch (err) {
      setSlideError(err.message || "Slide mapping could not be saved.");
    } finally {
      setSavingSlides(false);
    }
  }

  async function removeSlideMapping(index) {
    setSavingSlides(true);
    setSlideError("");
    const remaining = slideEvents
      .filter((_, eventIndex) => eventIndex !== index)
      .map((item) => ({
        slide_number: item.slide_number,
        start_time: item.start_time,
        end_time: item.end_time,
        confidence: item.confidence,
      }));
    try {
      const response = await apiFetch(`${apiUrl}/lectures/${id}/slides`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(remaining),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Slide mapping could not be removed.");
      }
      setSlideEvents(data);
    } catch (err) {
      setSlideError(err.message || "Slide mapping could not be removed.");
    } finally {
      setSavingSlides(false);
    }
  }

  async function detectSlideMappings() {
    setDetectingSlides(true);
    setSlideError("");
    try {
      const response = await apiFetch(`${apiUrl}/lectures/${id}/slides/detect`, {
        method: "POST",
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Automatic slide detection failed.");
      }
      setSlideEvents(data);
    } catch (err) {
      setSlideError(err.message || "Automatic slide detection failed.");
    } finally {
      setDetectingSlides(false);
    }
  }

  async function detectVisualSlideMappings() {
    setDetectingVisualSlides(true);
    setSlideError("");
    try {
      const response = await apiFetch(
        `${apiUrl}/lectures/${id}/slides/detect-visual`,
        { method: "POST" }
      );
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Visual slide detection failed.");
      }
      setSlideEvents(data);
    } catch (err) {
      setSlideError(err.message || "Visual slide detection failed.");
    } finally {
      setDetectingVisualSlides(false);
    }
  }

  function checkQuizAnswers(event) {
    event.preventDefault();
    setQuizSubmitted(true);
  }

  function recordNextAudioChunk(socket, stream) {
    if (!liveRecordingRef.current || socket.readyState !== WebSocket.OPEN) {
      return;
    }

    const supportedType = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/mp4",
    ].find((type) => MediaRecorder.isTypeSupported(type));
    if (!supportedType) {
      setLiveError("This browser does not support a compatible audio format.");
      stopLiveTranscription();
      return;
    }

    const recorder = new MediaRecorder(stream, { mimeType: supportedType });
    const chunks = [];
    const startTime = (performance.now() - liveStartedAtRef.current) / 1000;
    liveRecorderRef.current = recorder;
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = async () => {
      if (liveTimerRef.current) window.clearTimeout(liveTimerRef.current);
      const endTime = (performance.now() - liveStartedAtRef.current) / 1000;
      const blob = new Blob(chunks, { type: recorder.mimeType || supportedType });
      if (blob.size > 0 && socket.readyState === WebSocket.OPEN) {
        socket.send(
          JSON.stringify({
            type: "audio_chunk",
            start_time: startTime,
            end_time: endTime,
            mime_type: blob.type,
          })
        );
        socket.send(await blob.arrayBuffer());
      }

      if (liveRecordingRef.current) {
        recordNextAudioChunk(socket, stream);
      } else {
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: "stop" }));
        }
        stream.getTracks().forEach((track) => track.stop());
      }
    };
    recorder.start();
    liveTimerRef.current = window.setTimeout(() => {
      if (recorder.state === "recording") recorder.stop();
    }, 5000);
  }

  async function startLiveTranscription() {
    setLiveError("");
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setLiveError("This browser does not support microphone recording.");
      return;
    }

    setLiveConnecting(true);
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const socketUrl = `${apiUrl.replace(/^http/, "ws").replace(/\/$/, "")}/live/transcription/${id}`;
      const socket = new WebSocket(socketUrl);
      liveRecordingRef.current = true;
      liveStreamRef.current = stream;
      liveSocketRef.current = socket;
      socket.onopen = () => {
        if (!liveRecordingRef.current) {
          socket.send(JSON.stringify({ type: "stop" }));
          return;
        }
        socket.send(
          JSON.stringify({
            type: "authenticate",
            token: getAuthToken(),
          })
        );
      };
      socket.onmessage = (event) => {
        const message = JSON.parse(event.data);
        if (message.type === "session_started") {
          setLiveConnecting(false);
          if (!liveRecordingRef.current) {
            socket.send(JSON.stringify({ type: "stop" }));
            return;
          }
          liveStartedAtRef.current = performance.now();
          setLiveActive(true);
          recordNextAudioChunk(socket, stream);
        } else if (message.type === "transcript") {
          setLiveSegments((previous) => [...previous, message]);
        } else if (message.type === "error") {
          setLiveConnecting(false);
          setLiveError(message.message);
        }
      };
      socket.onerror = () => {
        setLiveConnecting(false);
        setLiveError("Live transcription connection failed.");
      };
      socket.onclose = () => {
        liveRecordingRef.current = false;
        setLiveConnecting(false);
        setLiveActive(false);
        stream.getTracks().forEach((track) => track.stop());
      };
    } catch (err) {
      if (stream) stream.getTracks().forEach((track) => track.stop());
      setLiveConnecting(false);
      setLiveError(err.message || "Could not start microphone recording.");
    }
  }

  function stopLiveTranscription() {
    liveRecordingRef.current = false;
    if (liveTimerRef.current) window.clearTimeout(liveTimerRef.current);
    const recorder = liveRecorderRef.current;
    if (recorder && recorder.state === "recording") {
      recorder.stop();
    } else {
      const socket = liveSocketRef.current;
      if (socket?.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "stop" }));
      } else if (socket?.readyState === WebSocket.CONNECTING) {
        socket.close();
      }
      liveStreamRef.current?.getTracks().forEach((track) => track.stop());
    }
    setLiveActive(false);
  }

  useEffect(() => {
    if (!getAuthToken()) {
      router.replace("/login");
      return;
    }

    async function fetchLecture() {
      try {
        const response = await apiFetch(
          `${apiUrl}/lectures/${id}`
        );

        if (!response.ok) {
          throw new Error("Lecture not found.");
        }

        const data = await response.json();
        setLecture(data);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }

    if (id) {
      fetchLecture();
    }
  }, [id, router]);

  useEffect(() => {
    if (!lecture) return undefined;

    let active = true;
    const objectUrls = [];
    setVideoUrl("");
    setSlidesFileUrl("");
    setMediaError("");

    async function loadAsset(path, setUrl) {
      const assetPath = path
        .replaceAll("\\", "/")
        .replace(/^storage\//i, "")
        .replace(/^\/+/, "")
        .split("/")
        .map(encodeURIComponent)
        .join("/");
      try {
        const response = await apiFetch(`${apiUrl}/storage/${assetPath}`);
        if (!response.ok) throw new Error("Lecture media could not be loaded.");
        const objectUrl = URL.createObjectURL(await response.blob());
        objectUrls.push(objectUrl);
        if (active) setUrl(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      } catch (err) {
        if (active) setMediaError(err.message || "Lecture media could not be loaded.");
      }
    }

    if (lecture.video_path) loadAsset(lecture.video_path, setVideoUrl);
    if (lecture.slides_path) loadAsset(lecture.slides_path, setSlidesFileUrl);

    return () => {
      active = false;
      objectUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [lecture?.video_path, lecture?.slides_path]);

  useEffect(() => {
    if (
      !id ||
      !lecture ||
      !["queued", "processing"].includes(lecture.status)
    ) {
      return;
    }

    let active = true;
    async function refreshProcessingStatus() {
      try {
        const response = await apiFetch(`${apiUrl}/lectures/${id}`);
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Processing status could not be loaded.");
        }
        if (active) {
          setLecture(data);
          setProcessingError("");
        }
      } catch (err) {
        if (active) {
          setProcessingError(err.message || "Processing status could not be loaded.");
        }
      }
    }

    const intervalId = window.setInterval(refreshProcessingStatus, 2000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [apiUrl, id, lecture?.status]);

  useEffect(() => () => {
    liveRecordingRef.current = false;
    if (liveTimerRef.current) window.clearTimeout(liveTimerRef.current);
    if (liveRecorderRef.current?.state === "recording") {
      liveRecorderRef.current.stop();
    }
    liveStreamRef.current?.getTracks().forEach((track) => track.stop());
    const socket = liveSocketRef.current;
    if (socket && socket.readyState < WebSocket.CLOSING) socket.close();
  }, []);

  useEffect(() => {
    async function fetchSlideEvents() {
      try {
        const response = await apiFetch(
          `${apiUrl}/lectures/${id}/slides`
        );

        if (!response.ok) {
          throw new Error("Slide events could not be loaded.");
        }

        setSlideEvents(await response.json());
      } catch (err) {
        setSlideError(err.message || "Slide events could not be loaded.");
      }
    }

    if (id && lecture && String(lecture.id) === String(id)) {
      fetchSlideEvents();
    }
  }, [apiUrl, id, lecture]);

  useEffect(() => {
    if (!lecture || String(lecture.id) !== String(id)) return;

    apiFetch(`${apiUrl}/lectures/${id}/notes`)
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Saved notes could not be loaded.");
        setNotes(data.notes);
      })
      .catch((err) => setNotesError(err.message));

    apiFetch(`${apiUrl}/lectures/${id}/quiz`)
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Saved quiz could not be loaded.");
        setQuiz(data.questions);
      })
      .catch((err) => setQuizError(err.message));

    apiFetch(`${apiUrl}/lectures/${id}/live-transcript`)
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Saved live transcript could not be loaded.");
        }
        setLiveSegments(data);
      })
      .catch((err) => setLiveError(err.message));
  }, [apiUrl, id, lecture]);

  function seekToTimestamp(seconds) {
    if (videoRef.current) {
      videoRef.current.currentTime = seconds;
      videoRef.current.play();
    } else if (lecture?.youtube_video_id && youtubeFrameRef.current?.contentWindow) {
      youtubeFrameRef.current.contentWindow.postMessage(
        JSON.stringify({
          event: "command",
          func: "seekTo",
          args: [seconds, true],
        }),
        "https://www.youtube-nocookie.com",
      );
      setCurrentTime(seconds);
    }
  }

const activeSegment = lecture?.segments?.find(
  (segment) =>
    currentTime >= Number(segment.start) &&
    currentTime <= Number(segment.end)
);

const activeSlideEvent = slideEvents.find((event) => {
  const isInsideStart = currentTime >= event.start_time;
  const isInsideEnd =
    event.end_time === null || currentTime <= event.end_time;
  return isInsideStart && isInsideEnd;
});
const quizScore = quiz.reduce(
  (score, item, index) =>
    score + (quizAnswers[index] === item.answer_index ? 1 : 0),
  0
);

const slidesUrl = slidesFileUrl
  ? `${slidesFileUrl}${activeSlideEvent ? `#page=${activeSlideEvent.slide_number}` : ""}`
  : "";

  if (loading) {
    return <main className="container">Loading lecture...</main>;
  }

  if (error) {
    return <main className="container">{error}</main>;
  }

  return (
    <main className="container">
      <p className="eyebrow">LECTURE WORKSPACE</p>

      <h1>{lecture.title}</h1>

      <p className="subtitle">
        Lecture ID: {lecture.id}
      </p>
      {["queued", "processing"].includes(lecture.status) && (
        <p className="notice" role="status">
          {lecture.status === "queued"
            ? "Lecture is queued for processing."
            : "Lecture is being processed: extracting audio and generating a transcript."}
        </p>
      )}
      {lecture.status === "failed" && (
        <div className="card" role="alert">
          <p>{lecture.transcript || "Lecture processing failed."}</p>
          <button
            type="button"
            onClick={retryLectureProcessing}
            disabled={retryingProcessing}
          >
            {retryingProcessing ? "Retrying..." : "Retry processing"}
          </button>
        </div>
      )}
      {processingError && (
        <p className="qa-error" role="alert">{processingError}</p>
      )}

      <section className="card">
        <h2>Lecture Video</h2>
        {mediaError && <p className="qa-error" role="alert">{mediaError}</p>}
        {lecture.youtube_video_id ? (
          <>
            <div className="youtube-lecture-embed">
              <iframe
                ref={youtubeFrameRef}
                src={`https://www.youtube-nocookie.com/embed/${encodeURIComponent(lecture.youtube_video_id)}?enablejsapi=1`}
                title={`${lecture.title} YouTube video`}
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                referrerPolicy="strict-origin-when-cross-origin"
                allowFullScreen
              />
            </div>
            <div className="youtube-lecture-actions">
              <a
                className="button-quiet"
                href={`https://www.youtube.com/watch?v=${encodeURIComponent(lecture.youtube_video_id)}`}
                target="_blank"
                rel="noopener noreferrer"
              >
                Open on YouTube if playback fails
              </a>
            </div>
          </>
        ) : videoUrl ? (
          <video
            ref={videoRef}
            controls
            width="100%"
            onTimeUpdate={(e) => setCurrentTime(e.target.currentTime)}
            style={{ borderRadius: "12px", marginTop: "15px" }}
          >
            <source src={videoUrl} type="video/mp4" />
            Your browser does not support video playback.
          </video>
        ) : (
          <p className="notice">The lecture video is not available.</p>
        )}
      </section>

      <section className="card">
        <h2>Lecture Slides</h2>
        {mediaError && <p className="qa-error" role="alert">{mediaError}</p>}
        {slideError && <p className="qa-error" role="alert">{slideError}</p>}
        {!lecture.slides_path ? (
          <p className="notice">
            No PDF slides were added. Slides are optional; add a PDF to use slide
            matching and PDF-based Q&amp;A.
          </p>
        ) : (
          <>
            {activeSlideEvent && (
              <p style={{ color: "#8f9aaa", marginBottom: "12px" }}>
                Active slide: {activeSlideEvent.slide_number}
              </p>
            )}
            <button
              type="button"
              onClick={detectSlideMappings}
              disabled={
                !lecture.segments?.length ||
                detectingSlides ||
                detectingVisualSlides ||
                savingSlides
              }
            >
              {detectingSlides ? "Detecting slides..." : "Detect mappings automatically"}
            </button>
            <button
              type="button"
              onClick={detectVisualSlideMappings}
              disabled={
                !lecture.video_path ||
                !!lecture.youtube_video_id ||
                detectingSlides ||
                detectingVisualSlides ||
                savingSlides
              }
            >
              {detectingVisualSlides
                ? "Comparing video frames..."
                : "Detect slides from video frames"}
            </button>
            {lecture.youtube_video_id && (
              <p className="notice">
                Frame-based slide detection is available for uploaded video files.
              </p>
            )}
            <form className="slide-mapping-form" onSubmit={saveSlideMapping}>
              <label>
                Slide
                <input
                  type="number"
                  min="1"
                  step="1"
                  required
                  value={slideDraft.slideNumber}
                  onChange={(event) =>
                    setSlideDraft((previous) => ({
                      ...previous,
                      slideNumber: event.target.value,
                    }))
                  }
                />
              </label>
              <label>
                Start (seconds)
                <input
                  type="number"
                  min="0"
                  step="0.1"
                  required
                  value={slideDraft.startTime}
                  onChange={(event) =>
                    setSlideDraft((previous) => ({
                      ...previous,
                      startTime: event.target.value,
                    }))
                  }
                />
              </label>
              <label>
                End (optional)
                <input
                  type="number"
                  min="0"
                  step="0.1"
                  value={slideDraft.endTime}
                  onChange={(event) =>
                    setSlideDraft((previous) => ({
                      ...previous,
                      endTime: event.target.value,
                    }))
                  }
                />
              </label>
              <button type="submit" disabled={savingSlides}>
                {savingSlides ? "Saving..." : "Add mapping"}
              </button>
            </form>
            {slideEvents.length > 0 && (
              <div className="slide-mappings">
                {slideEvents.map((item, index) => (
                  <div className="slide-mapping-row" key={item.id || `${item.start_time}-${index}`}>
                    <button
                      type="button"
                      className="slide-mapping-seek"
                      onClick={() => seekToTimestamp(item.start_time)}
                    >
                      Slide {item.slide_number}: {item.start_time}s
                      {item.end_time === null ? " onward" : `–${item.end_time}s`}
                      {item.confidence !== null &&
                        item.confidence !== undefined &&
                        ` (${Math.round(item.confidence * 100)}% match)`}
                    </button>
                    <button
                      type="button"
                      disabled={savingSlides}
                      onClick={() => removeSlideMapping(index)}
                      aria-label={`Remove slide ${item.slide_number} mapping`}
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            )}
            {slidesUrl ? (
              <>
                <a
                  className="button"
                  href={slidesUrl}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open PDF in new tab
                </a>
                <iframe
                  src={slidesUrl}
                  width="100%"
                  height="600px"
                  style={{ border: "none", borderRadius: "12px", marginTop: "16px" }}
                  title="Lecture Slides"
                />
              </>
            ) : (
              <p className="notice">Slides are loading or unavailable.</p>
            )}
          </>
        )}
      </section>

<section className="card">
  <h2>Ask about this lecture</h2>
  {!lecture.segments?.length && !lecture.transcript && !lecture.slides_path && (
    <p className="notice">
      {["queued", "processing"].includes(lecture.status)
        ? "Ask will have the lecture transcript once processing finishes."
        : "Ask uses the lecture transcript or PDF slides with selectable text."}
    </p>
  )}
  {lecture.youtube_video_id && lecture.status === "uploaded" &&
    !lecture.segments?.length && !lecture.transcript && (
    <button type="button" onClick={retryLectureProcessing} disabled={retryingProcessing}>
      {retryingProcessing ? "Starting..." : "Generate transcript"}
    </button>
  )}
  {lecture.youtube_video_id && !lecture.segments?.length &&
    (lecture.status === "failed" || (lecture.status === "uploaded" && !lecture.transcript)) && (
    <form className="qa-form caption-form" onSubmit={addCaptions}>
      <label className="caption-picker">
        <input
          aria-label="Choose YouTube captions (SRT or VTT)"
          className="upload-file-input"
          type="file"
          name="captions"
          accept=".srt,.vtt"
          onChange={(event) => {
            setCaptionFilename(event.target.files[0]?.name ?? "");
            setCaptionError("");
          }}
          disabled={uploadingCaptions}
          required
        />
        <span className="caption-picker-copy">
          <strong>{captionFilename || "YouTube captions"}</strong>
          <small>SRT or VTT · up to 5 MB</small>
        </span>
        <span className="upload-file-action" aria-hidden="true">
          {captionFilename ? "Change file" : "Choose file"}
        </span>
      </label>
      <button type="submit" disabled={uploadingCaptions}>
        {uploadingCaptions ? "Adding captions..." : "Add captions"}
      </button>
    </form>
  )}
  {captionError && <p className="qa-error" role="alert">{captionError}</p>}
  <form className="qa-form" onSubmit={askQuestion}>
    <input
      aria-label="Question about this lecture"
      value={question}
      onChange={(event) => setQuestion(event.target.value)}
      placeholder="Ask a question about the lecture transcript or PDF"
      minLength={3}
      maxLength={1000}
      required
    />
    <button
      type="submit"
      disabled={asking || uploadingCaptions}
    >
      {asking ? "Thinking..." : "Ask"}
    </button>
  </form>
  {questionError && <p className="qa-error" role="alert">{questionError}</p>}
  {answer && (
    <div className="qa-answer" aria-live="polite">
      <h3 className="qa-answer-heading">{answer.heading || "Answer"}</h3>
      <p className="qa-main-point">
        <strong>Main point:</strong> {answer.main_point || answer.answer}
      </p>
      {answer.key_points?.length > 0 && (
        <div className="qa-key-points">
          <h4>Key points</h4>
          <ul>
            {answer.key_points.map((point, index) => (
              <li key={index}>{point}</li>
            ))}
          </ul>
        </div>
      )}
      {answer.slide_source && (
        <button
          className="qa-source"
          type="button"
          onClick={() => seekToTimestamp(answer.slide_source.start_time)}
        >
          Slide {answer.slide_source.slide_number}
          {answer.slide_source.text
            ? ` — ${answer.slide_source.text.slice(0, 300)}`
            : " — No selectable text; answer uses transcript context"}
        </button>
      )}
      {(answer.pdf_sources || []).map((source, index) => (
        <a
          className="qa-source"
          href={`${slidesUrl.split("#")[0]}#page=${source.page_number}`}
          key={`${source.page_number}-${index}`}
          target="_blank"
          rel="noreferrer"
        >
          PDF page {source.page_number} — {source.text.slice(0, 300)}
        </a>
      ))}
      {answer.sources.map((source, index) => (
        <button
          className="qa-source"
          key={`${source.start}-${index}`}
          type="button"
          onClick={() => seekToTimestamp(source.start)}
        >
          {Math.floor(source.start / 60).toString().padStart(2, "0")}:
          {Math.floor(source.start % 60).toString().padStart(2, "0")} — {source.text}
        </button>
      ))}
    </div>
  )}
</section>

<section className="card">
  <h2>Timestamped notes</h2>
  <button
    type="button"
    onClick={generateLectureNotes}
    disabled={generatingNotes || !lecture.segments?.length}
  >
    {generatingNotes ? "Generating notes..." : "Generate notes"}
  </button>
  {notesError && <p className="qa-error" role="alert">{notesError}</p>}
  {notes.map((note, index) => (
    <button
      className="qa-source"
      key={`${note.start}-${index}`}
      type="button"
      onClick={() => seekToTimestamp(note.start)}
    >
      {Math.floor(note.start / 60).toString().padStart(2, "0")}:
      {Math.floor(note.start % 60).toString().padStart(2, "0")} — {note.text}
    </button>
  ))}
</section>

<section className="card">
  <h2>Lecture quiz</h2>
  <button
    type="button"
    onClick={generateLectureQuiz}
    disabled={generatingQuiz || !lecture.segments?.length}
  >
    {generatingQuiz ? "Generating quiz..." : "Generate quiz"}
  </button>
  {quizError && <p className="qa-error" role="alert">{quizError}</p>}
  {quiz.length > 0 && (
    <form className="quiz-form" onSubmit={checkQuizAnswers}>
      {quiz.map((item, questionIndex) => (
        <fieldset className="quiz-question" key={`${item.start}-${questionIndex}`}>
          <legend>{questionIndex + 1}. {item.question}</legend>
          {item.options.map((option, optionIndex) => {
            const isCorrect = optionIndex === item.answer_index;
            const isSelected = quizAnswers[questionIndex] === optionIndex;
            const optionClass = quizSubmitted
              ? isCorrect
                ? "quiz-option correct"
                : isSelected
                  ? "quiz-option incorrect"
                  : "quiz-option"
              : "quiz-option";
            return (
              <label className={optionClass} key={optionIndex}>
                <input
                  type="radio"
                  name={`quiz-${questionIndex}`}
                  value={optionIndex}
                  checked={isSelected}
                  disabled={quizSubmitted}
                  onChange={() =>
                    setQuizAnswers((previous) => ({
                      ...previous,
                      [questionIndex]: optionIndex,
                    }))
                  }
                />
                {option}
              </label>
            );
          })}
          {quizSubmitted && (
            <>
              <p>{item.explanation}</p>
              <button
                className="qa-source"
                type="button"
                onClick={() => seekToTimestamp(item.start)}
              >
                Review at {Math.floor(item.start / 60).toString().padStart(2, "0")}:
                {Math.floor(item.start % 60).toString().padStart(2, "0")}
              </button>
            </>
          )}
        </fieldset>
      ))}
      {!quizSubmitted ? (
        <button
          type="submit"
          disabled={quiz.some((_, index) => quizAnswers[index] === undefined)}
        >
          Check answers
        </button>
      ) : (
        <p className="quiz-score" role="status">
          Score: {quizScore} / {quiz.length}
        </p>
      )}
    </form>
  )}
</section>

      
<section className="card">
  <h2>Timestamped Transcript</h2>

  {lecture.segments && lecture.segments.length > 0 ? (
    lecture.segments.map((segment, index) => (
      <div
        key={index}
        onClick={() => seekToTimestamp(segment.start)}
        style={{
  display: "flex",
  gap: "15px",
  padding: "14px 10px",
  borderBottom: "1px solid #252b36",
  cursor: "pointer",
  background:
    activeSegment === segment
      ? "#252b36"
      : "transparent",
  borderRadius: "8px",
}}
      >
        <span style={{ color: "#8f9aaa", minWidth: "65px" }}>
          {Math.floor(segment.start / 60)
            .toString()
            .padStart(2, "0")}:
          {Math.floor(segment.start % 60)
            .toString()
            .padStart(2, "0")}
        </span>

        <p style={{ margin: 0 }}>{segment.text}</p>
      </div>
    ))
  ) : (
    <p>{lecture.transcript || "No transcript available."}</p>
  )}
</section>

<section className="card">
  <h2>Live microphone transcription</h2>
  <p className="notice">
    Audio is recorded in short chunks and sent to the configured Groq service for transcription.
  </p>
  <button
    type="button"
    onClick={liveActive ? stopLiveTranscription : startLiveTranscription}
    disabled={liveConnecting}
  >
    {liveConnecting
      ? "Connecting..."
      : liveActive
        ? "Stop transcription"
        : "Start microphone"}
  </button>
  {liveError && <p className="qa-error" role="alert">{liveError}</p>}
  <div className="live-transcript" aria-live="polite">
    {liveSegments.map((segment, index) => (
      <p key={`${segment.start_time}-${index}`}>
        <time>
          {Math.floor(segment.start_time / 60).toString().padStart(2, "0")}:
          {Math.floor(segment.start_time % 60).toString().padStart(2, "0")}
        </time>{" "}
        {segment.text || "No speech detected in this chunk."}
      </p>
    ))}
  </div>
</section>

    </main>
  );
}
