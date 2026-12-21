"""Apollo 15 LRV-1. +Y forward, -X driver's left, Z up, in metres.

The kit's dimensioned drawings set the scale. Other coordinates below are
estimates from the corresponding views identified in specs/lrv.json.
"""
import math
import os

import bmesh
import numpy as np
from mathutils import Matrix, Vector

from lib import materials, parts, textures, tiling


class Hardware:
    """Batch small fittings in assembly coordinates, with a mesh per finish."""

    def __init__(self):
        self.meshes = {}

    def mesh(self, mat):
        if mat not in self.meshes:
            self.meshes[mat] = bmesh.new()
        return self.meshes[mat]

    def box(self, mat, pos, size, bevel=0):
        bm = self.mesh(mat)
        start = len(bm.edges)
        parts._box(bm, size, Matrix.Translation(pos))
        if bevel:
            bm.edges.ensure_lookup_table()
            bmesh.ops.bevel(bm, geom=bm.edges[start:], offset=bevel, segments=1, affect="EDGES")

    def rod(self, mat, a, b, r, n=8):
        length = Vector(b) - Vector(a)
        parts._cyl(self.mesh(mat), r, length.length, n, parts.frame(a, length))

    def tube(self, mat, path, r, n=6):
        parts._tube(self.mesh(mat), list(map(Vector, path)), r, n)

    def strap(self, mat, path, w, t, normal):
        parts._tube(self.mesh(mat), list(map(Vector, path)), 0, 4,
                    [(w / 2, t / 2)] * len(path), Vector(normal))

    def emit(self, name, transform=None, parent=None):
        for mat, bm in self.meshes.items():
            parts._object(f"{name}_{mat}", bm, mat, transform or Matrix(), parent)


def surface_material(name, color, strands, metallic, roughness):
    # Two crossing wires per cell, with a highlight following each strand.
    # Keep average alpha above the glTF mask cutoff when the map mips out.
    x, y = np.meshgrid(*[(np.arange(128) + .5) / 128] * 2)
    gap = np.minimum(*(np.abs((x + j * y) % 1 - .5) for j in (-1, 1)))
    rgb = np.array(materials.definition(color)[0]) * (1.12 - 2.5 * gap[..., None])
    out = os.path.join(tiling.HARNESS, "out", "lrv", "textures")
    os.makedirs(out, exist_ok=True)
    img = textures._save(name, np.maximum(rgb, 0), out, "sRGB", alpha=(gap < strands))
    img["tiling"] = True
    return materials.image(name, img, metallic=metallic, roughness=roughness, cutout=True)


def blanket(name, pos, size, foil, parent=None):
    obj = parts.box(name, size, pos, material=foil, parent=parent)
    # Roll blanket edges. Shallow uneven folds along the LCRU's visible
    # face catch grazing light even when the normal map is minified.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(.009, min(size)/5), segments=2, affect="EDGES")
    if name == "lcru_flap":
        bm.normal_update()
        front = max(bm.faces, key=lambda f: f.calc_area() * f.normal.y)
        bmesh.ops.subdivide_edges(bm, edges=list(front.edges), cuts=15, use_grid_fill=True)
        for v in bm.verts:
            x, y, z = v.co
            if y > size[1] / 2 - .0001:
                falloff = math.cos(math.pi*x/size[0]) * math.cos(math.pi*z/size[2])
                v.co.y += falloff * (.008*math.sin(56*x + 35*z) + .007*math.cos(31*x - 66*z))
    bm.to_mesh(obj.data)
    bm.free()
    tiling.box_uv(obj, .32)
    return obj


def wheel(d, wire, side, pos, key):
    # Kit p.84 section and lunar side view. The rounded mesh shell wraps
    # around a radial stop. The hub is a spun dish, not an open spoke wheel.
    R, w = d["wheel_diameter"] / 2, d["wheel_width"] / 2
    axis = (side, 0, 0)
    rim = [(r, x) for r, x in ((R, 0), (.406, .029), (.392, .062), (.366, .092),
                               (.337, .109), (.306, w), (.268, .108), (.221, .076))]
    profile = [(r, -x) for r, x in reversed(rim[1:])] + rim
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    count = 48
    rings = parts._lathe(bm, profile, count)
    index = {v: (k, j) for j, row in enumerate(rings) for k, v in enumerate(row)}
    for face in bm.faces:
        seam = any(index[v][0] == 0 for v in face.verts)
        for loop in face.loops:
            i, j = index[loop.vert]
            if seam and i == count - 1:
                i = -1
            loop[uv].uv = (3 * i, 2 * j)
    parts._object("tire_" + key, bm, wire, parts.frame(pos, axis), smooth=True)

    bump = d["stop_diameter"] / 2
    parts.lathe("stop_" + key, [(.221, -.047), (.282, -.072), (bump, -.057), (bump, .057),
                                (.282, .072), (.221, .047)], pos, axis, 32, material="shadow")
    parts.lathe("rim_" + key, [(0, -.082), (.159, -.082), (.222, -.09), (.224, .086),
                               (.217, .09), (.202, .09), (.193, .082), (.19, .024),
                               (.172, .002), (.119, -.008), (.052, .018), (0, .018)],
                pos, axis, 36, material="alloy")
    parts.lathe("drive_" + key, [(0, .006), (.059, .006), (.059, .031), (.042, .034),
                                 (.042, .073), (.036, .079), (0, .079)], pos, axis, 20,
                material="porcelain", smooth=False)
    hub = Hardware()
    for sign in (-1, 1):
        def stripe(x, r):
            return (side * x, sign * r * .69, sign * r * .724)
        hub.strap("shadow", [stripe(x, r) for r, x in ((.054, .022), (.119, -.004),
                                                        (.172, .007), (.19, .027), (.191, .083))],
                  .027, .002, (1, 0, 0))
        hub.box("porcelain", stripe(.085, .192), (.024, .042, .032))
    for i in range(24):
        t = i * math.tau / 24
        y, z = math.sin(t), math.cos(t)
        hub.rod("steel", (side * .088, y * .21, z * .21), (side * .094, y * .21, z * .21), .0045, 4)
        if i % 3 == 0:
            hub.rod("steel", (side * .029, y * .05, z * .05), (side * .038, y * .05, z * .05), .006, 5)
    hub.emit("flange_" + key, Matrix.Translation(pos))

    # Curved paired titanium strips, each tied to the tire at three points
    # in the drawing. A strip spans the crown, shoulder and outer sidewall.
    bm = bmesh.new()
    for i in range(36):
        for s in (-1, 1):
            last = None
            for r, x in rim[:6]:
                row = []
                for delta in (-.012, .012):
                    t = math.tau * i / 36 + (delta - .83 * x) / R
                    row.append(bm.verts.new((s * x, (r + .002) * math.sin(t), (r + .002) * math.cos(t))))
                if last:
                    face = bm.faces.new([last[0], row[0], row[1], last[1]])
                    if s < 0:
                        face.normal_flip()
                last = row
    parts._object("chevrons_" + key, bm, "titanium", Matrix.Translation(pos), smooth=True)


def fender(pos, key, front):
    # Sliding fiberglass extensions and rolled beads follow the envelope in
    # the side elevation. The end with greater coverage always trails aft.
    bm = bmesh.new()
    trim = Hardware()

    def arch(x, angle, radius):
        return x, radius * math.sin(angle), radius * math.cos(angle)

    for start, end, r in ((-1.91, -.42, .439), (-.45, 1.28 if front else 1.52, .447)):
        samples = np.linspace(start, end, round(11 * (end - start)))
        prior = None
        for t in samples:
            row = [bm.verts.new(arch(x, t, r - dip)) for x, dip in
                   ((-.14, .024), (-.133, .006), (-.116, 0), (.116, 0), (.133, .006), (.14, .024))]
            if prior:
                for i in range(len(row) - 1):
                    bm.faces.new((prior[i], prior[i+1], row[i+1], row[i]))
            prior = row
        for x in (-.139, .139):
            trim.strap("red_trim", [arch(x, t, r - .018) for t in samples], .018, .007, (1, 0, 0))
        for t in (start, end):
            trim.tube("red_trim", [arch(x, t, r - dip) for x, dip in
                                   ((-.133, .014), (-.121, 0), (.121, 0), (.133, .014))], .008)
    parts._object("guard_" + key, bm, "fiberglass", Matrix.Translation(pos), smooth=True)
    for x in (-.136, .136):
        trim.strap("steel", [arch(x, t, .437) for t in np.linspace(-.54, .59, 9)],
                   .012, .007, (1, 0, 0))
    trim.emit("guides_" + key, Matrix.Translation(pos))


def suspension(side, pos, key):
    # Upper and lower wishbones, steering tie rod, damper and electric drive.
    h = Hardware()
    def p(dist, y, z):
        return (-side * dist, y, z)
    for z in (-.041, .064):
        for s in (-1, 1):
            h.rod("alloy", p(.468, s*.233, z+.087), p(.195, s*.034, z), .017)
            h.box("steel", p(.47, s*.233, z+.087), (.053, .067, .049))
    h.rod("alloy", p(.024, 0, 0), p(.209, 0, 0), .085, 16)
    h.rod("steel", p(.182, 0, 0), p(.218, 0, 0), .091, 16)
    h.rod("porcelain", p(.217, 0, 0), p(.274, 0, 0), .073, 12)
    h.rod("steel", p(.204, 0, -.084), p(.204, 0, .089), .04)
    h.rod("steel", p(.224, -.04, -.035), p(.476, -.134, .213), .013)
    h.rod("porcelain", p(.32, -.075, .06), p(.476, -.134, .213), .025)
    h.rod("steel", p(.198, 0, -.043), p(.194, .136, -.035), .014)
    h.rod("alloy", p(.194, .136, -.035), p(.547, .215, .077), .009)
    h.tube("shadow", [p(.255, 0, .044), p(.328, .049, .075), p(.37, .079, .151), p(.46, .096, .136)], .008)
    for s in (-1, 1):
        h.rod("alloy", p(.187, s*.031, .081), p(.134, s*.18, .372), .012)
    h.emit("wishbones_" + key, Matrix.Translation(pos))


def axle_height(d):
    # Roll the wheel until the two corners of one raised tread touch z=0.
    r = d["wheel_diameter"] / 2
    return (r + .002) * math.cos(.012 / r)


def running_gear(d, wire):
    # Link identical forward and aft wheel meshes. Their fenders differ.
    for side, letter, label in ((-1, "l", "Left"), (1, "r", "Right")):
        for longitudinal, end, where in ((1, "f", "front"), (-1, "r", "rear")):
            key = letter + end
            pos = Vector((side*d["track"]/2, longitudinal*d["wheelbase"]/2, axle_height(d)))
            with parts.assembly(f"{label} {where} drive and suspension"):
                if longitudinal == 1:
                    before = set(parts.collection().objects)
                    wheel(d, wire, side, pos, key)
                    suspension(side, pos, key)
                    forward = [o for o in parts.collection().objects if o not in before]
                else:
                    for src in forward:
                        replica = src.copy()
                        replica.name = src.name.replace("_" + letter + "f", "_" + key)
                        replica.location.y -= d["wheelbase"]
                        parts.collection().objects.link(replica)
                        parts._tag(replica)
                fender(pos, key, longitudinal == 1)


def chassis(d):
    z0 = d["clearance"]
    parts.box("floor", (1.332, 1.316, .032), (0, 0, z0 + .016), material="steel")
    h = Hardware()
    for y in (-.633, -.104, .631):
        h.box("alloy", (0, y, .478), (1.344, .049, .065))
    for s in (-1, 1):
        x = s * .66
        h.box("alloy", (x, 0, z0+.037), (.052, 1.36, .074))
        for i in range(11):
            h.box("porcelain" if i % 3 else "shadow", (s*.687, -.591 + i*.117, .471), (.004, .056, .06))
        # Toehold and outboard handhold.
        h.rod("alloy", (x, .546, .478), (s*.802, .546, .478), .015)
        h.tube("alloy", [(x, -.33, .48), (x, -.33, .581), (x, -.31, .604),
                         (x, -.199, .604), (x, -.176, .58), (x, -.176, .484)], .014)
        h.box("porcelain", (s*.372, .257, .475), (.49, .684, .018))
        for j in range(13):
            h.box("steel", (s*.372, -.04 + j*.048, .489), (.454, .012, .009))
        h.strap("alloy", [(s*.372, .439, .488), (s*.372, .529, .526), (s*.372, .603, .531)],
                .39, .012, (0, 0, 1))
        h.box("alloy", (s*.127, .023, .484), (.029, 1.272, .061))
        for sign in (-1, 1):
            # Front and rear hinge knuckles and narrower end frames.
            y = sign * .684
            h.rod("steel", (s*.348, y, .481), (s*.495, y, .481), .042, 10)
            h.rod("porcelain", (s*.403, y, .481), (s*.447, y, .481), .046, 10)
            h.box("alloy", (s*.452, sign*1.055, .48), (.046, .743, .086))
            h.box("steel", (s*.452, sign*1.01, .548), (.049, .591, .05))
            h.rod("alloy", (s*.452, sign*.739, .494), (0, sign*1.126, .494), .017)
    for sign in (-1, 1):
        for y in (.747, 1.05, 1.392):
            h.box("alloy", (0, sign*y, .481), (.907, .049, .075))
        h.box("steel", (0, sign*1.18, .512), (.185, .375, .133))
        h.rod("alloy", (-.37, sign*1.35, .5), (.37, sign*1.35, .5), .028)
    h.emit("chassis")


def seats(d):
    top = d["seat_top"] - .013
    for s, side in ((-1, "Commander"), (1, "Lunar module pilot")):
        with parts.assembly(side + " seat"):
            h = Hardware()
            # Aluminum tube spine and flexible webbing. Bow each strip
            # separately across the seat. Upright straps go behind the dark belts.
            back = -.556
            def y(z):
                return back - .197 * (z - .675)

            h.tube("alloy", [(-.24, -.095, .668), (-.24, back, .67),
                             (-.24, y(top), top-.035), (-.209, y(top), top),
                             (.209, y(top), top), (.24, y(top), top-.035),
                             (.24, back, .67), (.24, -.095, .668)], .013, 8)
            h.rod("alloy", (-.24, -.095, .667), (.24, -.095, .667), .014)
            h.rod("alloy", (-.24, back, .712), (.24, back, .712), .013)
            for x in (-.198, -.103, 0, .103, .198):
                bow = .034 * (1 - (x/.246)**2)
                h.strap("webbing", [(x, y(z) - f*bow, z) for z, f in
                                    ((.71, 0), (.845, .73), (.946, 1), (1.06, .73), (top, 0))],
                        .071, .004, (0, -1, 0))
            for z in (.832, .951, 1.065):
                h.strap("belt", [(x, y(z) - .029*(1 - (x/.246)**2) + .006, z)
                                 for x in (-.245, -.128, 0, .128, .245)], .049, .005, (0, 1, 0))
                h.strap("belt", [(x, y(z) - .029*(1 - (x/.246)**2) - .012, z)
                                 for x in (-.245, -.128, 0, .128, .245)], .044, .004, (0, 1, 0))
                for x in (-.231, .231):
                    h.box("alloy", (x, y(z), z), (.029, .035, .052), bevel=.004)
            for sign in (-1, 1):
                x = sign * .23
                h.tube("alloy", [(x, -.533, .712), (x, -.552, .517), (x, -.532, .491),
                                 (x, -.146, .491), (x, -.127, .513), (x, -.127, .671)], .011)
                h.rod("alloy", (x, -.343, .511), (x, -.592, .743), .012)
                h.rod("steel", (x - .019, back, .678), (x + .019, back, .678), .038, 10)
                h.box("steel", (x, -.167, .65), (.065, .043, .042))
            # Under-seat pouch with bound seams and flap.
            h.box("webbing", (0, -.321, .565), (.415, .383, .134), bevel=.021)
            h.box("porcelain", (0, -.321, .619), (.427, .397, .045), bevel=.013)
            for x in (-.151, .151):
                h.box("belt", (x, -.126, .585), (.039, .019, .109))
                h.box("alloy", (x, -.114, .59), (.044, .008, .032))
            for i in range(8):
                h.strap("seat_canvas", [(-.24, -.128-.054*i, .682), (0, -.128-.054*i, .67),
                                    (.24, -.128-.054*i, .682)], .052, .006, (0, 0, 1))
            h.strap("belt", [(s*x, y0, z) for x, y0, z in
                             ((-.242, -.45, .652), (-.225, -.44, .699), (-.09, -.397, .692),
                              (.046, -.354, .682), (.142, -.33, .706), (.24, -.322, .638),
                              (.295, -.296, .596))], .038, .005, (0, -1, 0))
            h.box("alloy", (s*.14, -.331, .703), (.059, .062, .012))
            h.box("red_trim", (s*.141, -.331, .711), (.027, .041, .008))
            h.emit("seat_" + ("left" if s < 0 else "right"), Matrix.Translation((s*.369, 0, 0)))


def panel_paint():
    # Original instrument artwork following the 10 x 12 inch console
    # elevation on p.87. Rasterize scale marks in millimetres.
    u, v = np.meshgrid(np.arange(508)/2-127, np.arange(610)/2-152.5)
    img = np.full((*u.shape, 3), materials.definition("shadow")[0])
    ink = materials.definition("porcelain")[0]
    cream = materials.definition("webbing")[0]
    img[(abs(u) > 124) | (abs(v) > 149)] = cream
    for y in (-54, 29):
        img[abs(v-y) < .6] = ink
    for x in (-60, -13, 78):
        img[(v < -54) & (abs(u-x) < .6)] = cream
    img[(v < 29) & (abs(u+60) < .6)] = cream
    for x in (-41, -11, 51, 81):
        img[(abs(u-x) < 13) & (abs(v+17) < 27)] = cream
        img[(abs(u-x) < 3) & (abs(v+17) < 24)] = 0
        img[(abs(u-x-8) < 3) & (abs(v+17) < 24) & (v % 4 < 1.4)] = 0
        img[(abs(u-x) < 5) & (abs(v+17 - x % 13) < 1.5)] = materials.definition("red_trim")[0]
    for x, y, r in ((-68, 78, 44), (12, 99, 14), (64, 106, 17)):
        radius = np.hypot(u-x, v-y)
        angle = np.arctan2(u-x, v-y)
        img[np.abs(radius-r) < 1.1] = cream
        img[(radius > .76*r) & (radius < .95*r) & (np.cos(36*angle) > .84)] = ink
        img[(radius > .65*r) & (radius < .95*r) & (np.cos(12*angle) > .9)] = ink
        img[(radius < r*.72) & (abs(angle + (x % 5 - 2) * .41) * radius < 1.1)] = ink
    # Three odometer drums. Show zeroed instruments at the start of an EVA.
    for x, y in ((-68, 86), (-82, 65), (-54, 65)):
        img[(abs(u-x) < 9) & (abs(v-y) < 4.5)] = cream
        for dx in (-5, 0, 5):
            img[(abs(u-x-dx) < 2) & (abs(v-y) < 3.5)] = 0
            img[(abs(u-x-dx) < 1) & (abs(v-y) < 2.5)] = cream
    # 3 x 5 stroke capitals keep console lettering legible without an
    # operating system font or external bitmap.
    glyphs = dict(zip("ABCDEFGHILMNOPRSTUVWY ",
                      ["25755", "65656", "74447", "65556", "74647", "74644", "74557", "55755",
                       "72227", "44447", "57755", "57775", "75557", "75744", "75765", "74717",
                       "72222", "55557", "55552", "55775", "55222", "00000"]))
    def label(words, x, y):
        for i, c in enumerate(words):
            for j, row in enumerate(glyphs[c]):
                for k in range(3):
                    if int(row) & (4 >> k):
                        a = round(2*x + 254) + (i*4+k)*2 - 4*len(words)
                        b = round(2*y + 305) - 2*j
                        img[b:b+2, a:a+2] = ink
    for words, x, y in (("HEADING", -68, 139), ("SPEED", 64, 139), ("NAV", 104, 139),
                        ("GYRO", 42, 60), ("RESET", 103, 60), ("POWER", -96, 20),
                        ("POWER TEMPERATURE MONITOR", 29, 20), ("STEERING", -36, -60),
                        ("DRIVE POWER", 34, -60), ("DRIVE", 101, -60), ("ENABLE", 101, -68)):
        label(words, x, y)
    out = os.path.join(tiling.HARNESS, "out", "lrv", "textures")
    return materials.image("console_paint", textures._save("lrv_panel", img, out, "sRGB"),
                           metallic=.18, roughness=.55)


def controls(d):
    h = Hardware()
    h.box("alloy", (0, -.012, .563), (.104, .838, .108))
    h.box("porcelain", (0, -.349, .756), (.142, .242, .042), bevel=.008)
    h.box("webbing", (0, -.349, .783), (.137, .224, .028), bevel=.012)
    h.box("alloy", (0, -.345, .676), (.069, .117, .147))
    h.rod("steel", (0, -.151, .603), (0, -.151, .754), .037, 12)
    h.rod("alloy", (0, -.151, .748), (0, -.137, .832), .014)
    h.rod("red_trim", (-.093, -.137, .832), (.093, -.137, .832), .02, 12)
    h.box("porcelain", (0, -.135, .834), (.056, .053, .056))
    h.rod("red_trim", (0, -.164, .779), (0, -.191, .779), .015)
    h.rod("alloy", (0, .227, .601), (0, .207, .922), .045, 12)
    h.tube("shadow", [(.053, .329, .497), (.059, .291, .604), (.07, .276, .778),
                      (.08, .271, .859), (.099, .239, .904)], .013)
    for s in (-1, 1):
        parts.strut("inboard_grip" if s == -1 else "pilot_grip", (s*.108, -.217, .781),
                    (s*.108, -.065, .781), radius=d["handhold_diameter"]/2, material="alloy")
        h.tube("alloy", [(s*.108, -.192, .625), (s*.108, -.226, .75), (s*.108, -.217, .781)],
               d["handhold_diameter"]/2, 8)
        h.tube("alloy", [(s*.108, -.065, .781), (s*.108, .163, .73), (s*.108, .21, .618)],
               d["handhold_diameter"]/2, 8)
    h.emit("pedestal")

    w, height = d["panel_width"], d["panel_height"]
    normal = Vector((0, -.576, .817)).normalized()
    panel = parts.frame((0, .167, .958), normal)
    parts.plate("dashboard", w, height, .004, panel.translation, normal, material=panel_paint())
    h = Hardware()
    parts.box("console_case", (w+.013, .101, height), panel @ Vector((0, 0, -.051)),
              direction=panel.col[1].xyz, material="porcelain")
    h.box("alloy", (0, .166, -.017), (.159, .042, .048))
    h.box("red_trim", (0, .166, .008), (.144, .032, .006))
    for i in range(10):
        x = -.067 + i*.014
        h.strap("webbing", [(x-.004, .151, .012), (x+.004, .181, .012)], .004, .002, (0, 0, 1))
    for x in (-.12, .12):
        for y in (-.144, .022, .142):
            h.rod("alloy", (x, y, .003), (x, y, .007), .0035, 6)
    h.box("porcelain", (-.146, .083, -.019), (.041, .072, .073))
    h.box("shadow", (-.146, .086, .019), (.029, .051, .005))
    h.rod("alloy", (-.145, .086, .023), (-.145, .086, .031), .011)
    for x, y in ((-.085, .001), (.104, .108), (.104, .044), (.042, .044),
                 (.018, -.017), (.018, -.041), (.107, -.039)):
        h.rod("alloy", (x, y, .003), (x, y, .009), .007)
        h.rod("belt", (x, y, .009), (x, y, .015), .004)
    for x in (-.101, -.047, -.025, -.001, .019, .041, .064, .088, .111):
        for y in (-.083, -.122):
            h.rod("alloy", (x, y, .004), (x, y, .01), .007)
            h.rod("porcelain", (x, y, .01), (x, y+.005, .022), .0034, 6)
    for i in range(4):
        y = -.022 - i*.022
        h.rod("steel", (-.084, y, .004), (-.084, y, .016), .006)
    h.emit("display", panel)


def batteries(foil):
    # DCE in the centre, a silver-zinc battery on either side, covered
    # radiators and front latches (kit pp.79, 91 and S71-30542).
    h = Hardware()
    blanket("drive_electronics", (0, .955, .584), (.198, .457, .144), foil)
    h.box("porcelain", (0, .949, .668), (.189, .431, .028))
    h.box("steel", (0, 1.24, .605), (.228, .172, .113))
    h.rod("porcelain", (0, 1.24, .65), (0, 1.24, .689), .072, 14)
    for s in (-1, 1):
        x = s * .278
        blanket("battery_" + ("one" if s == -1 else "two"), (x, .996, .583), (.302, .514, .126), foil)
        h.box("alloy", (x, .981, .654), (.319, .502, .027))
        h.box("porcelain", (x, .981, .675), (.31, .476, .022))
        # Rolled edges and captured screws on the hinged dust covers.
        for sign in (-1, 1):
            h.box("alloy", (x+sign*.152, .98, .684), (.009, .465, .014))
            for n in range(5):
                h.rod("steel", (x+sign*.139, .779+n*.099, .684), (x+sign*.139, .779+n*.099, .691), .004, 6)
        h.rod("steel", (x-.152, .751, .674), (x+.152, .751, .674), .011)
        for n in range(5):
            h.rod("alloy", (x-.137+n*.058, .751, .674), (x-.101+n*.058, .751, .674), .0125)
        h.box("alloy", (x, .981, .685), (.094, .044, .005))
        h.box("shadow", (x, .981, .688), (.083, .033, .002))
        for y in (.793, 1.192):
            h.rod("steel", (x-.143, y, .68), (x+.143, y, .68), .008)
        for t in (-1, 1):
            h.box("steel", (x+t*.102, 1.231, .653), (.029, .064, .043))
            h.rod("red_trim", (x+t*.102, 1.246, .656), (x+t*.102, 1.264, .701), .008)
        h.tube("shadow", [(x, 1.235, .597), (x, 1.288, .63), (s*.171, 1.34, .636),
                          (s*.112, 1.296, .594)], .014)
    h.emit("radiators")


def communications(d, foil):
    # In the p.81 and p.100 drawings the LCRU case lies flat. The gold
    # rectangle hanging down in S71-30542 is its open thermal blanket.
    w, length, depth = d["lcru_width"], d["lcru_length"], d["lcru_depth"]
    y, z = 1.54, .557
    front = y + length / 2
    parts.box("lcru", (w, length, depth), (0, y, z), material="steel")
    blanket("lcru_flap", (0, front+.033, .437), (w, .022, .394), foil)
    h = Hardware()
    for s in (-1, 1):
        h.box("alloy", (s*w/2, y, z), (.015, length+.02, depth+.014))
        h.box("porcelain", (s*.278, front+.045, .437), (.02, .018, .409))
        h.rod("alloy", (s*.279, front-.012, .477), (s*.372, 1.359, .498), .014)
        h.tube("shadow", [(s*.278, y+.039, .552), (s*.347, y+.053, .501),
                          (s*.409, y+.036, .584), (s*.432, 1.355, .633)], .011)
        for i in range(4):
            port = y-.098 + .062*i
            h.rod("steel", (s*.279, port, .582), (s*.308, port, .582), .017)
            h.rod("alloy", (s*.305, port, .582), (s*.316, port, .582), .011)
        for i in range(5):
            row = .265 + i*.086
            h.rod("steel", (s*.278, front+.053, row), (s*.278, front+.061, row), .004)
        h.box("porcelain", (s*.205, front+.033, .624), (.026, .029, .046))
        h.box("steel", (s*.205, front+.051, .613), (.019, .006, .012))
    for edge in (.238, .636):
        h.box("porcelain", (0, front+.043, edge), (w+.021, .016, .016))
    # Mirror tiles on the exposed top radiator.
    h.box("alloy", (0, y, .637), (.552, .401, .011))
    for i in range(4):
        for j in range(3):
            h.box("steel", (-.159+.106*i, y-.101+j*.101, .646), (.102, .097, .009))
    h.rod("alloy", (-.454, 1.329, .613), (.454, 1.329, .613), .025)
    h.rod("alloy", (-.285, front+.016, .635), (.285, front+.016, .635), .014)
    h.emit("lcru_frame")


def television(d, foil):
    # The GCTA rotates a yoke about vertical, then the TV camera in that
    # yoke about the horizontal trunnions. Pivots and framing from S71-30542.
    x, y, z = .35, 1.31, 1.11
    fixed = Hardware()
    fixed.rod("steel", (x, y, .497), (x, y, .769), .029)
    fixed.rod("alloy", (x, y, .713), (x, y, .775), .067, 16)
    fixed.box("porcelain", (x, y, .818), (.218, .17, .118), bevel=.009)
    fixed.box("shadow", (x, y+.087, .818), (.109, .009, .095))
    fixed.rod("steel", (x, y, .866), (x, y, .911), .078, 16)
    fixed.tube("shadow", [(x+.076, y, .833), (x+.124, y+.017, .765),
                          (x+.117, y+.068, .695), (x, y+.104, .652)], .009)
    for i in range(5):
        fixed.rod("steel", (x-.095, y+.083, .78+i*.018), (x-.095, y+.094, .78+i*.018), .005)
        fixed.rod("steel", (x+.095, y+.083, .78+i*.018), (x+.095, y+.094, .78+i*.018), .005)
    fixed.emit("camera_mount")

    pan = parts.joint("gcta_pan", (x, y, .903), (0, 0, 1))
    tilt = parts.joint("gcta_tilt", (x, y, z), (1, 0, 0), parent=pan)
    fork = Hardware()
    fork.rod("alloy", (x, y, .903), (x, y, .933), .074, 16)
    for sign in (-1, 1):
        offset = sign*.111
        fork.box("alloy", (x + offset/2, y, .936), (.127, .084, .041))
        fork.rod("steel", (x + offset*.63, y, z), (x + offset*1.26, y, z), .049, 16)
        fork.rod("porcelain", (x + offset*1.26, y, z), (x + offset*1.35, y, z), .039, 12)
        blanket("pedestal_" + ("L" if sign == -1 else "R"), (x+offset, y, 1.027),
                (.037, .077, .2), foil, pan)
    fork.emit("camera_yoke", parent=pan)
    # The trunnions sit aft of the camera centre. The shorter rear overhang
    # clears the base of the yoke throughout the 85 degree upward sweep.
    y += .083
    width = d["camera_width"]
    length = d["camera_length"]
    height = d["camera_height"]
    camera = parts.box("tv_camera", (width, .153, length-.094), (x, y-.04, z),
                       direction=(0, 1, 0), material=foil, parent=tilt)
    tiling.box_uv(camera, .32)
    optic = Hardware()
    end = y + length/2 - .087
    optic.box("alloy", (x, end, z), (.158, .013, .145))
    optic.rod("steel", (x, end, z), (x, end+.068, z), .068, 24)
    optic.rod("alloy", (x, end+.027, z), (x, end+.059, z), .071, 24)
    optic.rod("shadow", (x, end+.066, z), (x, end+.093, z), .061, 24)
    optic.rod("lens", (x, end+.092, z), (x, end+.094, z), .052, 24)
    parts.box("camera_cover", (.009, .177, width), (x, y-.12, z+.079),
              direction=(1, 0, 0), material="porcelain", parent=tilt)
    optic.box("alloy", (x, y-.12, z+.086), (.128, .163, .008))
    for i in range(6):
        optic.box("steel", (x, y-.188+i*.027, z+.091), (.113, .004, .005))
    optic.box("porcelain", (x, y-.087, z-.095), (.129, .088, .05))
    optic.box("steel", (x, y-.087, z+.118-height+.0155), (.113, .069, .031))
    optic.tube("alloy", [(x-.059, y-.114, z+.074), (x-.059, y-.095, z+.112),
                         (x-.059, y+.084, z+.112), (x-.059, y+.094, z+.074)], .006)
    for i in range(12):
        a = math.tau*i/12
        u, v = x+.063*math.sin(a), z+.063*math.cos(a)
        optic.rod("steel", (u, end+.058, v), (u, end+.062, v), .0035, 5)
    optic.rod("shadow", (x, end+.052, z), (x, end+.057, z), .072, 24)
    optic.emit("optics", parent=tilt)


def high_gain(d):
    # Shallow open reflector. A slight scallop between successive ribs
    # gives each tensioned mesh gore the profile seen in AS15-88-11901.
    mast = Hardware()
    x, y = -.42, 1.31
    mast.rod("alloy", (x, y, .451), (x, y, 1.827), .0165, 12)
    mast.rod("steel", (x, y, .48), (x, y, .824), .026)
    for z in (.651, .814, 1.165, 1.698, 1.79):
        mast.rod("steel", (x, y, z), (x, y, z+.036), .033, 10)
    mast.tube("porcelain", [(x, y, .705), (x-.019, y+.021, .914), (x-.065, y+.081, 1.241),
                             (x-.078, y+.096, 1.387), (x-.05, y+.075, 1.618), (x, y, 1.79)], .005)
    mast.rod("alloy", (x-.051, y, 1.794), (x+.051, y, 1.794), .035, 12)
    mast.emit("antenna_mast")

    radius = d["dish_diameter"] / 2
    axis = Vector((-.1, .285, .953)).normalized()
    frame = parts.frame((x, y, 1.84), axis)
    mesh = surface_material("gold_mesh", "dish", .16, .53, .39)
    bm = bmesh.new()
    ribs = 12
    def point(t, a, dip=0):
        return (radius*t*math.cos(a), radius*t*math.sin(a), (.116-dip)*t**2)
    rings = []
    for j in range(6):
        rings.append([bm.verts.new(point(.08 + .92*j/5, i*math.tau/(ribs*3),
                                         .009 if i % 3 else 0)) for i in range(ribs*3)])
    for prev, cur in zip(rings, rings[1:]):
        for i in range(len(cur)):
            bm.faces.new((prev[i-1], cur[i-1], cur[i], prev[i]))
    uv = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        for loop in face.loops:
            loop[uv].uv = (loop.vert.co.x * 59, loop.vert.co.y * 59)
    parts._object("s_band", bm, mesh, frame, smooth=True)

    h = Hardware()
    for i in range(ribs):
        a = i * math.tau / ribs
        h.tube("porcelain", [point(t, a) for t in (.067, .25, .45, .65, .829, 1)], .0045, 6)
        h.tube("alloy", [point(1, a), point(1, a+math.pi/ribs, .011), point(1, a+math.tau/ribs)], .0026, 4)
        h.rod("steel", (0, 0, -.064), point(.112, a), .005, 5)
    h.rod("alloy", (0, 0, -.053), (0, 0, .027), .045, 16)
    h.rod("steel", (0, 0, .024), (0, 0, .423), .009)
    h.rod("brass", (0, 0, .378), (0, 0, .428), .019, 12)
    h.rod("porcelain", (0, 0, .418), (0, 0, .457), .044, 16)
    h.rod("steel", (0, 0, .457), (0, 0, .479), .027, 12)
    h.rod("alloy", (0, 0, .479), (0, 0, .486), .059, 16)
    h.rod("steel", (.078, 0, -.044), (.078, 0, -.189), .029, 12)
    h.rod("shadow", (.078, 0, -.168), (.078, 0, -.205), .033, 12)
    h.rod("alloy", (0, 0, -.041), (.078, 0, -.059), .018)
    h.emit("reflector", frame)


def low_gain():
    h = Hardware()
    h.tube("alloy", [(-.107, .041, .751), (-.223, .047, .83), (-.245, .044, .942),
                     (-.245, .044, 1.312)], .012)
    x, y = -.245, .044
    h.rod("alloy", (x, y, 1.24), (x, y, 1.616), .009)
    for z in (.912, 1.24, 1.312, 1.53):
        h.rod("steel", (x, y, z), (x, y, z+.027), .02, 10)
    h.rod("alloy", (x, y, 1.551), (x, y, 1.636), .041, 12)
    h.rod("porcelain", (x, y, 1.599), (x, y, 1.639), .056, 16)
    h.rod("porcelain", (x, y, 1.634), (x, y, 1.763), .015)
    h.tube("shadow", [(x, y, 1.244), (-.262, .11, 1.171), (-.266, .217, .856),
                      (-.265, .383, .682), (-.25, .756, .597)], .005)
    for i in range(12):
        t = i*math.tau/12
        def port(r):
            return (x+r*math.sin(t), y+r*math.cos(t), 1.618)
        h.rod("steel", port(.052), port(.06), .006, 6)
    h.emit("low_gain")


def maurer():
    # AS15-92-12435. The DAC is parked pointing aft above the map holder.
    h = Hardware()
    x, y, z = .236, .073, 1.321
    h.tube("alloy", [(.108, .034, .751), (.206, .056, .81), (x, y, .835),
                     (x, y, 1.242)], .011)
    h.rod("steel", (x, y, 1.128), (x, y, 1.252), .016)
    h.rod("shadow", (x, y, 1.24), (x, y, 1.272), .028)
    h.box("porcelain", (x, y+.035, z), (.087, .146, .092), bevel=.005)
    h.box("steel", (x, y+.039, z-.049), (.081, .132, .015))
    h.box("shadow", (x+.044, y+.018, z+.011), (.003, .081, .052))
    h.rod("steel", (x, y-.033, z), (x, y-.092, z), .023, 12)
    h.rod("shadow", (x, y-.059, z), (x, y-.093, z), .026, 12)
    h.rod("lens", (x, y-.092, z), (x, y-.095, z), .017, 12)
    h.rod("steel", (x+.017, y+.104, z), (x+.02, y+.12, z+.064), .006)
    h.rod("shadow", (x, y-.013, z-.033), (x, y+.032, z-.198), .021)
    h.tube("porcelain", [(x, y+.092, z-.05), (.206, .177, 1.214), (.212, .253, 1.056),
                          (.324, .449, .815), (.321, .784, .611)], .005)
    h.emit("maurer")
    # Map sleeves and clips. Keep the sheet blank between the retainer bars.
    h = Hardware()
    h.box("alloy", (0, 0, 0), (.328, .026, .244), bevel=.007)
    h.box("webbing", (0, -.016, 0), (.296, .008, .217))
    h.rod("steel", (-.156, -.028, .112), (.156, -.028, .112), .008)
    for side in (-1, 1):
        h.box("porcelain", (side*.112, -.027, .103), (.026, .029, .042))
        h.box("porcelain", (side*.117, -.016, -.113), (.032, .024, .037))
    h.emit("map_holder", Matrix.Translation((.348, .181, .94)) @ Matrix.Rotation(.78, 4, "Z")
           @ Matrix.Rotation(.23, 4, "X"))


def geology():
    # Rear pallet, sample collection bags and hand tools. AS15-85-11411
    # gives the rear silhouette and AS15-88-11901 the height of the rake.
    h = Hardware()
    h.box("alloy", (0, -1.106, .559), (.835, .521, .09))
    h.box("steel", (0, -1.339, .87), (.765, .047, .556))
    for x in (-.387, 0, .387):
        h.box("porcelain", (x, -1.341, .875), (.039, .089, .594))
    for z in (.612, .868, 1.14):
        h.box("alloy", (0, -1.386, z), (.812, .033, .036))
    for s in (-1, 1):
        x = s*.192
        h.box("webbing", (x, -1.051, .828), (.345, .42, .44), bevel=.027)
        h.box("porcelain", (x, -1.051, 1.058), (.353, .423, .058), bevel=.018)
        for y in (-1.191, -.91):
            h.strap("belt", [(x-.172, y, .586), (x-.179, y, 1.068), (x-.161, y, 1.094),
                             (x+.161, y, 1.094), (x+.179, y, 1.068), (x+.172, y, .586)],
                    .037, .006, (1, 0, 0))
            h.box("alloy", (s*.378, y, .934), (.017, .055, .066))
        h.rod("alloy", (s*.414, -1.344, 1.141), (s*.414, -.853, .557), .016)
        h.box("shadow", (s*.247, -1.404, .952), (.222, .061, .141))
        for i in range(4):
            h.box("brass", (s*(.17+.05*i), -1.439, .96), (.039, .016, .082))
    h.tube("porcelain", [(-.422, -1.336, .618), (-.422, -1.458, .611), (-.376, -1.509, .608),
                         (.376, -1.509, .608), (.422, -1.458, .611), (.422, -1.336, .618)], .014)
    h.emit("pallet")

    h = Hardware()
    for i in range(4):
        x = .177 + i*.051
        h.rod("alloy", (x, -1.404, .642), (x, -1.404, .831), .021)
        h.rod("porcelain", (x, -1.404, .813), (x, -1.404, .841), .024)
    h.rod("alloy", (-.316, -1.46, .659), (-.316, -1.46, 1.167), .014)
    h.rod("steel", (-.316, -1.46, .704), (-.316, -1.46, .835), .021)
    h.box("alloy", (-.316, -1.46, 1.155), (.142, .046, .047))
    for t in (-1, 1):
        h.rod("steel", (-.187, -1.466, .936), (-.187+t*.044, -1.466, 1.036), .009)
        h.rod("alloy", (-.187+t*.044, -1.466, 1.036), (-.187+t*.013, -1.466, 1.103), .008)
    h.rod("porcelain", (-.187, -1.466, .663), (-.187, -1.466, .978), .012)
    h.rod("alloy", (-.024, -1.429, .625), (-.024, -1.429, 1.154), .014)
    for z in (.708, 1.052):
        h.box("porcelain", (-.137, -1.417, z), (.466, .095, .034))
        for x in (-.316, -.187, -.024):
            h.box("steel", (x, -1.471, z), (.059, .042, .042))
    for z in (1.136, 1.226, 1.292):
        h.rod("alloy", (-.169, -1.429+(z-1.136)*.67, z), (.121, -1.429+(z-1.136)*.67, z), .006)
    for x in np.linspace(-.164, .116, 23):
        h.tube("alloy", [(x, -1.429, 1.136), (x, -1.315, 1.305), (x, -1.281, 1.308)], .003, 4)
    h.emit("sampling_tools")


def flag(d):
    # AS15-85-11411. Lay the original artwork directly on a curved patch
    # over the extended aft section of the commander's rear fender.
    rgb = np.ones((130, 242, 3)) * np.array([.92, .89, .76])
    for i in range(7):
        rgb[i*20:i*20+10] = [.58, .025, .033]
    rgb[60:, :101] = [.018, .039, .128]
    yy, xx = np.mgrid[:130, :242]
    for row in range(9):
        for col in range(6 - row % 2):
            x, y = xx - 8.5 - col*16.6 - 8.3*(row % 2), yy - 67 - row*7
            star = np.hypot(x, y) < (2.35+.97*np.cos(5*np.arctan2(x, y)))
            rgb[star] = [.93, .9, .86]
    out = os.path.join(tiling.HARNESS, "out", "lrv", "textures")
    mat = materials.image("flag_print", textures._save("us_flag", rgb, out, "sRGB"),
                          metallic=0, roughness=.55)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    prior = None
    for j in range(6):
        t = -1.379+j*.048
        row = [bm.verts.new((x, .4415*math.sin(t), .4415*math.cos(t))) for x in (-.098, .098)]
        if prior:
            face = bm.faces.new([prior[0], prior[1], row[1], row[0]])
            for loop, (u, v) in zip(face.loops, ((0,j-1), (1,j-1), (1,j), (0,j))):
                loop[uv].uv = (u, v/5)
        prior = row
    origin = (-d["track"]/2, -d["wheelbase"]/2, axle_height(d))
    parts._object("rear_fender_flag", bm, mat, Matrix.Translation(origin), smooth=True)


def build(spec):
    d = {k: v["value"] for k, v in spec["dimensions"].items()}
    base, normal = tiling.crinkled_foil("lrv", "lrv_blanket", spec["materials"]["brass"]["hex"],
                                        repeat=(.32, .32), facet=.027, tilt_deg=17,
                                        wrinkle=.089, px_per_m=600, seed=15)
    foil = materials.image("thermal_foil", base, normal, metallic=.74, roughness=.34)
    wire = surface_material("woven_wire", "wire", .179, .56, .44)
    with parts.assembly("Folding aluminum chassis", core=True):
        chassis(d)
    running_gear(d, wire)
    with parts.assembly("Left rear drive and suspension"):
        flag(d)
    seats(d)
    with parts.assembly("Control and display console"):
        controls(d)
    # The front trays share a centreline. The dashboard spreads them
    # along that line instead of overlapping them at the explosion limit.
    with parts.assembly("Batteries and drive electronics", within="Forward equipment"):
        batteries(foil)
    with parts.assembly("Lunar communications relay unit", within="Forward equipment"):
        communications(d, foil)
    with parts.assembly("Ground commanded television assembly"):
        television(d, foil)
    with parts.assembly("High-gain antenna"):
        high_gain(d)
    with parts.assembly("Low-gain antenna"):
        low_gain()
    with parts.assembly("Maurer 16 mm camera and maps"):
        maurer()
    with parts.assembly("Geology pallet"):
        geology()
    parts.pose({name: j["angle"] for name, j in spec["joints"].items()})
