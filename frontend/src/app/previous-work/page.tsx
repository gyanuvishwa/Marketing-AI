"use client";

import { useEffect, useState } from "react";
import { Building2, Check, Clock, Copy, Loader2, Scissors, TriangleAlert } from "lucide-react";

import { api, type HistoryEntry } from "@/lib/api";
import { toolByScreen } from "@/lib/tools";
import { MarkdownOutput } from "@/components/MarkdownOutput";
import { Banner, Card, PageHeader } from "@/components/ui";

/** How far back the list goes. Older runs stay on disk; this is a reading
 *  view, not an archive browser. */
const HISTORY_LIMIT = 50;

function toolName(entry: HistoryEntry) {
  // Never the raw skill id — "copywriting" means nothing to a marketer.
  return toolByScreen[entry.screen]?.name ?? "Marketing AI";
}

/** One row in the list. Company, tool, title and time — the four things
 *  needed to recognise a past run. */
function HistoryRow({
  entry,
  selected,
  onSelect,
}: {
  entry: HistoryEntry;
  selected: boolean;
  onSelect: () => void;
}) {
  const flagged = entry.verification?.status === "review_required";

  return (
    <li>
      <button
        onClick={onSelect}
        aria-current={selected ? "true" : undefined}
        className={`w-full border-l-2 px-4 py-3 text-left transition-colors ${
          selected
            ? "border-brand bg-brand/5"
            : "border-transparent hover:border-line hover:bg-slate-50"
        }`}
      >
        <p className="text-sm font-medium break-words text-slate-900 [overflow-wrap:anywhere]">
          {entry.title}
        </p>
        <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
          <span className="font-medium text-slate-600">{toolName(entry)}</span>
          {entry.company_name && (
            <>
              <span aria-hidden>·</span>
              <span className="inline-flex min-w-0 items-center gap-1">
                <Building2 className="h-3 w-3 shrink-0" />
                <span className="truncate">{entry.company_name}</span>
              </span>
            </>
          )}
          <span aria-hidden>·</span>
          <span>{new Date(entry.created_at).toLocaleString()}</span>
        </p>
        {(flagged || entry.generation_status?.truncated) && (
          <p className="mt-1.5 flex flex-wrap gap-2 text-[11px]">
            {flagged && (
              <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 font-medium text-amber-800">
                <TriangleAlert className="h-3 w-3" />
                Needs verification
              </span>
            )}
            {entry.generation_status?.truncated && (
              <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-600">
                <Scissors className="h-3 w-3" />
                Incomplete
              </span>
            )}
          </p>
        )}
      </button>
    </li>
  );
}

/** The saved output, plus the warnings that applied when it was generated.
 *  Those are read from the record rather than recomputed — the marketer should
 *  see what they were actually told at the time. */
function SavedResult({ entry }: { entry: HistoryEntry }) {
  const [copied, setCopied] = useState(false);
  const claims = entry.verification?.unverified_claims ?? [];

  async function handleCopy() {
    await navigator.clipboard.writeText(entry.output ?? "");
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <Card className="min-w-0">
      <div className="mb-5 flex flex-col gap-3 border-b border-line pb-4 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
        <div className="min-w-0">
          <h2 className="break-words text-sm font-semibold text-slate-900">{entry.title}</h2>
          <p className="mt-0.5 break-words text-xs text-slate-500">
            {toolName(entry)}
            {entry.company_name ? ` · ${entry.company_name}` : ""} ·{" "}
            {new Date(entry.created_at).toLocaleString()}
          </p>
        </div>
        <button
          onClick={handleCopy}
          className="inline-flex min-h-11 shrink-0 items-center gap-2 self-start rounded-lg border border-line bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
        >
          {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>

      {entry.generation_status?.truncated && (
        <div className="mb-5 rounded-lg border border-slate-300 bg-slate-50 p-4 text-sm text-slate-600">
          <p className="font-semibold text-slate-900">Output may be incomplete</p>
          <p className="mt-1 leading-relaxed">
            This run reached the generation length limit, so the last section may stop
            mid-sentence.
          </p>
        </div>
      )}

      {claims.length > 0 && (
        <div className="mb-5 rounded-lg border border-amber-200 bg-amber-50 p-4">
          <p className="text-sm font-semibold text-amber-900">
            {claims.length} statement{claims.length === 1 ? "" : "s"} needed verification
          </p>
          <ul className="mt-2 flex flex-col gap-1.5">
            {claims.map((claim, i) => (
              <li key={i} className="break-words text-sm text-amber-900/90">
                &ldquo;{claim.claim}&rdquo;
              </li>
            ))}
          </ul>
        </div>
      )}

      <MarkdownOutput>{entry.output ?? ""}</MarkdownOutput>
    </Card>
  );
}

export default function PreviousWorkPage() {
  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .getHistory(HISTORY_LIMIT)
      .then((list) => {
        setEntries(list);
        setSelectedId(list[0]?.id ?? null);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const selected = entries.find((e) => e.id === selectedId) ?? null;

  return (
    <>
      <PageHeader
        title="Previous Work"
        description="Everything you've generated, newest first. Each run is saved with the company and context it was based on."
        whenToUse="Use it to reread a result, copy it again, or check what a tool produced for a different company."
        icon={Clock}
      />

      {loading && (
        <Card className="flex items-center gap-3 py-10 text-sm text-slate-600">
          <Loader2 className="h-4 w-4 animate-spin text-brand" />
          Loading your previous work…
        </Card>
      )}

      {!loading && error && <Banner tone="error">{error}</Banner>}

      {!loading && !error && entries.length === 0 && (
        <Card>
          <p className="py-3 text-sm text-slate-500">
            Nothing generated yet. Once you use a tool, every result is saved here.
          </p>
        </Card>
      )}

      {/* Grid children default to `min-width: auto`, which lets a long history
          title push its card wider than the track and take the whole page
          sideways with it. `min-w-0` on each child is what stops that. */}
      {!loading && !error && entries.length > 0 && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
          {/* Not <Card>: this one is deliberately unpadded so the header rule
              and row dividers run edge to edge, and a `p-0` passed to Card
              can't reliably beat its own padding utility in the stylesheet. */}
          <div className="h-fit min-w-0 overflow-hidden rounded-xl border border-line bg-white shadow-sm">
            <p className="border-b border-line px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
              {entries.length} result{entries.length === 1 ? "" : "s"}
            </p>
            <ul className="max-h-80 divide-y divide-line overflow-y-auto lg:max-h-[32rem]">
              {entries.map((entry) => (
                <HistoryRow
                  key={entry.id}
                  entry={entry}
                  selected={entry.id === selectedId}
                  onSelect={() => setSelectedId(entry.id)}
                />
              ))}
            </ul>
          </div>

          {selected && <SavedResult entry={selected} />}
        </div>
      )}
    </>
  );
}
