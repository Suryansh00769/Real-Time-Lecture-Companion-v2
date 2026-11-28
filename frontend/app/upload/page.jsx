
"use client";

import { useState } from "react";

export default function UploadPage() {

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  async function handleUpload(e) {
    e.preventDefault();

    if (!title || !video || !slides) {
      setError("Please provide a title, video, and PDF slides.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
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

  const [title, setTitle] = useState("");
  const [video, setVideo] = useState(null);
  const [slides, setSlides] = useState(null);

  return (
    <main className="container">
      <section className="hero">
        <p className="eyebrow">LECTURE COMPANION</p>

        <h1>Upload Your Lecture</h1>

        <p className="subtitle">
          Upload your lecture recording and presentation slides
          to begin your learning experience.
        </p>

        <div className="card">
          <form className="upload-form" onSubmit={handleUpload}>
            <label>Lecture Title</label>
            <input
              type="text"
              placeholder="Enter lecture title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />

            <label>Lecture Video (MP4)</label>
            <input
              type="file"
              accept="video/mp4,video/*"
              onChange={(e) => setVideo(e.target.files[0])}
            />

            <label>Presentation Slides (PDF)</label>
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => setSlides(e.target.files[0])}
            />

            <button type="submit" disabled={loading}>
            {loading ? "Uploading..." : "Upload Lecture"}
            </button>
            {error && <p style={{ color: "#ff6b6b" }}>{error}</p>}

            {result && (
            <div className="card">
            <h2>Upload Successful!</h2>
            <p>Lecture ID: {result.id}</p>
            <h3>Transcript</h3>
            <p>{result.transcript}</p>
            </div>
            )}
          </form>
        </div>
      </section>
    </main>
  );
}
