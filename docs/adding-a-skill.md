# Adding a skill

How to add a new marketing skill and the screen that runs it. Budget about
30 minutes. We'll use **SEO** as the example.

The MVP ships six skills and does not list placeholders for the rest, so
adding one means creating the registry entry, not flipping a flag.

## 1. Download the skill file

The upstream library has ~50 skills. Pick the folder you want from
[coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills/tree/main/skills)
and copy its `SKILL.md` into `skills/<name>/SKILL.md`.

```bash
mkdir -p skills/seo-audit
curl -o skills/seo-audit/SKILL.md \
  https://raw.githubusercontent.com/coreyhaines31/marketingskills/main/skills/seo-audit/SKILL.md
```

Read the file. The `description` in its frontmatter tells you what the skill
is for, and the body tells you what inputs it expects — that's what your form
fields should collect.

## 2. Register it

In `backend/app/skills.py`, add an entry to `SKILL_REGISTRY`:

```python
"seo-audit": SkillDef(
    id="seo-audit",
    name="SEO Audit",
    description="Audit a page or site for search visibility issues.",
    screen="seo",
    status=SkillStatus.AVAILABLE,
    folder="seo-audit",
    # Optional. Defaults to STANDARD_OUTPUT_TOKENS (4,096). Use
    # EXTENDED_OUTPUT_TOKENS (8,192) for long, multi-section deliverables —
    # plans, research syntheses — or they come back truncated.
    max_output_tokens=STANDARD_OUTPUT_TOKENS,
),
```

The `folder` must match the directory name under `skills/`. The `screen` is
what groups skills together on the Dashboard.

## 3. Build the page

Create `frontend/src/app/seo/page.tsx`. Copy an existing studio page and
change the fields — `content-studio/page.tsx` is a good template:

```tsx
import { Search } from "lucide-react";

import { PageHeader } from "@/components/ui";
import { StudioForm, type StudioMode } from "@/components/StudioForm";

const modes: StudioMode[] = [
  {
    id: "audit",
    label: "SEO audit",
    skillId: "seo-audit",          // must match the registry id
    fields: [
      { name: "URL to audit", type: "text", required: true },
      { name: "Target keywords", type: "textarea", rows: 3 },
    ],
  },
];

export default function SeoPage() {
  return (
    <>
      <PageHeader icon={Search} title="SEO" description="..." />
      <StudioForm screen="seo" modes={modes} submitLabel="Run audit" />
    </>
  );
}
```

Field `name` values are sent to the model as prompt labels, so write them as
clear English questions rather than variable names.

## 4. Describe it for users

Add an entry to `TOOLS` in `frontend/src/lib/tools.ts`. This one object feeds
the sidebar link, the Dashboard card, and the intro panel on the page, so the
three can never describe the tool differently:

```ts
{
  screen: "seo",              // must match the registry's `screen`
  name: "SEO",
  href: "/seo",
  icon: Search,
  purpose: "Find what's holding a page back in search.",
  whenToUse: "Use it before a rewrite, not after.",
  provide: ["URL", "Target keywords"],
  youGet: ["Issues found", "Fixes, prioritised"],
  cta: "Run audit",
}
```

Nothing else needs touching — `nav.ts` builds the sidebar from `TOOLS`.

## 5. Restart and test

The skill loader caches files, so restart the backend:

```bash
cd backend && uv run uvicorn app.main:app --reload
```

Then open the new screen and generate something. If you get "Skill
'seo-audit' is not available yet", the `folder` name in the registry doesn't
match the directory under `skills/`.

## Choosing fields

The temptation is to add a field for every question the skill asks. Don't —
three or four good fields beat a twelve-field form nobody fills in. A useful
pattern, used by every existing screen:

1. A **select** for the variant of the task ("what do you need?")
2. One or two **short text** fields for specifics
3. One **required textarea** for the brief, where the user says what they
   actually want

The skill's own instructions handle the rest.
