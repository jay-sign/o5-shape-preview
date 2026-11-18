"""The one place the default model is chosen. Override with the O5_MODEL environment variable."""
import os

DEFAULT_MODEL = os.environ.get("O5_MODEL", "").strip() or "gemini-3.8-flash-high"
