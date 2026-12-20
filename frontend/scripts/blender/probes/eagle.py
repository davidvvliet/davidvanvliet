"""Apollo 11, LM-5. Standing frame +z up, ladder on -y. See specs/eagle.json.

Measurements drive the contact plane, load paths, stage datums and openings. Detail
below those scales is an interpretation of the inspection roll and surface photos.
Mesh names retain landmarks for the checks. Group the many smaller fittings by finish
within each stage so one action can lift the complete upper stage.
"""

from math import cos, pi, sin, tan
from pathlib import Path
from random import Random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from lib import materials, parts, textures, tiling

REF = Path(__file__).resolve().parents[1] / "refs" / "eagle"
SILVER, STEEL, SKIN = "eagle_silver", "eagle_skirt", "eagle_skin"
WHITE, BLACK, DARK = "eagle_panel", "eagle_shadow", "eagle_dark"
GLASS, GOLD, FOIL = "eagle_glass", "eagle_gold", "eagle_film"
UP, FRONT = Vector((0, 0, 1)), Vector((0, -1, 0))


def blankets(spec):
    # One shared wrinkle normal tile. Different fold scale on struts and on blankets.
    settings = spec["materials"][FOIL]
    base, normal = tiling.crinkled_foil(
        "eagle",
        "eagle_blanket",
        settings["hex"],
        repeat=(0.83, 0.83),
        facet=0.037,
        tilt_deg=11,
        wrinkle=0.18,
        wrinkle_deg=14,
        stretch=2.0,
        spread=0.075,
        px_per_m=600,
        seed=11,
    )
    foil = materials.image("LM5 blanket", base, normal, settings["metallic"], settings["roughness"])
    wraps = {FOIL: foil}
    for key in [GOLD, SILVER, DARK]:
        # Keep the smooth metal and its insulating wrap separate.
        m = materials.get(key).copy()
        m.name = f"{key}_wrap"
        nt = m.node_tree
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = normal
        bump = nt.nodes.new("ShaderNodeNormalMap")
        bump.inputs["Strength"].default_value = 0.48 if key == DARK else 0.88
        nt.links.new(n.outputs["Color"], bump.inputs["Color"])
        nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
        wraps[key] = m
    return wraps


def film_uv(obj, per_m=1.2):
    # Oblique projection keeps the tile continuous over angular blankets. A slant
    # relative to all eight radial axes avoids flat UVs on vertical seams.
    uv = obj.data.uv_layers.new(name="UVMap")
    for loop in obj.data.loops:
        x, y, z = obj.data.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((0.88 * x + 0.47 * y - 0.2 * z) * per_m, (0.29 * x - 0.26 * y + z) * per_m)


class Trim:
    """Batch an LM stage's tapes, fasteners, fairings and tubing by material."""

    def __init__(self, prefix):
        self.prefix, self.by_finish = prefix, {}

    def mesh(self, material):
        if material not in self.by_finish:
            self.by_finish[material] = bmesh.new()
        return self.by_finish[material]

    def finish(self):
        for m, bm in self.by_finish.items():
            name = m if isinstance(m, str) else m.name
            obj = parts._object(self.prefix + "_" + name, bm, m, Matrix(), smooth=True)
            obj.data.set_sharp_from_angle(angle=1.20)
            if not isinstance(m, str):
                film_uv(obj, 2.9)

    def pipe(self, material, r, *path, sides=6):
        parts._tube(self.mesh(material), [Vector(p) for p in path], r, sides)

    def edge(self, mat, r, loop):
        self.pipe(mat, r, *loop, loop[0], sides=4)

    def block(self, mat, centre, size, axis=UP, roll=0):
        parts._box(self.mesh(mat), size, parts.frame(centre, axis, roll))

    def cone(self, mat, origin, axis, profile, sides=12):
        parts._lathe(self.mesh(mat), profile, sides, parts.frame(origin, axis))

    def panels(self, mat, points, faces, inward=False):
        bm = self.mesh(mat)
        verts = [bm.verts.new(p) for p in points]
        for face in faces:
            bm.faces.new([verts[i] for i in (face[::-1] if inward else face)])

    def face(self, mat, poly):
        self.panels(mat, poly, [range(len(poly))])


def direction(angle):
    return Vector((sin(angle), -cos(angle), 0))


def placard(name, width, height, centre, normal, spec):
    # The two decal PNGs are the unmodified NASA model textures. Rectangles in
    # pixel edge coordinates remove their old gold margin. The plaque uses the
    # brightness of the flown lettering relative to its local illumination.
    if name == "plaque":
        gray = textures._load_gray(str(REF / "plaque.jpg"))
        a = gray[-786:-514, 467:747]
        ink = np.clip((a + 0.002) / (textures._blur(a, 14) + 0.002), 0.14, 1)
        rgb = np.array(materials.colour(spec["materials"][SILVER]), dtype=np.float32)
        base = tiling.image("eagle", "LM5 inscription", rgb * ink[..., None], "sRGB")
        mat = materials.image("LM5 plaque", base, metallic=0.46, roughness=0.48)
        host = "plaque_mount"
    else:
        tex = bpy.data.images.load(str(REF / (name + ".png")), check_existing=True)
        mat = materials.image("LM5 " + name, tex, metallic=0.12, roughness=0.49)
        host = name + "_panel"
    parts.plate(
        host,
        width + 0.035,
        height + 0.035,
        0.012,
        location=centre,
        direction=normal,
        material=SILVER if name == "plaque" else GOLD,
    )
    obj = parts.plate(
        name, width, height, 0.002, location=centre + 0.012 * normal, direction=normal, material=mat
    )
    if name != "plaque":
        x0, x1, y0, y1 = (82, 502, 546, 767) if name == "flag" else (76, 559, 501, 792)
        for d in obj.data.uv_layers.active.data:
            u, v = d.uv
            d.uv = ((x0 + (x1 - x0) * u) / 900, 1 - (y1 - (y1 - y0) * v) / 900)


def lower_stage(trim, spec, wrap, seam):
    """Octagonal blanket envelope, deck with a real central well, lower skirt."""
    dims = spec["dimensions"]
    half = dims["descent_width"]["value"] / 2
    side = half * tan(pi / 8)
    low, belt, top = 1.355, 2.62, seam - 0.085
    # Build side walls with an open centre. The APS nozzle extends into a well
    # in the deck, whose collar remains on the surface after separation.
    parts.lathe(
        "descent_shell",
        [(half / cos(pi / 8), low), (half / cos(pi / 8), top)],
        segments=8,
        smooth=False,
        roll_deg=22.5,
        material=BLACK,
    )
    rng = Random(19690720)
    for i in range(8):
        n = direction(i * pi / 4)
        u = UP.cross(n)

        def pt(x, z, radius=half, n=n, u=u):
            return radius * n + x * u + z * UP

        for z0, z1, mat, w, h in [(low, belt, FOIL if i % 2 == 0 else DARK, 19, 14), (belt, top, DARK, 10, 5)]:
            # Radial pleats, with separate peaks and taped-down edges. Keep both
            # front labels on flat backing pads without foil poking through.
            ph = rng.uniform(0, 2 * pi)
            points = []
            for iy in range(h + 1):
                for ix in range(w + 1):
                    a, b = ix / w, iy / h
                    z = z0 + (z1 - z0) * b
                    x = (2 * a - 1) * side
                    free = (sin(pi * a) * sin(pi * b)) ** 0.55
                    fold = (
                        0.032 * abs(sin(10 * a - 4 * b + ph))
                        + 0.038 * (1 - abs(sin(9 * a + 5 * b + sin(4 * b)))) ** 3
                    )
                    fold += rng.uniform(-0.032, 0.033)
                    lift = (0.052 if mat == DARK else 0.085) + fold
                    if i in (1, 7) and z < 2.33 and abs(x) < 0.65:
                        lift *= 0.055
                    points.append(pt(x, z, half + 0.004 + free * lift))
            faces = []
            for y in range(h):
                for x in range(w):
                    k = y * (w + 1) + x
                    faces.append((k, k + 1, k + w + 2, k + w + 1))
            bm = bmesh.new()
            verts = [bm.verts.new(p) for p in points]
            for f in faces:
                bm.faces.new([verts[k] for k in f])
            obj = parts._object(f"blanket_{i}_{h}", bm, wrap[mat], Matrix(), smooth=True)
            film_uv(obj, 1.27 + 0.05 * i)
        # Corner tape, perimeter hems, closure straps.
        trim.pipe(wrap[GOLD], 0.023, pt(-side, low), pt(-side, top))
        if i % 2:
            # Broad, uneven taped corners and folded ports on the black covers.
            for s in (-1, 1):
                trim.pipe(
                    wrap[FOIL],
                    0.016,
                    pt(s * 0.872, 1.396, half + 0.027),
                    pt(s * 0.844, 1.849, half + 0.058),
                    pt(s * 0.868, 2.622, half + 0.016),
                )
            for x in (-0.474, 0.492):
                trim.pipe(wrap[GOLD], 0.011, pt(x, 2.577, half + 0.051), pt(x, 2.651, half + 0.033))
            trim.pipe(
                wrap[DARK],
                0.027,
                pt(-0.883, 2.443),
                pt(-0.479, 2.449, half + 0.099),
                pt(0.532, 2.423, half + 0.083),
                pt(0.883, 2.469),
            )
        for z in (belt, top - 0.01, low):
            trim.pipe(
                wrap[SILVER] if z > belt else wrap[FOIL],
                0.018,
                pt(-side, z, half + 0.007),
                pt(side, z, half + 0.007),
            )
        for x in (-0.76, 0.76):
            for z in (belt + 0.04, top - 0.06):
                trim.pipe(GOLD, 0.016, pt(x, z), pt(x, z, half + 0.046))
        # A ring of eight independent deck panels, including exposed tape.
        for z, r, mat, reverse in [(top, 0.61, DARK, False), (low, 1.04, wrap[SILVER], True)]:
            corners = [pt(-side, z), pt(side, z), pt(r * tan(pi / 8), z, r), pt(-r * tan(pi / 8), z, r)]
            trim.face(mat, corners[::-1] if reverse else corners)
            trim.pipe(STEEL, 0.016, corners[0], corners[-1])
        if i in (1, 7):
            placard(
                "lettering" if i == 1 else "flag",
                0.61,
                0.37 if i == 1 else 0.32,
                pt(0, 1.81, half + 0.015),
                n,
                spec,
            )
    parts.lathe(
        "stage_ring",
        [
            (0, seam - 0.86),
            (0.55, seam - 0.86),
            (0.55, seam - 0.02),
            (0.57, seam),
            (0.62, seam),
            (0.66, top - 0.025),
        ][::-1],
        segments=36,
        material=STEEL,
        smooth=False,
    )
    parts.lathe(
        "docking_recess",
        [(0, seam - 0.845), (0.545, seam - 0.845), (0.545, seam - 0.14)][::-1],
        segments=32,
        material=BLACK,
    )
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * 0.91, sy * 0.86
            trim.cone(
                SILVER,
                (x, y, top - 0.005),
                UP,
                [(0.136, 0), (0.097, 0.095), (0.052, 0.095), (0.052, 0.072), (0, 0.072)],
            )
            trim.pipe(
                GOLD,
                0.021,
                (x, y, top + 0.017),
                (x, sy * 1.68, top + 0.017),
                (sx * 1.24, sy * 1.79, top + 0.017),
            )
    b = dims["nozzle_clearance"]["value"]
    # Hollow skirt with rolled rim, a recessed throat, narrow reinforcing hoops,
    # and a reflective lower heat shield caught around the exit.
    parts.lathe(
        "descent_nozzle",
        [
            (0.751, b),
            (0.753, b + 0.023),
            (0.74, b + 0.031),
            (0.723, b + 0.23),
            (0.682, b + 0.54),
            (0.562, 1.42),
            (0.36, 1.78),
            (0.22, 1.87),
            (0.222, 1.81),
            (0.534, 1.39),
            (0.661, b + 0.54),
            (0.718, b + 0.1),
            (0.731, b + 0.012),
            (0.74, b),
            (0.751, b),
        ],
        segments=48,
        material=STEEL,
    )
    trim.cone(BLACK, (0, 0, 1.8), UP, [(0, 0), (0.305, 0), (0.31, 0.03)], 24)
    for z, r in [(b + 0.02, 0.755), (b + 0.28, 0.72), (b + 0.54, 0.686), (1.28, 0.592)]:
        trim.cone(SILVER, (0, 0, z), UP, [(r - 0.009, 0), (r, 0), (r, 0.012), (r - 0.009, 0.012)], 32)
    parts.lathe(
        "heat_shield",
        [(0.562, 1.378), (0.69, 1.24), (0.92, 1.245), (1.18, 1.36)],
        material=wrap[SILVER],
        segments=32,
    )
    film_uv(bpy.data.objects["heat_shield"])
    # Landing radar under the aft skirt (AS11-44-6581).
    trim.block(WHITE, (0, 1.47, 1.16), (0.69, 0.53, 0.36))
    trim.block(BLACK, (0, 1.47, 0.977), (0.63, 0.49, 0.022))
    for x in (-0.18, 0, 0.18):
        trim.block(SILVER, (x, 1.47, 0.963), (0.146, 0.41, 0.012))


def landing_leg(trim, spec, wrap, k, name):
    dims = spec["dimensions"]
    r0, h = dims["pad_diameter"]["value"] / 2, dims["pad_depth"]["value"]
    radius = dims["pad_centres"]["value"] / 2
    n = direction(k * pi / 2)
    lateral = UP.cross(n)

    def p(r, z, d=0):
        return r * n + z * UP + d * lateral

    pad = parts.lathe(
        "pad_" + name,
        [
            (0, 0),
            (0.18, 0),
            (0.32, 0.028),
            (0.432, 0.09),
            (r0, h - 0.028),
            (r0, h),
            (0.445, h),
            (0.417, 0.117),
            (0.307, 0.064),
            (0.149, 0.044),
            (0, 0.044),
        ],
        location=p(radius, 0),
        segments=32,
        material=wrap[GOLD],
    )
    film_uv(pad, 2)
    anchor = p(radius, 0.106)
    trim.cone(
        wrap[GOLD], p(radius, 0.035), UP, [(0.18, 0), (0.156, 0.075), (0.097, 0.12), (0.062, 0.14), (0, 0.14)]
    )
    trim.cone(wrap[FOIL], p(radius, 0.03), UP, [(0.302, 0.035), (0.409, 0.092), (0.446, 0.15)], 24)
    trim.cone(
        wrap[GOLD], p(radius, 0.144), UP, [(0.466, 0), (0.469, 0.012), (0.467, 0.031), (0.46, 0.035)], 24
    )
    for i in range(6):
        d = direction(i * pi / 3)
        trim.pipe(
            wrap[GOLD],
            0.014,
            p(radius, 0.117) + d * 0.109,
            p(radius, 0.058) + d * 0.258,
            p(radius, 0.132) + d * 0.434,
            sides=4,
        )
    knee = p(3.05, 2.87)
    # Landing loads go to the four-point outrigger via the primary. The sleeve
    # meets two secondary struts. The lower triangle is a separate folding truss.
    track = knee - anchor
    trim.pipe(wrap[GOLD], 0.085, anchor, knee, sides=12)
    trim.pipe(wrap[SILVER], 0.098, anchor + 0.334 * track, knee, sides=12)
    for t in (0.071, 0.266, 0.324):
        trim.pipe(wrap[FOIL], 0.093, anchor + t * track, anchor + (t + 0.023) * track, sides=9)
    for t in (0.335, 0.366, 0.455, 0.553, 0.65, 0.742, 0.84, 0.93, 0.98):
        trim.pipe(wrap[GOLD], 0.106, anchor + t * track, anchor + (t + 0.016) * track, sides=10)
    joint = anchor + 0.338 * track
    for s in (-1, 1):
        xb = s * 0.77
        root, hinge, high = p(2.14, 1.435, xb), p(2.92, 1.1, xb), p(2.14, 3.025, xb)
        trim.pipe(wrap[FOIL], 0.083, root, knee, high, sides=8)
        # Outrigger top cap. Two mirrored triangular drapes descend from the
        # deck to the knee hardware, as seen end-on in AS11-40-5927.
        elbow = p(2.736, 2.93, 0.42 * s)
        points = [
            p(2.133, 3.117),
            high + UP * 0.071,
            elbow + UP * 0.083,
            knee + UP * 0.087,
            p(2.611, 3.067),
            high - UP * 0.109,
            elbow - UP * 0.134,
            knee - UP * 0.061,
            p(2.611, 2.821),
        ]
        trim.panels(
            wrap[DARK],
            points,
            [(0, 1, 4), (1, 2, 4), (2, 3, 4), (1, 5, 6, 2), (2, 6, 7, 3), (6, 5, 8), (7, 6, 8)],
            s < 0,
        )
        trim.pipe(wrap[DARK], 0.026, points[1], points[2], points[3])
        trim.pipe(wrap[FOIL], 0.046, points[1], points[5])
        trim.pipe(DARK, 0.071, root, hinge)
        trim.pipe(wrap[SILVER], 0.053, hinge, joint)
        trim.pipe(DARK, 0.06, hinge, hinge.lerp(joint, 0.53))
        trim.pipe(STEEL, 0.039, hinge, p(2.35, 1.815, xb), root)
        trim.pipe(SILVER, 0.026, hinge, p(2.135, 1.416, -xb))
        trim.pipe(GOLD, 0.079, hinge, hinge.lerp(joint, 0.055))
        trim.pipe(GOLD, 0.069, hinge.lerp(joint, 0.5), hinge.lerp(joint, 0.56))
        trim.pipe(SILVER, 0.025, high, high.lerp(knee, 0.43), p(2.14, 2.86, xb))
    trim.pipe(DARK, 0.06, p(2.92, 1.1, -0.77), p(2.92, 1.1, 0.77))
    trim.pipe(wrap[GOLD], 0.103, knee - 0.118 * lateral, knee + 0.118 * lateral)
    trim.pipe(STEEL, 0.057, knee - 0.133 * lateral, knee + 0.133 * lateral)
    if k:
        # Bent at ground contact, then laid along the surface. Keep the deployed
        # length along the two segments without a fourth probe under the ladder.
        sign = -1 if k == 1 else 1
        a = p(radius - 0.25, 0.128, 0.05 * sign)
        b = p(radius - 0.438, 0.033, 0.15 * sign)
        travel = spec["facts"]["probe_length"]["value"] - (b - a).length
        c = b + travel * (-0.86 * n + 0.51 * sign * lateral).normalized()
        trim.pipe(GOLD, 0.013, a, b, c)
        trim.pipe(SILVER, 0.022, c, c.lerp(b, 0.064))
    else:
        ladder(trim, spec, anchor, knee)


def ladder(trim, spec, foot, knee):
    direction_up = (knee - foot).normalized()
    normal = Vector((0, -direction_up.z, direction_up.y))
    bottom = foot + direction_up * ((0.89 - foot.z) / direction_up.z) + normal * 0.132
    pitch = spec["dimensions"]["rung_pitch"]["value"]
    for i in range(9):
        mid = bottom + i * pitch * direction_up
        parts.strut(
            "rung_" + str(i),
            mid - Vector((0.256, 0, 0)),
            mid + Vector((0.256, 0, 0)),
            radius=0.013,
            segments=8,
            material=SILVER,
        )
    for s in (-1, 1):
        off = Vector((s * 0.25, 0, 0))
        trim.block(
            SILVER,
            bottom + off + direction_up * (4 * pitch),
            (0.021, 0.044, 8 * pitch + 0.116),
            axis=direction_up,
        )
        for k in (0, 4, 8):
            loc = bottom + k * pitch * direction_up
            trim.pipe(STEEL, 0.017, loc + off, loc - normal * 0.11)
        trim.pipe(
            SILVER,
            0.021,
            (s * 0.357, -3.14, 3.04),
            (s * 0.359, -3.04, 3.53),
            (s * 0.36, -2.4, 3.68),
            (s * 0.36, -2.22, 3.26),
        )
        trim.pipe(DARK, 0.038, knee, (s * 0.375, -3.125, 3.028))
    # Foil-wrapped post carries the plate behind the ladder.
    at = bottom + 1.5 * pitch * direction_up - normal * 0.028
    trim.pipe(
        SILVER, 0.085, at - 0.16 * direction_up - normal * 0.09, at + 0.16 * direction_up - normal * 0.09
    )
    placard("plaque", 0.166, 0.164, at, normal, spec)
    trim.block(DARK, (0, -2.677, 3.066), (0.81, 1.117, 0.081))
    for i in range(13):
        trim.block(SKIN, (0, -3.16 + i * 0.078, 3.117), (0.76, 0.062, 0.026))
    trim.block(SILVER, (0, -2.192, 3.157), (0.78, 0.609, 0.075))
    trim.block(DARK, (0, -2.048, 3.111), (0.704, 0.403, 0.063))
    for s in (-1, 1):
        trim.pipe(
            SILVER, 0.026, (s * 0.338, -1.991, 3.157), (s * 0.323, -2.326, 2.929), (s * 0.32, -2.896, 3.057)
        )
        trim.block(STEEL, (s * 0.376, -2.677, 3.145), (0.023, 1.087, 0.04))


def plume_shields(trim, wrap):
    # The lower edges of the flared deflectors clear the DS blanket. Their stays
    # run to the descent stage. The quads above lift clear of all four shields.
    for k in range(4):
        axis = direction(pi / 4 + k * pi / 2)
        side = UP.cross(axis)
        foot = axis * 2.61 + UP * 2.86
        rows = []
        for j in range(10):
            t = j / 9
            ring = []
            for i in range(9):
                a = (i / 8 - 0.5) * 1.75
                r = (0.49 - 0.31 * t) * (1 + 0.022 * sin(21 * t + 5 * i))
                ring.append(
                    foot + UP * (1.406 * t) + axis * (0.36 - 0.30 * t - r * cos(a)) + side * (r * sin(a))
                )
            rows.append(ring)
        points = [p for row in rows for p in row]
        faces = []
        for j in range(9):
            for i in range(8):
                s = j * 9 + i
                faces.append((s, s + 1, s + 10, s + 9))
        trim.panels(wrap[DARK], points, faces)
        trim.panels(wrap[DARK], [p - axis * 0.007 for p in points], faces, True)
        for row in [rows[0], rows[-1]]:
            trim.pipe(SILVER, 0.009, *row, sides=4)
        for i, sgn in [(0, -1), (-1, 1)]:
            trim.pipe(SILVER, 0.011, rows[0][i], rows[5][i], rows[-1][i])
            trim.pipe(SILVER, 0.016, rows[7][i], axis * 2.183 + UP * 3.113 + side * (0.675 * sgn))
            trim.pipe(STEEL, 0.031, rows[7][i], rows[7][i].lerp(rows[6][i], 0.415))
            trim.pipe(
                SILVER, 0.017, rows[0][i], axis * 2.14 + UP * 3.06 + side * (0.72 * sgn), rows[4][i], sides=6
            )
        trim.pipe(STEEL, 0.018, foot + UP * 0.06 - axis * 0.45, rows[0][4], rows[-1][4])


def equipment(trim, wrap, seam):
    # Transverse planes running fore to aft. Each bay has an independently
    # chamfered profile. Keep the flat panel normals at their seams.
    def enclosure(profile, fore, aft, paint, dark, edge=True):
        a = [Vector((x, fore, z)) for x, z in profile]
        b = [Vector((x, aft, z)) for x, z in profile]
        trim.face(paint, a)
        trim.face(paint, b[::-1])
        for i in range(len(a)):
            trim.face(dark if i in (1, 2, 3) else paint, [a[i - 1], b[i - 1], b[i], a[i]])
        if edge:
            trim.edge(SILVER, 0.01, b)
            trim.edge(STEEL, 0.007, a)
        return a, b

    center = [
        (-1.18, 3.47),
        (-0.86, seam),
        (0.82, seam),
        (1.23, 3.59),
        (1.32, 5.78),
        (0.92, 6.28),
        (-0.93, 6.28),
        (-1.18, 5.93),
    ]
    enclosure(center, -0.89, 0.933, SKIN, DARK)
    tail = [
        (-1.48, 4.18),
        (-1.12, 3.92),
        (1.14, 3.92),
        (1.5, 4.22),
        (1.50, 5.70),
        (1.20, 5.91),
        (0.47, 6.074),
        (-0.75, 6.07),
        (-1.48, 5.68),
    ]
    enclosure(tail, 0.81, 2.035, WHITE, DARK)
    trim.pipe(STEEL, 0.009, (-1.483, 2.038, 5.387), (1.5, 2.038, 5.387))
    for x in (-1.48, 1.50):
        trim.block(wrap[SILVER], (x, 1.979, 4.918), (0.053, 0.129, 1.475))
        for z in (4.329, 5.608):
            trim.pipe(wrap[SILVER], 0.017, (x, 0.936, z), (x, 2.038, z))
    trim.pipe(wrap[GOLD], 0.026, (0.736, 2.046, 4.327), (0.822, 2.049, 4.417))
    # Lower mounting bay and the insulated fillet under the aft equipment box.
    trim.block(wrap[FOIL], (0, 1.121, 3.667), (1.608, 0.51, 0.56))
    trim.block(BLACK, (0, 1.116, 3.334), (1.766, 0.647, 0.175))
    for x in (-0.804, 0.785):
        trim.pipe(wrap[DARK], 0.061, (x, 1.042, 3.341), (x, 1.725, 3.955))
        trim.pipe(SILVER, 0.013, (x, 1.207, 3.329), (x, 1.428, 3.697), (x, 1.343, 3.943))
    for x, z in [(-1.04, 5.922), (-0.665, 6.066), (-0.123, 6.068), (0.42, 6.068), (0.98, 5.949)]:
        trim.pipe(STEEL, 0.006, (x, 2.04, 3.928), (x, 2.04, z))
        for i in range(6):
            h = 3.969 + i * (z - 4.008) / 5
            trim.pipe(DARK, 0.014, (x, 2.035, h), (x, 2.049, h), sides=5)
    for i in range(19):
        trim.block(SILVER, ((i - 9) * 0.11, 1.44, 3.911), (0.046, 1.15, 0.024))
    for s in (-1, 1):
        x = 1.32 if s > 0 else -1.18
        for z in (5.23, 5.72):
            a = x - 0.041 * (5.78 - z) if s > 0 else x
            trim.pipe(STEEL, 0.008, (a, -0.85, z), (a, 0.919, z))
        for y in (-0.51, 0.21, 0.68):
            trim.pipe(
                SILVER,
                0.011,
                (x - 0.035 if s > 0 else x, y, 4.77),
                (x, y, 5.78 if s > 0 else 5.93),
                (0.924 * s, y, 6.28),
                (0.332 * s, y, 6.28),
            )
        # The lighter end faces of the equipment cages are interrupted by a
        # dark horizontal belt and several diagonal thermal seams.
        for z in (4.361, 5.361):
            a = 1.50 if s > 0 else -1.48
            trim.pipe(STEEL, 0.01, (a, 0.848, z), (a, 2.026, z))
        # The propellant housings are offset by different amounts from the
        # thrust axis. Their front and rear faces have angled blanking panels.
        cx, cz = (1.704, 4.032) if s == 1 else (-1.254, 4.047)
        w = 0.797 if s == 1 else 0.672
        outline = [(cx + w * cos((i + 0.5) * pi / 4), cz + 0.778 * sin((i + 0.5) * pi / 4)) for i in range(8)]
        a, b = enclosure(outline, -0.82, 0.828, STEEL, DARK)
        for i in (0, 2, 4, 6):
            tip = Vector((cx, -1.012, cz))
            trim.face(DARK if i == 6 else SKIN, [tip, a[i], a[i + 1]])
            trim.face(BLACK if i == 4 else WHITE, [tip, a[i + 1], a[(i + 2) % 8]])
            trim.pipe(SILVER, 0.009, tip, a[i])
            trim.pipe(SILVER, 0.008, a[i], b[i])
        for j in (0, 2, 4, 6):
            trim.pipe(SILVER, 0.01, b[j], b[(j + 3) % 8])
        trim.pipe(wrap[FOIL], 0.027, (cx, -0.7, cz - 0.713), (cx, 0.69, cz - 0.713))
        trim.pipe(SILVER, 0.012, a[0], b[7], a[6])
        trim.pipe(SILVER, 0.01, a[3], b[4], a[5])
        # Main ascent-stage lower rails and four separation fittings.
        for y in (-0.86, 0.86):
            trim.cone(STEEL, (0.91 * s, y, seam), UP, [(0.088, 0), (0.098, 0.032), (0.056, 0.18)], 10)
            trim.pipe(DARK, 0.047, (0.91 * s, y, seam + 0.021), (0.49 * s, 0.22 * y, 3.425))
    # Visible when lifted: one continuous APS bell in a mounting cradle.
    parts.lathe(
        "ascent_nozzle",
        [
            (0.397, 2.53),
            (0.394, 2.554),
            (0.35, 2.736),
            (0.313, 2.84),
            (0.232, 2.976),
            (0.148, 3.096),
            (0.136, 3.18),
            (0.158, 3.247),
            (0.177, 3.337),
            (0.135, 3.33),
            (0.119, 3.169),
            (0.133, 3.096),
            (0.222, 2.977),
            (0.307, 2.81),
            (0.379, 2.538),
            (0.397, 2.53),
        ],
        segments=32,
        material=STEEL,
    )
    for r, z in ((0.40, 2.53), (0.361, 2.714), (0.241, 2.965), (0.166, 3.19)):
        trim.cone(SILVER, (0, 0, z), UP, [(r - 0.022, 0), (r, 0), (r, 0.016), (r - 0.02, 0.016)], 24)
    trim.cone(wrap[FOIL], (0, 0, seam), UP, [(0.162, 0), (0.315, -0.046), (0.428, 0.006), (0.426, 0.14)], 20)
    trim.cone(BLACK, (0, 0, 3.215), UP, [(0, 0), (0.175, 0), (0.175, 0.03)], 20)


def cabin(trim, spec, wrap):
    # The angular forward bulkhead, two recessed triangular panes and central
    # tunnel each have their own facing. The access door sits under the overhang.
    hatch = spec["dimensions"]["forward_hatch"]["value"]
    for sign in (-1, 1):

        def v(x, y, z, sign=sign):
            return Vector((sign * x, -y, z))

        def panel(mat, *vertices, sign=sign):
            trim.face(mat, vertices if sign > 0 else vertices[::-1])

        lo = v(0, 1.85, 3.404)
        base = v(0.71, 1.85, 3.404)
        lower = v(1.352, 1.515, 4.04)
        wide = v(1.493, 1.344, 4.712)
        cheek = v(1.301, 1.528, 5.432)
        temple = v(0.731, 1.406, 5.955)
        top = v(0, 1.41, 6.086)
        edge = [lo, base, lower, wide, cheek, temple, top]
        back = [Vector((p.x, -0.794, p.z)) for p in edge]
        for i in range(6):
            panel([DARK, DARK, BLACK, SKIN, WHITE, SKIN][i], edge[i], back[i], back[i + 1], edge[i + 1])
        panel(DARK, *back[::-1])
        chin = v(0.614, 1.85, 4.54)
        brow = v(0.465, 2.21, 4.612)
        crown = v(0.30, 1.865, 5.614)
        nose = v(0.431, 2.243, 5.36)
        panel(SKIN, lo, base, chin, v(0, 1.85, 4.54))
        panel(SKIN, base, lower, wide, chin)
        panel(WHITE, chin, wide, brow)
        panel(DARK, chin, brow, v(0, 2.21, 4.612), v(0, 1.85, 4.54))
        panel(DARK, brow, nose, v(0, 2.243, 5.36), v(0, 2.21, 4.612))
        panel(SKIN, nose, crown, v(0, 1.865, 5.614), v(0, 2.243, 5.36))
        panel(SKIN, crown, temple, top, v(0, 1.865, 5.614))
        panel(DARK, nose, cheek, temple, crown)
        a, b, c = v(0.346, 2.053, 5.456), v(1.12, 1.716, 5.345), v(0.565, 2.003, 4.746)
        # Black window mask surrounding the light-catching raised frame.
        panel(BLACK, brow, c, a, nose)
        panel(BLACK, nose, a, b, cheek)
        panel(BLACK, cheek, b, c, brow, wide)
        panel(GLASS, a, c, b)
        trim.edge(STEEL, 0.037, [a, c, b])
        trim.pipe(SKIN, 0.012, a + FRONT * 0.029, b + FRONT * 0.033, cheek)
        trim.pipe(STEEL, 0.01, base, lower, wide, cheek)
        trim.pipe(STEEL, 0.008, lower.lerp(wide, 0.473), chin.lerp(wide, 0.298), base.lerp(chin, 0.309))
        trim.pipe(SILVER, 0.01, brow, wide)
        trim.pipe(STEEL, 0.009, temple, top)
        trim.pipe(SILVER, 0.012, temple, crown)
        trim.pipe(SILVER, 0.014, temple.lerp(cheek, 0.14), back[5])
        trim.edge(SILVER, 0.008, [p + FRONT * 0.021 for p in (a, c, b)])
        trim.pipe(SILVER, 0.012, base, brow, nose, crown)
        trim.pipe(STEEL, 0.009, b, cheek, temple)
        for p in [base, lower, cheek, crown]:
            trim.pipe(SILVER, 0.012, p + FRONT * 0.012, p - FRONT * 0.014)
        # Commander’s etched landing-point marks, visible on the starboard
        # side of a front photograph. Keep them subdued at gallery distance.
        if sign == 1:
            trim.pipe(STEEL, 0.003, c.lerp(a, 0.097), a.lerp(b, 0.194), sides=4)
            for j in range(7):
                p = a.lerp(b, 0.194).lerp(c.lerp(a, 0.097), 0.14 + j * 0.109)
                q = (b - a) * (0.044 if j % 2 == 0 else 0.02)
                trim.pipe(STEEL, 0.003, p - q, p + q, sides=4)
        trim.pipe(wrap[FOIL], 0.033, base, v(0.646, 1.894, 4.49))
        trim.pipe(SILVER, 0.014, v(0.646, 1.894, 4.485), v(0.468, 2.215, 4.631))

    parts.plate("hatch", hatch, hatch, 0.025, location=(0, -1.847, 3.941), direction=FRONT, material=STEEL)
    for s in (-1, 1):
        trim.block(SILVER, (s * 0.417, -1.883, 3.941), (0.027, 0.04, 0.867))
        trim.block(SILVER, (0, -1.883, 3.941 + s * 0.417), (0.844, 0.04, 0.028))
        for k in range(6):
            trim.pipe(
                DARK, 0.01, (s * 0.417, -1.901, 3.593 + 0.135 * k), (s * 0.417, -1.912, 3.593 + 0.135 * k)
            )
        trim.block(SILVER, (s * 0.185, -1.882, 3.944), (0.251, 0.019, 0.014))
        for k in (-1, 1):
            trim.block(STEEL, (s * 0.423, -1.913, 3.942 + 0.302 * k), (0.071, 0.04, 0.081))
            trim.pipe(
                SILVER, 0.017, (s * 0.424, -1.935, 3.895 + 0.302 * k), (s * 0.424, -1.935, 3.99 + 0.302 * k)
            )
            trim.pipe(
                STEEL,
                0.015,
                (s * 0.494, -1.861, 3.659 + 0.55 * (k + 1) / 2),
                (s * 0.49, -1.907, 3.659 + 0.55 * (k + 1) / 2),
            )
        trim.pipe(
            STEEL,
            0.014,
            (s * 0.272, -1.858, 3.757),
            (s * 0.268, -1.91, 3.768),
            (s * 0.113, -1.917, 3.828),
            (s * 0.11, -1.858, 3.837),
        )
        trim.cone(
            DARK if s < 0 else GOLD,
            (s * 0.394, -1.863, 4.00),
            FRONT,
            [(0.098, 0), (0.092, 0.037), (0, 0.037)],
            12,
        )
    trim.cone(
        SILVER,
        (0, -1.854, 3.945),
        FRONT,
        [(0.067, 0), (0.067, 0.046), (0.041, 0.046), (0.041, 0.055), (0, 0.055)],
    )
    trim.pipe(STEEL, 0.024, (0, -1.92, 3.945), (0.129, -1.92, 4.037))
    trim.pipe(
        WHITE, 0.01, (-0.07, -1.877, 4.17), (-0.07, -1.917, 4.17), (0.072, -1.917, 4.17), (0.072, -1.877, 4.17)
    )
    # Boarding sill belongs to the upper stage and clears the porch as it lifts.
    trim.block(SILVER, (0, -1.932, 3.458), (0.976, 0.226, 0.072))
    trim.block(DARK, (0, -1.963, 3.501), (0.863, 0.148, 0.021))
    for s in (-1, 1):
        trim.pipe(STEEL, 0.025, (s * 0.455, -1.86, 3.575), (s * 0.455, -2.032, 3.456))
    # Tracking light on the central black nose panel.
    trim.cone(WHITE, (0, -2.215, 4.966), FRONT, [(0.154, 0), (0.158, 0.043), (0.105, 0.043), (0.099, 0)], 28)
    trim.cone(GLASS, (0, -2.238, 4.966), FRONT, [(0.108, 0), (0.097, 0.018), (0, 0.025)], 28)
    for x in (-0.29, 0.29):
        trim.pipe(WHITE, 0.023, (x, -2.207, 4.894), (x, -2.261, 4.894))


def attitude_jets(trim, wrap):
    # Four nozzles per quadrangular pod. The flared windows behind them stay
    # planar and the downward-facing bell clears the shield on its own stage.
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y, z = 1.76 * sx, 1.76 * sy, 4.791
            hub = Vector((x, y, z))
            along = Vector((sx, sy, 0)).normalized()
            horiz = UP.cross(along)
            root = Vector((1.14 * sx, 1.17 * sy, 4.873))
            trim.block(wrap[SILVER], hub, (0.313, 0.307, 0.328))
            ring = [root + 0.405 * a * horiz + 0.293 * b * UP for a, b in ((1, -1), (1, 1), (-1, 1), (-1, -1))]
            for i in range(4):
                trim.face(DARK if i % 2 else wrap[SILVER], [ring[i - 1], ring[i], hub])
            for a in (-1, 1):
                trim.pipe(STEEL, 0.034, hub, (1.07 * sx, 1.22 * sy, 4.82 + a * 0.41))
            for axis in [UP, -UP, Vector((sx, 0, 0)), Vector((0, sy, 0))]:
                mount = hub + axis * 0.136
                trim.cone(
                    STEEL,
                    mount,
                    axis,
                    [
                        (0.045, 0),
                        (0.055, 0.086),
                        (0.078, 0.168),
                        (0.09, 0.238),
                        (0.079, 0.24),
                        (0.064, 0.17),
                        (0.033, 0.061),
                        (0, 0.061),
                    ],
                    12,
                )
                for r, t in ((0.061, 0.085), (0.077, 0.15), (0.096, 0.231)):
                    trim.cone(SILVER, mount, axis, [(r, t), (r, t + 0.009)], 12)
            trim.block(WHITE, (x, y + 0.157 * sy, z + 0.096), (0.111, 0.012, 0.071))
            for i in range(3):
                trim.block(STEEL, (x + (i - 1) * 0.034, y + 0.164 * sy, z + 0.096), (0.006, 0.006, 0.064))


def antennas(trim, spec, wrap):
    radius = spec["dimensions"]["tunnel_diameter"]["value"] / 2
    parts.cylinder("tunnel", radius, 0.264, location=(0, 0, 6.14), segments=40, material=BLACK)
    trim.cone(
        SILVER, (0, 0, 6.269), UP, [(0.49, 0), (0.48, 0.136), (0.452, 0.162), (0.404, 0.162), (0.404, 0)], 36
    )
    trim.cone(
        BLACK, (0, 0, 6.265), UP, [(0.409, 0), (0.409, 0.114), (0.387, 0.11), (0.387, 0.013), (0, 0.013)], 32
    )
    trim.cone(STEEL, (0, 0, 6.277), UP, [(0.355, 0), (0.301, 0.019), (0, 0.019)], 28)
    for s in (-1, 1):
        trim.pipe(SILVER, 0.018, (0.062 * s, -0.28, 6.294), (0.062 * s, 0.28, 6.294))
        trim.pipe(SILVER, 0.022, (0.315 * s, 0, 6.296), (0.062 * s, 0, 6.296))
        trim.pipe(STEEL, 0.027, (0.493 * s, 0, 6.28), (0.763 * s, 0, 6.283), (0.836 * s, 0.093, 6.285))
        trim.block(BLACK, (0.783 * s, 0.124, 6.292), (0.132, 0.241, 0.034))
        for i in range(4):
            trim.block(SILVER, (0.778 * s, 0.049 + i * 0.053, 6.315), (0.115, 0.02, 0.017))
    trim.pipe(
        STEEL,
        0.021,
        (-0.731, 0.657, 6.284),
        (-0.342, 0.551, 6.284),
        (0.186, 0.554, 6.284),
        (0.394, 0.738, 6.284),
    )
    for i in range(12):
        e = direction(pi * i / 6)
        trim.pipe(DARK, 0.018, e * 0.437 + 6.43 * UP, e * 0.437 + 6.456 * UP)
    for x in (-0.186, 0.186):
        trim.pipe(STEEL, 0.047, (x, -1.282, 5.866), (x, -1.723, 6.322), (0, -1.868, 6.548))
        trim.pipe(STEEL, 0.034, (x, -0.697, 6.224), (x, -1.723, 6.322))
    trim.block(BLACK, (0, -1.723, 6.39), (0.372, 0.212, 0.198))
    for name, ctr, axis, d, dep in [
        ("radar", (0, -1.904, 6.598), (0.195, -1, 0.266), 0.726, 0.101),
        ("s_band", (-1.792, -0.542, 5.999), (-0.91, -0.31, 0.514), 0.641, 0.104),
    ]:
        normal = Vector(axis).normalized()
        center = Vector(ctr)
        parts.dish(name, d, dep, ctr, axis, thickness=0.014, rings=5, segments=28, material=WHITE)
        trim.cone(
            STEEL,
            center,
            normal,
            [
                (d / 2 - 0.008, dep - 0.009),
                (d / 2 + 0.014, dep - 0.005),
                (d / 2 + 0.012, dep + 0.016),
                (d / 2 - 0.01, dep + 0.016),
            ],
            28,
        )
        pin = center + normal * d * 0.375
        trim.pipe(DARK, 0.033, pin, pin + 0.045 * normal)
        tripod = normal.orthogonal().normalized()
        for i in range(3):
            angle = 2 * i * pi / 3
            anchor = (
                center + dep * normal + (cos(angle) * tripod + sin(angle) * normal.cross(tripod)) * (d * 0.5)
            )
            trim.pipe(STEEL, 0.008, pin, anchor)
        trim.pipe(STEEL, 0.068, center - 0.156 * normal, center + 0.017 * normal)
    trim.pipe(SILVER, 0.023, (-1.14, -0.588, 5.812), (-1.534, -0.557, 5.853), (-1.702, -0.518, 5.92))
    trim.pipe(wrap[GOLD], 0.058, (-1.052, -0.48, 5.561), (-1.563, -0.503, 5.867), (-1.78, -0.54, 5.996))
    for x, y, s in [(-0.87, 0.853, -1), (1.051, -0.47, 1)]:
        p = Vector((x, y, 6.024))
        m = p + Vector((0.59 * s, -0.025, 0.338))
        trim.pipe(wrap[SILVER], 0.043, p, m)
        trim.pipe(GOLD, 0.037, m, m + UP * 0.11)
        for i in range(4):
            arm = direction(i * pi / 2 + 0.41) * 0.227
            end = m + arm + UP * 0.196
            trim.pipe(STEEL, 0.007, m + UP * 0.075, end)
            trim.pipe(WHITE, 0.015, end, end + 0.014 * arm.normalized())
    trim.pipe(STEEL, 0.016, (0.822, 0.675, 6.27), (0.822, 0.675, 6.958))
    trim.cone(WHITE, (0.822, 0.675, 6.532), UP, [(0.069, 0), (0.01, 0.197)], 10)


def build(spec):
    seam = spec["dimensions"]["descent_height"]["value"]
    wrap = blankets(spec)
    with parts.assembly("Descent stage", core=True):
        trim = Trim("descent")
        lower_stage(trim, spec, wrap, seam)
        for i, name in enumerate(("front", "right", "aft", "left")):
            landing_leg(trim, spec, wrap, i, name)
        plume_shields(trim, wrap)
        trim.finish()
    with parts.assembly("Ascent stage"):
        trim = Trim("ascent")
        equipment(trim, wrap, seam)
        cabin(trim, spec, wrap)
        attitude_jets(trim, wrap)
        antennas(trim, spec, wrap)
        trim.finish()
