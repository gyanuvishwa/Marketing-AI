import { PageHeader } from "@/components/ui";
import { ToolIntro } from "@/components/ToolIntro";
import { StudioForm, type StudioMode } from "@/components/StudioForm";
import { toolByScreen } from "@/lib/tools";

const tool = toolByScreen["copy-studio"];

const modes: StudioMode[] = [
  {
    id: "write",
    label: "Write new copy",
    skillId: "copywriting",
    fields: [
      {
        name: "Page type",
        type: "select",
        options: [
          "Homepage",
          "Landing page",
          "Pricing page",
          "Feature page",
          "About page",
          "Product page",
        ],
      },
      {
        name: "Primary action you want visitors to take",
        type: "text",
        placeholder: "Start a free trial",
      },
      {
        name: "Brief",
        type: "textarea",
        rows: 6,
        required: true,
        placeholder:
          "What are we selling, who is it for, what should this page achieve, and any proof points or offers to include.",
      },
    ],
  },
  {
    id: "edit",
    label: "Improve existing copy",
    skillId: "copy-editing",
    fields: [
      {
        name: "What to focus on",
        type: "select",
        options: [
          "Full edit pass",
          "Tighten and shorten",
          "Make it clearer",
          "Make it more persuasive",
          "Refresh outdated content",
        ],
      },
      {
        name: "Copy to improve",
        type: "textarea",
        rows: 10,
        required: true,
        placeholder: "Paste the existing copy here.",
      },
      {
        name: "Anything we should know",
        type: "textarea",
        rows: 3,
        placeholder: "Constraints, things that must stay, audience notes.",
      },
    ],
  },
];

export default function CopyStudioPage() {
  return (
    <>
      <PageHeader
        icon={tool.icon}
        title={tool.name}
        description={tool.purpose}
        whenToUse={tool.whenToUse}
      />
      <ToolIntro tool={tool} />
      <StudioForm screen="copy-studio" modes={modes} submitLabel={tool.cta} />
    </>
  );
}
