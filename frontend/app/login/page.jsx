"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiUrl, setAuthToken } from "../lib/api";

export default function LoginPage() {
  const router = useRouter();
  const authLayoutRef = useRef(null);
  const [isRegistering, setIsRegistering] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const layout = authLayoutRef.current;
    if (!layout) return undefined;

    const frameId = window.requestAnimationFrame(() => {
      layout.classList.add("auth-enter-active");
    });
    return () => {
      window.cancelAnimationFrame(frameId);
      layout.classList.remove("auth-enter-active");
    };
  }, []);

  async function submit(event) {
    event.preventDefault();
    setSubmitting(true);
    setError("");

    try {
      const response = await fetch(
        `${apiUrl}/auth/${isRegistering ? "register" : "login"}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        }
      );
      const data = await response.json();
      if (!response.ok) {
        const detail = Array.isArray(data.detail)
          ? data.detail.map((item) => item.msg).join(", ")
          : data.detail;
        throw new Error(detail || "Authentication failed.");
      }

      setAuthToken(data.access_token);
      router.replace("/");
    } catch (err) {
      setError(err.message || "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="container auth-container">
      <div className="auth-layout" ref={authLayoutRef}>
        <section className="auth-copy">
          <p className="eyebrow">A BETTER WAY TO STUDY</p>
          <h1>
            Make every lecture
            <span className="title-accent"> more useful.</span>
          </h1>
          <p className="subtitle">
            Bring recordings and slides together. Find key ideas, ask questions,
            and turn class time into focused learning.
          </p>
          <div className="auth-benefits">
            <div className="auth-benefit">
              <span className="benefit-number">01</span>
              <span><strong>Stay in context</strong><small>Answers grounded in your lecture</small></span>
            </div>
            <div className="auth-benefit">
              <span className="benefit-number">02</span>
              <span><strong>Pick up where you left off</strong><small>Your learning space stays private</small></span>
            </div>
          </div>
        </section>

        <section className="auth-panel">
          <div className="auth-panel-heading">
            <p className="eyebrow">{isRegistering ? "GET STARTED" : "WELCOME BACK"}</p>
            <h2>{isRegistering ? "Create your account" : "Sign in"}</h2>
            <p>
              {isRegistering
                ? "Your lecture library is just for you."
                : "Continue to your personal lecture library."}
            </p>
          </div>

          <form className="auth-form" onSubmit={submit}>
            <label htmlFor="email">Email address</label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
              maxLength={254}
            />
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              autoComplete={isRegistering ? "new-password" : "current-password"}
              placeholder="At least 12 characters"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
              minLength={12}
              maxLength={128}
            />
            {error && <p className="qa-error" role="alert">{error}</p>}
            <button type="submit" disabled={submitting}>
              {submitting
                ? "Please wait..."
                : isRegistering
                  ? "Create account"
                  : "Sign in"}
              {!submitting && <span aria-hidden="true">→</span>}
            </button>
          </form>

          <div className="auth-switch">
            <span>
              {isRegistering ? "Already have an account?" : "New to Lecture Companion?"}
            </span>
            <button
              type="button"
              onClick={() => {
                setIsRegistering((previous) => !previous);
                setError("");
              }}
            >
              {isRegistering ? "Sign in" : "Create an account"}
            </button>
          </div>
        </section>
      </div>
    </main>
  );
}
