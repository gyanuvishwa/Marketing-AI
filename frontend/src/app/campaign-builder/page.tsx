import { PageHeader } from "@/components/ui";
import { ToolIntro } from "@/components/ToolIntro";
import { StudioForm, type StudioMode } from "@/components/StudioForm";
import { toolByScreen } from "@/lib/tools";

const tool = toolByScreen["campaign-builder"];

const modes: StudioMode[] = [
  {
    id: "launch",
    label: "Campaign plan",
    skillId: "launch",
    fields: [
      {
        name: "Campaign type",
        type: "select",
        options: [
          "New product launch",
          "Feature announcement",
          "Beta / early access",
          "Waitlist campaign",
          "Product Hunt launch",
          "Rebrand or repositioning",
        ],
      },
      {
        name: "What are you launching",
        type: "textarea",
        rows: 5,
        required: true,
        placeholder: "Describe the product or feature and why it matters to customers.",
      },
      {
        name: "Timeline",
        type: "text",
        placeholder: "Ships in 3 weeks, announce the week after",
      },
      {
        name: "Goals and channels available",
        type: "textarea",
        rows: 4,
        placeholder:
          "What success looks like, the audience size you can reach, and which channels you own (list, socials, community, partners).",
      },
    ],
  },
];

export default function CampaignBuilderPage() {
  return (
    <>
      <PageHeader
        icon={tool.icon}
        title={tool.name}
        description={tool.purpose}
        whenToUse={tool.whenToUse}
      />
      <ToolIntro tool={tool} />
      <StudioForm screen="campaign-builder" modes={modes} submitLabel={tool.cta} />
    </>
  );
}
