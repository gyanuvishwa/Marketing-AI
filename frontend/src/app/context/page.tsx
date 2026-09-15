"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Loader2, Plus } from "lucide-react";

import {
  api,
  CompanyNotFoundError,
  type CompanySummary,
  type ContextFields,
  type MarketingContext,
} from "@/lib/api";
import { Banner, Button, Card, Label, PageHeader, TextArea, TextInput } from "@/components/ui";
import { ToolIntro } from "@/components/ToolIntro";
import { useCompany } from "@/lib/company";
import { toolByScreen } from "@/lib/tools";

const tool = toolByScreen["marketing-context"];

const FIELDS: {
  key: keyof ContextFields;
  label: string;
  hint: string;
  multiline?: boolean;
}[] = [
  {
    key: "product_description",
    label: "Product or service",
    hint: "What it does, in one or two plain sentences. No buzzwords.",
    multiline: true,
  },
  {
    key: "target_audience",
    label: "Target audience",
    hint: "Who buys it, their role, and the problem they're trying to solve.",
    multiline: true,
  },
  {
    key: "key_differentiators",
    label: "Positioning and value proposition",
    hint: "Why someone picks you over the alternatives, and the outcome they get.",
    multiline: true,
  },
  {
    key: "tone_of_voice",
    label: "Brand voice",
    hint: "How the brand sounds. E.g. direct, warm, technical, no hype.",
    multiline: true,
  },
  {
    key: "competitors",
    label: "Competitors",
    hint: "Who you're compared against, including 'doing nothing' or a spreadsheet.",
    multiline: true,
  },
];

const EMPTY_FIELDS: ContextFields = {
  product_description: "",
  target_audience: "",
  key_differentiators: "",
  tone_of_voice: "",
  competitors: "",
};

function fieldsOf(ctx: MarketingContext): ContextFields {
  return {
    product_description: ctx.product_description,
    target_audience: ctx.target_audience,
    key_differentiators: ctx.key_differentiators,
    tone_of_voice: ctx.tone_of_voice,
    competitors: ctx.competitors,
  };
}

export default function MarketingContextPage() {
  // This page is where the browser's company is chosen. Loading, switching and
  // saving all go through `select`, so the selection the studios send with
  // their requests can never drift from the name shown in this form.
  const { company: selected, ready: companyReady, select } = useCompany();

  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [companyName, setCompanyName] = useState("");
  const [values, setValues] = useState<ContextFields>(EMPTY_FIELDS);

  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [isNewCompany, setIsNewCompany] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // The company whose values are currently in the form, and whether the user
  // has edited them. Used to warn before a switch throws away unsaved work.
  const loadedName = useRef("");
  const [dirty, setDirty] = useState(false);

  const applyContext = useCallback(
    (ctx: MarketingContext) => {
      setCompanyName(ctx.company_name);
      setValues(fieldsOf(ctx));
      setUpdatedAt(ctx.company_name ? ctx.updated_at : null);
      setIsNewCompany(false);
      setDirty(false);
      loadedName.current = ctx.company_name;
      select(ctx.id && ctx.company_name ? { id: ctx.id, name: ctx.company_name } : null);
    },
    [select],
  );

  // Waits for the stored selection so the form opens on this browser's company
  // rather than flashing whichever one the server has as its default.
  useEffect(() => {
    if (!companyReady) return;

    Promise.all([api.getContext(selected?.id), api.getCompanies()])
      .then(([ctx, list]) => {
        applyContext(ctx);
        setCompanies(list);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load context."))
      .finally(() => setLoading(false));
    // Runs once the selection is known; later changes come from this form.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyReady]);

  /** The Company Name field is the switch: an existing name loads that
   *  company, an unknown one starts a fresh profile. */
  async function handleCompanyCommit(name: string) {
    const trimmed = name.trim();
    if (!trimmed || trimmed === loadedName.current) return;

    if (dirty) {
      const discard = window.confirm(
        `You have unsaved changes to "${loadedName.current || "this company"}".\n\n` +
          `Switch to "${trimmed}" and discard them?`,
      );
      if (!discard) {
        setCompanyName(loadedName.current);
        return;
      }
    }

    setError(null);
    try {
      applyContext(await api.switchCompany(trimmed));
    } catch (err) {
      if (err instanceof CompanyNotFoundError) {
        // Case 3: a name we've never seen. Blank fields, ready to fill in.
        setCompanyName(trimmed);
        setValues(EMPTY_FIELDS);
        setUpdatedAt(null);
        setIsNewCompany(true);
        setDirty(false);
        loadedName.current = trimmed;
        // Nothing to generate against until it's saved and has an id.
        select(null);
        return;
      }
      setError(err instanceof Error ? err.message : "Could not switch company.");
    }
  }

  function updateField(key: keyof ContextFields, value: string) {
    setValues((prev) => ({ ...prev, [key]: value }));
    setDirty(true);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!companyName.trim()) {
      setError("Enter a company name first.");
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const ctx = await api.saveContext({ ...values, company_name: companyName.trim() });
      applyContext(ctx);
      setCompanies(await api.getCompanies());
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save context.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader
        icon={tool.icon}
        title={tool.name}
        description={tool.purpose}
        whenToUse={tool.whenToUse}
      />
      <ToolIntro tool={tool} />

      {loading ? (
        <Card className="flex items-center gap-3 py-10 text-sm text-slate-600">
          <Loader2 className="h-4 w-4 animate-spin text-brand" />
          Loading your context…
        </Card>
      ) : (
        <div className="flex flex-col gap-6">
          {error && <Banner tone="error">{error}</Banner>}

          <Card>
            <form onSubmit={handleSave} className="flex flex-col gap-5">
              <div>
                <Label>Company name</Label>
                <TextInput
                  list="saved-companies"
                  value={companyName}
                  placeholder="Type a name, or pick a saved company"
                  onChange={(e) => setCompanyName(e.target.value)}
                  onBlur={(e) => handleCompanyCommit(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      handleCompanyCommit((e.target as HTMLInputElement).value);
                    }
                  }}
                />
                <datalist id="saved-companies">
                  {companies.map((c) => (
                    <option key={c.id} value={c.company_name} />
                  ))}
                </datalist>

                <p className="mt-1.5 text-xs text-slate-500">
                  {isNewCompany ? (
                    <span className="inline-flex items-center gap-1 font-medium text-brand">
                      <Plus className="h-3 w-3" />
                      New company — fill in the fields below and save.
                    </span>
                  ) : companies.length > 0 ? (
                    `Switch companies by choosing a saved name. ${companies.length} saved.`
                  ) : (
                    "Type your company name to get started."
                  )}
                </p>
              </div>

              {FIELDS.map((field) => (
                <div key={field.key}>
                  <Label>{field.label}</Label>
                  {field.multiline ? (
                    <TextArea
                      rows={3}
                      value={values[field.key]}
                      placeholder={field.hint}
                      onChange={(e) => updateField(field.key, e.target.value)}
                    />
                  ) : (
                    <TextInput
                      value={values[field.key]}
                      placeholder={field.hint}
                      onChange={(e) => updateField(field.key, e.target.value)}
                    />
                  )}
                </div>
              ))}

              <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line pt-5">
                <Button type="submit" disabled={saving}>
                  {saved ? <Check className="h-4 w-4" /> : null}
                  {saving ? "Saving…" : saved ? "Saved" : "Save context"}
                </Button>
                {saved && (
                  <span className="min-w-0 break-words text-sm font-medium text-emerald-700">
                    {companyName} saved — this browser is now working on it.
                  </span>
                )}
                {!saved && updatedAt && (
                  <span className="text-xs text-slate-500">
                    Last updated {new Date(updatedAt).toLocaleString()}
                  </span>
                )}
                {!saved && dirty && (
                  <span className="text-xs text-amber-700">Unsaved changes</span>
                )}
              </div>
            </form>
          </Card>

          <Banner>
            Each company keeps its own context. The company shown above is the one{" "}
            <strong>this browser</strong> is working on — Copy Studio, Customer Research, Content
            Studio and Campaign Builder all use it. Someone else switching companies in their own
            browser does not change yours.
          </Banner>
        </div>
      )}
    </>
  );
}
