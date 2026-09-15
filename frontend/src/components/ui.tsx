/**
 * Small shared UI pieces. Deliberately plain — no component library, just
 * Tailwind classes wrapped in functions so the pages stay readable.
 */

import type { LucideIcon } from "lucide-react";

export function PageHeader({
  title,
  description,
  whenToUse,
  icon: Icon,
}: {
  title: string;
  description: string;
  whenToUse?: string;
  icon?: LucideIcon;
}) {
  return (
    <header className="mb-7 border-b border-line pb-6">
      <div className="flex items-center gap-3">
        {Icon && (
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-line bg-white">
            <Icon className="h-5 w-5 text-brand" />
          </span>
        )}
        <h1 className="min-w-0 text-xl font-semibold tracking-tight sm:text-2xl">{title}</h1>
      </div>
      <p className="mt-3 max-w-3xl text-sm leading-relaxed text-slate-600">{description}</p>
      {whenToUse && (
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-500">{whenToUse}</p>
      )}
    </header>
  );
}

export function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
      {children}
    </h2>
  );
}

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  // Less padding on a phone: 24px a side costs a sixth of a 320px screen.
  return (
    <div className={`rounded-xl border border-line bg-white p-4 shadow-sm sm:p-6 ${className}`}>
      {children}
    </div>
  );
}

export function Button({
  children,
  variant = "primary",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  const styles =
    variant === "primary"
      ? "bg-brand text-white hover:bg-brand-dark disabled:bg-slate-300"
      : "border border-line bg-white text-slate-700 hover:bg-slate-50";

  return (
    <button
      {...props}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium transition-colors disabled:cursor-not-allowed ${styles} ${props.className ?? ""}`}
    >
      {children}
    </button>
  );
}

// 16px text on mobile is not a style choice: iOS Safari zooms the page in on
// focus for anything smaller, and the user is left scrolled sideways.
const fieldClasses =
  "w-full rounded-lg border border-line bg-white px-3 py-2.5 text-base text-ink outline-none transition-colors placeholder:text-slate-400 focus:border-brand focus:ring-2 focus:ring-brand/20 sm:text-sm";

export function Label({ children }: { children: React.ReactNode }) {
  return <label className="mb-1.5 block text-sm font-medium text-slate-700">{children}</label>;
}

export function TextInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={fieldClasses} />;
}

export function TextArea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`${fieldClasses} resize-y leading-relaxed`} />;
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={fieldClasses} />;
}

export function Banner({
  tone = "info",
  children,
}: {
  tone?: "info" | "warning" | "error";
  children: React.ReactNode;
}) {
  const tones = {
    info: "border-brand/20 bg-brand/5 text-slate-700",
    warning: "border-amber-200 bg-amber-50 text-amber-900",
    error: "border-red-200 bg-red-50 text-red-800",
  };

  return (
    <div className={`break-words rounded-lg border px-4 py-3 text-sm ${tones[tone]}`}>
      {children}
    </div>
  );
}

/** Small rounded label used for page types and other short scenario lists. */
export function Pill({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-md border border-line bg-slate-50 px-2.5 py-1 text-xs text-slate-600">
      {children}
    </span>
  );
}
