"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, CircleAlert, Clock, Loader2 } from "lucide-react";

import { api, type HistoryEntry } from "@/lib/api";
import { useCompany } from "@/lib/company";
import { TOOLS, toolByScreen, type Tool } from "@/lib/tools";
import { Banner, Card, SectionLabel } from "@/components/ui";

/** How many past runs the Dashboard shows. The stat card and the empty-state
 *  text both read from this, so they can't drift apart. */
const RECENT_LIMIT = 8;

function InlineList({ heading, items }: { heading: string; items: string[] }) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{heading}</p>
      <p className="mt-1 text-sm leading-relaxed text-slate-600">{items.join(" · ")}</p>
    </div>
  );
}

function ToolCard({ tool }: { tool: Tool }) {
  const Icon = tool.icon;

  return (
    <Link href={tool.href} className="group block">
      <Card className="flex h-full flex-col transition-colors group-hover:border-brand/40">
        <div className="mb-4 flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-slate-50">
            <Icon className="h-4 w-4 text-brand" />
          </span>
          <h3 className="text-base font-semibold tracking-tight">{tool.name}</h3>
        </div>

        <p className="text-sm leading-relaxed text-slate-600">{tool.purpose}</p>

        <div className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
          <InlineList heading="You provide" items={tool.provide} />
          {tool.usedBy ? (
            <InlineList heading="Used by" items={tool.usedBy} />
          ) : (
            <InlineList heading="You get" items={tool.youGet ?? []} />
          )}
        </div>

        <span className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium text-brand">
          {tool.cta}
          <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
        </span>
      </Card>
    </Link>
  );
}

export default function DashboardPage() {
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);

  // The company name comes from this browser's own selection, not from the
  // server's saved default — otherwise the banner could name one company while
  // the tools below generate for another.
  const { company, ready: companyReady } = useCompany();
  const companyName = company?.name ?? "";

  useEffect(() => {
    api
      .getHistory(RECENT_LIMIT)
      .then(setHistory)
      .catch(() => setOffline(true))
      .finally(() => setLoading(false));
  }, []);

  if (loading || !companyReady) {
    return (
      <Card className="flex items-center gap-3 py-10 text-sm text-slate-600">
        <Loader2 className="h-4 w-4 animate-spin text-brand" />
        Loading your workspace…
      </Card>
    );
  }

  if (offline) {
    return (
      <>
        <h1 className="mb-4 text-xl font-semibold tracking-tight sm:text-2xl">Marketing AI</h1>
        <Banner tone="error">
          Can&apos;t reach the server at{" "}
          <code className="break-all font-mono text-xs">
            {process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}
          </code>
          . Start it with{" "}
          <code className="break-all font-mono text-xs">
            cd backend &amp;&amp; uv run uvicorn app.main:app --reload
          </code>
          .
        </Banner>
      </>
    );
  }

  return (
    <>
      <header className="mb-8 border-b border-line pb-6">
        <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">Marketing AI</h1>
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-slate-600">
          Your AI workspace for understanding customers, creating marketing copy, and planning
          content using shared product context.
        </p>
      </header>

      <div className="mb-8">
        {companyName ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-white px-4 py-4 sm:px-5">
            <span className="flex min-w-0 items-start gap-2.5 text-sm text-slate-700">
              <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <span className="min-w-0">
                Shared context is set up for{" "}
                <strong className="font-semibold">{companyName}</strong> — every tool below uses
                it.
              </span>
            </span>
            <Link
              href="/context"
              className="inline-flex min-h-11 items-center text-sm font-medium text-brand hover:underline"
            >
              Update context
            </Link>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-4 sm:px-5">
            <span className="flex min-w-0 items-start gap-2.5 text-sm text-amber-900">
              <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <span className="min-w-0">
                Start by setting up your Marketing Context so every tool knows your product and
                audience.
              </span>
            </span>
            <Link
              href="/context"
              className="inline-flex min-h-11 items-center text-sm font-medium text-amber-900 underline"
            >
              Set up context
            </Link>
          </div>
        )}
      </div>

      <SectionLabel>Tools</SectionLabel>
      <div className="mb-10 grid gap-5 md:grid-cols-2">
        {TOOLS.map((tool) => (
          <ToolCard key={tool.screen} tool={tool} />
        ))}
      </div>

      <SectionLabel>Recent activity</SectionLabel>
      <Card>
        {history.length === 0 ? (
          <p className="py-3 text-sm text-slate-500">
            Nothing created yet. Your last {RECENT_LIMIT} results will appear here.
          </p>
        ) : (
          <ul className="divide-y divide-line">
            {history.map((entry) => (
              <li
                key={entry.id}
                className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900">{entry.title}</p>
                  <p className="text-xs text-slate-500">
                    {toolByScreen[entry.screen]?.name ?? "Marketing AI"}
                  </p>
                </div>
                <span className="flex shrink-0 items-center gap-1.5 text-xs text-slate-500">
                  <Clock className="h-3 w-3" />
                  {new Date(entry.created_at).toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
