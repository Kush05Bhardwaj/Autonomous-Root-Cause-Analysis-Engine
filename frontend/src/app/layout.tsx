import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ARCAE — Autonomous Root Cause Analysis",
  description: "Live service dependency graph and root-cause localization dashboard",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
