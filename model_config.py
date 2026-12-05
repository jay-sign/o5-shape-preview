"""The one place the default model and client provider are chosen. Override with O5_MODEL / O5_CLIENT_TYPE."""
import os

DEFAULT_MODEL = os.environ.get("O5_MODEL", "").strip() or "auto"
DEFAULT_CLIENT_TYPE = os.environ.get("O5_CLIENT_TYPE", "").strip().upper() or "GEMINI-WEB"
