"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, apiUrl, getAuthToken } from "../lib/api";

export default function PerformancePage() {
  const router = useRouter();
  const [metrics, setMetrics] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!getAuthToken()) {
      router.replace("/login");
      return;
    }

    async function loadMetrics() {
      try {
        const response = await apiFetch(`${apiUrl}/metrics`);
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Metrics could not be loaded.");
        }
        setMetrics(data);
      } catch (err) {
        setError(err.message || "Metrics could not be loaded.");
      }
    }

    loadMetrics();
  }, [router]);

  return (
    <main className="container performance-page">
      <p className="eyebrow">SYSTEM OBSERVABILITY</p>
      <h1>Performance Dashboard</h1>

      {error && <p className="qa-error" role="alert">{error}</p>}
      {!metrics && !error && <p className="notice">Loading metrics...</p>}

      {metrics && (
        <>
          <section className="cards">
            <div className="card">
              <span className="label">TOTAL OPERATIONS</span>
              <h2>{metrics.total_operations}</h2>
            </div>
            <div className="card">
              <span className="label">AVERAGE LATENCY</span>
              <h2>{metrics.average_duration_ms} ms</h2>
            </div>
            <div className="card">
              <span className="label">LIVE TRANSCRIPT CHUNKS</span>
              <h2>{metrics.live_transcript_chunks}</h2>
            </div>
          </section>

          <section className="dashboard">
            <div className="card">
              <h2>Operations</h2>
              {metrics.operations.length === 0 ? (
                <p className="notice">No processing operations recorded.</p>
              ) : (
                <div className="metrics-table">
                  {metrics.operations.map((item) => (
                    <div className="metrics-row" key={item.operation}>
                      <strong>{item.operation}</strong>
                      <span>{item.count} runs</span>
                      <span>{item.average_duration_ms} ms avg</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card">
              <h2>Retry Queue</h2>
              {Object.keys(metrics.retry_jobs).length === 0 ? (
                <p className="notice">No retry jobs.</p>
              ) : (
                <div className="metrics-table">
                  {Object.entries(metrics.retry_jobs).map(([status, count]) => (
                    <div className="metrics-row" key={status}>
                      <strong>{status}</strong>
                      <span>{count}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          <section className="card">
            <h2>Recent Processing</h2>
            {metrics.recent.length === 0 ? (
              <p className="notice">No recent processing records.</p>
            ) : (
              <div className="metrics-table">
                {metrics.recent.map((item) => (
                  <div className="metrics-row" key={item.id}>
                    <strong>{item.operation}</strong>
                    <span className={item.status === "failed" ? "qa-error" : ""}>
                      {item.status}
                    </span>
                    <span>{item.duration_ms} ms</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}

