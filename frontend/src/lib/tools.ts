/**
 * User-facing content for each tool.
 *
 * Everything a marketer reads about a tool lives here: what it does, when to
 * use it, what they hand over, and what they get back. The Dashboard cards
 * and the intro on each tool page both read from this, so the two can never
 * describe the same tool differently.
 *
 * Deliberately written in business language. The backend's skill ids
 * ("copywriting", "launch") are an implementation detail and never appear in
 * the interface.
 */

import {
  FileText,
  PenLine,
  Rocket,
  Target,
  Users,
  type LucideIcon,
} from "lucide-react";

export type Tool = {
  /** Matches the backend's `screen` value, used to label history entries. */
  screen: string;
  name: string;
  href: string;
  icon: LucideIcon;
  purpose: string;
  whenToUse: string;
  provide: string[];
  /** What the tool returns. Marketing Context uses `usedBy` instead. */
  youGet?: string[];
  /** Only for Marketing Context: which tools consume it. */
  usedBy?: string[];
  /** Page types or scenarios this tool suits. */
  goodFor?: string[];
  /** Compact workflow shown above the form. */
  steps?: string[];
  /**
   * Plain-English definitions for a tool whose output uses terms a first-time
   * marketer may not know. Only Content Studio needs this so far — the other
   * tools return things ("Headline", "Personas") that explain themselves.
   */
  glossary?: { term: string; definition: string }[];
  cta: string;
};

export const TOOLS: Tool[] = [
  {
    screen: "marketing-context",
    name: "Marketing Context",
    href: "/context",
    icon: Target,
    purpose:
      "Set up your product, audience, positioning, and brand voice once. Other marketing tools use this shared context to create more relevant output.",
    whenToUse:
      "Start here before using any other tool, and come back whenever your positioning changes.",
    provide: [
      "Product / service",
      "Target audience",
      "Positioning",
      "Value proposition",
      "Brand voice",
    ],
    usedBy: ["Copy Studio", "Customer Research", "Content Studio", "Campaign Builder"],
    cta: "Set up context",
  },
  {
    screen: "copy-studio",
    name: "Copy Studio",
    href: "/copy-studio",
    icon: PenLine,
    purpose:
      "Create conversion-focused copy for marketing pages using your saved product context and campaign goal.",
    whenToUse:
      "Use it when you need the words for a page you're about to build, or want to sharpen a page you already have.",
    provide: ["Page type", "Primary action", "Brief"],
    youGet: [
      "Headline",
      "Subheadline",
      "Core messaging",
      "Benefits",
      "Body copy",
      "CTA",
    ],
    goodFor: [
      "Homepage",
      "Landing Page",
      "Product Page",
      "Feature Page",
      "Pricing Page",
      "CTA / messaging",
    ],
    steps: ["Choose page type", "Define primary action", "Add brief", "Generate copy"],
    cta: "Create copy",
  },
  {
    screen: "customer-research",
    name: "Customer Research",
    href: "/customer-research",
    icon: Users,
    purpose:
      "Turn customer feedback, interviews, reviews, and research material into actionable marketing insights.",
    whenToUse:
      "Use it when you have raw customer material sitting around and need to know what it actually tells you.",
    provide: [
      "Reviews",
      "Interviews",
      "Survey responses",
      "Support feedback",
      "Transcripts",
    ],
    youGet: [
      "Personas",
      "Pain points",
      "Jobs To Be Done",
      "Voice of Customer",
      "Objections",
      "Buying motivations",
      "Key insights",
    ],
    cta: "Analyze research",
  },
  {
    screen: "content-studio",
    name: "Content Studio",
    href: "/content-studio",
    icon: FileText,
    purpose:
      "Turn your product strategy and customer understanding into a structured content plan.",
    whenToUse:
      "Use it when you need to answer \"what should we create, and why?\" rather than write a single piece.",
    provide: ["Business goal", "Audience", "Topic", "Existing product context"],
    youGet: [
      "Content pillars",
      "Content themes",
      "Topic ideas",
      "Recommended angles",
      "Content priorities",
      "Structured plan",
    ],
    glossary: [
      {
        term: "Content pillars",
        definition:
          "Broad recurring subjects the brand can consistently create content around.",
      },
      {
        term: "Content themes",
        definition: "Narrower recurring directions inside each pillar.",
      },
      { term: "Topic ideas", definition: "Specific pieces of content to create." },
      {
        term: "Recommended angles",
        definition: "How a topic should be presented to make it useful or interesting.",
      },
      {
        term: "Content priorities",
        definition: "What should be created first, based on audience and business value.",
      },
      {
        term: "Structured plan",
        definition:
          "An actionable organization of pillars, themes, topics, formats, priorities and calls to action.",
      },
    ],
    cta: "Plan content",
  },
  {
    screen: "campaign-builder",
    name: "Campaign Builder",
    href: "/campaign-builder",
    icon: Rocket,
    purpose:
      "Turn a product launch or campaign brief into a structured marketing plan with positioning, messaging, channel ideas, and execution guidance.",
    whenToUse:
      "Use it when you have something to launch and need a plan for how to launch it.",
    provide: ["Campaign goal", "Product", "Audience", "Timeline", "Campaign brief"],
    youGet: [
      "Campaign strategy",
      "Positioning",
      "Key messaging",
      "Content ideas",
      "Channel recommendations",
      "Launch plan",
    ],
    cta: "Build campaign plan",
  },
];

export const toolByScreen: Record<string, Tool> = Object.fromEntries(
  TOOLS.map((tool) => [tool.screen, tool]),
);
