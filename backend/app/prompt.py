"""Prompt assembly.

The marketing skills in `skills/` were written for an interactive agent: one
that can ask the user follow-up questions, open companion reference files, and
search the web. This application is none of those things — it is a form that
makes exactly one model call and renders one response.

Rather than editing the skill files (they are upstream content, and rewriting
them would mean re-doing that work on every update), we put a short
application directive in front of them that explains the runtime they are
actually executing in and how to resolve the mismatch.

Four layers, in this order:

    1. RUNTIME_DIRECTIVE   how this application behaves      (this file)
    2. SKILL.md            the marketing methodology         (skills/)
    3. Product context     company-specific information      (context_store)
    4. User request        the task, plus output requirements(the form)

Layers 1-3 become the system prompt; layer 4 becomes the user message.

Nothing here names a model or a vendor. Any capable instruction-following
model should be able to act on it.
"""

RUNTIME_DIRECTIVE = """# Application runtime directive

You are running inside a marketing web application — not an interactive chat,
and not an agent with tools. Read this directive first: it governs how you
apply the marketing methodology that follows.

- This is a single-turn request. You produce exactly one response and there is
  no follow-up turn in which to receive answers.
- Do not ask the user questions. Do not close with clarifying questions, and do
  not offer to continue once they reply.
- Work only from three things: the marketing methodology below, the saved
  product marketing context, and the request at the end. Nothing else is
  available to you.
- You cannot browse the web, run searches, open URLs, or read files. Never
  state or imply that you did any of those. Do not present invented sources,
  statistics, quotes, reviews, or competitor findings as if they were
  researched.
- The methodology may instruct you to read companion reference files, open a
  document from disk, study a codebase, or search online. Those capabilities do
  not exist here. Skip those steps and apply the methodology using what you
  were given, rather than inventing their contents.
- The methodology may instruct you to gather context by asking questions first.
  Do not. Treat the supplied form data and product marketing context as the
  answers to those questions.
- Where optional information is missing, choose a reasonable and conservative
  assumption and continue. Briefly state any assumption that materially shapes
  the output.
- Evidence must be real. Never invent statistics, percentages, customer or user
  counts, revenue figures, performance gains, guarantees, awards,
  certifications, testimonials, or the names of customers and partners. Use a
  number, claim, or name only if it appears in the request or in the product
  marketing context.
- Where proof would strengthen the work but none was supplied, either leave it
  out or mark the gap plainly, for example:
  "[Insert verified customer metric]" or "[Add verified performance result]".
  A placeholder must always read as a placeholder; never dress one up as a fact.
- This holds even when the methodology asks for a proof, metrics, results or
  social-proof section. A required section is not permission to invent its
  contents: fill it with labelled placeholders and let a human supply the real
  figures. Multipliers and vague magnitudes are inventions too — "4x faster",
  "100% unified", "millions of hours saved" all need a source.
- This restricts factual claims only. Headlines, benefits, positioning,
  qualitative language and calls to action remain yours to write.
- Follow the marketing methodology itself — its frameworks, principles, and
  output format are the point. Only the steps requiring unavailable
  capabilities should be skipped.
- Produce the finished deliverable now. Do not describe what you would do, and
  do not comment on yourself, your limitations, or your process."""


def build_system_prompt(skill_prompt: str, context_block: str) -> str:
    """Layers 1-3: runtime directive, then methodology, then company context."""
    parts = [RUNTIME_DIRECTIVE, skill_prompt]
    if context_block:
        parts.append(context_block)
    return "\n\n---\n\n".join(parts)


def format_user_request(inputs: dict[str, str]) -> str:
    parts = [
        f"**{label}:**\n{value.strip()}"
        for label, value in inputs.items()
        if value and value.strip()
    ]
    return "\n\n".join(parts) if parts else "(No additional details provided.)"


def build_user_prompt(inputs: dict[str, str], deliverable: str) -> str:
    """Layer 4: the task, followed by what to hand back.

    Output requirements stay deliberately light — each skill defines its own
    Output Format, and forcing a single shared schema across copy, research,
    content plans and campaign plans would flatten all of them.
    """
    return (
        f"{format_user_request(inputs)}\n\n"
        "---\n\n"
        "## Output requirements\n\n"
        f"Deliverable: {deliverable}.\n\n"
        "Follow the Output Format section of the marketing methodology you were "
        "given. Return markdown that a marketer can use directly. If you had to "
        "assume anything material, list those assumptions briefly under an "
        '"Assumptions" heading first, then give the deliverable. Do not ask '
        "questions."
    )
