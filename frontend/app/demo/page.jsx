import Link from "next/link";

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
        <span className="label">TRY THE COMPLETE EXPERIENCE</span>
        <p className="subtitle" style={{ fontSize: "16px", margin: "0" }}>
          Upload a lecture to generate its transcript, synchronize slides,
          ask grounded questions, create notes, and build a quiz.
        </p>
        <Link className="button" href="/upload">Upload a lecture</Link>
      </section>

      <p className="notice">
        This page illustrates the lecture workspace. The upload page creates
        a real lecture workspace with live processing features.
      </p>
    </main>
  );
}
