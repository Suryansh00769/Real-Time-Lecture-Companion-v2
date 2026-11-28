
"use client";

import { useEffect, useState, useRef } from "react";
import { useParams } from "next/navigation";

export default function LecturePage() {
  const params = useParams();
  const id = params.id;

  const [lecture, setLecture] = useState(null);
const [loading, setLoading] = useState(true);
const [error, setError] = useState("");
const [currentTime, setCurrentTime] = useState(0);
const videoRef = useRef(null);

  useEffect(() => {
    async function fetchLecture() {
      try {
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/lectures/${id}`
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
  }, [id]);

    const videoUrl = lecture
    ? `${process.env.NEXT_PUBLIC_API_URL}/${lecture.video_path.replaceAll("\\", "/")}`
    : "";

    function seekToTimestamp(seconds) {
  if (videoRef.current) {
    videoRef.current.currentTime = seconds;
    videoRef.current.play();
  }
} 

const activeSegment = lecture?.segments?.find(
  (segment) =>
    currentTime >= segment.start && currentTime <= segment.end
);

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

      <section className="card">
  <h2>Lecture Video</h2>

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
</section>

<section className="card">
  <h2>Lecture Slides</h2>

  <iframe
    src={`${process.env.NEXT_PUBLIC_API_URL}/${lecture.slides_path.replaceAll("\\", "/")}`}
    width="100%"
    height="600px"
    style={{ border: "none", borderRadius: "12px" }}
    title="Lecture Slides"
  />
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
    activeSegment?.id === segment.id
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

    </main>
  );
}
