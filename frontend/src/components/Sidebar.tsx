"use client";

/**
 * Navigation, in two shapes.
 *
 * On a laptop the sidebar is always there, which is the layout the app was
 * designed around. On a phone that same 16rem column eats most of a 414px
 * screen and squeezes the content into a strip, so below `lg` it becomes a top
 * bar with a drawer instead. Both read from the same `navItems`, so a new
 * screen appears in both without being added twice.
 *
 * The company indicator is here rather than on each page because the answer to
 * "whose copy am I about to generate?" has to be visible from everywhere now
 * that two browsers can be on two different companies at once.
 */

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Building2, Menu, Sparkles, X } from "lucide-react";

import { useCompany } from "@/lib/company";
import { navItems } from "@/lib/nav";

function Logo({ onClick }: { onClick?: () => void }) {
  return (
    // `-my-1.5 py-1.5` grows the tap target to 44px without moving the logo.
    <Link href="/" onClick={onClick} className="-my-1.5 flex items-center gap-2.5 py-1.5">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand">
        <Sparkles className="h-4 w-4 text-white" />
      </span>
      <span className="text-sm font-semibold tracking-tight text-white">Marketing AI</span>
    </Link>
  );
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <nav className="flex flex-col gap-0.5">
      {navItems.map((item) => {
        const isActive = pathname === item.href;
        const Icon = item.icon;

        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={isActive ? "page" : undefined}
            className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
              isActive
                ? "bg-brand font-medium text-white"
                : "text-slate-400 hover:bg-slate-800 hover:text-white"
            }`}
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span className="truncate">{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}

/** Which company this browser will generate for. Read-only: the Company Name
 *  field on Marketing Context is still the one place it's changed. */
function CompanyIndicator({ onNavigate }: { onNavigate?: () => void }) {
  const { company, ready } = useCompany();

  if (!ready) return null;

  return (
    <Link
      href="/context"
      onClick={onNavigate}
      className="mt-6 block rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2.5 transition-colors hover:border-slate-700"
    >
      <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
        Working on
      </span>
      <span className="mt-1 flex items-center gap-1.5 text-sm text-slate-300">
        <Building2 className="h-3.5 w-3.5 shrink-0 text-slate-500" />
        <span className="truncate">{company?.name ?? "No company selected"}</span>
      </span>
    </Link>
  );
}

/** Desktop only. Below `lg` the drawer in `MobileNav` takes over. */
export function Sidebar() {
  return (
    <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-800 bg-slate-900 px-3 py-5 lg:flex">
      <div className="mb-8 px-2">
        <Logo />
      </div>
      <NavLinks />
      <CompanyIndicator />
    </aside>
  );
}

export function MobileNav() {
  const [open, setOpen] = useState(false);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;

    closeRef.current?.focus();
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    // The drawer scrolls on its own; the page behind it must not.
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  function close() {
    setOpen(false);
    toggleRef.current?.focus();
  }

  return (
    <>
      <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-slate-800 bg-slate-900 px-4 py-3 lg:hidden">
        <Logo />
        <button
          ref={toggleRef}
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open navigation menu"
          aria-expanded={open}
          aria-controls="mobile-nav-drawer"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-slate-300 transition-colors hover:bg-slate-800 hover:text-white"
        >
          <Menu className="h-5 w-5" />
        </button>
      </header>

      {open && (
        <div className="lg:hidden">
          <div
            onClick={close}
            aria-hidden
            className="fixed inset-0 z-40 bg-slate-950/60 backdrop-blur-[1px]"
          />
          <div
            id="mobile-nav-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="fixed inset-y-0 left-0 z-50 flex w-[17rem] max-w-[85vw] flex-col overflow-y-auto border-r border-slate-800 bg-slate-900 px-3 py-4"
          >
            <div className="mb-6 flex items-center justify-between gap-3 px-2">
              <Logo onClick={() => setOpen(false)} />
              <button
                ref={closeRef}
                type="button"
                onClick={close}
                aria-label="Close navigation menu"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-slate-300 transition-colors hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* A tap on a link navigates, so the drawer must not stay over
                the page it just moved to. Focus is left to the route change
                rather than yanked back to the menu button. */}
            <NavLinks onNavigate={() => setOpen(false)} />
            <CompanyIndicator onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}
    </>
  );
}
