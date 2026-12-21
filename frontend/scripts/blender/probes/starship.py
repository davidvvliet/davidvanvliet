"""Dry S39. Station zero is the skirt plane, +X windward, -X toward the tower.

All measurements, photo registrations and inferred hardware are documented in
specs/starship.json. The material maps are synthesized here, never photo wraps.
"""
from math import atan2, cos, degrees, hypot, pi, radians, sin, sqrt, tau

import bmesh
import numpy as np
from mathutils import Vector

from lib import engines, materials, parts, tiling

STEEL = "stainless_steel"
DARK = "aft_hardware_dark"
PORT = "port"
TILE = "heat_shield_tiles"


def at(angle, radius=1, z=0):
    a = radians(angle)
    return Vector((radius*cos(a), radius*sin(a), z))


def small_grid(width, height):
    return ((np.arange(width, dtype=np.float32)[None, :] + .5) / width,
            (np.arange(height, dtype=np.float32)[:, None] + .5) / height)


def paint(name, rgb, normal, material):
    base = tiling.image("starship", name, np.clip(rgb, 0, 1).astype(np.float32), "sRGB")
    return materials.image(name, base, normal, metallic=material["metallic"], roughness=material["roughness"])


def steel_map(m, course, radius, weld):
    # Each course carries a different low-frequency bow and hue. The denser
    # vertical streaks are correlated in colour and relief to catch grazing light.
    rng = np.random.default_rng(3912)
    u, v = small_grid(384, 1008)
    rings = weld["rings"]
    d = ((v*rings + .5) % 1 - .5) * course
    row = np.floor(v*rings).astype(int)
    x = tau*u
    h = v * rings * tau
    bow = 0
    for i, j, k in [(3, 1, .5), (7, -1, .26), (16, 2, .12), (31, -2, .036)]:
        bow += k*np.sin(x*i + h*j + rng.uniform(0, tau, rings)[row])
    grain = rng.normal(0, .012, size=(rings, u.size))[row[:, 0]]
    fade = np.sin(h/2)**2
    c = d / weld["line"]
    shoulder = np.exp(-.045*c*c)
    bead = np.exp(-.95*c*c)
    variation = 1 + rng.uniform(-1, 1, rings)[row] * weld["shade_spread"]
    heat = np.array([.036, .016, -.026])
    tone = (variation + fade*(grain + .03*bow) - .112*shoulder - .16*bead
            + .12*np.exp(-.85*(c-1.6)**2))
    rgb = tone[..., None]*tiling.srgb(m["hex"]) + heat*shoulder[..., None]
    profile = (weld["ripple"]*fade*(bow*2.25 + .85*grain)
               + weld["bead"]*(bead*1.55-shoulder))
    W, H = tau*radius/4, rings*course
    normal = tiling.relief("starship", "rolled_relief", profile, W, H)
    return paint("rolled_skin", rgb, normal, m), (W, H)


def shield_map(m, tile, radius):
    # Find the nearest centre in each of two interleaved rectangular grids.
    # The signed distance to its hexagon edge drives the gaps and bevels.
    cols, rows = tile["repeat_tiles"]
    W = tau*radius / round(tau*radius/(tile["across_flats"]*cols))
    d = W/cols
    step = d*sqrt(3)/2
    H = rows*step
    u, v = small_grid(576, 496)
    x, y = u*cols, v*rows
    i, j = x.round(), 2*(y*.5).round()
    k, l = np.floor(x)+.5, 2*np.floor(y*.5)+1
    even = (x-i)**2 + .75*(y-j)**2 < (x-k)**2 + .75*(y-l)**2
    ix, iy = np.where(even, i, k), np.where(even, j, l)
    dx, dy = abs(x-ix)*d, abs(y-iy)*step
    edge = d/2 - np.maximum(dx, .5*dx+sqrt(3)/2*dy)
    s = np.clip((edge-tile["gap"]/2)/tile["bevel"], 0, 1)
    ramp = s*s*(3-2*s)
    cell = (iy % rows*cols + np.floor(ix)%cols).astype(int)
    rng = np.random.default_rng(39)
    amp = rng.uniform(-1, 1, (rows*cols, 3)).astype(np.float32)[cell]
    shade = (1 + amp[..., 0]*tile["shade_spread"]*1.65 + .048*np.cos(tau*iy/rows))
    grout = np.clip(1.55 - edge/tile["gap"], 0, 1)
    tone = shade*(1-grout) + grout*tile["gap_brightness"]
    rgb = tone[..., None]*tiling.srgb(m["hex"])
    rgb[..., 0] += .009*amp[..., 1]
    rgb[..., 2] -= .011*amp[..., 1]
    # Each ceramic face sits at a slightly different angle to the shell.
    sy, sx = np.gradient(-ramp*tile["gap_depth"], H/v.size, W/u.size)
    nx = sx + amp[..., 1]*tile["tilt"]*ramp
    ny = sy + amp[..., 2]*tile["tilt"]*ramp
    normal = np.stack((nx, ny, np.ones_like(nx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    bump = tiling.image("starship", "ceramic_relief", .5+.5*normal, "Non-Color")
    return paint("ceramic", rgb, bump, m), (W, H)


def skirt_map(m, p, radius):
    # Rolled skirt with flutes alternating under the upper hardware shelf.
    band, ribs = p["band"], p["ribs"]
    w, h = radius*radians(2*p["half_width_deg"])/4, p["band_top"]
    u, v = small_grid(368, 648)
    z = v*h
    d = z-p["band_bottom"]
    phase = u*round(w/band["slot_period"])
    slot = abs(phase%1 - .5) < band["slot_width"]/(2*band["slot_period"])
    stripe = abs(phase%1-.5) < .5*band["stripe_width"]/band["slot_period"]
    rib = abs((u*round(w/ribs["period"]))%1-.5)
    rib = np.exp(-np.square(rib/.105))
    flutes = (z > p["ribs_from"]) & (d < 0)
    inside = (d > band["slot_from"]) & (z < h-band["rim"])
    cap = (z > h-band["rim"]-band["cap"]) & inside
    highlight = np.cos(tau*u*round(w/ribs["period"]))
    rows = (abs(z-h+band["rim"]) < .045) | (abs(d) < .054) | (abs(z-2.31) < .058)
    profile = flutes*(ribs["line"]*(-.25*rib + .076*highlight))
    profile += band["stands_out"]*(.37*rows - inside*slot*.48 + cap*slot*.27)
    rgb = (1 - flutes*rib*.39 - rows*.12 - .11*inside)[..., None]*tiling.srgb(m[STEEL]["hex"])
    rgb[inside & slot] = tiling.srgb(m[DARK]["hex"])*.77
    # Light catches the rim of the small fittings above the dark slots.
    shoulder = stripe & ~slot & inside
    rgb[shoulder] *= 1.17
    for i, key in enumerate(["aft_fitting_red", "aft_fitting_gold", STEEL]):
        mask = ((phase//1)%3 == i) & stripe
        rgb[mask & ((z > h-band["rim"]) | cap)] = tiling.srgb(m[key]["hex"])
    bump = tiling.relief("starship", "flute_relief", profile, w, h)
    return paint("aft_cladding", rgb, bump, m[STEEL]), (w, h)


def dome_map(m, p, radius):
    # Repeat one 45-degree wedge around the aft cone. It has its own rows
    # of fasteners and panel joints but needs only one eighth of the texels.
    u, v = small_grid(*p["texture_px"])
    r = v*radius
    a = tau*u/8
    step = radians(p["radial_every_deg"])
    spoke = abs((a+step/2)%step-step/2)*r
    circle = np.minimum.reduce([abs(r-s) for s in p["rings_r"]])
    joint = np.minimum(circle, np.where(r > p["rings_r"][0], spoke, radius))
    count = np.maximum(1, (tau*r/8/p["bolt_spacing"]).round())
    bolts = ((abs(spoke-.05) < .016) & (r%p["bolt_spacing"] < .028)
             | (abs(circle-.05) < .016) & (abs((u*count)%1-.5) < .14))
    field = (np.sin(8*a)-.7*np.sin(24*a))*(r > p["rings_r"][0])
    tone = 1.2-.74*np.exp(-np.square(joint/.021))+.69*bolts+.08*field
    return paint("aft_sectors", tone[..., None]*tiling.srgb(m["hex"]), None, m)


def ogive(R, top, length, tip):
    # A circular flank tangent to the barrel and the spherical nose. Solve
    # for its radius from the distance between the two arc centres.
    z0, zc = top-length, top-tip
    rho = ((zc-z0)**2 + R*R-tip*tip) / (2*(R-tip))
    joint = z0 + (zc-z0)*rho/(rho-tip)

    def radius(z):
        if z >= joint:
            return sqrt(max(0, tip**2 - (z-zc)**2))
        return sqrt(rho**2 - max(0, z-z0)**2) + R-rho

    return radius, joint


def foil(name, outline, point, depth, thickness, finish, back, edge=STEEL):
    """Aerofoil panel with a rolled edge. Local axes are span and ship station."""
    bm = bmesh.new()
    centre = np.mean(outline, axis=0)
    for i, (offset, scale) in enumerate(((1, .95), (.58, 1), (-.58, 1), (-1, .95))):
        ring = []
        for x, z in outline:
            # Constant corner setback keeps a long flap's tips sharp.
            dr, dz = Vector((centre[0]-x, centre[1]-z)).normalized() * min(.115, 2.3*(1-scale))
            pos = point(x+dr, z+dz) + depth*(offset*thickness*.5)
            ring.append(bm.verts.new(pos))
        if i:
            for j in range(len(ring)):
                face = bm.faces.new([last[j-1], ring[j-1], ring[j], last[j]])
                face.material_index = {1: 0, 2: 2, 3: 1}[i]
        if i in (0, 3):
            bm.faces.new(ring).material_index = int(i == 3)
        last = ring
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return parts._object(name, bm, [finish, back, edge], parts.frame())


def rail(name, outline, point, radius, material, segments=6):
    return parts.tube(name, [point(x, z) for x, z in outline], radius, material=material, segments=segments)


def socket_field(name, centres, radius, normal):
    """Dark recesses with a slim polished inner chamfer, all in a single mesh."""
    bm = bmesh.new()
    for c in centres:
        rings = parts._lathe(bm, [(radius*1.07, 0), (radius, .023), (.88*radius, .008), (0, .008)],
                             10, parts.frame(c, normal))
        for f in rings[-1][0].link_faces:
            f.material_index = 1
    return parts._object(name, bm, [STEEL, PORT], parts.frame(), smooth=True)


def bore_material(m):
    # A low-frequency heat stain over the dark bore. Keep six channels per
    # repeat and vary them in width and brightness, even at a distance.
    u, v = small_grid(176, 296)
    phase = 6*u
    seam = np.exp(-((phase % 1-.5)/.105)**2)
    grain = (.046*np.sin(tau*u) + .066*np.cos(7*tau*u) + .055*np.sin(11*tau*u))
    falloff = (1-np.clip(v/.91, 0, 1)**.76)**1.18
    light = .15+falloff*(1 + grain-.42*seam)
    bloom = np.exp(-((v-.13)/.085)**2)
    tint = np.asarray([.095, .042, .014])*bloom[..., None]
    rgb = light[..., None]*tiling.srgb(m["hex"]) + tint
    normal = tiling.relief("starship", "bore_channels", -seam*.00054*falloff, .13, 3.33)
    return paint("bell_lining", rgb, normal, m)


def line_bell(mesh, length, channels, lining):
    # Work once per family. Linked engines keep their individual picking IDs.
    uv = mesh.uv_layers.active.data
    rim = len(mesh.materials)
    mesh.materials.append(materials.get(STEEL))
    if rim == 1:
        mesh.materials.append(lining)
        bore = 2
    else:
        mesh.materials[1] = lining
        bore = 1
    for f in mesh.polygons:
        c = f.center
        if c.z < .0001:
            f.material_index = rim
        elif f.normal.xy.dot(c.xy) < 0:
            f.material_index = bore
            mid = atan2(c.y, c.x)
            for li in f.loop_indices:
                p = mesh.vertices[mesh.loops[li].vertex_index].co
                a = mid + (atan2(p.y, p.x)-mid+pi)%tau-pi
                uv[li].uv = (a/tau*channels/6, .024+.95*p.z/length)


class Ship:
    def __init__(self, spec):
        self.p = {k: v["value"] for k, v in spec["from_photos"].items()}
        self.top = spec["dimensions"]["height"]["value"]
        self.r = spec["dimensions"]["diameter"]["value"]/2
        self.radius, self.joint = ogive(self.r, self.top, self.p["nose_length"], self.p["nose_tip_radius"])
        m = spec["materials"]
        self.roll, self.roll_uv = steel_map(m[STEEL], spec["facts"]["ring_height"]["value"],
                                            self.r, self.p["weld_lines"])
        self.tiles, self.tile_uv = shield_map(m[TILE], self.p["hex_tiles"], self.r)
        self.skirt, self.skirt_uv = skirt_map(m, self.p["aft_skirt"], self.r)
        self.dome = dome_map(m["aft_dome_plate"], self.p["aft_dome_panels"], self.r)

    def hull(self):
        r, h, p = self.r, self.top, self.p
        wrap = h-p["tile_layout"]["flap_wrap_below_tip"]
        cap = h-p["tile_layout"]["tip_cap_below_tip"]
        shoulder = h-p["nose_length"]
        base = p["aft_skirt"]["band_top"]
        d = self.tile_uv[0]/p["hex_tiles"]["repeat_tiles"][0]
        # Generate a UV continuous barrel. A short strip at each meridian
        # follows the outside edges of whole tiles, sharing the exact seam.
        bm = bmesh.new()
        layer = bm.loops.layers.uv.new("UVMap")
        mats = [self.tiles, self.roll, self.skirt, self.dome, "aft_dome_plate"]
        n = 80

        def panel(points, finish, uv):
            f = bm.faces.new(points)
            f.material_index = finish
            f.smooth = finish < 4
            for loop, pair in zip(f.loops, uv):
                loop[layer].uv = pair

        profile = p["engines"]["aft_dome"] + [(r-p["engines"]["skirt_wall"], 0), (r, 0)]
        rings = parts._lathe(bm, profile, n)
        for f in bm.faces:
            f.material_index = 3 if min(v.co.z for v in f.verts) > 0 else 4
            f.smooth = f.material_index == 3
            c = f.calc_center_median()
            mid = atan2(c.y, c.x)
            for loop in f.loops:
                co = loop.vert.co
                a = atan2(co.y, co.x) if co.xy.length else mid
                u = (mid+(a-mid+pi)%tau-pi)*8/tau
                loop[layer].uv = (u, co.xy.length/r)
        # Straight flank, including the reinforcing band on the lee skirt.
        lo = rings[-1]
        for low, high in [(0, base), (base, wrap)]:
            hi = [bm.verts.new(at(i*360/n, r, high)) for i in range(n)]
            for i in range(n):
                if i in (19, 20, 59, 60):
                    continue
                j = (i+1)%n
                m = 0 if i < 20 or i >= 60 else (2 if low == 0 else 1)
                W, H = [self.tile_uv, self.roll_uv, self.skirt_uv][m]
                st = [(tau*k*r/n/W, z/H) for k, z in [(i, low), (i+1, low), (i+1, high), (i, high)]]
                panel([lo[i], lo[j], hi[j], hi[i]], m, st)
            lo = hi
        row = d*sqrt(3)/2
        for side in (-1, 1):
            a = side*pi/2
            samples = [(0, 0)]
            for i in range(round(wrap/row)+2):
                for sign in (-1, 1):
                    z = row*(i+sign/3)
                    if 0 < z < wrap:
                        samples.append((z, 0 if i%2 else -d/2))
            samples.append((wrap, 0))
            last = None
            for z, dx in samples:
                angles = [a-tau/n, a+side*dx/r, a+tau/n]
                strip = [bm.verts.new(at(degrees(b), r, z)) for b in angles]
                if last:
                    for i in (0, 1):
                        m = int((i == 1) == (side == 1))
                        W, H = [self.tile_uv, self.roll_uv][m]
                        st = [(b*r/W, y/H) for b, y in [(prev[i], z0), (prev[i+1], z0),
                              (angles[i+1], z), (angles[i], z)]]
                        panel([last[i], last[i+1], strip[i+1], strip[i]], m, st)
                last, prev, z0 = strip, angles, z

        # Gores let the same hexagons stay nearly true to size up the ogive.
        heights = sorted({shoulder, cap, *np.linspace(shoulder, self.joint, 14),
                          *np.linspace(self.joint, h, 6)})
        height, length = wrap, wrap
        for z in heights:
            rb, rt = self.radius(height), self.radius(z)
            end = length+hypot(rb-rt, z-height)
            tip = z == h
            hi = ([bm.verts.new((0, 0, h))]*n if tip else
                  [bm.verts.new(at(i*360/n, rt, z)) for i in range(n)])
            for i in range(n):
                j = (i+1)%n
                angle = tau*(i+.5)/n
                deg = abs(degrees(angle)-180)
                limit = min(p["tile_layout"]["flap_wrap_deg"], 96+14*(z-wrap))
                tiled = (height >= cap or deg >= 180-limit)
                m = 0 if tiled else 1
                W, H = [self.tile_uv, self.roll_uv][m]
                mid = (i//10+.5)*tau/8
                st = [((mid*r + (tau*k/n-mid)*rad)/W, y/H)
                      for k, rad, y in [(i, rb, length), (i+1, rb, length), (i+1, rt, end), (i, rt, end)]]
                pts = [lo[i], lo[j], hi[j], hi[i]]
                panel(pts[:3] if tip else pts, m, st)
            lo, height, length = hi, z, end
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=.00001)
        body = parts._object("ship_body", bm, mats, parts.frame())
        # Split the shell normal from the edge of the thin folded lip.
        normals = []
        for v in body.data.vertices:
            x, y, z = v.co
            if z < shoulder and hypot(x, y) > r-.015:
                normals.append(Vector((x, y, 0)).normalized())
            else:
                normals.append(v.normal)
        body.data.normals_split_custom_set_from_vertices(normals)

    def flaps(self, side, fore):
        p, hinge = self.p, self.p["flap_hinges"]
        tag = "forward" if fore else "aft"
        f = p[tag+"_flap"]
        side_tag = "left" if side == 1 else "right"
        name = f"ship_{tag}_{side_tag}"
        a = side*(90+f["sweep_deg"])
        span, front = at(a), at(a-90*side)
        ext = hinge[tag+"_standoff"]
        origin = Vector((0, 0, 0)) if fore else at(90*side, self.r)
        z0 = self.top-f["bottom_below_tip"] if fore else .035
        z1 = z0 + f["root_chord"]
        tip = z0 - f.get("tip_drop", 0)
        tip_top = tip + f["tip_chord"]
        x1 = (self.r if fore else 0)+f["span"]
        thick = .22 if fore else .43

        def root(z):
            return self.radius(z)+ext if fore else ext

        def point(x, z, depth=0):
            return origin + span*x + front*depth + Vector((0, 0, z))

        # The inboard edge tracks the changing radius of the ogive.
        rootline = [(root(z), z) for z in np.linspace(z0, z1, 6 if fore else 2)]
        outline = [rootline[0], (x1-.07, tip), (x1, tip+.07), (x1, tip_top-.09),
                   (x1-.045, tip_top), *reversed(rootline[1:])]
        wing = foil(name, outline, point, front, thick, self.tiles, STEEL if fore else self.tiles, DARK)
        tiling.plane_uv(wing, span, *self.tile_uv)
        rail(name+"_nose", [(root(z1)+.04, z1-.09), (x1-.078, tip_top-.038)], point,
             thick*.30, TILE)
        rail(name+"_tip", [(x1, tip+.11), (x1, tip_top-.1)], point, thick*.30, STEEL)
        rail(name+"_cove", rootline, point, thick*.38, DARK)
        rail(name+"_gasket", [(r-.07, z) for r, z in rootline],
             lambda x, z: point(x, z, thick*.22), thick*.19, TILE)

        # Rod between a steel cheek on the flap and the torqued bearing blocks.
        axis = [(r-ext*.44, z) for r, z in rootline]
        rail(name+"_pin", axis, point, hinge["rod_radius"], STEEL, 8)
        for j, t in enumerate(hinge[tag+"_brackets"]):
            z = z0+(z1-z0)*t
            x = root(z)
            b = hinge["bracket"]
            parts.box(name+f"_clevis_{j}", (ext+.32, thick+.13, b),
                      point(x-ext*.5, z), roll_deg=a, material=DARK)
            parts.cylinder(name+f"_bushing_{j}", .133, b+.29, point(x-ext*.44, z),
                           material=STEEL, segments=10)
            parts.cylinder(name+f"_bolt_{j}", .091, .055, point(x-ext*.48, z, -thick/2-.066),
                           direction=front, material=STEEL, segments=6)

            parts.cylinder(name+f"_nut_{j}", .064, .06, point(x-ext*.48, z, thick/2+.074),
                           direction=front, material="raptor_steel", segments=6)

        if fore:
            # Leeward folded seam, and two acute fillets closing the ends of
            # the hinge gap. Bare backs pick up the sky in the pad photograph.
            rail(name+"_fold", [(root(z0)+.14, z0+.05), (x1-.11, tip+.105), (x1-.106, tip_top-.11)],
                 lambda x, z: point(x, z, -thick/2), .029, DARK)
            for j, z in enumerate([z0+.19, z1-.19]):
                x = root(z)
                foil(name+f"_foot_{j}", [(x-.44, z-.32), (x+.11, z-.19), (x+.08, z+.16), (x-.53, z+.32)],
                     point, front, thick+.22, TILE, DARK)
            return

        foil(name+"_seal", [(-.025, .055), (ext+.025, .055), (ext+.025, z1-.1), (-.025, z1-.1)],
             lambda x, z: point(x, z, .09), front, .09, TILE, DARK)
        fair = p["aft_flap_housing"]
        za, u = z1-.17, fair["stands_out"]
        wedge = [(-.13, za-.5), (u, za), (u, za+fair["outer_height"]), (-.13, za+fair["height"])]
        foil(name+"_fairing", wedge, point, front, fair["width"], TILE, STEEL, DARK)
        # Lower trailing panel on the back, with the four alternating rows of
        # perforations and the line which climbs to the top of the tip strip.
        depth = -.5*thick

        def aft(x, z):
            return point(x, z, depth)

        kick = [(ext+.02, .075), (x1-.055, .075), (x1-.055, 2.48), (ext+.02, 2.31)]
        foil(name+"_plate", kick, aft, front, .088, STEEL, STEEL)
        centres = [point(ext+.34+.52*(i+.5*(j%2)), .75+.415*j, depth-.043)
                   for j in range(4) for i in range(5-j%2)]
        socket_field(name+"_sockets", centres, .149, -front)
        rail(name+"_tube", [(x1-.32, .16), (x1-.25, .28), (x1-.25, tip_top-.44),
                            (x1-.44, tip_top-.24), (ext+.22, z1-.31)], aft, .058, STEEL)
        rail(name+"_edge", [(ext+.18, .15), (x1-.08, .15), (x1-.08, tip_top-.1)], aft, .071, DARK)
        rail(name+"_supply", [(ext-.41, 1.04), (ext-.19, 1.04), (ext-.06, 1.22), (ext-.06, 2.41),
                              (ext-.22, 2.61), (ext-.42, 2.61)], aft, .077, STEEL, 8)

    def bay(self, spec):
        e = self.p["engines"]
        inside = self.r - e["skirt_wall"]
        sr = e["skirt_rings"]
        bore = bore_material(spec["materials"]["bore"])
        for tag, prop, key in (("sl", "sl", "raptor3"), ("vac", "rvac", "raptor3vac")):
            engine = engines.load(spec, key)
            # Omit secondary plumbing behind the chambers in the installed
            # assembly. Keep the feed duct, pump, manifolds and nozzle hoops.
            hidden = {"turbopump_volute", "ring_upper", "ribbed_duct_elbow"}
            engine["parts"] = [p for p in engine["parts"] if p["name"] not in hidden]
            for p in engine["parts"]:
                if p["name"] == "s_pipe":
                    # Eight stations already describe the S-bend. Keep the
                    # connection to the throat manifold on each engine.
                    p.update(segments=8, bend_radius=0.)
            install = engines.cluster(engine)
            nozzle = engine["nozzle"]
            for i, a in enumerate(e[prop+"_angles_deg"]):
                xyz = at(a, e[prop+"_ring_radius"], e[prop+"_exit_above_base"])
                parts_e = install(f"ship_engine_{tag}_{i}", xyz, a+e[prop+"_roll_deg"])
                if i == 0:
                    count = nozzle["tubes"]["count"]["value"] if tag == "vac" else 180
                    line_bell(parts_e[0].data, nozzle["length"]["value"], count, bore)
            exit_r = nozzle["exit_diameter"]["value"]/2 + nozzle["wall"]["value"]
            if e[prop+"_ring_radius"]+exit_r > (inside-sr["stands_in"])*cos(pi/96):
                raise ValueError("Installed nozzle envelope touches a skirt stiffener")

        # Ring flanges on the inside, with a narrow upper return. At the
        # first flange use 96 segments to clear the full vacuum lip envelope.
        bm = bmesh.new()
        ri = inside-sr["stands_in"]
        for i, z in enumerate(np.linspace(sr["from"], sr["to"], sr["count"])):
            parts._lathe(bm, [(ri, z+sr["height"]), (ri, z), (inside+.012, z)], 96 if i == 0 else 48)
        parts._object("ship_internal_frames", bm, "raptor_steel", parts.frame(), smooth=True)
        b = e["rvac_brackets"]
        for i, a in enumerate(e["rvac_angles_deg"]):
            for j, side in enumerate((-1, 1)):
                az = a+side*b["offset_deg"]
                xyz = at(az, inside-b["size"][0]/2, b["z"])
                parts.box(f"ship_bay_mount_{i}_{j}", b["size"], xyz, roll_deg=az, material=DARK)
                parts.strut(f"ship_bay_brace_{i}_{j}", at(az, inside-.01, .13), at(az, inside-.42, 1.05),
                            radius=.087, material=STEEL)

        # Cable paths follow the sloping cone of the bulkhead.
        bc = self.p["bay_cables"]
        s, h = np.transpose(e["aft_dome"])
        for i, run in enumerate(bc["runs"]):
            path = [at(a, r, np.interp(r, s, h)-bc["hang"]) for r, a in run]
            parts.tube(f"ship_bay_lacing_{i}", path, bc["diameter"]/2, material="bay_cable",
                       segments=6, bend_radius=.31, bend_steps=2)

        drive = self.p["flap_actuators"]
        length, width, height = drive["housing"]
        n = drive["motors"]
        for a in (90, 270):
            parts.box(f"ship_drive_{a}", drive["housing"], at(a, inside-length/2, drive["z"]),
                      roll_deg=a, material="aft_dome_plate")
            for i in range(n):
                centre = at(a, inside-length, drive["z"]+.15*height) + at(a+90, width*((i+.5)/n-.5))
                r, l = drive["motor_diameter"]/2, drive["motor_length"]
                parts.lathe(f"ship_motor_{a}_{i}", [(r, -.03), (r, l-.035), (.8*r, l), (0, l)],
                            location=centre, direction=-at(a), segments=8, material=STEEL)

    def trim(self):
        # The stitched steel courses at the three major transitions are
        # interrupted by the two raceways. Draw their small vertical straps
        # as low facets sharing the radial sectors of the hull.
        bm = bmesh.new()
        r = self.r
        for z in self.p["bands"]["stations"]:
            for i in range(40):
                matrix = parts.frame(roll_deg=92.25+4.5*i)
                parts._lathe(bm, [(r-.008, z-.046), (r+.025, z-.034), (r+.025, z+.039), (r-.008, z+.068)],
                             1, matrix, sweep_deg=4.5)
                for a in (91.125, 93.375):
                    mat = parts.frame(roll_deg=a+4.5*i)
                    parts._lathe(bm, [(r-.012, z+.04), (r+.032, z+.03), (r+.027, z+.21), (r-.012, z+.31)],
                                 1, mat, sweep_deg=.65)
        parts._object("ship_steel_courses", bm, STEEL, parts.frame(), smooth=True)

        # Channel at the top of the ribbed skirt, return lip at the lower cut.
        for name, z, t in (("lip", .08, .079), ("strap", 4.8, .04), ("cap", 6.45, .068)):
            rail = parts.lathe("ship_skirt_"+name, [(r-.01, z-t), (r+.044, z-t*.82),
                               (r+.044, z+t*.82), (r-.01, z+t)], segments=42,
                               sweep_deg=174, roll_deg=180, material=STEEL)
            for face in rail.data.polygons:
                face.use_smooth = abs(face.normal.z) < .4

    def raceway(self, p, a):
        r = self.r
        w, h = p["width"]/2, p["stands_out"]
        z0, z1 = self.top-p["bottom_below_tip"], self.top-p["top_below_tip"]
        # The covers taper to an ogival point. Raised sleeves bridge the
        # otherwise straight runs where they jog across the tank seams.
        profile = [(1, -.13), (1, .19), (.84, .76), (.59, 1), (-.59, 1), (-.84, .76),
                   (-1, .19), (-1, -.13)]
        rows = [(z0, .35), (z0+.26, 1), (6.78, 1.14), (7.08, 1), (17.56, 1), (17.92, 1.03),
                (24.64, 1.03), (25.05, 1.15), (26.93, 1.15), (27.65, 1), (33.93, 1), (34.62, 1.15),
                (z1-p["point_length"], 1.15), (z1, .08)]
        bm = bmesh.new()

        def run(stations, collar=False):
            last = []
            for z, k in stations:
                this = [bm.verts.new((r+h*y*k, x*w*k, z)) for x, y in profile]
                if last:
                    for j in range(1, len(profile)):
                        face = bm.faces.new([last[j-1], this[j-1], this[j], last[j]])
                        face.material_index = (0 if j in (1, 7) else 1) if not collar else 2
                        face.smooth = j in (2, 3, 5, 6)
                else:
                    bm.faces.new(this).material_index = 1
                last = this
            bm.faces.new(last[::-1]).material_index = 1

        run(rows)
        zs, scales = np.transpose(rows)
        for z in (5.2, 7.15, 11.8, 17.76, 22.48, 25.15, 27, 31.64, 34.3, 35.97):
            k = np.interp(z, zs, scales)
            run([(z+dz, k*dk) for dz, dk in [(-.12, .97), (-.065, 1.09), (.065, 1.09), (.12, .97)]], True)
        obj = parts._object(f"ship_raceway_{a}", bm, [DARK, self.roll, "raptor_steel"], parts.frame(roll_deg=a))
        tiling.plane_uv(obj, at(a+90), *self.roll_uv)

    def lee(self):
        p, r = self.p, self.r
        for a in p["raceways"]["angles_deg"]:
            self.raceway(p["raceways"], a)
        # Separate leeward tile islands, each curved to the parent shell.
        patch = p["tile_patches"]
        for j, s in enumerate(patch["patches"]):
            z = self.top-s["below_tip"]
            h = s["height"]/2
            out = r+patch["stands_out"]
            for side in (-1, 1):
                a = 180+side*s["from_tower_deg"]
                arc = degrees(s["width"]/r)
                obj = parts.lathe(f"ship_patch_{j}_{a}", [(r-.018, z-h), (out, z-h), (out, z+h), (r-.018, z+h)],
                                  material=[self.tiles, DARK], segments=14, sweep_deg=arc, roll_deg=a)
                for f in obj.data.polygons:
                    if f.normal.xy.dot(f.center.xy) < r-.01:
                        f.material_index = 1
                        f.use_smooth = False
                tiling.cyl_uv(obj, *self.tile_uv, r)

        # Deployment slot. Roll the pill-shaped line and its seal onto the
        # cylinder so the ends meet the wall even under a grazing view.
        Z, W, H = 38.61, 3.61, .54
        for index, (offset, radius, mat) in enumerate(((0, .023, "raptor_steel"), (.055, .018, STEEL))):
            path = []
            for sign in (1, -1):
                for d in np.linspace(-W, W, 25):
                    path.append(at(180+degrees(sign*d/r), r+.008, Z+sign*(H+offset)))
                for t in np.linspace(0, pi, 11)[1:-1]:
                    x = sign*(W+(H+offset)*sin(t))
                    path.append(at(180+degrees(x/r), r+.008, Z+sign*(H+offset)*cos(t)))
            parts.tube(f"ship_pez_{index}", path+[path[0]], radius, material=mat, segments=6)

        # Full-diameter shoulder collars and reduced, darkened wear faces.
        for key in ("aft_fittings", "catch_pins"):
            f = p[key]
            z = f["z"] if "z" in f else self.top-f["below_tip"]
            b, q, l = f["bevel"], f["diameter"]/2, f["stands_out"]
            prof = [(q+.12, -.08), (q+.12, .061), (q+.07, .115), (q, .115),
                    (q, l-2*b), (q+.02, l-b), (q-b, l), (q-2*b, l-.018), (0, l-.018)]
            for side in (-1, 1):
                a = 180+side*f["from_tower_deg"]
                obj = parts.lathe(f"ship_{key}_{a}", prof, at(a, r, z), at(a), segments=20,
                                  material=[STEEL, "raptor_steel", PORT])
                for face in obj.data.polygons:
                    face.material_index = 2 if len(face.vertices) == 3 else int(face.center.z < .12)
                    face.use_smooth = abs(face.normal.z) < .52

        for i, port in enumerate(p["ports"]["list"]):
            a = port["deg"]
            z = self.top-port["below_tip"]
            outward = at(a, 1, (self.radius(z-.005)-self.radius(z+.005))/.01).normalized()
            c = at(a, self.radius(z)+port.get("lift", 0), z)
            q = port["size"]/2
            if port.get("shape") == "square":
                # The flat optical window has a folded lower lip.
                parts.box("ship_aperture_frame", (2*q+.09, 2*q+.09, .18),
                          c, outward, a, material="raptor_steel")
                parts.box("ship_aperture", (2*q, 2*q, .05), c+outward*.08, outward, a, material=PORT)
            else:
                self.vent(f"ship_port_{i}", c, outward, q)
        for a in (169, 191):
            for z in (9.1, 34.2):
                self.vent(f"ship_drogue_{a}_{int(z)}", at(a, r, z), at(a), .28, True)

    @staticmethod
    def vent(name, c, outward, radius, cup=False):
        q = radius
        h = .16 if cup else .047
        contour = [(q+.05, -.055), (q+.04, h*.72), (q, h), (q*(.58 if cup else .9), .016), (0, .016)]
        part = parts.lathe(name, contour, c, outward, segments=16 if cup else 12,
                           material=[STEEL, "raptor_steel", PORT])
        for face in part.data.polygons:
            if len(face.vertices) == 3:
                face.material_index = 2
            elif face.normal.xy.dot(face.center.xy) < 0:
                face.material_index = 1


def build(spec):
    with parts.assembly("ship", core=True):
        s = Ship(spec)
        s.hull()
        s.bay(spec)
        s.lee()
        s.trim()
        for side in (-1, 1):
            s.flaps(side, True)
            s.flaps(side, False)
