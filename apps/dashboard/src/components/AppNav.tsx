import Link from "next/link";
import { Brand } from "./Brand";

export function AppNav({
  current = "releases",
}: {
  current?: "releases" | "review" | "none";
}) {
  return (
    <header className="site-header">
      <nav className="nav-pill" aria-label="Primary navigation">
        <Brand />
        <div className="nav-links">
          <Link
            className={current === "releases" ? "is-active" : undefined}
            href="/runs"
          >
            Releases
          </Link>
          <Link
            className={current === "review" ? "is-active" : undefined}
            href="/runs#review-queue"
          >
            Review queue
          </Link>
          <a href="#pipeline">Pipeline</a>
        </div>
        <div className="nav-actions">
          <a
            className="nav-icon-button"
            href={`${process.env.NEXT_PUBLIC_ORYN_EDGE_BASE_URL ?? "http://localhost:8080"}/auth/github/login`}
            aria-label="Connect GitHub account"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 3.5a8.5 8.5 0 0 0-2.69 16.57c.43.08.58-.18.58-.41v-1.49c-2.37.51-2.87-1.01-2.87-1.01-.38-.99-.95-1.25-.95-1.25-.78-.53.06-.52.06-.52.86.06 1.31.88 1.31.88.77 1.31 2.01.93 2.5.71.08-.55.3-.93.55-1.15-1.89-.22-3.88-.95-3.88-4.2 0-.93.33-1.69.88-2.28-.09-.22-.38-1.08.08-2.25 0 0 .72-.23 2.34.87A8.14 8.14 0 0 1 12 7.68c.72 0 1.44.1 2.12.29 1.62-1.1 2.33-.87 2.33-.87.47 1.17.18 2.03.09 2.25.55.59.88 1.35.88 2.28 0 3.26-1.99 3.97-3.89 4.18.31.27.58.79.58 1.59v2.26c0 .23.15.5.59.41A8.5 8.5 0 0 0 12 3.5Z" />
            </svg>
          </a>
          <details className="mobile-menu">
            <summary aria-label="Open navigation menu">
              <span />
              <span />
            </summary>
            <div className="mobile-menu-panel">
              <Link href="/runs">Releases</Link>
              <Link href="/runs#review-queue">Review queue</Link>
              <a href="#pipeline">Pipeline</a>
            </div>
          </details>
        </div>
      </nav>
    </header>
  );
}
