/**
 * Every call to the FastAPI backend goes through this file.
 *
 * Why one file: if the backend URL, error handling, or auth ever changes,
 * there is exactly one place to change it — no `fetch` calls scattered
 * across a dozen components.
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type MarketingContext = {
  id: string;
  company_name: string;
  product_description: string;
  target_audience: string;
  key_differentiators: string;
  tone_of_voice: string;
  competitors: string;
  created_at: string;
  updated_at: string;
};

export type CompanySummary = {
  id: string;
  company_name: string;
  updated_at: string;
};

/** The editable context fields, without the server-managed metadata. */
export type ContextFields = Omit<
  MarketingContext,
  "id" | "company_name" | "created_at" | "updated_at"
>;

/** Thrown when switching to a company name that isn't saved yet. */
export class CompanyNotFoundError extends Error {}

export type UnverifiedClaim = {
  claim: string;
  category: string;
  reason: string;
};

export type Verification = {
  status: "clean" | "review_required";
  unverified_claims: UnverifiedClaim[];
};

/** Whether the model ran out of room before finishing. Absent on older
 *  records, which are treated as complete. */
export type GenerationStatus = {
  truncated: boolean;
  reason: string | null;
};

export type GenerateResponse = {
  id: string;
  skill_id: string;
  title: string;
  content: string;
  created_at: string;
  /** The company the backend actually generated for. Echoed back so a screen
   *  can show what it got rather than what it assumed. Absent on older
   *  records. */
  company_id?: string;
  company_name?: string;
  /** Absent on records created before claim validation existed. */
  verification?: Verification;
  generation_status?: GenerationStatus;
};

/**
 * One past generation. The backend returns the whole record, so Previous Work
 * can show the output without a second request. Fields added after a record
 * was written are optional — old entries stay readable.
 */
export type HistoryEntry = {
  id: string;
  skill_id: string;
  screen: string;
  title: string;
  created_at: string;
  company_id?: string;
  company_name?: string;
  inputs?: Record<string, string>;
  output?: string;
  provider?: string;
  model?: string;
  verification?: Verification;
  generation_status?: GenerationStatus;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    ...init,
  });

  if (!res.ok) {
    // FastAPI sends errors as {"detail": "..."} — show just that part.
    const body = await res.text();
    let message = body || `Request failed: ${res.status}`;
    try {
      message = JSON.parse(body).detail ?? message;
    } catch {
      /* not JSON — show the raw body */
    }
    throw new Error(message);
  }

  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),

  /** One company's context. Without an id the backend returns the saved
   *  default, which is only what a browser should use before it has picked
   *  a company of its own. */
  getContext: (companyId?: string) =>
    request<MarketingContext>(
      companyId ? `/api/context?company_id=${encodeURIComponent(companyId)}` : "/api/context",
    ),

  getCompanies: () => request<CompanySummary[]>("/api/companies"),

  saveContext: (ctx: ContextFields & { company_name: string }) =>
    request<MarketingContext>("/api/context", {
      method: "POST",
      body: JSON.stringify(ctx),
    }),

  /** Load a saved company and make it active. Throws CompanyNotFoundError if
   *  the name isn't saved yet, which the UI treats as "new company". */
  switchCompany: async (companyName: string) => {
    const res = await fetch(`${API_URL}/api/context/switch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({ company_name: companyName }),
    });

    if (res.status === 404) throw new CompanyNotFoundError(companyName);
    if (!res.ok) throw new Error(await res.text());
    return res.json() as Promise<MarketingContext>;
  },

  /**
   * Run a skill. `companyId` is the company this browser has selected — the
   * backend resolves the context from it rather than from server-side state,
   * so a colleague switching companies can't change what comes back here.
   */
  generate: (
    skillId: string,
    screen: string,
    inputs: Record<string, string>,
    companyId?: string,
  ) =>
    request<GenerateResponse>("/api/generate", {
      method: "POST",
      body: JSON.stringify({ skill_id: skillId, screen, inputs, company_id: companyId ?? null }),
    }),

  getHistory: (limit = 10) => request<HistoryEntry[]>(`/api/history?limit=${limit}`),
};
