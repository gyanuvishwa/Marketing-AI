"use client";

/**
 * The shared form used by Copy Studio, Customer Research, Content Studio and
 * Campaign Builder.
 *
 * Why share it: those four screens do exactly the same thing — collect a few
 * inputs, POST them to /api/generate with a skill id, render markdown back.
 * Each page just declares its fields; no page repeats the fetch/loading/error
 * logic. A screen with more than one skill (Copy Studio: write vs. edit)
 * declares more than one "mode".
 */

import { useState } from "react";
import Link from "next/link";
import { Building2, Sparkles } from "lucide-react";

import { api, type GenerateResponse } from "@/lib/api";
import { useCompany } from "@/lib/company";
import { Banner, Button, Card, Label, Select, TextArea, TextInput } from "@/components/ui";
import { ResultPanel } from "@/components/ResultPanel";

export type FieldDef = {
  /** Also used as the label sent to the LLM, so write it like a prompt label. */
  name: string;
  type: "text" | "textarea" | "select";
  placeholder?: string;
  options?: string[];
  rows?: number;
  required?: boolean;
};

export type StudioMode = {
  id: string;
  label: string;
  skillId: string;
  fields: FieldDef[];
};

function initialValues(mode: StudioMode): Record<string, string> {
  return Object.fromEntries(
    mode.fields.map((f) => [f.name, f.type === "select" ? (f.options?.[0] ?? "") : ""]),
  );
}

export function StudioForm({
  screen,
  modes,
  submitLabel = "Generate",
}: {
  screen: string;
  modes: StudioMode[];
  submitLabel?: string;
}) {
  const [modeId, setModeId] = useState(modes[0].id);
  const mode = modes.find((m) => m.id === modeId) ?? modes[0];

  const [values, setValues] = useState<Record<string, string>>(() => initialValues(modes[0]));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GenerateResponse | null>(null);

  // The company this browser picked. Sent with the request, so what comes back
  // is based on it even if someone else switches companies meanwhile.
  const { company, ready } = useCompany();

  function switchMode(id: string) {
    const next = modes.find((m) => m.id === id);
    if (!next) return;
    setModeId(id);
    setValues(initialValues(next));
    setResult(null);
    setError(null);
  }

  const missingRequired = mode.fields.some((f) => f.required && !values[f.name]?.trim());

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.generate(mode.skillId, screen, values, company?.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {ready && !company && (
        <Banner tone="warning">
          No company selected, so this runs without your <strong>Marketing Context</strong>.
          Results are noticeably more relevant with it —{" "}
          <Link href="/context" className="font-medium underline">
            set it up first
          </Link>
          .
        </Banner>
      )}

      <Card>
        <form onSubmit={handleSubmit} className="flex flex-col gap-5">
          {modes.length > 1 && (
            <div className="flex gap-1 rounded-lg border border-line bg-slate-50 p-1">
              {modes.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => switchMode(m.id)}
                  aria-pressed={m.id === modeId}
                  className={`min-h-11 flex-1 rounded-md px-2 py-2 text-xs font-medium transition-colors sm:px-3 sm:text-sm ${
                    m.id === modeId
                      ? "bg-white text-ink shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          )}

          {mode.fields.map((field) => {
            const value = values[field.name] ?? "";
            const onChange = (v: string) => setValues((prev) => ({ ...prev, [field.name]: v }));

            return (
              <div key={field.name}>
                <Label>
                  {field.name}
                  {field.required && <span className="ml-1 text-red-500">*</span>}
                </Label>

                {field.type === "select" ? (
                  <Select value={value} onChange={(e) => onChange(e.target.value)}>
                    {field.options?.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </Select>
                ) : field.type === "textarea" ? (
                  <TextArea
                    value={value}
                    rows={field.rows ?? 4}
                    placeholder={field.placeholder}
                    onChange={(e) => onChange(e.target.value)}
                  />
                ) : (
                  <TextInput
                    value={value}
                    placeholder={field.placeholder}
                    onChange={(e) => onChange(e.target.value)}
                  />
                )}
              </div>
            );
          })}

          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line pt-5">
            <Button type="submit" disabled={loading || missingRequired}>
              <Sparkles className="h-4 w-4" />
              {loading ? "Working…" : submitLabel}
            </Button>
            {missingRequired ? (
              <span className="text-xs text-slate-500">Fill in the required field to continue.</span>
            ) : (
              company && (
                <span className="inline-flex min-w-0 items-center gap-1.5 text-xs text-slate-500">
                  <Building2 className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">Using {company.name}&apos;s context</span>
                </span>
              )
            )}
          </div>
        </form>
      </Card>

      {error && <Banner tone="error">{error}</Banner>}

      <ResultPanel result={result} loading={loading} resultLabel={mode.label} />
    </div>
  );
}
