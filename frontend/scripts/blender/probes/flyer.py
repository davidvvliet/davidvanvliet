"""1903 Wright Flyer. X to pilot's right, -Y forward, Z up, metres.

Numbers not from the spec are estimates scaled off the 1950 Christman drawings.
Plan stations use the centre of the main chord as Y zero. The fabric is opaque
with shadows from the frame baked into a repeating bay, so there is no blend
sorting between the two wings, the canard and the rigging.
"""
from math import cos, sin, pi, radians, sqrt

import bmesh
import numpy as np
from mathutils import Matrix, Vector

from lib import materials, parts, tiling


class Frame:
    """Batch the many separate lengths of a given material into one mesh."""

    def __init__(self):
        self.groups = {}

    def mesh(self, mat):
        if mat not in self.groups:
            self.groups[mat] = bmesh.new()
        return self.groups[mat]

    def rod(self, mat, a, b, r, n=7):
        delta = Vector(b) - Vector(a)
        bm = self.mesh(mat)
        parts._cyl(bm, r, delta.length, n, parts.frame(a, delta))
        if n >= 7:
            # Smooth only the barrel, leaving the ends and hex heads crisp.
            bm.faces.ensure_lookup_table()
            for i in range(len(bm.faces) - n - 2, len(bm.faces)):
                if len(bm.faces[i].verts) == 4:
                    bm.faces[i].smooth = True

    def brace(self, mat, a, b, width, depth):
        delta = Vector(b) - Vector(a)
        parts._box(self.mesh(mat), (width, depth, delta.length),
                   parts.frame(Vector(a) + delta / 2, delta))

    def box(self, mat, p, size):
        parts._box(self.mesh(mat), size, Matrix.Translation(p))

    def path(self, mat, pts, radius, n=7, section=None):
        bm = self.mesh(mat)
        start = len(bm.faces)
        parts._tube(bm, [Vector(p) for p in pts], radius, n,
                    section=section, normal=Vector((1, 0, 0)) if section else None)
        if section is None and n >= 6:
            bm.faces.ensure_lookup_table()
            for i in range(start, len(bm.faces) - 2):
                bm.faces[i].smooth = True

    def wire(self, a, b, r=0.0038):
        self.rod("steel", a, b, r, 4)

    def flush(self, name):
        for mat, bm in self.groups.items():
            parts._object(name if len(self.groups) == 1 else f"{name}_{mat}",
                          bm, mat, Matrix())


def timber(spec):
    """Straight-grain varnished timber, cut along each member's longest axis."""
    h, w = 384, 128
    v, u = np.mgrid[0:h, 0:w]
    u, v = (u + .5) / w, (v + .5) / h
    bend = tiling._noise(h, w, 152, 52, 64)
    growth = np.sin(2 * pi * (17 * u + .67 * bend))
    grain = tiling._noise(h, w, 71, 1.3, 132)
    fleck = tiling._noise(h, w, 12, .6, 785)
    shade = (1 - .062 * ((growth + 1) / 2) ** 5 + .116 * grain
             + .062 * fleck + .057 * tiling._noise(h, w, 118, 14, 972))
    for mat in ("spruce", "ash"):
        finish = spec["materials"][mat]
        rgb = shade[:, :, None] * tiling.srgb(finish["hex"])
        base = tiling.image("flyer", mat + "_grain", rgb.astype(np.float32), "sRGB")
        material = materials.image("sawn_" + mat, base, metallic=0, roughness=finish["roughness"])
        for obj in parts.collection().objects:
            mesh = obj.data
            if len(mesh.materials) != 1 or mesh.materials[0].name != mat:
                continue
            mesh.materials[0] = material
            # Island-wise principal component makes the grain follow diagonal
            # truss members as well as vertical struts, even in a batched mesh.
            layer = mesh.uv_layers.new(name="UVMap")
            links = [[] for v in mesh.vertices]
            for edge in mesh.edges:
                a, b = edge.vertices
                links[a].append(b)
                links[b].append(a)
            by_vertex = {}
            for vertex in mesh.vertices:
                if vertex.index in by_vertex:
                    continue
                todo, found = [vertex.index], {vertex.index}
                while todo:
                    for i in links[todo.pop()]:
                        if i not in found:
                            todo.append(i)
                            found.add(i)
                coords = np.array([mesh.vertices[i].co for i in sorted(found)])
                axis = Vector(np.linalg.eigh(np.cov(coords.T))[1][:, -1])
                for i in found:
                    by_vertex[i] = axis
            for face in mesh.polygons:
                axis = by_vertex[face.vertices[0]]
                if abs(face.normal.dot(axis)) > .95:
                    axis = face.normal.orthogonal().normalized()
                across = face.normal.cross(axis).normalized()
                for idx in face.loop_indices:
                    p = mesh.vertices[mesh.loops[idx].vertex_index].co
                    layer.data[idx].uv = (p.dot(across) / .18, p.dot(axis) / 1.07)


def muslin(spec, chord):
    h, w = 512, 128
    v, u = np.mgrid[0:h, 0:w]
    u, v = (u + 0.5) / w, (v + 0.5) / h
    # Faint broad shadows below the unbleached fabric, with a narrow raised seam.
    du = np.minimum(u, 1 - u)
    rib = np.exp(-(du / .036) ** 2)
    seam = np.exp(-((du - .035) / .009) ** 2)
    stitch = np.exp(-((du - .048) / .007) ** 2) * (np.sin(v * 2 * pi * 132) > 0)
    spar = np.exp(-((v - .621) / .012) ** 2)
    edge = np.exp(-((v - .018) / .016) ** 2) + np.exp(-((v - .991) / .01) ** 2)
    crease = tiling._noise(h, w, 34, 5, 117)
    thread = tiling._noise(h, w, 1, 1, 213)
    color = (1 - .212 * rib - .052 * seam - .083 * stitch - .134 * spar - .098 * edge
             + .031 * crease + .038 * thread + .024 * tiling._noise(h, w, 92, 29, 51))
    entry = spec["materials"]["linen"]
    rgb = (color[:, :, None] * tiling.srgb(entry["hex"])).clip(0, 1)
    base = tiling.image("flyer", "muslin", rgb.astype(np.float32), "sRGB")
    relief = .0012 * rib + .00036 * seam + .0005 * crease + .00017 * thread + .001 * spar
    normal = tiling.relief("flyer", "muslin_relief", relief, .3048, chord)
    return materials.image("cotton", base, normal, metallic=0, roughness=entry["roughness"])


def covered(name, rows, cloth):
    """Loft rib outlines. Retain fractional chord UVs even on the curved tips."""
    rings = []
    uv = []
    for u, row in rows:
        rings.append([p for p, v in row])
        uv.extend((u, .006 + .988 * v) for p, v in row)
    obj = parts.loft(name, rings, material=cloth)
    mesh = obj.data
    layer = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        layer.data[loop.index].uv = uv[loop.vertex_index]
    return obj


def drop(x):
    # Shallow anhedral seen in Daniels' first-flight picture and the front view.
    return .223 * (abs(x) / 6.15) ** 1.58


def profile(f, bulge, chord):
    # Asymmetric parabola with high point forward, plus the wing's small incidence.
    peak = .375
    t = (f - peak) / (peak if f < peak else 1 - peak)
    return bulge * chord * (1 - t*t) - .124 * f


def planes(spec, d, cloth):
    chord, bulge = d["chord"], spec["camber"]["value"]
    left = (d["wingspan"] - spec["asymmetry"]["value"]) / 2
    right = d["wingspan"] - left
    fractions = (0, .008, .036, .097, .19, .29, .375, .48, .62, .76, .89, .982, 1)
    # Twenty bays to either side. Press the fabric slightly between adjacent ribs.
    for name, base in (("lower_wing", .491), ("upper_wing", .491 + d["gap"])):
        rows = []
        tip = (39.4, 39.72, 39.91)
        for j in (*[-i for i in reversed(tip + (40,))], *range(-39, 40), *tip, 40):
            x = (left if j < 0 else right) * j / 40
            t = 40 - abs(j)
            if t < 1:
                lead = .208 - .163 * sqrt(t)
                aft = .934 - .268 * sqrt(t)
            else:
                lead = (.208, .045, .007)[t] if t < 3 else 0
                aft = (.934, .666, .476, .334, .225, .143, .087, .047, .019, .004)[t] if t < 10 else 0
            local_chord = chord - lead - aft
            row = []
            for side in (1, -1):
                for f in fractions[::side]:
                    y = -.5 * chord + lead + f * local_chord - .009 * f**5 * (j % 2)
                    # Constant cross-section until the start of the elliptical tip.
                    v = y / chord + .5
                    z = base - drop(x) + profile(v, bulge, chord)
                    thick = .0035 + .019 * (1 - f) ** .7 + .006 * sin(pi * f)
                    if f == 0:
                        thick = .009
                    sag = (j % 2) * (.002 + .004 * sin(pi * f))
                    row.append(((x, y, z + side * (thick - sag * (1 - f))), v))
            rows.append((j / 2, row))
        covered(name, rows, cloth)
        # Little rib-tail lashings break up the scalloped trailing edge. The
        # long join tapes at the fixed centre section are visible in plan.
        f = Frame()
        for i in range(-19, 20):
            x = (left if i < 0 else right) * i / 20
            t = 40 - 2 * abs(i)
            y = .5 * chord - ((.476, .225, .087, .019)[t // 2 - 1] if t < 10 else 0)
            z = base - drop(x) + profile(y / chord + .5, bulge, chord)
            f.rod("ash", (x, y - .029, z + .006), (x, y + .018, z), .006, 6)
            f.rod("linen", (x, y - .014, z + .002), (x, y + .004, z), .009, 6)
        for x in (-left * .4, right * .4):
            pts = []
            for v in fractions:
                thick = .0035 + .019 * (1 - v) ** .7 + .006 * sin(pi * v) if v else .009
                pts.append((x, (v - .5) * chord, base - drop(x) + profile(v, bulge, chord) + thick))
            f.path("tape", pts, 0, section=[(.002, .014)] * len(pts))
        f.flush(name + "_seams")


def rigging(d, bulge):
    f = Frame()
    # Front and rear spars have different inboard post positions, clearing the pilot.
    def attach(x, y, upper):
        v = y / d["chord"] + .5
        return Vector((x, y, .491 - drop(x) + profile(v, bulge, d["chord"]) + upper * d["gap"]))

    for side in (-1, 1):
        for rear, y in enumerate((-.967, .244)):
            stations = [.728 if rear else 1.038, 2.414, 4.04, 5.815 + .1 * (side > 0)]
            for i, dist in enumerate(stations):
                x = side * dist
                a, b = attach(x, y, 0), attach(x, y, 1)
                # Tapered elliptical ash/spruce posts with black sockets and metal cuffs.
                rings = []
                for z, scale in ((0, .73), (.42, 1), (1, .72)):
                    p = a.lerp(b, z)
                    rings.append([p + Vector((.019 * cos(t) * scale, .032 * sin(t) * scale, 0))
                                  for t in (k * pi / 4 for k in range(8))])
                parts._loft(f.mesh("spruce"), rings)
                f.rod("binding", a.lerp(b, .034), a.lerp(b, .054), .024, 8)
                for p, q in ((a, b), (b, a)):
                    f.rod("iron", p, p.lerp(q, .034), .027, 8)
                    f.rod("steel", p.lerp(q, .031), p.lerp(q, .037), .028, 8)
                    pivot = p.lerp(q, .023)
                    f.rod("brass", pivot - Vector((.032, 0, 0)), pivot + Vector((.032, 0, 0)), .009, 6)
                if i:
                    # The aft outer bays are free to warp. Stays lead to their control
                    # horns rather than locking the rear spar with local X bracing.
                    if not rear or i == 1:
                        f.wire(a, last_b)
                        f.wire(b, last_a)
                if rear:
                    u = side * (dist if i else 1.038)
                    f.wire(a, attach(u, -.967, 1))
                    f.wire(b, attach(u, -.967, 0))
                    if i == 1:
                        for end in (0, 1):
                            p = attach(x, y, end)
                            q = p + Vector((0, 0, .095 * (1 - 2 * end)))
                            f.rod("iron", p, q, .013)
                            f.rod("brass", q - Vector((0, .013, 0)), q + Vector((0, .013, 0)), .032, 9)
                            f.wire(q, attach(side * (5.815 + .1 * (side > 0)), y, 1-end))
                            f.wire(q, attach(side * 4.04, y, 1-end))
                            f.wire(q, (-.29, .19, .638))
                last_a, last_b = a, b
    f.flush("interplane")


def gear(d):
    runners, f = Frame(), Frame()
    for s in (-1, 1):
        x = s * .718
        # Bent runners rise to support the forward elevator pivot. One continuous
        # sweep prevents a kink between the straight lower rail and the uprights.
        yz = [(.967, .039), (-2.89, .039), (-2.954, .05), (-3.027, .086),
              (-3.083, .145), (-3.123, .23), (-3.131, .31), (-3.131, 1.074)]
        runners.path("ash", [(x, y, z) for y, z in yz], 0,
                     section=[(.039, .027)] * 2 + [(.033, .024)] * 4 + [(.024, .018)] * 2)
        f.box("steel", (x, -.967, .03), (.061, 3.843, .044))
        for y, top in ((-.96, .491), (-.37, .556), (.244, .51)):
            f.brace("spruce", (x, y, .038), (x, y, top), .043, .048)
            f.box("iron", (x, y, .075), (.061, .078, .041))
        for y0, y1 in ((-.78, -.37), (.212, -.37), (.73, .244)):
            f.brace("ash", (x, y0, .052), (x, y1, .489), .031, .036)
        f.brace("spruce", (x, -3.046, .105), (x, -.956, .491 + d["gap"]), .041, .047)
        f.brace("spruce", (x, -3.131, 1.07), (x, -.971, .491), .04, .043)
        f.rod("iron", (x, -3.13, .109), (x, -2.922, .109), .032)
        f.wire((x, -3.04, .108), (x, -.963, .491))
        f.wire((x, -3.04, .108), (s * 4.04, -.965, .39))
        f.wire((x, -3.13, 1.07), (-x, -.96, .491))
    for y, z in ((-2.295, .047), (-.958, .049), (.24, .049)):
        f.rod("ash", (-.73, y, z), (.73, y, z), .018)
    runners.flush("runners")
    f.flush("undercarriage")


def elevator(d, cloth):
    f = Frame()
    root = d["canard_chord"]
    rear = -3.48 + root
    for name, z in (("top_elevator", 1.381), ("bottom_elevator", .762)):
        rows = []
        for i in range(-12, 13):
            x = d["canard_span"] * i / 24
            t = max(0, (abs(i) - 6) / 6)
            lead = -3.48 + .335 * t**2.35
            chord = root - (root - .025) * t**2.35
            row = []
            for s in (1, -1):
                for v in (0, .06, .26, .5, .8, .98, 1)[::s]:
                    row.append(((x, lead + chord * v, z + .032 * sin(pi * v) + s * .011), v))
            rows.append((i / 2, row))
        covered(name, rows, cloth)
        for i in (-1, 1):
            x = i * .716
            f.rod("spruce", (x, -3.131, 1.07), (x, -3.131, z + .028), .017)
            f.rod("ash", (x, -3.31, 1.07), (x, -3.465, z), .012)
            f.rod("ash", (x, rear, 1.07), (x, rear - .02, z), .012)
    for x in (-.716, .716):
        f.rod("ash", (x, -3.315, 1.07), (x, rear, 1.07), .014)
        f.rod("iron", (x - .045, -3.131, 1.07), (x + .045, -3.131, 1.07), .04)
    f.rod("ash", (-.755, -3.131, 1.07), (.755, -3.131, 1.07), .022)
    f.flush("pitch_frame")


def tail(d):
    f = Frame()
    end = d["length"] - 3.48
    chord = d["rudder_chord"]
    for s in (-1, 1):
        x = s * .224
        f.box("linen", (x, end - chord / 2, 1.19), (.033, chord, 2.034))
        for z in (.173, 1.19, 2.207):
            f.box("tape", (x, end - chord / 2, z), (.038, chord, .024))
        for y in (end - chord + .007, end - .007):
            f.box("tape", (x, y, 1.19), (.037, .014, 2.037))
        for z in (.145, 2.239):
            f.rod("spruce", (0, 2.68, z), (x, 2.68, z), .023)
            f.rod("iron", (x, 2.68, z - .047), (x, 2.68, z + .047), .022)
            # In plan the upper fork starts inboard of the runners. This keeps
            # the propeller discs entirely clear of the tail structure.
            a = (s * .716, .88, .052) if z < 1 else (s * .428, .914, 2.261)
            f.rod("ash", a, (0, 2.68, z), .018)
            f.rod("iron", a, Vector(a).lerp(Vector((0, 2.68, z)), .043), .022)
            f.wire((s * .36, .244, .51 if z < 1 else 2.392), (0, 2.68, z))
        f.wire((s * .224, 2.512, 1.19), (-.26, .25, .655))
    f.flush("yaw")


def propeller(d, s, name):
    # Original A19830381000 shows a silver varnish over laminated spruce,
    # changing to a dull linen wrap at the tip. Radius fraction, half chord,
    # half thickness and twist are estimates. The last 2% rounds both corners.
    stations = [
        (0, .059, .047, 0), (.061, .056, .045, 8), (.14, .046, .036, 28),
        (.22, .043, .029, 42), (.33, .048, .023, 37), (.51, .063, .017, 29),
        (.69, .08, .013, 22), (.81, .087, .011, 19), (.93, .09, .009, 17),
        (.98, .089, .008, 16), (.995, .082, .007, 16), (1, .067, .006, 16)
    ]
    bm = bmesh.new()
    rings = []
    radius = d["prop_diameter"] / 2
    for j in range(1 - len(stations), len(stations)):
        u, width, thick, twist = stations[abs(j)]
        hand = -1 if j < 0 else 1
        a = radians(-s * twist)
        ring = []
        for k in range(12):
            x = width * cos(k * pi / 6)
            y = thick * sin(k * pi / 6) * (1 + .24 * hand * s * x / width)
            ring.append((x * cos(a) - y * sin(a), x * sin(a) + y * cos(a), hand * u * radius))
        rings.append(ring)
    parts._loft(bm, rings)
    for face in bm.faces:
        face.smooth = len(face.verts) == 4
        if abs(face.calc_center_median().z) > .81 * radius:
            face.material_index = 1
    # Keep everything that turns together as one multi-material mesh. The local
    # origin lies on the shaft and the local axes remain aligned to world axes.
    for y, sign in ((.046, 1), (-.046, -1)):
        first = len(bm.faces)
        parts._cyl(bm, .065, .009, 16, parts.frame((0, y, 0), (0, sign, 0)))
        parts._cyl(bm, .028, .031, 6, parts.frame((0, y, 0), (0, sign, 0)))
        for i in range(6):
            angle = i * pi / 3
            p = (.048 * cos(angle), y, .048 * sin(angle))
            parts._cyl(bm, .008, .018, 6, parts.frame(p, (0, sign, 0)))
        for face in list(bm.faces)[first:]:
            face.material_index = 2 if len(face.verts) == 4 else 3
    pos = (s * d["shaft_spacing"] / 2, 1.18, d["height"] - radius)
    parts._object(name, bm, ["varnish", "blade", "iron", "steel"], Matrix.Translation(pos))


def transmission(d):
    f = Frame()
    z = d["height"] - d["prop_diameter"] / 2
    for s in (-1, 1):
        x = s * d["shaft_spacing"] / 2
        # Twin V frames hold the rearward shaft against the spars. The outboard
        # bearing is stayed against fore-aft movement at both spar intersections.
        f.rod("steel", (x, -.112, z), (x, 1.264, z), .022, 12)
        for y in (0, 1.07):
            f.rod("iron", (x, y - .048, z), (x, y + .065, z), .044, 12)
            f.rod("brass", (x, y + .044, z), (x, y + .069, z), .046, 12)
            for upper in (0, 1):
                a = (x, y, z)
                b = (x, .24, .483 + d["gap"] * upper)
                f.rod("ash", a, b, .02, 8)
                f.wire(a, (s * .728, .244, .50 + d["gap"] * upper))
                f.wire(a, (s * 2.414, .244, .44 + d["gap"] * upper))
        # The left chain is crossed. Offset the two runs as they pass each
        # other. The long dark tubes protect and guide the moving chain.
        y = -.078 if s < 0 else -.027
        axle = Vector((x, y, z))
        crank = Vector((.57, y, .818))
        normal = (axle - crank).normalized().cross(Vector((0, 1, 0)))
        for hub, r in ((axle, .103), (crank, .035)):
            f.rod("iron", hub - Vector((0, .01, 0)), hub + Vector((0, .01, 0)), r, 20)
            f.rod("steel", hub - Vector((0, .013, 0)), hub + Vector((0, .013, 0)), r * .77, 16)
            if hub == axle:
                for i in range(6):
                    a = i * pi / 3
                    p = hub + Vector((.053 * cos(a), 0, .053 * sin(a)))
                    f.rod("iron", p - Vector((0, .014, 0)), p + Vector((0, .014, 0)), .014)
        for i in (-1, 1):
            a, b = crank + normal * (.035 * i * s), axle + normal * (.103 * i)
            mid = a.lerp(b, .26)
            if s < 0:
                mid.y += .025 * i
            f.path("iron", [a, mid, b], .009, 6)
            lo, hi = mid.lerp(b, .08), mid.lerp(b, .91)
            f.rod("steel", lo, hi, .016, 8)
            for t in (.02, .5, .94):
                f.rod("iron", lo.lerp(hi, t), lo.lerp(hi, t + .041), .018)
    f.flush("drive")


def motor():
    f = Frame()
    # Four combustion chambers are in line fore-aft, on the inboard side of
    # the alloy case. Replicate the external valve springs and pushrod fittings.
    for x in (.223, .633):
        f.box("ash", (x, -.449, .595), (.061, .816, .055))
        for y in (-.712, -.215):
            f.brace("cast", (x, y, .608), (x + (.07 if x < .4 else -.052), y, .799), .042, .044)
            f.box("iron", (x, y, .628), (.084, .066, .022))
    f.box("cast", (.436, -.461, .809), (.285, .534, .204))
    f.rod("cast", (.57, -.744, .818), (.57, -.179, .818), .102, 16)
    f.box("iron", (.405, -.452, .916), (.311, .542, .023))
    f.box("steel", (.388, -.452, .939), (.253, .526, .034))
    f.box("iron", (.22, -.451, .922), (.132, .548, .037))
    f.rod("cast", (.345, -.421, .948), (.345, -.421, 1.026), .032, 12)
    f.rod("iron", (.345, -.421, 1.024), (.345, -.421, 1.027), .026, 12)
    for i in range(4):
        y = -.652 + .132 * i
        f.rod("cast", (.206, y, .82), (.331, y, .82), .061, 12)
        f.rod("iron", (.206, y, .723), (.206, y, .919), .055, 12)
        f.rod("brass", (.206, y, .837), (.206, y, .858), .057, 12)
        f.rod("steel", (.206, y, .666), (.206, y, .977), .011, 8)
        f.rod("brass", (.206, y, .971), (.206, y, .985), .016, 6)
        for lo, hi in ((.673, .729), (.941, .976)):
            pts = []
            for j in range(29):
                a = j * pi / 4
                pts.append((.206 + .017 * cos(a), y + .017 * sin(a), lo + (hi - lo) * j / 28))
            f.path("steel", pts, .0037, 4)
        for z in (.74, .85, .888):
            f.rod("steel", (.206, y, z), (.206, y, z + .006), .056, 12)
        f.rod("brass", (.137, y, .781), (.166, y, .781), .019, 6)
        f.rod("cast", (.129, y, .781), (.206, y, .781), .012, 8)
        f.path("iron", [(.129, y, .781), (.109, y, .737), (.114, y, .66),
                        (.267, -.12, .677 + .008 * i)], .0045, 5)
        for x in (.275, .509):
            f.rod("brass", (x, y, .954), (x, y, .966), .011, 6)
    # Magneto, external timing chain, sprockets and flywheel.
    f.box("iron", (.304, -.122, .661), (.119, .144, .09))
    f.rod("steel", (.304, -.179, .709), (.304, -.065, .709), .057, 10)
    f.rod("steel", (.57, -.77, .818), (.57, .02, .818), .021, 10)
    for x, r in ((.295, .048), (.57, .031)):
        f.rod("steel", (x, -.761, .818), (x, -.736, .818), r, 16)
        f.rod("brass", (x, -.78, .818), (x, -.751, .818), .016, 6)
    for s in (-1, 1):
        f.rod("iron", (.295, -.75, .818 + .048 * s), (.57, -.75, .818 + .031 * s), .006)
    for r, width, mat in ((.176, .046, "steel"), (.155, .048, "iron"), (.063, .065, "cast")):
        f.rod(mat, (.57, -.145 - width / 2, .818), (.57, -.145 + width / 2, .818), r, 24)
    # Narrow radiator beside centre post, with two headers, cooling tubes, hot
    # and return hoses. Gravity-fed fuel tank on the pilot's left.
    f.rod("spruce", (0, -.96, .484), (0, -.96, 2.38), .019)
    f.box("iron", (.015, -.872, 1.343), (.15, .054, 1.385))
    for i in range(10):
        x = -.05 + i * .0145
        f.rod("steel", (x, -.902, .68), (x, -.902, 2.023), .0065, 5)
    for z in (.667, 2.025):
        f.box("iron", (.015, -.871, z), (.165, .079, .066))
        f.box("brass", (.015, -.871, z), (.167, .081, .009))
        f.brace("iron", (0, -.957, z), (0, -.871, z), .031, .041)
    for j, y in enumerate((-.711, -.21)):
        line = [(.034 + j * .044, -.852, 1.18 + j * .036), (.10, -.802, 1.182 + j * .036),
                (.22, y - .062, 1.088), (.239, y, 1.039), (.239, y, .925)]
        f.path("hose", parts._round_corners([Vector(p) for p in line], .044, 4), .015, 10)
        f.rod("brass", (.239, y, .93), (.239, y, .956), .023, 6)
        f.rod("steel", (.239, y, .96), (.239, y, .974), .017, 10)
    f.path("hose", [(.031, -.858, .703), (.202, -.811, .66),
                    (.348, -.775, .684), (.387, -.696, .758)], .019)
    f.rod("iron", (-1.038, -.912, 1.932), (-1.038, -.912, 2.29), .047, 12)
    for z in (1.956, 2.24):
        f.rod("steel", (-1.038, -.912, z), (-1.038, -.912, z + .022), .054, 10)
        f.box("iron", (-1.038, -.94, z), (.033, .092, .019))
    f.rod("brass", (-1.038, -.912, 2.285), (-1.038, -.912, 2.321), .022, 8)
    f.path("brass", [(-1.038, -.912, 1.951), (-1.036, -.917, .585),
                     (-.991, -.911, .544), (.094, -.909, .544), (.326, -.775, .594),
                     (.379, -.735, .93)], .006)
    f.flush("wright_four")


def controls():
    f = Frame()
    # Hip cradle runs sideways on rails to warp the outer wings. The wooden
    # foot support and the left-hand pitch lever are separate from this slide.
    for y in (-.343, -.203):
        f.box("steel", (-.37, y, .59), (.758, .028, .026))
        for x in (-.702, -.07):
            f.box("ash", (x, y, .57), (.086, .054, .046))
            f.rod("iron", (x, y, .598), (x, y, .61), .011, 6)
        f.box("spruce", (-.39, y, .613), (.474, .041, .027))
    for x, sign in ((-.61, -1), (-.168, 1)):
        f.box("ash", (x, -.274, .637), (.031, .214, .032))
        f.brace("spruce", (x, -.28, .621), (x + sign * .04, -.28, .802), .037, .12)
        f.box("leather", (x + sign * .002, -.28, .737), (.031, .131, .116))
        f.brace("iron", (x + sign * .018, -.28, .748), (x + sign * .102, -.28, .589), .017, .018)
    # The yaw cable and the wing-warping stays return to the same rocker.
    f.rod("steel", (-.29, -.204, .616), (-.29, .19, .638), .009)
    f.rod("iron", (-.29, .19, .51), (-.29, .19, .642), .011)
    f.rod("brass", (-.313, .19, .638), (-.254, .19, .638), .021, 10)
    f.rod("steel", (-.26, .19, .638), (-.26, .25, .655), .008)
    f.box("ash", (-.405, .616, .458), (.391, .237, .052))
    for x in (-.59, -.218):
        f.rod("steel", (x, -.28, .633), (x, .248, .595), .006)
        f.rod("iron", (x, .24, .52), (x, .24, .606), .011)
    for x in (-.586, -.225):
        f.box("spruce", (x, .621, .48), (.032, .255, .055))
    for y in (.535, .621, .704):
        f.box("ash", (-.405, y, .511), (.399, .031, .025))
    f.box("spruce", (-.326, -1.133, .485), (1.493, .043, .047))
    for x in (-.721, .197):
        f.brace("ash", (x, -1.133, .485), (x, -.91, .542), .046, .043)
    f.rod("ash", (-.627, -1.134, .474), (-.627, -1.188, .785), .018, 9)
    f.rod("leather", (-.627, -1.173, .695), (-.627, -1.195, .801), .023, 9)
    f.rod("ash", (.03, -1.133, .485), (.088, -1.133, .485), .094, 18)
    for sign in (-1, 1):
        f.wire((.058, -1.133, .485 + sign * .09), (.058, -3.131, 1.07 + sign * .08))
    f.rod("ash", (.033, -3.131, 1.07), (.083, -3.131, 1.07), .083, 16)
    # Pilot's instrument bar, two dial faces and the vane anemometer above.
    f.box("ash", (-.091, -.95, .831), (.185, .044, .049))
    f.rod("steel", (-.146, -.951, .685), (-.146, -.951, 1.032), .012)
    for z in (.749, .847):
        f.rod("steel", (-.146, -.979, z), (-.146, -.911, z), .047, 20)
        f.rod("linen", (-.146, -.914, z), (-.146, -.906, z), .04, 20)
        f.rod("iron", (-.146, -.906, z), (-.167, -.906, z + .023), .0028, 5)
        for j in range(12):
            a = j * pi / 6
            p = (-.146 + .034 * cos(a), -.905, z + .034 * sin(a))
            f.box("iron", p, (.003, .003, .004))
    f.path("cast", [(-.146 + .074 * cos(i * pi / 12), -.943, 1.002 + .074 * sin(i * pi / 12))
                    for i in range(25)], .007)
    for i in range(8):
        a = i * pi / 4
        f.rod("brass", (-.146, -.943, 1.002), (-.146 + .071 * cos(a), -.943, 1.002 + .071 * sin(a)), .004)
    f.flush("pilot")


def build(spec):
    d = {k: v["value"] for k, v in spec["dimensions"].items()}
    cloth = muslin(spec, d["chord"])
    with parts.assembly("wings", core=True):
        planes(spec, d, cloth)
    with parts.assembly("rigging"):
        rigging(d, spec["camber"]["value"])
    with parts.assembly("skids"):
        gear(d)
    with parts.assembly("elevator"):
        elevator(d, cloth)
    with parts.assembly("rudders"):
        tail(d)
    with parts.assembly("engine"):
        motor()
    with parts.assembly("transmission"):
        transmission(d)
    with parts.assembly("controls"):
        controls()
    for s, name in ((-1, "propeller_left"), (1, "propeller_right")):
        with parts.assembly(name):
            propeller(d, s, name)
    timber(spec)
