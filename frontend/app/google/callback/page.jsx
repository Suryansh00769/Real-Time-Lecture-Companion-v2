"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, apiUrl, getAuthToken } from "../../lib/api";

export default function GoogleCallbackPage() {
  const router = useRouter();
  const completion = useRef(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    if (!completion.current) {
      completion.current = (async () => {
        const params = new URLSearchParams(window.location.search);
        const code = params.get("code");
        const state = params.get("state");
        const providerError = params.get("error");
        window.history.replaceState(null, "", window.location.pathname);

        if (!getAuthToken()) {
          throw new Error(
            "Your Lecture Companion session expired. Sign in, then connect Google again."
          );
        }
        if (providerError) {
          throw new Error("Google sign-in was cancelled or denied.");
        }
        if (!code || !state) {
          throw new Error(
            "Google returned an incomplete sign-in response. Please try again."
          );
        }

        const response = await apiFetch(`${apiUrl}/providers/google/complete`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, state }),
        });
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Google connection could not be completed.");
        }
      })();
    }

    completion.current
      .then(() => {
        if (active) router.replace("/upload?google=connected");
      })
      .catch((err) => {
        if (active) {
          setError(err.message || "Google connection could not be completed.");
        }
      });

    return () => {
      active = false;
    };
  }, [router]);

  if (error) {
    return (
      <main className="container google-callback-page">
        <section className="card">
          <p className="eyebrow">GOOGLE CONNECTION</p>
          <h1>Connection not completed</h1>
          <p className="qa-error" role="alert">{error}</p>
          <a className="button" href="/upload">Return to upload</a>
        </section>
      </main>
    );
  }

  return (
    <main className="container google-callback-page">
      <section className="card" role="status">
        <p className="eyebrow">GOOGLE CONNECTION</p>
        <h1>Completing Google connection...</h1>
      </section>
    </main>
  );
}
