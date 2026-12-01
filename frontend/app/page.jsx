"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch, apiUrl, getAuthToken } from "./lib/api";

export default function Home() {
  const router = useRouter();
  const [lectures, setLectures] = useState([]);
  const [libraryError, setLibraryError] = useState("");
  const [loadingLectures, setLoadingLectures] = useState(true);

  useEffect(() => {
    if (!getAuthToken()) {
      router.replace("/login");
      return;
    }

    async function fetchLectures() {
      try {
        const response = await apiFetch(`${apiUrl}/lectures`);
        if (!response.ok) throw new Error("The lecture library could not be loaded.");
        setLectures(await response.json());
      } catch (err) {
        setLibraryError(err.message);
      } finally {
        setLoadingLectures(false);
      }
    }

    fetchLectures();
  }, [router]);

  return (
    <main className="container dashboard-container">
      <section className="dashboard-hero card">
        <div className="dashboard-hero-copy">
          <p className="eyebrow">YOUR PERSONAL STUDY SPACE</p>
          <h1>
            Your learning,
            <span className="title-accent"> in one place.</span>
          </h1>
          <p className="subtitle">
            Revisit key moments, connect recordings with slides, and keep
            moving forward at your own pace.
          </p>
          <div className="hero-actions">
            <Link className="button" href="/upload">
              Add a lecture <span aria-hidden="true">→</span>
            </Link>
            <Link className="button button-secondary" href="/demo">Explore the demo</Link>
          </div>
        </div>

        <div className="dashboard-art" aria-hidden="true">
          <div className="dashboard-art-orbit" />
          <div className="dashboard-book-plate">
            <svg viewBox="0 0 120 90" fill="none">
              <defs>
                <linearGradient id="dashboard-book-gradient" x1="13" y1="20" x2="107" y2="73" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#C4B5FD" />
                  <stop offset="1" stopColor="#65E5C1" />
                </linearGradient>
              </defs>
              <path
                d="M13 22c16-7 32-5 47 5v48c-15-11-31-13-47-8V22Z"
                fill="rgba(196, 181, 253, 0.12)"
                stroke="url(#dashboard-book-gradient)"
                strokeWidth="2.5"
                strokeLinejoin="round"
              />
              <path
                d="M107 22c-16-7-32-5-47 5v48c15-11 31-13 47-8V22Z"
                fill="rgba(101, 229, 193, 0.11)"
                stroke="url(#dashboard-book-gradient)"
                strokeWidth="2.5"
                strokeLinejoin="round"
              />
              <path
                d="M60 27v48M23 34c10-2 20 0 29 5m-29 7c10-2 20 0 29 5m44-17c-10-2-20 0-29 5m29 7c-10-2-20 0-29 5"
                stroke="#F4F2FF"
                strokeOpacity="0.74"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
          </div>
          <div className="dashboard-float-card dashboard-note-top">
            <span className="dashboard-note-icon">01</span>
            <span className="dashboard-note-copy">
              <strong>Lecture notes</strong>
              <small>Ideas, connected</small>
            </span>
          </div>
          <div className="dashboard-float-card dashboard-note-bottom">
            <span className="dashboard-wave">
              <i />
              <i />
              <i />
              <i />
              <i />
            </span>
            <span className="dashboard-note-copy">
              <strong>Stay in context</strong>
              <small>Return to key moments</small>
            </span>
          </div>
        </div>
      </section>

      <section className="card library-card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">PICK UP WHERE YOU LEFT OFF</p>
            <h2>Your lecture library</h2>
          </div>
          <span className="library-count">
            {lectures.length} {lectures.length === 1 ? "lecture" : "lectures"}
          </span>
        </div>
        {libraryError && <p className="qa-error" role="alert">{libraryError}</p>}
        {loadingLectures && <p className="notice">Loading your library...</p>}
        {!loadingLectures && !libraryError && lectures.length === 0 && (
          <div className="empty-library">
            <span className="empty-library-icon" aria-hidden="true">＋</span>
            <p>Your library is ready for its first lecture.</p>
            <Link className="text-link" href="/upload">Upload a recording and slides →</Link>
          </div>
        )}
        {lectures.map((lecture) => (
          <Link
            className="lecture-library-item"
            href={`/lectures/${lecture.id}`}
            key={lecture.id}
          >
            <span>
              <strong>{lecture.title}</strong>
              <small className={`lecture-status status-${lecture.status}`}>
                <span className="status-dot" />
                {lecture.status}
              </small>
            </span>
            <span className="lecture-open" aria-hidden="true">Open <span>→</span></span>
          </Link>
        ))}
      </section>

      <section className="dashboard-features" aria-label="Study features">
        <div className="dashboard-feature-heading">
          <div>
            <p className="eyebrow">STUDY WITH CONTEXT</p>
            <h2>More than a place to store videos</h2>
          </div>
        </div>
        <div className="cards">
          <article className="card feature-card">
            <span className="feature-icon" aria-hidden="true">01</span>
            <h2>Everything in sync</h2>
            <p>Keep lecture recordings, transcripts, and slides connected.</p>
          </article>
          <article className="card feature-card">
            <span className="feature-icon" aria-hidden="true">02</span>
            <h2>Answers with context</h2>
            <p>Ask questions and jump back to the moment that matters.</p>
          </article>
          <article className="card feature-card">
            <span className="feature-icon" aria-hidden="true">03</span>
            <h2>Ready to review</h2>
            <p>Turn your lecture into timestamped notes and quick quizzes.</p>
          </article>
        </div>
      </section>
    </main>
  );
}
