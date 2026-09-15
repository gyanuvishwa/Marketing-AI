import { PageHeader } from "@/components/ui";
import { ToolIntro } from "@/components/ToolIntro";
import { StudioForm, type StudioMode } from "@/components/StudioForm";
import { toolByScreen } from "@/lib/tools";

const tool = toolByScreen["content-studio"];

const modes: StudioMode[] = [
  {
    id: "strategy",
    label: "Content plan",
    skillId: "content-strategy",
    fields: [
      {
        name: "What you need",
        type: "select",
        options: [
          "Content ideas for the next month",
          "Content pillars",
          "Topic clusters for SEO",
          "An editorial calendar",
          "A distribution plan",
        ],
      },
      {
        name: "Channel focus",
        type: "select",
        options: ["Blog", "Newsletter", "LinkedIn", "YouTube", "Mixed / not sure yet"],
      },
      {
        name: "Topic or theme",
        type: "text",
        placeholder: "Warehouse automation for mid-market logistics",
      },
      {
        name: "Business goal and constraints",
        type: "textarea",
        rows: 5,
        required: true,
        placeholder:
          "What this content should achieve, how much we can publish per week, who writes it, and anything we've already tried.",
      },
    ],
  },
];

export default function ContentStudioPage() {
  return (
    <>
      <PageHeader
        icon={tool.icon}
        title={tool.name}
        description={tool.purpose}
        whenToUse={tool.whenToUse}
      />
      <ToolIntro tool={tool} />
      <StudioForm screen="content-studio" modes={modes} submitLabel={tool.cta} />
    </>
  );
}
