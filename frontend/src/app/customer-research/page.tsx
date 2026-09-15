import { PageHeader } from "@/components/ui";
import { ToolIntro } from "@/components/ToolIntro";
import { StudioForm, type StudioMode } from "@/components/StudioForm";
import { toolByScreen } from "@/lib/tools";

const tool = toolByScreen["customer-research"];

const modes: StudioMode[] = [
  {
    id: "research",
    label: "Customer research",
    skillId: "customer-research",
    fields: [
      {
        name: "What you want out of this",
        type: "select",
        options: [
          "Synthesize research I already have",
          "Build customer personas",
          "Find jobs-to-be-done",
          "Write interview questions",
          "Write a survey",
          "Plan where to mine online sources",
        ],
      },
      {
        name: "Who are we researching",
        type: "text",
        placeholder: "Ops managers at 50–200 person logistics companies",
      },
      {
        name: "Research material",
        type: "textarea",
        rows: 10,
        placeholder:
          "Paste customer reviews, interview notes, survey responses, support feedback, or call transcripts. Leave blank if you're starting from scratch.",
      },
      {
        name: "Specific question to answer",
        type: "textarea",
        rows: 3,
        required: true,
        placeholder: "Why do trial users drop off before inviting their team?",
      },
    ],
  },
];

export default function CustomerResearchPage() {
  return (
    <>
      <PageHeader
        icon={tool.icon}
        title={tool.name}
        description={tool.purpose}
        whenToUse={tool.whenToUse}
      />
      <ToolIntro tool={tool} />
      <StudioForm screen="customer-research" modes={modes} submitLabel={tool.cta} />
    </>
  );
}
