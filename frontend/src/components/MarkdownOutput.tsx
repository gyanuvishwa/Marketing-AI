"use client";

/**
 * Renders a model's markdown answer so it can't break the page open sideways.
 *
 * Model output is the one thing on screen nobody wrote by hand: it arrives
 * with tables of unknown width, unbroken URLs, and code blocks with long
 * lines. On a 414px screen any of those pushed the whole layout wider than the
 * viewport and left every page scrolling horizontally.
 *
 * Two rules fix it:
 *
 * - Text wraps, including inside words that have no break opportunity, so a
 *   pasted URL can't set the page's minimum width.
 * - Things that genuinely cannot wrap — a table, a code block — scroll inside
 *   their own box. A table with its own scrollbar is fine; a page with one is
 *   not.
 *
 * This is shared by the two screens that show a result (Copy Studio and the
 * other studios via `ResultPanel`, and Previous Work). The repo's rule of
 * thumb is three callers before extracting something, and this has two — but
 * the table wrapper below is behaviour, not styling, and the bug it fixes
 * would have to be fixed identically in both places.
 */

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const PROSE_CLASSES = [
  "prose prose-slate max-w-3xl",
  "prose-headings:font-semibold prose-h1:text-xl prose-h2:text-lg prose-h3:text-base",
  // Long words and URLs wrap instead of widening the page.
  "break-words [overflow-wrap:anywhere]",
  // Code keeps its line breaks, so it scrolls in place rather than stretching.
  "prose-pre:overflow-x-auto prose-pre:bg-slate-900",
  "prose-table:text-sm",
].join(" ");

export function MarkdownOutput({ children }: { children: string }) {
  return (
    <article className={PROSE_CLASSES}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          // A wide table gets its own scroll container. Only `children` is
          // forwarded: react-markdown also passes its AST `node`, which React
          // would try to set as an attribute on the <table> element. GFM
          // tables carry no other props worth keeping.
          table: ({ children }) => (
            <div className="overflow-x-auto">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {children}
      </ReactMarkdown>
    </article>
  );
}
