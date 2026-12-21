# Sony KV-1310 Trinitron (1968). Built from lib/parts in metres; every number comes from
# specs/kv1310.json (with its source) or is marked here as estimated.
# Frame: z up, feet on z = 0, centred in x; the screen faces -y (the viewer's front), so the
# viewer's left is -x: the screen sits on -x, the control column on +x.
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from lib import materials, parts, textures, tiling

SPEC = [None]
ANIM = {}
HERE = os.path.dirname(os.path.abspath(__file__))
LABELS = os.path.join(HERE, "..", "refs", "kv1310", "labels")
TEX = os.path.join(HERE, "..", "out", "kv1310", "textures")


# --- shape helpers ------------------------------------------------------------------------

def _solid(name, verts, faces, material):
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in verts]
    for f in faces:
        bm.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    return parts._object(name, bm, material, Matrix(), None)


def rrect(w, h, r, n=5):
    """Rounded rectangle (u, v) points, counter-clockwise, centred; 4 * (n + 1) points."""
    pts = []
    for cu, cv, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90),
                       (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cu + r * math.cos(a), cv + r * math.sin(a)))
    return pts


def ring(name, outer, inner, cx, cz, y_front, y_back, material, inner_back=None):
    """A frame facing -y: outer and inner outlines (same point count) from y_front back to
    y_back; the hole's wall runs back to `inner_back` (default y_back)."""
    n = len(outer)
    ib = y_back if inner_back is None else inner_back
    P = lambda uv, y: (cx + uv[0], y, cz + uv[1])
    verts = [P(p, y_front) for p in outer] + [P(p, y_front) for p in inner] + \
            [P(p, y_back) for p in outer] + [P(p, ib) for p in inner]
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces += [(i, j, n + j, n + i), (2 * n + i, 2 * n + j, j, i),
                  (n + i, n + j, 3 * n + j, 3 * n + i), (3 * n + i, 3 * n + j, 2 * n + j, 2 * n + i)]
    return _solid(name, verts, faces, material)


def plate(name, outline, cx, cz, y_front, y_back, material):
    """A solid from a front outline [(u, v)] (u along x, v along z), y_front..y_back."""
    n = len(outline)
    verts = [(cx + u, y_front, cz + v) for u, v in outline] + [(cx + u, y_back, cz + v) for u, v in outline]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return _solid(name, verts, faces, material)


def cyl_y(name, r, x, z, y_front, y_back, material, segments=32):
    """A cylinder along y from y_front back to y_back."""
    # Small rolled lip on the front of each control, estimated from the highlight
    # in kahaku_00063. The face and its lettering stay on the same plane.
    if name.startswith(("dial_", "knob_", "power_knob")):
        depth = y_back - y_front
        b = min(0.00065, depth / 4, r / 9)
        return parts.lathe(name, [(0, 0), (r-b, 0), (r-0.29*b, 0.29*b), (r, b),
                                  (r, depth-b), (r-b, depth), (0, depth)],
                           location=(x, y_front, z), direction=(0, 1, 0), segments=segments, material=material)
    return parts.cylinder(name, r, y_back - y_front, location=(x, y_front, z), direction=(0, 1, 0),
                          segments=segments, material=material)


# --- the front, from the rectified photo (mm from the front's top-left, u right, v down) ---

class Front:
    def __init__(self, spec):
        P = spec["from_photos"]
        E = {k: v["value"] for k, v in spec["estimates"].items()}
        D = {k: v["value"] for k, v in spec["dimensions"].items()}
        self.L = P["layout"]["value"]
        self.W = D["cabinet_width"]
        self.H = P["front_height"]["value"] / 1000
        self.feet = E["feet"]
        self.depth = D["cabinet_depth"]
        # The channel grip stands ~14 mm ahead of the wood's front edge (photo); the overall depth runs
        # from the knobs' fronts to the back cover (spec cabinet_depth).
        self.y_front = -self.depth / 2 + .014
        self.wall, self.recess = E["wall"], E["panel_recess"]
        self.sleeve_back = self.y_front + E["sleeve_depth"]
        self.radius = E["tube"]["face_radius_x"]
        self.detail = E["trim_detail"]

    def glass_y(self, u):
        return self.y_front + self.recess + 0.004 + self.radius - math.sqrt(self.radius**2 - u**2)

    def x(self, u):
        return -self.W / 2 + u / 1000

    def z(self, v):
        return self.feet + self.H - v / 1000

    def box(self, r):
        """(cx, cz, w, h) of a [u0, v0, u1, v1] rectangle."""
        u0, v0, u1, v1 = r
        return self.x((u0 + u1) / 2), self.z((v0 + v1) / 2), (u1 - u0) / 1000, (v1 - v0) / 1000


def soften(obj, radius):
    """Estimated eased edges on the joinery and pressed controls."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=radius, segments=3, affect="EDGES",
                    clamp_overlap=True)
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def cabinet(F):
    """Four mitred panels. Fold a single cut of veneer round the two upper
    corners and down both sides. Map the narrow edge strips separately."""
    W, H, t, z0 = F.W, F.H, F.wall, F.feet
    y0, y1 = F.y_front, F.sleeve_back
    opt = SPEC[0]["estimates"]["sleeve_finish"]["value"]
    r, b = opt["corner"], opt["edge"]
    margin = y1-y0+2*t
    mat = walnut(SPEC[0], 2*(W+H), margin)
    # Local s runs with the grain, d into the timber. Each end finishes
    # on the diagonal mitre plane. Split the curved outside edge at 45°.
    panels = [
        ("top", W, lambda s, d: (s, z0+H-d)),
        ("right", H, lambda s, d: (W/2-d, z0+H/2-s)),
        ("bottom", W, lambda s, d: (-s, z0+d)),
        ("left", H, lambda s, d: (-W/2+d, z0+H/2+s)),
    ]
    start = 0
    with parts.assembly("cabinet", core=True):
        for name, length, xz in panels:
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            coords, rows = {}, []
            # Rolled front and rear edges, followed by the inside reveal.
            for y, d, v in ((y0,t,0), (y0,b,t-b), (y0+.29*b,.29*b,t), (y0+b,0,t+b),
                            (y1-b,0,margin-t-b), (y1-.29*b,.29*b,margin-t),
                            (y1,b,margin-t+b), (y1,t,margin)):
                radius = max(.00035, r-d)
                row = []
                for sign in (-1, 1):
                    for k in ((3,2,1,0) if sign < 0 else (0,1,2,3)):
                        a = k*math.pi/12
                        s = sign*(length/2 - d - radius*(1-math.sin(a)))
                        x, z = xz(s, d+radius*(1-math.cos(a)))
                        vertex = bm.verts.new((x, y, z))
                        row.append(vertex)
                        coords[vertex] = ((start + length/2 + s) / (2*(W+H)), v/margin)
                rows.append(row)

            def face(points):
                for loop in bm.faces.new(points).loops:
                    loop[uv].uv = coords[loop.vert]

            for row, nxt in zip(rows, rows[1:]+rows[:1]):
                for i in range(len(row)-1):
                    face([row[i], row[i+1], nxt[i+1], nxt[i]])
            for end in (0, -1):
                face([row[end] for row in rows])
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            parts._object("sleeve_"+name, bm, mat, Matrix())
            start += length

    with parts.assembly("feet"):
        for sx in (-1, 1):
            for sy, yy in (("front", y0 + 0.03), ("back", y1 - 0.03)):
                parts.box(f"foot_{sy}_{'l' if sx < 0 else 'r'}", (0.03, 0.02, z0),
                          location=(sx * (W / 2 - 0.035), yy, z0 / 2), material="knob_black")


def bezel_shell(F):
    """Profile a rolled reveal between the flat fascia and the cylindrical glass.
    Subdivide even the straight edges so the lip follows the tube across its width.
    The old straight wall cut through the glass in the centre and left the ends open.
    Section depths and return radii are estimates from the museum highlights.
    """
    bx, bz, bw, bh = F.box(F.L["bezel"])
    sx, sz, sw, sh = F.box(F.L["screen_opening"])
    r = F.L["screen_corner_r"] / 1000
    y = F.y_front + F.recess
    verts, faces = [], []

    def loop(x, z, w, h, radius, depth):
        outline = rrect(w, h, radius, n=8)
        for i, (u, v) in enumerate(outline):
            b = outline[(i + 1) % len(outline)][0]
            steps = 32 if abs(b - u) > w / 2 else 1
            for j in range(steps):
                dx = u + (b - u) * j / steps
                verts.append((x + dx, depth(dx), z + v))

    loop(bx, bz, bw, bh, .003, lambda u: y + .004)
    n = len(verts)
    loop(bx, bz, bw, bh, .003, lambda u: y - .0037)
    loop(bx, bz, bw - .005, bh - .005, .002, lambda u: y - .004)
    for border, advance in ((.009, -.004), (.0055, -.0036), (.003, -.0025), (.001, -.0004)):
        loop(sx, sz, sw + 2*border, sh + 2*border, r + border, lambda u: y + advance)
    loop(sx, sz, sw, sh, r, lambda u: F.glass_y(u) - .0013)
    loop(sx, sz, sw, sh, r, lambda u: F.glass_y(u) - .00012)
    # Beneath the hidden margin of the glass, return the lip to the fascia.
    loop(sx, sz, sw + .010, sh + .010, r + .005, lambda u: F.glass_y(u) - .00012)
    for i in range(len(verts)):
        j = i - i % n + (i + 1) % n
        faces.append((i, j, (j + n) % len(verts), (i + n) % len(verts)))
    shell = _solid("bezel", verts, faces, "bezel_black")
    shell.data.shade_smooth()
    shell.data.set_sharp_from_angle(angle=math.radians(33))


def front_panel(F):
    L = F.L
    yf = F.y_front
    tw = L["trim_width"] / 1000
    cx, cz, w, h = F.box(L["trim_outer"])
    with parts.assembly("trim"):
        # Silver frame inside the wood's front edge, 2 mm back from it.
        ring("trim", rrect(w, h, 0.002), rrect(w - 2 * tw, h - 2 * tw, 0.001),
             cx, cz, yf + 0.002, yf + 0.012, "trim_silver")
    ip = F.recess
    bx, bz, bw, bh = F.box(L["bezel"])
    with parts.assembly("front_panel"):
        # Black panel behind the trim, with the bezel's opening.
        outer = rrect(w - 2 * tw, h - 2 * tw, 0.001)
        inner = [(u + bx - cx, v + bz - cz) for u, v in rrect(bw, bh, 0.003)]
        ring("front_panel", outer, inner, cx, cz, yf + ip, yf + ip + 0.004, "panel_black")
    sx, sz, sw, sh = F.box(L["screen_opening"])
    r = L["screen_corner_r"] / 1000
    with parts.assembly("bezel"):
        bezel_shell(F)
        rail = F.detail["rail"]
        ring("bezel_edge", rrect(bw, bh, .003), rrect(bw - 2*rail, bh - 2*rail, .0015),
             bx, bz, yf + ip - .00455, yf + ip - .0034, "trim_silver")
        px, pz, pw, ph = F.box(L["sony_plate"])
        parts.box("sony_plate", (pw, 0.0015, ph), location=(px, yf + ip - 0.0047, pz), material="bezel_black")
    with parts.assembly("control_column"):
        cxx, czz, cw, ch = F.box(L["column"])
        parts.box("column", (cw, 0.004, ch), location=(cxx, yf + ip - 0.002, czz), material="bezel_black")
        ring("control_rails", rrect(cw - .004, ch - .004, .001),
             rrect(cw - .004 - 2*rail, ch - .004 - 2*rail, .0005),
             cxx, czz, yf + ip - .0063, yf + ip - .0039, "trim_silver")
        for nm, key, mat in (("speaker", "speaker", "speaker_grille"), ("badge", "badge", "bezel_black"),
                             ("control_plate", "control_plate", "control_plate")):
            qx, qz, qw, qh = F.box(L[key])
            parts.box(nm, (qw, 0.002, qh), location=(qx, yf + ip - 0.005, qz), material=mat)
        qx, qz, qw, qh = F.box(L["color_plate"])
        parts.box("color_plate", (qw, 0.001, qh), location=(qx, yf + ip - 0.0065, qz), material="bezel_black")
        u, top, bottom = F.detail["dial_index"]
        plate("channel_index", [(-.0012,.003), (.0012,.003), (.0007,-.003), (-.0007,-.003)],
              F.x(u), F.z((top+bottom)/2), yf + ip - .0066, yf + ip - .006, "bezel_black")
        x, z, w, _ = F.box(L["speaker"])
        for edge in ("speaker", "badge"):
            parts.box(edge + "_rail", (w, .00065, .00115),
                      (x, yf + ip - .00632, F.z(L[edge][3])), material="trim_silver")
    with parts.assembly("channel_dial"):
        du, dv = L["dial_centre"]
        x, z, R = F.x(du), F.z(dv), L["dial_r"] / 1000
        y = yf + ip - .006
        cyl_y("dial_ring", R, x, z, y - .005, y, "trim_silver", 64)
        cyl_y("dial_face", R * .86, x, z, y - .006, y - .005, "knob_black", 64)
        hub = R * F.detail["hub_radius_fraction"]
        cyl_y("dial_hub", hub, x, z, y - .011, y - .006, "trim_silver", 48)
        cyl_y("dial_hub_inset", hub - .0017, x, z, y - .0114, y - .011, "control_plate", 48)
        grip = parts.box("dial_grip", (.0055, .010, R * 1.92), location=(x, y - .011, z),
                         material="trim_silver")
        soften(grip, .0009).rotation_euler = (0, math.radians(-30), 0)
    with parts.assembly("knobs"):
        kr = L["knob_d"] / 2000
        y = yf + ip
        for i, (u, v) in enumerate([(u, L["knob_v"]) for u in L["knobs_u"]] + [L["power_knob"]]):
            x, z = F.x(u), F.z(v)
            red = i in (0, 1, 4)
            name = "power_knob" if i == 4 else f"knob_{i + 1}"
            cyl_y(name + "_collar", kr*.88, x, z, y - .002, y, "trim_silver")
            cyl_y(name + "_shaft", kr*.62, x, z, y - .008, y - .002, "gun_metal")
            cyl_y(name, kr, x, z, y - .016, y - .008, "knob_black")
            cyl_y(name + "_lip", kr, x, z, y - .017, y - .016, "trim_silver")
            cyl_y(name + "_ring", kr*.93, x, z, y - .0176, y - .017,
                  "knob_red" if red else "knob_black")
            if red:
                cyl_y(name + "_cap", kr*.64, x, z, y - .018, y - .0176, "trim_silver")
        for i, (ju, jv) in enumerate(L["jacks"]):
            x, z = F.x(ju), F.z(jv)
            parts.lathe(f"jack_{i + 1}", [(.0023, 0), (.00245, -.0018), (.0034, -.002),
                        (.0039, -.00155), (.0039, 0)], location=(x, y, z), closed=True,
                        direction=(0, 1, 0), material="trim_silver", segments=28)
            cyl_y(f"socket_{i+1}", .0023, x, z, y - .0002, y, "vent_shadow", 24)


def screen(F):
    """The tube's faceplate as seen through the bezel: cylindrical, straight top to bottom and
    bowed side to side (ohkoshi_1973). Its radius is estimated."""
    L = F.L
    sx, sz, sw, sh = F.box(L["screen_opening"])
    w, h = sw + 0.016, sh + 0.016
    n = 64
    with parts.assembly("screen", inside=True):
        verts = []
        for dy in (0.0, 0.010):
            for i in range(n + 1):
                u = -w / 2 + w * i / n
                for zz in (sz - h / 2, sz + h / 2):
                    verts.append((sx + u, F.glass_y(u) + dy, zz))

        def V(t, i, top):
            return t * (n + 1) * 2 + i * 2 + top
        faces = []
        for i in range(n):
            faces.append((V(0, i, 0), V(0, i, 1), V(0, i + 1, 1), V(0, i + 1, 0)))
            faces.append((V(1, i, 0), V(1, i + 1, 0), V(1, i + 1, 1), V(1, i, 1)))
            faces.append((V(0, i, 1), V(1, i, 1), V(1, i + 1, 1), V(0, i + 1, 1)))
            faces.append((V(0, i, 0), V(0, i + 1, 0), V(1, i + 1, 0), V(1, i, 0)))
        faces.append((V(0, 0, 0), V(1, 0, 0), V(1, 0, 1), V(0, 0, 1)))
        faces.append((V(0, n, 0), V(0, n, 1), V(1, n, 1), V(1, n, 0)))
        glass = _solid("faceplate", verts, faces, "screen_glass")
        # Front UV in visible screen coordinates, shared by the off glass and viewer signal.
        uv = glass.data.uv_layers.new(name="UVMap")
        for loop in glass.data.loops:
            p = glass.data.vertices[loop.vertex_index].co
            uv.data[loop.index].uv = (.5 + (p.x - sx) / w, .5 + (p.z - sz) / h)
        # Smoked phosphor, dark gasket spill and a very soft top-edge reflection.
        # Shading estimated from the museum photograph, generated here from scratch.
        m = SPEC[0]["materials"]["screen_glass"]
        a, b = np.meshgrid(np.linspace(-w/sw, w/sw, 512), np.linspace(-h/sh, h/sh, 384))
        edge = (abs(a)**14 + abs(b)**14)**(1/14)
        falloff = .98 - .21*edge**2 - .40*np.minimum(edge,1)**22 + .11*b
        sheen = .18*np.exp(-((b-.982)/.025)**2) * (1 - a*a)
        rgb = tiling.srgb(m["hex"]) * (falloff + sheen)[...,None]
        tint = tiling.image("kv1310", "smoked_glass", np.clip(rgb, 0, 1).astype(np.float32), "sRGB")
        glass.material_slots[0].material = materials.image("crt_face", tint, metallic=.08, roughness=m["roughness"])
        # Blend the reflection across the cylinder, keeping the faceplate edges sharp.
        glass.data.shade_smooth()
        glass.data.set_sharp_from_angle(angle=math.radians(35))


def handle(F, spec):
    """Silver inset in a black grip with a collar around each post."""
    P = spec["from_photos"]["handle"]["value"]
    hh = spec["estimates"]["handle_height"]["value"]
    L = P["length"] / 1000
    top = F.feet + F.H
    y = F.y_front + P["from_front"] * (F.sleeve_back - F.y_front)
    with parts.assembly("handle"):
        # The top views show wood between the two feet. The dark band
        # below the bar is its shadow, not a second full-width rail.
        soften(parts.box("handle_bar", (L, .023, .012), location=(0, y, top + hh - .00665),
                         material="knob_black"), .00115)
        soften(parts.box("handle_strip", (L - .003, .020, .00095), location=(0, y, top + hh - .000475),
                         material="trim_silver"), .00032)
        for s, side in ((-1, "l"), (1, "r")):
            pos = (s * (L/2 - .012), y, top)
            parts.lathe("handle_collar_" + side,
                        [(.0105, 0), (.0105, .001), (.009, .002), (.006, .002)],
                        location=pos, material="trim_silver", segments=24)
            parts.lathe("handle_post_" + side,
                        [(.0065, .0015), (.0065, .004), (.0057, .005), (.0057, hh-.015),
                         (.0085, hh-.013), (.0085, hh-.012)],
                        location=pos, material="knob_black", segments=24)


def vented_return(name, width, y, z, start, stop, counts, pitch, upper=True):
    """Swept ribs around the rolled edge. Each slot has a recessed floor
    and two real side walls, including at the bend. The rear is +Y."""
    sign = 1 if upper else -1
    radius, depth = .008, .0048
    bm = bmesh.new()
    def profile(offset):
        path = [(start, z-sign*offset)]
        for angle in (0, 30, 60, 90):
            a = math.radians(angle)
            path.append((y-radius+(radius-offset)*math.sin(a),
                         z+sign*((radius-offset)*math.cos(a)-radius)))
        path.append((y-offset, stop))
        return path

    outer, inner = profile(0), profile(depth)
    # Vents occupy more width in the lower return. Leave a solid bridge
    # on the centreline for the cord outlet.
    gap = .015 if upper else .041
    total = sum(counts)*pitch + (len(counts)-1)*gap
    x = -total/2
    walls = [-width/2]
    for count in counts:
        for i in range(count):
            walls.extend((x + .26*pitch, x + .74*pitch))
            x += pitch
        x += gap
    walls.append(width/2)
    def strip(a, b, material=0):
        for i in range(1, len(a)):
            face = bm.faces.new([a[i-1], b[i-1], b[i], a[i]])
            face.material_index = material
    def row(x, path):
        return [bm.verts.new((x, yy, zz)) for yy, zz in path]
    for i, (x0, x1) in enumerate(zip(walls, walls[1:])):
        if i % 2:
            a, b = row(x0, inner), row(x1, inner)
            strip(a, b, 1)
            strip(row(x0, outer), a)
            strip(b, row(x1, outer))
        else:
            strip(row(x0, outer), row(x1, outer))
    strip(row(-width/2, inner), row(-width/2, outer))
    strip(row(width/2, outer), row(width/2, inner))
    if not upper:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    parts._object(name, bm, ["back_plastic", "vent_shadow"], Matrix())


def back_cover(F):
    """Japanese KV-1310, rear elevation and roof from the two labelled sets.
    Measurements, inferred depths and drafting allowances in back_layout."""
    B = SPEC[0]["from_photos"]["back_layout"]["value"]
    y0 = F.sleeve_back
    y = F.depth/2 - B["hood_projection"]
    w = B["width"]
    low, high = B["bottom"], B["top"]
    pitch = B["pitch"]
    with parts.assembly("back_cover"):
        # Set the wide mounting flange just inside the wood. The central
        # housing steps in, leaving the fasteners and upper vents exposed.
        iw, ih = F.W-2*F.wall, F.H-2*F.wall
        cz = F.feet + F.H/2
        soften(parts.box("back_panel", (iw, .011, ih), (0, y0-.004, cz), material="back_plastic"), .0015)
        # Low-relief rails enclose the four upper vent fields.
        flange = y0+.0015
        front = y0+.005
        def ribs(runs, ya, yb, za, zb):
            fills, wells = [], []
            for x, n in runs:
                a = x - n*pitch/2
                for i in range(1, n):
                    fills.append(((pitch*.52, yb-ya, zb-za), (a+i*pitch, (ya+yb)/2, (za+zb)/2)))
                wells.append(((n*pitch, yb-ya, zb-za), (x, (ya+yb)/2, (za+zb)/2)))
            return fills, wells
        lip = B["header"]
        fills, wells = ribs(lip, flange-.0002, front, .308, .326)
        parts.boxes("header_ribs", fills, material="back_plastic")
        parts.boxes("header_slots", [((s[0], .0008, s[2]), (p[0], flange, p[2])) for s, p in wells],
                    material="vent_shadow")
        case = (y0+.001, y-.0052)
        soften(parts.box("cabinet_return", (w, case[1]-case[0], high-low-.0104),
                         (0, sum(case)/2, (high+low)/2), material="back_plastic"), .002)
        # Carry the turned corners down the sides of the raised roof panel.
        parts.boxes("side_returns", [((.004, y-y0-.01, high-low-.007),
                     (sign*(w/2-.0025), (y+y0)/2, (high+low)/2)) for sign in (-1, 1)],
                    material="back_plastic")
        # Upper row just behind the sleeve and the second wrapping the
        # housing. Solid divider between them and a dark floor below both.
        roof = [(0, B["roof"][1])] + [(s*.123, B["roof"][0]) for s in (-1, 1)]
        rear_row = y0+.076
        ya, yb = y0+.014, y0+.055
        fills, wells = ribs(roof, ya, yb, high-.007, high)
        gaps = [(x-s[0]/2, x+s[0]/2) for s, (x, _, _) in wells]
        edges = [-w/2+.002] + sorted(a for pair in gaps for a in pair) + [w/2-.002]
        for x0, x1 in zip(edges[::2], edges[1::2]):
            fills.append(((x1-x0, yb-ya, .007), ((x0+x1)/2, (ya+yb)/2, high-.0035)))
        for a, b in [(front-.002, ya), (yb, rear_row)]:
            fills.append(((w-.004, b-a, .007), (0, (a+b)/2, high-.0035)))
        parts.boxes("roof_ribs", fills, material="back_plastic")
        parts.boxes("roof_slots", [((s[0], s[1], .002), (p[0], p[1], high-.005)) for s, p in wells],
                    material="vent_shadow")
        vented_return("back_vents", w-.004, y, high, rear_row, high-.024, B["roof"], pitch)
        vented_return("lower_vents", w-.004, y, low, y-.021, low+.038, B["bottom_row"], pitch, False)
        plate("rear_fascia", rrect(w-.004, high-low-.062, .002), 0, (high+low+.014)/2,
              y-.007, y, "back_plastic")
        # Moulded neck cup, with draft on all four walls, a fillet at the
        # shoulder and a rolled edge dropping into the central witness mark.
        hx, hz, hw, hh = B["hood"]
        end = F.depth/2-.0012
        sections = [(y-.0003, 0), (y+.001, .003), (y+.005, .005),
                    (end-.007, .012), (end-.003, .013), (end-.001, .015),
                    (end, .019), (end, .022)]
        obj = loft_y("neck_hood", [(d, rrect(hw-2*o, hh-2*o, .014-o/4)) for d, o in sections],
                     hx, hz, "back_plastic", cap_back=True)
        for face in obj.data.polygons:
            if len(face.vertices) > 4:
                face.use_smooth = False
        parts.lathe("hood_badge", [(.014, -.0002), (.014, .0004), (.013, .0012), (.011, .0012),
                    (.010, .0003), (.006, .0003), (.005, .0009), (0, .0006)],
                    (hx, end, hz), direction=(0, 1, 0), segments=24, material="back_plastic")
        back_detail(B, y, front, flange)


def back_detail(B, y, front, flange):
    """Connector block, adjustment apertures, hardware and cable stays."""
    x, z, w, h = B["aerial"]
    # The control panel sits inside a raised rim.
    plate("aerial_frame", rrect(w+.012, h+.012, .005), x, z, y-.001, y+.006, "back_plastic")
    plate("aerial_seam", rrect(w+.003, h+.003, .003), x, z, y+.005, y+.007, "vent_shadow")
    plate("aerial_panel", rrect(w, h, .002), x, z, y+.006, y+.009, "back_knob")
    panel = y+.009
    plate("switch_slot", rrect(.012, .01, .001), x, z+.007, panel-.0005, panel+.0003, "vent_shadow")
    soften(parts.box("slide_switch", (.006, .008, .006), (x+.001, panel+.003, z+.007),
                     material="aerial_socket"), .0005)
    nx, nz, nw, nh = B["nameplate"]
    plate("nameplate", rrect(nw, nh, .0015), nx, nz, y-.0004, y+.0016, "nameplate_brass")
    screws, slots = bmesh.new(), bmesh.new()
    def screw(cx, cy, cz, r):
        pose = parts.frame((cx, cy, cz), (0, 1, 0), 18)
        parts._lathe(screws, [(r, -.0003), (r, r*.2), (r*.74, r*.24), (r*.69, r*.53), (r*.5, r*.7), (0, r*.7)], 12, pose)
        for ang in (0, 90):
            parts._box(slots, (.88*r, .18*r, .00028),
                       pose @ Matrix.Translation((0, 0, r*.7)) @ Matrix.Rotation(math.radians(ang), 4, 'Z'))
    for sign in (-1, 1):
        screw(nx+sign*.035, y+.0016, nz, .0018)
        screw(x+sign*.014, panel, z+.007, .0026)
        screw(x+sign*.038, y, z+.011, .004)
        screw(sign*.109, flange, .334, .005)
        screw(sign*.203, flange, .169, .0044)
        cx, cz = x+sign*.012, z-.022
        # A hollow contact tube nested in a hex nut and stepped washer.
        parts.lathe(f"terminal_{sign}", [(.006, panel-.0002), (.006, panel+.001), (.004, panel+.0016),
                    (.004, panel+.011), (.0035, panel+.012), (.0023, panel+.012), (.002, panel+.011), (.002, panel+.002)],
                    (cx, 0, cz), (0, 1, 0), segments=16, material="terminal_brass")
        parts.lathe(f"terminal_nut_{sign}", [(.004, 0), (.006, .0007), (.006, .005), (.004, .0055)],
                    (cx, panel+.005, cz), (0, 1, 0), segments=6, material="aerial_socket", smooth=False)
        cyl_y(f"terminal_bore_{sign}", .0021, cx, cz, panel+.0001, panel+.0021, "vent_shadow", 12)
    parts._object("back_fasteners", screws, "aerial_socket", Matrix(), smooth=True)
    parts._object("cross_slots", slots, "vent_shadow", Matrix())
    # Pair of side thumbwheels. A dark recess separates each grip from the cover.
    side = B["width"]/2
    parts.box("adjuster_plate", (.002, .029, .061), (side, front+.017, .252), material="vent_shadow")
    teeth = bmesh.new()
    for i, zz in enumerate((.238, .266)):
        base = (side+.0007, front+.017, zz)
        parts.lathe(f"side_adjuster_{i}", [(.006, 0), (.006, .004), (.010, .004), (.010, .011), (.009, .012),
                    (.008, .012), (.008, .009), (0, .009)], base, (1, 0, 0), segments=24, material="back_knob")
        for j in range(28):
            m = parts.frame(base, (1, 0, 0), j*360/28)
            parts._box(teeth, (.0006, .0007, .0068), m @ Matrix.Translation((.010, 0, .0075)))
    parts._object("adjuster_knurl", teeth, "back_knob", Matrix())
    # Four recessed holes can be seen along the right edge in Mercari 13.
    for i in range(4):
        cyl_y(f"service_bore_{i}", .0048, -.156, .112+i*.028, y-.0005, y+.0002, "vent_shadow", 16)
    # The cable is unstowed in the second set of photos. Show the set
    # without its loose lead so the two clips and markings stay visible.
    for sign in (-1, 1):
        u = sign*.123
        parts.boxes(f"cord_hook_{sign}", [
            ((.003, .014, .011), (u, y+.006, .080)),
            ((.02, .003, .006), (u+sign*.0085, y+.013, .081)),
        ], material="back_plastic")
    plate("cord_outlet", rrect(.033, .024, .002), 0, .044, y-.001, y+.002, "vent_shadow")
    parts.lathe("strain_relief", [(.006, 0), (.006, .004), (.004, .006), (.004, .009), (.003, .010), (.002, .010),
                (.002, .002)], (0, y+.001, .044), (0, 1, 0), segments=16, material="back_plastic")


# --- the picture tube (Internal view) -------------------------------------------------------

def glow(key, emission=0.0):
    """A see-through version of spec material `key` (its "alpha"), optionally glowing."""
    import bpy
    e = SPEC[0]["materials"][key]
    col = materials.colour(e)
    mat = bpy.data.materials.new(key)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Metallic"].default_value = e.get("metallic", 0.0)
    bsdf.inputs["Roughness"].default_value = e.get("roughness", 0.5)
    bsdf.inputs["Alpha"].default_value = e.get("alpha", 1.0)
    bsdf.inputs["Emission Color"].default_value = (*col, 1.0)
    bsdf.inputs["Emission Strength"].default_value = emission
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    mat.diffuse_color = (*col, e.get("alpha", 1.0))
    return mat


def superellipse(a, b, p, n=40):
    """(u, v) points of |u/a|^p + |v/b|^p = 1, counter-clockwise."""
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        pts.append((a * math.copysign(abs(c) ** (2 / p), c), b * math.copysign(abs(s) ** (2 / p), s)))
    return pts


def loft_y(name, rings, cx, cz, material, cap_front=False, cap_back=False):
    """A skin through rings [(y, [(u, v), ...]), ...] (same point count), along +y."""
    n = len(rings[0][1])
    verts = [(cx + u, y, cz + v) for y, pts in rings for u, v in pts]
    faces = []
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    if cap_front:
        faces.append(list(range(n - 1, -1, -1)))
    if cap_back:
        last = (len(rings) - 1) * n
        faces.append([last + i for i in range(n)])
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in verts]
    for f in faces:
        bm.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = parts._object(name, bm, material, Matrix(), None)
    obj.data.shade_smooth()
    return obj


def curved_sheet(name, sx, sz, w, h, y0, R, material, n=32, uv=None):
    """A thin sheet bowed like the face (radius R about a vertical axis), its centre at y0;
    `uv`: (repeat_w, repeat_h) metres per texture tile, u along x."""
    bm = bmesh.new()
    lay = bm.loops.layers.uv.new("UVMap") if uv else None
    rows = []
    for i in range(n + 1):
        u = -w / 2 + w * i / n
        y = y0 + R - math.sqrt(R * R - u * u)
        rows.append([bm.verts.new((sx + u, y, sz - h / 2)), bm.verts.new((sx + u, y, sz + h / 2))])
    for i in range(n):
        f = bm.faces.new((rows[i][0], rows[i + 1][0], rows[i + 1][1], rows[i][1]))
        if f.normal.y > 0:
            f.normal_flip()
        if lay:
            for loop in f.loops:
                p = loop.vert.co
                loop[lay].uv = ((p.x - sx + w / 2) / uv[0], (p.z - sz + h / 2) / uv[1])
    return parts._object(name, bm, material, Matrix(), None)


def stripes_material(name, pitch, colours, slit=None, px=96):
    """A repeating tile of vertical stripes (one triad of colours per `pitch`), or, with
    `slit` (the open share), a grille: steel with transparent slits."""
    k = 4
    w = px
    rep = pitch * k
    x = (np.arange(w) + 0.5) / w * k % 1.0      # position within one pitch
    if slit is None:
        idx = np.minimum((x * len(colours)).astype(int), len(colours) - 1)
        row = np.array([tiling.srgb(colours[i]) for i in idx], np.float32)
        img = np.repeat(row[None], 8, 0)
        base = tiling.image("kv1310", f"{name}_base", img, "sRGB")
        return materials.image(name, base, metallic=0.0, roughness=0.6), rep
    e = SPEC[0]["materials"]["grille_steel"]
    a = (np.abs(x - 0.5) > slit / 2).astype(np.float32)
    rgb = np.repeat(np.repeat(np.array(materials.colour(e), np.float32)[None, None], 8, 0), w, 1)
    img = textures._save(f"{name}_base", rgb, TEX, "sRGB", alpha=np.repeat(a[None], 8, 0))
    img["tiling"] = True
    return materials.image(name, img, metallic=1.0, roughness=e["roughness"], cutout=True), rep


def picture_tube(spec, F):
    T = spec["estimates"]["tube"]["value"]
    G = spec["facts"]["aperture_grille"]["value"]
    sx, sz, sw, sh = F.box(F.L["screen_opening"])
    y_face = F.y_front + F.recess + 0.004
    y_in = y_face + 0.010                     # the face's inside
    R = T["face_radius_x"]
    y_def = y_face + T["deflection_centre_behind_face"]
    rn = T["neck_radius"]
    y_neck0 = y_def + 0.03
    y_end = y_face + T["neck_end_behind_face"]
    glass = glow("tube_glass")
    pw, ph = sw + 0.034, sh + 0.030          # panel outside, estimated
    with parts.assembly("picture_tube", internal=True):
        # Panel skirt and funnel: rounded-rectangle sections easing into the round neck.
        rings = []
        for k in range(9):
            t = k / 8
            y = y_in + T["panel_skirt"] * min(1, t * 3) + (y_neck0 - y_in - T["panel_skirt"]) * max(0, (t - 1 / 3) * 1.5)
            if t <= 1 / 3:
                a, b, p = pw / 2, ph / 2, 7.0
            else:
                s = (t - 1 / 3) * 1.5
                e = s ** 0.7
                a = pw / 2 * (1 - e) + rn * e
                b = ph / 2 * (1 - e) + rn * e
                p = 7.0 * (1 - s) + 2.0 * s
            rings.append((y, superellipse(a, b, p)))
        loft_y("bulb", rings, sx, sz, glass)
        loft_y("neck", [(y_neck0, superellipse(rn, rn, 2.0)), (y_end, superellipse(rn, rn, 2.0))],
               sx, sz, glass, cap_back=True)
        # The anode button on the funnel's top, about where the funnel starts to narrow.
        # Interpolate between adjacent sections so the boot sits on the glass.
        (ya, pa), (yb, pb) = rings[3:5]
        za, zb = max(z for _,z in pa), max(z for _,z in pb)
        base = Vector((sx, (ya+yb)/2, sz+(za+zb)/2))
        normal = Vector((0, za-zb, yb-ya)).normalized()
        parts.lathe("anode_button", [(0,0), (.013,0), (.013,.001), (.007,.004), (.005,.009), (0,.009)],
                    location=base, direction=normal, material="knob_black", segments=32)
        ANIM["anode"] = tuple(base + .008 * normal)
        # Base pins at the neck's end.
        for i in range(12):
            a = 2 * math.pi * i / 12
            parts.cylinder(f"pin_{i + 1}", 0.0005, 0.010, location=(sx + 0.009 * math.cos(a), y_end, sz + 0.009 * math.sin(a)),
                           direction=(0, 1, 0), material="gun_metal", segments=8)
    with parts.assembly("aperture_grille", internal=True):
        # Steel sheet with vertical slits (pitch and open share from ohkoshi_1973), bowed like
        # the face, in a frame whose top and bottom are L-section bars on two side members;
        # damper wires across the strips.
        pitch = sum(G["pitch_small_tubes"]) / 2
        mat, rep = stripes_material("grille_slits", pitch * 8, None, slit=G["centre_transmission"])
        yg = y_in + T["grille_gap"]
        gw, gh = sw + 0.006, sh + 0.006
        curved_sheet("grille", sx, sz, gw, gh, yg, R, mat, uv=(rep, rep))
        sag = R - math.sqrt(R * R - (gw / 2) ** 2)
        for s, nm in ((1, "top"), (-1, "bottom")):
            parts.box(f"frame_{nm}", (gw + 0.012, 0.012, 0.004), location=(sx, yg + 0.006 + sag / 2, sz + s * (gh / 2 + 0.002)),
                      material="grille_steel")
            parts.box(f"frame_{nm}_lip", (gw + 0.012, 0.002, 0.010), location=(sx, yg + 0.012 + sag / 2, sz + s * (gh / 2 + 0.006)),
                      material="grille_steel")
        for s, nm in ((1, "right"), (-1, "left")):
            parts.box(f"frame_{nm}", (0.006, 0.006, gh + 0.012), location=(sx + s * (gw / 2 + 0.003), yg + sag, sz),
                      material="grille_steel")
        for k, fz in enumerate((1 / 3, 2 / 3)):
            z = sz - gh / 2 + gh * fz
            pts = []
            for i in range(17):
                u = -gw / 2 + gw * i / 16
                pts.append((sx + u, yg + R - math.sqrt(R * R - u * u) - 0.0003, z))
            parts.tube(f"damper_wire_{k + 1}", pts, 0.00015, segments=4, material="grille_steel")
    with parts.assembly("phosphor", internal=True):
        mat, rep = stripes_material("phosphor_stripes", pitch * 8, ["#d03030", "#30b040", "#3050d0"])
        curved_sheet("phosphor_screen", sx, sz, sw + 0.004, sh + 0.004, y_in + 0.0003, R, mat, uv=(rep, rep))
    electron_gun(spec, sx, sz, y_def, y_neck0, y_end, rn, y_in + T["grille_gap"], T)


def electron_gun(spec, sx, sz, y_def, y_neck0, y_end, rn, y_grille, T):
    """One gun, three cathodes in line, a common grid 1 and 2, the large focus lens and the
    convergence plates at its top (belt_1972, ohkoshi_1973, us3514663); sizes estimated."""
    cs = T["cathode_spacing"]
    y_k = y_end - 0.022                  # cathodes
    y_lens = y_k - 0.040                 # main lens centre (where the beams cross)
    y_plates = y_lens - 0.022            # convergence plates
    r_e = rn - 0.003
    with parts.assembly("electron_gun", internal=True):
        for i, x in enumerate((-cs, 0, cs)):
            ccx = sx + x
            parts.cylinder(f"cathode_{'rgb'[i]}", 0.0012, 0.008, location=(ccx, y_k, sz), direction=(0, 1, 0),
                           material="gun_metal", segments=12)
        parts.cylinder("grid_1", r_e * 0.8, 0.0008, location=(sx, y_k - 0.002, sz), direction=(0, 1, 0), material="gun_metal")
        parts.cylinder("grid_2", r_e * 0.8, 0.0008, location=(sx, y_k - 0.005, sz), direction=(0, 1, 0), material="gun_metal")
        # The focus lens: three large cylinders (unipotential: grid 3, focus electrode, grid 5).
        for k, (y0, ln) in enumerate(((y_k - 0.007, 0.010), (y_lens + 0.007, 0.014), (y_lens - 0.004, 0.012))):
            parts.cylinder(f"lens_electrode_{k + 1}", r_e, ln, location=(sx, y0, sz), direction=(0, -1, 0),
                           material="gun_metal", segments=32)
        # Convergence plates: an inner pair either side of the green beam, an outer pair
        # outside the red and blue ones.
        for s in (-1, 1):
            parts.box(f"plate_inner_{'l' if s < 0 else 'r'}", (0.0005, 0.018, 0.010),
                      location=(sx + s * 0.0022, y_plates - 0.009, sz), material="gun_metal")
            parts.box(f"plate_outer_{'l' if s < 0 else 'r'}", (0.0005, 0.018, 0.012),
                      location=(sx + s * 0.0085, y_plates - 0.009, sz), material="gun_metal")
        parts.cylinder("getter_ring", r_e * 0.6, 0.002, location=(sx, y_plates - 0.022, sz), direction=(0, 1, 0),
                       material="gun_metal")
    with parts.assembly("yoke", internal=True):
        # Deflection yoke round the neck where the funnel starts, flaring forward.
        prof = [(rn + 0.001, 0.0), (rn + 0.008, 0.0), (rn + 0.020, 0.040), (rn + 0.034, 0.055),
                (rn + 0.024, 0.055), (rn + 0.006, 0.020), (rn + 0.001, 0.010)]
        parts.lathe("yoke_windings", prof, location=(sx, y_neck0 + 0.012, sz), direction=(0, -1, 0),
                    closed=True, material="yoke_copper", segments=48)
        prof2 = [(rn + 0.010, 0.006), (rn + 0.016, 0.006), (rn + 0.026, 0.040), (rn + 0.020, 0.040)]
        parts.lathe("yoke_core", prof2, location=(sx, y_neck0 + 0.012, sz), direction=(0, -1, 0),
                    closed=True, material="black", segments=48)
        # Visible turns over the flared end and a clamp behind the ferrite.
        for i in range(9):
            t = (i+.5)/9
            r = rn + .020 + t*.014
            parts.lathe(f"turn_{i}", [(r-.0007,0), (r+.0003,0), (r+.0013,.0011), (r,.00125)],
                        location=(sx, y_neck0-.0274-t*.015, sz), direction=(0,-1,0), closed=True,
                        material="yoke_copper", segments=40)
        parts.lathe("yoke_clamp", [(rn+.008,0), (rn+.011,0), (rn+.011,.005), (rn+.008,.005)],
                    location=(sx,y_neck0+.011,sz), direction=(0,-1,0),
                    material="gun_metal", closed=True, segments=40)
    with parts.assembly("neck_magnets", internal=True):
        # Four magnets for static convergence (belt_1972), as rings on the neck behind the yoke.
        for k in range(4):
            parts.lathe(f"magnet_{k + 1}", [(rn + 0.001, 0), (rn + 0.006, 0), (rn + 0.006, 0.003), (rn + 0.001, 0.003)],
                        location=(sx, y_neck0 + 0.020 + 0.006 * k, sz), direction=(0, 1, 0), closed=True,
                        material="dark_metal", segments=32)
    with parts.assembly("beams", internal=True):
        # Red and blue bend in, cross green at the lens, fan out, and the plates turn them back
        # to cross again at the grille (belt_1972); all three aimed at the screen's centre here.
        # From the yoke's deflection centre on, the three beams hang from one pivot, which the
        # Beam animation swings across the screen (beam_animation).
        land = y_grille - 0.012
        y_b = y_plates - 0.05
        pivot = bpy.data.objects.new("beam_pivot", None)
        parts.collection().objects.link(pivot)
        parts._tag(pivot)
        pivot.matrix_world = Matrix.Translation((sx, y_def, sz))
        paths = {}
        for i, (x, col) in enumerate(((-cs, "beam_red"), (0, "beam_green"), (cs, "beam_blue"))):
            spread = -x * 0.75                # after the crossing, on the other side
            x_def = sx + spread * 0.7 * (y_def - y_grille) / (y_b - y_grille)
            gun = [(sx + x, y_k - 0.001, sz), (sx + x * 0.5, y_k - 0.012, sz), (sx, y_lens, sz),
                   (sx + spread * 0.6, y_plates, sz), (sx + spread, y_plates - 0.018, sz),
                   (sx + spread * 0.7, y_b, sz), (x_def, y_def, sz)]
            fan = [(x_def, y_def, sz), (sx, y_grille, sz), (sx + x * 0.12, land, sz)]
            mat = glow(col, 2.0)
            parts.tube(f"beam_{col[5:]}", gun, 0.0004, segments=6, material=mat)
            f = parts.tube(f"beam_{col[5:]}_swept", fan, 0.0004, segments=6, material=mat)
            f.parent = pivot
            f.matrix_parent_inverse = pivot.matrix_world.inverted()
            paths[col] = (gun, fan, mat)
        ANIM.update(pivot=pivot, paths=paths, sx=sx, sz=sz, y_def=y_def, land=land)


# --- the Beam animation ----------------------------------------------------------------------

def _along(pts, u):
    """The point a share `u` (0..1) of the way along a polyline."""
    P = [Vector(p) for p in pts]
    seg = [(P[i + 1] - P[i]).length for i in range(len(P) - 1)]
    d = u * sum(seg)
    for i, s in enumerate(seg):
        if d <= s or i == len(seg) - 1:
            return P[i].lerp(P[i + 1], min(1.0, d / s if s else 0.0))
        d -= s


def beam_animation(spec, F):
    """Slow motion (estimates.beam_animation): electrons stream from the three cathodes, cross
    in the lens, are bent back by the convergence plates and land together on the phosphor; the
    yoke swings them across the screen line by line, and each spot glows and fades behind them.
    The real beam draws 525 lines a frame; 64 are drawn here, slowed 500 times (facts.beam_slowdown)."""
    A = spec["estimates"]["beam_animation"]["value"]
    fps = A["fps"]
    sc = bpy.context.scene
    sc.render.fps = fps
    pivot, paths = ANIM["pivot"], ANIM["paths"]
    sx, sz, y_def, land = ANIM["sx"], ANIM["sz"], ANIM["y_def"], ANIM["land"]
    L = F.L
    _, _, sw, sh = F.box(L["screen_opening"])
    R = spec["estimates"]["tube"]["value"]["face_radius_x"]
    D = y_def - land
    n_lines = A["lines"]
    t0 = A["to_start"]
    fx = spec["facts"]
    slow = fx["beam_slowdown"]["value"]
    A = dict(A, retrace=fx["line_blanking"]["value"] * slow,
             line=(fx["line_period"]["value"] - fx["line_blanking"]["value"]) * slow)
    per = A["line"] + A["retrace"]
    t_end_raster = t0 + n_lines * per
    t_end = t_end_raster + A["back"]
    n = int(round(t_end * fps))
    sc.frame_start, sc.frame_end = 0, n
    # The raster overscans the screen (runs on behind the bezel), so the picture fills it.
    X0, X1 = -sw / 2 * A["overscan"], sw / 2 * A["overscan"]
    pitch = sh * A["overscan"] / n_lines
    zs = [sh / 2 * A["overscan"] - pitch * (k + 0.5) for k in range(n_lines)]
    sag = lambda x: R - math.sqrt(R * R - x * x)

    def aim(x, z):
        """Pivot rotation (x, z euler) and y scale that put the beams' end on the phosphor at (x, z)."""
        d = Vector((x, -(D - sag(x)), z))
        ln = d.length
        d.normalize()
        return math.asin(-d.z), math.atan2(d.x, -d.y), ln / D

    def target(t):
        """Where the beams land at time t (screen x, z from its centre)."""
        if t <= t0:
            s = smoothstep(t / t0)
            return X0 * s, zs[0] * s
        if t >= t_end_raster:
            s = smoothstep(min(1.0, (t - t_end_raster) / A["back"]))
            return X1 * (1 - s), zs[-1] * (1 - s)
        k = min(n_lines - 1, int((t - t0) / per))
        u = (t - t0 - k * per)
        x0, x1 = X0, X1
        if u <= A["line"]:
            return x0 + (x1 - x0) * u / A["line"], zs[k]
        # retrace: back to the left, down to the next line
        r = smoothstep((u - A["line"]) / A["retrace"])
        zn = zs[min(k + 1, n_lines - 1)]
        return x1 + (x0 - x1) * r, zs[k] + (zn - zs[k]) * r

    # Electron packets: on the gun's path (fixed) and on the swept path (riding the pivot).
    packets = []
    with parts.assembly("beams", internal=True):
        for col, (gun, fan, mat) in paths.items():
            for j in range(A["packets"]):
                g = parts.cylinder(f"electrons_{col[5:]}_{j + 1}", 0.0009, 0.0018, location=gun[0],
                                   direction=(0, -1, 0), material=glow(col, 6.0), segments=8)
                f = parts.cylinder(f"electrons_{col[5:]}_{j + 1}_swept", 0.0009, 0.0018, location=fan[0],
                                   direction=(0, -1, 0), material=glow(col, 6.0), segments=8)
                f.parent = pivot
                f.matrix_parent_inverse = pivot.matrix_world.inverted()
                packets.append((g, f, gun, fan, j))
        # The landing spot.
        spot = parts.cylinder("beam_spot", A["spot"], 0.0006, location=(sx, land + 0.0004, sz), direction=(0, -1, 0),
                              material=glow("phosphor_glow", 8.0), segments=16)
        spot.parent = pivot
        spot.matrix_parent_inverse = pivot.matrix_world.inverted()
    # A single curved phosphor sheet. The viewer computes when the spot crossed
    # each pixel using the same active scan, blanking and persistence as the gun.
    with parts.assembly("phosphor_glow", internal=True):
        w, h = X1 - X0, pitch * n_lines
        raster = curved_sheet("raster", sx, sz, w, h, land - .0103, R,
                              glow("phosphor_glow", 2.2), n=64, uv=(w,h))
        raster["raster"] = [float(n_lines), t0, per, A["line"], A["line_fill"], A["persist"]]
        raster["show_from"] = t0
        raster.hide_render = True

    total = {}
    for g, f, gun, fan, j in packets:
        lg = sum((Vector(gun[i + 1]) - Vector(gun[i])).length for i in range(len(gun) - 1))
        lf = sum((Vector(fan[i + 1]) - Vector(fan[i])).length for i in range(len(fan) - 1))
        total[g.name] = (lg, lf)
    rest = {o.name: o.location.copy() for o in [p[0] for p in packets] + [p[1] for p in packets]}
    for fr in range(n + 1):
        t = fr / fps
        on = 0.0 < t < t_end
        x, z = target(t)
        rx, rz, sy = aim(x, z)
        pivot.rotation_mode = "XYZ"
        pivot.rotation_euler = (rx, 0, rz)
        pivot.scale = (1, sy, 1)
        pivot.keyframe_insert("rotation_euler", frame=fr)
        pivot.keyframe_insert("scale", frame=fr)
        for g, f, gun, fan, j in packets:
            lg, lf = total[g.name]
            u = ((t / A["packet_period"]) + j / A["packets"]) % 1.0
            d = u * (lg + lf)
            if d <= lg:
                g.location = rest[g.name] + (_along(gun, d / lg) - Vector(gun[0]))
                g.scale = (1, 1, 1) if on else (0, 0, 0)
                f.scale = (0, 0, 0)
            else:
                f.location = rest[f.name] + (_along(fan, (d - lg) / lf) - Vector(fan[0]))
                f.scale = (1, 1, 1) if on else (0, 0, 0)
                g.scale = (0, 0, 0)
            for o in (g, f):
                o.keyframe_insert("location", frame=fr)
                o.keyframe_insert("scale", frame=fr)
        spot.scale = (1, 1, 1) if on else (0, 0, 0)
        spot.keyframe_insert("scale", frame=fr)
    for o in [pivot, spot] + [p[0] for p in packets] + [p[1] for p in packets]:
        if o.animation_data and o.animation_data.action:
            for fc in _fcurves(o.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
    sc.frame_set(0)


def _fcurves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out += list(bag.fcurves)
    return out


def smoothstep(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


# --- the chassis (stand-in from the KV-7010UA's board list, layout estimated) ---------------

def board(name, x, y, z, w, d, along, seed, parts_count=40):
    """A printed circuit board `w` x `d` (thickness 1.6 mm) and its parts, seeded so every
    build places them the same. `along`: "xy" lies flat (parts on top), "yz" stands upright
    facing -x (parts on that side), "zy" the same facing +x, "xz" stands upright facing -y, "back" faces +y."""
    rng = np.random.default_rng(seed)
    t = 0.0016
    if along == "xy":
        size, nrm = (w, d, t), (0, 0, 1)
    elif along in ("yz", "zy"):
        size, nrm = (t, w, d), (-1 if along == "yz" else 1, 0, 0)
    else:
        size, nrm = (w, t, d), (0, 1 if along == "back" else -1, 0)
    parts.box(name, size, location=(x, y, z), material="pcb")
    n = Vector(nrm)
    # in-plane axes
    a1, a2 = {"xy": ((1, 0, 0), (0, 1, 0)), "yz": ((0, 1, 0), (0, 0, 1)), "zy": ((0, 1, 0), (0, 0, 1)), "xz": ((1, 0, 0), (0, 0, 1))}["xz" if along == "back" else along]
    a1, a2 = Vector(a1), Vector(a2)
    base = Vector((x, y, z)) + n * (t / 2)
    # Spread the illustrative components over unique sites. Keep the solder
    # side readable from the outside. Pool all pads and leads by board.
    lead, foil, lids = bmesh.new(), bmesh.new(), bmesh.new()
    nx, ny = int(w/.013), int(d/.013)
    sites = rng.choice(nx*ny, parts_count, replace=False)
    for i, site in enumerate(sites):
        row, col = divmod(int(site), nx)
        dx = (col+.5)*w/nx - w/2
        dy = (row+.5)*d/ny - d/2
        p = base + a1 * dx + a2 * dy
        kind = rng.choice(["cap", "can", "res", "res", "res"])
        pitch = .0036 if kind == "res" else .0023
        for sign in (-1, 1):
            solder = p + sign*pitch*a1 - t*n
            parts._cyl(lead, .0013, .0009, 8, parts.frame(solder, -n))
            parts._cyl(foil, .00195, .00018, 10, parts.frame(solder, -n))
            # Short foil tails are a schematic finish, not a working circuit.
            span = (d/ny)*.5
            delta = sign * a2 * span
            dims = a2 * span + a1*.0016 + n*.00012
            parts._box(foil, tuple(abs(v) for v in dims),
                       Matrix.Translation(solder + .5*delta - .00006*n))
            dx = sign*(w/(2*nx)-pitch)
            dims = a1*abs(dx) + a2*.0016 + n*.00012
            parts._box(foil, tuple(abs(v) for v in dims),
                       Matrix.Translation(solder + delta + .5*dx*a1 - .00006*n))
        if kind == "cap":
            r, h = rng.uniform(0.003, 0.006), rng.uniform(0.010, 0.020)
            if along == "back": h = min(h, .013)
            parts._cyl(lids, r*.82, .00065, 12, parts.frame(p+n*h, n))
            parts.cylinder(f"{name}_c{i}", r, h, location=tuple(p), direction=tuple(n), material="capacitor", segments=12)
        elif kind == "can":
            parts.cylinder(f"{name}_q{i}", 0.0045, 0.006, location=tuple(p), direction=tuple(n), material="gun_metal", segments=12)
        else:
            dims = a1 * 0.009 + a2 * 0.0025 + n * 0.005
            parts.box(f"{name}_r{i}", tuple(abs(v) for v in dims), location=tuple(p + n * 0.0025), material="resistor")

    for mesh, label, mat in ((foil,"lands","yoke_copper"), (lead,"solder","gun_metal"), (lids,"tops","foil_silver")):
        if mesh.verts:
            parts._object(f"{name}_{label}", mesh, mat, Matrix(), None)
        else:
            mesh.free()


def chassis(spec, F):
    E = spec["estimates"]["chassis"]["value"]
    L = F.L
    W, t, z0, H = F.W, F.wall, F.feet, F.H
    yf = F.y_front + F.recess + 0.004       # behind the front panel
    # The tray extends into the rear shell beyond the wood sleeve.
    yb = F.y_front + spec["estimates"]["chassis_kv7010"]["value"]["tray_depth"]
    sx, sz, sw, sh = F.box(L["screen_opening"])
    C = spec["estimates"]["chassis_kv7010"]["value"]
    # The high and low vent banks narrow the usable space. Step the tray
    # above the lower bank and inset the boards inside the sloped walls.
    half, floor = C["tray_half_width"], C["tray_floor"]
    x_col, sd_x = half-.061, -half+.008
    fold = F.sleeve_back - .014
    bottom = z0 + t
    with parts.assembly("chassis", internal=True):
        parts.box("chassis_front", (W-2*t-.004, fold-yf-.005, .0015),
                  (0, (yf+.005+fold)/2, bottom+.00075), material="dark_metal")
        parts.box("chassis_fold", (2*half, .0015, floor-bottom),
                  (0, fold, (floor+bottom)/2), material="dark_metal")
        parts.box("chassis_tray", (2*half, yb-fold-.005, .0015),
                  (0, (fold+yb-.005)/2, floor-.00075), material="dark_metal")
    with parts.assembly("chassis", internal=True):
        bw = C["sd_board"][0]
        for label, x, y, width, end in (
            ("sd", sd_x, yb-bw/2-.005, bw, floor+.008),
            ("cv", x_col-.008, yf+.114, .16, floor+.012)
        ):
            parts.box(label+"_shoe", (.007, width, end-floor), (x,y,(end+floor)/2), material="dark_metal")
        for side in (-1,1):
            x = x_col + side*.051
            parts.box(f"card_rail_{side}", (.002, .008, .244), (x,yb-.04,floor+.122), material="dark_metal")
            parts.box(f"card_foot_{side}", (.015, .04, .002), (x,yb-.04,floor+.001), material="gun_metal")
        shelf = z0+H*.72-.025
        for side in (-1,1):
            parts.box(f"hv_pillar_{side}", (.003, .044, shelf-floor), (sx+.107+side*.038, yb-.04, (shelf+floor)/2),
                      material="dark_metal")
        parts.box("hv_shelf", (.079, .076, .002), (sx+.107, yb-.05, shelf-.001), material="gun_metal")
        parts.box("output_support", (.075, .025, .002), (sx+.107, yb-.025, z0+H*.45-.0185), material="dark_metal")
    with parts.assembly("board_sd", internal=True):
        # Upright on the left, beside the tube's cone, parts facing the tube (Sams side view).
        bw, bh = C["sd_board"]
        board("board_sd", sd_x, yb - bw / 2 - 0.005, floor + 0.008 + bh / 2, bw, bh, "zy", 1, 60)
    with parts.assembly("power_transformer", internal=True):
        # PT under the HV section at the back (Sams top and bottom views).
        px_, py_, pz_ = C["pt"]
        x, y, z = sx + 0.107, yb - 0.045, floor
        parts.box("pt_core", (px_, py_, pz_), location=(x, y, z + pz_ / 2), material="dark_metal")
        parts.box("pt_winding", (px_ * 0.5, py_ + 0.008, pz_ * 0.7), location=(x, y, z + pz_ * 0.45), material="yoke_copper")
        parts.box("pt_clamp", (px_ + 0.006, py_ * 0.3, 0.003), location=(x, y, z + pz_ + 0.0015), material="gun_metal")
    with parts.assembly("board_cv", internal=True):
        board("board_cv", x_col - .008, yf + .114, floor + .097, 0.16, 0.17, "zy", 2, 45)
    with parts.assembly("board_power", internal=True):
        board("board_power", x_col, yb - 0.04, floor + 0.065, 0.10, 0.11, "xz", 3, 25)
    with parts.assembly("board_rv", internal=True):
        board("board_rv", x_col, yb - 0.04, floor + 0.189, 0.10, 0.09, "xz", 4, 18)
    with parts.assembly("board_n", internal=True):
        # The tube socket board on the neck's end.
        T = spec["estimates"]["tube"]["value"]
        y_end = F.y_front + F.recess + 0.004 + T["neck_end_behind_face"]
        parts.cylinder("neck_socket", .014, .012, location=(sx, y_end+.0012, sz),
                       direction=(0,1,0), material="knob_black", segments=24)
        board("board_n", sx, y_end + 0.014, sz, 0.05, 0.05, "back", 5, 6)
    with parts.assembly("hv_rectifier", internal=True):
        # V801, a 1S2/DY86 vacuum diode beside the flyback: glass bulb, its anode inside, a cap on top.
        rd, rl = C["rectifier"]
        rx, ry, rz = sx + 0.085, yb - 0.06, shelf
        parts.cylinder("v801_socket", rd * 0.75, 0.008, location=(rx, ry, rz), direction=(0, 0, 1), material="black", segments=16)
        parts.lathe("v801_bulb", [(0, 0), (rd / 2, 0), (rd / 2, rl * 0.85), (rd * 0.3, rl), (0, rl)],
                    location=(rx, ry, rz + 0.008), material="tube_glass", segments=20)
        parts.cylinder("v801_anode", rd * 0.25, rl * 0.45, location=(rx, ry, rz + 0.008 + rl * 0.25), direction=(0, 0, 1),
                       material="gun_metal", segments=12)
        parts.cylinder("v801_cap", rd * 0.18, 0.004, location=(rx, ry, rz + 0.008 + rl), direction=(0, 0, 1),
                       material="gun_metal", segments=12)
    with parts.assembly("horizontal_output", internal=True):
        # HOT and the damper diode below the flyback; Q801 on a finned heat sink (Sams top view).
        hx_, hy_, hz_ = C["hot"]
        x, y, z = sx + 0.10, yb - 0.025, z0 + H * 0.45
        parts.box("hot_core", (hx_, hy_, hz_), location=(x, y, z), material="black")
        parts.cylinder("hot_winding", hx_ * 0.38, hy_ + 0.006, location=(x, y - hy_ / 2 - 0.003, z), direction=(0, 1, 0),
                       material="yoke_copper", segments=16)
        parts.cylinder("damper_diode", 0.003, 0.012, location=(x + hx_ / 2 + 0.006, y - 0.006, z - hz_ / 2),
                       direction=(0, 1, 0), material="black", segments=10)
        kx, ky, kz = x + 0.05, yb - 0.02, z0 + H * 0.40
        parts.box("q801_sink", (0.002, 0.03, 0.035), location=(kx, ky, kz), material="foil_silver")
        for i in range(4):
            parts.box(f"q801_fin_{i}", (0.012, 0.0015, 0.035), location=(kx + 0.007, ky - 0.012 + i * 0.008, kz), material="foil_silver")
        parts.box("q801", (0.004, 0.012, 0.016), location=(kx - 0.003, ky, kz), material="black")
    with parts.assembly("flyback", internal=True):
        # High-voltage transformer behind the tube, its lead to the anode button.
        fx, fy, fz = sx + 0.12, yb - 0.06, z0 + H * 0.72
        parts.box("flyback_core", (0.04, 0.03, 0.05), location=(fx, fy, fz), material="black")
        parts.cylinder("flyback_winding", 0.017, 0.035, location=(fx, fy - 0.03, fz), direction=(0, 1, 0),
                       material="yoke_copper", segments=24)
        ph = sh + 0.030
        parts.tube("hv_lead", [(fx, fy - 0.012, fz + 0.025), (fx - 0.05, fy - 0.08, sz + ph / 2 * 0.95),
                               ANIM["anode"]], 0.0025, segments=8,
                   bend_radius=0.03, material="black")
    with parts.assembly("tuner", internal=True):
        # Drum VHF tuner behind the channel dial, on the dial's shaft.
        du, dv = L["dial_centre"]
        tw, th, td = E["tuner"]
        x, z = F.x(du), F.z(dv)
        parts.box("tuner_can", (tw, td, th), location=(x, yf + 0.008 + td / 2, z), material="foil_silver")
        parts.cylinder("tuner_shaft", 0.003, 0.012, location=(x, yf - 0.004, z), direction=(0, 1, 0), material="gun_metal")
    with parts.assembly("controls", internal=True):
        # A potentiometer behind each knob.
        for i, u in enumerate(L["knobs_u"] + [L["power_knob"][0]]):
            v = L["knob_v"] if i < 4 else L["power_knob"][1]
            parts.cylinder(f"pot_{i + 1}", 0.008, 0.010, location=(F.x(u), yf, F.z(v)), direction=(0, 1, 0),
                           material="dark_metal", segments=16)
    with parts.assembly("speaker_unit", internal=True):
        sw_, sh_, sd = E["speaker"]
        qx, qz, _, _ = F.box(L["speaker"])
        prof = [(0.0, 0.0), (0.008, 0.0), (0.008, 0.010), (sw_ / 2 * 0.95, sd), (sw_ / 2, sd), (sw_ / 2, sd + 0.002),
                (0.0, sd + 0.002)]
        cone = parts.lathe("speaker_cone", prof, location=(qx, yf + sd + 0.006, qz), direction=(0, -1, 0),
                           material="speaker_cone", segments=32)
        # The local Z axis points into the grille. Only local Y should stretch.
        cone.data.transform(Matrix.Diagonal((1, sh_ / sw_, 1, 1)))
        assert min((cone.matrix_world @ v.co).y for v in cone.data.vertices) >= yf
        parts.cylinder("speaker_magnet", 0.015, 0.012, location=(qx, yf + sd + 0.006, qz), direction=(0, 1, 0),
                       material="dark_metal", segments=24)


# --- surface detail -----------------------------------------------------------------------

def quad(name, x0, z0, w, h, y, material):
    """A flat picture facing -y, its image's bottom-left at (x0, z0), w by h."""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((x0, y, z0), (x0 + w, y, z0), (x0 + w, y, z0 + h), (x0, y, z0 + h))]
    f = bm.faces.new(vs)
    if f.normal.y > 0:
        f.normal_flip()
    uv = bm.loops.layers.uv.new("UVMap")
    for loop in f.loops:
        p = loop.vert.co
        loop[uv].uv = ((p.x - x0) / w, (p.z - z0) / h)
    return parts._object(name, bm, material, Matrix(), None)


def label(name, layers, F, box, y, metallic=0.17):
    """A printed label over a [u0, v0, u1, v1] box: masks from refs/kv1310/labels, each in a
    spec colour (drawn by refs/kv1310/markings-draw.py)."""
    M = SPEC[0]["materials"]
    # Print onto matching opaque stock so subpixel strokes survive mipmapping.
    # The circular channel scale still needs a cutout outside its rim.
    cutout = name == "dial_numbers"
    if cutout:
        img = textures.marking(name, [(os.path.join(LABELS, f), materials.colour(M[c])) for f, c in layers], TEX)
        roughness = .35
    else:
        stock = M["panel_black" if name in ("front_text", "power_print") else "bezel_black"]
        rgb = np.array(materials.colour(stock), np.float32)
        for file, key in layers:
            mask = textures._load_gray(os.path.join(LABELS, file))[..., None]
            ink = np.array(materials.colour(M[key]), np.float32)
            rgb = rgb * (1 - mask) + ink * mask
        img = textures._save(name, rgb, TEX, "sRGB")
        metallic, roughness = stock["metallic"], stock["roughness"]
    mat = materials.image(name, img, metallic=metallic, roughness=roughness, cutout=cutout)
    cx, cz, w, h = F.box(box)
    return quad(name, cx - w / 2, cz - h / 2, w, h, y, mat)


def rear_markings():
    """Map the two plates directly, with lettering facing +Y (image right is -X)."""
    stock = SPEC[0]["materials"]
    layout = SPEC[0]["from_photos"]["back_layout"]["value"]
    for obj, key, colour, file in (
        ("nameplate", "nameplate", "nameplate_brass", "rating"),
        ("aerial_panel", "aerial", "back_knob", "terminal"),
    ):
        cx, cz, w, h = layout[key]
        mask = textures._load_gray(os.path.join(LABELS, file + ".png"))
        entry = stock[colour]
        base = np.array(materials.colour(entry), dtype=np.float32)
        normal = None
        if file == "terminal":
            # Moulded lettering on the antenna panel, estimated 0.24 mm proud.
            normal = tiling.relief("kv1310", "terminal_relief", mask*.00024, w, h)
            ink = base * 1.45
        else:
            ink = np.array(materials.colour(stock["letter_silver"]))
        image = textures._save(file, base + (ink-base)*mask[..., None], TEX, "sRGB")
        mat = materials.image(file, image, normal, metallic=entry["metallic"], roughness=entry["roughness"])
        part = parts.collection().objects[obj]
        mesh = part.data
        mesh.materials[0] = mat
        uv = mesh.uv_layers.new(name="UVMap")
        for poly in mesh.polygons:
            for i in poly.loop_indices:
                v = part.matrix_world @ mesh.vertices[mesh.loops[i].vertex_index].co
                uv.data[i].uv = (.5-(v.x-cx)/w, .5+(v.z-cz)/h) if poly.normal.y > .99 else (.002, .002)


def labels(F):
    L = F.L
    yf, ip = F.y_front, F.recess
    with parts.assembly("bezel"):
        label("sony_letters", [("sony_plate.png", "letter_silver")], F, L["sony_plate"], yf + ip - 0.0056)
    with parts.assembly("front_panel"):
        label("power_print", [("pull_on.png", "letter_silver")], F, L["power_text_box"], yf + ip - .0003)
        label("front_text", [("front_text.png", "letter_silver")], F, L["front_text_box"], yf + ip - 0.0003)
    with parts.assembly("control_column"):
        label("badge_print", [("badge_text.png", "letter_silver"), ("badge_blue.png", "badge_blue"),
                              ("badge_red.png", "badge_red"), ("badge_green.png", "badge_green")],
              F, L["badge"], yf + ip - 0.0062, metallic=0.0)
        label("color_print", [("color_plate.png", "letter_silver")], F, L["color_plate"], yf + ip - 0.0073)
    with parts.assembly("channel_dial"):
        du, dv = L["dial_centre"]
        R = L["dial_r"] * 0.86
        label("dial_numbers", [("dial_numbers.png", "letter_silver")], F,
              [du - R, dv - R, du + R, dv + R], yf + ip - 0.0122)


def dial_joint(F):
    """The channel dial turns on its shaft (the spec's joints.dial_turn: a click in the viewer
    turns it); the whole dial is on the joint, ring included, so a click anywhere on it turns it
    rather than focusing it, as the Land Camera's knob."""
    L = F.L
    du, dv = L["dial_centre"]
    with parts.assembly("channel_dial"):
        j = parts.joint("dial_turn", (F.x(du), F.y_front, F.z(dv)), axis=(0, 1, 0))
    bpy.context.view_layer.update()          # the grip's turn must be in matrix_world first
    for o in [ob for ob in parts.collection().objects if ob.name.startswith(("dial_ring", "dial_face", "dial_hub", "dial_grip", "dial_numbers"))]:
        mw = o.matrix_world.copy()
        o.parent = j
        o.matrix_world = mw


def walnut(spec, length, depth):
    """Quartered streaks and a low arch of growth rings on the flatter cut.
    The stain, pore colour and lacquer relief share the same fibre field."""
    m = spec["materials"]["walnut"]
    f = spec["estimates"]["sleeve_finish"]["value"]
    w, h = 1792, 576
    u = (np.arange(w, dtype=np.float32)[None, :] + .5) / w
    v = (np.arange(h, dtype=np.float32)[:, None] + .5) / h
    phase = u * math.tau

    def noise(height, width, seed):
        return tiling._noise(h, w, height, width, seed).astype(np.float32)

    # Meandering centreline across the cut and eccentric growth. Changing
    # the distance to the pith opens up the figure into nested arches.
    curl = noise(117, 176, 23)
    centre = .31 + .022*np.sin(3*phase-1.4) + .031*curl
    cut = .24 + .025*np.sin(2*phase-.4) + .031*np.sin(3*phase+.4) + .045*curl
    cross = v + .009*noise(30, 70, 54) + .0014*noise(7, 26, 4)
    radius = np.hypot(cross-centre, cut)
    band = radius * depth / f["pitch"]
    band += .23*np.sin(1.45*band) + .085*np.sin(3.82*band)

    # Discontinuous narrow earlywood lines and darker isolated pores.
    line = np.exp(-48*(band-np.round(band))**2)
    coord = (cross-.5*centre+.27*cut)*h
    row = np.floor(coord).astype(np.int32)
    col = np.arange(w)[None, :]

    def fibres(height, width, seed):
        n = noise(height, width, seed)
        frac = coord-row
        return n[row%h, col]*(1-frac) + n[(row+1)%h, col]*frac

    broad = fibres(17, 230, 14)
    strands = fibres(1.45, 92, 12)
    trace = fibres(.8, 7, 72)
    pores = np.clip((trace-.17)*3, 0, 1)
    # Heartwood darkens to one edge. Broad ribbons break and taper
    # where the growth rings turn into the arch.
    heart = .035*np.sin(radius*43 + .96*np.sin(27*radius)) + .105*curl
    heart += .13*fibres(37, 264, 15) - .05*(v-.5)
    shade = 1.045 + .22*broad + .27*strands + heart
    shade -= (.16+.19*broad)*line + .27*pores
    # Fine diagonal join on the front and rear edging. The distance
    # from a seam to a panel end equals the depth into the wood.
    edge = np.minimum(v, 1-v)*depth
    inset = spec["estimates"]["wall"]["value"] - edge
    width = spec["dimensions"]["cabinet_width"]["value"]
    x = (u*length) % (length/2)
    seam = np.minimum(x, np.minimum(np.abs(x-width), length/2-x))
    shade -= .35*np.exp(-((seam-inset)/.00054)**2)*(inset>0)
    hue = np.array([.026, .002, -.016]) * (broad+heart)[..., None]
    stain = tiling.srgb(m["hex"]) * np.array([1.08, 1.01, .90])
    rgb = (stain*shade[..., None] + hue).astype(np.float32)
    base = tiling.image("kv1310", "walnut_base", np.clip(rgb, 0, 1), "sRGB")
    height = f["relief"] * (strands - pores - .45*line)
    normal = tiling.relief("kv1310", "walnut_pores", height, length, depth)
    return materials.image("walnut_veneer", base, normal, metallic=m["metallic"], roughness=m["roughness"])


def speaker_holes(spec, F):
    """The speaker panel's square grid of holes (pitch from the photo, hole size by eye)."""
    S = spec["from_photos"]["speaker_holes"]["value"]
    m = spec["materials"]["speaker_grille"]
    px, k = 256, 8                          # 8 x 8 holes per tile, 32 px each: every mipmap level
                                            # halves whole holes, so the zoomed-out grille is even grey
    rep = S["pitch"] * k
    mpp = rep / px
    yy, xx = np.mgrid[0:px, 0:px] * mpp
    d = np.hypot((xx % S["pitch"]) - S["pitch"] / 2, (yy % S["pitch"]) - S["pitch"] / 2)
    hole = np.clip((S["hole"] / 2 - d) / mpp + 0.5, 0, 1)
    col = tiling.srgb(m["hex"])[None, None] * (1 - 0.85 * hole)[..., None]
    base = tiling.image("kv1310", "speaker_base", np.clip(col, 0, 1).astype(np.float32), "sRGB")
    # Rolled perimeter, recessed dark centre. Hole depth is illustrative.
    profile = -0.00024 * np.clip((S["hole"] * 0.62 - d) / 0.00023, 0, 1)
    normal = tiling.relief("kv1310", "grille_rims", profile, rep, rep)
    mat = materials.image("speaker_perforated", base, normal, metallic=m["metallic"], roughness=m["roughness"])
    obj = parts.collection().objects["speaker"]
    while obj.data.uv_layers:
        obj.data.uv_layers.remove(obj.data.uv_layers[0])
    tiling.plane_uv(obj, (1, 0), rep, rep)
    obj.material_slots[0].material = mat


def build(spec):
    SPEC[0] = spec
    F = Front(spec)
    cabinet(F)
    front_panel(F)
    screen(F)
    handle(F, spec)
    back_cover(F)
    picture_tube(spec, F)
    chassis(spec, F)
    labels(F)
    rear_markings()
    dial_joint(F)
    speaker_holes(spec, F)
    beam_animation(spec, F)
