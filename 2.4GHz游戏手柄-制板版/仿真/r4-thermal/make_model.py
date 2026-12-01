"""Build a CalculiX heat-transfer model using the R4 fabrication layers."""

import argparse
from collections import defaultdict
from io import BytesIO
from math import ceil, pi
from pathlib import Path
import re
from zipfile import ZipFile

import cairosvg
from gerbonara import GerberFile
import numpy as np
from PIL import Image


CENTER = (83.5, 37.0)
# Lengths below are in mm. The deck is written in SI.
PACKAGE = (4.90, 3.90)
EP = (3.30, 2.40)
DIE = (1.80, 1.50)  # Assumed, internal package construction is unpublished.
BOUNDARY = ((0, -4), (100, 70))
PIX_PER_MM = 80
AMBIENT = 303.15
SIGMA = 5.670374419e-8
COPPER_K = 385.0
FR4 = (0.8, 0.8, 0.30)
AIR_K = 0.027
LEVELS = 16
MATERIALS = {
    "copper": (COPPER_K,) * 3, "mold": (0.8,) * 3,
    "silicon": (120.0,) * 3, "attach": (2.0,) * 3,
}
# Hex face numbers in Abaqus/CalculiX order.
FACES = ((1, 0, 0, -1), (2, 0, 0, 1), (3, 0, -1, 0),
         (4, 1, 0, 0), (5, 0, 1, 0), (6, -1, 0, 0))


def make_axis(lo, hi, center, exact_offsets, local_step, outer_step):
    anchors = [lo, hi]
    for offset in [-10, *exact_offsets, 10]:
        anchors.append(center + offset)
    anchors = sorted(set(anchors))
    parts = []
    for a, b in zip(anchors[:-1], anchors[1:]):
        local = abs((a + b) / 2 - center) < 10
        divisions = ceil((b - a) / (local_step if local else outer_step))
        parts.extend(np.linspace(a, b, divisions, endpoint=False))
    return np.array([*parts, hi])


def middle(axis):
    return (axis[:-1] + axis[1:]) / 2


def rectangle(dx, dy, size):
    return (np.abs(dx) < size[0] / 2) & (np.abs(dy) < size[1] / 2)


def copper_image(archive, name):
    gerber = GerberFile.from_string(archive.read(name).decode("ascii"))
    svg = gerber.to_svg(force_bounds=BOUNDARY, fg="white", bg="black", margin=0)
    image = cairosvg.svg2png(
        bytestring=str(svg).encode("utf-8"), output_width=100 * PIX_PER_MM,
        output_height=74 * PIX_PER_MM,
    )
    # Gerber Y is up, raster Y is down.
    return np.asarray(Image.open(BytesIO(image)).convert("L"))[::-1] >= 128


def drills(archive, name):
    """Read the explicit-mm circular hits in the EasyEDA drill output."""
    tools = {}
    diameter = None
    for line in archive.read(name).decode("ascii").splitlines():
        if match := re.fullmatch(r"T(\d+)C([\d.]+)", line):
            tools[match[1]] = float(match[2])
        elif match := re.fullmatch(r"T(\d+)", line):
            diameter = tools[match[1]]
        elif match := re.fullmatch(r"X([-.\d]+)Y([-.\d]+)", line):
            yield float(match[1]), float(match[2]), diameter


def mixture_levels(image, x, y):
    xpix = np.rint(x * PIX_PER_MM).astype(int)
    ypix = np.rint((y + 4) * PIX_PER_MM).astype(int)
    levels = np.empty((len(x) - 1, len(y) - 1, 3), np.int16)
    for i, (x0, x1) in enumerate(zip(xpix[:-1], xpix[1:])):
        for j, (y0, y1) in enumerate(zip(ypix[:-1], ypix[1:])):
            tile = image[y0:y1, x0:x1]
            # Count paths spanning the cell. This limits artificial lateral
            # conduction through a gap when homogenizing sub-cell copper.
            levels[i, j] = np.rint(LEVELS * np.array([
                tile.all(axis=1).mean(), tile.all(axis=0).mean(), tile.mean(),
            ])).astype(int)
    return levels


def via_fractions(x, y, plated_hits, plating):
    """Preserve the barrel's copper cross section on the rectangular mesh."""
    copper = np.zeros((len(x) - 1, len(y) - 1))
    holes = np.zeros_like(copper)
    # Each disk is small compared with the laminate. Bin equal-area samples
    # from the circle and the annular barrel into the intersected cells.
    theta = np.arange(80) * (2 * pi / 80)
    samples = (np.arange(10) + 0.5) / 10
    for cx, cy, diameter in plated_hits:
        radius = diameter / 2
        for low, high, target in [
            (0, radius - plating, holes), (radius - plating, radius, copper),
        ]:
            rings = np.sqrt(low**2 + (high**2 - low**2) * samples)
            dx = np.outer(rings, np.cos(theta)).ravel()
            dy = np.outer(rings, np.sin(theta)).ravel()
            i = np.searchsorted(x, cx + dx) - 1
            j = np.searchsorted(y, cy + dy) - 1
            inside = (i >= 0) & (i < copper.shape[0]) & (j >= 0) & (j < copper.shape[1])
            np.add.at(target, (i[inside], j[inside]), pi * (high**2 - low**2) / len(dx))
    area = np.diff(x)[:, None] * np.diff(y)[None, :]
    return copper / area, holes / area


def generate_mesh(archive, local_step, outer_step, plating, contact):
    cx, cy = CENTER
    x = make_axis(0, 100, cx, [-2.45, -1.65, -.90, 0, .90, 1.65, 2.45],
                  local_step, outer_step)
    y = make_axis(-4, 70, cy, [-1.95, -1.20, -.75, 0, .75, 1.20, 1.95],
                  local_step, outer_step)
    # Copper thicknesses are explicit. Laminate uses two through-thickness
    # sublayers. Package solder, leadframe, attach and die have separate layers.
    z = np.array([-.400, -.365, 0.0, .365, .400, .470, .650, .675, .875, 1.930])
    xm, ym = np.meshgrid(middle(x), middle(y), indexing="ij")
    dx, dy = xm - cx, ym - cy
    package = rectangle(dx, dy, PACKAGE)
    pad = rectangle(dx, dy, EP)
    die = rectangle(dx, dy, DIE)
    corner_x = xm - np.clip(xm, 5, 95)
    corner_y = ym - np.clip(ym, 1, 65)
    board = corner_x**2 + corner_y**2 < 25
    nonplated = list(drills(archive, "Drill_NPTH_Through.DRL"))
    for px, py, diameter in nonplated:
        board &= (xm - px)**2 + (ym - py)**2 > (diameter / 2)**2
    plated = list(drills(archive, "Drill_PTH_Through_Via.DRL"))
    plated += list(drills(archive, "Drill_PTH_Through.DRL"))
    barrel, holes = via_fractions(x, y, plated, plating)
    films = [
        copper_image(archive, "Gerber_BottomLayer.GBL"),
        copper_image(archive, "Gerber_TopLayer.GTL"),
    ]
    layers = [mixture_levels(layer, x, y) for layer in films]
    for (a, b) in [(83, 37), (84, 37), (83.5, 37)]:
        for copper_map in films:
            assert copper_map[round((b + 4) * PIX_PER_MM), round(a * PIX_PER_MM)], (
                "The U18 thermal pad and vias must align with both copper renderings."
            )

    materials = dict(MATERIALS)
    # Effective solder conductance varied independently of the copper geometry.
    materials["solder"] = (45.0 * contact + AIR_K * (1 - contact),) * 3
    names = np.full((*board.shape, len(z) - 1), "", dtype="<U24")
    for i, j in np.argwhere(board):
        for k, layer in [(0, layers[0]), (3, layers[1])]:
            fractions = layer[i, j]
            name = "cu_" + "_".join(map(str, fractions))
            materials.setdefault(name, tuple(
                k_fr + f * (COPPER_K - k_fr) / LEVELS
                for f, k_fr in zip(fractions, FR4)
            ))
            names[i, j, k] = name
        vertical_k = FR4[2] + (COPPER_K - FR4[2]) * barrel[i, j]
        vertical_k += (AIR_K - FR4[2]) * holes[i, j]
        # Round equivalent properties to keep the deck's material list small.
        vertical_k = max(0.03, round(vertical_k, 2))
        name = f"core_{vertical_k:.2f}".replace(".", "_")
        materials.setdefault(name, (FR4[0], FR4[1], vertical_k))
        names[i, j, 1:3] = name
    names[:, :, 4][pad] = "solder"
    names[:, :, 5:][package] = "mold"
    names[:, :, 5][pad] = "copper"
    names[:, :, 6][die] = "attach"
    names[:, :, 7][die] = "silicon"
    return (x, y, z), names, materials, xm, ym, films, len(plated)


def write_model(path, axes, names, materials, xm, ym, options):
    x, y, z = axes
    node_id = np.zeros(tuple(len(axis) for axis in axes), dtype=np.int32)
    groups = defaultdict(list)
    exterior = defaultdict(list)
    flux_volume = 0
    package_surface = set()
    die_nodes = set()
    node_count = 0
    nodes = []
    elements = []
    for index, (i, j, k) in enumerate(np.argwhere(names != ""), 1):
        corners = [
            (i, j, k), (i+1, j, k), (i+1, j+1, k), (i, j+1, k),
            (i, j, k+1), (i+1, j, k+1), (i+1, j+1, k+1), (i, j+1, k+1),
        ]
        for a, b, c in corners:
            if node_id[a, b, c] == 0:
                node_count += 1
                node_id[a, b, c] = node_count
                nodes.append((x[a], y[b], z[c]))
        ids = [node_id[corner] for corner in corners]
        elements.append(ids)
        group = names[i, j, k]
        volume = (x[i+1]-x[i]) * (y[j+1]-y[j]) * (z[k+1]-z[k]) * 1e-9
        if group == "silicon":
            flux_volume += volume
            die_nodes.update(ids)
        if k == len(z) - 2:
            package_surface.update(ids[4:])
        groups[group].append(index)
        for face, a, b, c in FACES:
            ni, nj, nk = i + a, j + b, k + c
            in_range = (0 <= ni < names.shape[0] and 0 <= nj < names.shape[1]
                        and 0 <= nk < names.shape[2])
            if in_range and names[ni, nj, nk]:
                continue
            shielded = (face == 1 and options.holder and 11.45 < xm[i, j] < 88.55
                        and abs(ym[i, j] - 34) < 10.35)
            if k >= 4 and options.package is not None:
                film = options.package
            elif face == 2:
                film = options.top
            elif face == 1:
                film = options.bottom * (options.holder_film_factor if shielded else 1.0)
            elif options.edge is not None:
                film = options.edge
            else:
                film = (options.top + options.bottom) / 2
            eps = 0.30 if shielded else 0.88
            area = ((x[i+1]-x[i]) * (y[j+1]-y[j]) if c else
                    ((y[j+1]-y[j]) if a else (x[i+1]-x[i])) * (z[k+1]-z[k])) * 1e-6
            face_nodes = ([0,1,2,3] if face == 1 else [4,5,6,7] if face == 2 else
                          [0,4,5,1] if face == 3 else [1,5,6,2] if face == 4 else
                          [2,6,7,3] if face == 5 else [3,7,4,0])
            exterior[film, eps, face].append((index, area, [ids[n] for n in face_nodes]))

    with path.open("w", encoding="utf-8", newline="\n") as out:
        def records(items):
            for start in range(0, len(items), 14):
                out.write(",".join(map(str, items[start:start+14])) + "\n")

        out.write("*HEADING\nR4 U18, steady state thermal model, SI units\n")
        out.write(f"*PHYSICAL CONSTANTS, ABSOLUTE ZERO=0, STEFAN BOLTZMANN={SIGMA}\n")
        out.write("*NODE, NSET=NALL\n")
        for i, (px, py, pz) in enumerate(nodes, 1):
            out.write(f"{i},{px/1000:.10g},{py/1000:.10g},{pz/1000:.10g}\n")
        out.write("*ELEMENT, TYPE=DC3D8, ELSET=EALL\n")
        for i, conn in enumerate(elements, 1):
            out.write(f"{i}," + ",".join(map(str, conn)) + "\n")
        for name, group in groups.items():
            out.write(f"*ELSET, ELSET=E_{name}\n")
            records(group)
            out.write(f"*MATERIAL, NAME={name}\n*CONDUCTIVITY, TYPE=ORTHO\n")
            out.write(",".join(map(str, materials[name])) + "\n")
            out.write(f"*SOLID SECTION, ELSET=E_{name}, MATERIAL={name}\n")
        for number, ((film, eps, face), surfaces) in enumerate(exterior.items()):
            out.write(f"*ELSET, ELSET=BOUNDARY_{number}\n")
            records([eid for eid, _, _ in surfaces])
        out.write(f"*INITIAL CONDITIONS, TYPE=TEMPERATURE\nNALL,{AMBIENT}\n")
        out.write("*STEP, INC=100\n*HEAT TRANSFER, STEADY STATE\n1.,1.,0.0001,1.\n")
        out.write(f"*DFLUX\nE_silicon,BF,{options.power / flux_volume:.11g}\n")
        out.write("*FILM\n")
        for number, (film, _, face) in enumerate(exterior):
            out.write(f"BOUNDARY_{number},F{face},{AMBIENT},{film}\n")
        out.write("*RADIATE\n")
        for number, (_, eps, face) in enumerate(exterior):
            out.write(f"BOUNDARY_{number},R{face},{AMBIENT},{eps}\n")
        out.write("*NODE FILE\nNT\n*END STEP\n")

    np.savez_compressed(
        path.with_suffix(".npz"), nodes=np.array(nodes), node_id=node_id, x=x, y=y, z=z,
        boundary=np.array([
            [film, eps, area, *ids]
            for (film, eps, _), faces in exterior.items() for _, area, ids in faces
        ]),
        die=list(die_nodes), top=list(package_surface), power=options.power,
    )
    print(f"{path}: {node_count} nodes, {len(elements)} hexahedra, "
          f"die volume {flux_volume*1e9:.3f} mm³, {len(groups)} materials.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="R4 Gerber zip")
    parser.add_argument("deck", type=Path, help="CalculiX .inp output")
    parser.add_argument("--power", type=float, default=1.1682)
    parser.add_argument("--local-step", type=float, default=0.35, help="mm")
    parser.add_argument("--outer-step", type=float, default=1.65, help="mm")
    parser.add_argument("--plating", type=float, default=0.020, help="mm")
    parser.add_argument("--contact", type=float, default=1.0, help="Effective pad contact fraction")
    parser.add_argument("--top", type=float, default=7.0, help="Top natural convection, W/(m² K)")
    parser.add_argument("--bottom", type=float, default=3.5, help="Bottom natural convection, W/(m² K)")
    parser.add_argument("--edge", type=float, help="Board-edge convection, W/(m² K)")
    parser.add_argument("--package", type=float, help="Package convection, W/(m² K)")
    parser.add_argument("--holder", action="store_true", help="Approximate backside holder shielding")
    parser.add_argument("--holder-film-factor", type=float, default=0.35,
                        help="Backside convection multiplier under the holder")
    args = parser.parse_args()
    with ZipFile(args.archive) as archive:
        axes, names, materials, xm, ym, films, plated_count = generate_mesh(
            archive, args.local_step, args.outer_step, args.plating, args.contact,
        )
    print(f"Imported {plated_count} circular plated holes; "
          f"copper coverage bottom/top: {', '.join(f'{layer.mean():.1%}' for layer in films)}.")
    write_model(args.deck, axes, names, materials, xm, ym, args)


if __name__ == "__main__":
    main()
