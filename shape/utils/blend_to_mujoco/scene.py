"""Plain-data containers passed between the pipeline stages."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Material:
    name: str
    rgba: tuple = (0.8, 0.8, 0.8, 1.0)
    texture: str | None = None      # absolute path to a PNG written during extraction
    roughness: float = 0.5
    metallic: float = 0.0


@dataclass
class MeshData:
    key: str
    verts: np.ndarray               # (N,3) float64, object-local, scale baked in, metres
    tris: np.ndarray                # (T,3) int32
    corner_uv: np.ndarray | None    # (T,3,2) or None
    corner_normals: np.ndarray      # (T,3,3)
    tri_material: np.ndarray        # (T,) index into SceneData.materials, -1 = none


@dataclass
class Instance:
    name: str
    mesh_key: str
    pos: np.ndarray
    quat: np.ndarray                # wxyz
    props: dict = field(default_factory=dict)       # custom "mj_*" properties
    rigid_body: dict | None = None                  # Blender rigid-body settings


@dataclass
class LightData:
    name: str
    kind: str                       # sun | point | spot
    pos: np.ndarray
    direction: np.ndarray
    color: tuple
    cutoff_deg: float = 45.0


@dataclass
class CameraData:
    name: str
    pos: np.ndarray
    quat: np.ndarray
    fovy_deg: float


@dataclass
class SceneData:
    blend_name: str
    unit_scale: float
    meshes: dict
    instances: list
    materials: list
    lights: list
    cameras: list
    world_rgb: tuple | None
    skipped: list                   # [(object name, reason)]
