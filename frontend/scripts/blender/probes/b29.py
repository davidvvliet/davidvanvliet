"""Smithsonian B-29, museum study. Metres, nose at +12 X, port +Y, ground Z=0."""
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
    """The viewer can change just the panes, independently of the opaque glazing aft."""
    mat = materials.get("canopy_glass")
    glass = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    glass.inputs["Alpha"].default_value = palette["canopy_glass"]["alpha"]
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = False
    return mat


def cockpit_shell(hull, stations, point, uv, skin, panes, top, bottom, limit):
    """Open frame cells in the fuselage, with a separate single-surface pane per light.

    Along the skin, d runs aft and a runs from the side up to the crown.
    Each aperture has a flush flange, raised silver bead, dark gasket and
    recessed return to the inner liner. Glass ends at the gasket.
    """
    glass = Skin()
    trim = Skin()
    tabs = Skin()
    liner = Skin()
    # All patches meet on the same set of station and angle knots. The
    # stagger at the back of the upper two rows follows NASM-SI-2005-6303.
    banks = ([.30, .50, .594, .715, .85], [.85, .985, 1.12, 1.28, 1.39],
             [1.39, 1.533, 1.68, 1.82, 1.975], [1.975, 2.117, 2.26, 2.42, 2.55])
    waist = span(4.70, 5.20, 4)
    side_angles = span(-limit, .028, 16)[:-1] + span(.028, .155, 2)[:-1]
    belt = span(.155, .36, 2)[:-1] + span(.36, .57, 2)
    tiers = (belt, span(.57, .972, 4), span(.972, pi / 2, 4))
    angles = side_angles + belt + tiers[1][1:] + tiers[2][1:]
    fore = [d for row in banks for d in row[:-1]] + [2.55, 3., 4.70]
    aft = [5.20, 5.56]

    # Fan each pane from its own centre. No backing skin crosses the opening.
    def pane(points, reverse):
        center = glass.bm.verts.new(sum((Vector(p) for p in points), Vector()) / len(points))
        verts = [glass.bm.verts.new(p) for p in points]
        if reverse:
            verts.reverse()
        for a, b in zip(verts, verts[1:] + verts[:1]):
            glass.bm.faces.new((center, a, b)).smooth = True

    glass.mats.append(panes)
    lower = [row[0] for row in stations if .3 <= row[0] <= 3] + [waist[0]]
    for side in (1, -1):
        def xyz(d, a, off=0):
            x, y, z = point(d, a, off, side)
            return x, 0. if a == pi / 2 else y, z

        def surface(ds, arcs):
            hull.grid(ds, arcs, xyz, skin, uv, flip=side < 0)
            liner.grid(ds, arcs, lambda d, a: xyz(d, a, -.052), "liner", flip=side > 0)

        def below(ds, arcs, sparse):
            # Collapse intermediate stations only below the lowest frame. The
            # first course of triangular faces retains every point on its edge.
            # This also leaves a light, regular mesh for the wheel-well cut.
            index = {d: min(sparse, key=lambda s: abs(s - d)) for d in ds}
            def axial(d, a):
                return d if a == arcs[-1] else index[d]
            hull.grid(ds, arcs, lambda d, a: xyz(axial(d, a), a), skin,
                      lambda d, a: uv(axial(d, a), a), flip=side < 0)
            liner.grid(ds, arcs, lambda d, a: xyz(axial(d, a), a, -.052), "liner", flip=side > 0)

        def aperture(ds, arcs):
            left, right = ds[0], ds[-1]
            low, high = arcs[0], arcs[-1]
            radius, _ = section(stations, (left + right) / 2)

            def rounded(margin, depth):
                # Four segments per edge. Corners use the 45-degree point
                # on the fillet and its two tangencies.
                x, y = left + margin, low + margin / radius
                w, h = right - margin, high - margin / radius
                r = .042
                q = r / radius
                k = 1 - sqrt(.5)
                return [(d, a, depth) for d, a in (
                    (x + k*r, y + k*q), (x + r, y), (ds[2], y), (w - r, y),
                    (w - k*r, y + k*q), (w, y + q), (w, arcs[2]), (w, h - q),
                    (w - k*r, h - k*q), (w - r, h), (ds[2], h), (x + r, h),
                    (x + k*r, h - k*q), (x, h - q), (x, arcs[2]), (x, y + q))]

            outer = [(d, low, 0) for d in ds[:-1]] + [(right, a, 0) for a in arcs[:-1]]
            outer += [(d, high, 0) for d in ds[:0:-1]] + [(left, a, 0) for a in arcs[:0:-1]]
            inner = [(d, a, -.052) for d, a, _ in outer]
            rim = rounded(.028, .006)
            gasket = rounded(.039, -.009)
            reveal = rounded(.035, -.052)
            for a, b, material in ((outer, rim, "chrome"), (rim, gasket, "ink"),
                                   (gasket, reveal, "satin"), (reveal, inner, "liner")):
                trim.grid(range(17), (0, 1), lambda i, j: xyz(*(a, b)[j][i % 16]),
                          material, flip=side < 0)
            pane([xyz(*v) for v in gasket], side < 0)

        for i, ds in enumerate(banks):
            for j, arcs in enumerate(tiers):
                if i == 3 and j:
                    surface(ds, arcs)
                else:
                    aperture(ds, arcs)
        below(fore, angles[:19], lower)
        surface(fore[-3:], angles[18:])
        below(waist, angles[:17], [waist[0], waist[-1]])
        aperture(waist, angles[16:21])
        surface(waist, angles[20:])
        surface(aft, angles)

        # Six small painted tabs pick out the escape pane. In the port-side
        # museum photo these sit on the metal, just outside the rubber seal.
        for d in (1.39, 1.975):
            for a in (.266, .476):
                tabs.grid([d - .007, d + .007], [a - .012, a + .012],
                          lambda u, v: xyz(u, v, .009), "red", flip=side < 0)
        for a in (belt[0], belt[-1]):
            tabs.grid([1.665, 1.702], [a - .005, a + .005],
                      lambda u, v: xyz(u, v, .009), "red", flip=side < 0)

        # Recover the original circular sampling at the rear seam.
        def angle(d, j):
            return angles[j] if d < 6 else top[j]
        hull.grid([aft[-1], 6.], range(len(angles)), lambda d, j: xyz(d, angle(d, j)),
                  skin, lambda d, j: uv(d, angle(d, j)), flip=side < 0)

    # Below the window belt the exterior and lining follow the belly contour.
    ds = lower + aft
    hull.grid(ds + [6.], bottom, point, skin, uv)
    liner.grid(ds, bottom, lambda d, a: point(d, a, -.052), "liner", flip=True)
    liner.finish("cockpit_lining", join=True)
    trim.finish("window_reveals")
    tabs.finish("escape_pane_tabs")
    glass.finish("cockpit_glazing")


def greenhouse(stations, point, panes):
    """Continuous curved nose glazing with nested arches and radial dividers."""
    dome = Skin()
    depth = [(r, d) for d, r, _ in stations[:4]]
    def forward(y, z, off=0):
        d, = section(depth, max(.064, sqrt(y * y + z * z)))
        return 12 - d + off, y, z + 2.88

    arcs = span(0, 2 * pi, 48)
    dome.grid([r[0] for r in stations[:4]], arcs, point, panes)
    dome.grid([0, .064], arcs, lambda r, a: forward(r * cos(a), r * sin(a)), panes)
    dome.finish("nose_glass", join=True)

    # The silver front flange and the olive return close the shell at the
    # leading edge of the transparent nose, with a thin rubber seating ring.
    frame = Skin()
    def rim(profile, angle):
        d, dr = profile
        _, y, z = point(.30, angle, dr)
        return 12 - d, y, z
    for a, b, material in (((.302, .005), (.282, -.009), "chrome"),
                           ((.282, -.009), (.266, -.038), "alloy"),
                           ((.266, -.038), (.252, -.051), "ink"),
                           ((.252, -.051), (.30, -.065), "liner")):
        frame.grid([a, b], arcs, rim, material, flip=True)
    frame.finish("nose_rim", join=True)

    arches = [[forward(.336 * cos(a), .336 * sin(a), .003) for a in span(-.39, pi + .39, 20)],
              [forward(.322 * cos(a), -.179 + .182 * sin(a), .003) for a in span(.18, pi - .18, 14)]]
    for side in (-1, 1):
        for theta in (.39, -.48):
            arches.append([forward(side * r * cos(theta), r * sin(theta), .003)
                           for r in (.33, .42, .69, .854)])
        arches.append([forward(side * y, z, .003) for y, z in ((.308, -.112), (.292, -.203),
                       (.259, -.333), (.212, -.54), (.154, -.744), (.107, -.85))])
    arches.append([forward(0, r, .003) for r in (.33, .42, .69, .854)])
    line("nose_ribs", arches, .032, "alloy", 7)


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
    ds = [row[0] for row in stations if row[0] >= 6.]
    hull.grid(ds, top, point, skin, uv)
    hull.grid(ds[1:], bottom, point, skin, uv)
    cockpit_shell(hull, stations, point, uv, skin, panes, top, bottom, limit)
    hull.finish("pressure_shell", join=True)

    # The ceiling follows the crown. The flat lower cheeks deliberately leave
    # a dark recess behind the rows of pressed holes in the inner sill.
    roof = Skin()
    crown = span(acos(1.13 / 1.36), pi - acos(1.13 / 1.36), 16)
    roof.grid([1.8, 6], crown, lambda x, a: (x, 1.36*cos(a), 2.79 + 1.36*sin(a)),
              skin, lambda x, a: (x / 2.4, a * .76))
    roof.finish("bay_crown")
    base, normal = tiling.panel_grid("b29", "door_skin", "#a9aa9f", cell=(.52, .416),
                                     cells=(2, 2), px_per_m=225, seam=.003, darken=.73,
                                     rivet=.008, rivet_pitch=.04, spread=.06)
    sheet = materials.image("door_skin", base, normal, metallic=.58, roughness=.38)
    for x in (1.8, 6.0):
        wall = Skin()
        def bulkhead(y, f):
            h = sqrt(1.36**2 - y**2) if f > 0 else -sqrt(1.45**2 - y**2)
            return x, y, 2.79 + h
        wall.grid(span(-1.13, 1.13, 24), [-1, 1], bulkhead, sheet,
                  lambda y, f: (y, bulkhead(y, f)[2] / .832), flip=x > 2)
        wall.finish("bulkhead_" + str(int(x)))
    for i, side in enumerate((1, -1)):
        tag = ("port", "starboard")[i]
        parts.box("bay_wall_" + tag, (4.2, .028, 1.67), (3.9, 1.144 * side, 2.712), material="liner")
        edge = span(-pi / 2 + .0015, -limit, 10)
        outer = lambda d, a: point(d, a, 0, side)
        inner = lambda d, a: point(d, a, -.045, side)
        door = Skin()
        ends = [6.014, 10.186]
        door.grid(ends, edge, outer, skin, uv, side < 0)
        door.grid(ends, edge, inner, sheet, lambda d, a: ((d-6)/1.04, (a-edge[0])*1.4/.832), side > 0)
        for a in (edge[0], edge[-1]):
            door.grid(ends, [-.045, 0], lambda d, t: point(d, a, t, side), "alloy",
                      flip=(a != edge[0]) == (side > 0))
        for d in ends:
            door.grid([-.045, 0], edge, lambda t, a: point(d, a, t, side), "alloy",
                      flip=(d == ends[0]) == (side > 0))
        # The inside of the Smithsonian doors is bright, almost flush,
        # with narrow straps around the edge and rows of rivets.
        for d in span(6.08, 10.12, 9):
            door.grid([d - .021, d + .021], edge, lambda u, a: point(u, a, -.052, side),
                      "alloy", flip=side > 0)
        for a in (edge[0] + .023, edge[-1] - .023):
            door.grid(ends, [a - .018, a + .018], lambda u, v: point(u, v, -.058, side),
                      "liner", flip=side > 0)
        with parts.assembly("bay_" + tag):
            # Meshopt recentres the mesh during quantization. Retain a
            # separate transform at the edge, independent of the leaf bounds.
            edge_pivot = (3.9, side * 1.13, 1.88)
            hinge = parts.joint("bay_" + tag, edge_pivot)
            leaf = door.finish("leaf_" + tag, edge_pivot)
            leaf.parent = hinge
            leaf.matrix_parent_inverse = hinge.matrix_world.inverted()
            straps, pins = bmesh.new(), bmesh.new()
            for d in span(6.15, 10.05, 6):
                parts._cyl(pins, .033, .19, 8, parts.frame((12 - d - .095, side * 1.118, 1.88), (1, 0, 0)))
                for delta in (-.052, .052):
                    parts._box(straps, (.047, .029, .179),
                               Matrix.Translation(point(d + delta, -limit - .065, -.06, side))
                               @ Matrix.Rotation(-side * .75, 4, 'X'))
            parts._object("hinge_castings_" + tag, straps, "liner", Matrix(), parent=hinge)
            parts._object("hinge_barrels_" + tag, pins, "alloy", Matrix(), parent=hinge, smooth=True)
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

    greenhouse(stations, point, panes)
    for side in (1, -1):
        decal("nose_82_" + str(side), art["number"],
              lambda u, v: point(.596 + .526 * (u - .5) * side, -.72 + (v - .5) * .31, .008, side), 6, 5)

    # The aft portholes lie outside the cabin modeled here.
    glass = Skin()
    frames = []
    for side in (1, -1):
        d, width, angle = 22.78, .36, .57
        ends = [d - width / 2, d + width / 2]
        arcs = span(angle - .144, angle + .144, 4)
        glass.grid(ends, arcs, lambda x, a: point(x, a, .012, side), "glass", flip=side < 0)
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
    glass.finish("aft_glazing")
    line("aft_reveals", frames, .018, "alloy", 5)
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


class GearFittings:
    """Combine fittings by finish in each of the three gear assemblies."""
    def __init__(self):
        self.meshes = {}

    def mesh(self, mat):
        if mat not in self.meshes:
            self.meshes[mat] = bmesh.new()
        return self.meshes[mat]

    def turn(self, mat, base, axis, rings, sides=12):
        bm = self.mesh(mat)
        start = len(bm.faces)
        parts._lathe(bm, rings, sides, parts.frame(base, axis))
        bm.faces.ensure_lookup_table()
        for f in bm.faces[start:]:
            # Smooth cylindrical and tapered faces, leave radial shoulders flat.
            f.normal_update()
            f.smooth = abs(f.normal.dot(Vector(axis).normalized())) < .86

    def rod(self, mat, a, b, r, sides=6, stud=False):
        d = Vector(b) - Vector(a)
        bm = self.mesh(mat)
        if stud:
            # The hidden cap sits inside its mounting face.
            _, crown = parts._lathe(bm, [(r, 0), (r, d.length)], sides, parts.frame(a, d))
            bm.faces.new(crown)
        else:
            parts._cyl(bm, r, d.length, sides, parts.frame(a, d))

    def box(self, mat, pos, size):
        parts._box(self.mesh(mat), size, Matrix.Translation(pos))

    def tube(self, mat, pts, radius, sides=5):
        parts._tube(self.mesh(mat), list(map(Vector, pts)), radius, sides)

    def bar(self, mat, pts, width, depth, normal=(0, 1, 0)):
        parts._tube(self.mesh(mat), list(map(Vector, pts)), 0, 4,
                    [(width * .5, depth * .5)] * len(pts), Vector(normal))

    def finish(self, name):
        for mat, bm in self.meshes.items():
            parts._object(name + "_" + mat, bm, mat, Matrix())


def gear_rubber():
    """One repeating atlas. Round-shouldered blocks at the nose, crossed
    channels on the mains, as in AAF manual pp.20 and 23. Both have
    raised moulding rings. Section, relief and pitch are estimates."""
    u, v = np.meshgrid((np.arange(256) + .5) / 256, (np.arange(512) + .5) / 256)
    t = v % 1 - .5
    a, b = u * 2, t * 12
    notch = np.minimum(abs((a + b) % 1 - .5), abs((a - b) % 1 - .5))
    # Offset adjacent rows by half a block on the smaller tire.
    blocks = np.hypot((a + .5 * np.round(11*t)) % 1 - .5, 11*t - np.round(11*t))
    land = np.where(v < 1, np.clip((notch - .038)*13, 0, 1), np.clip((.505 - blocks)*13, 0, 1))
    groove = (1-land) * np.clip((.18 - abs(t))*80, 0, 1)
    bead = sum(np.exp(-((abs(t)-pos)/.006)**2) for pos in (.221, .347, .374))
    shade = (1.17 - .61*groove + .21*bead - .34*abs(t))[..., None]
    base = np.array(materials.definition("rubber")[0])
    rgb = tiling.image("b29", "gear_rubber", ((base*shade)**(1/2.4)*1.055-.055).astype(np.float32), "sRGB")
    normals = tiling.relief("b29", "gear_relief", -.004*groove + .0018*bead, .177, 2.11)
    return materials.image("gear_tread", rgb, normals, metallic=.01, roughness=.56)


def gear_tire(name, base, side, radius, w, nose, rubber):
    # Smooth loaded profile, slightly compressed over its footprint. Keep
    # both diameter and axle height fixed at the existing drawing stations.
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    half = [(1, .14), (.946, .334), (.84, .458), (.714, .49), (.543, .354)]
    profile = [(r, -t) for r, t in reversed(half)] + half
    rings = parts._lathe(bm, [(radius*r, w*t) for r, t in profile], 32)
    ids = {}
    for j, ring in enumerate(rings):
        for i, vert in enumerate(ring):
            ids[vert] = (i, j)
            if side*vert.co.y > .974 * radius:
                vert.co.y = radius*side
                vert.co.z *= 1.04
    shoulder = [.043, .155, .25, .344, .464]
    for f in bm.faces:
        seam = any(ids[l.vert][0] == 0 for l in f.loops)
        for loop in f.loops:
            i, j = ids[loop.vert]
            u = (-1 if seam and i == 31 else i) / 32
            v = .5 + (1 if j >= 5 else -1) * shoulder[j - 5 if j >= 5 else 4-j]
            loop[uv].uv = (u * (15 if nose else 21), (v + int(nose)) / 2)
    parts._object(name, bm, rubber, parts.frame(base, (0, side, 0)), smooth=True)


def gear_wheel(fit, base, side, r, w, nose):
    # NASM -6303 and AAF p.20 show eight open tapered spokes on the nose.
    # The main has a brake drum and a dished, drilled wheel face (IBCC).
    axis = (0, side, 0)
    def point(radius, angle, axial):
        return (base[0]+r*radius*cos(angle), base[1]+side*w*axial, r+r*radius*sin(angle))

    def turned(mat, pairs, sides=22):
        fit.turn(mat, base, axis, [(r*rad, w*z) for rad, z in pairs], sides)

    turned("alloy", [(.487, -.395), (.558, -.405), (.568, -.345), (.568, .342),
                     (.562, .414), (.507, .414), (.478, .379), (.478, -.395)])
    if nose:
        turned("alloy", [(0, -.354), (.164, -.354), (.164, .414), (.133, .454), (0, .454)], 16)
        for phi in span(0, 2*pi, 8)[:-1]:
            a = phi + (.162 if side < 0 else 0)
            # Drafted cast webs with a narrower central waist.
            front, back = [], []
            bm = fit.mesh("satin")
            for z, row in ((.392, front), (-.304, back)):
                for rad, da in ((.144, -.354), (.415, -.114), (.487, -.16),
                                (.487, .16), (.415, .114), (.144, .354)):
                    row.append(bm.verts.new(point(rad, a+da, z)))
            faces = [front, back[::-1]]
            faces += [[front[j], front[j-1], back[j-1], back[j]] for j in range(6)]
            for verts in faces:
                bm.faces.new(verts[::-1] if side > 0 else verts)
            fit.rod("chrome", point(.376, a, .383), point(.376, a, .423), .012, 6, stud=True)
        turned("chrome", [(.129, .446), (.114, .477), (.074, .506), (0, .512)], 16)
        fit.bar("red", [point(rad, pi/2, z) for rad, z in ((.51, .42), (.575, .42), (.657, .451))],
                .019, .004)
    else:
        turned("liner", [(0, -.435), (.346, -.435), (.454, -.388), (.482, -.37),
                         (.482, .211), (0, .211)], 16)
        turned("alloy", [(.49, .282), (.431, .284), (.375, .355), (.207, .472), (0, .472)])
        turned("chrome", [(.166, .468), (.155, .506), (.095, .506), (.085, .556), (0, .556)], 12)
        turned("ink", [(.512, .416), (.496, .415), (.489, .393)])
        # The apparent ellipse of each ventilation port follows the slope of
        # the spun plate. Recessed dark centres and a narrow chamfered edge.
        for i in range(16):
            angle = pi*i/8
            p = Vector(point(.31, angle, .403))
            axis_port = (cos(angle)*.36, side, sin(angle)*.36)
            m = parts.frame(p, axis_port)
            disk = fit.mesh("ink")
            disk.faces.new([disk.verts.new(m @ Vector((.033*cos(a), .033*sin(a), .002)))
                            for a in span(0, 2*pi, 7)[:-1]])
            parts._lathe(fit.mesh("satin"), [(.037, -.003), (.032, .003)], 7, m)
        for angle in span(0, 2*pi, 10)[:-1]:
            fit.rod("chrome", point(.191, angle, .459), point(.191, angle, .552), .018, 6, stud=True)
        fit.rod("alloy", point(.011, .16, .566), point(.258, .16, .566), .014)
        fit.rod("alloy", point(.254, .16, .567), point(.254, .16, .418), .012)
        fit.rod("rubber", point(.481, pi/2, .311), point(.412, pi/2, .392), .014)


def gear_well(host, well, x0, x1, y, half, ceiling):
    """Cut through the actual skin at the sill. Bisect only the lower
    patches so the fuselage lettering, cockpit and cowling stay intact.
    The reveal follows the cut vertices, including the rising aft fairing."""
    bm = bmesh.new()
    bm.from_mesh(host.data)
    transform = host.matrix_world
    inv = transform.inverted()
    def local(v):
        p = transform @ v.co
        return p.x, p.y - y, p.z

    def inside(f):
        p = transform @ f.calc_center_median()
        return x0 < p.x < x1 and abs(p.y-y) < half and p.z < ceiling

    for axis, s in ((0, x0), (0, x1), (1, -half), (1, half)):
        targets = []
        for f in bm.faces:
            coords = [local(v) for v in f.verts]
            if (min(p[2] for p in coords) > ceiling or
                    min(p[0] for p in coords) > x1+.01 or max(p[0] for p in coords) < x0-.01 or
                    min(p[1] for p in coords) > half+.01 or max(p[1] for p in coords) < -half-.01):
                continue
            if min(p[axis] for p in coords) < s < max(p[axis] for p in coords):
                targets.append(f)
        geom = {v for f in targets for v in f.verts} | {e for f in targets for e in f.edges}
        n = Vector((int(axis==0), int(axis==1), 0))
        bmesh.ops.bisect_plane(bm, geom=list(geom)+targets, dist=1e-5,
                               plane_co=inv @ (Vector((0,y,0)) + n*s),
                               plane_no=transform.to_3x3().transposed() @ n)
    removed = {f for f in bm.faces if inside(f)}
    if not removed:
        raise ValueError("no landing gear recess cut in " + host.name)
    if well:
        rim = {e for f in removed for e in f.edges if any(g not in removed for g in e.link_faces)}
        for e in rim:
            p, q = [transform @ v.co for v in e.verts]
            a, b = p.copy(), q.copy()
            a.z = b.z = ceiling
            shell = well.mesh("liner")
            face = shell.faces.new([shell.verts.new(c) for c in (p, q, b, a)])
            face.normal_update()
            if face.normal.dot(Vector(((x0+x1)/2, y, ceiling)) - face.calc_center_median()) < 0:
                face.normal_flip()
        well.box("liner", ((x0+x1)/2, y, ceiling), (x1-x0+.012, 2*half+.014, .032))
    bmesh.ops.delete(bm, geom=list(removed), context="FACES")
    bm.to_mesh(host.data)
    bm.free()
    host.data.update()


def gear_doors(fit, tag, x0, x1, y, half, lip, ceiling, warning):
    # Curved stressed skin, edge returns, heavier doublers at the hinges.
    # The upper edge rides the actual shoulder of the nacelle or fuselage.
    nose = tag == "nose"
    for side in (-1, 1):
        door = Skin()
        us = span(0, 1, 6 if nose else 5)
        vs = [0, .21, .52, .84, 1]
        def point(u, v, t=.013):
            inset = .084*v*v
            x = x1 - u*(x1-x0) + (2*u-1)*inset
            z = section(lip, x)[0]
            free = (1.041 if nose else 1.208) + max(u-.57, 0)**2 * (.27 if nose else 1.8)
            flare = .119*v - .073*v*v if nose else .34*v - .201*v*v
            return x, y+side*(half + flare + t), z + v*(free-z)

        for t, mat in ((.013, "alloy"), (-.013, "liner")):
            door.grid(us, vs, lambda u, v: point(u, v, t), mat, flip=t*side > 0)
        for v in (0, 1):
            door.grid(us, [-.013, .013], lambda u, t: point(u, v, t), "satin", flip=side*(v-.5)<0)
        for u in (0, 1):
            door.grid([-.013, .013], vs, lambda t, v: point(u, v, t), "satin", flip=side*(u-.5)<0)
        door.finish(tag+"_door_"+str(side), join=True)
        if warning and side > 0:
            decal("gear_warning", warning,
                  lambda u, v: point(.286 + u*.427, .51+(.5-v)*.514, .019), 6, 4)
        # Turned hinge knuckles, folded stiffeners and latch cleat inside.
        for u in (.095, .49, .895):
            a = point(u-.032, .009, 0)
            b = point(u+.032, .009, 0)
            fit.rod("satin", a, b, .033, 6)
            fit.rod("alloy", point(u-.018, .009, 0), point(u+.018, .009, 0), .039, 6)
        for u in (.039, .259, .492, .745, .959):
            fit.bar("satin", [point(u, v, -.024) for v in vs], .046, .023)
        fit.bar("alloy", [point(u, .952, -.021) for u in us], .028, .019)
        # Cable running from the sprung bellcrank back into the bay.
        u = .259 if nose else .745
        q = Vector(point(u, .411, -.019))
        fit.rod("alloy", q, q+Vector((0, -.078*side, .068)), .021)
        fit.rod("ink", q+Vector((0, -.078*side, .068)),
                (q.x-.17, y+.21*side, ceiling-.013), .008, 5)
        fit.bar("satin", [point(.87, .906, -.038), point(.87, .981, -.038),
                          point(.87, .981, -.075)], .046, .021)
        for u in (.042, .952):
            for v in (.11, .88):
                fit.rod("satin", point(u, v, .011), point(u, v, .019), .011, 5, stud=True)


def gear_strut(fit, x, y, radius, offset, ceiling, nose):
    # Nose geometry from NASM -57996-028B and the Army Air Forces manual.
    # Upper strut rakes aft. Lower forging has a forward offset for the
    # steerable axle. The main carries its scissors on the trailing side.
    def c(z):
        return Vector((x + (.195*(.94-z) if nose else -.109*(z-radius)), y, z))
    def p(z, dx=0, dy=0):
        return c(z) + Vector((dx, dy, 0))
    up = c(1)-c(0)
    d = up.length
    up.normalize()
    def sleeve(mat, r, *pairs, sides=12):
        fit.turn(mat, c(0), up, [(r*scale, z*d) for z, scale in pairs], sides)

    barrel = .093 if nose else .157
    lo = .915 if nose else .906
    hi = lo + (.254 if nose else .349)
    fit.turn("alloy", (x, y-offset, radius), (0,1,0),
             [(.189*radius, 0), (.189*radius, 2*offset)])
    if nose:
        # Axle and offset fork casting clear the two turning tires.
        fit.rod("alloy", (x, y, radius), (x+.031, y, .756), .064, 12)
        fit.rod("chrome", (x, y, .539), (x+.012, y, .607), .071, 12)
        fit.bar("alloy", [(x, y, .649), (x+.087, y, .704), (x+.103, y, .79)], .085, .106)
        fit.rod("alloy", (x-.023, y, .806), (x+.277, y, .806), .041, 8)
        # Shimmy damper, banded reservoir and level cap.
        fit.turn("alloy", (x+.202, y, .785), (0,0,1),
                 [(.081,0), (.081,.034), (.068,.041), (.068,.257), (.059,.271), (0,.271)])
        fit.rod("red", (x+.202,y,.878), (x+.202,y,.949), .069, 12)
        fit.rod("chrome", (x+.202,y,1.047), (x+.202,y,1.077), .027)
        fit.tube("ink", [(x+.184,y-.058,.938), (x+.105,y-.097,.95),
                         (x+.044,y-.097,1.13), (x+.032,y-.059,1.17)], .009)
    sleeve("alloy", barrel, (radius if not nose else .759, .72), (lo-.095, .83),
           (lo-.03, .809), (lo-.027, .91), (lo+.033, .91), (lo+.033, .603))
    sleeve("chrome", barrel, (lo+.028, .613), (hi-.028, .613), sides=12)
    sleeve("alloy", barrel, (hi-.065, .6), (hi-.062, .92), (hi-.037, 1),
           (hi+.067, 1), (hi+.084, .9), (ceiling, .878), sides=12)
    for z in (hi-.055, hi+.047, hi+.188, ceiling-.112):
        width = .025 if nose else .041
        fit.rod("satin", c(z), c(z+width), barrel*1.035, 10)
    fit.rod("alloy", p(ceiling-.038, 0, -.225), p(ceiling-.038, 0, .225), barrel*.75, 10)

    # Split wishbone torque links. Lower and upper pins are concentric with
    # the sleeve lugs. The outer knee is free of the piston throughout.
    def pin(q, width, rad):
        a, b = q - Vector((0,width,0)), q + Vector((0,width,0))
        fit.rod("satin", a, b, rad, 8)
        fit.rod("chrome", a-Vector((0,.012,0)), b+Vector((0,.012,0)), .61*rad, 6)
    knee = p((lo+hi)*.5, -.267 if nose else -.399)
    joint = .035 if nose else .057
    lower, upper = p(lo, -barrel), p(hi, -1.07*barrel)
    for q in (upper, lower):
        pin(q, barrel*.83, joint)
        fit.bar("alloy", [q, q+Vector((barrel,0,0))], joint*1.64, barrel)
    pin(knee, barrel*.68, joint*.81)
    for s in (-1,1):
        for q in (lower, upper):
            arm = [q+Vector((0, s*barrel*.58,0)), knee+Vector((0,s*barrel*.289,0))]
            fit.bar("alloy", arm, joint*1.278, joint*.58)
    if not nose:
        # The pierced triangular web and its circular lightening hole
        # between the two cast ribs are particularly visible from aft.
        v = upper-knee
        across = Vector((0,1,0))
        centre = knee+v*.629
        bm = fit.mesh("satin")
        rings = []
        for outer in (True, False):
            row = []
            for i in range(12):
                a = pi*i/6
                st, sw = sin(a)/v.length, cos(a)
                # The web grows wider from its knee towards the upper pin.
                scale = .038
                if outer:
                    ends = (.35 if st > 0 else -.61) / st if abs(st) > .0001 else 1
                    sides = (.29+.629*.29)*barrel / max(.001, abs(sw)-.29*barrel*st)
                    scale = min(ends, sides)
                row.append(bm.verts.new(centre + (v*st + across*sw)*scale))
            rings.append(row)
        for i in range(12):
            bm.faces.new((rings[0][i], rings[0][i-1], rings[1][i-1], rings[1][i]))
        # Short fairing at the aft lip for the upper torque link.
        fit.box("satin", p(1.648,-.311), (.069,.212,.375))
        fit.box("alloy", p(1.842,-.231), (.236,.214,.022))
        fit.box("alloy", p(1.482,-.211), (.175,.214,.021))
        for s in (-1, 1):
            webs = fit.mesh("alloy")
            side = p(1.652,-.214,.101*s)
            corners = []
            for a in span(0,2*pi,12)[:-1]:
                rim = Vector((.123*cos(a),0,.184*sin(a)))
                factor = .92 / max(abs(cos(a)), abs(sin(a)))
                corners.append((webs.verts.new(side+rim*factor), webs.verts.new(side+rim*.61)))
            for i, (a,b) in enumerate(corners):
                c1,d1 = corners[i-1]
                webs.faces.new((a,c1,d1,b) if s > 0 else (a,b,d1,c1))
        fit.bar("alloy", [p(1.308,-.174), p(1.43,-.272), p(1.628,-.272)], .045, .072)
    # Folded two-piece drag brace, retraction jack and hinged trunnion.
    direction = -1 if nose else 1
    root = p(hi+.174, direction*barrel)
    anchor = p(ceiling-.044, direction*(1.013 if nose else 1.17))
    lug = root.lerp(anchor, .564) + Vector((0,0,.032))
    pin(root, .098, joint)
    pin(lug, .094, joint)
    fit.rod("alloy", anchor-Vector((0,.233,0)), anchor+Vector((0,.233,0)), .043, 8)
    fit.rod("alloy", root, lug, joint*.839)
    for s in (-1,1):
        fit.bar("alloy", [lug+Vector((0,.067*s,0)), anchor+Vector((0,.19*s,0))], joint*1.28, .041)
    end = p(ceiling-.042, direction*.385)
    fit.rod("chrome", lug, end, .023)
    fit.rod("satin", lug.lerp(end,.308), end, .042)
    # Brake swivel unions between the mains. The nose carries a much
    # lighter cable pair for the steering damper and switch.
    for s in (-1,1):
        a = barrel*.764*s
        path = [p(ceiling-.012, .087, a), p(hi+.15, .094, a), p(hi+.01, .094, a),
                p(lo+.122, .138, a), p(lo+.05, .133, a), p(lo-.043, .089, a)]
        if nose:
            path.append(p(.848, .045, .052*s))
        if not nose:
            path += [p(radius+.071,.077,.157*s), p(radius+.029,.024,.209*s)]
        fit.tube("rubber", path, .011 if nose else .016)
        fit.rod("alloy", path[1], path[1].lerp(path[2], .266), .019 if nose else .025, 6)


def undercarriage(tag, x, y, radius, top, warning=None):
    nose = tag == "nose"
    half = .48 if nose else .582
    x0, x1 = (x-2.50, x+.15) if nose else (x-1.157, x+1.141)
    ceiling = top + (.411 if nose else .491)
    objects = parts.collection().objects
    host = objects["pressure_shell" if nose else tag+"_inner_cowling"]
    shell = parts._host_tree(host)
    lip = [(u, shell.ray_cast(Vector((u, y+half, 0)), Vector((0,0,1)))[0].z)
           for u in span(x0, x1, 12)]
    well = GearFittings()
    gear_well(host, well, x0, x1, y, half, ceiling)
    if nose and objects.get("cockpit_lining") is not None:
        gear_well(objects["cockpit_lining"], None, x0, x1, y, half, ceiling)
    with parts.assembly(host["assembly"], core=nose):
        for a in span(x0+.09, x1-.09, 4):
            well.box("satin", (a,y,ceiling-.038), (.039,2*half,.052))
        for s in (-1,1):
            well.box("satin", ((x0+x1)/2, y+s*half*.71, ceiling-.053), (x1-x0,.044,.049))
            well.tube("alloy", [(x0+.036, y+s*.32, ceiling-.163),
                                (x0+.134, y+s*.32, ceiling-.079),
                                (x1-.037, y+s*.32, ceiling-.079)], .015)
        well.finish(tag+"_well")

    # Reuse the same tread atlas and the entire port gear on the opposite
    # engine. The two main trucks are symmetric around their own axes.
    if tag == "starboard":
        for obj in list(objects):
            if obj.get("assembly") != "gear_port":
                continue
            copy = obj.copy()
            copy.name = obj.name.replace("port", "starboard")
            copy.location.y += y*2
            objects.link(copy)
            parts._tag(copy)
        return
    rubber = gear_rubber() if nose else objects["tire_nose_l"].data.materials[0]
    # Keep the drawing's axle centre and tire diameter. Pair spacing and
    # tread width are estimates from the museum's front view (-58021-D).
    w, offset = (.273,.244) if nose else (.397,.369)
    fit = GearFittings()
    for side in (1,-1):
        base = (x, y+side*offset, radius)
        suffix = tag + ("_l" if side>0 else "_r")
        gear_tire("tire_"+suffix, base, side, radius, w, nose, rubber)
        gear_wheel(fit, base, side, radius, w, nose)
    gear_strut(fit, x, y, radius, offset, ceiling, nose)
    gear_doors(fit, tag, x0, x1, y, half, lip, ceiling, warning)
    fit.finish(tag+"_gear")


def pressed_strip(web, count, width, height, hole, xyz, flip=False):
    """Stamp a run of holes in a strip, with a rolled lip and a recessed return.
    Map one rectangle at a time so the short straight edges meet at the corners."""
    for i in range(count):
        def metal(a, k):
            u, v = cos(a), sin(a)
            # Square perimeter meets the adjacent cell at the 45 degree samples.
            r = max(abs(u), abs(v))
            if k == 0:
                return xyz((i + .5 + .5*u/r)*width, .5*height*v/r, 0)
            radius, depth = [(hole + .012, 0), (hole, .006), (hole, -.025)][k - 1]
            return xyz((i + .5)*width + radius*u, radius*v, depth)
        web.grid(span(0, 2*pi, 16), [0, 1, 2, 3], metal, 'alloy', flip=flip, smooth=False)


def gallery_bay():
    """Interior finishes estimated from NASM-SI-2009-12457. The tunnel, raised
    channels and cockpit bulkhead are fixed, independent of the moving leaves."""
    frame, primer, dark, clips = (bmesh.new() for _ in range(4))
    web = Skin()
    ribs = span(1.89, 5.91, 8)
    looms, lines, wires = [], [], []
    def box(bm, p, size):
        parts._box(bm, size, Matrix.Translation(p))

    for side in (-1, 1):
        # Polished lower sills with real openings onto the shaded liner.
        box(dark, (3.9, 1.115*side, 2.095), (4.19, .041, .35))
        pressed_strip(web, 16, .25, .28, .085,
                      lambda u, v, w: (1.9 + u, side*(1.029-w), 2.096 + v), flip=side < 0)
        for z in (1.938, 2.246, 3.397):
            box(frame, (3.9, 1.068*side, z), (4.17, .139, .03))
            box(dark, (3.9, 1.086*side, z-.023), (4.16, .084, .019))
        for z in (2.53, 2.905, 3.186):
            box(frame, (3.9, 1.115*side, z), (4.16, .046, .033))
        # The long runs bend up to meet the curve of the roof. Keep small
        # individual colour breaks visible between the polished cable clips.
        for i in range(5):
            z = 2.375 + i * .042 + (.39 if i > 2 else 0)
            y = .952*side
            run = [(1.818, y, z+.36), (2.05, y, z+.324), (2.27, y, z+.105),
                   (2.56, y, z), (4.91, y, z), (5.135+i*.035, y, z+.056),
                   (5.37+i*.035, y, z+.27), (5.55+i*.035, y, z+.31), (5.98, y, z+.31)]
            (wires if i == 1 else looms if i in (0, 4) else lines).append(run)
        for x in ribs:
            box(frame, (x, 1.068*side, 2.886), (.038, .134, 1.289))
            box(frame, (x, .997*side, 2.886), (.094, .022, 1.29))
            box(primer, (x, .97*side, 2.09), (.103, .096, .38))
            box(frame, (x, .925*side, 2.092), (.126, .024, .309))
            for z in (1.995, 2.19):
                parts._cyl(clips, .029, .021, 6, parts.frame((x, side*.923, z), (0, -side, 0)))
        for x in ribs[2:-2]:
            for z in (2.419, 2.91):
                box(clips, (x, .955*side, z), (.035, .069, .149))
        for x in (2.56, 5.241):
            box(primer, (x, .912*side, 3.11), (.308, .108, .665))
            box(dark, (x, .85*side, 3.14), (.225, .027, .215))
            for z in (3.09, 3.14, 3.19):
                box(frame, (x, .833*side, z), (.138, .013, .014))

    # Repeated crown formers and the entry rim of the overhead crew passage.
    for x in ribs:
        path = [Vector((x, 1.302*cos(a), 2.79+1.302*sin(a))) for a in span(.58, pi-.58, 12)]
        parts._tube(frame, path, None, 4, [(.045, .019)]*len(path), Vector((1, 0, 0)))
    parts.cylinder("crew_passage", .37, 4.2, (1.8, 0, 3.729), (1, 0, 0),
                   material="satin", segments=32, caps=False)
    for x in ribs[::2]:
        parts._cyl(frame, .391, .047, 24, parts.frame((x-.0235, 0, 3.729), (1, 0, 0)), cap=False)
        box(frame, (x, 0, 3.342), (.081, .085, .05))

    for x, sign in ((1.801, 1), (5.999, -1)):
        # Radial flange, green inset cover and dished centre of the bulkhead.
        for y in span(-.9, .9, 10):
            h = 2 * sqrt(1.35**2 - y*y)
            box(primer, (x+.023*sign, y, 2.78), (.05, .028, h))
        for z in (1.945, 3.254):
            box(frame, (x+.064*sign, 0, z), (.1, 2.171, .042))
        hub = (x+.04*sign, 0, 2.666)
        parts.lathe("hatch_lip", [(.519, 0), (.517, .06), (.493, .086), (.449, .086), (.439, .049)],
                    hub, (sign, 0, 0), segments=32, material="alloy")
        parts.lathe("hatch_cover", [(.45, .045), (.35, .105), (.175, .137), (0, .141)],
                    hub, (sign, 0, 0), segments=32, material="liner")
        for a in span(0, 2*pi, 20)[:-1]:
            parts._cyl(clips, .015, .016, 6, parts.frame(
                (x+sign*.124, .475*cos(a), 2.666+.475*sin(a)), (sign, 0, 0)))
        for side in (-1, 1):
            box(primer, (x+.14*sign, side*.452, 2.66), (.04, .157, .071))
        parts._cyl(dark, .155, .042, 24, parts.frame((x+sign*.156, 0, 2.666), (sign, 0, 0)))
        parts._cyl(clips, .117, .01, 24, parts.frame((x+sign*.197, 0, 2.666), (sign, 0, 0)))
        # Sill follows the lower pressure shell down to the closed door seam.
        path = [Vector((x+.041*sign, 1.365*cos(a), 2.79+1.365*sin(a))) for a in span(-2.48, -.66, 24)]
        parts._tube(frame, path, None, 4, [(.034, .033)]*len(path), Vector((1, 0, 0)))

    for x in (2.26, 5.56):
        pressed_strip(web, 8, .247, .214, .062,
                      lambda u, v, w: (x + w, -.988 + u, 3.191 + v))
        for z in (3.074, 3.305):
            box(frame, (x, 0, z), (.151, 2.048, .022))
        for side in (-1, 1):
            box(primer, (x, .903*side, 2.869), (.14, .122, .65))
            parts._tube(primer, [Vector((x, .9*side, 2.612)), Vector((x, .555*side, 3.089))], .032, 8)

    web.finish("pierced_webs", join=True)
    for label, bm, finish in (("frames", frame, "alloy"), ("channels", primer, "zinc"),
                              ("reveals", dark, "rubber"), ("fasteners", clips, "chrome")):
        parts._object("bay_" + label, bm, finish, Matrix())
    line("bay_looms", looms, .022, "rubber")
    line("bay_conduit", lines, .015, "satin")
    line("bay_cord", wires, .012, "bronze")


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
        parts.box("display_stand", (.92, .118, .461), (4, 0, 3.145), material="liner")
    with parts.assembly("bay_interior"):
        gallery_bay()



def flight_deck_atlas(palette):
    """One small atlas of period-style faces. No photograph pixels or live readings."""
    n = 112
    rgb = np.zeros((n * 5, n * 4, 3), np.float32)
    v, u = np.mgrid[0:n, 0:n]
    x, y = (u - 55.5) / 54, (v - 55.5) / 54
    r, angle = np.hypot(x, y), np.arctan2(x, y)
    rng = np.random.default_rng(1945)

    def color(name):
        return tiling.srgb(palette[name]["hex"])

    def tile(i):
        return rgb[(i // 4) * n: (i // 4 + 1) * n, (i % 4) * n: (i % 4 + 1) * n]

    # Three-by-five stencilled dial numerals, MSB first.
    digits = (31599, 11415, 29671, 29647, 23497, 31183, 31215, 29257, 31727, 31695)
    paper, ink = color("ivory"), color("ink")
    brass, enamel = color("webbing"), color("enamel")
    for i in range(8):
        face = tile(i)
        face[:] = ink + .034
        face[r < .984] = ink * .61
        rim = (r > .904) & (r < .956)
        face[rim] = (.135 + .25 * np.maximum(0, y))[rim, None]
        face[r < .864] = ink + .033
        if i == 2:  # gyro horizon
            face[(r < .69) & (y > .03)] = (.19, .36, .42)
            face[(r < .69) & (y <= .03)] = (.39, .29, .22)
            face[(r < .69) & (np.abs(y - .025) < .022)] = paper
            face[(np.abs(x) < .21) & (np.abs(y + .21) < .021)] = paper
        elif i in (1, 4, 7):
            face[(r > .736) & (r < .83) & (angle > .34) & (angle < 1.34)] = (.23, .6, .42)
            face[(r > .736) & (r < .83) & (angle > 1.37) & (angle < 1.74)] = (.89, .27, .16)
        ticks = 40 if i % 2 else 50
        angle_step = angle * ticks / (2 * pi)
        main = np.rint(angle_step).astype(int) % 5 == 0
        mask = np.abs(angle_step - np.rint(angle_step)) < np.where(main, .13, .079)
        face[mask & (r < .834) & (r > np.where(main, .677, .767))] = paper
        if i != 2:
            for k in range(ticks // 5):
                a = 10 * pi * k / ticks
                col, row = int(54 + 29 * sin(a)), int(53 + 29 * cos(a))
                for b in range(15):
                    if digits[k] & (1 << (14 - b)):
                        face[row + 4 - b // 3, col + b % 3] = paper
        if i in (3, 5):
            face[(np.abs(y + .291) < .066) & (np.abs(x) < .343)] = brass
            face[(np.abs(y + .291) < .054) & (np.abs(x) < .343) & (u % 6 < 4)] = ink
        if i != 2:
            a = (2.28, -1.7, 0, .33, -2.5, 1.39, -.63, -.3)[i]
            along, across = x * sin(a) + y * cos(a), x * cos(a) - y * sin(a)
            face[(along > -.19) & (along < .759) & (np.abs(across) < .037 - .029 * along)] = paper
        else:
            face[(np.abs(y) < .032) & (np.abs(x) < .53)] = brass
        face[r < .098] = (.157, .178, .188)
        face[r < .049] = brass
        face += (.058 * np.exp(-((y - .46 + .32 * x) / .18) ** 2))[..., None]

    for i in (8, 9, 10, 11):
        plate = tile(i)
        plate[:] = (ink + .075, color("red"), color("webbing"), ink + .045)[i - 8]
        edge = np.maximum(np.abs(x), np.abs(y))
        plate[(edge > .913) & (edge < .942)] = brass if i == 8 else paper * .8
        if i == 8:  # side console switch banks
            for cx in range(14, n, 21):
                for cy in (20, 55, 90):
                    q = np.hypot(u - cx, v - cy)
                    plate[q < 7] = color("alloy")
                    plate[q < 5] = ink
                    plate[(np.abs(u - cx) < 2) & (v > cy - 1) & (v < cy + 5)] = paper
                    plate[(np.abs(u - cx) < 7) & (np.abs(v - cy + 10) <= 1) & (u % 3 != 0)] = brass
        else:
            # Broken strokes suggest the density of type without inventing text.
            for cy in range(12, 96, 9):
                col = 11
                while col < 95:
                    width = int(rng.integers(4, 20))
                    block = plate[cy:cy + 4, col:min(102, col + width)]
                    glyph = rng.random(block.shape[:2]) > .36
                    block[glyph] = ink if i == 10 else paper
                    col += width + 3
            plate[96:101, 23:89] = ink if i == 10 else paper
            if i == 11:
                plate *= .58

    tread, wood, chart, padding = (tile(i) for i in range(12, 16))
    tread[:] = enamel * .77
    tread[(u + v) % 16 < 2] *= 1.17
    tread[(u - v) % 16 < 2] *= 1.17
    grain = tiling._noise(n, n, 1.5, 49, 300)
    wood[:] = color("leather") * (1.09 + .45 * grain[..., None])
    wood[(v % 28) == 0] *= .52
    wood *= (.58 + .42 * (1 - np.abs(x)**3))[..., None]
    wood[(u % 27 < 2) & ((v+3) % 14 < 2)] *= .43
    chart[:] = (.81, .79, .65)
    chart[(v % 14 == 0) | (u % 14 == 0)] *= .85
    chart[y < x * .41 + .19 * np.sin(4 * x)] *= (.71, .93, 1.04)
    chart[:5, :] = ink
    padding[:] = enamel * (.95 + .11 * np.cos(2 * pi * (x + y)) * np.cos(2 * pi * (x - y)))[..., None]
    # Wide skins for the instrument backplates and central pedestal. Fine
    # seams, screw heads and painted index marks cost no extra draw calls.
    vv, uu = np.mgrid[0:n, 0:2*n]
    for index in (0, 1):
        panel = rgb[4*n:, 2*n*index:2*n*(index + 1)]
        panel[:] = (.135, .161, .176)
        panel += (.033 * np.sin(.044 * uu + .019 * vv) + .021 * vv / n)[..., None]
        edge = np.minimum.reduce([uu, vv, 2*n-1-uu, n-1-vv])
        panel[edge < 4] *= .61
        panel[edge == 3] += .16
        for i in range(6, 219, 26):
            for j in (6, 105):
                screw = np.hypot(uu - i, vv - j)
                panel[screw < 2.7] = ink
                panel[(screw < 1.8) & (vv != j)] = (.58, .56, .49)
        if index == 0:
            for col in range(23, 207, 33):
                for row in (25, 55, 87):
                    panel[(np.abs(vv-row-15) < 1) & (np.abs(uu-col) < 9) & (uu % 4 != 0)] = paper * .74
        else:
            for j in (13, 43, 73, 99):
                panel[vv == j] = paper * .56
            for i in range(29, 202, 34):
                for j in (28, 58, 86):
                    q = np.hypot(uu - i, vv - j)
                    panel[q < 9] = paper * .58
                    panel[q < 7] = ink
                    panel[q < 3] = color("red") if j == 86 else brass
                    panel[(np.abs(vv-j+11) < 1) & (np.abs(uu-i) < 9) & (uu % 5 != 0)] = paper
    rgb += rng.normal(0, .003, rgb.shape[:2])[..., None]
    texture = tiling.image("b29", "b29_instruments", rgb.clip(0, 1), "sRGB")
    mat = materials.image("b29_instruments", texture, metallic=.05, roughness=.48)
    # A second set of instrument markings for the night view. The UVs are
    # shared. Keep all paper, flooring and other unlit surfaces black.
    glow = np.zeros_like(rgb)
    for i in range(8):
        mask = np.clip((tile(i).max(axis=-1)-.28)*1.55, 0, 1) * (r < .87)
        if i == 2:
            mask[(r < .68) & (tile(i).max(axis=-1) < .5)] = .075
        tint = (1, .54, .18) if i in (1, 5) else (.32, 1, .67)
        row, col = divmod(i, 4)
        glow[row*n:(row+1)*n, col*n:(col+1)*n] = mask[..., None] * np.array(tint)
    glow[4*n:] = np.clip(rgb[4*n:]- .24, 0, 1) * np.array([.25, .68, .35])
    for channel in range(3):
        light = glow[:2*n, :, channel]
        light += tiling._blur_wrap(light, 2.1) * .54
    graph = mat.node_tree
    bsdf = next(node for node in graph.nodes if node.type == "BSDF_PRINCIPLED")
    emission = graph.nodes.new("ShaderNodeTexImage")
    emission.image = tiling.image("b29", "b29_luminous", glow.clip(0, 1), "sRGB")
    graph.links.new(emission.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = .024
    return mat


def cockpit(stations, palette):
    """Forward pressure cabin. All positions estimated from Smithsonian interior views.

    NASM-SI-2009-12464 and -12500 show the pilot and copilot stations. -12465,
    -12466, -12468 and -12469 show the nose, engineer, navigator and radio areas.
    Stations use the exterior drawing's datum. Interior fittings are static.
    """
    atlas = flight_deck_atlas(palette)
    patches = Skin()
    groups = {}

    def batch(mat):
        if mat not in groups:
            groups[mat] = bmesh.new()
        return groups[mat]

    def box(mat, pos, size, tilt=0):
        m = Matrix.Translation(pos)
        if tilt:
            m = m @ Matrix.Rotation(radians(tilt), 4, "Y")
        parts._box(batch(mat), size, m)

    def pad(mat, pos, size, tilt=0):
        # Four chamfered rings make the piping and curved corners of the
        # upholstery readable at close range, without a subdivision surface.
        a, b, c = [k / 2 for k in size]
        r = min(.023, .56 * min(a, b, c))
        transform = Matrix.Translation(pos) @ Matrix.Rotation(radians(tilt), 4, "Y")
        rings = []
        for z, inset in ((-c, r * .5), (r - c, 0), (c - r, 0), (c, r * .5)):
            w, h = a - inset, b - inset
            corners = [(w, -h + r), (w, h - r), (w - r, h), (r - w, h),
                       (-w, h - r), (-w, r - h), (r - w, -h), (w - r, -h)]
            rings.append([transform @ Vector((x, y, z)) for x, y in corners])
        parts._loft(batch(mat), rings)

    def rod(mat, a, b, radius, n=8):
        delta = Vector(b) - Vector(a)
        bm = batch(mat)
        parts._cyl(bm, radius, delta.length, n, parts.frame(a, delta))
        if n >= 8:
            bm.faces.ensure_lookup_table()
            for i in range(len(bm.faces) - n - 2, len(bm.faces)):
                if len(bm.faces[i].verts) == 4:
                    bm.faces[i].smooth = True

    def pipe(mat, points, radius, n=6):
        bm = batch(mat)
        start = len(bm.faces)
        parts._tube(bm, [Vector(v) for v in points], radius, n)
        bm.faces.ensure_lookup_table()
        for k in range(start, len(bm.faces) - 2):
            bm.faces[k].smooth = True

    # Orthogonal atlas patches with half-texel margins at every tile edge.
    port, right, fore, aft, up = (Vector(v) for v in
                                  ((0, 1, 0), (0, -1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1)))

    def uv(index):
        w = 1.98 if index >= 16 else .98
        return lambda u, v: ((index % 4 + .01 + w * u) / 4, (index // 4 + .01 + .98 * v) / 5)

    def plate(index, pos, width, height, a=right, b=up):
        center = Vector(pos)
        patches.grid([0, 1], [0, 1],
                     lambda u, v: center + (u - .5) * width * a + (v - .5) * height * b,
                     atlas, uv(index), smooth=False)

    def dial(index, x, y, z, radius, sign=-1):
        # Raised instrument bezels with the atlas disk on their exposed face.
        # A separate twelve-sided face keeps the panel visible around each dial.
        rod("rubber", (x - .004 * sign, y, z), (x + .011 * sign, y, z), radius, 12)
        p = Vector((x + .0118 * sign, y, z))
        project = uv(index)
        bm = patches.bm
        if atlas not in patches.mats:
            patches.mats.append(atlas)
        rim = [(cos(a), sin(a)) for a in (2 * pi * k / 12 for k in range(12))]
        face = bm.faces.new([bm.verts.new(p + radius * Vector((0, sign * u, v))) for u, v in rim])
        for loop, (u, v) in zip(face.loops, rim):
            loop[patches.uv].uv = project(.5 + .5 * u, .5 + .5 * v)

    def knob(x, y, z, cap="rubber", r=.013):
        rod("satin", (x, y, z), (x - .034, y, z), .006, 5)
        rod(cap, (x - .025, y, z), (x - .048, y, z), r, 7)

    def rail(a, b, width, mat="interior"):
        delta = Vector(b) - Vector(a)
        parts._box(batch(mat), (width, width, delta.length),
                   parts.frame(Vector(a) + delta / 2, delta))

    def station(d, angle, offset=.077):
        radius, h = section(stations, d)
        return 12 - d, (radius - offset) * cos(angle), h + (radius - offset) * sin(angle)

    # Formers, side stringers and heating ducts follow the changing hull radius.
    # Insulated flexible lines curve above each windscreen, with lighter cuffs.
    for d in (1.39, 2.55, 3.41, 4.21, 5.48):
        pipe("interior", [station(d, a) for a in span(-.31, pi + .31, 28)], .033)
    for s in (1, -1):
        for z in (-.225, .15):
            a = z if s > 0 else pi - z
            pipe("interior", [station(d, a) for d in (.52, .85, 1.28, 1.82, 2.42, 3, 5.49)], .026)
        a = 1.20 if s == 1 else pi - 1.20
        pipe("rubber", [station(d, a, .108) for d in (1.39, 1.82, 2.42, 3, 5.49)], .041)
        angles = span(.21, 1.2, 14) if s == 1 else span(pi - .21, pi - 1.2, 14)
        pipe("leather", [station(1.39, t, .128) for t in angles], .036)
        for k in (1, 5, 9, 13):
            t = angles[k]
            rod("satin", station(1.39, t - .009, .128), station(1.39, t + .009, .128), .041)
    rod("liner", (6.45, 0, 2.79), (6.51, 0, 2.79), 1.41, 44)
    for r, mat in ((.436, "interior"), (.398, "rubber"), (.355, "enamel")):
        rod(mat, (6.49, 0, 3.61), (6.99 - r, 0, 3.61), r, 24)
    box("interior", (6.54, 0, 2.922), (.082, .605, .055))
    for z in (2.52, 2.71, 2.90):
        rod("satin", (6.6, -.22, z), (6.6, .22, z), .017)
    for s in (-1, 1):
        rail((6.595, .20 * s, 2.381), (6.595, .20 * s, 3.18), .034)
        box("enamel", (6.55, .765 * s, 2.85), (.081, .575, .86))
        plate(15, (6.592, .765 * s, 2.85), .575, .86, port)
        pipe("rubber", [(6.538, .765 * s, 3.286), (6.56, .765 * s, 3.51),
                        (6.67, .765 * s, 3.56), (7.94, .765 * s, 3.56)], .034)

    # Plywood rear deck and non-skid forward metal flooring. Each edge tucks
    # just inside the liner. The low nose platform has its own step.
    def floor(aft_d, front_d, z, mat):
        ds = sorted([front_d, aft_d] + [r[0] for r in stations if front_d < r[0] < aft_d])
        for d1, d2 in zip(ds, ds[1:]):
            def corner(d, u):
                r, h = section(stations, d)
                return 12 - d, (1 - 2 * u) * sqrt((r - .042)**2 - (z - h)**2), z
            patches.grid([0, 1], [0, 1], lambda u, v: corner(d2 + (d1 - d2) * v, u),
                         atlas, uv(mat), smooth=False)
    floor(5.53, 2.66, 2.388, 13)
    floor(2.66, 1.21, 2.388, 12)
    floor(1.21, .305, 2.245, 12)
    box("enamel", (10.794, 0, 2.316), (.031, 2.191, .158))
    for s in (-1, 1):
        box("satin", (8.399, .305 * s, 2.39), (3.68, .037, .011))
    for x in (7.32, 8.365, 9.34, 10.191):
        box("enamel", (x, 0, 2.394), (.042, 2.5, .015))

    def bucket(x, y, z, large=True):
        # Drawn-steel seat pan, rolled sides, dark arm pads, crossed fabric
        # lap belts and nickel buckle. The museum seats have exposed metal pans.
        h = .724 if large else .391
        box("enamel", (x, y, z), (.444, .453, .058))
        box("enamel", (x - .209 - h * .049, y, z + h / 2), (.052, .431, h), -6)
        pad("leather", (x - .183 - h * .049, y, z + h * .648), (.039, .365, h * .568), -6)
        if large:
            pad("rubber", (x - .238, y, z + h), (.106, .328, .143), -6)
            pad("leather", (x - .187, y, z + h), (.029, .294, .113), -6)
        for s in (-1, 1):
            a = y + s * .215
            box("enamel", (x, a, z + .064), (.45, .021, .113))
            box("satin", (x, a, z + .121), (.442, .02, .01))
            if large:
                box("interior", (x - .279, y + .16 * s, z + .388), (.028, .036, .606), -6)
                for top in (.116, .67):
                    dx = .25 + .105 * top
                    rod("satin", (x - dx, y + .16 * s, z + top),
                        (x - dx + .034, y + .16 * s, z + top), .014, 6)
                rail((x - .22, a, z + .06), (x - .22, a, z + .263), .026)
                pad("leather", (x - .03, a, z + .248), (.401, .058, .052))
            lo = z - .414
            box("satin", (x, a - s * .066, lo + .022), (.61, .048, .044))
            for t in (-1, 1):
                rail((x + t * .185, a - s * .066, lo + .029), (x, a - s * .066, z), .044)
            strap = [(x - .102, a, z + .126), (x - .079, a - s * .054, z + .132),
                     (x - .031, y + s * .117, z + .052), (x + .082, y - s * .024, z + .044)]
            parts._tube(batch("webbing"), [Vector(p) for p in strap], 0, 4,
                        section=[(.034, .004)] * 4, normal=up)
        # The identification plate follows the reclined seat back.
        slope = radians(6)
        label_height = .374 if large else .178
        depth = .209 + h * .049 + (.0273 + sin(slope) * (label_height - h / 2)) / cos(slope)
        plate(11, (x - depth, y, z + label_height), .15, .067, right, up * cos(slope) - fore * sin(slope))
        if large:
            box("interior", (x - .295, y, z + .535), (.047, .38, .036), -6)
            box("interior", (x - .266, y, z + .211), (.048, .38, .041), -6)
        box("satin", (x + .083, y, z + .057), (.064, .071, .019))
        box("rubber", (x + .079, y, z + .068), (.041, .039, .006))

    for s in (-1, 1):
        y = .655 * s
        bucket(9.86, y, 2.802)
        # Lower tier of the split windscreen. The commander's panel has the
        # full blind-flying suite, the copilot's panel leaves more empty space.
        pad("interior", (10.626, y, 3.108), (.244, .762, .379))
        # The reverse side is prominent through the nose. Stiffeners, loom
        # clamps and avionics covers are estimates from the forward photograph.
        box("enamel", (10.754, y, 3.148), (.026, .653, .217))
        for t in (-1, 1):
            box("interior", (10.778, y + t * .292, 3.14), (.039, .031, .264))
            for z in (3.07, 3.239):
                rod("satin", (10.791, y + t * .292, z), (10.804, y + t * .292, z), .009, 6)
        plate(11, (10.7684, y + s * .122, 3.141), .197, .111, port)
        for j in (0, 1):
            pipe(("rubber", "webbing")[j], [(10.766, y - s * .198, 3.21 - .06 * j),
                 (10.827, y - s * .199, 3.203 - .06 * j), (10.839, y - s * .118, 3.04 - .019 * j),
                 (10.843, y + s * .182, 2.926 - .037 * j), (10.981, .874 * s, 2.908 - .032 * j)], .016)
        box("rubber", (10.506, y, 3.108), (.021, .738, .352))
        plate(16, (10.495, y, 3.108), .736, .35)
        pad("enamel", (10.632, y, 3.307), (.278, .769, .024))
        pad("enamel", (10.605, y, 3.376), (.154, .322, .116))
        box("rubber", (10.525, y, 3.376), (.01, .308, .103))
        for i in range(3):
            dial((2, 3, 4)[i], 10.52, y + (1 - i) * .098, 3.376, .042)
        for row, count in enumerate((6, 5, 3) if s == 1 else (5, 2, 1)):
            for i in range(count):
                dy = .291 - .111 * i
                if row == 1 and s == 1:
                    dy -= .132
                if row == 2 and s == 1:
                    dy -= .293
                dial((i + 4 * row) % 8, 10.496, y + dy,
                     3.213 - .104 * row, .046 if row < 2 else .038)
        plaque_y = y + (.274 if s == 1 else -.147)
        plate(9, (10.493, plaque_y, 3.091), .125 if s == 1 else .163, .078)
        plate(11, (10.493, y - .306, 2.995), .074, .061)
        for j in range(4):
            knob(10.497, y + (.257 if s == 1 else .142) - .045 * j, 2.989,
                 "red" if j == 2 else "rubber")
        rod("satin", (10.493, y - .36, 2.914), (10.493, y + .36, 2.914), .017)

        for t in (-1, 1):
            yy = y + .151 * t
            rail((10.489, yy, 2.916), (10.441, yy, 2.603), .035, "enamel")
            box("enamel", (10.436, yy, 2.61), (.055, .149, .192), 18)
            box("rubber", (10.398, yy, 2.614), (.028, .122, .145), 18)
            rod("satin", (10.414, yy - .076, 2.54), (10.414, yy + .076, 2.54), .017)
            rail((10.718, yy, 2.389), (10.718, yy, 2.944), .035)
        # Half-wheel yoke, exposed spokes, brass-trimmed hub, column and boot.
        rod("rubber", (10.327, y, 2.384), (10.327, y, 2.49), .083, 10)
        rod("enamel", (10.327, y, 2.442), (10.268, y, 3.086), .055, 10)
        pad("liner", (10.263, y, 3.096), (.116, .123, .114))
        pad("satin", (10.263, y, 3.153), (.108, .115, .009))
        for d in (-1, 1):
            for t in (-1, 1):
                p = Vector((10.263 + d * .039, y + t * .043, 3.156))
                rod("rubber", p, p + .005 * up, .005, 5)
        # Machined Bakelite hub, inset medallion and the rounded shaft collar.
        profile = [(0, 0), (.03, 0), (.039, .005), (.05, .014), (.052, .028),
                   (.048, .062), (.041, .085), (.041, .11), (0, .11)]
        bm = batch("rubber")
        start = len(bm.faces)
        parts._lathe(bm, profile, 16, parts.frame((10.128, y, 3.078), fore))
        bm.faces.ensure_lookup_table()
        for k in range(start, len(bm.faces)):
            bm.faces[k].smooth = len(bm.faces[k].verts) == 4
        rod("webbing", (10.143, y, 3.078), (10.126, y, 3.078), .042, 18)
        rod("rubber", (10.129, y, 3.078), (10.123, y, 3.078), .037, 18)
        box("webbing", (10.122, y, 3.078), (.003, .051, .004))
        rod("webbing", (10.124, y, 3.078), (10.119, y, 3.078), .011, 10)
        rod("rubber", (10.12, y, 3.078), (10.117, y, 3.078), .008, 8)
        rod("satin", (10.291, y, 2.929), (10.29, y, 2.957), .061, 10)
        angles = span(-1.81, 1.81, 21)
        pipe("rubber", [(10.17 - .034 * cos(a), y + .207 * sin(a), 3.078 - .184 * cos(a))
                        for a in angles], .016, 7)
        rod("rubber", (10.17, y - .206, 3.078), (10.17, y + .206, 3.078), .015)
        rod("rubber", (10.169, y, 3.078), (10.136, y, 2.894), .014)
        for t in (-1, 1):
            rod("satin", (10.178, y + t * .202, 3.12), (10.178, y + t * .202, 3.132), .013)

        # Outboard quadrant with four blue handles, handwheel, side radios
        # and wiring bundles tucked below the curved sill.
        yy = 1.072 * s
        box("interior", (10.064, yy, 2.675), (1.205, .259, .579))
        plate(8, (9.803, yy, 2.967), .2, .286, right, fore)
        plate(11, (10.455, yy, 2.967), .184, .165, right, fore)
        for j in range(4):
            offset = yy + (j - 1.5) * .05
            box("rubber", (10.15, offset, 2.968), (.23, .018, .008))
            rod("interior", (10.124, offset, 2.928), (10.236, offset, 3.118), .013, 5)
            rod("sky", (10.236, offset - .02, 3.118), (10.236, offset + .02, 3.118), .025, 8)
        rod("rubber", (10.236, yy - s * .109, 2.829), (10.236, yy - s * .159, 2.829), .119, 14)
        rod("enamel", (10.236, yy - s * .14, 2.829), (10.236, yy - s * .164, 2.829), .085, 12)
        box("satin", (9.809, 1.219 * s, 3.008), (.277, .098, .178))
        for j in range(2):
            pipe(("rubber", "webbing")[j], [(9.754, 1.214 * s, 3.02),
                                            (9.587, 1.272 * s, 2.994 - j * .029),
                                            (8.828, 1.32 * s, 2.994 - j * .029),
                                            (8.45, 1.29 * s, 2.95 - j * .029)], .012)

    # Narrow pedestal between the pilots. The capped toggles are decorative.
    box("enamel", (9.85, 0, 2.618), (.815, .516, .457))
    pad("rubber", (9.85, 0, 2.863), (.835, .523, .039))
    plate(18, (9.702, 0, 2.884), .478, .291, right, fore)
    for i in range(6):
        y = .18 - .0725 * i
        for j in range(2):
            x = 9.781 - .078 * j
            rod("satin", (x, y, 2.879), (x + .006, y, 2.913), .007, 5)
            rod("red" if i in (0, 5) and j == 0 else "rubber",
                (x + .006, y, 2.905), (x + .011, y, 2.926), .011, 6)
    for side in (-1, 1):
        box("liner", (10.035, .186 * side, 2.888), (.317, .11, .014))
        for j in range(3):
            x = 10.073 + .045 * j
            rod("satin", (x, .183 * side, 2.891), (x, .183 * side, 2.899), .019, 7)
            rod("rubber", (x, .183 * side, 2.898), (x, .183 * side, 2.928), .016, 8)
    plate(9, (9.969, -.186, 2.8965), .092, .138, right, fore)
    plate(10, (9.968, .186, 2.8965), .092, .138, right, fore)
    for j in range(4):
        offset = (j - 1.5) * .062
        pad("liner", (10.052, offset, 2.89), (.24, .052, .018))
        box("ink", (10.052, offset, 2.898), (.214, .019, .008))
        x = 10.061 + (.022, .024, .009, -.014)[j]
        box("satin", (x, offset, 2.932), (.019, .011, .087), 24)
        rod("rubber", (x + .014, offset - .023, 2.968), (x + .014, offset + .023, 2.968), .022)
        rod("red" if j == 0 else "liner", (x + .014, offset - .014, 2.968),
            (x + .014, offset + .014, 2.968), .024)
    for j in range(6):
        y = (j - 2.5) * .079
        rod("satin", (9.514, y, 2.872), (9.514, y, 2.908), .013, 6)
        rod("rubber", (9.514, y, 2.908), (9.514, y, 2.926), .019, 7)

    # Low forward observer's station. The visible instrument silhouette is
    # a sealed display shape. Black pads and hoses behind the split glazing.
    bucket(10.937, 0, 2.658, False)
    pad("leather", (10.688, 0, 2.962), (.063, .398, .127), -6)
    for s in (-1, 1):
        rail((10.685, .162 * s, 2.946), (10.711, .162 * s, 2.672), .028, "interior")
    box("interior", (11.479, 0, 2.47), (.154, .136, .465), 8)
    for s in (1, -1):
        rail((11.322, s * .122, 2.247), (11.483, s * .067, 2.652), .038)
    box("rubber", (11.477, 0, 2.719), (.336, .284, .163))
    box("liner", (11.409, 0, 2.835), (.225, .242, .081))
    rod("satin", (11.485, 0, 2.78), (11.485, 0, 2.969), .098, 12)
    rod("rubber", (11.34, 0, 2.938), (11.589, 0, 2.938), .077, 12)
    plate(11, (11.307, 0, 2.72), .182, .093)
    for s in (1, -1):
        p = .875 * s
        box("interior", (11.121, p, 2.738), (.437, .094, .557))
        box("enamel", (11.121, .816 * s, 2.764), (.407, .041, .444))
        plate(8, (11.121, .794 * s, 2.762), .372, .422, fore * s)
        rail((11.001, p, 2.247), (11.001, p, 2.502), .035)
        # A pair of small caged fans on either side of the glass nose.
        axis = Vector((-.81, -.45 * s, .36)).normalized()
        center = Vector((11.471, .52 * s, 3.115))
        a = axis.cross(up).normalized()
        b = axis.cross(a)
        rail((11.277, .872 * s, 3.014), center + axis * -.049, .024)
        rod("enamel", center - axis * .077, center + axis * .039, .029)
        for rad in (.058, .104):
            pipe("enamel", [center + (a * cos(t) + b * sin(t)) * rad for t in span(0, 2 * pi, 16)], .006, 5)
        for t in span(0, pi, 7)[:-1]:
            spoke = (a * cos(t) + b * sin(t)) * .105
            rod("satin", center - spoke, center + spoke, .0035, 4)
        for j in range(3):
            t = 2 * pi * j / 3
            p = center - axis * .017
            rod("liner", p, p + (a * cos(t) + b * sin(t)) * .081, .017, 5)
        pipe("leather", [(11.228, .872 * s, 2.832), (11.361, .708 * s, 2.697),
                         (11.454, .48 * s, 2.617), (11.498, .129 * s, 2.708)], .016)

    # Aft-facing engineer's station on the starboard side, with a bank of
    # four-engine gauges and a projecting quadrant. Port chart desk faces
    # outboard. Both areas can be glimpsed through the smaller waist windows.
    box("interior", (6.871, -.738, 3.007), (.312, .776, 1.191))
    box("rubber", (7.036, -.736, 3.178), (.04, .776, .729))
    for j in range(5):
        for k in range(4):
            dial((j * 3 + k) % 8, 7.057, -.966 + .116 * j, 3.439 - .124 * k, .051, 1)
    plate(8, (7.058, -.737, 2.933), .563, .146, port)
    plate(11, (7.0575, -.379, 3.18), .101, .496, port)
    box("enamel", (7.192, -.738, 2.824), (.328, .815, .092))
    rod("interior", (7.284, -1.013, 2.813), (7.284, -.642, 2.813), .156, 14)
    for k in range(4):
        y = -.942 + k * .075
        rod("rubber", (7.285, y, 2.934), (7.358, y, 3.047), .012, 5)
        rod("webbing", (7.358, y - .025, 3.047), (7.358, y + .025, 3.047), .023)
    # Tube-frame stools. The padded backs point towards the station behind.
    for p, facing in (((7.791, -.731, 2.816), aft), ((7.519, .524, 2.816), port)):
        c = Vector(p)
        cross = facing.cross(up)
        pad("leather", c, (.393, .405, .087))
        for s in (-1, 1):
            for t in (-1, 1):
                rail(c + Vector((s * .18, t * .17, -.429)), c + Vector((s * .138, t * .139, -.034)), .029, "rubber")
            rail(c - facing * .18 + cross * s * .14, c - facing * .22 + cross * s * .14 + up * .352, .027, "rubber")
        pad("webbing", c - facing * .22 + up * .324, (.061, .361, .145) if facing == aft else (.35, .067, .144))
    box("interior", (7.743, 1.058, 2.962), (1.719, .513, .067))
    plate(13, (7.743, 1.058, 2.997), 1.69, .495, fore, port)
    plate(14, (7.546, 1.04, 3.002), .533, .362, fore, port)
    for x in (7.031, 8.415):
        for y in (.878, 1.199):
            rail((x, y, 2.389), (x, y, 2.961), .041)
    # Radios, desk lamp, wiring and a rack of switch panels.
    for j in range(3):
        z = 3.118 + j * .180
        box("liner", (8.303, .978, z), (.428, .307, .188))
        plate(8, (8.303, .823, z), .391, .153, fore)
        for x in (8.19, 8.407):
            rod("rubber", (x, .83, z), (x, .791, z), .029)
    pipe("rubber", [(7.779, 1.193, 2.991), (7.779, 1.193, 3.341),
                    (7.707, 1.142, 3.399), (7.61, 1.034, 3.371)], .015)
    rod("enamel", (7.61, 1.034, 3.373), (7.606, 1.034, 3.31), .046)
    rod("ivory", (7.606, 1.034, 3.31), (7.606, 1.034, 3.303), .038)
    for s in (-1, 1):
        box("liner", (8.975, s * 1.116, 2.906), (.435, .221, .931))
        for k in range(4):
            z = 2.584 + k * .235
            box("rubber", (8.975, .989 * s, z), (.401, .066, .182))
            plate(8, (8.975, .9545 * s, z), .378, .167, fore * s)
            plate(11, (9.194, s * 1.106, z), .184, .123, port)
        pipe("webbing", [(9.18, 1.185 * s, 2.925), (8.935, 1.126 * s, 3.36),
                         (8.316, 1.117 * s, 3.537), (7.022, 1.106 * s, 3.575)], .019)

    # Straps and tube braces on the stools. Instruments on the aft wall
    # share the pilots' dial atlas, so the crew view needs no extra material.
    for x, y, heading in ((7.791, -.731, aft), (7.519, .524, port)):
        center = Vector((x, y, 2.816))
        cross = heading.cross(up)
        for s in (-1, 1):
            edge = center + cross * (.176*s)
            strap = [edge - .117*heading + .02*up, edge - .076*heading + .062*up,
                     center + cross*(.077*s) + .063*up, center + heading*(.074*s) + .053*up]
            parts._tube(batch("webbing"), strap, 0, 4, section=[(.023, .004)]*4, normal=up)
            for t in (-1, 1):
                box("rubber", (x + t*.18, y + s*.17, 2.407), (.078, .078, .034))
        box("alloy", (x, y, 2.879), (.064, .039, .019))
        for sign in (-1, 1):
            rod("satin", (x-.16, y+sign*.16, 2.554), (x+.16, y+sign*.16, 2.554), .011, 6)
    for s in (-1, 1):
        for j in range(3):
            h = 3.55+.044*j
            pipe(("rubber", "webbing", "rubber")[j], [(6.56, s*.515, h-.29), (6.647, s*.515, h-.149),
                 (6.674, s*.59, h), (6.853, s*.725, h), (7.735, s*.78, h), (8.853, s*.841, h-.039),
                 (9.03, s*.948, h-.13)], .017, 5)
        for x in (6.91, 7.679, 8.454):
            y = s*(.729 + (x-6.91)*.058)
            box("liner", (x, y, 3.61), (.039, .103, .195))
    box("enamel", (6.683, .574, 3.126), (.205, .685, .654))
    plate(8, (6.787, .574, 3.135), .639, .519, port)
    for j in range(4):
        dial((j+4)%8, 6.789, .36 + .141*j, 3.282, .058, 1)
    for y in (-.34, .34):
        rod("alloy", (6.545, y, 3.603), (6.679, y, 3.603), .041)
        box("interior", (6.679, y, 3.609), (.039, .057, .184))
    plate(9, (6.637, 0, 3.444), .173, .057, port)
    with parts.assembly("flight_deck"):
        for mat, bm in groups.items():
            parts._object("cabin_" + mat, bm, mat, Matrix())
        patches.finish("cabin_instruments")


def cabin_shade(palette):
    """Bake local occlusion into a small ramp for each cabin colour. The
    instrument art keeps its own UVs. No live shadow pass in the viewer."""
    from mathutils.bvhtree import BVHTree

    deck = [o for o in parts.meshes(parts.collection().objects) if o.get("assembly") == "flight_deck"]
    points, faces = [], []
    for obj in deck:
        m = obj.data
        base = len(points)
        points.extend(obj.matrix_world @ v.co for v in m.vertices)
        faces.extend([base+i for i in face.vertices] for face in m.polygons)
    bvh = BVHTree.FromPolygons(points, faces)
    plain = [o for o in deck if not o.data.uv_layers]
    colors = sorted({o.data.materials[0].name for o in plain})
    # Each horizontal strip has padding on both sides. The middle of the
    # strip samples a single finish, from deep recesses to an exposed face.
    tones = np.array([tiling.srgb(palette[c]["hex"]) for c in colors])
    ramp = tones[:, None, :] * np.linspace(.17, 1, 64)[None, :, None]
    image = tiling.image("b29", "cabin_tones", np.repeat(ramp, 32, 0).astype(np.float32), "sRGB")
    matte = materials.image("cabin_tones", image, metallic=.13, roughness=.48)
    count = 16
    directions = []
    for i in range(count):
        a = 2.39996 * i
        r = sqrt((i+.5)/count)
        directions.append(Vector((r*cos(a), r*sin(a), sqrt(1-r*r))))
    for obj in plain:
        mesh = obj.data
        name = mesh.materials[0].name
        v = (colors.index(name) + .5) / len(colors)
        mesh.materials[0] = matte
        uv = mesh.uv_layers.new().data
        for face in mesh.polygons:
            n = face.normal
            rot = Vector((0, 0, 1)).rotation_difference(n)
            rays = [rot @ r for r in directions]
            for j in face.loop_indices:
                p = mesh.vertices[mesh.loops[j].vertex_index].co.lerp(face.center, .12)
                origin = obj.matrix_world @ (p + .002 * n)
                occlusion = 0
                for ray in rays:
                    dist = bvh.ray_cast(origin, ray, .32)[3]
                    if dist is not None:
                        occlusion += 1 - dist / .32
                # Lower side panels are in the shade of the window ledge.
                light = min(.95, max(.1, .80 + .34*(p.z-3) - .86*occlusion/count))
                uv[j].uv = (light, v)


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
    cockpit(spec["from_drawing"]["body"], palette)
    cabin_shade(palette)
