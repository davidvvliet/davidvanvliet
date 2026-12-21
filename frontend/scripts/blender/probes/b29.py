"""Smithsonian B-29, exterior study. Metres, nose at +12 X, port +Y, ground Z=0."""
from math import acos, cos, pi, radians, sin, sqrt
import os

import bmesh
from mathutils import Matrix, Vector
import numpy as np

from lib import materials, parts, textures, tiling


def span(a, b, n):
    return [a + (b - a) * i / n for i in range(n + 1)]


def section(rows, d):
    """Piecewise-linear interpolation of the drawing stations."""
    for (u, *left), (v, *right) in zip(rows, rows[1:]):
        if d <= v + 1e-6:
            return tuple(a + (b - a) * (d - u) / (v - u) for a, b in zip(left, right))
    return rows[-1][1:]


class Skin:
    """Join a set of UV patches to make a single selectable part."""
    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new()
        self.mats = []

    def grid(self, us, vs, xyz, mat, uv=None, flip=False, smooth=True):
        if mat not in self.mats:
            self.mats.append(mat)
        slot = self.mats.index(mat)
        verts = [[self.bm.verts.new(xyz(u, v)) for v in vs] for u in us]
        for i in range(len(us) - 1):
            for j in range(len(vs) - 1):
                corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                if flip:
                    corners.reverse()
                face = self.bm.faces.new([verts[a][b] for a, b in corners])
                face.material_index = slot
                face.smooth = smooth
                if uv:
                    for loop, (a, b) in zip(face.loops, corners):
                        loop[self.uv].uv = uv(us[a], vs[b])

    def finish(self, name, origin=(0, 0, 0), join=False):
        if join:
            bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts[:], dist=1e-5)
        bmesh.ops.translate(self.bm, verts=self.bm.verts[:], vec=-Vector(origin))
        return parts._object(name, self.bm, self.mats, Matrix.Translation(origin))


def line(name, curves, radius, material="alloy", sides=6):
    bm = bmesh.new()
    for pts in curves:
        parts._tube(bm, [Vector(p) for p in pts], radius, sides)
    return parts._object(name, bm, material, Matrix(), smooth=True)


def markings(palette):
    """Draw the painted markings in local coordinates. No photograph is embedded."""
    out = os.path.join(tiling.HARNESS, "out", "b29", "textures")
    colors = {key: materials.colour(val) for key, val in palette.items()}

    def paint(name, mask, pigment="ink", white=None):
        rgb = np.empty((*mask.shape, 3), np.float32)
        rgb[:] = colors[pigment]
        if white is not None:
            rgb[white] = colors["ivory"]
        img = textures._save("b29_" + name, rgb, out, "sRGB", alpha=mask)
        return materials.image("b29_" + name, img, metallic=.10, roughness=.40, cutout=True)

    # Circle R on both sides of the fin. Its stem sits slightly left of centre.
    y, x = np.mgrid[-1:1:512j, -1:1:512j]
    r = np.hypot(x, y)
    ring = (r < .976) & (r > .745)
    stem = (abs(x + .222) < .079) & (abs(y) < .57)
    cut = np.maximum.reduce([abs(x), abs(y - .273), (abs(x) + abs(y - .273)) / 1.48])
    bowl = (cut < .30) & (cut > .153)
    leg = (y < .04) & (y > -.57) & (abs(x + .535 * y - .036) < .09)
    tail = paint("circle_r", ring | stem | bowl | leg)

    # Octagonal service numbers, as seen broadside in NASM-SI-2005-6295.
    y, x = np.mgrid[-1:1:256j, -1.75:1.75:448j]
    a, b = x + .885, abs(y) - .454
    outer = (abs(a) < .71) & (abs(b) < .49) & (abs(a) + abs(b) < .913)
    inner = (abs(a) < .28) & (abs(b) < .145) & (abs(a) + abs(b) < .36)
    u = x - .87
    top = (y > -.02) & (y < .945) & (abs(u) < .71) & (abs(u) + y < 1.365)
    top &= (y > .57) | ((abs(u) > .298) & (abs(u) + y > .77))
    top &= (u > 0) | (y > .24)
    base = (abs(u) < .71) & (y > -.944) & (y < -.53)
    diag = (abs(u - 1.33 * y - .427) < .32) & (y > -.65) & (y < .19) & (abs(u) < .71)
    numbers = paint("number", (outer & ~inner) | top | base | diag)

    y, x = np.mgrid[-1:1:256j, -1.92:1.92:512j]
    r = np.hypot(x, y)
    mask = (r < .98) | ((abs(x) < 1.88) & (abs(y) < .352))
    bars = (abs(x) < 1.765) & (abs(y) < .24) & (r > .98)
    sector = (np.arctan2(x, y) + pi / 5) % (2 * pi / 5) - pi / 5
    star = r * np.cos(np.abs(sector) - 2 * pi / 5) < .86 * cos(2 * pi / 5)
    emblem = paint("star_and_bars", mask, "navy", bars | star)

    # The two lines of the port name climb towards the trailing edge.
    y, x = np.mgrid[0:1:320j, 0:1:640j]
    X = (x + .14 * (y - .5)) * 5.65 - .35
    Y = (y - .472 * (x - .5)) * 3.14 - .47
    name = np.zeros_like(x, bool)
    for row, word in enumerate(("GAY", "ENOLA")):
        v = Y - 1.14 * row
        for col, letter in enumerate(word):
            u = X - col - (5 - len(word))
            inside = (u >= 0) & (u < .90) & (v >= 0) & (v <= 1)
            oval = np.hypot((u - .45) / .45, (v - .50) / .51)
            if letter == "E":
                ink = (u < .21) | (v > .825) | (v < .17) | ((abs(v - .52) < .078) & (u < .77))
            if letter == "N":
                ink = (u < .21) | (u > .69) | (abs(u + .71 * v - .80) < .128)
            if letter == "O":
                ink = (oval < 1.01) & (oval > .602)
            if letter == "L":
                ink = (u < .214) | (v < .17)
            if letter == "A":
                p = abs(u - .45) + .36 * v
                ink = (p < .469) & ((p > .266) | ((v > .252) & (v < .41)))
            if letter == "G":
                ink = (oval < 1.01) & (oval > .602) & ((u < .47) | (v > .65) | (v < .46))
                ink |= (u > .45) & (v > .30) & (v < .46)
            if letter == "Y":
                ink = (abs(abs(u - .45) - .68 * (v - .42)) < .123) & (v > .4)
                ink |= (abs(u - .45) < .114) & (v < .48)
            name |= inside & ink
    # Red, two-line warning on the port nose-wheel door (-6303). These fine
    # strokes are only visible at the closest viewing distance.
    glyphs = {
        "N": [17, 25, 25, 21, 19, 19, 17], "O": [14, 17, 17, 17, 17, 17, 14],
        "S": [15, 16, 16, 14, 1, 1, 30], "M": [17, 27, 21, 21, 17, 17, 17],
        "K": [17, 18, 20, 24, 20, 18, 17], "I": [14, 4, 4, 4, 4, 4, 14],
        "G": [14, 17, 16, 23, 17, 17, 15], "W": [17, 17, 17, 21, 21, 21, 10],
        "T": [31, 4, 4, 4, 4, 4, 4], "H": [17, 17, 17, 31, 17, 17, 17],
        "F": [31, 16, 16, 30, 16, 16, 16], "1": [4, 12, 4, 4, 4, 4, 14],
        ".": [0, 0, 0, 0, 0, 0, 4], " ": [0] * 7
    }
    glyphs["0"] = glyphs["O"]
    warning = np.zeros((21, 110), bool)
    for row, chars in enumerate(("100 FT.", "NO SMOKING WITHIN")):
        for i, char in enumerate(chars):
            start = 55 - len(chars) * 3 + 6 * i
            for y, bits in enumerate(reversed(glyphs[char])):
                warning[row * 9 + y + 3, start:start + 5] = (bits >> np.arange(4, -1, -1)) & 1
    return {"name": paint("name", name), "tail": tail, "number": numbers,
            "star": emblem, "warning": paint("warning", warning, "red")}


def decal(name, material, xyz, cols, rows, flip=False):
    patch = Skin()
    patch.grid(span(0, 1, cols), span(0, 1, rows), xyz, material, lambda u, v: (u, v), flip)
    return patch.finish(name)


def glazing(palette):
    """A long soft skylight across the window bank, viewed against a shaded interior."""
    v, u = np.mgrid[0:1:128j, 0:1:384j].astype(np.float32)
    diagonal = v + .52 * u
    tint = tiling.srgb(palette["glass"]["hex"])
    value = .65 + .76 * v + .28 * np.cos(8 * u + 3 * v)
    streak = .16 * np.exp(-((diagonal - .921) / .101)**2)
    streak += .25 * np.exp(-((diagonal - 1.018) / .018)**2)
    streak += .06 * np.exp(-((v - .335) / .018)**2)
    rgb = tint * value[..., None] + streak[..., None]
    image = tiling.image("b29", "b29_panes", rgb, "sRGB")
    return materials.image("b29_panes", image, metallic=.29, roughness=.146)


def body(stations, skin, art, panes):
    def point(d, a, offset=0, side=1):
        r, z = section(stations, d)
        return 12 - d, side * (r + offset) * cos(a), z + (r + offset) * sin(a)

    def uv(d, a):
        return d / 2.4, a * 1.45 / 1.8

    limit = acos(1.13 / 1.45)
    top = span(-limit, pi + limit, 60)
    bottom = span(pi + limit, 2 * pi - limit, 24)
    hull = Skin()
    ds = [row[0] for row in stations if row[0] >= .30]
    hull.grid(ds, top, point, skin, uv)
    for start, end in ((.30, 6), (10.2, 30.2)):
        hull.grid([d for d in ds if start <= d <= end], bottom, point, skin, uv)
    hull.finish("pressure_shell", join=True)

    # Each door is a single curved leaf with the origin on its longitudinal edge.
    # The walls behind them are part of the exhibit.
    parts.box("display_ceiling", (4.2, 2.28, .05), (3.9, 0, 3.425), material="liner")
    for x in (1.8, 6.0):
        # Carry the end walls down to the curved shell so the sightline
        # through the open display recess cannot reach inside the fuselage.
        lip = Skin()
        def lip_point(a, t):
            _, y, z = point(12 - x, a)
            return x, y, z + t * (1.91 - z)
        lip.grid(bottom, [0, 1], lip_point, "liner", flip=x > 2)
        lip.finish("lower_bulkhead_" + str(int(x)))
        parts.box("end_wall_" + str(int(x)), (.028, 2.265, 1.54), (x, 0, 2.65), material="liner")
    for i, side in enumerate((1, -1)):
        tag = ("port", "starboard")[i]
        parts.box("bay_wall_" + tag, (4.2, .03, 1.54), (3.9, 1.145 * side, 2.65), material="liner")
        edge = span(-pi / 2 + .0015, -limit, 10)
        outer = lambda d, a: point(d, a, 0, side)
        inner = lambda d, a: point(d, a, -.045, side)
        door = Skin()
        ends = [6.014, 10.186]
        door.grid(ends, edge, outer, skin, uv, side < 0)
        door.grid(ends, edge, inner, "liner", flip=side > 0)
        for a in (edge[0], edge[-1]):
            door.grid(ends, [-.045, 0], lambda d, t: point(d, a, t, side), "alloy",
                      flip=(a != edge[0]) == (side > 0))
        for d in ends:
            door.grid([-.045, 0], edge, lambda t, a: point(d, a, t, side), "alloy",
                      flip=(d == ends[0]) == (side > 0))
        for d in span(6.20, 10.00, 7):
            door.grid([d - .024, d + .024], edge, lambda u, a: point(u, a, -.06, side),
                      "alloy", flip=side > 0)
        with parts.assembly("bay_" + tag):
            # Meshopt recentres the mesh during quantization. Retain a
            # separate transform at the edge, independent of the leaf bounds.
            edge_pivot = (3.9, side * 1.13, 1.88)
            hinge = parts.joint("bay_" + tag, edge_pivot)
            leaf = door.finish("leaf_" + tag, edge_pivot)
            leaf.parent = hinge
            leaf.matrix_parent_inverse = hinge.matrix_world.inverted()
        # Outline of aft, closed panels.
        line("rear_joints_" + tag,
             [[point(d, a, .001, side) for a in edge] for d in (11, 15.2)] +
             [[point(d, -limit, .001, side) for d in (11, 15.2)]], .011, "ink", 4)

        for label, d, width, height in (("star", 18.4, 3.23, 1.69), ("number", 21.38, 2.13, 1.28)):
            decal(label + "_" + tag, art[label],
                  lambda u, v: point(d + (u - .5) * side * width, (v - .5) * height / 1.32, .011, side),
                  8, 12)
    decal("port_name", art["name"],
          lambda u, v: point(1.08 + u * 1.73, -.443 + (v - .5) * .83, .008), 12, 8)

    # The first drawing station allows for the frame standing proud of the glass.
    # The clear nose is divided by two nested arches, a central teardrop
    # and five radial frames. See NASM-SI-2004-57996-028B.
    dome = Skin()
    def glazing_uv(d, a):
        _, y, z = point(d, a)
        return .5 + y / 1.85, .5 + (z - 2.88) / 1.85
    dome.grid([r[0] for r in stations[:4]], span(0, 2 * pi, 48), point, panes, glazing_uv)
    dome.finish("nose_glass", join=True)
    parts.cylinder("central_glass", .066, .009, (11.950, 0, 2.88), (1, 0, 0), material="glass")
    depth = [(r, d) for d, r, _ in stations[:4]]
    def forward(y, z):
        d, = section(depth, max(.064, sqrt(y * y + z * z)))
        return 12.003 - d, y, z + 2.88

    arches = [[point(.30, a, .004) for a in span(0, 2 * pi, 48)],
              [forward(.336 * cos(a), .336 * sin(a)) for a in span(-.39, pi + .39, 20)],
              [forward(.322 * cos(a), -.179 + .182 * sin(a)) for a in span(.18, pi - .18, 14)]]
    for side in (-1, 1):
        for theta in (.39, -.48):
            arches.append([forward(side * r * cos(theta), r * sin(theta)) for r in (.33, .42, .69, .89)])
        arches.append([forward(side * y, z) for y, z in ((.308, -.112), (.292, -.203),
                       (.259, -.333), (.212, -.54), (.154, -.744), (.107, -.85), (.067, -.884))])
    arches.append([forward(0, r) for r in (.33, .42, .69, .89)])
    line("nose_ribs", arches, .032, "alloy", 7)
    for side in (1, -1):
        decal("nose_82_" + str(side), art["number"],
              lambda u, v: point(.596 + .526 * (u - .5) * side, -.72 + (v - .5) * .31, .008, side), 6, 5)

    # Two tiers of rounded panes laid onto the compound curvature of the cockpit.
    glass = Skin()
    frames = []
    for side in (1, -1):
        for band, coords in enumerate(((.37, .85, 1.39, 1.975, 2.55), (.38, .85, 1.39, 1.975))):
            for d0, d1 in zip(coords, coords[1:]):
                lo, hi = ((.196, .570), (.617, .97))[band]
                def pane(u, v):
                    d = d0 + .036 + u * (d1 - d0 - .072) + .041 * v
                    a = lo + (hi - lo) * v + .03 * max(0, 1.2 - d)
                    return point(d, a, .018, side)
                glass.grid(span(0, 1, 3), span(0, 1, 4), pane, panes,
                           lambda u, v: ((d0 + u * (d1 - d0)) / 2.6, (.04 + v * .51 + band * .38)),
                           flip=side < 0)
                rim = [(0, .10), (.08, 0), (.5, 0), (.92, 0), (1, .10), (1, .5), (1, .9),
                       (.92, 1), (.5, 1), (.08, 1), (0, .9), (0, .5), (0, .1)]
                frames.append([pane(u, v) for u, v in rim])
        for d0, d1 in ((.37, .817), (.887, 1.345), (1.415, 1.935)):
            glass.grid(span(d0, d1, 4), span(1.03, 1.52, 5),
                       lambda x, a: point(x, a, .018, side), panes,
                       lambda x, a: (x / 2.6, .37 + .37 * a), flip=side < 0)
        for d, width, angle in ((4.95, .398, .19), (22.78, .36, .57)):
            ends = [d - width / 2, d + width / 2]
            arcs = span(angle - .144, angle + .144, 4)
            glass.grid(ends, arcs, lambda x, a: point(x, a, .012, side), panes,
                       lambda x, a: ((x - d) / width + .5, (a - angle) * 2.4 + .5), flip=side < 0)
            frames.append([point(x, a, .015, side) for x in ends for a in (arcs if x == ends[0] else arcs[::-1])]
                          + [point(ends[0], arcs[0], .015, side)])
        # Framed rescue hatch and corner paint on the nose.
        corners = [(4.57, -.02), (4.54, .01), (4.54, .45), (4.57, .48),
                   (5.35, .48), (5.38, .45), (5.38, .01), (5.35, -.02), (4.57, -.02)]
        edges = []
        for (d0, a0), (d1, a1) in zip(corners, corners[1:]):
            edges.extend(point(d0 + t * (d1 - d0), a0 + t * (a1 - a0), .006, side)
                         for t in span(0, 1, 5)[:-1])
        line("hatch_reveal_" + str(side), [edges + edges[:1]], .005, "satin", 4)
        corners = [[point(u, v, .007, side) for u, v in
                    [(d + h * .081, a), (d, a), (d, a + k * .058)]]
                   for d, h in ((4.54, 1), (5.38, -1)) for a, k in ((-.02, 1), (.48, -1))]
        line("rescue_corners_" + str(side), corners, .013, "red", 5)
    glass.finish("cockpit_glazing")
    line("window_reveals", frames, .018, "alloy", 5)
    parts.lathe("astrodome", [(.245, 0), (.237, .11), (.17, .192), (.09, .232), (0, .25)],
                (6.52, 0, 4.214), segments=16, material="glass")
    parts.cylinder("dome_lip", .272, .06, (6.52, 0, 4.201), segments=20, material="alloy")
    parts.lathe("rear_cap", [(.50, 0), (.36, .26), (.19, .39), (0, .41)],
                (-17.79, 0, 3.50), (-1, 0, 0), segments=20, material="alloy")
    for side in (1, -1):
        parts.box("tail_window_" + str(side), (.64, .04, .3), (-16.65, side * .554, 3.75),
                  direction=(0, -side * .36, 1), material="glass")


# Spanwise distance, leading and trailing stations aft, centre height, half thickness.
# The round tips taper over the last few percent of span (NACA Fig. 4).
WING = [(1.196, 8.04, 13.03, 2.85, .546), (1.48, 8.09, 12.99, 2.852, .473),
        (2.10, 8.15, 12.91, 2.878, .431), (4.31, 8.40, 12.87, 2.98, .388),
        (9.45, 9.00, 12.78, 3.188, .306), (12.94, 9.40, 12.69, 3.33, .247),
        (17.5, 9.91, 12.60, 3.544, .182), (20.56, 10.27, 12.55, 3.701, .13),
        (20.94, 10.33, 12.54, 3.72, .118), (21.21, 10.45, 12.47, 3.733, .098),
        (21.41, 10.70, 12.22, 3.74, .069), (21.5, 11.04, 11.89, 3.74, .024)]
STAB = [(.42, 23.36, 26.79, 3.832, .246), (1, 23.46, 26.76, 3.84, .217),
        (5.82, 24.58, 26.27, 3.91, .126), (6.19, 24.72, 26.21, 3.917, .098),
        (6.45, 24.94, 26.02, 3.92, .072), (6.55, 25.26, 25.75, 3.92, .029)]
# Height, leading and trailing stations aft, centreline, half thickness.
FIN = [(3.62, 17.98, 29.61, 0, .52), (4.06, 18.85, 29.40, 0, .45),
       (4.29, 20.68, 29.35, 0, .366), (4.64, 22.06, 29.26, 0, .329),
       (5.11, 23.46, 29.18, 0, .288), (5.70, 24.52, 29.06, 0, .258),
       (6.41, 25.27, 28.91, 0, .231), (7.19, 25.78, 28.76, 0, .207),
       (8.09, 26.18, 28.54, 0, .167), (8.47, 26.44, 28.41, 0, .141),
       (8.77, 26.76, 28.11, 0, .108), (8.955, 27.13, 27.78, 0, .059),
       (9., 27.33, 27.56, 0, .019)]


def foil(name, plan, side, skin, art):
    vertical = plan is FIN
    main = plan is WING
    stations = [row[0] for row in plan]
    if main:
        stations += [6.75, 10.36, 15.8, 18.95]
        stations.sort()

    def point(t, s, face=1, offset=0):
        le, te, h, half = section(plan, s)
        # Rounded lip, maximum thickness near one-third chord, thin trailing edge.
        depth = half * (2.969 * sqrt(max(t, 0)) - 1.26 * t - 3.516 * t**2 + 2.843 * t**3 - 1.036 * t**4)
        camber = .43 * half * t * (1 - t) if main else 0.
        x, h = 12 - le - t * (te - le), h + camber + face * (depth + offset)
        return (x, h, s) if vertical else (x, side * s, h)

    def uv(t, s):
        le, te, _, _ = section(plan, s)
        return t * (te - le) / 1.8, s / 2.4

    shape = Skin()
    hinge = .712 if main else .67
    t_values = [0, .007, .03, .079, .16, .25, .355, .50, .612, hinge, hinge + .006, .86, 1]
    for sign in (1, -1):
        flip = sign < 0 if vertical else sign == side
        for lo, hi, material in ((0, .16, "chrome"), (.16, hinge, skin),
                                 (hinge, hinge + .006, "ink"), (hinge + .006, 1, "satin")):
            shape.grid([t for t in t_values if lo <= t <= hi], stations,
                       lambda t, s: point(t, s, sign), material, uv, flip)
        if main:
            shape.grid([.205, .355, .50, .548], [s for s in stations if s <= 10.36],
                       lambda t, s: point(t, s, sign, .006), "satin", flip=flip)
    # Short tips are closed, and the two sides meet smoothly at the leading edge.
    shape.grid(t_values[1:-1], [-1, 1], lambda t, sign: point(t, stations[-1], sign),
               "alloy", flip=side < 0 if not vertical else True, smooth=False)
    shape.finish(name, join=True)

    if vertical:
        for face in (1, -1):
            def tail(u, v):
                z = 6.06 + 3.46 * (v - .5)
                a, b, _, _ = section(plan, z)
                t = (27.15 + 3.46 * (u - .5) * face - a) / (b - a)
                return point(t, z, face, .013)
            decal("fin_roundel_" + str(face), art["tail"], tail, 18, 20)
        return

    cuts = (2.3, 5.53, 8.43, 10.79, 12.94, 18.95, 20.56) if main else (1.04, 4.6, 5.84)
    lines = [[point(t, s, sign) for t in (hinge, .86, 1)] for s in cuts for sign in (1, -1)]
    line(name + "_separations", lines, .011, "ink", 4)
    if main:
        for idx, s in enumerate((2.32, 5.55, 8.43, 10.79, 12.94)):
            parts.box(name + "_bracket_" + str(idx), (.463, .072, .081),
                      point(.757, s, -1, .026), direction=(.14, 0, 1), material="alloy")
        # Upper left and lower right national insignia. The star points forward.
        def insignia(u, v):
            s = 16.41 + 4.62 * (.5 - u)
            a, b, _, _ = section(plan, s)
            return point((11.05 + (0.5 - v) * 2.38 - a) / (b - a), s, side, .011)
        decal(name + "_roundel", art["star"], insignia, 14, 14)


def engine(name, y, outer, skin):
    # Nacelle cuts in NASM-SI-2005-6309. The chin scoop drops below the circular cowling.
    x = 5.57 if outer else 5.01
    z = 3.03 if outer else 2.773
    front = (1, 0, 0)

    def local(u=0, v=0, w=0):
        return x + u, y + v, z + w

    # The nacelle section blends from the annular cowling to a rising tail.
    rows = [(.0, .56, .57, 0), (.067, .693, .71, -.012), (.19, .80, .85, -.034),
            (.41, .856, .954, -.067), (.62, .867, .986, -.08), (1.21, .872, .991, -.084),
            (1.55, .893, 1.013, -.085), (1.63, .842, .966, -.082),
            (1.78, .853, .96, -.08), (2.12, .855, .96, -.07)]
    if outer:
        rows += [(2.8, .76, .84, -.022), (3.51, .61, .68, .078),
                 (4.29, .427, .47, .15), (5.06, .223, .244, .183), (5.41, .053, .07, .205)]
    else:
        rows += [(3.01, .867, .976, -.098), (4.51, .82, .933, -.101),
                 (5.46, .731, .791, -.046), (6.43, .44, .53, .04), (7.04, .086, .097, .082)]

    def point(d, a, shift=0):
        ry, rz, center = section(rows, d)
        return local(-d, (ry + shift) * cos(a), center + (rz + shift) * sin(a))

    nacelle = Skin()
    for start, end, mat in ((0, .62, "satin"), (.62, 1.21, skin), (1.21, 1.55, "alloy"),
                            (1.55, 1.63, "ink"), (1.63, rows[-1][0], skin)):
        nacelle.grid([d for d, *_ in rows if start <= d <= end], span(0, 2 * pi, 28),
                     point, mat, lambda d, a: (d / 2.4, a * .855 / 1.8))
    nacelle.finish(name + "_cowling", join=True)
    line(name + "_flaps", [[point(d, a, .001) for d in (1.21, 1.55)]
                           for a in span(0, 2 * pi, 16)[:-1]], .008, "ink", 4)
    line(name + "_vents", [[point(d + .135 * f, a - f * .318, .007)
                            for f in (0, .5, 1)]
                           for a in (-.475, pi + .8)
                           for d in span(1.90, 2.59, 7)], .021, "ink", 5)
    # Scorched metal around the low exhaust slots behind the cowl gills.
    stain = Skin()
    for a0 in (-.655, pi + .655):
        for r0, r1, mat in ((.015, .67, "ink"), (.67, .79, "bronze"), (.79, 1., "satin")):
            stain.grid([r0, r1], span(0, 2 * pi, 16),
                       lambda r, a: point(3.04 + r * .334 * cos(a), a0 + r * .175 * sin(a), .019),
                       mat)
    stain.finish(name + "_exhausts")
    # Concentric shadow, cooling fins and central casting produce depth behind the prop.
    parts.lathe(name + "_intake", [(.566, .001), (.55, -.052), (.516, -.245), (0, -.245)],
                local(), front, segments=24, material="ink")
    cylinders = []
    for a in span(0, 2 * pi, 10)[:-1]:
        cylinders += [[local(-.154, r * cos(a), r * sin(a)) for r in (.175, .5)]]
    line(name + "_radial", cylinders, .065, "liner", 6)
    parts.lathe(name + "_casting", [(.245, -.239), (.225, -.083), (.153, .003), (.143, .21)],
                local(), front, segments=16, material="alloy")

    # Near-elliptical inlet at six o'clock and a bright rolled lip.
    inlet = Skin()
    def scoop(r, a):
        # The chin slopes aft below the bright annular lip.
        t = r * sin(a)
        return local(-.101 + .132 * t - .038 * t * t - .087 * (r * cos(a))**2,
                     r * .337 * cos(a), -.702 + .163 * t)
    arcs = span(0, 2 * pi, 20)
    inlet.grid([.01, 1], arcs, scoop, "ink")
    inlet.finish(name + "_scoop")
    line(name + "_inlet_lip", [[scoop(1, a) for a in arcs]], .027, "alloy", 5)

    # Broad, twisted paddle blades, dressed ends and rounded yellow tips.
    prop = Skin()
    blades = [(.112, .061, .074, .62), (.351, .081, .060, .552), (.59, .118, .045, .463),
              (1.12, .157, .036, .303), (1.61, .173, .031, .21), (1.93, .151, .024, .155),
              (2.025, .120, .020, .134), (2.086, .069, .014, .124), (2.102, .005, .004, .124)]
    stamp = Skin()
    for n in range(4):
        theta = n * pi / 2 + radians(5 if outer else -7)
        def prop_point(r, a):
            width, height, pitch = section(blades, r)
            t = width * cos(a) + .052 * (r - 1)
            h = height * sin(a)
            u = .222 + h * cos(pitch) + t * sin(pitch)
            v = t * cos(pitch) - h * sin(pitch)
            return local(u, r * cos(theta) - v * sin(theta), r * sin(theta) + v * cos(theta))
        for start, end, mat in ((.112, .351, "alloy"), (.351, 1.93, "ink"), (1.93, 2.102, "yellow")):
            prop.grid([r for r, *_ in blades if start <= r <= end], span(0, 2 * pi, 8),
                      prop_point, mat, flip=True)
        # Oval maker medallions and three yellow data lines on each paddle face.
        def front_mark(u, v):
            return prop_point(1.31 + u * .047, pi / 2 + .205 * v)
        for r0, r1, mat in ((.04, .8, "red"), (.8, 1, "ivory")):
            stamp.grid([r0, r1], span(0, 2 * pi, 10),
                       lambda r, a: Vector(front_mark(r * cos(a), r * sin(a))) + Vector((.004, 0, 0)),
                       mat, flip=True)
        for r in (.47, .499, .528):
            stamp.grid([r, r + .009], span(1.2, 1.95, 3),
                       lambda u, a: Vector(prop_point(u, a)) + Vector((.003, 0, 0)),
                       "yellow", flip=True)
    stamp.finish(name + "_data")
    prop.finish(name + "_propeller", join=True)
    parts.lathe(name + "_hub", [(.158, .046), (.173, .268), (.165, .32), (.117, .493),
                               (.063, .572), (0, .593)], local(), front, segments=18, material="chrome")


def undercarriage(tag, x, y, radius, top, warning=None):
    nose = tag == "nose"
    w = radius * .52
    center = (x, y, radius)
    # Twin rounded tires with inset, vented cast wheels.
    for side in (1, -1):
        suffix = tag + ("_l" if side > 0 else "_r")
        base = (x, y + side * (w * .65), radius)
        axis = (0, side, 0)
        tire = [(r * radius, t * w) for r, t in ((.561, -.48), (.83, -.48), (.95, -.362),
                (1, -.182), (1, .182), (.95, .362), (.83, .48), (.561, .48))]
        parts.lathe("tire_" + suffix, tire, base, axis, segments=24, closed=True, material="rubber")
        rim = [(r * radius, t * w) for r, t in ((0, -.47), (.57, -.47), (.57, .493),
               (.512, .493), (.496, .38), (.245, .38), (.188, .595), (0, .595))]
        parts.lathe("wheel_" + suffix, rim, base, axis, segments=16, material="alloy")
        holes = bmesh.new()
        for a in span(0, 2 * pi, 8)[:-1]:
            p = (x + .368 * radius * cos(a), base[1] + side * .375 * w, radius + .368 * radius * sin(a))
            parts._cyl(holes, radius * .090, .02 * w, 7, parts.frame(p, axis), cap=True)
        parts._object("wheel_ports_" + suffix, holes, "ink", Matrix())

    parts.cylinder(tag + "_axle", radius * .21, 2 * w, (x, y - w, radius), (0, 1, 0),
                   segments=12, material="alloy")
    length = top - radius
    parts.lathe(tag + "_oleo", [(.109, 0), (.109, .236), (.077, .236), (.077, .46),
                                 (.115, .46), (.115, length)], center, segments=14, material="chrome")
    for i, h in enumerate((.21, .44, length - .11)):
        parts.cylinder(tag + "_collar_" + str(i), .137, .068, (x, y, radius + h),
                       segments=12, material="alloy")
    line(tag + "_links", [[(x - .053, y, radius + .15), (x - .252, y, radius + .362),
                          (x - .059, y, radius + .61)],
                         [(x - .055, y, radius + .485), (x - .903, y, top + .043)]],
         .041 if nose else .06, "alloy", 8)
    if nose:
        # Brake and hydraulic lines visible behind the forward pair of wheels.
        line("nose_hoses", [[(x - .127, y + s * .04, top), (x - .208, y + s * .058, 1.220),
                           (x - .23, y + s * .072, .974), (x - .201, y + s * .082, .845),
                           (x - .153, y + s * .055, .708)] for s in (1, -1)], .016, "rubber", 5)
        parts.cylinder("nose_cylinder", .047, .224, (x - .155, y, .583),
                       segments=10, material="red")
    # Thin doors along either side of the gear well, silver outside with a dark reveal.
    for sign in (-1, 1):
        if nose:
            hinge, low, dx, half, dy = 1.46, 1.046, -1.25, 1.34, .505
        else:
            hinge, low, dx, half, dy = 1.97, 1.232, -.474, 1.27, .59
        door = Skin()
        for i, mat in ((1, "alloy"), (-1, "liner")):
            def point(u, v):
                return (x + dx + u * (half - .11 * v * v),
                        y + sign * (dy + .116 * v - .065 * v * v + i * .017),
                        hinge + v * (low - hinge))
            door.grid([-1, 1], [0, .4, .8, 1], point, mat, flip=sign * i < 0)
            if warning and i == 1 and sign == 1:
                def insignia(u, v):
                    return Vector(point((.5 - u) * .789, .48 + (.5 - v) * .614)) + Vector((0, .005, 0))
                decal("gear_warning", warning, insignia, 2, 4)
        door.finish(tag + "_door_" + str(sign))


def museum_display():
    """A single fixed olive silhouette, after the Dayton museum replica photo.
    The display plinth and surrounding ribs are illustrative gallery scenery."""
    with parts.assembly("little_boy"):
        parts.lathe("little_boy_shell", [(0, 0), (.21, 0), (.22, .19),
                    (.32, .63), (.375, 1.17), (.375, 2.59), (.36, 2.68),
                    (.318, 2.76), (.238, 2.814), (.144, 2.842), (0, 2.848)],
                    (2.56, 0, 2.55), (1, 0, 0), segments=36, material="olive")
        bm = bmesh.new()
        for side in (-1, 1):
            parts._box(bm, (.65, .025, .96), Matrix.Translation((2.76, side*.47, 2.55)))
            parts._box(bm, (.65, .92, .025), Matrix.Translation((2.76, 0, 2.55+side*.47)))
        for a in (pi/4, -pi/4):
            parts._box(bm, (.52, 1.31, .027),
                       Matrix.Translation((2.796, 0, 2.55)) @ Matrix.Rotation(a, 4, "X"))
        parts._object("box_tail", bm, "olive", Matrix())
        parts.box("display_stand", (1.28, .26, .535), (4, 0, 3.14), material="ink")
    with parts.assembly("fuselage"):
        bm = bmesh.new()
        for x in span(1.92, 5.88, 10):
            parts._box(bm, (.043, 2.28, .062), Matrix.Translation((x, 0, 3.37)))
            for side in (-1, 1):
                parts._box(bm, (.043, .062, 1.49), Matrix.Translation((x, side*1.107, 2.63)))
        for y in (-.81, -.6, .6, .81):
            parts._box(bm, (4.19, .038, .032), Matrix.Translation((3.9, y, 3.33)))
        parts._object("exhibit_ribs", bm, "alloy", Matrix())


def build(spec):
    museum_display()
    palette = spec["materials"]
    c = palette["clad"]
    base, normal = tiling.panel_grid("b29", "b29_clad", c["hex"], cell=(1.2, .6),
                                     seam=.006, darken=.70, rivet=.009, rivet_pitch=.05,
                                     spread=.055, cells=(2, 3), px_per_m=160)
    skin = materials.image("b29_clad", base, normal, metallic=c["metallic"], roughness=c["roughness"])
    art = markings(palette)
    with parts.assembly("fuselage", core=True):
        body(spec["from_drawing"]["body"], skin, art, glazing(palette))
        line("aerials", [[(4.29, 0, 4.17), (4.23, 0, 4.57)], [(-6.65, 0, 4.15), (-6.79, 0, 4.48)]],
             .024, "alloy")
    with parts.assembly("vertical_stabilizer"):
        foil("fin", FIN, 1, skin, art)
    with parts.assembly("nose_gear"):
        undercarriage("nose", 10.89, 0, .406, 1.48, art["warning"])
    for side, tag in ((1, "port"), (-1, "starboard")):
        with parts.assembly("wing_" + tag):
            foil("wing_" + tag, WING, side, skin, art)
        with parts.assembly("stabilizer_" + tag):
            foil("stabilizer_" + tag, STAB, side, skin, art)
        for outer in (False, True):
            name = tag + ("_outer" if outer else "_inner")
            with parts.assembly(name):
                engine(name, side * (9.45 if outer else 4.31), outer, skin)
        with parts.assembly("gear_" + tag):
            undercarriage(tag, .61, side * 4.31, .726, 2.04)
