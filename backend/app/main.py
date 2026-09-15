"""FastAPI app.

Request flow (this is the whole "backend architecture"):

    Next.js
      -> POST /api/generate {company_id, skill_id, inputs}
      -> skills.get_skill()          (Skill Registry: look up which skill)
      -> skills.load_skill_prompt()  (Skill Loader: read its SKILL.md)
      -> _resolve_company()          (Marketing Context for THIS request)
      -> prompt.build_system_prompt() / build_user_prompt()  (Prompt assembly)
      -> llm.generate(system, user)  (LLM Provider)
      -> history.add_entry(...)      (log it for the Dashboard)
      -> GenerateResponse            (Structured Response)
      -> Next.js renders the markdown

The company comes from the request, not from server-side state. Each browser
tracks the company it has selected and sends its id, so two people using the
deployed app at once cannot pull each other's context into a generation.
"""

import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import claims, context_store, history, llm, prompt
from .context_store import MarketingContext, context_as_prompt_block, load_context, save_context
from .skills import SKILL_REGISTRY, SkillNotFoundError, SkillUnavailableError, get_skill, load_skill_prompt

app = FastAPI(title="Marketing AI API")


def allowed_origins() -> list[str]:
    """Which browser origins may call this API.

    A comma-separated list, because a deployed frontend usually has more than
    one address worth allowing (the project URL and a custom domain, say).
    Named origins only — never `["*"]`. The API is unauthenticated, so the
    origin list is the only thing standing between it and any page on the web
    that fancies spending the team's Gemini quota.
    """
    raw = os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000")
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
    # Deliberately left off: nothing here uses cookies or an Authorization
    # header, and credentialed CORS is what makes a loose origin list
    # dangerous.
    allow_credentials=False,
)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/skills")
def list_skills():
    return list(SKILL_REGISTRY.values())


# ---- Marketing Context -----------------------------------------------------
# One context per company. The Company Name field is the switch: saving an
# unknown name creates a company, saving a known one updates it, and switching
# loads another one. Which company a *generation* uses is decided by the
# company_id on that request, not by these endpoints.


@app.get("/api/companies")
def get_companies():
    """Names for the Company Name field's suggestions."""
    return context_store.list_companies()


def _resolve_company(company_id: str | None) -> MarketingContext | None:
    """The one place a request turns a company id into a context.

    A supplied id is resolved strictly: an unknown one is a 404, never a quiet
    substitution of the active company, the first company, or blank fields —
    generating Decor Mart's launch plan under Designmind.ai's positioning is a
    far worse outcome than an error message.

    A missing or blank id means the caller didn't name a company (an older
    client, or a browser that hasn't picked one yet) and falls back to the
    saved default.
    """
    if not company_id:
        return load_context()

    company = context_store.load_company(company_id)
    if company is None:
        raise HTTPException(status_code=404, detail=f"No saved company with id '{company_id}'.")
    return company


@app.get("/api/context")
def get_context(company_id: str | None = None):
    """One company's context, or the saved default when none is named."""
    ctx = _resolve_company(company_id)
    return ctx if ctx is not None else MarketingContext()


@app.post("/api/context")
def update_context(ctx: MarketingContext):
    """Create or update one company, and make it the saved default."""
    if not ctx.company_name.strip():
        raise HTTPException(status_code=422, detail="Company name is required.")
    return save_context(ctx)


class SwitchRequest(BaseModel):
    company_name: str


@app.post("/api/context/switch")
def switch_company(req: SwitchRequest):
    """Load a saved company by name and make it the saved default.

    Returns 404 for an unknown name so the frontend can treat it as a new
    company and offer blank fields instead.

    The browser keeps its own copy of the selection and sends it with every
    generation; the default written here only decides what a *fresh* browser
    starts on.
    """
    ctx = context_store.find_company_by_name(req.company_name)
    if ctx is None:
        raise HTTPException(status_code=404, detail=f"No saved company named '{req.company_name}'.")

    context_store.set_active_company(ctx.id)
    return ctx


# ---- Generate (used by Copy Studio, Customer Research, Content Studio, ----
# ---- Campaign Builder — every screen that calls an LLM skill) -------------


class GenerateRequest(BaseModel):
    skill_id: str
    screen: str
    inputs: dict[str, str]
    # Which company this run is for. Optional so a client written before
    # browser-scoped selection still works, but every screen sends it.
    company_id: str | None = None


class UnverifiedClaim(BaseModel):
    claim: str
    category: str
    reason: str


class Verification(BaseModel):
    status: str = claims.CLEAN
    unverified_claims: list[UnverifiedClaim] = []


class GenerationStatus(BaseModel):
    """Whether the model got to finish. Defaults describe a complete answer."""

    truncated: bool = False
    reason: str | None = None


class GenerateResponse(BaseModel):
    id: str
    skill_id: str
    title: str
    content: str
    created_at: str
    # Echoed back so the screen can show which company it actually got, rather
    # than assuming the one it thinks it selected.
    company_id: str = ""
    company_name: str = ""
    # Added alongside the existing fields, so older consumers keep working.
    verification: Verification = Verification()
    generation_status: GenerationStatus = GenerationStatus()


@app.post("/api/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest):
    try:
        skill = get_skill(req.skill_id)
        skill_prompt = load_skill_prompt(req.skill_id)
    except SkillNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SkillUnavailableError as e:
        raise HTTPException(status_code=409, detail=str(e))

    # Resolved once, then frozen for the rest of this request. Everything
    # downstream — prompt, claim validation, history record — uses this same
    # object, so a company edited or switched elsewhere while the model is
    # still generating cannot change what this run was based on, and the saved
    # record can never describe a different context than the model saw.
    company = _resolve_company(req.company_id)
    context_snapshot = company.model_dump() if company else {}

    system_prompt = prompt.build_system_prompt(skill_prompt, context_as_prompt_block(company))
    user_prompt = prompt.build_user_prompt(req.inputs, deliverable=skill.name)

    # The LLM call is the one place we talk to an outside service, so it's the
    # one place worth catching errors. A missing key is something the user can
    # fix in .env (503); a failed call is not (502).
    # Every message here is scrubbed on the way out: this is the last point
    # before the text reaches a browser.
    try:
        generation = llm.generate(system_prompt, user_prompt, skill.max_output_tokens)
    except llm.ProviderNotConfiguredError as e:
        raise HTTPException(status_code=503, detail=llm.redact_secrets(str(e)))
    except llm.ProviderError as e:
        raise HTTPException(status_code=502, detail=llm.redact_secrets(str(e)))
    except Exception as e:
        # Deliberately not the exception's repr: an unexpected SDK failure
        # should not hand the user a traceback or a file path.
        raise HTTPException(
            status_code=502,
            detail=llm.redact_secrets(f"The AI provider returned an error: {e}"),
        )

    content = generation.text
    generation_status = {
        "truncated": generation.truncated,
        "reason": generation.truncation_reason,
    }

    # Deterministic safety net between the model and the user: flag factual
    # claims the model asserted that nothing we supplied supports. Truncated
    # output is still validated — a partial answer can carry a bad claim.
    verification = claims.validate_claims(
        content,
        context_snapshot=context_snapshot,
        user_inputs=req.inputs,
    )

    title_hint = next(iter(req.inputs.values()), "").strip().splitlines()
    title = f"{skill.name}: {title_hint[0][:60]}" if title_hint and title_hint[0] else skill.name

    entry = history.add_entry(
        skill_id=skill.id,
        screen=req.screen,
        title=title,
        company_id=company.id if company else "",
        company_name=company.company_name if company else "",
        inputs=req.inputs,
        output=content,
        provider=llm.active_provider(),
        model=llm.model_for(llm.active_provider()),
        # Copied in, not looked up later: editing this company's context
        # tomorrow must not rewrite what today's run was based on.
        context_snapshot=context_snapshot,
        verification=verification,
        generation_status=generation_status,
    )

    return GenerateResponse(
        id=entry["id"],
        skill_id=skill.id,
        title=title,
        content=content,
        created_at=entry["created_at"],
        company_id=company.id if company else "",
        company_name=company.company_name if company else "",
        verification=Verification(**verification),
        generation_status=GenerationStatus(**generation_status),
    )


# ---- History (Dashboard recent activity) -----------------------------------


@app.get("/api/history")
def get_history(limit: int = 20):
    return history.list_entries(limit=limit)
