export default function Login() {
  return (
    <main>
      <h1>Oryn</h1>
      <p>Sign in to review release media.</p>
      <a
        className="button"
        href={`${process.env.NEXT_PUBLIC_ORYN_EDGE_BASE_URL ?? "http://localhost:8080"}/auth/github/login`}
      >
        Continue with GitHub
      </a>
    </main>
  );
}
