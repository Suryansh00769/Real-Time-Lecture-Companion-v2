export const metadata = {
  title: "About | Lecture Companion",
  description: "About the Lecture Companion project and its developer.",
};

export default function AboutPage() {
  return (
    <main className="container about-page">
      <header className="about-intro">
        <p className="eyebrow">ABOUT THE PROJECT</p>
        <h1>Make every lecture easier to revisit.</h1>
        <p className="subtitle">
          Lecture Companion brings recordings, live lectures, transcripts, and slides into one
          study space. Find key moments, ask questions about class material, and
          create notes and quizzes for review.
        </p>
      </header>

      <section className="about-feature-grid" aria-label="What Lecture Companion helps you do">
        <article className="about-feature-card">
          <span className="about-feature-emoji" aria-hidden="true"><span>🎧</span><span>🎙️</span></span>
          <h2>Listen and follow along</h2>
          <p>Keep the lecture and transcript together.</p>
        </article>
        <article className="about-feature-card">
          <span className="about-feature-emoji" aria-hidden="true"><span>📝</span><span>✨</span></span>
          <h2>Save the important ideas</h2>
          <p>Make notes you can return to later.</p>
        </article>
        <article className="about-feature-card">
          <span className="about-feature-emoji" aria-hidden="true"><span>❓</span><span>💡</span></span>
          <h2>Explore with questions</h2>
          <p>Ask about the material in your lecture.</p>
        </article>
      </section>

      <section className="card about-developer" aria-labelledby="developer-heading">
        <div className="about-monogram" aria-hidden="true">T</div>
        <div>
          <p className="eyebrow">THE DEVELOPER</p>
          <h2 id="developer-heading">Suryansh Singh</h2>
          <p>
            This project was created to help students connect lecture recordings
            with the materials they use to study.
          </p>
          <div className="about-contact">
            <p><strong>Email</strong><a href="mailto:suryanshsingh3469@gmail.com">suryanshsingh3469@gmail.com</a></p>
            <p><strong>Mobile</strong><span>9X51XXXX51</span></p>
            <p><strong>LinkedIn</strong><a href="https://www.linkedin.com/in/suryansh-singh007" target="_blank" rel="noreferrer">linkedin.com/in/suryansh-singh007</a></p>
          </div>
        </div>
      </section>

      <section className="about-coming-soon" aria-labelledby="coming-soon-title">
        <p className="eyebrow">COMING SOON</p>
        <h2 id="coming-soon-title">More ways to learn from every lecture.</h2>
        <p>
          We’re working on expanded live lecture tools and new ways to explore,
          organize, and review your course material.
        </p>
      </section>
    </main>
  );
}
