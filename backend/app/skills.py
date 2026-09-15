"""Skill Registry + Skill Loader.

This is intentionally the simplest thing that could work: a plain Python
dict describing each skill, and a function that reads the matching
`SKILL.md` file off disk. No database, no plugin system, no dynamic
discovery magic.

A "skill" is just a markdown file written as an expert system prompt (see
`skills/README.md`). We use it as the LLM's system prompt, so the LLM
behaves like the persona/framework described in that file.
"""

from dataclasses import dataclass
from enum import Enum
from functools import lru_cache

from .config import SKILLS_DIR


class SkillStatus(str, Enum):
    AVAILABLE = "available"
    COMING_SOON = "coming_soon"


# Output room per skill, in tokens. Sized to the deliverable rather than set
# globally: a headline and a twelve-week content plan are not the same job, and
# one shared ceiling either cuts the long ones short or buys room the short
# ones never use. Content Studio proved the first half of that — a real plan
# came back cut off mid-sentence at the old flat 4096.
STANDARD_OUTPUT_TOKENS = 4096
EXTENDED_OUTPUT_TOKENS = 8192


@dataclass(frozen=True)
class SkillDef:
    id: str
    name: str
    description: str
    screen: str  # which frontend screen this skill powers
    status: SkillStatus
    folder: str | None = None  # skills/<folder>/SKILL.md
    max_output_tokens: int = STANDARD_OUTPUT_TOKENS


# The single source of truth for "what skills exist and where they show up".
# The frontend fetches this via GET /api/skills instead of hardcoding it.
#
# Every entry here is a skill a user can actually run. Capabilities that are
# only ideas do not appear: an MVP that advertises eight things it cannot do
# reads as unfinished rather than focused.
SKILL_REGISTRY: dict[str, SkillDef] = {
    "product-marketing": SkillDef(
        id="product-marketing",
        name="Marketing Context",
        description="Foundational product, audience, and positioning context used by every other skill.",
        screen="marketing-context",
        status=SkillStatus.AVAILABLE,
        folder="product-marketing",
    ),
    "copywriting": SkillDef(
        id="copywriting",
        name="Write New Copy",
        description="Write new marketing copy for a page from a brief.",
        screen="copy-studio",
        status=SkillStatus.AVAILABLE,
        folder="copywriting",
    ),
    "copy-editing": SkillDef(
        id="copy-editing",
        name="Edit Existing Copy",
        description="Improve, tighten, or refresh copy you already have.",
        screen="copy-studio",
        status=SkillStatus.AVAILABLE,
        folder="copy-editing",
    ),
    "customer-research": SkillDef(
        id="customer-research",
        name="Customer Research",
        description="Synthesize interviews, reviews, tickets, or transcripts into insight.",
        screen="customer-research",
        status=SkillStatus.AVAILABLE,
        folder="customer-research",
        # Personas, pain points, jobs-to-be-done, verbatim quotes and objections
        # in one pass — long by nature.
        max_output_tokens=EXTENDED_OUTPUT_TOKENS,
    ),
    "content-strategy": SkillDef(
        id="content-strategy",
        name="Content Strategy",
        description="Plan what content to create: topics, pillars, calendars.",
        screen="content-studio",
        status=SkillStatus.AVAILABLE,
        folder="content-strategy",
        # Pillars, themes, topic queue, angles and a calendar. This is the
        # deliverable that overran the old flat limit.
        max_output_tokens=EXTENDED_OUTPUT_TOKENS,
    ),
    "launch": SkillDef(
        id="launch",
        name="Launch / Campaign Plan",
        description="Plan a product launch, feature announcement, or campaign.",
        screen="campaign-builder",
        status=SkillStatus.AVAILABLE,
        folder="launch",
        # Phases, channels, assets and a timeline add up the same way.
        max_output_tokens=EXTENDED_OUTPUT_TOKENS,
    ),
}


class SkillNotFoundError(Exception):
    pass


class SkillUnavailableError(Exception):
    pass


def get_skill(skill_id: str) -> SkillDef:
    skill = SKILL_REGISTRY.get(skill_id)
    if skill is None:
        raise SkillNotFoundError(f"Unknown skill id: {skill_id}")
    return skill


@lru_cache(maxsize=None)
def load_skill_prompt(skill_id: str) -> str:
    """Read the SKILL.md for a skill and return its raw text.

    Cached because the file never changes while the server is running —
    no need to hit disk on every request.
    """
    skill = get_skill(skill_id)
    if skill.status is not SkillStatus.AVAILABLE or skill.folder is None:
        raise SkillUnavailableError(f"Skill '{skill_id}' is not available yet.")

    skill_file = SKILLS_DIR / skill.folder / "SKILL.md"
    if not skill_file.exists():
        raise SkillUnavailableError(f"SKILL.md missing for '{skill_id}' at {skill_file}")

    return skill_file.read_text(encoding="utf-8")
