"""blend2mujoco - turn a .blend scene into a MuJoCo model, using only the `bpy` module."""
__version__ = "0.1.2"

#: One quality for every entry point (import, prompt-generated worlds) so the same scene gets the same collision.
DEFAULT_QUALITY = "balanced"

from .converter import BlendToMuJoCo, ConversionError, ConversionResult, convert  # noqa: E402

__all__ = ["DEFAULT_QUALITY", "BlendToMuJoCo", "ConversionError", "ConversionResult", "convert", "__version__"]
