
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch, apiUrl, getAuthToken } from "../lib/api";

function isYouTubeUrl(value) {
  try {
    return [
      "youtube.com",
      "www.youtube.com",
      "m.youtube.com",
      "music.youtube.com",
      "youtu.be",
      "www.youtu.be",
      "youtube-nocookie.com",
      "www.youtube-nocookie.com",
    ].includes(new URL(value).hostname.toLowerCase());
  } catch {
    return false;
  }
}

export default function UploadPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("");
  const [video, setVideo] = useState(null);
  const [videoLink, setVideoLink] = useState("");
  const [slides, setSlides] = useState(null);
  const [sourceMode, setSourceMode] = useState("file");
  const [googleConnected, setGoogleConnected] = useState(false);
  const [googleStatusLoading, setGoogleStatusLoading] = useState(true);
  const [googleConnecting, setGoogleConnecting] = useState(false);
  const [googleMessage, setGoogleMessage] = useState("");

  useEffect(() => {
    if (!getAuthToken()) router.replace("/login");
  }, [router]);

  useEffect(() => {
    if (!getAuthToken()) return undefined;

    let active = true;
    async function loadGoogleStatus() {
      try {
        const response = await apiFetch(`${apiUrl}/providers/google/status`);
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Google connection status could not be loaded.");
        }
        if (active) setGoogleConnected(data.connected);
      } catch (err) {
        if (active) setGoogleMessage(err.message || "Google connection status could not be loaded.");
      } finally {
        if (active) setGoogleStatusLoading(false);
      }
    }

    loadGoogleStatus();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!result?.id || !["queued", "processing"].includes(result.status)) {
      return;
    }

    let active = true;
    async function refreshStatus() {
      try {
        const response = await apiFetch(`${apiUrl}/lectures/${result.id}`);
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Processing status could not be loaded.");
        }
        if (active) setResult(data);
      } catch (err) {
        if (active) setError(err.message || "Processing status could not be loaded.");
      }
    }

    const intervalId = window.setInterval(refreshStatus, 2000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [result?.id, result?.status]);

  async function handleUpload(e) {
    e.preventDefault();

    if (!title.trim() || !video) {
      setError("Please provide a title and video.");
      return;
    }
    if (title.trim().length > 200) {
      setError("Lecture title must be 200 characters or fewer.");
      return;
    }
    if (video.size > 500 * 1024 * 1024) {
      setError("Lecture video must be 500 MB or smaller.");
      return;
    }
    if (slides && slides.size > 50 * 1024 * 1024) {
      setError("Presentation PDF must be 50 MB or smaller.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const formData = new FormData();
      formData.append("title", title);
      formData.append("video", video);
      if (slides) formData.append("slides", slides);

      const response = await apiFetch(
        `${apiUrl}/lectures/upload`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Upload failed.");
      }

      setResult(data);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  async function handleLinkUpload(e) {
    e.preventDefault();

    if (!title.trim() || !videoLink.trim()) {
      setError("Please provide a title and video link.");
      return;
    }
    if (title.trim().length > 200) {
      setError("Lecture title must be 200 characters or fewer.");
      return;
    }
    if (slides && slides.size > 50 * 1024 * 1024) {
      setError("Presentation PDF must be 50 MB or smaller.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const formData = new FormData();
      formData.append("title", title);
      formData.append("source_url", videoLink.trim());
      if (slides) formData.append("slides", slides);

      const response = await apiFetch(`${apiUrl}/lectures/upload-link`, {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Could not add the linked lecture.");
      }
      setResult(data);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  async function connectGoogle() {
    setGoogleConnecting(true);
    setGoogleMessage("");
    try {
      const response = await apiFetch(`${apiUrl}/providers/google/connect`, {
        method: "POST",
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Could not start Google sign-in.");
      }
      window.location.assign(data.authorization_url);
    } catch (err) {
      setGoogleMessage(err.message || "Could not start Google sign-in.");
      setGoogleConnecting(false);
    }
  }

  const youtubeLink = isYouTubeUrl(videoLink);

  return (
    <main className="container upload-container">
      <section className="upload-hero">
        <div className="upload-hero-copy">
          <p className="eyebrow">TURN CLASS TIME INTO CONTEXT</p>
          <h1>
            Bring your lecture
            <span className="title-accent"> into focus.</span>
          </h1>
          <p className="subtitle">
            Add a recording, then attach slides if you have them. Keep the
            important ideas together and easy to revisit.
          </p>
          <div className="upload-hero-points">
            <span><i aria-hidden="true" /> MP4 / WebM, YouTube, or Drive</span>
            <span><i aria-hidden="true" /> Optional PDF slides</span>
            <span><i aria-hidden="true" /> Private workspace</span>
          </div>
        </div>

        <div className="upload-visual" aria-hidden="true">
          <div className="upload-visual-orbit" />
          <div className="upload-visual-core">
            <svg viewBox="0 0 100 100" fill="none">
              <circle cx="50" cy="50" r="37" fill="url(#upload-play-gradient)" />
              <circle cx="50" cy="50" r="36.5" stroke="rgba(255,255,255,0.42)" />
              <path d="M45 37.5v25L65 50 45 37.5Z" fill="#FFF" />
              <defs>
                <linearGradient id="upload-play-gradient" x1="15" y1="15" x2="85" y2="85" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#C4B5FD" />
                  <stop offset="1" stopColor="#65E5C1" />
                </linearGradient>
              </defs>
            </svg>
          </div>
          <div className="upload-visual-file upload-visual-video">
            <span className="upload-visual-file-icon">
              <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M5 3.5v9l7-4.5-7-4.5Z" fill="currentColor" />
              </svg>
            </span>
            <span><strong>MP4 VIDEO</strong><small>Lecture recording</small></span>
          </div>
          <div className="upload-visual-file upload-visual-pdf">
            <span className="upload-visual-file-icon">PDF</span>
            <span><strong>SLIDE DECK</strong><small>Presentation notes</small></span>
          </div>
        </div>
      </section>

      <div className="upload-workspace">
        <section className="card upload-panel">
          <div className="upload-panel-heading">
            <span className="upload-step-number">01</span>
            <div>
              <p className="eyebrow">START HERE</p>
              <h2>Add your lecture materials</h2>
              <p>Add a video and include PDF slides if you have them.</p>
            </div>
          </div>

          <div className="upload-source-toggle" role="group" aria-label="Choose a video source">
            <button
              type="button"
              aria-pressed={sourceMode === "file"}
              className={sourceMode === "file" ? "active" : ""}
              onClick={() => {
                setSourceMode("file");
                setError("");
              }}
            >
              <span className="upload-source-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none">
                  <path d="M12 15V4m0 0L8 8m4-4 4 4M5 14v5h14v-5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <span className="upload-source-copy">
                <strong>Upload a video</strong>
                <small>Choose a file from your device</small>
              </span>
              <span className="upload-source-check" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none">
                  <path d="m3.5 8 3 3 6-6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
            </button>
            <button
              type="button"
              aria-pressed={sourceMode === "link"}
              className={sourceMode === "link" ? "active" : ""}
              onClick={() => {
                setSourceMode("link");
                setError("");
              }}
            >
              <span className="upload-source-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none">
                  <path d="M10 13a5 5 0 0 0 7.07 0l2-2a5 5 0 0 0-7.07-7.07l-1.28 1.28M14 11a5 5 0 0 0-7.07 0l-2 2A5 5 0 0 0 12 20.07l1.28-1.28" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <span className="upload-source-copy">
                <strong>Paste a video link</strong>
                <small>Direct video links, YouTube, or Google Drive</small>
              </span>
              <span className="upload-source-check" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none">
                  <path d="m3.5 8 3 3 6-6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
            </button>
          </div>

          <form
            className="upload-form"
            onSubmit={sourceMode === "file" ? handleUpload : handleLinkUpload}
          >
            <label htmlFor="lecture-title">Lecture title</label>
            <input
              id="lecture-title"
              type="text"
              placeholder="e.g. Introduction to Biology"
              value={title}
              maxLength={200}
              required
              onChange={(e) => setTitle(e.target.value)}
            />

            {sourceMode === "link" && (
              <div className="upload-link-field">
                <label htmlFor="lecture-video-link">Video link</label>
                <input
                  id="lecture-video-link"
                  type="url"
                  placeholder="MP4/WebM, YouTube, or Google Drive link"
                  value={videoLink}
                  required
                  onChange={(e) => setVideoLink(e.target.value)}
                />
                <small>
                  Supports public MP4/WebM links, YouTube, and Google Drive
                  video files. Connect Google to access Drive and captions for
                  videos you manage.
                </small>
                {youtubeLink && (
                  <small className="upload-link-note">
                    YouTube playback works for public videos. Transcript tools
                    are available when your connected Google account can edit
                    that video and captions are available.
                  </small>
                )}
                <div className="upload-google-connect">
                  <div>
                    <strong>
                      {googleStatusLoading
                        ? "Checking Google connection..."
                        : googleConnected
                          ? "Google account connected"
                          : "Connect Google"}
                    </strong>
                    <small>Required for Drive imports and managed YouTube captions.</small>
                  </div>
                  <button
                    className="button-quiet"
                    type="button"
                    onClick={connectGoogle}
                    disabled={googleConnecting || googleStatusLoading}
                  >
                    {googleConnecting ? "Connecting..." : googleConnected ? "Reconnect" : "Connect"}
                  </button>
                </div>
                {googleMessage && (
                  <small className="upload-google-message" role="status">
                    {googleMessage}
                  </small>
                )}
              </div>
            )}

            <div className={`upload-file-grid ${sourceMode === "link" ? "upload-file-grid-single" : ""}`}>
              {sourceMode === "file" && (
                <div className="upload-file-field">
                  <p id="lecture-video-label" className="upload-file-field-label">
                    Lecture video
                  </p>
                  <label className="upload-file-dropzone">
                    <input
                      id="lecture-video"
                      className="upload-file-input"
                      type="file"
                      accept="video/mp4,video/webm,video/*"
                      aria-labelledby="lecture-video-label"
                      required
                      onChange={(e) => setVideo(e.target.files[0])}
                    />
                    <span className="upload-file-glyph" aria-hidden="true">
                      <svg viewBox="0 0 24 24" fill="none">
                        <rect x="3" y="5" width="18" height="14" rx="3" stroke="currentColor" strokeWidth="1.6" />
                        <path d="m10 9 5 3-5 3V9Z" fill="currentColor" />
                      </svg>
                    </span>
                    <span className="upload-file-copy">
                      <strong>{video ? video.name : "Choose a video"}</strong>
                      <small>
                        {video
                          ? `${(video.size / 1024 / 1024).toFixed(1)} MB selected`
                          : "MP4 or WebM video · up to 500 MB"}
                      </small>
                    </span>
                    <span className="upload-file-action">{video ? "Change" : "Browse"}</span>
                  </label>
                </div>
              )}
              <div className="upload-file-field">
                <p id="lecture-slides-label" className="upload-file-field-label">
                  Presentation slides <span>Optional</span>
                </p>
                <label className="upload-file-dropzone">
                  <input
                    id="lecture-slides"
                    className="upload-file-input"
                    type="file"
                    accept=".pdf,application/pdf"
                    aria-labelledby="lecture-slides-label"
                    onChange={(e) => setSlides(e.target.files[0])}
                  />
                  <span className="upload-file-glyph upload-file-glyph-pdf" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none">
                      <path d="M6 3.75h8l4 4v12.5H6V3.75Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
                      <path d="M14 3.75v4h4M8.5 14h7m-7 3h7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                    </svg>
                  </span>
                  <span className="upload-file-copy">
                    <strong>{slides ? slides.name : "Choose a slide deck"}</strong>
                    <small>
                      {slides
                        ? `${(slides.size / 1024 / 1024).toFixed(1)} MB selected`
                        : "Optional PDF · up to 50 MB"}
                    </small>
                  </span>
                  <span className="upload-file-action">{slides ? "Change" : "Browse"}</span>
                </label>
              </div>
            </div>

            <button type="submit" disabled={loading}>
              {loading
                ? sourceMode === "link" ? "Adding lecture..." : "Uploading..."
                : sourceMode === "link" ? "Add linked lecture" : "Upload Lecture"}
              <span aria-hidden="true">→</span>
            </button>
            {error && <p className="qa-error" role="alert">{error}</p>}

            {result && (
              <div className="card upload-result">
                <h2>
                  {result.status === "queued" || result.status === "processing"
                    ? "Processing lecture"
                    : result.status === "failed"
                      ? "Processing failed"
                      : "Upload complete"}
                </h2>
                <p>Lecture ID: {result.id}</p>
                <p className="notice" role="status">
                  Status: {result.status}
                  {result.status === "queued" && " — waiting to start"}
                  {result.status === "processing" && " — extracting audio and transcribing"}
                  {result.status === "failed" && " — open the workspace to retry"}
                </p>
                {result.warning && (
                  <p className="notice" role="status">{result.warning}</p>
                )}
                <Link className="button" href={`/lectures/${result.id}`}>
                  Open Lecture
                </Link>
                {result.transcript && (
                  <>
                    <h3>Transcript</h3>
                    <p>{result.transcript}</p>
                  </>
                )}
              </div>
            )}
          </form>
        </section>

        <aside className="card upload-guide">
          <p className="eyebrow">A QUICK GUIDE</p>
          <h2>Everything in sync.</h2>
          <p className="upload-guide-intro">
            Your lecture becomes one searchable study space.
          </p>
          <ol className="upload-guide-list">
            <li>
              <span>1</span>
              <div><strong>Name it</strong><small>Choose a title you will recognize.</small></div>
            </li>
            <li>
              <span>2</span>
              <div><strong>Add the recording</strong><small>Upload a video or paste a supported link.</small></div>
            </li>
            <li>
              <span>3</span>
              <div><strong>Add slides if available</strong><small>A PDF enables slide matching and slide-based Q&amp;A.</small></div>
            </li>
          </ol>
          <div className="upload-guide-note">
            <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="m10 2 2.1 5.9L18 10l-5.9 2.1L10 18l-2.1-5.9L2 10l5.9-2.1L10 2Z" fill="currentColor" />
            </svg>
            Your files stay together in your private library.
          </div>
        </aside>
      </div>
    </main>
  );
}
