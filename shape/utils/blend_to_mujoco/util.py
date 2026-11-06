"""Small shared helpers (quaternions, naming, logging)."""
from __future__ import annotations

import re

import numpy as np
from scipy.spatial.transform import Rotation as _R


def quat_to_mat(q) -> np.ndarray:
    """wxyz quaternion -> 3x3 rotation matrix."""
    w, x, y, z = q
    return _R.from_quat([x, y, z, w]).as_matrix()


def mat_to_quat(m) -> np.ndarray:
    """3x3 rotation matrix -> wxyz quaternion."""
    m = np.array(m, dtype=float)
    if np.linalg.det(m) < 0:
        m[:, 2] *= -1
    x, y, z, w = _R.from_matrix(m).as_quat()
    return np.array([w, x, y, z])


def quat_mul(a, b) -> np.ndarray:
    """Hamilton product a*b for wxyz quaternions."""
    ra = _R.from_quat([a[1], a[2], a[3], a[0]])
    rb = _R.from_quat([b[1], b[2], b[3], b[0]])
    x, y, z, w = (ra * rb).as_quat()
    return np.array([w, x, y, z])


def compose(pos_a, quat_a, pos_b, quat_b):
    """Pose a applied after pose b (child b expressed in parent a)."""
    pos = np.asarray(pos_a) + quat_to_mat(quat_a) @ np.asarray(pos_b)
    return pos, quat_mul(quat_a, quat_b)


def safe_name(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return s if s and not s[0].isdigit() else "_" + s


class NameBook:
    """Hands out unique, MJCF-safe names."""

    def __init__(self):
        self._used: set[str] = set()

    def get(self, name: str) -> str:
        base = safe_name(name)
        cand, i = base, 1
        while cand in self._used:
            i += 1
            cand = f"{base}_{i}"
        self._used.add(cand)
        return cand


def fmt(arr, digits: int = 6) -> str:
    """Format scalar or array values as an MJCF-compatible numeric string."""
    return " ".join(f"{float(v):.{digits}g}" for v in np.ravel(arr))
