"""Space Shuttle Main Engine, Shuttle-era Block II. Exterior museum study.

Metres, exit at Z=0, HAER oxygen-side elevation facing -Y. Housings and
wire looms trace silhouettes in NASA photographs. No internal parts.
"""
from math import cos, pi, radians, sin
import os

import bmesh
from mathutils import Matrix, Vector
import numpy as np

from lib import materials, parts, textures, tiling


Z = (0, 0, 1)
Y = (0, 1, 0)
X = (1, 0, 0)
O = (0, 0, 0)


def radial(angle, r, z):
    a = radians(angle)
    return Vector((r * cos(a), r * sin(a), z))


class Hardware:
    """Share meshes by finish within each clickable assembly."""
    def __init__(self):
        self.groups = {}

    def mesh(self, finish):
        if finish not in self.groups:
            self.groups[finish] = bmesh.new()
        return self.groups[finish]

    def turned(self, finish, profile, at=O, axis=Z, n=20):
        parts._lathe(self.mesh(finish), profile, n, parts.frame(at, axis))

    def tube(self, finish, radius, points, bend=0., n=8, steps=3):
        path = parts._round_corners([Vector(p) for p in points], bend, steps)
        parts._tube(self.mesh(finish), path, radius, n)
        return path

    def box(self, finish, size, at, axis=Z, roll=0):
        parts._box(self.mesh(finish), size, parts.frame(at, axis, roll))

    def disc(self, finish, at, r, h, axis=Z, n=14):
        v = Vector(axis).normalized()
        parts._cyl(self.mesh(finish), r, h, n, parts.frame(Vector(at) - v * (h * .5), v))

    def sleeve(self, finish, at, r, h, axis=Z, n=14):
        self.turned(finish, [(.84*r, -.5*h), (r, -.5*h), (r, .5*h), (.84*r, .5*h)], at, axis, n)

    def bolts(self, at, axis, pitch, count, size=.014, finish="bright"):
        plane = parts.frame(at, axis)
        for i in range(count):
            p = plane @ radial(360 * i / count, pitch, 0)
            self.disc(finish, p, size, size * 1.18, axis, 6)

    def label_band(self, at, axis, r):
        v = Vector(axis).normalized()
        self.sleeve("wire", at, r, .068, v)
        self.sleeve("anodized", Vector(at) + v * .018, r + .001, .008, v)

    def collar(self, at, axis, radius, length=.092, finish="anodized", edge="bright", n=16):
        d = Vector(axis).normalized()
        self.disc(finish, at, radius, length, d, n)
        for s in (-1, 1):
            self.sleeve(edge, Vector(at) + d * (length * .49 * s), radius * 1.022, .012, d, n)

    def finish(self, name, core=False):
        with parts.assembly(name, core=core):
            for finish, bm in self.groups.items():
                label = finish if isinstance(finish, str) else finish.name
                obj = parts._object(f"{name}_{label}", bm, finish, Matrix(), smooth=True)
                obj.data.set_sharp_from_angle(angle=radians(65))
                if not isinstance(finish, str):
                    tiling.box_uv(obj, .33)


def finishes(palette, heights):
    """Hand-built maps for streaked insulation, longitudinal fluting and wrapped foil."""
    h, w = 512, 320
    v, u = np.mgrid[0:1:h*1j, 0:1:w*1j]
    # Narrow light marks cut through the cloudy, streaked jacket near the bands.
    stain = tiling._noise(h, w, 32, 57, 41)
    streak = tiling._noise(h, w, 91, 3., 45)
    grain = tiling._noise(h, w, 2, 1.7, 9)
    z = 2.55 * v
    band = np.minimum.reduce([abs(z - a) for a in heights])
    edge = np.exp(-((band - .041) / .009)**2)
    smoke = np.exp(-(band / .067)**2)
    seam = np.exp(-(np.sin(pi * u * 3) / .107)**2)
    light = .94 + .34 * stain + .163 * streak + .106 * grain
    light += .030 * np.cos(2 * pi * 49 * u) - .32 * smoke + .24 * edge + .11 * seam
    rgb = tiling.srgb(palette["graphite"]["hex"]) * light[..., None]
    rgb += stain[..., None] * np.array([.012, .015, .047])
    relief = .00026 * np.sin(2 * pi * 49 * u) + .00035 * grain + .00072 * seam + .001 * edge
    jacket = materials.image("ablative_jacket",
             tiling.image("rs25", "rs25_bell", np.clip(rgb, 0, 1).astype(np.float32), "sRGB"),
             tiling.relief("rs25", "rs25_ribbing", relief, .88, 2.55), metallic=.53, roughness=.48)
    base, normal = tiling.tube_wall("rs25", "rs25_flutes", palette["smoke"]["hex"], 17,
                                    px_per_tube=10, split=0, groove=.73, h=180,
                                    soot={"hex": "#12151a", "from": 0, "to": .92})
    inside = materials.image("fluted_lining", base, normal, metallic=.44, roughness=.48)
    # Broad foil crinkles, with finer imprints on top.
    cloud = tiling._noise(168, 168, 5, 14, 17)
    grain = tiling._noise(168, 168, 1.6, 4, 32)
    ridges = np.abs(cloud) * .0021 + grain * .00043
    tint = tiling.srgb(palette["jacket"]["hex"]) * (.93 + .12 * cloud + .07 * grain)[..., None]
    foil = materials.image("silver_wrap", tiling.image("rs25", "rs25_wrap", tint.astype(np.float32), "sRGB"),
                           tiling.relief("rs25", "rs25_crinkle", ridges, .33, .33),
                           metallic=.75, roughness=.32)
    return jacket, inside, foil


def warning(palette, radius):
    """Trace the three yellow lines visible on the bell in SSC-20041004-S04407."""
    letters = {
        "A": [14,17,17,31,17,17,17], "C": [15,16,16,16,16,16,15],
        "D": [30,17,17,17,17,17,30], "H": [17,17,17,31,17,17,17],
        "I": [14,4,4,4,4,4,14], "L": [16,16,16,16,16,16,31],
        "N": [17,25,25,21,19,19,17], "O": [14,17,17,17,17,17,14],
        "R": [30,17,17,30,20,18,17], "S": [15,16,16,14,1,1,30],
        "T": [31,4,4,4,4,4,4], "U": [17,17,17,17,17,17,14], " ": [0] * 7
    }
    glyph = np.zeros((34, 82), np.float32)
    for row, line in enumerate(("INSULATION", "DO NOT CRUSH", "CAUTION")):
        start = 41 - len(line) * 3
        for i, letter in enumerate(line):
            for j, bits in enumerate(reversed(letters[letter])):
                glyph[10*row + j + 3, start + 6*i:start + 6*i + 5] = (bits >> np.arange(4, -1, -1)) & 1
    color = np.zeros((*glyph.shape, 3), np.float32) + materials.colour(palette["safety"])
    img = textures._save("rs25_caution", color, os.path.join(tiling.HARNESS, "out", "rs25", "textures"),
                         "sRGB", alpha=glyph)
    paint = materials.image("caution_legend", img, metallic=.08, roughness=.52, cutout=True)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    for angle in (-48, 132):
        rows = []
        for v in (0, 1):
            z = 1.597 + .189 * v
            rows.append([bm.verts.new(radial(angle + 2.6 * (i - 4), radius(z) + .003, z)) for i in range(9)])
        for i in range(8):
            face = bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
            for loop, (a, b) in zip(face.loops, ((i, 0), (i+1, 0), (i+1, 1), (i, 1))):
                loop[uv].uv = (a/8, b)
    parts._object("caution_stencils", bm, paint, Matrix(), smooth=True)


def bell(drawing, palette, face, lining):
    rows = drawing["profile"]
    heights = drawing["ribs"]

    def radius(z):
        return float(np.interp(z, *zip(*rows)))

    with parts.assembly("nozzle"):
        # Silhouette stations read off the two equivalent HAER elevations.
        outside = parts.lathe("bell_skin", [(r, z) for z, r in rows], segments=80, material=face)
        tiling.cyl_uv(outside, 2*pi / 8, 2.55, 1)
        inner = [(0, 2.77), (.186, 2.74), (.354, 2.665)]
        inner += [(r - .026, z) for z, r in reversed(rows)]
        inside = parts.lathe("bell_interior", inner, segments=80, material=lining)
        tiling.cyl_uv(inside, 2*pi / 24, 2.80, 1)
        warning(palette, radius)

    hoops = Hardware()
    for h in heights:
        r = radius(h)
        profile = [(r - .006, h - .034), (r + .028, h - .029), (r + .038, h - .018),
                   (r + .029, h + .023), (r - .018, h + .038)]
        hoops.turned("carbon", profile, n=64)
    hoops.turned("carbon", [(1.145, .03), (1.145, 0.), (1.193, 0.), (1.215, .019),
                            (1.215, .066), (1.197, .079), (1.169, .079)], n=80)
    hoops.turned("nickel", [(1.216, .042), (1.216, .055)], n=80)
    hoops.turned("anodized", [(1.168, .076), (1.172, .087), (1.145, .341)], n=80)
    hoops.turned("carbon", [(.541, 2.487), (.549, 2.512), (.548, 2.55), (.5, 2.566)], n=64)

    # Insulated exterior strips fan out from the top and cross each stiffening hoop.
    # Two use the dogleg conspicuous in the side and isometric views.
    paths = [(-161, -165), (-133, -118), (-113, -108), (-75, -74),
             (-25, -26), (11, 3), (53, 63), (83, 84), (120, 118), (151, 137)]
    for idx, (low, high) in enumerate(paths):
        bent = idx in (1, 4, 7)
        def polar(z, bias=0):
            delta = (high - low) * min(1, z / 2.4)
            return radial(low + delta + bias, radius(z) + .047, z)
        pts = [polar(.045), polar(.38), polar(.71)]
        if bent:
            pts.extend((polar(.846), polar(.846, -10), polar(1.144, -10), polar(1.144)))
        pts += [polar(z) for z in (1.297, 1.83, 2.1, 2.39, 2.448)]
        pts.append(radial(high, .495, 2.517))
        if bent:
            hoops.tube("anodized", .028, pts[1:8], .063, 8, 3)
        hoops.tube("carbon", .027 if not bent else .026, pts, .038, 8, 2)
        for h in heights:
            shift = -10 if bent and abs(h - 1.02) < .01 else 0
            p = polar(h, shift)
            direction = polar(h + .038, shift) - polar(h - .038, shift)
            hoops.disc("carbon", p, .042, .112, direction, 8)
        if idx in (2, 3, 6, 8):
            hoops.tube("carbon", .019, [polar(.08, 6), polar(.302, 6), polar(.302)], .045, 7)
    # Light abrasion on the wraps and two narrow seams on the cuff.
    hoops.turned("nickel", [(1.165, .176), (1.165, .182)], n=80)
    hoops.turned("carbon", [(1.154, .276), (1.154, .283)], n=80)
    trim = palette["carbon"]
    texture = tiling.mottle("rs25", "rs25_trim", trim["hex"], spread=.24,
                            blob=(.056,.042), streak={"spread":.13,"length":.039},
                            repeat=(.33,.33), px=160, seed=37)
    wraps = materials.image("worn_wraps", texture, metallic=trim["metallic"], roughness=trim["roughness"])
    hoops.groups[wraps] = hoops.groups.pop("carbon")
    hoops.finish("nozzle")


def powerhead():
    base = Hardware()
    base.turned("cast", [(.495, 2.505), (.54, 2.548), (.465, 2.608), (.35, 2.722),
                        (.33, 2.794), (.36, 2.845), (.365, 3.13), (.45, 3.42),
                        (.486, 3.57), (.443, 3.672), (.35, 3.75), (0, 3.75)], n=48)
    base.turned("anodized", [(.549, 2.53), (.558, 2.545), (.557, 2.573), (.496, 2.585)], n=56)
    for r, z, h in ((.547, 2.586, .026), (.369, 2.876, .04), (.383, 3.09, .031), (.477, 3.62, .029)):
        base.turned("bright", [(r - .034, z - h/2), (r, z - h/2), (r, z + h/2),
                               (r - .034, z + h/2)], n=40)
    base.bolts((0, 0, 2.601), Z, .509, 48, .011, "nickel")
    base.turned("dark", [(.34, 2.71), (.355, 2.785), (.356, 2.866)], n=40)
    # Bulging centre casting, frame shoulders and a narrow polished band.
    for s in (1, -1):
        base.tube("cast", .179, [(s*.51, s*.126, 3.53), (s*.302, .011, 3.43),
                                 (s*.167, -.144*s, 3.43)], .12, 18)
        base.disc("nickel", (s*.371, .051*s, 3.47), .211, .048, (1,.42,0), 20)
        base.box("cast", (.41, .22, .12), (.405*s, -.081*s, 3.676))
        base.tube("dark", .041, [(.412*s, -.157*s, 3.64), (.474*s, -.162*s, 2.98),
                                 (.417*s, -.166*s, 2.79)], .055, 10)
    # Asymmetric connectors on the central casting become visible on separation.
    for angle in (-89, -66, -43, 35, 95, 143, 172):
        axis = radial(angle, 1., 0)
        base.disc("nickel", radial(angle, .467, 3.538), .049, .121, axis, 10)
        base.disc("bright", radial(angle, .535, 3.538), .043, .034, axis, 8)
        base.disc("dark", radial(angle, .56, 3.538), .029, .025, axis, 8)
    base.finish("powerhead", core=True)


def gimbal():
    pivot = Hardware()
    pivot.turned("cast", [(.28, 3.665), (.295, 3.766), (.286, 3.814),
                          (.257, 3.949), (.253, 4.006), (.213, 4.081),
                          (.17, 4.116), (.12, 4.162), (0, 4.162)], n=32)
    pivot.turned("bright", [(.276, 3.813), (.286, 3.829), (.283, 3.858), (.269, 3.862)], n=32)
    pivot.disc("dark", (0, 0, 4.111), .172, .068, Z, 24)
    pivot.turned("bright", [(.14, 4.129), (.147, 4.182), (.125, 4.247), (.081, 4.27),
                           (.061, 4.27), (.055, 4.192), (0, 4.192)], n=28)
    for s in (1, -1):
        pivot.box("cast", (.333, .205, .077), (s*.277, 0, 3.943))
        pivot.disc("cast", (s*.411, 0, 3.966), .122, .102, Z, 18)
        pivot.disc("dark", (s*.411, 0, 4.022), .082, .028, Z, 18)
        pivot.disc("bright", (s*.411, 0, 4.065), .076, .069, Z, 18)
        pivot.bolts((s*.411, 0, 4.101), Z, .052, 5, .012)
    pivot.bolts((0, 0, 4.04), Z, .231, 14, .013)
    for s in (-1, 1):
        pivot.box("dark", (.237, .223, .027), (s*.313, 0, 3.984))
        pivot.tube("bright", .016, [(s*.402,.036*s,4.057), (s*.474,.127*s,4.12),
                               (s*.462,.223*s,4.063), (s*.284,.171*s,3.936)], .059, 7)
    # Gold ferrules and asymmetrically dressed services at the gimbal.
    for j in range(3):
        y = -.13 - j*.069
        pivot.tube("bright", .014, [(-.159,y,3.73), (-.164,y,4.054), (-.208,y,4.168),
                              (-.373,y,4.215), (-.604,y,4.208), (-.634,y,4.126),
                              (-.631,y,3.7)], .052, 6, 2)
        pivot.disc("ochre", (-.631,y,3.808), .02,.046,Z,8)
        pivot.disc("bright", (-.165,y,3.924), .023,.077,Z,8)

    pivot.finish("gimbal")


def turbopump(side, foil):
    """Two unequal, oppositely leaning castings with strapped-on instruments."""
    oxy = side > 0
    label = "oxidizer" if oxy else "fuel"
    h = Hardware()
    p = Vector((.651 * side, -.043 * side, 3.336 if oxy else 3.288))
    a = Vector((-.244 * side, -.096 * side, 1)).normalized()
    out = Vector((.978 * side, 0, .237)).normalized()

    def station(d):
        return p + a * d

    # Rounded upper shell and overlapping lower skirt. Profiles are aesthetic
    # estimates against the two HAER side views, not working dimensions.
    h.turned("cast", [(0, -.527), (.115, -.527), (.148, -.465), (.19, -.412),
             (.196, -.357), (.212, -.308), (.184, -.21), (.182, -.124),
             (.241, -.082), (.283, -.014), (.293, .055), (.288, .139),
             (.262, .213), (.19, .269), (.122, .282), (0, .282)], p, a, 24)
    h.turned(foil, [(.161, -.438), (.204, -.408), (.222, -.357), (.233, -.263),
                   (.231, -.184), (.18, -.139)], p, a, 22)
    for offset, r in ((-.416, .212), (-.154, .228), (-.028, .288), (.176, .288)):
        h.disc("bright", station(offset), r, .029, a, 24)
    h.bolts(station(.194), a, .268, 16, .014)
    h.bolts(station(-.17), a, .209, 14, .012)
    h.disc("dark", station(-.091), .238, .063, a, 24)
    h.disc("bright", station(.286), .163, .036, a, 20)
    h.turned("cast", [(.124, .29), (.125, .361), (.108, .391), (.065, .403),
                     (0, .403)], p, a, 18)
    # The outboard bulges and inspection discs are different on the two sides.
    if oxy:
        cap = p + out * .288
        h.turned("cast", [(.166, -.092), (.181, -.044), (.171, .026),
                         (.128, .075), (.051, .091), (0, .092)], cap, out, 18)
        h.disc("bright", cap + out * .036, .172, .023, out, 18)
        h.bolts(cap + out * .051, out, .153, 10, .013)
        h.tube("cast", .07, [station(.32), (.85, -.138, 3.69), (.986, -.195, 3.503),
                            (.921, -.294, 3.321), station(-.163)], .167, 12)
    else:
        h.tube("cast", .142, [station(.19), (-.871, -.077, 3.416), (-.825, -.277, 3.31),
                              (-.582, -.386, 3.39)], .185, 14)
        h.disc("bright", (-.887, -.041, 3.41), .16, .033, Y, 18)
        h.tube("bright", .048, [station(-.33), (-.928, .163, 3.054), (-1.003, .162, 3.27),
                                 (-.943, .119, 3.407), (-.805, .091, 3.442)], .107, 10)
    for s in (-1, 1):
        c = p + Vector((.014 * side, s * .265, .036))
        h.box("dark", (.151, .069, .238), c, a)
        h.box("bright", (.129, .073, .191), c + Vector((0,.01*s,0)), a)
        for dz in (-.054, .046):
            q = c + Vector((0, s*.046, dz))
            h.disc("cast", q, .036, .046, Y, 10)
            h.disc("anodized", q + Vector((0,s*.029,0)), .028, .027, Y, 8)
    # Narrow ribs, raised bosses and the paired pipes on KSC-04pd1640.
    for offset, r in ((-.341,.233), (-.295,.237), (.019,.297), (.15,.292)):
        h.sleeve("bright", station(offset), r, .009, a, 22)
    for s in (-1, 1):
        boss = station(.025) + s * Vector((0,.299,0)) + out * .138
        h.disc("dark", boss, .045, .136, Y, 9)
        h.disc("bright", boss + Vector((0,.071*s,0)), .035, .024, Y, 8)
        h.disc("anodized", boss + Vector((0,.082*s,0)), .024, .019, Y, 6)
        h.tube("dark", .035, [station(-.22), station(-.173) + out * .241 + Vector((0,.149*s,0)),
               station(-.118) + out * .281 + Vector((0,.233*s,0)), boss], .077, 8)
        for dz in (-.026,.026):
            v = Vector((0,.266*s,dz))
            h.tube("bright", .016, [station(-.245) + (.67*v), station(-.251) + v - out*.095,
                   station(-.229) + v + out*.061, station(-.212) + v*.61 + out*.197], .043, 7, 2)
    # Flat strap and fastener row on the shoulder of each casting.
    for dz in (-.067, .031, .117):
        for dx in (-1,1):
            q = station(dz) + Vector((.095*dx, -.279*side, 0))
            h.disc("bright", q, .018, .049, Y, 6)
    # Auxiliary loop on the opposite side of each housing.
    if oxy:
        branch = [(.698, .045, 3.205), (.915, -.217, 3.232), (.887, -.448, 3.12),
                  (.414, -.644, 3.031), (.188, -.562, 3.054), (.103,-.358,3.166)]
    else:
        branch = [(-.676,.096,3.452), (-.82,.411,3.38), (-.718,.595,3.31),
                  (-.325,.586,3.448), (-.072,.316,3.474)]
    h.tube("cast", .061, branch, .13, 12)
    for i in (1, 2):
        p, q = Vector(branch[i]), Vector(branch[i + 1])
        h.collar(p.lerp(q, .5), q-p, .078, .049, finish="bright", n=12)
    h.finish(label + "_turbopump")


def duct(side, foil):
    """Silhouettes of the two swept pipes seen around the top of the engine."""
    oxy = side > 0
    label = "oxidizer" if oxy else "fuel"
    h = Hardware()
    main = foil if oxy else "nickel"
    neck = Vector((-.014, -.668 if oxy else .655, 3.98))
    h.turned("cast", [(0, -.201), (.094, -.197), (.163, -.151), (.197, -.088),
                      (.198, -.041), (.164, .011), (.147, .052), (.147, .236),
                      (.164, .246), (.164, .253), (.120, .253), (.117, .148), (0, .148)],
             neck, Z, 24)
    h.disc("dark", neck + Vector((0, 0, .155)), .119, .013, Z, 24)
    h.turned("bright", [(.154, .227), (.18, .236), (.183, .258), (.164, .262), (.12, .262),
                     (.12, .238)], neck, Z, 24)
    h.bolts(neck + Vector((0, 0, .263)), Z, .155, 12, .012)
    h.disc("bright", neck + Vector((0, 0, .063)), .157, .027, Z, 20)
    h.tube("cast", .071, [neck + Vector((0, 0, -.091)), (side*.282, -.491*side, 3.849),
                         (side*.46, -.187*side, 3.621)], .14, 12)
    h.tube("bright", .037, [neck + Vector((0, 0, -.14)), (-.128*side, -.469*side, 3.729),
                             (-.142*side, -.262*side, 3.522)], .081, 10)
    if oxy:
        path = [(-.006,-.627,3.891), (.585,-.97,3.917), (1.018,-.585,3.897),
                (1.041,.224,3.874), (.841,.786,3.858), (.426,.936,3.86), (.405,.914,3.581),
                (.725,.709,3.168), (.833,.439,3.041), (.707,.117,3.10)]
        cuffs = ((0,.58),(1,.50),(2,.35),(3,.64),(6,.56),(8,.55))
    else:
        path = [(.003,.631,3.918), (-.598,.947,4.013), (-1.107,.542,4.011),
                (-1.107,-.235,3.965), (-.902,-.814,3.87), (-.516,-.959,3.82),
                (-.157,-.908,2.859), (-.493,-.798,2.813), (-.853,-.381,2.901), (-.715,-.126,2.965)]
        cuffs = ((0,.55),(1,.49),(2,.61),(4,.52),(5,.57),(7,.6))
    points = [Vector(p) for p in path]
    h.tube(main, .081 if oxy else .086, points, .235, 14, 5)
    for i, (idx, t) in enumerate(cuffs):
        v = points[idx + 1] - points[idx]
        p = points[idx] + v * t
        h.collar(p, v, .108, .099 if i < 4 else .055, finish="anodized" if i in (0,2,4) else "bright")
        if i in (2, 4):
            h.sleeve("bright", p - v.normalized() * .088, .09, .024, v)
            h.sleeve("anodized", p - v.normalized() * .11, .089, .012, v)
    for idx, frac in ((2, .74), (5, .28)):
        h.label_band(points[idx].lerp(points[idx+1], frac), points[idx+1]-points[idx], .089)
    # Fine stacked bands on the shoulders and the polished wrap over the elbow.
    v = points[3] - points[2]
    for i in range(5):
        h.sleeve("bright", points[2].lerp(points[3], .266 + i * .027), .091, .010, v)
    # Bright weld ridges either side of a brushed-metal collar.
    for idx in (1, 3, 5, 7):
        u, v = points[idx:idx+2]
        h.sleeve("bright", u.lerp(v,.419), .088, .009, v-u)
    if not oxy:
        h.box("anodized", (.186,.205,.091), (-.267,-.911,3.22), (0, .21, 1))
        h.box("anodized", (.162,.147,.081), (-.387,-.911,3.27), (.47, 0, 1))
        h.disc("nickel", (-.441,-.901,3.522), .027, .539, Z, 10)
        for z in (3.286, 3.735):
            h.disc("bright", (-.441,-.901,z), .042, .052, Z, 8)
        h.bolts((-.262,-.913,3.269), Z, .084, 4, .013)
    h.finish(label + "_duct")


def controller():
    # Black rectangular case and silver connector banks behind the upper pipes.
    h = Hardware()
    h.box("dark", (.422,.309,.471), (.243,.586,3.151))
    h.box("nickel", (.45,.044,.5), (.243,.441,3.151))
    h.box("dark", (.382,.038,.418), (.243,.756,3.151))
    for k in range(10):
        h.box("dark", (.382,.076,.015), (.243,.76,2.985 + .037*k))
    for s in (-1, 1):
        x = .243 + .2*s
        h.box("bright", (.015,.032,.473), (x,.754,3.151))
        for z in (2.978,3.334):
            h.box("nickel", (.063,.11,.061), (x,.474,z))
            h.disc("bright", (x,.781,z), .018, .016, Y, 6)
    for col in range(2):
        for row in range(4):
            x = .12 + .069*row
            y = .563 + col*.101
            h.disc("bright", (x,y,3.398), .032, .043, Z, 10)
            h.disc("wire", (x,y,3.433), .026, .043, Z, 10)
            h.disc("anodized", (x,y,3.459), .023, .019, Z, 10)
            t = x-.37 + .026*row
            h.tube("wire", .013, [(x,y,3.442), (x,y,3.525+row*.021),
                       (t,y-.034,3.558+row*.017), (t,.362,3.456)], .054, 6, 3)
    h.box("nickel", (.210,.014,.087), (.205,.808,3.105))
    h.box("dark", (.183,.007,.059), (.205,.82,3.105))
    for j in range(3):
        h.box("wire", (.103-.013*j,.007,.005), (.206, .826, 3.121 - .015*j))
    for s in (-1,1):
        h.disc("bright", (.13+(s+1)*.078,.826,3.108), .007, .013, Y, 6)
    # Loom exiting the connector bank, stepping over the cooling fins.
    for i in range(4):
        c = .608 + .035*i
        h.tube("bright" if i%2 else "wire", .011,
               [(.438,c,3.301), (.503,c,3.316), (.538,c,3.433),
                (.545,c-.077,3.58), (.55,c-.268,3.57)], .06, 6, 2)
    for k in range(4):
        h.disc("nickel", (.459,.606+.035*k,3.30), .017, .049, X, 8)
    return h


def harness(control):
    """Nested service loops and separate wire looms, traced around the visible castings."""
    h = Hardware()
    for side in (-1, 1):
        # A fan of fine, closely spaced leads crossing each rounded shoulder.
        for k, mat in enumerate(("wire", "bright", "anodized", "dark")):
            up = k * .022
            h.tube(mat, .010, [(side*.361, -.271, 3.637), (side*.55,-.324,3.67+up),
                    (side*.779,-.378,3.551+up), (side*.914,-.363,3.36+up),
                    (side*.929,-.303,3.152+up), (side*.841,-.272,3.059+up),
                    (side*.599,-.274,3.016+up)], .083, 5, 2)
        for x, y, z in ((.709,-.36,3.62), (.918,-.36,3.378), (.815,-.27,3.103)):
            h.box("bright", (.032,.031,.093), (x*side, y, z))
        for k in range(3):
            p = .031*k
            h.tube(("dark","bright","wire")[k], .013,
                   [(side*.405,.041,3.951), (side*.539,.118+p,3.981),
                    (side*.68,.309+p,3.914), (side*.713,.366+p,3.636),
                    (side*.816,.296+p,3.47), (side*.709,.217,3.358)], .083, 6, 2)
        # Valve-shaped exterior pods and the guarded vertical instrument looms.
        for sign in (-1,1):
            x = side * (.283 if sign < 0 else .451)
            y = sign * (.486 if sign < 0 else .441)
            for k in range(2):
                z = 2.911 + .381*k + side * .037
                p = Vector((x,y,z))
                h.disc("dark", p, .079, .175, Y, 12)
                h.disc("bright", p + Vector((0,.092*sign,0)), .068, .052, Y, 12)
                h.disc("anodized", p + Vector((0,.121*sign,0)), .047, .046, Y, 8)
                h.box("bright", (.087, .102,.115), p + Vector((.068*side,0,.016)))
                h.tube("bright", .021, [p, (x+.168*side,y,z-.036), (x+.207*side,y*.51,z-.051)],
                       .046, 7, 2)
            for k, mat in enumerate(("wire","dark","anodized")):
                dx = side*(.03 + k*.022)
                h.tube(mat, .012, [(x, y, 2.91), (x+dx, y*1.28, 2.867),
                     (x+dx, y*1.292, 3.052), (x+dx*1.61, y*1.23, 3.174),
                     (x+dx, y*1.16, 3.318), (x,y,3.32)], .056, 6, 2)
            h.tube("bright", .023, [(x,y,2.91), (x,y*.85,2.729), (x*.76,y*.84,2.655),
                                    (x*.43, y*.81,2.651)], .067, 8, 3)
            h.tube("dark", .016, [(x,y,3.26), (x-.148*side,y*1.121,3.325),
                                   (x-.179*side,y*1.19,3.439), (x-.137*side,y*.73,3.602)], .061, 7)
    # Irregular bundles travel from the bottom of the casting to the side mouldings.
    for angle in (-156, -112, -64, -19, 23, 133):
        for k in range(2):
            a = angle + k*3
            pts = [radial(a,.509,2.589), radial(a,.519,2.699), radial(a+12,.57,2.795),
                   radial(a+14,.61,2.93), radial(a+8,.57,3.105), radial(a,.439,3.159)]
            h.tube("wire" if k == 0 else "bright", .009, pts, .06, 5, 2)
        h.disc("anodized", radial(angle+1.5,.507,2.614), .026, .043, Z, 8)
    looms(h, control)
    h.tube("bright", .015, [(.491,-.305,3.28), (.533,-.516,3.287), (.538,-.641,3.244),
                            (.513,-.625,3.066), (.446,-.651,2.974), (.411,-.578,2.987),
                            (.407,-.501,3.156)], .052, 6, 3)
    h.finish("harness")


def looms(h, control):
    """Small distinct looms follow the crowding and overlaps in KSC-2012-1911."""
    def ribbon(path, colors, offset, radius=.009, clips=(1,3), batch=h):
        delta = Vector(offset)
        normal = delta.normalized()
        knots = [Vector(p) for p in path]
        count = len(colors)
        flat = [(i - (count-1)/2) * delta for i in range(count)]
        for i, mat in enumerate(colors):
            pts = [p + flat[i] for p in knots]
            batch.tube(mat, radius, pts, .049, 6, 2)
        # Red ties and short silver retainers, centred on the straighter runs.
        for i in clips:
            first, second = knots[i:i+2]
            at = first.lerp(second, .51)
            along = (second - first).normalized()
            n = normal.cross(along).normalized()
            w = (count-1) * delta.length * .5 + radius * 1.22
            b = radius * 1.24
            rim = [at + u * normal * w + v * n * b for u,v in
                   ((1,1), (-1,1), (-1,-1), (1,-1), (1,1))]
            batch.tube("anodized" if i%2 else "bright", .007, rim, n=5)

    # Small cable loops pass under the red retainer and curl back towards
    # the left shoulder. Keep these with the forward harness on separation.
    ribbon([(-.72,-.281,3.283), (-.847,-.48,3.236), (-.73,-.76,3.091),
            (-.435,-.915,3.109), (-.335,-.984,3.159), (-.265,-.968,3.231)],
           ("dark","bright","wire"), (0,-.006,.019), clips=(1,2,4))
    ribbon([(-.421,-.477,2.821), (-.555,-.689,2.877), (-.641,-.783,3.03),
            (-.535,-.867,3.099), (-.44,-.897,3.171)], ("ochre","bright"), (.016,0,.013))
    # Three conspicuous silver passes across the open front of the powerhead.
    ribbon([(-.78,-.146,3.434), (-.752,-.438,3.423), (-.586,-.587,3.478),
            (-.261,-.648,3.584), (.19,-.613,3.633), (.479,-.472,3.706), (.649,-.183,3.619)],
           ("dark","bright","ochre","wire","bright"), (0,0,.021), clips=(1,2,3,4))
    ribbon([(.332,-.543,3.656), (.441,-.607,3.616), (.668,-.578,3.489),
            (.784,-.511,3.221), (.766,-.451,3.118), (.551,-.319,3.02)],
           ("bright","wire","dark"), (.016,-.011,.01))
    ribbon([(.644,.159,3.372), (.872,.301,3.573), (.703,.528,3.608),
            (.306,.703,3.633), (-.133,.739,3.622), (-.388,.641,3.55), (-.504,.324,3.363)],
           ("bright","wire","bright"), (0,0,.021), clips=(1,3,4), batch=control)
    for s in (1,-1):
        h.tube("bright", .018, [(s*.309,-.218,3.988), (s*.451,-.433,3.962),
                       (s*.584,-.469,3.747), (s*.555,-.303,3.638)], .087, 7, 3)
        h.tube("dark", .021, [(s*.701,.136,3.54), (s*.885,.411,3.567),
                              (s*.829,.531,3.393), (s*.643,.362,3.224)], .083)
        ribbon([(s*.08,-.37,3.423), (s*.04,-.589,3.457), (s*.078,-.707,3.39),
                (s*.115,-.711,3.133), (s*.263,-.705,2.999), (s*.545,-.52,2.956),
                (s*.719,-.245,2.89)], ("wire","bright","dark"), (.021,0,0))
        ribbon([(s*.061,-.372,2.99), (s*.074,-.526,2.871), (s*.303,-.58,2.765),
                (s*.553,-.427,2.776), (s*.722,-.195,2.943)],
               ("anodized","wire"), (0,0,.022))
        ribbon([(s*.574,.184,3.564), (s*.784,.442,3.475), (s*.857,.457,3.318),
                (s*.865,.419,3.119), (s*.735,.434,2.976), (s*.519,.281,2.879)],
               ("bright","ochre","wire"), (.018,.012,0))
        # Ears and end lugs on the banks attached to the housing.
        for ysign in (-1,1):
            x, y = s*.462, ysign*.395
            h.box("bright", (.161,.092,.152), (x, y, 3.26))
            h.box("anodized", (.116,.049,.094), (x,y + .051*ysign,3.26))
            for k in (-1,1):
                h.disc("bright", (x+.057*k,y+.075*ysign,3.258), .017,.036,Y,6)
                h.disc("ochre", (x+.039*k,y,3.355), .022,.058,Z,7)
            h.tube("bright", .013, [(x,y,3.26), (x+.097*s,y*1.23,3.263),
                   (x+.126*s,y*1.23,3.187), (x+.144*s,y*1.17,3.05), (x+.178*s,y*.71,2.998)],
                   .053, 6, 2)


def build(spec):
    palette = spec["materials"]
    visual = spec["from_drawing"]
    face, lining, foil = finishes(palette, visual["ribs"])
    bell(visual, palette, face, lining)
    powerhead()
    gimbal()
    for side in (1, -1):
        turbopump(side, foil)
        duct(side, foil)
    control = controller()
    harness(control)
    control.finish("controller")
