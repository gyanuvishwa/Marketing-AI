"""Deterministic claim validation.

Three real generations showed that prompt rules reduce invented facts but do
not eliminate them: a model asked to write a "proof section" will produce
proof-shaped text whether or not it has evidence. Adding a third prompt clause
made it worse, not better — the model simply avoided the literal examples the
clause named.

So this is the safety net, and it is ordinary Python: pattern detection plus
an evidence lookup against the only two things we actually know to be true —
the company's saved context and what the user typed into the form. No second
model call. Nothing probabilistic. The same input always produces the same
verdict, and its behaviour cannot drift when a model version changes.

It flags claims for a human to check. It never says a claim is false: it has
no way to know whether something is true in the world, only whether we were
told it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CLEAN = "clean"
REVIEW_REQUIRED = "review_required"

# ---- What counts as a numeric claim ----------------------------------------
# Deliberately narrow. A bare digit is usually structure ("## 2. Problem",
# "Step 1"), so a number only counts when it carries a unit, a magnitude, a
# separator, or a ranking marker.

_MAGNITUDE = r"(?:millions|million|billions|billion|thousands|thousand|bn|k|m|b)"
_TIME_UNIT = r"(?:second|minute|hour|day|week|month|quarter|year)s?"

NUMERIC_PATTERNS: list[tuple[str, str]] = [
    ("percentage", rf"\d+(?:\.\d+)?\s*%"),
    ("multiplier", rf"\b\d+(?:\.\d+)?\s*x\b"),
    ("currency", rf"[$€£]\s*\d[\d,.]*\s*{_MAGNITUDE}?|\b\d[\d,.]*\s*(?:dollars|usd|eur|gbp)\b"),
    ("magnitude", rf"\b\d[\d,.]*\s*{_MAGNITUDE}\b"),
    ("count_plus", r"\b\d[\d,.]*\+"),
    ("separated_count", r"\b\d{1,3}(?:,\d{3})+\b"),
    # One space or hyphen only: in a calendar table, "WEEK 1    WEEK 2" must
    # not read as the quantity "1 WEEK".
    ("time_quantity", rf"\b\d+(?:\.\d+)?[ \t-]?{_TIME_UNIT}\b"),
    ("ranking", r"#\s*\d+\b|\bno\.\s*\d+\b|\brank(?:ed)?\s+#?\d+\b"),
]

# Vague magnitudes are inventions too — "hundreds of hours" asserts a size.
VAGUE_MAGNITUDE = r"\b(?:hundreds|thousands|millions|billions|dozens|countless|numerous)\b"

SOCIAL_PROOF = r"""(?ix)
    \b(?:
        trusted\s+by | used\s+by | chosen\s+by | loved\s+by | relied\s+(?:on|upon)\s+by
      | teams?\s+rely\s+on | customers?\s+include | clients?\s+include
      | join\s+(?:the\s+)?(?:thousands|hundreds|millions|\d)
      | leading\s+(?:brands?|companies|teams?|retailers?)\s+(?:use|choose|trust|rely)
      | \d[\d,.]*\+?\s*(?:customers?|clients?|users?|teams?|brands?|companies)\s+(?:use|trust|rely|choose)
    )\b
"""

PERFORMANCE_VERB = r"""(?ix)
    \b(?:
        faster | quicker | slower | cheaper
      | reduces? | reduced | reduction
      | increases? | increased | boosts? | boosted
      | improves? | improved | improvement
      | saves? | saved | savings?
      | cuts? | accelerates? | doubles? | triples?
      | more\s+efficient | outperforms?
    )\b
"""

COMMERCIAL_FACT = r"""(?ix)
    \b(?:
        no\s+credit\s+card(?:\s+required)? | credit\s+card\s+required
      | free\s+trial | trial\s+period | money[\s-]back | refund
      | guarantee[ds]? | warranty
      | cancel\s+any\s*time | no\s+contract | no\s+setup\s+fee
      | starts?\s+at\s*[$€£] | per\s+(?:seat|user|month|year)
      | onboard(?:ing|ed)?\s+in | set\s*up\s+in | implementation\s+time
      | \d+[\s-]*minute\s+(?:demo|call|walkthrough|trial)
    )\b
"""

CREDENTIAL = r"""(?ix)
    \b(?:
        certified?\s+by | certification | iso\s*\d+ | soc\s*2 | gdpr[\s-]compliant
      | hipaa | pci[\s-]dss
      | award[\s-]?winning | awarded | winner\s+of | recognised\s+by | recognized\s+by
      | partner(?:ed|ship)?\s+with | official\s+partner
      | featured\s+in | as\s+seen\s+(?:in|on)
      | customer\s+logos? | testimonials?
      | g2\s+leader | gartner | forrester
    )\b
"""

# Enumeration words that make a number structural rather than factual.
STRUCTURAL_NOUNS = r"(?:step|section|part|option|phase|stage|module|chapter|tier|variant|version)s?"

CATEGORY_REASONS = {
    "numeric_metric": "Numeric claim not found in the supplied context or request",
    "social_proof": "Claims existing customers or endorsement that was not supplied",
    "performance_claim": "Performance improvement not supported by the supplied context or request",
    "commercial_fact": "Commercial or product term not found in the supplied context or request",
    "credential": "Award, certification or partnership not found in the supplied context or request",
}


@dataclass
class Claim:
    claim: str
    category: str
    reason: str
    evidence: str = ""
    # What actually tripped the detector. Used to recognise the same assertion
    # repeated in different sentences, so it is reported once.
    trigger: str = ""

    def as_dict(self) -> dict:
        data = {"claim": self.claim, "category": self.category, "reason": self.reason}
        if self.evidence:
            data["evidence"] = self.evidence
        return data


@dataclass
class Evidence:
    """Everything we are entitled to treat as true."""

    text: str = ""
    numbers: set[str] = field(default_factory=set)

    def mentions(self, phrase: str) -> bool:
        return bool(phrase) and phrase.lower() in self.text

    def has_number(self, token: str) -> bool:
        return _normalise_number(token) in self.numbers


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _normalise_number(token: str) -> str:
    """'10,000' and '10000' are the same figure; '10 million' keeps its word."""
    token = _normalise(token).replace(",", "").replace("+", "")
    token = re.sub(r"[\s-]+", " ", token)
    return token.strip(" .")


def _numbers_in(text: str) -> set[str]:
    found = set()
    pattern = rf"\d[\d,.]*[ \t-]?(?:%|x\b|{_MAGNITUDE}\b|{_TIME_UNIT}\b)?"
    for match in re.finditer(pattern, text, re.I):
        token = _normalise_number(match.group(0))
        if token:
            found.add(token)
            found.add(token.split(" ")[0])  # bare figure, e.g. "14" from "14 day"
    return found


def build_evidence(context_snapshot: dict | None, user_inputs: dict | None) -> Evidence:
    parts: list[str] = []
    for source in (context_snapshot or {}, user_inputs or {}):
        for key, value in source.items():
            if key in {"id", "created_at", "updated_at"}:
                continue
            if isinstance(value, str):
                parts.append(value)

    text = _normalise(" \n ".join(parts))
    return Evidence(text=text, numbers=_numbers_in(text))


def _segments(output: str) -> list[str]:
    """Split into reviewable fragments: list items, headings, sentences."""
    segments: list[str] = []
    for raw_line in (output or "").splitlines():
        line = raw_line.strip()
        if not line or set(line) <= {"-", "=", "*", "_", " "}:
            continue  # blank line or a horizontal rule
        line = re.sub(r"^#{1,6}\s+", "", line)         # heading markers (keeps "#1")
        line = re.sub(r"^>\s*", "", line)              # block quotes
        line = re.sub(r"^[-*+]\s+", "", line)          # bullets
        line = re.sub(r"^\d+[.)]\s+", "", line)        # ordered list markers
        line = re.sub(r"[*_`]", "", line)              # emphasis
        line = line.strip()
        if not line or len(line) < 3:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line):
            sentence = sentence.strip()
            if sentence:
                segments.append(sentence)
    return segments


def _numeric_tokens(segment: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    for label, pattern in NUMERIC_PATTERNS:
        for match in re.finditer(pattern, segment, re.I):
            token = match.group(0).strip()
            # "3 steps" is structure, not a claim.
            tail = segment[match.end(): match.end() + 24]
            if re.match(rf"\s*{STRUCTURAL_NOUNS}\b", tail, re.I):
                continue
            tokens.append((label, token))
    return tokens


def _check_segment(segment: str, evidence: Evidence) -> Claim | None:
    """Return a Claim if this segment asserts something we were not told."""
    lowered = segment.lower()

    # 1. Numbers with units, magnitudes or rankings.
    for _label, token in _numeric_tokens(segment):
        if not evidence.has_number(token):
            return Claim(
                segment, "numeric_metric", CATEGORY_REASONS["numeric_metric"],
                trigger=_normalise_number(token),
            )

    # 2. Social proof. Audience words in the context are not proof of customers,
    #    so this needs the evidence to itself talk about customers.
    match = re.search(SOCIAL_PROOF, segment)
    if match and not re.search(SOCIAL_PROOF, evidence.text):
        return Claim(
            segment, "social_proof", CATEGORY_REASONS["social_proof"],
            trigger=_normalise(match.group(0)),
        )

    # 3. Performance verbs only matter with a measurable attached. A bare
    #    "improves your workflow" is marketing language, not a claim.
    if re.search(PERFORMANCE_VERB, segment):
        vague = re.search(VAGUE_MAGNITUDE, lowered)
        if vague and not evidence.mentions(vague.group(0)):
            return Claim(
                segment, "performance_claim", CATEGORY_REASONS["performance_claim"],
                trigger=_normalise(vague.group(0)),
            )

    # 4. A vague magnitude on its own still asserts a size — "millions of
    #    signals", "thousands of dollars" — even without a performance verb.
    vague = re.search(VAGUE_MAGNITUDE, lowered)
    if vague and not evidence.mentions(vague.group(0)):
        return Claim(
            segment, "numeric_metric", CATEGORY_REASONS["numeric_metric"],
            trigger=_normalise(vague.group(0)),
        )

    # 5. Commercial terms: trials, pricing, guarantees, demo length.
    match = re.search(COMMERCIAL_FACT, segment)
    if match and not evidence.mentions(_normalise(match.group(0))):
        return Claim(
            segment, "commercial_fact", CATEGORY_REASONS["commercial_fact"],
            trigger=_normalise(match.group(0)),
        )

    # 6. Awards, certifications, partnerships, logos, testimonials.
    match = re.search(CREDENTIAL, segment)
    if match and not evidence.mentions(_normalise(match.group(0))):
        return Claim(
            segment, "credential", CATEGORY_REASONS["credential"],
            trigger=_normalise(match.group(0)),
        )

    return None


def validate_claims(
    generated_output: str,
    context_snapshot: dict | None = None,
    user_inputs: dict | None = None,
) -> dict:
    """Flag statements that assert facts we were never given.

    Returns `{"status": ..., "unverified_claims": [...]}`. Status is
    "review_required" when anything was flagged, otherwise "clean".
    """
    evidence = build_evidence(context_snapshot, user_inputs)

    claims: list[Claim] = []
    seen: set[str] = set()

    for segment in _segments(generated_output):
        claim = _check_segment(segment, evidence)
        if claim is None:
            continue
        # Same assertion, different sentence, reported once.
        key = f"{claim.category}:{claim.trigger or _normalise(claim.claim)}"
        if key in seen:
            continue
        seen.add(key)
        claims.append(claim)

    return {
        "status": REVIEW_REQUIRED if claims else CLEAN,
        "unverified_claims": [c.as_dict() for c in claims],
    }
