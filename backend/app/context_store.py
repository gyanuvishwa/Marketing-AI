"""Storage for Marketing Context, one record per company.

Layout:

    data/companies/<slug>.json   one file per company
    data/active-company.json     the last company saved or switched to

The Company Name field is the switch: saving a name that doesn't exist creates
a company, saving one that does updates it, and switching to one makes it
active. There is no separate "create company" step.

Company ids are slugs derived from the name, so a name can never be used as a
filesystem path directly.

**`active-company.json` is not authoritative for generation.** It is a single
global value, and once two browsers use the same backend, one of them changing
it must never change what the other generates. Each browser now sends the
`company_id` it has selected and `main.generate` resolves that (see
`load_company`). This file survives as the *default* a browser starts from
before it has chosen anything, and for the older single-browser endpoints.
"""

from datetime import datetime, timezone
import json
import re

from pydantic import BaseModel, Field

from .config import CONTEXT_FILE, DATA_DIR
from .storage import DATA_LOCK, atomic_write_json, atomic_write_text

# Legacy single-company file, kept for migration and left on disk afterwards.
CONTEXT_JSON_FILE = DATA_DIR / "product-marketing.json"

COMPANIES_DIR = DATA_DIR / "companies"
ACTIVE_COMPANY_FILE = DATA_DIR / "active-company.json"

CONTEXT_FIELDS = (
    "product_description",
    "target_audience",
    "key_differentiators",
    "tone_of_voice",
    "competitors",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MarketingContext(BaseModel):
    """One company's context. `id` is derived from the name on save."""

    id: str = ""
    company_name: str = ""
    product_description: str = ""
    target_audience: str = ""
    key_differentiators: str = ""
    tone_of_voice: str = ""
    competitors: str = ""
    created_at: str = ""
    updated_at: str = Field(default_factory=_now)


class CompanySummary(BaseModel):
    id: str
    company_name: str
    updated_at: str


def slugify(company_name: str) -> str:
    """A safe, stable file id for a company name.

    Only lowercase letters, digits and hyphens survive, so the result can
    never escape the companies directory or name a device file.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", company_name.strip().lower()).strip("-")[:64]
    if not slug:
        # Names made entirely of punctuation still need somewhere to live.
        slug = "company-" + str(abs(hash(company_name.strip())) % 10**8)
    return slug


def _company_file(company_id: str):
    # Re-slugging defends against a caller passing something path-like.
    return COMPANIES_DIR / f"{slugify(company_id)}.json"


# ---- Reading ---------------------------------------------------------------


def list_companies() -> list[CompanySummary]:
    _migrate_legacy_context_if_needed()
    if not COMPANIES_DIR.exists():
        return []

    companies = []
    for path in COMPANIES_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        companies.append(
            CompanySummary(
                id=data.get("id", path.stem),
                company_name=data.get("company_name", path.stem),
                updated_at=data.get("updated_at", ""),
            )
        )
    return sorted(companies, key=lambda c: c.company_name.lower())


def load_company(company_id: str) -> MarketingContext | None:
    _migrate_legacy_context_if_needed()
    path = _company_file(company_id)
    if not path.exists():
        return None
    return MarketingContext(**json.loads(path.read_text(encoding="utf-8")))


def find_company_by_name(company_name: str) -> MarketingContext | None:
    return load_company(slugify(company_name))


def get_active_company_id() -> str | None:
    _migrate_legacy_context_if_needed()
    if not ACTIVE_COMPANY_FILE.exists():
        return None
    try:
        return json.loads(ACTIVE_COMPANY_FILE.read_text(encoding="utf-8")).get("company_id")
    except json.JSONDecodeError:
        return None


def load_context() -> MarketingContext | None:
    """The last-saved/switched company's context.

    This is the *default* a browser is offered when it has not selected a
    company yet. Generation resolves `load_company(request.company_id)`
    instead, so this global value can never decide what another browser's
    request is based on.
    """
    company_id = get_active_company_id()
    if not company_id:
        return None
    return load_company(company_id)


# ---- Writing ---------------------------------------------------------------


def set_active_company(company_id: str) -> None:
    """Record the default a browser gets before it has picked a company.

    Deliberately not read during generation — see the module docstring.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_json(ACTIVE_COMPANY_FILE, {"company_id": company_id})


def save_context(ctx: MarketingContext) -> MarketingContext:
    """Create or update one company, and make it the active one.

    Writes only this company's file, so saving one company can never touch
    another's values.
    """
    _migrate_legacy_context_if_needed()
    COMPANIES_DIR.mkdir(parents=True, exist_ok=True)

    # Read-modify-write: created_at is carried over from the file on disk, so
    # two saves of the same company landing together must not interleave.
    with DATA_LOCK:
        ctx.id = slugify(ctx.company_name)
        existing = load_company(ctx.id)
        ctx.created_at = existing.created_at if existing and existing.created_at else _now()
        ctx.updated_at = _now()

        atomic_write_text(_company_file(ctx.id), ctx.model_dump_json(indent=2))
        set_active_company(ctx.id)

        # Human-readable artifact for the last-saved company (see docs).
        atomic_write_text(CONTEXT_FILE, _render_markdown(ctx))
    return ctx


# ---- Migration -------------------------------------------------------------


def _migrate_legacy_context_if_needed() -> None:
    """Move the old single-company file into the per-company store.

    Runs once: after it, `data/companies/` exists and is authoritative. The
    original file is deliberately left on disk as a backup — this deletes
    nothing.
    """
    if COMPANIES_DIR.exists() or not CONTEXT_JSON_FILE.exists():
        return

    try:
        data = json.loads(CONTEXT_JSON_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return

    name = (data.get("company_name") or "").strip()
    if not name:
        return

    COMPANIES_DIR.mkdir(parents=True, exist_ok=True)
    company = MarketingContext(**data)
    company.id = slugify(name)
    company.created_at = data.get("updated_at") or _now()
    company.updated_at = data.get("updated_at") or _now()

    atomic_write_text(_company_file(company.id), company.model_dump_json(indent=2))
    set_active_company(company.id)


# ---- Prompt rendering ------------------------------------------------------


def _render_markdown(ctx: MarketingContext) -> str:
    return f"""# Product Marketing Context

_Last updated: {ctx.updated_at}_

## Company
{ctx.company_name or "_Not set yet._"}

## Product
{ctx.product_description or "_Not set yet._"}

## Target Audience
{ctx.target_audience or "_Not set yet._"}

## Key Differentiators
{ctx.key_differentiators or "_Not set yet._"}

## Tone of Voice
{ctx.tone_of_voice or "_Not set yet._"}

## Competitors
{ctx.competitors or "_Not set yet._"}
"""


def context_as_prompt_block(ctx: MarketingContext | None = None) -> str:
    """Text to prepend to a skill's system prompt, or "" if no context yet.

    Defaults to the active company. A caller can pass a specific context to
    render a historical snapshot instead.
    """
    if ctx is None:
        ctx = load_context()
    if ctx is None:
        return ""
    return (
        "The following is the team's product marketing context. "
        "Use it instead of asking the user to repeat themselves:\n\n"
        f"{_render_markdown(ctx)}"
    )
