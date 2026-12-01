"""Prepare the OpenFOAM buoyancy case from a CalculiX wall temperature field."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.spatial import cKDTree

from make_model import AMBIENT, CENTER, PACKAGE, middle, rectangle
from results import temperatures


PATCHES = ("ambient", "boardTop", "boardBottom", "boardEdge", "package", "holder")
AIR_MU = 1.86e-5
AIR_CP = 1004.4
AIR_PR = 0.706
AIR_K = AIR_MU * AIR_CP / AIR_PR
AIR_DENSITY = 101325 / ((8314.462618 / 28.96) * AMBIENT)
DIRECTIONS = [
    ((0, 0, -1), (0, 3, 2, 1)), ((0, 0, 1), (4, 5, 6, 7)),
    ((0, -1, 0), (0, 1, 5, 4)), ((1, 0, 0), (1, 2, 6, 5)),
    ((0, 1, 0), (3, 7, 6, 2)), ((-1, 0, 0), (0, 4, 7, 3)),
]
CORNERS = np.array([
    [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
    [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1],
])


def intervals(groups):
    return np.concatenate([
        np.linspace(start, stop, n, endpoint=False)
        for (start, n), (stop, _) in zip(groups[:-1], groups[1:])
    ] + [np.array([groups[-1][0]])])


def make_air_mesh(with_holder, wide):
    scale = 1.5 if wide else 1.0
    x = intervals([
        (-75*scale, 8), (0, 5), (11.45, 22),
        (81.05, 8), (85.95, 1), (88.55, 5), (100, 8), (100 + 75*scale, 0),
    ])
    y = intervals([
        (-4 - 75*scale, 8), (-4, 10), (23.65, 5), (35.05, 6),
        (38.95, 3), (44.35, 9), (70, 8), (70 + 75*scale, 0),
    ])
    z = np.array([
        -85*scale, -65*scale, -50, -39, -31, -25, -20.4, -17.4, -14.4,
        -11.5, -8.8, -6.4, -4.4, -2.8, -1.65, -0.9, -0.4, 0.4,
        1.15, 1.93, 2.65, 3.65, 5.0, 6.9, 9.4, 12.6, 16.5,
        21.5, 28, 36, 46, 59, 75, 95, 120, 150, 185*scale,
    ])
    xyz = np.meshgrid(middle(x), middle(y), middle(z), indexing="ij", sparse=True)
    xm, ym, zm = xyz
    corner_x = xm - np.clip(xm, 5, 95)
    corner_y = ym - np.clip(ym, 1, 65)
    board = (corner_x**2 + corner_y**2 < 25) & (abs(zm) < .4)
    component = rectangle(xm - CENTER[0], ym - CENTER[1], PACKAGE) & (.4 < zm) & (zm < 1.93)
    holder = (
        with_holder & (11.45 < xm) & (xm < 88.55) & (abs(ym - 34) < 10.35)
        & (-20.4 < zm) & (zm < -.4)
    )
    solid = np.zeros(board.shape, dtype=np.uint8)
    solid[board] = 1
    solid[component] = 2
    solid[holder] = 3
    cells = np.argwhere(solid == 0)
    cell_ids = np.full(solid.shape, -1)
    cell_ids[tuple(cells.T)] = np.arange(len(cells))
    points = np.stack(np.meshgrid(x, y, z, indexing="ij"), axis=-1).reshape(-1, 3)
    all_faces = defaultdict(list)
    shape = np.array(solid.shape)
    for direction, face_corners in DIRECTIONS:
        adjacent = cells + direction
        within = ((adjacent >= 0) & (adjacent < shape)).all(axis=1)
        neighbors = np.full(len(cells), -1)
        neighbors[within] = cell_ids[tuple(adjacent[within].T)]
        patch_ids = np.full(len(cells), PATCHES.index("ambient"))
        external_patch = {1: "boardTop" if direction[2] == -1 else
                          "boardBottom" if direction[2] == 1 else "boardEdge",
                          2: "package", 3: "holder"}
        for identifier, patch in external_patch.items():
            touching = np.zeros(len(cells), dtype=bool)
            touching[within] = solid[tuple(adjacent[within].T)] == identifier
            patch_ids[touching] = PATCHES.index(patch)
        for key, selected in [
            ("interior", neighbors > np.arange(len(cells))),
            *[(p, (neighbors == -1) & (patch_ids == i)) for i, p in enumerate(PATCHES)],
        ]:
            corners = cells[selected, None, :] + CORNERS[list(face_corners)]
            faces = np.ravel_multi_index(np.moveaxis(corners, -1, 0), (len(x), len(y), len(z)))
            all_faces[key].append((faces, np.flatnonzero(selected), neighbors[selected]))

    faces, owners, neighbors = {}, {}, {}
    for key in ("interior", *PATCHES):
        faces[key], owners[key], neighbors[key] = (np.concatenate(items) for items in zip(*all_faces[key]))
    # OpenFOAM requires interior faces in increasing owner order; this also
    # improves locality for the matrix setup.
    ordering = np.lexsort((neighbors["interior"], owners["interior"]))
    for values in (faces, owners, neighbors):
        values["interior"] = values["interior"][ordering]
    used, remap = np.unique(np.concatenate(list(faces.values())).ravel(), return_inverse=True)
    start = 0
    for key in faces:
        nfaces = len(faces[key])
        faces[key] = remap[start:start + 4 * nfaces].reshape(-1, 4)
        start += 4 * nfaces
    cell_centers = np.column_stack([middle(axis)[cells[:, i]] for i, axis in enumerate((x, y, z))])
    return points[used], faces, owners, neighbors["interior"], cell_centers


def header(class_name, name):
    return f"FoamFile {{ version 2.0; format ascii; class {class_name}; object {name}; }}\n"


def write_dictionary(case, name, content, cls="dictionary"):
    path = case / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header(cls, path.name) + content + "\n", encoding="ascii", newline="\n")


def write_list(case, name, cls, items, fmt):
    path = case / "constant/polyMesh" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="ascii", newline="\n") as stream:
        stream.write(header(cls, name) + f"{len(items)}\n(\n")
        np.savetxt(stream, items, fmt=fmt)
        stream.write(")\n")


def temperatures_on_walls(model_path, points, face_groups, owners, cell_centers):
    with np.load(model_path.with_suffix(".npz")) as model:
        t = temperatures(model_path.with_suffix(".frd"), len(model["nodes"]))
        axes = [model[axis] for axis in ("x", "y", "z")]
        interpolate = RegularGridInterpolator(
            axes, t[model["node_id"]], bounds_error=False, fill_value=np.nan,
        )
        nearby = cKDTree(model["nodes"])
        fields = {}
        wall_geometry = {}
        for name in ("boardTop", "boardBottom", "boardEdge", "package"):
            faces = points[face_groups[name]]
            centers = faces.mean(axis=1)
            values = interpolate(centers)
            missing = ~np.isfinite(values)
            if missing.any():
                _, indices = nearby.query(centers[missing])
                values[missing] = t[indices + 1]
            normal = np.cross(faces[:, 1] - faces[:, 0], faces[:, 3] - faces[:, 0])
            norm = np.linalg.norm(normal, axis=1)
            areas = norm * 1e-6
            distance = np.einsum("ij,ij->i", centers - cell_centers[owners[name]], normal) / norm
            fields[name] = values
            wall_geometry[f"{name}_areas"] = areas
            wall_geometry[f"{name}_distance"] = distance * 1e-3
            wall_geometry[f"{name}_owner"] = owners[name]
            wall_geometry[f"{name}_T"] = values
    return fields, wall_geometry


def field_list(values):
    return ("nonuniform List<scalar>\n" + f"{len(values)}\n(\n"
            + "\n".join(f"{value:.9f}" for value in values) + "\n)")


def fields_and_settings(case, wall_values, end):
    walls = [p for p in PATCHES if p != "ambient"]
    def write_field(name, class_name, units, initial, outside, on_wall):
        contents = f"dimensions [{units}];\ninternalField uniform {initial};\nboundaryField\n{{\n"
        contents += f"ambient {{ {outside} }}\n"
        for patch in walls:
            contents += f"{patch} {{ {on_wall(patch)} }}\n"
        write_dictionary(case, f"0/{name}", contents + "}", class_name)

    scalar = "volScalarField"
    ambient_t = f"uniform {AMBIENT}"
    def wall_temperature(patch):
        if patch not in wall_values:
            return "type zeroGradient;"
        return "type fixedValue; value " + field_list(wall_values[patch]) + ";"

    write_field("T", scalar, "0 0 0 1 0 0 0", AMBIENT,
                f"type inletOutlet; inletValue {ambient_t}; value {ambient_t};", wall_temperature)
    write_field("U", "volVectorField", "0 1 -1 0 0 0 0", "(0 0 0)",
                "type pressureInletOutletVelocity; value uniform (0 0 0);",
                lambda _: "type noSlip;")
    # Hydrostatic pressure has been removed from this kinematic pressure field.
    write_field("p_rgh", scalar, "0 2 -2 0 0 0 0", 0,
                "type fixedValue; value uniform 0;",
                lambda _: "type fixedFluxPressure; value uniform 0;")
    write_field("alphat", scalar, "0 2 -1 0 0 0 0", 0,
                "type calculated; value uniform 0;", lambda _: "type calculated; value uniform 0;")
    write_dictionary(case, "constant/g", "dimensions [0 1 -2 0 0 0 0];\nvalue (0 0 -9.81);",
                     "uniformDimensionedVectorField")
    write_dictionary(case, "constant/turbulenceProperties", "simulationType laminar;")
    write_dictionary(case, "constant/transportProperties", f"""
transportModel Newtonian;
nu {AIR_MU / AIR_DENSITY:.10g};
beta {1 / AMBIENT:.10g};
TRef {AMBIENT};
Pr {AIR_PR};
Prt 0.85;
""")
    write_dictionary(case, "system/fvSchemes", """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss limitedLinearV 1;
    div(phi,T) bounded Gauss limitedLinear 1;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear orthogonal; }
interpolationSchemes { default linear; }
snGradSchemes { default orthogonal; }
""")
    write_dictionary(case, "system/fvSolution", """
solvers
{
    p_rgh { solver GAMG; smoother DICGaussSeidel; tolerance 1e-9; relTol 0.02; }
    "(U|T)" { solver PBiCGStab; preconditioner DILU; tolerance 1e-9; relTol 0.02; }
}
SIMPLE { momentumPredictor yes; nNonOrthogonalCorrectors 0; }
relaxationFactors
{
    fields { p_rgh 0.5; }
    equations { U 0.4; T 0.5; }
}
""")
    write_dictionary(case, "system/controlDict", f"""
application buoyantBoussinesqSimpleFoam;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {end};
deltaT 1;
writeControl timeStep;
writeInterval 100;
writeFormat ascii;
writePrecision 9;
runTimeModifiable true;
""")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("thermal_model", type=Path, help="CalculiX job name")
    parser.add_argument("air_case", type=Path, help="OpenFOAM case directory")
    parser.add_argument("--holder", action="store_true")
    parser.add_argument("--wide", action="store_true", help="Expand far-field boundaries")
    parser.add_argument("--end", type=int, default=400)
    args = parser.parse_args()
    case = args.air_case
    points, faces, owners, neighbors, cell_centers = make_air_mesh(args.holder, args.wide)
    write_list(case, "points", "vectorField", points * .001, "(%.9g %.9g %.9g)")
    write_list(case, "faces", "faceList", np.concatenate(list(faces.values())), "4(%d %d %d %d)")
    write_list(case, "owner", "labelList", np.concatenate(list(owners.values())), "%d")
    write_list(case, "neighbour", "labelList", neighbors, "%d")
    offset = len(neighbors)
    boundary = f"{len(PATCHES)}\n(\n"
    for patch in PATCHES:
        patch_type = "patch" if patch == "ambient" else "wall"
        count = len(faces[patch])
        boundary += f"{patch} {{ type {patch_type}; nFaces {count}; startFace {offset}; }}\n"
        offset += count
    write_dictionary(case, "constant/polyMesh/boundary", boundary + ")\n", "polyBoundaryMesh")
    wall_values, wall_geometry = temperatures_on_walls(args.thermal_model, points, faces, owners, cell_centers)
    fields_and_settings(case, wall_values, args.end)
    np.savez_compressed(case / "walls.npz", **wall_geometry)
    print(f"{case}: {len(cell_centers):,} air cells, {len(points):,} points; "
          f"{offset:,} faces. Wall temperatures from {args.thermal_model}.")


if __name__ == "__main__":
    main()
