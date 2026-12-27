import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = { title: "Agent desk", robots: { index: false } };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header><Link href="/">Agent desk</Link><span>Nothing is sent until a person approves it</span></header>
        <main>{children}</main>
      </body>
    </html>
  );
}
