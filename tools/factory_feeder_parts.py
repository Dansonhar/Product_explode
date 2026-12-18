"""Separate the fused supplier feeder at its measured component interfaces.

Input: the original Feeder Assembly (3P4W+50%).STEP, or its aligned factory
GLB (viewer/public/cad/feeder.glb), in metres, with X along the duct,
Y vertical, Z across the conductor pack. The supplier
STEP contains one solid, so the internal seams remain inferred from sections.
Output: named closed meshes for factory_cad_merge.py, outside tracked assets.
"""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import manifold3d as mf
import numpy as np
import trimesh


def mesh_of(solid):
    mesh = solid.to_mesh()
    return trimesh.Trimesh(mesh.vert_properties[:, :3], mesh.tri_verts, process=False)


def load_factory(source):
    if source.suffix.lower() in (".step", ".stp"):
        import cascadio

        with TemporaryDirectory() as folder:
            converted = Path(folder) / "feeder.glb"
            cascadio.step_to_glb(str(source), str(converted), tol_linear=0.1, tol_angular=0.3)
            mesh = trimesh.load(converted, force="mesh")
        # The supplier's SolidWorks axes are Z along the duct and X across
        # the bars. This proper rotation preserves the factory handedness.
        mesh.vertices = -(mesh.vertices - mesh.bounds.mean(axis=0))[:, [2, 1, 0]]
        return mesh
    return trimesh.load(source, force="mesh")


def split_feeder(source, destination):
    mesh = load_factory(source)
    mesh.merge_vertices(merge_tex=True, merge_norm=True)
    expected = np.array([1.9704, 0.183, 0.150])
    if not np.allclose(mesh.extents, expected, atol=0.0002) or not np.allclose(mesh.bounds.mean(axis=0), 0, atol=0.0002):
        raise ValueError("Expected the centred, aligned 1970.4 × 183 × 150 mm feeder")
    if not mesh.is_watertight:
        raise ValueError("The supplied solid must be closed after welding duplicate vertices")

    factory = mf.Manifold(mf.Mesh(mesh.vertices.astype(np.float32), mesh.faces.astype(np.uint32)))
    if factory.status() != mf.Error.NoError:
        raise ValueError(f"Invalid factory mesh: {factory.status()}")

    # The metal covers end at ±885 mm. Keep the complete formed terminal
    # guards and palm transitions together on each end of this plane.
    end_b, middle = factory.split_by_plane((1, 0, 0), 0.885)
    end_a, middle = middle.split_by_plane((-1, 0, 0), 0.885)

    # The cover underside is planar at ±75.5 mm. The distance-based split
    # previously pulled wedges of the bar pack into the metal cover.
    upper, middle = middle.split_by_plane((0, 1, 0), 0.0755)
    lower, middle = middle.split_by_plane((0, -1, 0), 0.0755)
    parts = {
        "Terminal stack A": end_a,
        "Terminal stack B": end_b,
        "Upper folded cover": upper,
        "Lower folded cover": lower,
    }

    # Measured lateral boundaries fall in the 0.2 mm gaps between bars.
    # The factory is asymmetric: four equal bars and one thin earth bar.
    # The side insulation includes the formed lips/pads at the cover ends.
    boundaries = [
        ("Far side insulation sheet", -0.0183),
        ("Earth bar (50%)", -0.0151),
        ("Conductor 4", -0.0075),
        ("Conductor 3", 0.0001),
        ("Conductor 2", 0.0077),
        ("Conductor 1", 0.0153),
    ]
    for name, boundary in boundaries:
        middle, parts[name] = middle.split_by_plane((0, 0, 1), boundary)
    parts["Near side insulation sheet"] = middle

    scene = trimesh.Scene()
    for name, solid in parts.items():
        if solid.is_empty() or solid.status() != mf.Error.NoError:
            raise ValueError(f"Invalid component: {name}")
        component = mesh_of(solid)
        component.merge_vertices()
        if not component.is_watertight:
            raise ValueError(f"Open component: {name}")
        scene.add_geometry(component, node_name=f"CAD|{name}", geom_name=f"CAD|{name}")
        print(f"{name:28s} {solid.volume() * 1e6:8.2f} cm³")

    volume = sum(solid.volume() for solid in parts.values())
    # Boolean operations and GLB coordinates use finite-precision meshes.
    if abs(volume - factory.volume()) > factory.volume() * 1e-5:
        raise ValueError(f"Split volume discrepancy: {(volume - factory.volume()) * 1e6:.6f} cm³")
    destination.parent.mkdir(parents=True, exist_ok=True)
    scene.export(destination)
    print(f"Verified {len(parts)} closed parts; volume difference {(volume - factory.volume()) * 1e6:.6f} cm³")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    split_feeder(args.source, args.destination)
