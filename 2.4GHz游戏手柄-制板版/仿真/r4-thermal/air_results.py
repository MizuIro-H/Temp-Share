"""Integrate the normal conductive flux on the OpenFOAM air-side walls."""

import argparse
import json
from pathlib import Path
import re

import numpy as np

from make_air_case import AIR_K, AMBIENT


def read_internal_field(path, value_type):
    field = path.read_text(encoding="ascii")
    pattern = rf"\binternalField\s+nonuniform List<{value_type}>\s+(\d+)\s*\(\s*(.*?)\s*\)\s*;"
    match = re.search(pattern, field, flags=re.DOTALL)
    if match is None:
        raise ValueError(f"Could not read nonuniform {value_type} field from {path}")
    size = 3 if value_type == "vector" else 1
    data = np.fromstring(match[2].replace("(", "").replace(")", ""), sep=" ")
    if len(data) != size * int(match[1]):
        raise ValueError(f"Unexpected field size in {path}")
    return data.reshape(-1, 3) if size == 3 else data


def wall_flux(case, step):
    t = read_internal_field(case / str(step) / "T", "scalar")
    u = read_internal_field(case / str(step) / "U", "vector")
    with np.load(case / "walls.npz") as mesh:
        out = {}
        for patch in ("boardTop", "boardBottom", "boardEdge", "package"):
            near_wall = t[mesh[f"{patch}_owner"]]
            wall_t = mesh[f"{patch}_T"]
            area = mesh[f"{patch}_areas"]
            heat = float((area / mesh[f"{patch}_distance"]) @ (AIR_K * (wall_t - near_wall)))
            out[patch] = {
                "heat_W": heat,
                "equivalent_h_W_per_m2K": heat / float(area @ (wall_t - AMBIENT)),
            }
    return {
        "patches": out,
        "total_convection_W": sum(patch["heat_W"] for patch in out.values()),
        "velocity_peak_m_per_s": np.linalg.norm(u, axis=1).max().item(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("steps", nargs="+", type=int)
    args = parser.parse_args()
    print(json.dumps({step: wall_flux(args.case, step) for step in args.steps}, indent=2))
