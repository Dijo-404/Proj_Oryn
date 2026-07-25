import { Brand } from "../../components/Brand";

export default function Login() {
  return (
    <main className="login-shell">
      <div className="login-watermark" aria-hidden="true">
        Review. Verify. Publish.
      </div>
      <section className="login-card" aria-labelledby="login-title">
        <div className="login-brand-row">
          <Brand />
          <span className="secure-pill">
            <i aria-hidden="true" /> Secure workspace
          </span>
        </div>
        <div className="login-copy">
          <p className="eyebrow">
            <span /> Release control
          </p>
          <h1 id="login-title">Make every release worth watching.</h1>
          <p>
            Review generated media, verify its provenance, and publish with
            confidence—all from one calm control room.
          </p>
        </div>
        <div className="login-action">
          <div className="login-orb" aria-hidden="true">
            <span>01</span>
            <svg viewBox="0 0 260 260">
              <circle cx="130" cy="130" r="108" />
              <path d="M25 144c34-91 151-129 216-42" />
            </svg>
          </div>
          <a
            className="button button-primary button-large"
            href={`${process.env.NEXT_PUBLIC_ORYN_EDGE_BASE_URL ?? "http://localhost:8080"}/auth/github/login`}
          >
            Continue with GitHub
            <span aria-hidden="true">↗</span>
          </a>
          <p>Oryn only requests access required to review your releases.</p>
        </div>
      </section>
    </main>
  );
}
