"""The one place the default model and client provider are chosen. Override with O5_MODEL / O5_CLIENT_TYPE."""
import os

DEFAULT_MODEL = os.environ.get("O5_MODEL", "").strip() or "gemini-4-hydrogen-medium"
DEFAULT_CLIENT_TYPE = os.environ.get("O5_CLIENT_TYPE", "").strip().upper() or "ANTIGRAVITY"

GEMINI_WEB_MODELS = frozenset({
    "auto", "default",
    "hydrogen", "4-hydrogen", "fast", "everyday",
    "neon", "4-neon", "pro", "thinking", "reasoning", "deep",
    "carbon", "4-carbon", "ultra", "code", "complex", "max",
    "3.5-flash-lite", "flash-lite", "lite", "flash",
})


def client_type_for_model(model: str | None = None, default_client_type: str | None = None) -> str:
    """Resolve the matching client provider for an explicit model override."""
    fallback = (default_client_type or DEFAULT_CLIENT_TYPE).strip().upper() or "ANTIGRAVITY"
    raw = (str(model).strip().lower() if model else "")
    if not raw:
        return fallback
    if raw in GEMINI_WEB_MODELS:
        return "GEMINI-WEB"
    if raw.startswith(("gpt-", "codex-", "o1-", "o3-", "o4-")):
        return "CODEX"
    return fallback
