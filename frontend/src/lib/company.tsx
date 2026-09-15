"use client";

/**
 * Which company this browser is working on.
 *
 * The backend used to answer that from a single file on the server
 * (`data/active-company.json`). That is fine on one laptop and wrong the
 * moment the app is deployed: if a colleague switches to Decor Mart while
 * you're waiting on a launch plan for Designmind.ai, the server-side answer
 * changes underneath you and your plan comes back in the wrong voice.
 *
 * So the selection lives in the browser instead, and every generation sends
 * the `company_id` it picked. Two browsers can hold two different companies
 * and neither can move the other.
 *
 * localStorage rather than sessionStorage: a marketer opening Copy Studio in a
 * second tab expects to still be on their company, and per-tab storage would
 * silently drop them back to the server default. Both are browser-scoped, so
 * this costs nothing in isolation and saves re-picking on every tab.
 *
 * The first visit has nothing stored, so it falls back to the server's saved
 * default — the same company the single-user version would have shown. From
 * then on the browser's own choice wins.
 */

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { api } from "@/lib/api";

const STORAGE_KEY = "marketing-ai:company-id";

export type SelectedCompany = {
  id: string;
  name: string;
};

type CompanyContextValue = {
  company: SelectedCompany | null;
  /** False until the stored selection has been read and checked. */
  ready: boolean;
  select: (company: SelectedCompany | null) => void;
};

const CompanyContext = createContext<CompanyContextValue | null>(null);

/** Reading storage can throw in a locked-down browser; never break the app. */
function readStoredId(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredId(id: string | null) {
  try {
    if (id) window.localStorage.setItem(STORAGE_KEY, id);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* private mode or blocked storage — the selection just won't persist */
  }
}

export function CompanyProvider({ children }: { children: React.ReactNode }) {
  const [company, setCompany] = useState<SelectedCompany | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function resolveSelection() {
      const storedId = readStoredId();

      // A stored id can be stale — the company may have been renamed, or this
      // may be a different backend. Confirm it still exists rather than
      // sending an id that will 404 on the first generation.
      if (storedId) {
        try {
          const list = await api.getCompanies();
          if (cancelled) return;
          const match = list.find((c) => c.id === storedId);
          if (match) {
            setCompany({ id: match.id, name: match.company_name });
            setReady(true);
            return;
          }
          writeStoredId(null);
        } catch {
          /* backend unreachable — fall through to the default */
        }
      }

      try {
        const ctx = await api.getContext();
        if (cancelled) return;
        if (ctx.id && ctx.company_name) setCompany({ id: ctx.id, name: ctx.company_name });
      } catch {
        /* no context yet, or the backend is down; the UI handles both */
      }
      if (!cancelled) setReady(true);
    }

    resolveSelection();
    return () => {
      cancelled = true;
    };
  }, []);

  const select = useCallback((next: SelectedCompany | null) => {
    setCompany(next);
    writeStoredId(next?.id ?? null);
  }, []);

  return (
    <CompanyContext.Provider value={{ company, ready, select }}>{children}</CompanyContext.Provider>
  );
}

export function useCompany(): CompanyContextValue {
  const value = useContext(CompanyContext);
  if (!value) throw new Error("useCompany must be used inside <CompanyProvider>");
  return value;
}
