export default function DemoPage() {
  return (
    <main className="container">
      <header className="topbar">
        <div>
          <p className="eyebrow">LECTURE DASHBOARD</p>
          <h1>DBMS — Normalization</h1>
        </div>
        <span className="live">● DEMO</span>
      </header>

      <section className="dashboard">
        <div className="slide card">
          <span className="label">CURRENT SLIDE</span>
          <div className="slide-placeholder">
            <span>Slide 4</span>
            <strong>Functional Dependency</strong>
            <small>A → B means A determines B</small>
          </div>
        </div>

        <div className="card transcript">
          <span className="label">TIMESTAMPED TRANSCRIPT</span>
          <div className="line active"><time>03:41</time><p>A functional dependency describes a relationship between attributes.</p></div>
          <div className="line"><time>03:55</time><p>The value of one attribute can determine another attribute.</p></div>
          <div className="line"><time>04:12</time><p>This concept is important when we decompose relations.</p></div>
        </div>
      </section>

      <section className="card ask">
        <span className="label">ASK ABOUT THE LECTURE</span>
        <input placeholder="What did the professor mean by functional dependency?" disabled />
        <button disabled>Ask AI — Coming Soon</button>
      </section>

      <p className="notice">
        Initial project foundation. AI processing, live transcription,
        slide matching, and quiz generation are on the roadmap.
      </p>
    </main>
  );
}
