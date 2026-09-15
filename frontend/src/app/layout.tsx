import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { MobileNav, Sidebar } from "@/components/Sidebar";
import { CompanyProvider } from "@/lib/company";
import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Marketing AI",
  description:
    "Your AI workspace for understanding customers, creating marketing copy, and planning content using shared product context.",
};

// No `viewport` export: Next emits `width=device-width, initial-scale=1` by
// default, which is exactly what the breakpoints below need.

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      {/* Nothing may spill sideways: a stray long word or wide table should
          scroll inside its own box, never move the whole page. */}
      <body className={`${inter.className} overflow-x-hidden antialiased`}>
        <CompanyProvider>
          {/* Below `lg` this is a normal block flow — top bar, then content,
              scrolled by the page. From `lg` up it becomes the fixed-height
              two-column app shell the desktop design assumes. */}
          <div className="lg:flex lg:h-screen">
            <MobileNav />
            <Sidebar />
            <main className="min-w-0 flex-1 lg:overflow-y-auto">
              <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-10 lg:px-10">
                {children}
              </div>
            </main>
          </div>
        </CompanyProvider>
      </body>
    </html>
  );
}
