"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AppNav } from "../../components/AppNav";
import { Footer } from "../../components/Footer";
import { api } from "../../lib/api/client";
import type { RunView } from "../../lib/api/generated/client";

const TERMINAL_STATES = new Set([
  "PUBLISHED",
  "REJECTED",
  "FAILED",
  "CANCELLED",
]);

function titleCase(value: string) {
  return value
    .toLowerCase()
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function relativeTime(value: string) {
  const timestamp = new Date(value);
  const formatter = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  const minutes = Math.round((timestamp.getTime() - Date.now()) / 60_000);
  if (Math.abs(minutes) < 60) return formatter.format(minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 24) return formatter.format(hours, "hour");
  return formatter.format(Math.round(hours / 24), "day");
}

function progressFor(run: RunView) {
  if (!run.progress.total_steps) return 0;
  return Math.round(
    (run.progress.completed_steps / run.progress.total_steps) * 100,
  );
}

function DashboardFrame({ children }: { children: React.ReactNode }) {
  return (
    <>
      <AppNav />
      {children}
      <Footer />
    </>
  );
}

function LoadingDashboard() {
  return (
    <DashboardFrame>
      <main className="dashboard-page" aria-busy="true">
        <section className="page-intro">
          <div>
            <p className="eyebrow">
              <span /> Release control
            </p>
            <h1>Every release, made visible.</h1>
          </div>
          <p className="intro-support">
            Your pipeline is bringing release stories to life.
          </p>
        </section>
        <div className="hero-skeleton skeleton" />
        <div className="list-skeleton skeleton" />
      </main>
    </DashboardFrame>
  );
}

function ErrorDashboard() {
  return (
    <DashboardFrame>
      <main className="dashboard-page">
        <section className="state-card" role="alert">
          <span className="state-card-number">!</span>
          <div>
            <p className="eyebrow">
              <span /> Connection paused
            </p>
            <h1>We couldn’t reach your release pipeline.</h1>
            <p>
              Check that the Oryn Edge service is running, then try the
              connection again.
            </p>
            <button
              className="button button-primary"
              onClick={() => window.location.reload()}
            >
              Try again <span aria-hidden="true">↗</span>
            </button>
          </div>
        </section>
      </main>
    </DashboardFrame>
  );
}

function RunRow({ run }: { run: RunView }) {
  const progress = progressFor(run);
  return (
    <Link className="run-row" href={`/runs/${run.id}`}>
      <span className={`status-orb status-${run.state.toLowerCase()}`}>
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <circle className="status-orb-track" cx="24" cy="24" r="20" />
          <circle
            className="status-orb-value"
            cx="24"
            cy="24"
            r="20"
            pathLength="100"
            strokeDasharray={`${progress} 100`}
          />
        </svg>
        <i />
      </span>
      <span className="run-identity">
        <strong>{run.repository_full_name}</strong>
        <span>
          {run.tag_name} · <code>{run.commit_sha.slice(0, 7)}</code>
        </span>
      </span>
      <span className={`state-pill state-${run.state.toLowerCase()}`}>
        {titleCase(run.state)}
      </span>
      <span className="run-progress">
        <strong>{progress}%</strong>
        <span>
          {run.progress.completed_steps} of {run.progress.total_steps} stages
        </span>
      </span>
      <span className="run-cost">
        <strong>${(run.actual_cost_microusd / 1_000_000).toFixed(2)}</strong>
        <span>{relativeTime(run.updated_at)}</span>
      </span>
      <span className="row-arrow" aria-hidden="true">
        ↗
      </span>
    </Link>
  );
}

export default function Runs() {
  const query = useQuery({
    queryKey: ["runs"],
    queryFn: api.runs,
    refetchInterval: (state) =>
      state.state.data?.items.some((run) => !TERMINAL_STATES.has(run.state)) &&
      document.visibilityState === "visible"
        ? 2500
        : false,
  });

  if (query.isLoading) return <LoadingDashboard />;
  if (query.isError) return <ErrorDashboard />;

  const runs = query.data?.items ?? [];
  const reviewCount = runs.filter(
    (run) => run.state === "AWAITING_APPROVAL",
  ).length;
  const activeCount = runs.filter(
    (run) => !TERMINAL_STATES.has(run.state),
  ).length;
  const publishedCount = runs.filter((run) => run.state === "PUBLISHED").length;
  const spotlight =
    runs.find((run) => run.state === "AWAITING_APPROVAL") ??
    runs.find((run) => !TERMINAL_STATES.has(run.state)) ??
    runs[0];

  return (
    <DashboardFrame>
      <main className="dashboard-page">
        <section className="page-intro">
          <div>
            <p className="eyebrow">
              <span /> Release control
            </p>
            <h1>Every release, made visible.</h1>
          </div>
          <div className="intro-support">
            <p>
              Track your media pipeline, review every claim, and publish
              artifacts with provenance built in.
            </p>
            <a className="text-link" href="#release-list">
              Explore releases <span aria-hidden="true">↓</span>
            </a>
          </div>
        </section>

        <section className="metric-strip" aria-label="Release summary">
          <div>
            <span>All releases</span>
            <strong>{runs.length.toString().padStart(2, "0")}</strong>
          </div>
          <div>
            <span>In motion</span>
            <strong>{activeCount.toString().padStart(2, "0")}</strong>
          </div>
          <div>
            <span>Needs review</span>
            <strong>{reviewCount.toString().padStart(2, "0")}</strong>
          </div>
          <div>
            <span>Published</span>
            <strong>{publishedCount.toString().padStart(2, "0")}</strong>
          </div>
        </section>

        {spotlight ? (
          <section
            className="pipeline-spotlight"
            id="pipeline"
            aria-labelledby="pipeline-title"
          >
            <svg
              className="spotlight-orbits"
              viewBox="0 0 1200 520"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path d="M-50 401C180 18 764-87 1255 324" />
              <path d="M70 527C361 204 837 161 1161 480" />
            </svg>
            <div className="spotlight-copy">
              <p className="eyebrow eyebrow-on-dark">
                <span />{" "}
                {reviewCount ? "Ready for your review" : "Pipeline live"}
              </p>
              <h2 id="pipeline-title">
                {reviewCount
                  ? "One final look before it meets the world."
                  : "Your latest release is moving through the orbit."}
              </h2>
              <div className="spotlight-repo">
                <span>{spotlight.repository_full_name}</span>
                <strong>{spotlight.tag_name}</strong>
              </div>
              <Link
                className="button button-light"
                href={`/runs/${spotlight.id}`}
              >
                {spotlight.state === "AWAITING_APPROVAL"
                  ? "Review candidate"
                  : "View release"}
                <span aria-hidden="true">↗</span>
              </Link>
            </div>
            <div className="progress-portrait">
              <div className="progress-portrait-inner">
                <span>{progressFor(spotlight)}%</span>
                <small>Complete</small>
              </div>
              <svg viewBox="0 0 320 320" aria-hidden="true">
                <circle className="progress-track" cx="160" cy="160" r="146" />
                <circle
                  className="progress-value"
                  cx="160"
                  cy="160"
                  r="146"
                  pathLength="100"
                  strokeDasharray={`${progressFor(spotlight)} 100`}
                />
              </svg>
              <span className="progress-satellite" aria-hidden="true">
                {spotlight.progress.completed_steps}/
                {spotlight.progress.total_steps}
              </span>
            </div>
          </section>
        ) : (
          <section className="empty-orbit">
            <div className="empty-orbit-art" aria-hidden="true">
              <span />
              <i />
            </div>
            <div>
              <p className="eyebrow">
                <span /> Clear horizon
              </p>
              <h2>Your first release orbit starts here.</h2>
              <p>
                Tag a GitHub release and Oryn will turn it into a reviewable,
                provenance-signed media package.
              </p>
              <a
                className="button button-primary"
                href={`${process.env.NEXT_PUBLIC_ORYN_EDGE_BASE_URL ?? "http://localhost:8080"}/auth/github/login`}
              >
                Connect GitHub <span aria-hidden="true">↗</span>
              </a>
            </div>
          </section>
        )}

        <section
          className="release-section"
          id="release-list"
          aria-labelledby="releases-title"
        >
          <div className="section-heading">
            <div>
              <p className="eyebrow">
                <span /> Workspace
              </p>
              <h2 id="releases-title">Release orbit</h2>
            </div>
            <p>
              Live progress, approvals, and publication status across every
              connected repository.
            </p>
          </div>
          <div className="run-list" id="review-queue">
            {runs.length ? (
              runs.map((run) => <RunRow key={run.id} run={run} />)
            ) : (
              <p className="empty-list-copy">No releases in the orbit yet.</p>
            )}
          </div>
        </section>
      </main>
    </DashboardFrame>
  );
}
