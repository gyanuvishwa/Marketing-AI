/**
 * The compact orientation panel at the top of every tool page.
 *
 * It answers the two questions a first-time user has once they know what the
 * page is for: what do I hand over, and what do I get back. Kept to a single
 * scan-height panel on purpose — this is orientation, not a tutorial.
 */

import { Check, ChevronRight } from "lucide-react";

import { Pill } from "@/components/ui";
import type { Tool } from "@/lib/tools";

function Column({
  heading,
  items,
  checked = false,
}: {
  heading: string;
  items: string[];
  checked?: boolean;
}) {
  return (
    <div className="bg-white p-4 sm:p-5">
      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
        {heading}
      </h3>
      <ul className="flex flex-col gap-1.5">
        {items.map((item) => (
          <li key={item} className="flex min-w-0 items-start gap-2 text-sm text-slate-700">
            {checked ? (
              <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand" />
            ) : (
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
            )}
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ToolIntro({ tool }: { tool: Tool }) {
  return (
    <section className="mb-6 flex flex-col gap-4">
      {tool.steps && (
        <ol className="flex flex-wrap items-center gap-x-1.5 gap-y-2">
          {tool.steps.map((step, index) => (
            <li key={step} className="flex min-w-0 items-center gap-1.5">
              {index > 0 && <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-300" />}
              <span className="rounded-lg border border-line bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 sm:px-3">
                {step}
              </span>
            </li>
          ))}
        </ol>
      )}

      <div className="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2">
        <Column heading="You provide" items={tool.provide} />
        {tool.usedBy ? (
          <Column heading="Used by" items={tool.usedBy} checked />
        ) : (
          <Column heading="You get" items={tool.youGet ?? []} checked />
        )}
      </div>

      {tool.glossary && (
        <div className="rounded-xl border border-line bg-white p-4 sm:p-5">
          <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
            What these mean
          </h3>
          <dl className="grid gap-x-8 gap-y-2.5 sm:grid-cols-2">
            {tool.glossary.map(({ term, definition }) => (
              <div key={term}>
                <dt className="text-sm font-medium text-slate-900">{term}</dt>
                <dd className="text-sm leading-relaxed text-slate-600">{definition}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {tool.goodFor && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Good for
          </span>
          {tool.goodFor.map((item) => (
            <Pill key={item}>{item}</Pill>
          ))}
        </div>
      )}
    </section>
  );
}
