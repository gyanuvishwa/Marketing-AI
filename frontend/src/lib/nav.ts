/**
 * Sidebar navigation.
 *
 * Routes and icons are a UI concern, so they live here rather than coming
 * from the backend. The sidebar shows only tools that work today — nothing
 * is listed that a user can't actually use.
 */

import { Clock, LayoutDashboard, type LucideIcon } from "lucide-react";

import { TOOLS } from "@/lib/tools";

export type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
};

export const navItems: NavItem[] = [
  { label: "Dashboard", href: "/", icon: LayoutDashboard },
  ...TOOLS.map((tool) => ({ label: tool.name, href: tool.href, icon: tool.icon })),
  { label: "Previous Work", href: "/previous-work", icon: Clock },
];
