# Voyager. Built in the frame of NASA's reference model (refs/voyager/reference-sheet.png),
# so our sheet and the reference sheet overlay: z up with the dish on top, science boom
# toward +y, magnetometer and RTG booms toward -y. Metres. Checked sizes come from
# specs/voyager.json `dimensions`; positions and angles no document gives come from its
# `from_reference_model` (each with how it was measured).
import math
import os
from typing import ClassVar

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from lib import materials, parts, textures, tiling

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _along(start, direction, s):
    return tuple(start[i] + direction[i] * s for i in range(3))

def _unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v)

# NASA's B model has hand-registered details on tex_01. Ray projection smears a
# lens across a barrel and a 1 cm truss gets only one or two samples. Give these
# details their own coordinates on the original illustration. The large panels
# and the reflector keep using the 2k projection. See spec.artwork for the source.
def _finishes():
    tex = bpy.data.images.load(os.path.join(HARNESS, "refs", "voyager", "tex_01.png"), check_existing=True)
    tex.colorspace_settings.name = "Non-Color"
    rgba = np.empty(1024 * 1024 * 4, dtype=np.float32)
    tex.pixels.foreach_get(rgba)
    rgb = rgba.reshape(512, 2, 512, 2, 4).mean(axis=(1, 3))[:, :, :3]
    img = tiling.image("voyager", "voyager_fittings", rgb, "sRGB")
    return {
        "metal": materials.image("voyager_clamps", img, metallic=.69, roughness=.34),
        "wrap": materials.image("voyager_blankets", img, metallic=.21, roughness=.59),
        "glass": materials.image("voyager_optics", img, metallic=.52, roughness=.17),
    }


def _map(obj, material, bounds, axes=(0, 2)):
    """Map the two selected axes to the given top-down tex_01 pixel rectangle."""
    me = obj.data
    me.materials.clear()
    me.materials.append(material)
    lo, hi = Vector(obj.bound_box[0]), Vector(obj.bound_box[6])
    i, j = axes
    layer = me.uv_layers.new(name="UVMap")
    u0, v0, u1, v1 = bounds
    for loop in me.loops:
        p = me.vertices[loop.vertex_index].co
        u = (p[i] - lo[i]) / max(hi[i] - lo[i], .00001)
        v = (p[j] - lo[j]) / max(hi[j] - lo[j], .00001)
        layer.data[loop.index].uv = ((u0 + u * (u1 - u0)) / 1024, 1 - (v1 + v * (v0 - v1)) / 1024)


class _Fittings:
    # Keep the small fittings in a few draws per assembly. Samples are pixel
    # rectangles in the source PNG, left, top, right, bottom.
    REGIONS: ClassVar = {
        "seam": ("wrap", (49, 66, 167, 123)),
        "frame": ("metal", (732, 76, 819, 122)),
        "black": ("metal", (419, 468, 441, 511)),
    }

    def __init__(self):
        self.meshes = {}

    def _mesh(self, mat):
        if mat not in self.meshes:
            self.meshes[mat] = bmesh.new()
        return self.meshes[mat]

    def line(self, mat, radius, *points):
        parts._tube(self._mesh(mat), [Vector(p) for p in points], radius, 5)

    def spin(self, mat, centre, axis, profile, sides=16):
        parts._lathe(self._mesh(mat), profile, sides, parts.frame(centre, axis))

    def finish(self, name, paints):
        for key, mesh in self.meshes.items():
            paint, bounds = self.REGIONS[key]
            obj = parts._object(f"{name}_{key}", mesh, None, Matrix(), smooth=True)
            obj.data.set_sharp_from_angle(angle=1.26)
            _map(obj, paints[paint], bounds)


def _blanket_seams(trim, top, bottom, radius, bd):
    # A stitched perimeter, edge tapes and corner keepers. Stay off the flat
    # centre of the +x bay, where the engraving mounts directly on the bus.
    corners = []
    for i in range(10):
        a = math.radians(18 + 36 * i)
        normal = Vector((math.cos(a), math.sin(a), 0))
        foot = normal * radius + Vector((0, 0, bottom))
        head = normal * radius + Vector((0, 0, top))
        corners.append(head)
        trim.line("seam", .009, foot, head)
        for p in (foot, head):
            trim.line("frame", .009, p - normal * .006, p + normal * .012)
        # A folded panel seam runs over the top blanket to the dish support.
        trim.line("seam", .009, *[(r * normal.x, r * normal.y, z + .003)
                  for r, z in bd["top_blanket"][1:9:2]])
    trim.line("seam", .011, *corners, corners[0])
    floor = [p - Vector((0, 0, top - bottom)) for p in corners]
    trim.line("seam", .011, *floor, floor[0])


def _record_bay(trim, paints, flat, radius, top, bottom, hole, z0):
    """Drape the original black fabric around the cover's actual footprint.

    The B texture also has a painted record at a different scale. Don't let
    that rim show through the gaps around the real three-dimensional disc.
    A 96-sided opening leaves the mounting face itself untouched.
    """
    bm = bmesh.new()
    width = radius * math.sin(math.pi / 10) - .004
    row = None
    for t in (0, .1, .38, .61, .86, 1):
        pts = []
        for i in range(96):
            a = i * math.tau / 96
            ca, sa = math.cos(a), math.sin(a)
            edge = min(width / max(abs(ca), .0001),
                       (top - z0 if sa > 0 else z0 - bottom) / max(abs(sa), .0001))
            r = hole + .00025 + (edge - hole - .00025) * t
            # A few diagonal seams stand proud of the tightly tensioned cloth.
            fold = (math.sin(9*a-2*t) + .74*math.sin(23*a+5*t) + .53*math.sin(28*a-1.5*t))
            x = flat + .001 + (.004 + .0017 * fold) * math.sin(math.pi*t)
            pts.append(bm.verts.new((x, r*ca, z0 + r*sa)))
        if row is not None:
            for i in range(96):
                bm.faces.new((row[i-1], pts[i-1], pts[i], row[i]))
        row = pts
    panel = parts._object("record_blanket", bm, None, Matrix(), smooth=True)
    _map(panel, paints["wrap"], (23, 18, 200, 144), (1, 2))
    # The grille on tex_01 shows a central rail and two
    # banks of thin blades. Orient the bright lip toward the bus centre.
    up = Vector((0, 0, 1))
    for sign in (-1, 1):
        a = sign * math.tau / 10
        n = Vector((math.cos(a), math.sin(a), 0))
        u = up.cross(n)
        origin = (flat + .004) * n + ((top + bottom) * .5) * up
        for z in (-.185, 0, .185):
            trim.line("black", .01, origin - .217*u + z*up, origin + .217*u + z*up)
        for i in range(10):
            centre = origin + .048 * (i - 4.5) * u
            trim.line("frame", .004, centre - .185*up, centre + .185*up)
            for s in (-1, 1):
                root = centre + up * (.18*s)
                trim.line("black", .006, root - .023*u, root + .023*u)


def _socket(trim, foot, tip, radius):
    a, b = Vector(foot), Vector(tip)
    trim.spin("frame", a, b - a, [(radius * 1.82, 0), (radius * 1.82, .026),
              (radius * 1.34, .032), (radius * 1.34, .061), (radius, .066)], 8)


def _instruments(sp, paints):
    trim = _Fittings()
    # Black folded covers with silver tabs and corner seams. The optical
    # bench hangs on a vertical pin, held by two spaced bearing flanges.
    for part in ("scan_head", "scan_upper", "scan_body", "scan_side", "scan_end"):
        lo, hi = sp["boxes"][part]
        x, y, z = lo
        X, Y, Z = hi
        for h in (z, Z):
            trim.line("seam", .008, (x, y, h), (x, Y, h), (X, Y, h), (X, y, h), (x, y, h))
        for a, b in [(X, Y), (x, y)]:
            trim.line("seam", .009, (a, b, z), (a, b, Z))
            trim.line("frame", .009, (a, b, Z - .072), (a, b, Z - .04))
    # Corner tabs fold over the scan-head insulation at the two service seams.
    for y in (3.089, 3.555):
        trim.line("black", .007, (.177, y, .092), (.177, y, .559))
        for z in (.343, .536):
            trim.line("frame", .011, (.17, y, z), (.191, y, z))
    trim.line("seam", .012, (.172, 3.077, .433), (.181, 3.345, .449), (.171, 3.570, .443))
    for z in (.301, .662):
        trim.spin("frame", (-.006, 3.68, z), (0, 0, 1),
                  [(.067, 0), (.087, .008), (.087, .031), (.067, .036)])
    trim.line("black", .011, (.114, 3.537, .56), (.134, 3.641, .51), (.124, 3.794, .24))
    trim.line("frame", .006, (.126, 3.53, .526), (.153, 3.64, .49), (.132, 3.774, .22))

    # Roll a lip and machine a pair of knife edges at the mouth of each
    # sunshade. Recess the lenses behind them, just forward of the blanket.
    for n in (1, 2):
        c = sp["cylinders"][f"scan_camera_{n}"]
        tip, r = c["to"], c["radius"]
        axis = (-1, 0, 0)
        trim.spin("black", tip, axis, [(r, .065), (r + .005, .051), (r + .005, .004),
                  (r, -.004), (r - .008, -.004), (r - .008, .064)], 24)
        for depth in (.018, .057):
            trim.spin("frame", tip, axis, [(r + .004, depth), (r + .007, depth + .003),
                      (r + .007, depth + .008), (r + .004, depth + .01)], 24)
        for depth in (.066, .103):
            trim.spin("black", tip, axis, [(r, depth), (r * .78, depth + .005), (r, depth + .009)], 20)
        x = .191 if n == 1 else .162
        lens = parts.lathe(f"scan_glass_{n}", [(r, 0), (.86 * r, .005), (0, .01)],
                           location=(x, tip[1], tip[2]), direction=(1, 0, 0), segments=24, material="black")
        _map(lens, paints["glass"], (280, 742, 363, 826) if n == 1 else (294, 668, 364, 738), (0, 1))

    # Support ring for the small reflector and the secondary barrel.
    dish = sp["dishes"]["scan_telescope"]
    r, h = dish["diameter"] / 2, dish["depth"]
    trim.spin("frame", dish["vertex"], dish["direction"],
              [(r - .008, h - .024), (r + .009, h - .004), (r + .009, h + .004), (r - .003, h + .004)], 32)
    secondary = sp["cylinders"]["scan_telescope_secondary"]
    trim.spin("black", secondary["to"], (-1, 0, 0),
              [(.088, .06), (.096, .035), (.096, .008), (.088, -.004), (.058, -.004), (.05, .006)], 24)
    trim.finish("scan_fittings", paints)


def build(spec):
    paints = _finishes()
    trim = _Fittings()
    d = {k: v["value"] for k, v in spec["dimensions"].items()}
    ref = {k: v["value"] for k, v in spec["from_reference_model"].items()}

    # Bus: decagon (NSSDCA size), centred on the reference model's bus height band, with a
    # flat facing +x like the reference model (prism roll 0 puts corners at +-18 deg).
    bus_h, bus_r = d["bus_height"], d["bus_across_corners"] / 2
    flat_r = bus_r * math.cos(math.radians(18))
    bottom = sum(ref["bus_z"]) / 2 - bus_h / 2
    top = bottom + bus_h
    parts.prism("bus", sides=10, radius=bus_r, height=bus_h, location=(0, 0, bottom),
                roll_deg=ref["bus_flat_azimuth_deg"], material="black")

    # Bus details from the reference model (spec bus_details): the domed blanket on the bus top,
    # the plate under it, two grille units on the top, boxes under the record and opposite it.
    bd = ref["bus_details"]
    parts.lathe("bus_blanket", [tuple(p) for p in bd["top_blanket"]], segments=40, material="black")
    _blanket_seams(trim, top, bottom, bus_r, bd)
    bp = bd["bottom_plate"]
    parts.prism("bus_bottom_plate", sides=10, radius=bp["radius"], height=bp["z"][1] - bp["z"][0],
                location=(0, 0, bp["z"][0]), roll_deg=ref["bus_flat_azimuth_deg"], material="black")
    ax = bd["top_boxes_axis"]
    yaw = math.degrees(math.atan2(ax[1], ax[0]))
    for i, unit in enumerate(bd["top_boxes"]):
        for part in ("grille", "body"):
            b = unit[part]
            parts.box(f"top_{part}_{i + 1}", tuple(b["size"]), location=tuple(b["centre"]), roll_deg=yaw,
                      material="black")
    for i, b in enumerate(bd["record_boxes"]):
        parts.box(f"record_box_{i + 1}", tuple(b["size"]), location=tuple(b["centre"]), material="black")

    # Upper ring between bus and dish (reference model), on two pairs of struts from the bus top.
    ring = ref["upper_ring"]
    for i, (a0, a1) in enumerate(bd["ring_struts"]):
        parts.strut(f"ring_strut_{i + 1}", a0, a1, radius=bd["ring_strut_radius"])
        _socket(trim, a0, a1, bd["ring_strut_radius"])
        _socket(trim, a1, a0, bd["ring_strut_radius"])
    parts.prism("upper_ring", sides=20, radius=ring["radius"], height=ring["z"][1] - ring["z"][0],
                location=(0, 0, ring["z"][0]), material="black", cap_top=False)

    # High-gain antenna: the reference model's paraboloid (vertex height and depth fitted to it).
    vertex = ref["hga_vertex_z"]
    parts.dish("hga", diameter=d["hga_diameter"], depth=ref["hga_depth"], location=(0, 0, vertex),
               segments=64)
    # Six paired members, following the endpoints measured on tex_02_AO.
    # Seat each shoe on this model's paraboloid, with both legs at one foot.
    fp, fh = ref["feed_platform"], ref["feed_horn"]
    R = d["hga_diameter"] / 2
    platform = parts.lathe("feed_platform", fp["profile"], segments=32, material="dark_metal")
    platform.data.set_sharp_from_angle(angle=1.1)
    feed = parts.lathe("feed", fp["tip"], segments=20, material="foil_gold")
    feed.data.set_sharp_from_angle(angle=1.1)
    for i, (x, y) in enumerate(fp["shoes"]):
        leg_z = vertex + ref["hga_depth"] * (math.hypot(x, y) / R) ** 2
        foot = Vector((x, y, leg_z))
        slope = 2 * ref["hga_depth"] / R**2
        normal = Vector((-slope * x, -slope * y, 1)).normalized()
        trim.spin("frame", foot - .004 * normal, normal,
                  [(.052, 0), (.052, .014), (.032, .028), (0, .028)], 12)
        for j, head in enumerate(fp["pairs"][i]):
            end = Vector((*head, fp["deck_z"]))
            start = foot + .014 * normal
            parts.strut(f"feed_leg_{i * 2 + j + 1}", start, end, radius=fp["rod"], material="dark_metal")
            _socket(trim, start, end, fp["rod"])
            _socket(trim, end, start, fp["rod"])
    parts.cylinder("feed_horn", radius=fh["diameter"] / 2, length=fh["top_z"] - vertex,
                   location=(0, 0, vertex), segments=16, material="foil_silver")

    # Under the bus (spec bus_details): eight legs from four corners to eight feet, and a flat
    # panel on the +y side carried by two struts.
    for i, (a0, a1) in enumerate(bd["under_legs"]):
        parts.strut(f"under_leg_{i + 1}", a0, a1, radius=bd["under_leg_radius"])
    up_ = bd["under_panel"]
    t0, t1 = Vector(up_["edge_top"][0]), Vector(up_["edge_top"][1])
    b0 = Vector(up_["edge_bottom"][0])
    across, down = t1 - t0, b0 - t0
    normal = down.cross(across).normalized()
    if normal.z < 0:
        normal = -normal
    centre = (t0 + t1) / 2 + down / 2 - normal * up_["thickness"] / 2
    parts.plate("under_panel", across.length, down.length, up_["thickness"], location=tuple(centre),
                direction=tuple(normal), up=tuple(-down), material="black")
    for i, (a0, a1) in enumerate(bd["under_panel_struts"]):
        parts.strut(f"under_panel_strut_{i + 1}", a0, a1, radius=bd["under_panel_strut_radius"])

    # Golden record: its aluminium cover (what shows on the bus; facts.record_cover), flat on
    # the bus face where the reference model's texture shows it. Size from the Smithsonian's
    # duplicate cover; engravings as a colour + normal map made from the fitted line drawing
    # (from_reference_model.record_texture). Checked by spec `mounts`.
    rc = ref["record_centre"]
    a = math.radians(rc["azimuth_deg"])
    n = (math.cos(a), math.sin(a), 0.0)
    hub = ref["record_hub"]  # its hole goes all the way through the record and cover
    base, normal = textures.engraved("golden_record", os.path.join(HARNESS, ref["record_texture"]["lines"]),
                                     os.path.join(HARNESS, "out", "voyager", "textures"), base=tuple(ref["record_gold"]))
    parts.disc("golden_record", radius=d["record_diameter"] / 2, thickness=d["record_depth"] - hub["height"],
               location=(flat_r * n[0], flat_r * n[1], rc["z"]), direction=n, roll_deg=ref["record_roll_deg"],
               hub=hub, material=materials.image("golden_record_cover", base, normal, metallic=1.0, roughness=ref["record_roughness"]))

    _record_bay(trim, paints, flat_r, bus_r, top, bottom, d["record_diameter"] / 2, rc["z"])

    # Magnetometer boom: a support truss from the bus out to the boom interface, then the
    # 13 m Astromast at the reference model's elevation. Lattice widths are estimated from
    # the reference sheet.
    # The support truss is collinear with the boom: the reference model's boom line runs
    # straight back into the bus, so the truss starts where that line meets the bus side.
    iface = tuple(ref["mag_boom_interface"])
    e = math.radians(ref["mag_boom_elevation_deg"])
    mag_dir = (0.0, -math.cos(e), math.sin(e))
    back = (iface[1] - (-flat_r * 0.8)) / mag_dir[1]   # step back along the line to just inside the bus
    truss_root = _along(iface, mag_dir, -back)
    truss_vec = tuple(iface[i] - truss_root[i] for i in range(3))
    truss_len = math.sqrt(sum(x * x for x in truss_vec))
    parts.boom("mag_support", length=truss_len, width=0.3, location=truss_root, direction=truss_vec,
               material="dark_metal")
    L = d["mag_boom_length"]
    parts.boom("mag_boom", length=L, width=0.25, location=iface, direction=mag_dir, material="foil_silver")
    # Canister the Astromast deploys from, around the boom root (estimated, spec mag_canister).
    can = ref["mag_canister"]
    parts.cylinder("mag_canister", radius=can["diameter"] / 2, length=can["length"],
                   location=_along(iface, mag_dir, -can["length"] / 2), direction=mag_dir, segments=20,
                   material="foil_silver")
    # Low-field magnetometers at the tip and at 0.57 of the length; the two high-field ones
    # ~1 m apart on the support truss (facts.mag_sensor_positions). Sensor sizes estimated.
    for name, f in (("lfm_outer", 1.0), ("lfm_inner", 0.57)):
        parts.cylinder(name, radius=ref["lfm_sensor"]["diameter"] / 2, length=0.2,
                       location=_along(iface, mag_dir, L * f - 0.1), direction=mag_dir, segments=16,
                       material="black")  # drums, diameter from the reference model
    tu = _unit(truss_vec)
    for name, s in (("hfm_inner", truss_len * 0.3), ("hfm_outer", truss_len * 0.3 + 1.0)):
        if s < truss_len:
            parts.box(name, (0.36, 0.36, 0.12), location=_along(truss_root, tu, s), direction=tu,
                      material="black")

    # RTGs: three units in tandem between the reference model's inner and outer ends,
    # drooping by its measured slope; a strut boom carries them from the bus underside.
    # Body diameter 40.6 cm (NSSDCA), fin span from the reference model.
    droop = math.radians(ref["rtg_stack_droop_deg"])
    rtg_dir = (0.0, -math.cos(droop), -math.sin(droop))
    y_in = ref["rtg_stack_inner_y"]
    z_in = ref["rtg_stack_centre_z_at_inner"] + math.tan(droop) * (y_in - (-2.6))
    inner = (0.0, y_in, z_in)
    unit, n = d["rtg_length"], 3
    space = 0.0  # mounted in tandem: units bolt end to end (NSSDCA "mounted in tandem")
    arm_root = (0.0, -flat_r, bottom + 0.1)
    arm_vec = tuple(inner[i] - arm_root[i] for i in range(3))
    parts.boom("rtg_boom", length=math.sqrt(sum(x * x for x in arm_vec)), width=0.2, location=arm_root,
               direction=arm_vec, material="dark_metal")
    for i in range(n):
        parts.rtg(f"rtg_{i + 1}", length=unit, radius=d["rtg_diameter"] / 2, fin_span=ref["rtg_fin_span"],
                  fins=6, location=_along(inner, rtg_dir, i * (unit + space)), direction=rtg_dir,
                  separate_fins=True)

    # Science boom toward +y from the bus face and scan platform at the far end.
    sci_z = ref["science_boom_z"]
    parts.boom("science_boom", length=d["science_boom_length"], width=0.3, location=(0, flat_r, sci_z),
               direction=(0, 1, 0), material="dark_metal")
    # Scan platform: the reference model's pieces (spec scan_platform), wrapped boxes and
    # the post, tube, camera barrels and telescope as cylinders.
    sp = ref["scan_platform"]
    for name, (lo, hi) in sp["boxes"].items():
        parts.box(name, tuple(h - l for l, h in zip(lo, hi)), location=tuple((l + h) / 2 for l, h in zip(lo, hi)),
                  material="black")
    for name, c in sp["cylinders"].items():
        a0, a1 = Vector(c["from"]), Vector(c["to"])
        open_tube = c.get("open", False)
        parts.cylinder(name, c["radius"], (a1 - a0).length, location=tuple(a0), direction=tuple(a1 - a0),
                       segments=24, material="black", caps=not open_tube)
        if open_tube:   # the lens at the back of a sunshade
            parts.cylinder(name + "_lens", c["radius"] * 0.95, 0.01, location=tuple(a0), direction=tuple(a1 - a0),
                           segments=24, material="black")
    for name, c in sp["troughs"].items():   # half cylinders, flat side up
        parts.lathe(name, [tuple(q) for q in c["profile"]], location=tuple(c["location"]),
                    direction=tuple(c["direction"]), segments=12, sweep_deg=c["sweep_deg"], smooth=False,
                    material="black")
    for name, c in sp["dishes"].items():
        parts.dish(name, diameter=c["diameter"], depth=c["depth"], location=tuple(c["vertex"]),
                   direction=tuple(c["direction"]), thickness=0.01, material="black")

    _instruments(sp, paints)
    trim.finish("bus_fittings", paints)
    # Map the actual reference metal strip down the four thin open trusses.
    # Smooth each hexagonal rod independently, retaining the exact silhouette.
    for name in ("mag_boom", "mag_support", "rtg_boom", "science_boom"):
        obj = bpy.data.objects[name]
        obj.data.shade_smooth()
        _map(obj, paints["metal"], (250, 551, 735, 567), (2, 1))

    # Plasma wave / radio astronomy whips: two 10 m rods at 90 degrees (facts.whip_angle_deg),
    # symmetric about the reference model's mean whip direction, from its root point.
    # Rod diameter ~0.5 in (Scarf & Gurnett, OCR).
    mean = (0.0, -0.596, -0.803)          # normalised mean of the reference model's two whips
    half = math.radians(90 / 2)
    root = (0.0, -1.09, 0.19)             # reference model whip root
    # Their base housing on the magnetometer support truss (spec whip_base_box).
    wb = ref["whip_base_box"]
    parts.box("whip_base", tuple(wb["size"]), location=tuple(wb["centre"]), material="dark_metal")
    for name, sx in (("whip_a", 1), ("whip_b", -1)):
        v = (sx * math.sin(half), mean[1] * math.cos(half), mean[2] * math.cos(half))
        parts.cylinder(name, radius=0.0064, length=d["whip_length"], location=root, direction=v,
                       segments=6, material="dark_metal")
