"use client";

import { useState } from "react";

export default function NamePrompt({ onContinue }) {
  const [draftName, setDraftName] = useState("");

  function submitName(event) {
    event.preventDefault();
    const name = draftName.trim();
    if (name) onContinue(name);
  }

  return (
    <section className="auth-panel name-prompt" aria-labelledby="name-prompt-title">
      <h1 id="name-prompt-title">What should we call you?</h1>
      <form className="auth-form" onSubmit={submitName}>
        <label htmlFor="display-name">Your name</label>
        <input
          id="display-name"
          autoComplete="given-name"
          autoFocus
          maxLength={60}
          required
          value={draftName}
          onChange={(event) => setDraftName(event.target.value)}
        />
        <button type="submit" disabled={!draftName.trim()}>Continue</button>
      </form>
    </section>
  );
}
