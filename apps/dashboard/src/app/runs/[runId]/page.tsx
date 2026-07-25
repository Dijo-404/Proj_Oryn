"use client";

import Link from "next/link";
import { use } from "react";
import { useQuery } from "@tanstack/react-query";
import { AppNav } from "../../../components/AppNav";
import { Footer } from "../../../components/Footer";
import { RunActions } from "../../../components/RunActions";
import { api } from "../../../lib/api/client";
import type { RunStep } from "../../../lib/api/generated/client";

function titleCase(value: string) {
  return value
    .toLowerCase()
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function formatDate(value?: string) {
  if (!value) return "Waiting";
  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function StepItem({ step, index }: { step: RunStep; index: number }) {
  return (
    <li className={`timeline-step step-${step.state.toLowerCase()}`}>
      <span className="step-index">{String(index + 1).padStart(2, "0")}</span>
      <div className="step-copy">
        <strong>{titleCase(step.step_type)}</strong>
        <span>
          {step.provider
            ? `${step.provider}${step.model ? ` · ${step.model}` : ""}`
            : "Oryn control plane"}
        </span>
      </div>
      <div className="step-meta">
        <span className={`state-pill state-${step.state.toLowerCase()}`}>
          {titleCase(step.state)}
        </span>
        <small>{formatDate(step.finished_at ?? step.started_at)}</small>
      </div>
    </li>
  );
}

function DetailShell({ children }: { children: React.ReactNode }) {
  return (
    <>
      <AppNav current="review" />
      {children}
      <Footer />
    </>
  );
}

export default function RunDetail({
  params,
}: {
  params: Promise<{ runId: string }>;
}) {
  const { runId } = use(params);
  const query = useQuery({
    queryKey: ["run", runId],
    queryFn: () => api.run(runId),
    refetchInterval: (state) => {
      const runState = state.state.data?.state;
      return runState &&
        !["PUBLISHED", "REJECTED", "FAILED", "CANCELLED"].includes(runState) &&
        document.visibilityState === "visible"
        ? 2500
        : false;
    },
  });

  if (query.isLoading)
    return (
      <DetailShell>
        <main className="detail-page" aria-busy="true">
          <div className="detail-skeleton skeleton" />
        </main>
      </DetailShell>
    );

  if (query.isError || !query.data)
    return (
      <DetailShell>
        <main className="detail-page">
          <section className="state-card" role="alert">
            <span className="state-card-number">!</span>
            <div>
              <p className="eyebrow">
                <span /> Release unavailable
              </p>
              <h1>We couldn’t load this release.</h1>
              <p>
                It may have moved, or the control plane may be temporarily
                unavailable.
              </p>
              <Link className="button button-primary" href="/runs">
                Back to releases <span aria-hidden="true">↗</span>
              </Link>
            </div>
          </section>
        </main>
      </DetailShell>
    );

  const run = query.data;
  const progress = run.progress.total_steps
    ? Math.round(
        (run.progress.completed_steps / run.progress.total_steps) * 100,
      )
    : 0;

  return (
    <DetailShell>
      <main className="detail-page">
        <Link className="back-link" href="/runs">
          <span aria-hidden="true">←</span> All releases
        </Link>

        <section className="detail-hero">
          <div className="detail-title">
            <p className="eyebrow">
              <span /> {titleCase(run.state)}
            </p>
            <h1>{run.repository_full_name}</h1>
            <div className="detail-release-meta">
              <strong>{run.tag_name}</strong>
              <span>
                Commit <code>{run.commit_sha.slice(0, 10)}</code>
              </span>
              <span>Policy {run.policy_version}</span>
            </div>
          </div>
          <div className="detail-progress" aria-label={`${progress}% complete`}>
            <svg viewBox="0 0 240 240" aria-hidden="true">
              <circle className="progress-track" cx="120" cy="120" r="108" />
              <circle
                className="progress-value"
                cx="120"
                cy="120"
                r="108"
                pathLength="100"
                strokeDasharray={`${progress} 100`}
              />
            </svg>
            <div>
              <strong>{progress}%</strong>
              <span>
                {run.progress.completed_steps}/{run.progress.total_steps} stages
              </span>
            </div>
            <i aria-hidden="true">↗</i>
          </div>
        </section>

        {run.failure && (
          <aside className="failure-banner" role="alert">
            <span>!</span>
            <div>
              <strong>{titleCase(run.failure.code)}</strong>
              <p>{run.failure.safe_message}</p>
            </div>
          </aside>
        )}

        <section className="detail-grid" id="pipeline">
          <div className="timeline-panel">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">
                  <span /> Pipeline
                </p>
                <h2>From tag to story</h2>
              </div>
              <span className="attempt-pill">
                {run.steps.reduce((sum, step) => sum + step.attempt_count, 0)}{" "}
                attempts
              </span>
            </div>
            {run.steps.length ? (
              <ol className="timeline">
                {run.steps.map((step, index) => (
                  <StepItem key={step.id} step={step} index={index} />
                ))}
              </ol>
            ) : (
              <div className="empty-timeline">
                <span aria-hidden="true">○</span>
                <p>Pipeline stages will appear as this release moves.</p>
              </div>
            )}
          </div>

          <aside className="proof-panel">
            <p className="eyebrow eyebrow-on-dark">
              <span /> Candidate proof
            </p>
            <h2>A signed story, down to the last byte.</h2>
            <div className="proof-hash">
              <span>Payload SHA-256</span>
              <code>{run.candidate_payload_sha256 ?? "Not yet prepared"}</code>
            </div>
            <div className="proof-stats">
              <div>
                <span>Actual cost</span>
                <strong>
                  ${(run.actual_cost_microusd / 1_000_000).toFixed(2)}
                </strong>
              </div>
              <div>
                <span>Artifacts</span>
                <strong>{String(run.artifacts.length).padStart(2, "0")}</strong>
              </div>
            </div>
            <p className="proof-note">
              Every approved artifact is content-addressed and bound to this
              exact release commit.
            </p>
          </aside>
        </section>

        <RunActions run={run} />

        <section className="artifact-section" aria-labelledby="artifacts-title">
          <div className="section-heading">
            <div>
              <p className="eyebrow">
                <span /> Delivery package
              </p>
              <h2 id="artifacts-title">Release artifacts</h2>
            </div>
            <p>
              Generated media and manifests prepared for immutable publication.
            </p>
          </div>
          {run.artifacts.length ? (
            <ul className="artifact-list">
              {run.artifacts.map((artifact, index) => (
                <li key={artifact.id ?? artifact.uri}>
                  <span className="artifact-number">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <div>
                    <strong>{titleCase(artifact.kind ?? "artifact")}</strong>
                    <span>{artifact.content_type ?? "Generated file"}</span>
                  </div>
                  <code>{artifact.sha256.slice(0, 16)}…</code>
                  <span className="artifact-arrow" aria-hidden="true">
                    ↗
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="empty-artifacts">
              <span aria-hidden="true">○</span>
              <p>Artifacts will gather here when generation is complete.</p>
            </div>
          )}
        </section>
      </main>
    </DetailShell>
  );
}
