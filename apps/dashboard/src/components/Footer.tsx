import { Brand } from "./Brand";
import Link from "next/link";

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="footer-orbit" aria-hidden="true" />
      <div className="footer-inner">
        <div className="footer-intro">
          <p className="eyebrow eyebrow-on-dark">
            <span /> Built for trustworthy releases
          </p>
          <h2>Your release story, from commit to audience.</h2>
          <p>
            Oryn turns changelogs into reviewed media with a signed record of
            every claim, model, and artifact.
          </p>
        </div>
        <div className="footer-links">
          <div>
            <h3>Workspace</h3>
            <Link href="/runs">All releases</Link>
            <Link href="/runs#review-queue">Review queue</Link>
            <Link href="/runs#pipeline">Pipeline health</Link>
          </div>
          <div>
            <h3>System</h3>
            <span>Cryptographic provenance</span>
            <span>Immutable publishing</span>
            <span>Provider failover</span>
          </div>
        </div>
        <div className="footer-bottom">
          <Brand href="/runs" />
          <p>© {new Date().getFullYear()} Oryn. Release media you can prove.</p>
          <span className="system-online">
            <i aria-hidden="true" /> Control plane connected
          </span>
        </div>
      </div>
    </footer>
  );
}
