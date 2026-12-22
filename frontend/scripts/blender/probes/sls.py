"""Artemis II Block 1 crew vehicle. See specs/sls.json for measurements and estimates.

Blender metres above the booster exits. The tower is on +Y, out of the way
of the camera at -Y. Assembly boundaries are the actual staging interfaces.
"""
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from lib import checks, includes, materials, parts, textures, tiling

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "sls" / "textures"
Z = Vector((0, 0, 1))
WHITE, BLACK, METAL, GOLD = "enamel", "fiducial", "alloy", "insulation"


def p(r, deg, z=0, x=0):
    a = math.radians(deg)
    return Vector((x+r*math.cos(a), r*math.sin(a), z))


def spin(name, profile, mat, n=48, **kw):
    obj = parts.lathe(name, profile, material=mat, segments=n, **kw)
    obj.data.set_sharp_from_angle(angle=.64)
    return obj


def skin(name, r, a, b, mat, n=48, x=0):
    return spin(name, [(r, a), (r, b)], mat, n, location=(x, 0, 0))


def ring(name, r, a, b, mat, n=48, x=0, depth=.045):
    return spin(name, [(r, a), (r, b), (r-depth, b), (r-depth, a)], mat, n,
                closed=True, location=(x, 0, 0))


def pad(name, deg, z, r, width, height, depth, mat, x=0):
    return parts.box(name, (depth, width, height), p(r, deg, z, x), material=mat, roll_deg=deg)


def port(name, deg, z, r, size, mat, x=0, depth=.08, n=12):
    return parts.cylinder(name, size, depth, p(r, deg, z, x), p(1, deg), material=mat, segments=n)


def image(name):
    return bpy.data.images.load(str(ROOT / "refs" / "sls" / "markings" / f"{name}.png"), check_existing=True)


def mark(name):
    return materials.image(f"sls_{name}", image(name), cutout=True, metallic=.04, roughness=.48)


def finish(name, rgb):
    return materials.image(name, textures._save(name, rgb, str(OUT), "sRGB"),
                           metallic=.04, roughness=.54)


def flag(colours):
    h = 104
    rgb = np.full((h, 198, 3), colours[WHITE], np.float32)
    for row in range(0, 13, 2):
        rgb[row*8:row*8+8] = colours["stripe"]
    rgb[:56, :79] = colours["union"]
    for i in range(9):
        for j in range(6-i%2):
            u, v = 6+j*13+6*(i%2), 4+i*6
            rgb[v:v+3, u:u+3] = colours[WHITE]
    return finish("sls_flag", rgb[::-1])


def america(rgb, colours):
    """Hand trace from guide p.38. Ribbon paths in a normalized 100 x 60 box."""
    h, w, _ = rgb.shape
    y, x = np.mgrid[:h, :w] * np.array([85/h, 100/w])[:, None, None]
    for i, glyph in enumerate([
        '40 60 99 79 67 37 29 09|52 45 65', '00 20 54 80 90 99 79 73 57 23 29 09',
        '00 90 91 21 24 74 75 25 28 98 99 09', '00 70 91 94 65 99 79 45 25 29 09|21 71 74 24',
        '20 80 81 61 68 88 89 29 28 48 41 21', '10 90 92 72 71 31 28 78 77 97 99 19 05',
        '40 60 99 79 67 37 29 09|52 45 65',
    ]):
        u, v = (x-i*14.25)*.76, y*.49
        mask = np.zeros_like(y, dtype=bool)
        for path in glyph.split('|'):
            pts = [(int(a), int(b)) for a, b in path.split()]
            for (a, b), (c, d) in zip(pts, pts[1:]+pts[:1]):
                if b != d:
                    mask ^= ((v < b) != (v < d)) & (u < (c-a)*(v-b)/(d-b)+a)
        rgb[mask] = colours[BLACK]
    y -= 24
    # Two passes leave the white stripe through the middle of each ribbon.
    for colour, shift in [("union", 8), ("stripe", 0)]:
        for curve in [
            [(0, 7), (27, -2), (51, 25), (1, 36)],
            [(34, 13), (55, -2), (102, 0), (95, 32)],
            [(95, 32), (89, 56), (67, 51), (76, 18)],
            [(36, 23), (60, 12), (85, 63), (1, 39)],
        ]:
            for t in np.linspace(0, 1, 46):
                a, b = np.array([(1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3]) @ curve
                rgb[(x-a)**2+(y-b-shift)**2 < 10] = colours[colour]


def case_paint(colours, side):
    """Permanent flight-test roll targets, case seams and two mission markings."""
    w, h = 512, 2048
    rgb = np.full((h, w, 3), colours[WHITE], np.float32)
    rows = np.linspace(4.3, 49.25, h)[:, None]
    turns = (np.arange(w)[None, :]+.5)/w
    for z in [6.95, 10.4, 13.75, 17.4, 21.4, 25.4, 29.5, 33.42, 37.44, 41.42, 45.38, 48.2]:
        rgb[np.abs(rows[:, 0]-z)<.045] *= .79
    for z in [7.6, 10.45, 13.75, 17.4, 25.4, 33.42, 41.42, 45.38, 48.4]:
        rgb[np.abs(rows[:, 0]-z)<(.31 if z>48 else .11)] = colours[BLACK]
    for z in (9.0, 15.4, 31.35, 43.4):
        cells = (np.floor(turns*36)+np.floor((rows-z)/.333))%2
        rgb[(abs(rows-z)<.333) & (cells==1)] = colours[BLACK]
    for z in (14.25, 44.45):
        cells = (np.floor((turns*8+.5)*3)+np.floor((rows-z)/.5))%2
        rgb[(abs(rows-z)<.5) & (cells==1) & (abs((turns*8+.5)%1-.5)<.32)] = colours[BLACK]
    # The worms both read from the nose to the skirt, outboard of the bars.
    for z in (19.42, 23.42, 27.45, 35.43):
        dx = (turns-.5)*11.62+side*.53
        rgb[(abs(rows-z)<1.65) & (abs(dx-np.sign(rows-z)*.175)<.174)] = colours[BLACK]
    mask = image("worm")
    a = np.array(mask.pixels[:]).reshape(*mask.size[::-1], 4)[:, :, 3].T[::-1]
    y0, x0 = round((25.4-4.3)/44.95*h)-180, w//2+side*46-50
    patch = rgb[y0:y0+360, x0:x0+100]
    patch[a[np.arange(360)[:, None]*a.shape[0]//360, np.arange(100)*a.shape[1]//100]>.5] = colours["stripe"]
    y = round((39.64-4.3)/44.95*h)
    america(rgb[y-58:y+58, w//2-73:w//2+73][::-1], colours)
    return finish(f"sls_case_{side}", rgb)


def wrap(obj, bottom, top):
    mesh = obj.data
    uv = mesh.uv_layers.new()
    for face in mesh.polygons:
        mid = math.atan2(face.center.y, face.center.x)/math.tau+.75
        for k in face.loop_indices:
            pt = mesh.vertices[mesh.loops[k].vertex_index].co
            u = math.atan2(pt.y, pt.x)/math.tau+.75
            uv.data[k].uv = (u+round(mid-u)-math.floor(mid), (pt.z-bottom)/(top-bottom))


def foam(entry):
    """Low-contrast spray tracks and grain, repeated around the tank skin."""
    rng = np.random.default_rng(250)
    y, x = np.mgrid[:256, :256]/256
    tracks = np.sin(math.tau*(y*18+x))*.018 + np.cos(math.tau*(y*3+x))*.017
    grain = rng.normal(0, .027, y.shape)
    rgb = tiling.srgb(entry["hex"])*(1+tracks+grain)[..., None]
    a = rng.normal(0, .068, (*y.shape, 3))
    a[..., 2] = 1
    a[..., 1] += tracks*.88
    a /= np.linalg.norm(a, axis=2, keepdims=True)
    return materials.image("spray", tiling.image("sls", "spray_base", rgb.astype(np.float32), "sRGB"),
                           tiling.image("sls", "spray_normal", (.5+.5*a).astype(np.float32), "Non-Color"),
                           metallic=0, roughness=.86)


def booster(side, colours):
    tag = "srb_l" if side<0 else "srb_r"
    x = side*6.2
    with parts.assembly(tag):
        spin(tag+"_exit", [(1.82, 0), (1.89, .075), (1.61, 1.2), (1.22, 2.1), (1.06, 2.9),
                           (0, 2.9), (0, 2.77), (.86, 2.77), (1.12, 2.05), (1.52, 1.18), (1.76, 0)],
             "graphite", 48, location=(x, 0, 0), closed=True)
        skin(tag+"_throat", 1.7, .97, 1.08, "dark_metal", 48, x)
        spin(tag+"_skirt", [(1.12, 2.37), (2.31, 2.37), (2.42, 1.94), (2.53, 1.94), (2.53, 2.23),
                          (1.87, 4.23), (1.85, 4.43)], WHITE, 48, location=(x, 0, 0))
        # Four aft separation motors lie below the larger TVC housings.
        for i, deg in enumerate([0, 90, 180, 270]):
            pad(f"{tag}_tvc_{i}", deg+45, 3.43, 2.1, .52, 1.05, .43, WHITE, x)
            pad(f"{tag}_foot_{i}", deg+45, 2.1, 2.42, .54, .32, .27, METAL, x)
            port(f"{tag}_aft_bsm_{i}", deg, 2.75, 2.22, .18, BLACK, x, .17)
        paint = case_paint(colours, side)
        for i, (a, b) in enumerate(zip([4.3, 10.45, 17.4, 25.4, 33.42, 41.42],
                                     [10.45, 17.4, 25.4, 33.42, 41.42, 49.25])):
            obj = skin(f"{tag}_section_{i}", 1.85, a, b, paint, 48, x)
            wrap(obj, 4.3, 49.25)
        for i, z in enumerate([10.45, 17.4, 25.4, 33.42, 41.42]):
            ring(f"{tag}_joint_{i}", 1.88, z-.069, z+.069, BLACK, 48, x)
        ring(tag+"_attach", 1.995, 6.51, 7.23, WHITE, 48, x, .17)
        pad(tag+"_forward_joint", 0, 46.3, x-side*1.9, .83, .93, .36, METAL)
        # Outboard systems tunnel, with cleats and case clamps.
        deg = 0 if side>0 else 180
        pad(tag+"_tunnel", deg, 25.74, 1.87, .46, 42.92, .22, WHITE, x)
        for i, z in enumerate([7.2, 10.45, 13.75, 17.4, 21.4, 25.4, 29.5, 33.42, 37.44, 41.42, 45.38]):
            pad(f"{tag}_cleat_{i}", deg, z, 1.935, .53, .083, .13, METAL, x)
        spin(tag+"_nose", [(1.85, 49.2), (1.84, 49.48), (.34, 53.73), (.19, 53.89), (0, 53.9)],
             WHITE, 48, location=(x, 0, 0))
        ring(tag+"_lip", 1.876, 49.04, 49.19, METAL, 48, x)
        for i in range(4):
            port(f"{tag}_fwd_bsm_{i}", deg+(-21+14*i), 49.86, 1.63, .144, BLACK, x, .21)
        for i, z in enumerate([6.63, 7.12]):
            parts.strut(f"{tag}_brace_{i}", (side*4.52, .92, z), (side*3.97, 1.31, z-.32), .109, 8, METAL)


def installed_bell(spec):
    """Flight and gallery LOD of the RS-25. One linked mesh, one finish.

    Keep the measured contour and all eight raised hoops. At launch scale
    the fluting, clamp highlights and axial wraps fit in a repeating strip.
    The powerhead is inside the insulated engine section.
    """
    engine = includes.spec(spec, "rs25")
    drawing = engine["from_drawing"]
    heights, radii = np.array(drawing["profile"]).T
    lip = engine["dimensions"]["exit"]["value"] / 2
    wall = radii[0] - lip
    palette = engine["materials"]
    colour = {k: tiling.srgb(v["hex"]) for k, v in palette.items()}
    # Two wraps in each of five repeats, one with an offset at the third hoop.
    v, u = np.mgrid[0:1:224j, 0:1:96j]
    z = v * heights[-1]
    band = np.minimum.reduce([abs(z-h) for h in drawing["ribs"]])
    d = np.minimum(abs(u-.26-.04*v), abs(u-.76+.13*((z>.846) & (z<1.144))))
    d = np.minimum(d, np.hypot(np.maximum(0, abs(u-.695)-.065),
                               np.minimum(abs(z-.846), abs(z-1.144))))
    light = (.92 + .18*tiling._noise(*z.shape, 20, 24, 41) + .12*tiling._noise(*z.shape, 65, 2, 45)
             + .05*np.cos(math.tau*u*29) - .2*np.exp(-(band/.063)**2))
    paint = light[..., None] * colour["graphite"]
    paint[(z>.079) & (z<.34)] = colour["anodized"]
    paint[(z<.079) | (band<.034)] = colour["carbon"]
    paint[(band>.024) & (band<.036)] = colour["nickel"]
    paint[d<.036] = colour["carbon"]
    paint[(d<.016) | ((d<.042) & (band<.046))] = colour["cast"]
    paint[(d<.013) & (band<.036)] = colour["nickel"]
    lining = colour["smoke"] * ((1-.87*v) * (.83+.16*np.cos(math.tau*21*u)))[..., None]
    atlas = np.concatenate([paint, lining], axis=0).astype(np.float32)
    finish = materials.image("sls_rs25", tiling.image("sls", "sls_rs25", atlas, "sRGB"),
                             metallic=.48, roughness=.49)

    # Round cuff, jacket and paired shoulders at the measured ring stations.
    profile = [(lip, 0), (1.206, 0), (1.215, .068), (1.169, .079)]
    for h in drawing["ribs"]:
        for dz, dr in [(-.036, 0), (0, .038), (.036, 0)]:
            profile.append((float(np.interp(h+dz, heights, radii))+dr, h+dz))
    profile.append((radii[-1], heights[-1]))
    outer = len(profile)
    profile.extend([(0, 2.77), (.186, 2.74), (.354, 2.665)])
    profile.extend((r-wall, z) for z, r in reversed(drawing["profile"][::2]))
    bm = bmesh.new()
    rings = parts._lathe(bm, profile, 24)
    uv = bm.loops.layers.uv.new()
    inside = {vert for ring in rings[outer:] for vert in ring}
    for face in bm.faces:
        c = face.calc_center_median()
        centre = math.atan2(c.y, c.x)
        for loop in face.loops:
            x, y, z = loop.vert.co
            a = math.atan2(y, x) if x or y else centre
            a = centre + (a-centre+math.pi) % math.tau - math.pi
            inner = loop.vert in inside
            t = min(z / (2.77 if inner else heights[-1]), 1)
            loop[uv].uv = (5*a/math.tau, (.012+.976*t+int(inner))*.5)
    obj = parts._object("rs25_0", bm, finish, parts.frame((0, 0, .83), Z), smooth=True)
    obj.data.set_sharp_from_angle(angle=.68)
    return obj


def engine_deck(spec):
    spin("thrust_plate", [(0, 3.72), (3.96, 3.72), (4.205, 3.95), (4.205, 10.58), (0, 10.58)], WHITE, 72)
    ring("engine_collar", 4.234, 5.34, 5.49, METAL, 72)
    parts.cylinder("drain", .79, .14, (0, 0, 3.61), segments=28, material=METAL)
    port("purge", 90, 7.25, 4.1, .45, "dark_metal", depth=.2)
    master = installed_bell(spec)
    for i, deg in enumerate([45, 135, 225, 315]):
        place = p(2.05*math.sqrt(2), deg)
        bell = master if i == 0 else master.copy()
        if i:
            bell.name = f"rs25_{i}"
            parts.collection().objects.link(bell)
        bell.location = place + Vector((0, 0, .83))
        bell.rotation_euler.z = math.radians(i*90)
        spin(f"boot_{i}", [(.49, 3.37), (.61, 3.16), (.8, 3.13), (.97, 3.17), (1.33, 3.34), (1.37, 3.8)],
             "dark_metal", 24, location=place)
        spin(f"shield_{i}", [(1.32, 3.44), (1.445, 3.44), (1.47, 3.76), (1.46, 4.39), (1.25, 5.38)],
             WHITE, 24, location=place)
        pad(f"fairing_{i}", deg, 4.7, 4.27, .55, 1.1, .16, WHITE)
        pad(f"vent_{i}", deg, 4.7, 4.36, .27, .41, .043, BLACK)
        pad(f"hatch_{i}", deg+29, 6.49, 4.2, .86, 1, .07, METAL)
        pad(f"cover_{i}", deg+29, 6.49, 4.24, .77, .9, .055, WHITE)
        for j in range(2):
            pad(f"target_{i}_{j}", deg+42+j*6, 6.29+.43*j, 4.21, .44, .44, .045, BLACK)


def tankage(entry):
    r = 4.205
    barrel = skin("tank", r, 10.54, 65.43, foam(entry), 72)
    tiling.cyl_uv(barrel, math.tau*r/3, 7.28, r)
    for i, (z, w) in enumerate([(10.56, .66), (43.63, 1.24), (50.27, 1.16), (62.26, .88), (65.32, .22)]):
        ring(f"spray_joint_{i}", 4.222, z-w*.5, z+w*.5, GOLD, 72)
    for i in range(64):
        pad(f"intertank_{i}", i*5.625, 46.95, r, .046, 5.75, .039, "rib")
    for i in range(12):
        deg = 30*i
        for j, (z, s) in enumerate([(51.65, .19), (54.6, .127), (60.11, .11)]):
            port(f"plug_{i}_{j}", deg+8, z, 4.191, s, GOLD, depth=.029, n=6)
        pad(f"foam_tab_{i}", deg, 44.45, 4.213, .14, .52, .05, GOLD)
    for i in range(4):
        deg = i*90
        pad(f"access_{i}", deg-22, 46.04, 4.22, .69, .96, .062, WHITE)
        for j in range(2):
            for k in range(2):
                pad(f"tracking_{i}_{j}_{k}", deg+3.2-6.4*k, 64.35+.47*j, 4.214, .465, .469, .042,
                    BLACK if j==k else WHITE)
    for i, deg in enumerate([-90, 90]):
        # Foam-insulated oxygen feedlines. Each dogleg ends in the intertank.
        parts.cylinder(f"lox_{i}", .254, 35.23, p(4.55, deg, 10.14), segments=16, material=GOLD)
        parts.strut(f"elbow_{i}", p(4.55, deg, 45.25), p(4.15, deg, 46.49), .28, 14, GOLD)
        spin(f"bonnet_{i}", [(.443, 45.13), (.443, 45.87), (.31, 46.51), (0, 46.77)],
             WHITE, 16, location=p(4.3, deg))
        parts.strut(f"lower_{i}", p(4.55, deg, 10.34), p(4.05, deg, 8.78), .22, 14, GOLD)
        for j, z in enumerate(np.linspace(10.81, 42.91, 10)):
            pad(f"plate_{i}_{j}", deg, z, 4.22, .99, .72, .09, GOLD)
            pad(f"bracket_{i}_{j}", deg, z, 4.38, .4, .19, .37, METAL)
            skin(f"clamp_{i}_{j}", .315, z-.103, z+.103, GOLD, 12).location=p(4.55, deg)
    pad("systems_tunnel", 100, 27.3, 4.29, .68, 36, .27, GOLD)
    for i, deg in enumerate([73, 76]):
        parts.cylinder(f"press_{i}", .08, 54.06, p(4.27, deg, 9.05), segments=8, material=METAL)
        for j, z in enumerate(np.arange(10.3, 62, 4.01)):
            pad(f"clip_{i}_{j}", deg, z, 4.24, .242, .138, .245, GOLD)
    for i, z in enumerate([46.4, 63.3]):
        pad(f"interface_{i}", 90, z, 4.202, .83, .73, .117, WHITE)
    # Open interstage shell at separation. The visible forward face of the core
    # is a dome below the nested ICPS engine.
    spin("forward_bulkhead", [(4.2, 65.35), (3.92, 65.37), (3.26, 65.42), (0, 65.42)], GOLD, 72)
    spin("lvsa", [(4.19, 65.43), (4.19, 65.65), (2.515, 73.58), (2.515, 73.81),
                 (2.43, 73.81), (2.43, 73.58), (4.1, 65.57), (4.1, 65.43)], GOLD, 72, closed=True)
    for i in range(16):
        a = i*22.5
        parts.strut(f"seam_{i}", p(4.192, a, 65.65), p(2.519, a, 73.58), .026, 5, "rib")
    parts.cylinder("lvsa_hatch", .53, .091, p(3.585, -57, 68.34), p(1, -57, .212),
                   segments=28, material=METAL)


def upper_stage(flag_mat):
    # Stowed extension and powerhead hang in the LVSA before separation.
    spin("rl10", [(1.05, 65.45), (.842, 66.57), (.59, 67.42), (.267, 68.03), (.166, 68.38),
                 (.166, 68.59), (0, 68.59), (0, 68.4), (.215, 68.04), (.521, 67.42), (.793, 66.57),
                 (1.003, 65.45)], "graphite", 40, closed=True)
    ring("skirt_lip", 1.064, 65.45, 65.52, METAL, 40)
    ring("extension", .885, 66.54, 66.68, METAL, 40, depth=.084)
    spin("powerhead", [(.22, 68.31), (.462, 68.45), (.441, 69.49)], METAL, 28)
    spin("oxidizer", [(0, 69.14), (.91, 69.26), (1.56, 69.7), (1.83, 70.41), (1.83, 70.92),
                     (1.5, 71.52), (.98, 71.81), (0, 71.88)], "foil_silver", 40)
    spin("hydrogen", [(0, 72.71), (1.44, 72.82), (2.08, 73.21), (2.495, 73.84),
                     (2.495, 77.78), (1.85, 78.03), (0, 78.03)], METAL, 48)
    for i in range(12):
        a = 30*i
        parts.strut(f"truss_{i}", p(1.7, a, 71.05), p(2.49, a+(-1)**i*29, 73.88), .086, 8, METAL)
        if i%2==0:
            parts.strut(f"rack_{i}", p(1.718, a, 71.03), p(2.234, a, 72.18), .095, 6, METAL)
            parts.strut(f"jackscrew_{i}", p(.87, a, 66.64), p(.42, a, 68.62), .047, 6, METAL)
            pad(f"avionics_{i}", a, 72.31, 2.05, .59, .68, .37, "foil_gold")
    icps = skin("icps_tank", 2.545, 73.81, 77.95, WHITE, 72)
    ring("icps_seal", 2.57, 73.805, 73.94, BLACK, 72)
    ring("icps_band", 2.566, 77.64, 77.74, METAL, 72)
    for i in range(48):
        for j, z in enumerate([74.27, 77.34]):
            pad(f"stringer_{i}_{j}", i*7.5, z, 2.544, .049, .625, .055, METAL)
    parts.decal("stage_flag", icps, p(2.545, -54, 75.84), p(-1, -54), Z, 1.71, .91, flag_mat, step=.115, lift=.00275)
    pad("umbilical", 90, 75, 2.547, .82, .77, .091, METAL)
    spin("osa", [(2.54, 77.95), (2.747, 78.2), (2.75, 79.45), (2.59, 79.45),
                (2.59, 78.25), (2.42, 78.06), (2.42, 77.95)], WHITE, 72, closed=True)
    for i in range(8):
        for j in range(2):
            pad(f"osa_target_{i}_{j}", i*45-26+10*j, 78.54+.462*j, 2.743, .47, .46, .053, BLACK)


def service_panel(tag, angle, logos):
    # A 120-degree arc with real thickness, end returns and an inside surface.
    # End caps are quads so the seams stay crisp as the three pieces fly away.
    bm = bmesh.new()
    profiles = [(2.717, 79.45), (2.717, 82.8), (2.652, 82.8), (2.652, 79.45)]
    hoops = parts._lathe(bm, profiles, 24, sweep_deg=119.82)
    for i in range(24):
        bm.faces.new((hoops[3][i], hoops[3][i+1], hoops[0][i+1], hoops[0][i]))
    for i in (0, -1):
        bm.faces.new([ring[i] for ring in hoops])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    panel = parts._object(tag+"_skin", bm, WHITE, parts.frame(roll_deg=angle), smooth=True)
    panel.data.set_sharp_from_angle(angle=.64)
    for i in range(-2, 3):
        pad(f"{tag}_rib_{i}", angle+i*28, 81.13, 2.643, .051, 3.3, .088, METAL)
        pad(f"{tag}_latch_{i}", angle+i*28, 79.63, 2.71, .223, .129, .043, METAL)
    if tag=="panel_a":
        for i, (m, w, h, z) in enumerate([(logos[0], 2.17, 1.88, 81.63), (logos[1], 1.75, .65, 80.22)]):
            parts.decal(f"agency_{i}", panel, p(2.717, angle, z), p(-1, angle), Z, w, h, m, step=.119, lift=.00275)


def spacecraft():
    spin("oms", [(.637, 78.04), (.536, 78.49), (.249, 79.19), (.19, 79.62), (0, 79.62),
                (0, 79.33), (.177, 79.15), (.483, 78.49), (.576, 78.04)], "graphite", 32, closed=True)
    spin("esm", [(0, 79.27), (1.83, 79.27), (2.05, 79.49), (2.05, 81.79), (2.475, 81.88),
                (2.475, 82.8), (0, 82.8)], WHITE, 48)
    ring("adapter_seal", 2.494, 82.62, 82.73, BLACK)
    for i in range(8):
        a = i*45
        spin(f"auxiliary_{i}", [(.159, 79.005), (.076, 79.344)], "dark_metal", 12, location=p(1.527, a))
        pad(f"radiator_{i}", a, 80.71, 2.045, 1.22, 2.24, .063, METAL)
    for i in range(4):
        a = 45+90*i
        for j in range(3):
            pad(f"fold_{i}_{j}", a, 80.719, 2.109+j*.101, 1.92, 2.13, .105, "solar_cell")
        for j in [-1, 1]:
            parts.box(f"hinge_{i}_{j}", (.38, .062, 2.2), p(2.199, a, 80.72)+p(.944*j, a+90),
                      roll_deg=a, material=METAL)
    spin("heatshield", [(0, 82.62), (2.23, 82.74), (2.50, 82.91), (2.44, 83.12)], "dark_metal", 64)
    spin("crew", [(2.44, 83.12), (1.18, 85.86), (.9, 86.2), (0, 86.2)], "backshell", 64)
    for i, a in enumerate([-131, -105, -75, -49]):
        window = pad(f"window_{i}", a, 84.72, 1.715, .413, .61, .071, BLACK)
        window.matrix_world=parts.frame(p(1.715, a, 84.72), p(-.46, a, 1), a)
    port("side_hatch", 0, 83.68, 2.09, .36, WHITE, depth=.17, n=20)
    ring("apex", .684, 86.18, 86.255, METAL, 32)


def launch_abort(flag_mat):
    cover = spin("bpc", [(2.65, 82.8), (2.62, 83.32), (2.34, 84.35), (1.82, 85.48), (1.24, 86.46),
                        (.463, 89.39), (.366, 89.39), (1.129, 86.46), (1.719, 85.48), (2.237, 84.35),
                        (2.519, 83.32), (2.55, 82.8)], WHITE, 64, closed=True)
    ring("bpc_seal", 2.671, 82.8, 82.911, BLACK, 64)
    parts.decal("crew_flag", cover, (0, -2.01, 85.05), (0, 1, 0), Z, .884, .46, flag_mat, step=.085, lift=.00275)
    pad("door", 0, 83.59, 2.502, 1.035, 1.41, .242, METAL)
    pad("door_panel", 0, 83.59, 2.612, .946, 1.303, .087, WHITE)
    port("porthole", 0, 83.85, 2.64, .22, BLACK, n=20)
    spin("tower", [(0, 89.36), (.463, 89.36), (.463, 96.83), (.396, 97.21), (.098, 98.221), (0, 98.27)],
         WHITE, 32)
    pad("harness", 90, 92.54, .465, .158, 6.46, .113, WHITE)
    for i, z in enumerate([89.39, 91.35, 93.04, 94.65, 96.25]):
        ring(f"band_{i}", .479, z, z+.06, METAL, 32)
    for i in range(8):
        a = i*45
        port(f"attitude_{i}", a, 96.71, .415, .071, BLACK, depth=.05, n=8)
        if i%2:
            axis=p(.44, a, -.9)
            spin(f"jettison_{i}", [(.107, -.31), (.172, 0), (.15, 0), (.078, -.31)], "dark_metal", 16,
                 closed=True, location=p(.49, a, 94.15), direction=axis)
            axis=p(.69, a, -.724)
            spin(f"abort_{i}", [(.197, -1.008), (.387, 0), (.319, 0), (.128, -1.008)], WHITE, 20,
                 closed=True, location=p(1.015, a, 91.76), direction=axis)
            parts.cylinder(f"insert_{i}", .316, .052, p(1.015, a, 91.76)-axis*.089, axis, segments=20, material=BLACK)


def consolidate(spec):
    """One draw per static finish on each assembly, except measured parts.

    Test the fit of *individual* components before batching. Everything has
    one finish and no shared datablocks. Keep the meshes used for dimensions
    and the decal hosts intact in their original coordinates.
    """
    objects = list(parts.collection().objects)
    loose = checks.attached(objects)
    if loose:
        raise ValueError(f"Unattached before consolidation: {loose}")
    preserve = {"bpc", "panel_a_skin", "rl10", "oms", "tower"}
    for d in spec["dimensions"].values():
        ids = d["object"]
        preserve.update(ids if isinstance(ids, list) else [ids])
    groups = {}
    for obj in objects:
        if obj.name not in preserve and not obj.data.uv_layers:
            groups.setdefault((obj["assembly"], obj.active_material.name), []).append(obj)
    for (tag, finish), group in groups.items():
        if len(group)<2:
            continue
        mesh = bmesh.new()
        for obj in group:
            obj.data.transform(obj.matrix_world)
            mesh.from_mesh(obj.data)
        # Retain the first member's assembly extras with world-space vertices.
        target = group[0]
        target.name = f"{tag}_{finish}"
        target.matrix_world.identity()
        mesh.to_mesh(target.data)
        mesh.free()
        for obj in group[1:]:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(data)


def build(spec):
    OUT.mkdir(parents=True, exist_ok=True)
    entries = spec["materials"]
    colours = {name: materials.colour(entry) for name, entry in entries.items()}
    flag_mat = flag(colours)
    with parts.assembly("core", core=True):
        engine_deck(spec)
        tankage(entries["foam"])
    for side in [-1, 1]:
        booster(side, colours)
    with parts.assembly("icps"):
        upper_stage(flag_mat)
    logos = mark("insignia"), mark("esa")
    for tag, a in [("panel_a", -90), ("panel_b", 30), ("panel_c", 150)]:
        with parts.assembly(tag):
            service_panel(tag, a, logos)
    with parts.assembly("orion"):
        spacecraft()
    with parts.assembly("las"):
        launch_abort(flag_mat)
    consolidate(spec)
