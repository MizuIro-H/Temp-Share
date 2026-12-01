"""Read CalculiX nodal temperatures and check the model's heat balance."""

import argparse
import json
from pathlib import Path

import numpy as np

from make_model import AMBIENT, SIGMA


def temperatures(path, count):
    data = np.full(count + 1, np.nan)
    with path.open() as stream:
        for line in stream:
            if line.startswith(" -4  NDTEMP"):
                break
        else:
            raise ValueError(f"No nodal temperatures in {path}")
        for line in stream:
            if line.startswith(" -3"):
                break
            if line.startswith(" -1"):
                data[int(line[3:13])] = float(line[13:25])
    if np.isnan(data[1:]).any():
        raise ValueError(f"Incomplete nodal temperature field in {path}")
    return data


def summarize(case, render=None):
    with np.load(case.with_suffix(".npz")) as model:
        t = temperatures(case.with_suffix(".frd"), len(model["nodes"]))
        h, emissivity, area = model["boundary"][:, :3].T
        surface_t = t[model["boundary"][:, 3:].astype(int)]
        # Integrate surface terms with a 2x2 Gauss rule on each brick face.
        a = (1 - 1 / np.sqrt(3)) / 2
        b = 1 - a
        points = np.array([[b*b, a*b, a*a, a*b], [a*b, b*b, a*b, a*a],
                           [a*a, a*b, b*b, a*b], [a*b, a*a, a*b, b*b]])
        sample_t = surface_t @ points.T
        q_conv = (h * area * (sample_t.mean(axis=1) - AMBIENT)).sum()
        q_rad = (emissivity * SIGMA * area * ((sample_t**4).mean(axis=1) - AMBIENT**4)).sum()
        power = model["power"].item()
        junction = t[model["die"]].max()
        result = {
            "power_W": power,
            "junction_C": junction - 273.15,
            "package_top_peak_C": t[model["top"]].max() - 273.15,
            "theta_JA_K_per_W": (junction - AMBIENT) / power,
            "convection_W": q_conv,
            "radiation_W": q_rad,
            "power_balance_error_percent": (q_conv + q_rad - power) / power * 100,
        }
        if abs(result["power_balance_error_percent"]) > 1:
            raise ValueError(f"The solver result did not close the heat balance: {result}")
        if render:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            x, y = model["x"], model["y"]
            ids = model["node_id"]
            fields = [t[ids[:, :, z]].T - 273.15 for z in (4, 0)]
            fig, panels = plt.subplots(1, 2, figsize=(10.6, 4.5), layout="constrained")
            peak = max(np.nanmax(field) for field in fields)
            for ax, field, label in zip(panels, fields, ["Component side", "Battery-holder side"]):
                color = ax.pcolormesh(x, y, field, shading="gouraud",
                                      cmap="inferno", vmin=30, vmax=peak)
                ax.plot(83.5, 37, "+", color="white", markersize=7)
                ax.set_aspect("equal")
                ax.set(title=label, xlabel="X (mm)", ylabel="Y (mm)")
            fig.colorbar(color, ax=panels, shrink=0.84, label="PCB surface temperature (°C)")
            fig.suptitle(f"R4 steady state | U18: {power:.2f} W | ambient: 30 °C | CalculiX")
            fig.savefig(render, dpi=160)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, nargs="+")
    parser.add_argument("--render", type=Path)
    args = parser.parse_args()
    results = {
        case.stem: summarize(case, args.render if len(args.case) == 1 else None)
        for case in args.case
    }
    print(json.dumps(results, indent=2))
