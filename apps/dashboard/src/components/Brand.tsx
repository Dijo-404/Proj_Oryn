import Link from "next/link";

export function Brand({ href = "/runs" }: { href?: string }) {
  return (
    <Link className="brand" href={href} aria-label="Oryn home">
      <span className="brand-mark" aria-hidden="true">
        <span className="brand-core" />
        <span className="brand-orbit" />
      </span>
      <span className="brand-word">Oryn</span>
    </Link>
  );
}
