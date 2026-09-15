"""LLM Provider.

Three provider implementations and one dispatcher:

    _gemini_generate()     Google Gemini (google-genai SDK)
    _anthropic_generate()  Anthropic Messages API
    _mock_generate()       offline stand-in, no key or network needed
    generate()             picks one; the rest of the app only calls this

The providers are peer functions with the same signature, so none can drift
into depending on another and the mock can be used in tests with no risk of a
real API call. Adding a provider means adding one function and one registry
entry — nothing outside this file changes.

Each returns a `Generation`: the text, plus whether the model hit its output
ceiling before finishing. Callers need that second part — partial output looks
complete right up until the sentence that stops.

Selection is driven by `LLM_PROVIDER` (`gemini`, `anthropic`, or `mock`). If
it isn't set, we use Anthropic when its key is present and otherwise fall back
to the mock, so a fresh clone runs with no configuration at all.

A provider that is explicitly selected but missing its key raises rather than
quietly returning mock text — a request for real output should never be
answered with a placeholder that looks real.
"""

import logging
import os
from typing import NamedTuple

from anthropic import Anthropic
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

# Used when a caller doesn't specify a budget. Every real request passes the
# skill's own allowance (see skills.SkillDef.max_output_tokens).
MAX_OUTPUT_TOKENS = 4096
REQUEST_TIMEOUT_SECONDS = 120

TRUNCATED_BY_TOKEN_LIMIT = "max_output_tokens"

log = logging.getLogger(__name__)


class Generation(NamedTuple):
    """What a provider produced, plus whether it got to finish.

    A model that hits its output ceiling mid-sentence still returns useful
    text, so the partial answer is kept rather than discarded — but the caller
    has to be able to tell, otherwise a plan that stops halfway is presented as
    a complete one. That mistake shipped once; this type is the fix.
    """

    text: str
    truncated: bool = False
    truncation_reason: str | None = None


class ProviderNotConfiguredError(Exception):
    """Configuration is missing or wrong — the user can fix this in .env."""


class ProviderError(Exception):
    """The provider was called and the call failed."""


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


SECRET_ENV_VARS = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY")


def redact_secrets(text: str) -> str:
    """Scrub every configured key from a string on its way to the browser.

    Each provider already redacts its own key, so this is the second lock on
    the same door: it catches anything raised outside those paths — a new
    provider that forgets, or an SDK exception that surfaces somewhere
    unexpected. Cheap, and the failure it prevents is unrecoverable.
    """
    for name in SECRET_ENV_VARS:
        text = _redact(text, _env(name))
    return text


def _redact(text: str, secret: str) -> str:
    """Keep API keys out of error messages, logs, and HTTP responses.

    The SDKs send keys in headers rather than URLs, so this is belt-and-braces
    — but an error message travels to the browser, so it is worth the two
    lines.
    """
    if secret and secret in text:
        text = text.replace(secret, "***redacted***")
    return text


# ---- Providers -------------------------------------------------------------


def _mock_generate(system_prompt: str, user_prompt: str, max_output_tokens: int) -> Generation:
    return Generation(f"""> **Mock mode** — no model provider is configured, so this is a placeholder
> response instead of a real one. Set `LLM_PROVIDER` and the matching API key
> in your `.env` file (see `.env.example`) and restart the backend.

---

### What you asked for

{user_prompt.strip()}

---

### What the skill would use

This skill's system prompt is **{len(system_prompt)} characters** long and
would normally guide a real model through gathering context and producing an
expert-level marketing deliverable here.
""")


def _anthropic_generate(system_prompt: str, user_prompt: str, max_output_tokens: int) -> Generation:
    api_key = _env("ANTHROPIC_API_KEY")
    if not api_key:
        raise ProviderNotConfiguredError(
            "LLM_PROVIDER is 'anthropic' but ANTHROPIC_API_KEY is not set. "
            "Add it to your .env file and restart the backend."
        )

    client = Anthropic(api_key=api_key, timeout=REQUEST_TIMEOUT_SECONDS)

    try:
        response = client.messages.create(
            model=_env("LLM_MODEL") or DEFAULT_ANTHROPIC_MODEL,
            max_tokens=max_output_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
    except Exception as e:
        raise ProviderError(_redact(f"{type(e).__name__}: {e}", api_key))

    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise ProviderError("The model returned an empty response. Try again.")

    if getattr(response, "stop_reason", None) == "max_tokens":
        return Generation(text, truncated=True, truncation_reason=TRUNCATED_BY_TOKEN_LIMIT)
    return Generation(text)


def _gemini_generate(system_prompt: str, user_prompt: str, max_output_tokens: int) -> Generation:
    api_key = _env("GEMINI_API_KEY")
    if not api_key:
        raise ProviderNotConfiguredError(
            "LLM_PROVIDER is 'gemini' but GEMINI_API_KEY is not set. "
            "Add it to your .env file and restart the backend."
        )

    model = _env("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL

    # The same assembled prompt every other provider gets: the skill stack goes
    # in as the system instruction, the form data as the message.
    client = genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(timeout=REQUEST_TIMEOUT_SECONDS * 1000),
    )

    try:
        response = client.models.generate_content(
            model=model,
            contents=user_prompt,
            config=genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=max_output_tokens,
            ),
        )
    except genai_errors.ClientError as e:
        raise ProviderError(_gemini_client_error(e, model, api_key))
    except genai_errors.ServerError as e:
        # Include the provider's own message: a bare "503" gives no way to tell
        # a momentary blip from a model that is persistently over capacity.
        detail = _redact(str(getattr(e, "message", "") or e), api_key)
        raise ProviderError(
            f"Gemini is temporarily unavailable ({getattr(e, 'code', 'error')}) "
            f"for model '{model}'. {detail} Wait a moment and try again."
        )
    except Exception as e:
        detail = _redact(f"{type(e).__name__}: {e}", api_key)
        if "timeout" in detail.lower() or "timed out" in detail.lower():
            raise ProviderError(
                f"Gemini did not respond within {REQUEST_TIMEOUT_SECONDS} seconds. "
                "Try again, or shorten your input."
            )
        raise ProviderError(f"Could not reach Gemini. {detail}")

    text = (response.text or "").strip()
    if not text:
        raise ProviderError(_gemini_empty_response(response, model))

    # Partial text plus a MAX_TOKENS finish is the dangerous case: the response
    # looks successful and reads as finished until you reach the end, where it
    # simply stops. Keep the text, flag the cut.
    if _hit_token_limit(response):
        return Generation(text, truncated=True, truncation_reason=TRUNCATED_BY_TOKEN_LIMIT)
    return Generation(text)


def _hit_token_limit(response) -> bool:
    """True when Gemini stopped because it ran out of output budget."""
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return False
    finish = getattr(candidates[0], "finish_reason", None)
    return bool(finish) and str(finish).upper().endswith("MAX_TOKENS")


def _gemini_client_error(error: Exception, model: str, api_key: str) -> str:
    """Turn a Gemini client error into something a user can act on.

    Every branch carries the provider's own message through. Ours adds context
    but must never contradict it: a 404 can mean the model does not exist *or*
    that it has been retired for this key, and only the provider knows which.
    """
    code = getattr(error, "code", None)
    detail = _redact(str(getattr(error, "message", "") or "").strip(), api_key)
    suffix = f" {detail}" if detail else ""

    if code == 429:
        return (
            "Gemini rate limit reached. Wait a moment and try again, or check "
            f"the quota on your API key.{suffix}"
        )
    if code in (400, 401, 403):
        return (
            "Gemini rejected the request — usually an invalid or restricted API "
            f"key, or a model name your key can't access (currently '{model}'). "
            f"Check GEMINI_API_KEY and GEMINI_MODEL in your .env file.{suffix}"
        )
    if code == 404:
        return (
            f"Gemini could not use the model '{model}'. It may not exist, or it "
            f"may no longer be available to your API key. Check GEMINI_MODEL in "
            f"your .env file.{suffix}"
        )
    return _redact(f"Gemini returned an error ({code}): {error}", api_key)


def _gemini_empty_response(response, model: str) -> str:
    """Empty text usually means a safety block or a truncated response."""
    blocked = getattr(getattr(response, "prompt_feedback", None), "block_reason", None)
    if blocked:
        return f"Gemini blocked this request ({blocked}). Try rewording your input."

    if _hit_token_limit(response):
        return (
            "Gemini hit the output limit before producing any text. Try a "
            "shorter brief."
        )
    return f"Gemini ({model}) returned an empty response. Try again."


PROVIDERS = {
    "mock": _mock_generate,
    "anthropic": _anthropic_generate,
    "gemini": _gemini_generate,
}


# ---- Dispatch --------------------------------------------------------------


def active_provider() -> str:
    """Which provider a request would use right now."""
    explicit = _env("LLM_PROVIDER").lower()
    if explicit:
        return explicit
    return "anthropic" if _env("ANTHROPIC_API_KEY") else "mock"


def generate(
    system_prompt: str,
    user_prompt: str,
    max_output_tokens: int = MAX_OUTPUT_TOKENS,
) -> Generation:
    """Run one request against the configured provider.

    `max_output_tokens` is the calling skill's allowance — a headline needs far
    less room than a quarter's content plan, and one global ceiling either
    truncates the long deliverables or overpays for the short ones.
    """
    name = active_provider()
    provider = PROVIDERS.get(name)

    if provider is None:
        raise ProviderNotConfiguredError(
            f"LLM_PROVIDER is set to '{name}', which isn't a provider. "
            f"Use one of: {', '.join(sorted(PROVIDERS))}."
        )

    # Records which provider and model served a request. Never the key.
    log.info(
        "llm request: provider=%s model=%s max_output_tokens=%s",
        name,
        model_for(name),
        max_output_tokens,
    )
    return provider(system_prompt, user_prompt, max_output_tokens)


def model_for(name: str) -> str:
    if name == "gemini":
        return _env("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    if name == "anthropic":
        return _env("LLM_MODEL") or DEFAULT_ANTHROPIC_MODEL
    return "n/a"
