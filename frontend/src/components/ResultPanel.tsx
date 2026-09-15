"use client";

import { useState } from "react";
import { Check, Copy, Loader2, Scissors, TriangleAlert } from "lucide-react";

import type { GenerateResponse, UnverifiedClaim } from "@/lib/api";
import { MarkdownOutput } from "@/components/MarkdownOutput";
import { Button, Card } from "@/components/ui";

const CLAIM_LABELS: Record<string, string> = {
  numeric_metric: "Number or statistic",
  social_proof: "Customer or endorsement claim",
  performance_claim: "Performance claim",
  commercial_fact: "Pricing or product term",
  credential: "Award, certification or partnership",
};

/**
 * Shown when the claim validator found statements that aren't supported by the
 * marketing context or the brief. Deliberately an advisory, not an error: the
 * copy below it is still perfectly usable, it just needs a fact-check first.
 */
function VerificationNotice({ claims }: { claims: UnverifiedClaim[] }) {
  return (
    <div className="mb-5 rounded-lg border border-amber-200 bg-amber-50 p-4">
      <div className="flex items-start gap-2.5">
        <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-amber-900">Verification required</h3>
          <p className="mt-1 text-sm leading-relaxed text-amber-900/90">
            {claims.length} factual {claims.length === 1 ? "statement" : "statements"} below
            {claims.length === 1 ? " was" : " were"} not found in your Marketing Context or
            brief. Check {claims.length === 1 ? "it" : "them"} before publishing, or replace
            {claims.length === 1 ? " it" : " them"} with verified figures.
          </p>

          <ul className="mt-3 flex flex-col gap-2">
            {claims.map((claim, i) => (
              <li
                key={`${claim.claim}-${i}`}
                className="rounded-md border border-amber-200 bg-white px-3 py-2"
              >
                <p className="break-words text-sm text-slate-800">&ldquo;{claim.claim}&rdquo;</p>
                <p className="mt-0.5 text-xs text-slate-500">
                  {CLAIM_LABELS[claim.category] ?? claim.category} · unverified
                </p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

/**
 * Shown when the model ran out of output room mid-answer. Like the
 * verification notice this is advisory, not an error — what did come back is
 * real and usable, it just stops early. We never silently re-request the rest:
 * that would be a second billed call the user didn't ask for.
 */
function TruncationNotice() {
  return (
    <div className="mb-5 rounded-lg border border-slate-300 bg-slate-50 p-4">
      <div className="flex items-start gap-2.5">
        <Scissors className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-slate-900">Output may be incomplete</h3>
          <p className="mt-1 text-sm leading-relaxed text-slate-600">
            Output reached the generation length limit and may be incomplete. Review the
            visible content before using it — the last section may stop mid-sentence. A
            shorter brief usually leaves more room for the answer.
          </p>
        </div>
      </div>
    </div>
  );
}

export function ResultPanel({
  result,
  loading,
  resultLabel,
}: {
  result: GenerateResponse | null;
  loading: boolean;
  resultLabel: string;
}) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    if (!result) return;
    await navigator.clipboard.writeText(result.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (loading) {
    return (
      <Card className="flex flex-col items-center justify-center gap-3 py-16 text-center">
        <Loader2 className="h-6 w-6 animate-spin text-brand" />
        <p className="text-sm font-medium text-slate-700">Working on it…</p>
        <p className="text-xs text-slate-500">This usually takes 10–30 seconds.</p>
      </Card>
    );
  }

  if (!result) return null;

  return (
    <Card>
      <div className="mb-5 flex flex-col gap-3 border-b border-line pb-4 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
        <div className="min-w-0">
          <h2 className="break-words text-sm font-semibold text-slate-900">{resultLabel}</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Created {new Date(result.created_at).toLocaleString()}
          </p>
        </div>
        <Button variant="ghost" onClick={handleCopy} className="shrink-0 self-start">
          {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>

      {result.generation_status?.truncated && <TruncationNotice />}

      {result.verification?.status === "review_required" &&
        result.verification.unverified_claims.length > 0 && (
          <VerificationNotice claims={result.verification.unverified_claims} />
        )}

      <MarkdownOutput>{result.content}</MarkdownOutput>
    </Card>
  );
}
