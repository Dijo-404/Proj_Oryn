import "./styles.css";
import "@fontsource-variable/sofia-sans";
import type { Metadata } from "next";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: {
    default: "Oryn — Release media you can prove",
    template: "%s — Oryn",
  },
  description: "Turn GitHub releases into reviewed, provenance-signed media.",
};

export default function Layout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
