# Raptor 3 at the 2024 reveal. Full-resolution details are shared with the
# vacuum model. Stage builds use the simpler engine block from the spec.
import bpy
import bmesh
from lib import engines, parts


def detailed_engine(engine, source, name):
    """Dress the powerhead for inspection. The added fittings are specified
    once, relative to the sea-level model, then shifted by the nozzle length
    difference on the vacuum variant. Neither installed model pays this cost."""
    detail = source["inspection"]
    shift = engine["nozzle"]["length"]["value"] - source["engine"]["nozzle"]["length"]["value"]

    def raised(pt):
        return [pt[0], pt[1], pt[2] + shift]

    inspected = []
    for part in source["engine"]["parts"] + detail["parts"]:
        p = dict(part)
        key = p["name"]
        if key == "turbopump_volute":
            # A tapering spiral replaces the symmetric torus at full detail.
            cfg = detail["volute"]
            volute, = engines._torus(f"{name}_{key}", cfg, 48, "raptor_dark")
            volute.location = raised(p["at"])
            continue
        p.update(detail["joint_details"].get(key, {}))
        if key in detail["profiles"]:
            p.update(profile=detail["profiles"][key], smooth=True)
        if key.startswith("injector_port_") and p["kind"] == "pump":
            p.update(kind="lathe", profile=detail["port_profile"])
        if key in detail["paths"]:
            p.update(points=detail["paths"][key])
        if key in detail["pipe_parts"]:
            p.update(segments=20)
        if key in detail["finish_parts"]:
            p["texture"] = detail["coat"]
        if "at" in p:
            p["at"] = raised(p["at"])
        if "points" in p:
            p["points"] = [raised(pt) for pt in p["points"]]
        inspected.append(p)

    full = dict(engine, parts=inspected, powerhead={"profile": detail["powerhead"]})
    objects = engines.build(full, name, lod="full")
    for obj in objects:
        key = obj.name[len(name) + 1:]
        if key in detail["turning"] or key == "powerhead" or key.startswith("injector_port_"):
            for face in obj.data.polygons:
                if abs(face.normal.z) > 0.999:
                    face.use_smooth = False
        if key in ("valve_block", "valve_block_lower"):
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=detail["bevel"], segments=2)
            bm.to_mesh(obj.data)
            bm.free()


def build(spec):
    with parts.assembly("raptor3", core=True):
        detailed_engine(spec["engine"], spec, "raptor3")
    for d in spec.get("decals", []):
        with parts.assembly(f"raptor3_{d['name']}"):
            parts.decal(f"raptor3_{d['name']}", bpy.data.objects[f"raptor3_{d['on']}"], d["center"],
                        d["direction"], d["up"], d["width"], d["height"], d["material"],
                        shapes=list(d["shapes"].values()))
