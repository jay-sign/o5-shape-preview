"""blend2mujoco - turn a .blend scene into a MuJoCo model, using only the `bpy` module."""
__version__ = "0.1.1"

from .converter import BlendToMuJoCo, ConversionResult, convert  # noqa: E402

__all__ = ["BlendToMuJoCo", "ConversionResult", "convert", "__version__"]
