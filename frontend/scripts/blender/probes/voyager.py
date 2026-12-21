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


# The small paired fasteners on the shell smear in a whole-spacecraft bake.
# Repeat one 60-degree strip around the case. Reserve a row of colour
# swatches above it for the machined parts, painted fins and loom.
_RTG_CHIPS = ("case", "fin", "stud", "wire", "port", "steel", "copper", "bright")


def _rtg_finish(palette, radius, length):
    chip = {k: tiling.srgb(palette["rtg_"+k]["hex"]) for k in _RTG_CHIPS}
    w, h, band = 192, 512, 48
    u, v = np.meshgrid((np.arange(w) + .5)/w, (np.arange(h) + .5)/h)
    # PIA25782, top housing. Two banks of six with a wider central gap.
    dx = (4*u % 1 - .5) * .25 * math.tau * radius/6
    dy = np.abs((v-.485) * length)
    dy -= .018 + .024 * np.clip(np.round((dy-.018)/.024), 0, 5)
    d = np.hypot(dx, dy)
    square = np.maximum(abs(dx), abs(dy))
    base = np.empty((h + band, w, 3), np.float32)
    raised = np.zeros((h + band, w), np.float32)
    # Square seats with a dark washer under a slightly domed bright head.
    shade = .87 + .09 * np.cos(math.tau*4*u)
    base[:h] = chip["case"] * shade[:, :, None]
    for mask, colour in ((square < .0056, "bright"), (d < .0048, "port"),
                         (d < .0039, "stud"), (d < .0018, "bright")):
        base[:h][mask] = chip[colour]
    raised[:h] = (.0009 * np.clip((.0062-square)/.0014, 0, 1)
                  + .0024 * np.maximum(1-(d/.004)**2, 0))
    for i, key in enumerate(_RTG_CHIPS):
        base[h:, i*w//8:(i+1)*w//8] = chip[key]
    colour = tiling.image("voyager", "rtg_panels", base, "sRGB")
    relief = tiling.relief("voyager", "rtg_seats", raised, radius*math.tau/6, length*(h+band)/h)
    return materials.image("rtg_finish", colour, relief, metallic=.42, roughness=.39)


class _RtgHardware:
    """One draw per mesh. Build in stack coordinates with +Z outboard."""
    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.start = 0

    def shade(self, key, smooth=False):
        self.bm.faces.ensure_lookup_table()
        u = (_RTG_CHIPS.index(key)+.5) / len(_RTG_CHIPS)
        for face in self.bm.faces[self.start:]:
            face.smooth = smooth
            for loop in face.loops:
                loop[self.uv].uv = (u, 536/560)
        self.start = len(self.bm.faces)

    def spin(self, key, profile, n=16, m=Matrix()):
        parts._lathe(self.bm, profile, n, m)
        self.shade(key, True)

    def block(self, key, p, size, m=Matrix()):
        parts._box(self.bm, size, m @ Matrix.Translation(p))
        self.shade(key)

    def line(self, key, r, *path):
        parts._tube(self.bm, list(map(Vector, path)), r, 5)
        self.shade(key, True)

    def finish(self, name, m, material):
        obj = parts._object(name, self.bm, material, m)
        obj.data.set_sharp_from_angle(angle=1.32)
        return obj


def _rtg_housing(radius, length, fin, name, frame, paint):
    # Recessed end bells, lip and 24 flats carrying four rows per sector.
    body = _RtgHardware()
    ribs = _RtgHardware()
    r, L = radius, length
    z0, z1 = .036, L-.054
    rings = parts._lathe(body.bm, [(r, z0), (r, z1)], 24)
    for row in rings:
        for i, vertex in enumerate(row):
            for loop in vertex.link_loops:
                # Keep both edges of the wrap on consecutive copies.
                u = i if i or not any(v.co.y < -.001 for v in loop.face.verts) else 24
                loop[body.uv].uv = (u/4, vertex.co.z/L * 512/560)
    body.start = len(body.bm.faces)
    body.spin("fin", [(0,0), (.081,.005), (r,.027), (r+.009,.029),
                      (r+.009,.035), (r,z0)], 24)
    body.spin("fin", [(r,z1), (r+.006,z1+.003), (r+.006,L-.018),
                      (r-.016,L-.007), (.061,L-.002), (0,L)], 24)
    body.spin("steel", [(r+.006,L-.02), (r+.006,L-.016), (r-.008,L-.01)], 24)
    # Shoulder frames stand off the curved end caps. The outer bosses,
    # folded fin corners and short flange under the rim show in PIA25782.
    for k in range(6):
        m = Matrix.Rotation(math.tau*k/6, 4, "Z")
        edges = [(r-.003,z0-.003), (fin-.006,z0-.003), (fin,z0+.003),
                 (fin,L-.018), (fin-.008,L-.009), (r-.003,L-.023)]
        a, b = [[ribs.bm.verts.new(m @ Vector((x, y, z))) for x,z in edges]
                for y in (-.0025, .0025)]
        ribs.bm.faces.new(a)
        ribs.bm.faces.new(b[::-1])
        for j in range(len(edges)):
            ribs.bm.faces.new([a[j], a[j-1], b[j-1], b[j]])
        ribs.shade("fin")
        ribs.block("fin", (fin-.027,0,L-.033), (.052,.018,.028), m)
        ribs.block("case", (fin-.024,0,z0-.004), (.046,.026,.010), m)
        for z, key in ((L-.034, "steel"), (z0+.005, "stud")):
            mount = m @ parts.frame((fin-.0145,0,z), (1,0,0))
            ribs.spin(key, [(.009,.009), (.008,.014), (0,.014)], 6, mount)
        ribs.block("port", (r+.002,0,L*.49), (.011,.012,.80*L), m)
    for x,y in ((-.149,-.088),(.149,-.088),(0,.167)):
        for z in (.031,L-.026):
            ribs.line("fin", .015, (x*.77,y*.77,z), (x,y,z))
    _rtg_harness(body, r, length, fin)
    body.finish(name, frame, paint)
    ribs.finish(name+"_fins", frame, paint)


def _rtg_harness(fit, r, L, fin):
    # Exterior ferrules and connector backshells. The paired white leads
    # turn into the trunk above the stack. A finer lead follows a fin edge.
    up = parts.frame((0,r-.008,.061), (0,1,0))
    fit.block("port", (0,r-.003,.061), (.049,.022,.044))
    fit.spin("steel", [(.018,0), (.018,.018), (.014,.020), (.014,.032),
                       (.017,.034), (.017,.039), (0,.039)], 10, up)
    fit.spin("copper", [(.009,.038), (.009,.051), (.007,.054), (0,.054)], 8, up)
    for s in (-1,1):
        fit.line("wire", .0038, (s*.004,r+.044,.061), (s*.009,fin+.006,.066),
                 (s*.011,fin+.019,.041), (s*.011,fin+.019,.024))
    port = parts.frame((0,r-.008,L-.109), (0,1,0))
    fit.spin("port", [(.031,0), (.031,.064), (.026,.068), (0,.068)], 12, port)
    fit.spin("copper", [(.031,.043), (.0315,.044), (.0315,.052), (.031,.053)], 12, port)
    z = .037
    fit.line("wire", .0019, (fin,.002,L*.52), (fin-.003,.004,L*.236),
             (fin-.009,.004,.053), (fin-.027,.004,z), (r+.009,.009,z),
             (.116,.077,z), (.071,.115,z), (.014,r+.009,z), (0,r+.020,.050))
    for h in (.074,.123,L*.52):
        fit.block("steel", (fin-.005,.004,h), (.011,.006,.008))
    fit.block("steel", (0,fin+.018,.024), (.040,.019,.016))


def _rtg_brace(fit, end, L, pitch, r, fin, index, shield, frame):
    # The short open cradles keep the end bells visible between housings.
    # The pair of triangular stays below the middle unit follows NASA B.
    if index < 2:
        rail = (L+pitch)/2
        for s in (-1, 1):
            fit.line("steel", .009, (s*.149,-.088,L-.025), (s*.149,-.088,pitch+.031))
            fit.line("steel", .007, (s*.149,-.088,rail), (0,.167,rail))
            fit.block("steel", (s*.149,-.088,rail), (.032,.035,.035))
            if index == 1:
                foot = Vector((s*.280,-.406,rail))
                fit.line("steel", .0065, (s*.149,-.088,rail), foot)
                fit.line("steel", .0065, (s*.158,-.093,.034), (s*.280,-.406,.176))
                fit.line("steel", .0065, (s*.15,-.088,rail), (s*.28,-.406,.176))
                for p in (foot, (s*.28,-.406,.176)):
                    fit.block("fin", p, (.029,.021,.027))
        fit.line("steel", .008, (-.149,-.088,rail), (.149,-.088,rail))
        fit.line("steel", .009, (0,.167,L-.031), (0,.167,pitch+.031))
        fit.block("steel", (0,.167,rail), (.038,.032,.025))
    else:
        # The bright end disc and turned-down skirt are distinct from the
        # end of the third housing in the reference. Scale to the fin span.
        for x, y in ((-.149,-.088),(.149,-.088),(0,.167)):
            fit.line("steel", .009, (x,y,L-.031), (x*.81,y*.81,end))
        # Re-use the circular metal face in the upper right of NASA's
        # tex_01. Distort the mapping only at the folded skirt.
        cover = bmesh.new()
        parts._lathe(cover, [(0,end-.007), (fin-.004,end-.007), (fin+.004,end-.002),
                     (fin+.004,end+.004), (fin-.006,end+.006),
                     (fin-.016,end+.009), (0,end+.012)], 28)
        pts = []
        for k in range(13):
            a = math.pi*(1+k/12)
            n = Vector((math.cos(a),math.sin(a),0))
            pts.append([cover.verts.new(n*rad + Vector((0,0,end+t)))
                        for rad,t in ((fin,-.002),(fin+.066,-.018),(fin+.063,-.053))])
        for prev, curr in zip(pts, pts[1:]):
            for j in range(2):
                cover.faces.new([prev[j],prev[j+1],curr[j+1],curr[j]])
        fit.line("steel", .0036, *(row[-1].co for row in pts))
        uv = cover.loops.layers.uv.new("UVMap")
        for face in cover.faces:
            for loop in face.loops:
                x,y,_ = loop.vert.co / fin
                u = max(689, min(855, 772+75*x))
                loop[uv].uv = (u/1024, 1-(88-79*y)/1024)
        plate = parts._object("rtg_3_shield", cover, shield, frame, smooth=True)
        plate.data.set_sharp_from_angle(angle=1.1)
    # A split cable trunk clips to the upper rail. Section joins are at
    # unit boundaries so each housing can be inspected on its own.
    tip = pitch if index < 2 else L+.027
    fit.block("case", (0,fin+.011,tip/2), (.032,.008,tip))
    for s in (-1,1):
        fit.line("wire", .0049, (s*.011,fin+.019,0), (s*.011,fin+.019,.024),
                 (s*.008,fin+.024,.182), (s*.011,fin+.019,tip))
    # The joint sleeve is red-brown on the inboard side in PIA25782.
    fit.spin("copper", [(.011,.012),(.011,.022)], 8,
             Matrix.Translation((0,fin+.020,0)))
    for z in (.20,L-.060):
        fit.block("fin", (0,fin+.019,z), (.033,.017,.013))
    fit.block("steel", (0,fin+.007,.202), (.020,.019,.010))
    fit.line("fin", .006, (0,r-.002,.204), (0,fin,.204))
    if index == 2:
        fit.line("wire", .005, (-.011,fin+.019,tip), (0,fin,tip+.019),
                 (.011,fin+.019,tip))
        fit.line("fin", .007, (0,fin,tip+.019), (0,fin-.031,end-.007))


def _rtg_outrigger(frame, r, fin, layout, bottom, top, paint):
    # Spread the two inboard feet around the magnetometer support and
    # route the loom outside the whip base. The upper and lower feet
    # converge at the hinge as in the reference truss. One long
    # diagonal crosses between the hinge pins, then a triangular saddle
    # narrows toward the inboard rim. Stations mirrored about x=0.
    truss = bmesh.new()
    fit = _RtgHardware()

    def rod(a, b, diameter=.023):
        direction = Vector(b)-Vector(a)
        parts._cyl(truss, diameter/2, direction.length, 8, parts.frame(a, direction), cap=False)

    def hinge(p, width, rad):
        base = Vector(p) - Vector((width/2,0,0))
        m = parts.frame(base,(1,0,0))
        fit.spin("steel", [(0,0), (rad,0), (rad,width), (0,width)], 10, m)
        fit.spin("port", [(rad,width*.25), (rad*1.15,width*.28),
                          (rad*1.15,width*.72), (rad,width*.75)], 10, m)
        fit.spin("stud", [(0,-.004), (rad*.59,-.004), (rad*.59,width+.004),
                          (0,width+.004)], 6, m)

    middle = Vector(layout["stay"])
    shoulder = frame @ Vector((0,r+.021,.032))
    rod((0,-.915,-.17),middle)
    hinge(middle, .075, .031)
    for s in (-1,1):
        a = Vector(layout["hinge"])
        b = Vector(layout["knuckle"])
        a.x *= s
        b.x *= s
        foot = frame @ Vector((.154*s,-.089,.033))
        for root in ((s*.550,-.754,top-.024), (s*.550,-.754,bottom+.022),
                     (s*.211,-.857,bottom+.015)):
            rod(root,a)
            d = (a-Vector(root)).normalized()
            fit.spin("steel", [(.019,0), (.019,.052), (.012,.061)], 8, parts.frame(root,d))
        rod(a,middle)
        rod(a,b)
        rod(middle,b)
        rod(b,foot)
        rod(b,shoulder)
        rod(middle,foot)
        hinge(a,.099,.039)
        hinge(b,.071,.029)
        fit.block("steel", foot, (.032,.029,.027))
    rod((-a.x,a.y,a.z), b)
    rod(a,(-a.x,a.y,a.z))
    rod(b,(-b.x,b.y,b.z))
    fit.block("steel", shoulder, (.039,.025,.027))
    # Bend around the hinge instead of running taut through the pin.
    for s in (-1,1):
        fit.line("wire", .005, (s*.212,-.857,-.156), (s*.222,-1.378,.185),
                 (s*.219,-1.575,.374), (s*.194,-1.673,.369), (s*.149,-1.861,.282),
                 (s*.033,-2.151,.239), frame @ Vector((s*.011,fin+.019,0)))
    # The build's common truss pass assigns the reference's narrow metal
    # strip to this mesh, like the science and magnetometer supports.
    parts._object("rtg_boom", truss, "dark_metal", Matrix())
    fit.finish("rtg_boom_hinges", Matrix(), paint)


def _rtg_stack(spec, d, ref, bottom, top, paints):
    angle = math.radians(ref["rtg_stack_droop_deg"])
    axis = (0, -math.cos(angle), -math.sin(angle))
    inner = (0, ref["rtg_stack_inner_y"], ref["rtg_stack_centre_z_at_inner"])
    length, fin = d["rtg_length"], d["rtg_diameter"]/2
    layout = ref["rtg_truss"]
    pitch = layout["pitch"]
    radius = fin*spec["facts"]["rtg_shell_ratio"]["value"]
    paint = _rtg_finish(spec["materials"], radius, length)
    count = spec["facts"]["rtg_count"]["value"]
    with parts.assembly("rtg_boom"):
        _rtg_outrigger(parts.frame(inner, axis), radius, fin, layout, bottom, top, paint)
    for i in range(count):
        name = f"rtg_{i+1}"
        frame = parts.frame(_along(inner, axis, i*pitch), axis)
        with parts.assembly(name):
            if i == 0:
                _rtg_housing(radius, length, fin, name, frame, paint)
            else:
                for suffix in ("", "_fins"):
                    obj = bpy.data.objects.new(name+suffix, bpy.data.objects["rtg_1"+suffix].data)
                    obj.matrix_world = frame
                    parts.collection().objects.link(obj)
                    parts._tag(obj)
            gear = _RtgHardware()
            end = (inner[1]-ref["rtg_stack_outer_y"])/math.cos(angle) - i*pitch
            _rtg_brace(gear, end, length, pitch, radius, fin, i, paints["metal"], frame)
            gear.finish(name+"_fittings", frame, paint)


# The bus is a separate, optional cutaway. Flat covers and outer blankets are
# absent here. All its materials have UVs to avoid projecting the exterior atlas onto the electronics.
def _avionics_finish():
    # Two material responses, one JPEG. The first two rows are swatches, the
    # remaining strips wrap the small components on the three kinds of cards.
    colours = {
        "frame": "c2bca9", "nickel": "e4e2d3", "steel": "827f74", "titanium": "9d9da1",
        "gold": "edbb60", "copper": "bf773f", "blue": "386882", "gunmetal": "34383b",
        "dark": "201f1e", "wire": "eedcbb", "red": "a54025", "reel": "625a42",
        "laminate": "3f5944", "mica": "e3d3ae", "tape": "4a2d22", "polyimide": "a55c26",
    }
    pixels = np.zeros((512, 512, 3), np.float32)
    rng = np.random.default_rng(1977)
    for n, hex_code in enumerate(colours.values()):
        x, y = n % 8 * 64, n // 8 * 64
        pixels[y:y+64, x:x+64] = tiling.srgb(hex_code)
    # FDS memory matrix, through-hole logic card and a plated-wire stack.
    for n, base in enumerate(("364f43", "385140", "603524"), 1):
        card = pixels[n*128:(n+1)*128]
        card[:] = tiling.srgb(base)
        for _ in range(280):
            x, y = rng.integers((8, 4), (440, 99))
            dx, dy = rng.integers((8, 4), (65, 22))
            track = tiling.srgb(rng.choice(("99764e", "afa076", "192923", "5e6845")))
            card[y, x:x+dx] = track
            card[y:y+dy, x+dx] = track
            card[y+dy-1:y+dy+2, x+dx-1:x+dx+2] = tiling.srgb("aba27d")
        if n == 1:
            # JPL 360-751AC. Dense array with a few unpopulated sockets.
            for j in range(12):
                for i in range(29):
                    x, y = 24 + 16*i, 5 + j*10
                    card[y:y+8:2, x:x+13] = tiling.srgb("d6c89d")
                    card[y:y+9, x+2:x+11] = tiling.srgb("201c1c")
                    if rng.random() > .14 and (j < 10 or i % 6 < 4):
                        card[y+1:y+7, x+3:x+10] = tiling.srgb(rng.choice(("bda36c", "e1d9bf", "8f8865")))
            for x in (7, 492):
                card[5:123:3, x:x+13] = tiling.srgb("e0c07c")
        elif n == 2:
            for x in range(16, 489, 30):
                card[9:118:5, x:x+22] = tiling.srgb("d9b777")
                card[8:119, x+3:x+18] = tiling.srgb("141713")
        else:
            card[12:116:3, 14:498] = tiling.srgb("df9b50")
            card[11:117, 14:498:4] = tiling.srgb("ae502c")
            card[11:117, 24:500:30] = tiling.srgb("dbcaa5")
        for x in range(4, 508, 5):
            card[:5, x:x+3] = tiling.srgb("edbb60")
            card[-5:, x:x+3] = tiling.srgb("edbb60")
    pixels[:128] += rng.normal(0, .009, (128, 512, 1)).astype(np.float32)
    pixels[:128] += rng.normal(0, .015, (128, 1, 1)).astype(np.float32)
    tex = tiling.image("voyager", "avionics", pixels.clip(0, 1), "sRGB")
    return list(colours), [
        materials.image("voyager_alloy", tex, metallic=.65, roughness=.37),
        materials.image("voyager_electronics", tex, metallic=.16, roughness=.51),
    ]


class _Tray:
    """One local hardware frame per bay. X outboard, Y along the face, Z up.
    Record the palette and any plan projections by vertex range as we append
    primitives. This keeps the wiring, fasteners and boards in two draws."""
    def __init__(self, finish, angle=0):
        self.palette, self.materials = finish
        self.bm = bmesh.new()
        self.ranges = []
        self.normals = {}
        self.rot = Matrix.Rotation(math.radians(angle), 4, "Z")

    def paint(self, colour):
        self.ranges.append((len(self.bm.verts), colour))

    def box(self, colour, at, size):
        parts._box(self.bm, size, self.rot @ Matrix.Translation(at))
        self.paint(colour)

    def bevel(self, colour, at, size, cut=.002):
        # Each corner has a vertex on each of three main planes. Weight its
        # normal to that plane so the bevel catches light and the face stays
        # flat. A rounded housing thus costs only 24 exported vertices.
        first = len(self.bm.verts)
        plane = {}
        for axis in range(3):
            for sign in (-1, 1):
                corners = []
                for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    key = [0, 0, 0]
                    key[axis], key[(axis+1)%3], key[(axis+2)%3] = sign, u, v
                    pt = Vector(at) + Vector([key[i]*(size[i]*.5 - (cut if i != axis else 0))
                                              for i in range(3)])
                    vert = self.bm.verts.new(self.rot @ pt)
                    plane[tuple(key), axis] = vert
                    corners.append(vert)
                    self.normals[first] = self.rot.to_3x3().col[axis] * sign
                    first += 1
                self.bm.faces.new(corners if sign > 0 else corners[::-1])
        for key, axis in plane:
            if axis == 0:
                order = (0, 1, 2) if math.prod(key) > 0 else (2, 1, 0)
                self.bm.faces.new([plane[key, i] for i in order])
            if key[axis] > 0:
                continue
            end = tuple(1 if i == axis else key[i] for i in range(3))
            a, b = (axis+1)%3, (axis+2)%3
            edge = (plane[key, a], plane[end, a], plane[end, b], plane[key, b])
            self.bm.faces.new(edge if key[a]*key[b] < 0 else edge[::-1])
        self.paint(colour)

    def board(self, strip, at, size, front=False, bank=None):
        self.box((strip, at, size, front, self.rot.inverted(), bank), at, size)

    def pin(self, colour, at, r, h, sides=8, axis=(0, 0, 1)):
        # Add the caps directly. create_cone's temporary cap centres would
        # leave holes in the sequential vertex ranges used for the UVs.
        base, tip = parts._lathe(self.bm, [(r, 0), (r, h)], sides, self.rot @ parts.frame(at, axis))
        self.bm.faces.new(base[::-1])
        self.bm.faces.new(tip)
        self.paint(colour)

    def wire(self, colour, radius, *path, sides=6):
        tangent = Vector(path[1]) - Vector(path[0])
        parts._tube(self.bm, [self.rot @ Vector(p) for p in path], radius, sides,
                    normal=self.rot.to_3x3() @ tangent.orthogonal())
        self.paint(colour)

    def spin(self, colour, at, profile, sides=24):
        parts._lathe(self.bm, profile, sides, self.rot @ Matrix.Translation(at))
        self.paint(colour)

    def emit(self, name, pivot=(0, 0, 0), joint=None):
        # Rebase to each physical centre so the viewer can translate the entire
        # attached package and rotate a reel independently of its bedplate.
        centre = self.rot @ Vector(pivot)
        self.bm.transform(Matrix.Translation(-centre))
        obj = parts._object(name, self.bm, self.materials, Matrix.Translation(centre),
                            parent=joint, smooth=True)
        mesh = obj.data
        mesh.set_sharp_from_angle(angle=1.27)
        count = len(mesh.vertices)
        loops = np.empty(len(mesh.loops), np.int32)
        mesh.loops.foreach_get("vertex_index", loops)
        if self.normals:
            custom = np.zeros((count, 3), np.float32)
            for index, normal in self.normals.items():
                custom[index] = normal
            mesh.normals_split_custom_set(custom[loops].tolist())
        xyz = np.empty(count * 3, np.float32)
        mesh.vertices.foreach_get("co", xyz)
        xyz = xyz.reshape(count, 3) + np.asarray(centre)
        uv = np.empty((count, 2), np.float32)
        response = np.empty(count, np.int32)
        start = 0
        for end, colour in self.ranges:
            pos = xyz[start:end]
            if isinstance(colour, str):
                index = self.palette.index(colour)
                uv[start:end] = ((index % 8 + .5) / 8, (index // 8 + .5) / 8)
                uv[start:end] += .04 * np.sin(7 * pos[:, :2] + 12 * pos[:, 2:])
                response[start:end] = int(index >= 8)
            else:
                strip, at, size, front, inv, bank = colour
                local = (pos @ np.asarray(inv.to_3x3()).T - at) / size
                if bank is not None:
                    local[:, 0] = (bank - 2.5 + local[:, 0]) / 6
                uv[start:end, 0] = .5 + .988 * local[:, 1]
                uv[start:end, 1] = (strip + .5 + .97 * (local[:, 2] if front else -local[:, 0])) / 4
                response[start:end] = 1
            start = end
        if not np.all((0 <= uv) & (uv <= 1)):
            raise ValueError(f"avionics UVs leave atlas on {name}")
        first = np.empty(len(mesh.polygons), np.int32)
        mesh.polygons.foreach_get("loop_start", first)
        mesh.polygons.foreach_set("material_index", response[loops[first]])
        layer = mesh.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", uv[loops].ravel())
        mesh.update()


def _bus_frame(finish, radius, bottom, top):
    frame = _Tray(finish)
    frame.rot = Matrix.Rotation(math.pi / 10, 4, "Z")
    for z in (bottom, top - .022):
        # Machined outer flanges with bearing surfaces for the longerons.
        for r, h, colour in ((radius - .001, .017, "frame"), (radius - .008, .022, "steel"),
                             (.483, .021, "frame")):
            profile = [(r-.031, 0), (r, 0), (r, h), (r-.031, h), (r-.031, 0)]
            frame.spin(colour, (0, 0, z), profile, 10)
    frame.spin("gunmetal", (0, 0, bottom + .002),
               [(.296, 0), (radius-.01, 0), (radius-.01, .009), (.296, .009), (.296, 0)], 10)
    for i in range(10):
        frame.rot = Matrix.Rotation(math.radians(i*36+18), 4, "Z")
        for x in (.466, radius - .035):
            frame.bevel("steel", (x, 0, .01), (.035, .036, top-bottom-.01))
            frame.bevel("nickel", (x, 0, top-.008), (.052, .044, .014))
            frame.pin("gunmetal", (x, 0, top-.003), .011, .0025, 10)
            frame.pin("nickel", (x, 0, top-.001), .007, .001, 6)
        for z in (bottom+.029, top-.03):
            frame.bevel("frame", (.685, 0, z), (.438, .024, .027))
        # Open truss web, visible through the missing panel and between cards.
        for x, sign in ((.48, 1), (.688, -1)):
            frame.wire("steel", .012, (x, 0, .01-sign*.20), (x+.212, 0, .01+sign*.20))
        frame.box("gold", (.68, 0, top-.015), (.32, .014, .004))
        for x in (.552, .815):
            frame.box("gunmetal", (x, 0, top-.012), (.012, .024, .008))
        frame.rot = Matrix.Rotation(math.radians(i*36), 4, "Z")
        for y in (-.214, -.094, .094, .214):
            frame.pin("gunmetal", (.867, y, top-.001), .007, .0015, 6)
        # Twin contact strips wrap around the corner post at each splice.
        for sign in (-1, 1):
            frame.bevel("frame", (.872, sign*.243, top-.01), (.024, .032, .013))
            frame.pin("steel", (.872, sign*.243, top-.004), .006, .003, 6)
    # The cable trunk follows the inner rim, beneath the ten hold-downs.
    frame.rot = Matrix()
    ring = [math.radians(j * 9) for j in range(41)]
    for r, z, colour in ((.413, .208, "wire"), (.414, .224, "copper"), (.431, .218, "dark")):
        frame.wire(colour, .009, *((r*math.cos(a), r*math.sin(a), z) for a in ring))
    for i in range(10):
        frame.rot = Matrix.Rotation(math.radians(i*36), 4, "Z")
        frame.bevel("steel", (.43, 0, .206), (.062, .018, .063))
        frame.bevel("nickel", (.436, 0, .238), (.046, .018, .005))
    frame.emit("equipment_frame", (0, 0, .01))


def _propellant(finish, diameter, z):
    tank = _Tray(finish)
    radius = diameter / 2
    lat = [math.pi * (i / 22 - .5) for i in range(23)]
    tank.spin("titanium", (0, 0, z), [(radius*math.cos(a), radius*math.sin(a)) for a in lat], 40)
    tank.emit("hydrazine_sphere", (0, 0, z))
    mount = _Tray(finish)
    mount.spin("steel", (0, 0, z), [(radius-.002, -.012), (radius+.008, -.009),
               (radius+.008, .009), (radius-.002, .012)], 40)
    mount.spin("nickel", (0, 0, z), [(radius+.007, -.002), (radius+.009, 0),
               (radius+.007, .002)], 40)
    pole = z + radius
    mount.spin("steel", (0, 0, pole), [(0, -.015), (.061, -.015), (.055, .002), (.03, .012),
               (.025, .029), (0, .029)], 20)
    mount.pin("gold", (0, 0, pole+.028), .018, .017, 6)
    for i in range(5):
        mount.rot = Matrix.Rotation(math.radians(i*72+18), 4, "Z")
        mount.pin("nickel", (.042, 0, pole+.003), .004, .006, 6)
        mount.bevel("frame", (.405, 0, z), (.108, .044, .026))
        mount.pin("steel", (.383, 0, z+.012), .012, .01, 6)
        mount.wire("frame", .011, (.38, 0, z), (.465, 0, -.18))
    # Two curved lines held proud of the spherical wall by saddle clamps.
    for a, colour in ((-66, "nickel"), (-114, "copper")):
        mount.rot = Matrix.Rotation(math.radians(a), 4, "Z")
        arc = [(.38*math.sin(t), 0, z+.38*math.cos(t)) for t in (i*.13 for i in range(2, 13))]
        mount.wire(colour, .006, (.01, 0, pole+.035), (.072, 0, pole+.029),
                   *arc, (.385, 0, .035), (.41, 0, .01), (.46, 0, .01), sides=8)
        for x, _, high in arc[1:9:4]:
            mount.pin("steel", (x, -.014, high), .011, .028, 8, (0, 1, 0))
            mount.wire("frame", .006, (x*.93, 0, z+.93*(high-z)), (x, 0, high))
    mount.emit("tank_cradle", (0, 0, z))


def _card_cage(tray, kind):
    # Stiffening rails, backplane and a loomed connection to the circular trunk.
    tray.box("gunmetal", (.673, 0, -.18), (.355, .282, .034))
    tray.bevel("steel", (.748, 0, -.175), (.22, .355, .029))
    tray.bevel("steel", (.509, 0, .01), (.033, .275, .375))
    tray.board(2, (.491, 0, .028), (.006, .244, .279), front=True)
    for sign in (-1, 1):
        y = sign * .123
        tray.box("gold", (.544, y, .009), (.063, .021, .36))
        tray.bevel("gunmetal", (.566, y, .191), (.072, .029, .023))
        tray.pin("nickel", (.575, y, .202), .007, .005, 6)
        tray.wire("wire", .009, (.425, sign*.035, .218), (.451, sign*.057, .232),
                  (.495, sign*.085, .235), (.539, sign*.105, .222), (.56, y, .198))
        tray.wire("red", .004, (.424, sign*.048, .215), (.459, sign*.075, .224),
                  (.512, sign*.106, .224), (.55, y, .197))
        tray.box("dark", (.493, sign*.09, .23), (.012, .03, .026))
    # Card edges on the inward side of the rack.
    for j in range(6):
        x = .532 + j*.012
        tray.box("frame" if j in (0, 5) else "laminate", (x, 0, .018), (.006, .226, .343))
        tray.box("copper" if j%2 else "gold", (x, 0, .191), (.005, .219, .006))
    colour = {"ccs": "frame", "fds": "gold", "aacs": "frame", "recorder": "gunmetal",
              "science": "steel", "radio": "steel", "power": "copper"}[kind]
    tray.box("gunmetal", (.707, 0, -.016), (.23, .346, .286))
    for sign in (-1, 1):
        tray.bevel(colour, (.712, .17*sign, .018), (.215, .012, .36))
        tray.box("steel", (.719, .179*sign, -.076), (.213, .009, .17))
        # Outboard loom curls past the rack ears into the end connector.
        tray.wire("wire", .006, (.642, sign*.176, .089), (.67, sign*.191, .157),
                  (.724, sign*.207, .181), (.763, sign*.212, .178),
                  (.792, sign*.201, .14), (.811, sign*.19, .125), sides=5)
        tray.wire("red", .0035, (.646, sign*.18, .087), (.68, sign*.197, .159),
                  (.727, sign*.211, .172), (.761, sign*.216, .169), (.8, sign*.196, .121), sides=5)
        tray.pin("steel", (.736, sign*.21, .177), .011, .012, 6, (1, 0, 0))
        tray.bevel("nickel", (.804, .204*sign, .015), (.039, .012, .349))
        tray.box("gunmetal", (.815, .218*sign, .015), (.025, .016, .36))
        tray.bevel(colour, (.816, .226*sign, .015), (.032, .008, .365))
        for z in (-.141, .168):
            tray.pin("steel", (.83, .219*sign, z), .008, .007, 6, (1, 0, 0))
    tray.box("dark", (.822, 0, .015), (.009, .408, .347))
    tray.bevel(colour, (.82, 0, -.162), (.034, .41, .014))
    tray.box(colour, (.818, 0, .19), (.022, .41, .014))


def _reader(tray, kind):
    """Expose one card across the top as in the JPL photos. Show the stack and
    cable side through the missing thermal panel on the outward face."""
    tray.box("steel", (.704, 0, .156), (.205, .332, .063))
    tray.board(1 if kind == "fds" else 2, (.703, 0, .191), (.143, .34, .01))
    for x in (.624, .78):
        tray.bevel("nickel", (x, 0, .196), (.011, .346, .016))
    # The four raised connector blocks along the long edge on the FDS.
    for i in range(4):
        y = (i-1.5)*.086
        tray.bevel("gold", (.614, y, .205), (.029, .067, .013))
        tray.bevel("nickel", (.609, y, .212), (.018, .059, .007))
        tray.box("dark", (.607, y, .216), (.01, .051, .003))
        for sign in (-1, 1):
            tray.pin("steel", (.617, y+sign*.032, .212), .004, .005, 6)
    if kind == "fds":
        # Raised memory banks, with the individual cans and leads in the map.
        for j in range(6):
            x = .64 + j*.0231
            tray.board(1, (x, 0, .199), (.019, .333, .006), bank=j)
    elif kind == "ccs":
        # Ceramic dual in-line packages after the Viking CCS board 360-371-AC.
        for i in range(16):
            y = (i-7.5)*.01975
            for sign in (-1, 1):
                tray.bevel("mica" if i not in (3, 9) else "dark",
                         (.703+sign*.029, y, .199), (.046, .011, .007), .001)
    else:
        for i in range(8):
            y = (i-3.5)*.042
            tray.bevel("gunmetal", (.68, y, .204), (.081, .032, .016))
            tray.box("mica", (.674, y, .212), (.041, .025, .003))
            tray.pin("nickel", (.747, y, .196), .013, .024, 10)
            tray.pin("dark", (.747, y, .219), .007, .003)
    # Plated-wire memory in the CCS/AACS, MOS arrays on the FDS.
    tray.board(1 if kind == "fds" else 3, (.83, 0, .118), (.011, .392, .12), front=True)
    for j in range(3):
        y = (j-1)*.128
        tray.bevel("frame", (.836, y, .052), (.026, .116, .012))
        tray.bevel("dark", (.845, y, .037), (.021, .087, .025))
        # Break out the individual wire colours before gathering the looms.
        for i, colour in enumerate(("wire", "copper", "red", "wire")):
            tray.wire(colour, .004, (.857, y+i*.018-.027, .037),
                      (.872, y+i*.017-.026, .025), (.873, y-.015+i*.009, .013),
                      (.867, y-.05+i*.009, .001), (.848, y-.068+i*.008, -.004), sides=5)
    if kind != "aacs":
        for i in range(12):
            y = (i-5.5)*.032
            tray.box("laminate", (.838, y, -.067), (.032, .019, .156))
            tray.box("nickel" if i%4 == 0 else "gold", (.852, y, -.067), (.009, .014, .163))
            tray.box("dark", (.857, y, -.041), (.004, .015, .076))
        for z in (-.133, .002):
            tray.box("steel", (.858, 0, z), (.011, .389, .011))


def _rf(tray, side_unit=False):
    # Side receivers in 9 and 10, transmitter and amp package in 1.
    for y in (-.098, .098):
        heights = (-.077,) if side_unit else (-.077, .095)
        for z in heights:
            tray.bevel("steel", (.833, y, z), (.025, .187, .147))
            tray.bevel("gold", (.845, y, z), (.011, .176, .136))
            tray.bevel("frame", (.852, y, z), (.006, .132, .11))
            tray.box("gunmetal", (.856, y, z+.018), (.003, .082, .032))
            for line, width in enumerate((.063, .056, .036)):
                tray.box("mica", (.858, y-.031+width/2, z+.025-line*.007), (.002, width, .003))
            for sign in (-1, 1):
                tray.pin("steel", (.85, y+sign*.078, z+.058), .005, .005, 6, (1, 0, 0))
                tray.pin("copper", (.854, y+sign*.045, z-.03), .016, .011, 8, (1, 0, 0))
            tray.wire("wire", .005, (.861, y-.045, z-.03), (.874, y-.045, z-.03),
                      (.881, y-.033, z-.045), (.881, y+.033, z-.045),
                      (.874, y+.045, z-.03), (.861, y+.045, z-.03))
        if side_unit:
            continue
        tray.bevel("gold", (.701, y, .14), (.185, .136, .029))
        for i in range(2):
            x = .65 + i*.099
            tray.pin("steel", (x, y-.066, .186), .032, .132, 12, (0, 1, 0))
            for offset in (-.06, .056):
                tray.pin("gold", (x, y+offset, .186), .037, .01, 12, (0, 1, 0))
            tray.pin("nickel", (x, y, .186), .034, .016, 12, (0, 1, 0))
        tray.wire("gold", .007, (.65, y-.064, .186), (.65, y-.079, .186),
                  (.68, y-.089, .186), (.73, y-.089, .186), (.749, y-.079, .186), (.749, y-.064, .186))


def _conditioning(tray, power):
    tray.board(2, (.706, 0, .135), (.201, .332, .02))
    tray.board(2, (.831, 0, .014), (.01, .384, .331), front=True)
    for i in range(4):
        y = (i-1.5)*.078
        tray.bevel("gold" if power else "nickel", (.667, y, .173), (.094, .066, .055))
        tray.bevel("polyimide" if power else "blue", (.667, y, .199), (.074, .042, .012))
        if power:
            # Encapsulated toroidal cores, bus bars and recessed vanes.
            tray.spin("copper", (.757, y, .169), [(.014, -.023), (.027, -.023),
                      (.034, -.014), (.034, .013), (.027, .023), (.014, .023),
                      (.01, .016), (.01, -.016), (.014, -.023)], 12)
            tray.pin("dark", (.757, y, .145), .008, .044)
            tray.box("wire", (.757, y, .192), (.069, .01, .007))
        else:
            for dy in (-.018, .018):
                tray.pin("steel", (.757, y+dy, .145), .015, .054, 12)
                tray.pin("nickel", (.757, y+dy, .196), .016, .007, 12)
        for j in range(3):
            z = -.117 + .075*j
            tray.bevel("gunmetal", (.853, y, z), (.042, .064, .056))
            tray.bevel("steel" if power else "mica", (.874, y, z), (.005, .051, .045))
            if not power:
                tray.pin("gold", (.876, y, z), .013, .007, 8, (1, 0, 0))
                tray.pin("dark", (.882, y, z), .009, .003, 8, (1, 0, 0))
    for i in range(8):
        z = .046 + i * .017
        tray.box("steel" if power else "gold", (.846, 0, z), (.033, .373, .008))
    for sign in (-1, 1):
        y = .182 * sign
        tray.wire("red" if power else "wire", .008, (.832, y, -.125),
                  (.868, y, -.097), (.869, y, .119), (.838, y, .177), (.797, y, .207), (.747, y*.7, .174))


def _reel(finish, angle, name, centre, holes):
    """Pierce the flange. Each sector's annular perimeter is bridged to its
    circular hole, then stepped down to the tape pack visible beneath it."""
    spool = _Tray(finish, angle)
    x, y, z = centre
    colour = "reel" if holes == 4 else "nickel"
    radius = .012 if holes == 4 else .0084
    spool.pin("steel", centre, .055, .005, 32)
    spool.pin("tape", (x, y, z+.004), .053 if holes == 4 else .044, .018, 32)
    spool.pin("dark", (x, y, z+.021), .054, .002, 32)
    spool.pin(colour, (x, y, z+.022), .022, .006, 28)
    spool.spin(colour, (x, y, z+.023), [(.05, 0), (.055, 0), (.055, .004),
               (.054, .005), (.05, .005)], 40)
    count = 8 if holes == 4 else 4
    for i in range(holes):
        a = (i+.5) * math.tau / holes
        step = math.pi / holes
        limits = np.linspace(-step, step, count + 1)
        rim = [(.05, t) for t in limits] + [(.036, step)]
        rim += [(.022, t) for t in reversed(limits)] + [(.036, -step)]
        rot = spool.rot @ Matrix.Translation(centre) @ Matrix.Rotation(a, 4, "Z")
        outline, opening, wall = [], [], []
        for r, t in rim:
            u, v = r*math.cos(t), r*math.sin(t)
            p = math.atan2(v, u-.036)
            s, h = .036+radius*math.cos(p), radius*math.sin(p)
            for ring, point in ((outline, (u, v, .028)), (opening, (s, h, .028)), (wall, (s, h, .022))):
                ring.append(spool.bm.verts.new(rot @ Vector(point)))
        for j in range(len(rim)):
            spool.bm.faces.new((outline[j-1], outline[j], opening[j], opening[j-1]))
            spool.bm.faces.new((opening[j-1], opening[j], wall[j], wall[j-1]))
    spool.paint(colour)
    for i in range(6):
        t = math.tau * i / 6
        spool.pin("steel" if holes == 10 else "nickel",
                  (x+.017*math.cos(t), y+.017*math.sin(t), z+.027), .002, .003, 6)
    if holes == 10:
        # The bright lower spool carries a stepped hub with a second bolt
        # circle. Recess the screw centres against the machined metal.
        spool.spin("gold", centre, [(.021, .027), (.021, .029), (.019, .029), (.019, .027)], 30)
        for i in range(6):
            t = math.tau * (i+.5) / 6
            p, q = x+.0105*math.cos(t), y+.0105*math.sin(t)
            spool.pin("frame", (p, q, z+.033), .0022, .003, 8)
            spool.pin("gunmetal", (p, q, z+.035), .001, .0012, 6)
    spool.pin("steel", (x, y, z+.027), .014, .003, 16)
    spool.pin(colour, (x, y, z+.029), .011, .006, 16)
    spool.pin("frame", (x, y, z+.034), .006, .002, 12)
    spool.pin("reel" if holes == 4 else "nickel", (x, y, z+.035), .0043, .003, 12)
    pivot = parts.joint(name, tuple(spool.rot @ Vector(centre)), axis=(0, 0, 1))
    spool.emit(name+"_flange", centre, joint=pivot)


def _transport(tray, finish, angle):
    # Positions traced from the NASA/JPL recorder photo. A uniform estimated
    # scale gives a 150 x 345 mm bed. Leave both spool centres accessible.
    tray.bevel("gunmetal", (.704, 0, .146), (.155, .345, .043))
    tray.box("blue", (.704, 0, .167), (.131, .335, .007))
    for sign in (-1, 1):
        for handed in (-1, 1):
            x = .704 + sign*.059
            tray.box("nickel", (x, handed*.146, .173), (.01, .04, .009))
            tray.box("nickel", (.704+sign*.044, handed*.161, .174), (.035, .01, .008))
            tray.pin("steel", (x, handed*.16, .177), .0035, .002, 6)
    _reel(finish, angle, "tape_supply", (.704, .104, .17), 4)
    _reel(finish, angle, "tape_takeup", (.704, -.105, .17), 10)
    guides = [
        (-.044, .049, .011), (.046, .051, .011), (0, .035, .009),
        (-.021, .028, .011), (.02, .028, .011), (-.004, -.009, .012),
        (.035, -.014, .012), (.024, -.032, .011), (.003, -.04, .009),
    ]
    for dx, y, r in guides:
        x = .704 + dx
        tray.pin("steel", (x, y, .17), r, .022, 12)
        tray.pin("nickel", (x, y, .191), r+.0008, .006, 12)
        tray.pin("steel", (x, y, .197), .0041, .002, 8)
        tray.pin("gold", (x, y, .198), .0026, .002, 6)
        tray.box("dark", (x, y, .2), (.0034, .0007, .0005))
    tray.bevel("nickel", (.7, .008, .187), (.013, .018, .029))
    tray.bevel("frame", (.697, -.011, .196), (.011, .019, .014))
    # Tape is a ribbon, standing on edge, tangent to the two packs.
    path = [(.651, .104), (.65, .047), (.653, .041), (.683, .016),
            (.702, .015), (.726, .016), (.739, .013), (.749, -.007),
            (.748, -.016), (.737, -.035), (.734, -.042), (.714, -.05),
            (.684, -.053), (.671, -.065), (.66, -.105)]
    parts._tube(tray.bm, [tray.rot @ Vector((x, y, .183)) for x, y in path],
                0, 4, section=[(.0006, .006)] * len(path), normal=Vector((0, 0, 1)))
    tray.paint("tape")
    for i, colour in enumerate(("wire", "red", "copper")):
        tray.wire(colour, .0013, (.636, -.039+i*.004, .176),
                  (.655, -.028+i*.003, .179), (.668, -.022+i*.003, .177),
                  (.689, -.016+i*.002, .184), sides=5)
    for dx, y in ((-.038, .018), (.038, .023), (-.036, -.042), (.046, -.055), (-.021, .005)):
        tray.pin("nickel", (.704+dx, y, .17), .0035, .003)
        tray.pin("dark", (.704+dx, y, .173), .0013, .0006, 6)
    for y in (-.116, -.061, -.018, .023, .065):
        tray.pin("gold", (.776, y, .156), .013, .023, 12, (1, 0, 0))
        tray.pin("nickel", (.798, y, .156), .01, .007, 10, (1, 0, 0))
    for sign in (-1, 1):
        y = sign * .097
        tray.board(2, (.837, y, .022), (.024, .183, .314), front=True)
        tray.bevel("gunmetal", (.856, y, -.056), (.022, .122, .098))
        tray.bevel("frame", (.868, y, -.056), (.008, .106, .071))
        for i in range(5):
            tray.box("steel", (.875, y, -.08 + i*.011), (.012, .087, .006))
        tray.pin("gunmetal", (.848, y, .09), .056, .018, 20, (1, 0, 0))
        tray.pin("steel", (.865, y, .09), .044, .01, 20, (1, 0, 0))
        tray.pin("nickel", (.874, y, .09), .018, .006, 12, (1, 0, 0))
        tray.wire("wire", .006, (.849, 0, -.111), (.865, y*.35, -.13),
                  (.876, y*1.56, -.108), (.87, y*1.79, .055), (.847, y*1.66, .153))


def _bus_cutaway(spec, bus_r, bottom, top):
    finish = _avionics_finish()
    layout = spec["equipment"]
    with parts.assembly("structure", core=True, internal=True):
        _bus_frame(finish, bus_r, bottom, top)
    with parts.assembly("tank", internal=True):
        _propellant(finish, spec["dimensions"]["tank_diameter"]["value"], layout["tank_z"])
    for number, name in enumerate(layout["bays"], 1):
        angle = layout["first_azimuth_deg"] - 36 * (number - 1)
        kind = name.split("_")[0]
        with parts.assembly(name, internal=True):
            tray = _Tray(finish, angle)
            _card_cage(tray, kind)
            if kind in ("ccs", "fds", "aacs"):
                _reader(tray, kind)
            elif kind == "radio":
                _rf(tray)
            elif kind == "recorder":
                _transport(tray, finish, angle)
            else:
                _conditioning(tray, kind == "power")
            tray.emit("bay_" + name, (.686, 0, .01))
        if number in (9, 10):
            with parts.assembly("radio", internal=True):
                receiver = _Tray(finish, angle)
                _rf(receiver, side_unit=True)
                receiver.emit(f"transponder_{number}", (.838, 0, -.077))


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

    _rtg_stack(spec, d, ref, bottom, top, paints)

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

    _bus_cutaway(spec, bus_r, bottom, top)
