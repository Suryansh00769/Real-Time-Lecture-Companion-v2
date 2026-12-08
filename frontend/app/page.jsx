"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import NamePrompt from "./components/name-prompt";
import { useRouter } from "next/navigation";
import { apiFetch, apiUrl, getAuthToken, getDisplayName, setDisplayName } from "./lib/api";

export default function Home() {
  const [query, setQuery] = useState("");
  const [name, setName] = useState(undefined);
  const libraryReady = name !== undefined && name !== "";
  const router = useRouter();
  const [lectures, setLectures] = useState([]);
  const [libraryError, setLibraryError] = useState("");
  const [loadingLectures, setLoadingLectures] = useState(true);

  useEffect(() => {
    if (!getAuthToken()) {
      router.replace("/login");
      return;
    }

    setName(getDisplayName());
  }, [router]);

  useEffect(() => {
    if (!libraryReady) return;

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
  }, [libraryReady]);

  function saveName(enteredName) {
    setDisplayName(enteredName);
    setName(enteredName);
  }

  if (name === undefined) return null;

  if (name === "") {
    return (
      <main className="container dashboard-container">
        <NamePrompt onContinue={saveName} />
      </main>
    );
  }

  const matches = lectures.filter((lecture) => lecture.title.toLowerCase().includes(query.trim().toLowerCase()));

  return (
    <main className="container dashboard-container">
      <section className="library-index" aria-labelledby="library-title">
        <div className="index-heading">
          <div>
            {name && <p className="subtitle" role="status">Welcome, {name}!</p>}
            <h1 id="library-title">Lecture library</h1>
          </div>
          <Link className="button" href="/upload">+ Add lecture</Link>
        </div>
        <div className="index-tools">
          <span aria-live="polite">{!loadingLectures && !libraryError && `${matches.length} ${matches.length === 1 ? "lecture" : "lectures"}`}</span>
          {lectures.length > 0 && <input type="search" aria-label="Find a lecture by title" placeholder="Find a lecture by title" value={query} onChange={(event) => setQuery(event.target.value)} />}
        </div>
        {libraryError && <p className="qa-error" role="alert">{libraryError}</p>}
        {loadingLectures && <p className="notice">Loading your library...</p>}
        {!loadingLectures && !libraryError && lectures.length === 0 && (
          <div className="empty-library">
            <h2>Your first lecture goes here.</h2>
            <p>Add a recording or paste a lecture link. You can attach slides too.</p>
          </div>
        )}
        {query && !matches.length && <p role="status">No matching lectures. <button className="button-quiet" onClick={() => setQuery("")}>Clear search</button></p>}
        {matches.map((lecture) => (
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

      <Link className="text-link" href="/demo">Explore a sample lecture &rarr;</Link>
    </main>
  );
}
