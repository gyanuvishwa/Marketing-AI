"""Deployment configuration: paths, CORS, and the files the image must carry.

Everything here fails silently in the worst possible place — in production,
after a deploy, on somebody else's machine. A `DATA_DIR` that quietly resolves
to the container's own disk loses the run history on the next deploy. A
`skills/` directory left out of the image turns every generation into a 409. An
origin list that ends up as `["*"]` opens an unauthenticated API to the web.

None of it touches a provider or the real `data/` directory: `conftest.py`
clears every provider key and redirects every storage path, and the checks
below only read.
"""

from pathlib import Path

from app import config, skills
from app.main import allowed_origins

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


# ---- DATA_DIR / SKILLS_DIR -------------------------------------------------


def test_unset_directory_falls_back_to_the_repo(monkeypatch):
    """Local development must keep working with no environment set at all."""
    monkeypatch.delenv("DATA_DIR", raising=False)
    default = REPO_ROOT / "data"
    assert config.dir_from_env("DATA_DIR", default) == default


def test_blank_directory_is_treated_as_unset(monkeypatch):
    """An empty box in a deployment dashboard is not a request for `cwd`."""
    default = REPO_ROOT / "data"
    for blank in ("", "   ", "\t"):
        monkeypatch.setenv("DATA_DIR", blank)
        assert config.dir_from_env("DATA_DIR", default) == default


def test_a_set_directory_overrides_the_default(monkeypatch, tmp_path):
    """This is the whole mechanism: production points DATA_DIR at the volume."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "volume"))
    resolved = config.dir_from_env("DATA_DIR", REPO_ROOT / "data")

    assert resolved == (tmp_path / "volume").resolve()
    assert resolved.is_absolute()
    assert REPO_ROOT not in resolved.parents  # nothing left pointing into the repo


def test_surrounding_whitespace_does_not_break_the_path(monkeypatch, tmp_path):
    """Pasting a value into a web form tends to bring a space along."""
    monkeypatch.setenv("DATA_DIR", f"  {tmp_path}  ")
    assert config.dir_from_env("DATA_DIR", REPO_ROOT / "data") == tmp_path.resolve()


def test_defaults_resolve_inside_the_repository():
    """With nothing set, both directories are the ones the repo already has."""
    assert config.DATA_DIR == REPO_ROOT / "data"
    assert config.SKILLS_DIR == REPO_ROOT / "skills"


def test_derived_files_follow_data_dir():
    """The history and markdown paths must move with DATA_DIR, not be pinned."""
    assert config.HISTORY_FILE.parent == config.DATA_DIR
    assert config.CONTEXT_FILE.parent == config.DATA_DIR


# ---- CORS ------------------------------------------------------------------


def test_cors_defaults_to_the_local_frontend(monkeypatch):
    monkeypatch.delenv("FRONTEND_ORIGIN", raising=False)
    assert allowed_origins() == ["http://localhost:3000"]


def test_cors_accepts_several_named_origins(monkeypatch):
    """A deployed frontend usually has a project URL and a custom domain."""
    monkeypatch.setenv(
        "FRONTEND_ORIGIN",
        "https://marketing.example.com, https://marketing-ai.vercel.app",
    )
    assert allowed_origins() == [
        "https://marketing.example.com",
        "https://marketing-ai.vercel.app",
    ]


def test_cors_ignores_trailing_slashes_and_empty_entries(monkeypatch):
    """A trailing slash makes an origin silently never match. Strip it."""
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://a.example.com/,, https://b.example.com")
    assert allowed_origins() == ["https://a.example.com", "https://b.example.com"]


def test_cors_is_configured_without_credentials():
    """Credentialed CORS is what makes a loose origin list dangerous."""
    from app.main import app

    cors = [m for m in app.user_middleware if "CORS" in str(m)]
    assert cors, "the CORS middleware should be installed"
    assert cors[0].kwargs["allow_credentials"] is False
    assert "*" not in cors[0].kwargs["allow_origins"]


# ---- The files the deployed image has to contain ---------------------------


def test_every_available_skill_has_its_file_under_skills_dir():
    """Checks the thing that breaks if `skills/` misses the deployment."""
    for skill in skills.SKILL_REGISTRY.values():
        if skill.status is not skills.SkillStatus.AVAILABLE:
            continue
        assert skill.folder, f"{skill.id} is available but names no folder"
        assert (config.SKILLS_DIR / skill.folder / "SKILL.md").is_file(), (
            f"SKILL.md missing for '{skill.id}'"
        )


def test_the_image_build_carries_both_directories_it_needs():
    """The backend's deployable unit is `backend/` *and* `skills/`.

    Pinning this in a test because the failure mode is remote and confusing: a
    build that drops `skills/` deploys cleanly, answers the health check, and
    then 409s on every single generation.
    """
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert "COPY backend/" in dockerfile
    assert "COPY skills/" in dockerfile
    assert "SKILLS_DIR=" in dockerfile
    assert "DATA_DIR=" in dockerfile


def test_dockerignore_does_not_exclude_the_skills():
    """A broad `*.md` rule here would empty `skills/` without any error."""
    ignore = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
    rules = [
        line.strip()
        for line in ignore.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    assert "*.md" not in rules
    assert not any(rule.strip("/") == "skills" for rule in rules)
    # The private data and the frontend must stay out of the backend image.
    assert "data/" in rules
    assert "frontend/" in rules


def test_local_data_never_reaches_the_repository_or_an_image():
    """The marketing context is the team's own writing, not source code."""
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    # `data/*.json` would only match the top level and leave the companies
    # directory — the actual context — tracked.
    assert "data/" in [line.strip() for line in gitignore.splitlines()]
