import Link from "next/link";

export default function Home() {
  return (
    <main className="container">
      <section className="hero">
        <p className="eyebrow">AI • LECTURES • LEARNING</p>
        <h1>Real-Time Lecture Companion</h1>
        <p className="subtitle">
          Synchronize lecture transcripts with slides and turn lectures into
          searchable explanations, notes, and quizzes.
        </p>

        <div className="cards">
          <div className="card"><h2>🎙 Transcription</h2><p>Timestamped lecture transcript processing.</p></div>
          <div className="card"><h2>🖥 Slide Sync</h2><p>Connect lecture moments with presentation slides.</p></div>
          <div className="card"><h2>🤖 AI Q&A</h2><p>Ask questions using grounded lecture context.</p></div>
        </div>

        <Link className="button" href="/demo">Open Demo</Link>
      </section>
    </main>
  );
}
