"""Integrity in translunar flight. Metres, +Z to the crew hatch. The service
module owns the adapter and umbilical when the heat shield separates.

The spec cites the dimensions and photos. Other contours and clock positions
below are estimates from the guide's exploded view and the wing cameras.
"""
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from lib import materials, parts, tiling

Z = Vector((0, 0, 1))
REFS = Path(__file__).resolve().parents[1] / "refs" / "orion"


def radial(deg):
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0))


def spin(name, profile, finish, sides=72, **kw):
    obj = parts.lathe(name, profile, segments=sides, material=finish, **kw)
    obj.data.set_sharp_from_angle(angle=math.radians(36))
    return obj


def ring(name, radius, bottom, top, finish, depth=.022, sides=64, **kw):
    return spin(name, [(radius, bottom), (radius, top), (radius-depth, top),
                       (radius-depth, bottom)], finish, sides, closed=True, **kw)


def skin(name, finish, base, normal=None):
    return materials.image(name, base, normal=normal, metallic=finish["metallic"],
                           roughness=finish["roughness"])


def mark(name):
    img = bpy.data.images.load(str(REFS / f"{name}.png"), check_existing=True)
    return materials.image(f"orion_{name}", img, cutout=True, metallic=.04, roughness=.48)


def tile_finish(palette):
    # ART002E012476: fine vertical silver strips with alternating blue-green
    # reflections and little square tabs straddling the horizontal joints.
    rng = np.random.default_rng(81)
    h, w = 320, 480
    y, x = np.mgrid[:h, :w]
    i, j = x // 30, y // 64
    du, dv = abs((x + 15) % 30 - 15), abs((y + 32) % 64 - 32)

    def colour(key):
        return tiling.srgb(palette[key]["hex"])

    tone = rng.uniform(-.09, .11, (5, 16))[j, i] + rng.uniform(-.1, .1, 16)[i]
    tint = rng.uniform(0, .72, 16)[i][..., None]
    rgb = (colour("backshell") * (1 - tint) + colour("aqua") * tint)
    rgb *= (1 + tone - .28*(du == 0) - .23*(dv < 2))[..., None]
    tab = (du < 7) & (dv < 5)
    rgb[tab] = colour("tape")
    # Tilt each strip very slightly. A row's two seam slopes face opposite ways.
    nx = rng.uniform(-.037, .037, (5, 16))[j, i] + .11*((x % 30 == 1)*1 - (x % 30 == 29))
    ny = rng.uniform(-.024, .024, (5, 16))[j, i] + .1*((y % 64 == 2)*1 - (y % 64 == 62))
    normals = np.stack((nx, ny, np.sqrt(1 - nx**2 - ny**2)), axis=2)
    return skin("orion_tiled", palette["backshell"],
                tiling.image("orion", "tape", rgb.astype(np.float32), "sRGB"),
                tiling.image("orion", "tape_bevel", (.5 + .5*normals).astype(np.float32), "Non-Color"))


def flag(palette):
    # Original construction from the flag visible in the flight photo.
    y, x = np.mgrid[:130, :247]
    rgb = np.where((y % 20 < 10)[..., None], tiling.srgb(palette["flag_red"]["hex"]),
                   tiling.srgb(palette["white"]["hex"]))
    rgb[(x < 99) & (y >= 60)] = tiling.srgb(palette["flag_blue"]["hex"])
    for i in range(9):
        for j in range(6 - i % 2):
            star = (x - (j + .5 + .5*(i % 2))*16.5)**2 + (y - 67 - 7*i)**2 < 5
            rgb[star] = tiling.srgb(palette["white"]["hex"])
    return skin("orion_flag", palette["flag_red"], tiling.image("orion", "flag", rgb, "sRGB"))


# Apertures share the cone rather than standing proud on tangent slabs. Each
# profile walks inward across the seal, bright retaining lip and recessed face.
SLOPE = .456


def cone(z):
    return 2.465 - (z - 5.09)*SLOPE


def insert(name, deg, height, width, length, profile, mats, power=3.8, count=20):
    def corner(q):
        return math.copysign(abs(q)**(2/power), q)

    bm = bmesh.new()
    previous = None
    # Interior rings limit chord error on wide openings. Without these a
    # triangular fan around the hatch dips through the conical backshell.
    scale, lift, slot = profile[-1]
    steps = max(1, math.ceil(width*scale/.29))
    fill = [(scale*k/steps, lift, slot) for k in range(steps-1, 0, -1)]
    for scale, lift, slot in profile + fill:
        row = []
        for k in range(count):
            a = math.tau*k/count
            x = width/2 * scale * corner(math.cos(a))
            z = height + length/2 * scale * corner(math.sin(a))
            # Each vertex follows the local radius, including the hatch corners.
            r = cone(z)
            p = radial(deg + math.degrees(x/r))*(r + lift) + Z*z
            row.append(bm.verts.new(p))
        if previous:
            for k in range(count):
                f = bm.faces.new((previous[k-1], previous[k], row[k], row[k-1]))
                f.material_index = slot
        previous = row
    centre = bm.verts.new(radial(deg)*(cone(height) + profile[-1][1]) + Z*height)
    for k in range(count):
        bm.faces.new((row[k-1], row[k], centre)).material_index = profile[-1][2]
    obj = parts._object(name, bm, mats, Matrix.Identity(4), smooth=True)
    obj.data.set_sharp_from_angle(angle=math.radians(38))
    return obj


def cabin(d, palette):
    r = d["heat_shield_diameter"]/2
    top = d["service_height"] + d["crew_height"]
    shield = spin("heat_shield", [(0, 4.8), (.7, 4.811), (1.46, 4.857), (2.16, 4.95),
                                  (2.43, 5.01), (r, 5.056), (r, 5.096), (0, 5.096)], "tape", 96)
    ring("shield_seal", r+.001, 5.056, 5.09, "rim", sides=96)
    # Parallel tape strips visible on the underside after separation.
    pattern = tiling.panel_grid("orion", "shield", palette["tape"]["hex"],
                                cell=(.16, .89), cells=(5, 1), px_per_m=300, seam=.006, rivet=0)
    shield.data.materials[0] = skin("orion_shield", palette["tape"], *pattern)
    tiling.box_uv(shield, .85)
    for i in range(6):
        pos = radial(60*i)*1.96 + Z*4.91
        parts.cylinder(f"shield_pad_{i}", .093, .056, pos, segments=12, material="alloy")
        parts.cylinder(f"shield_socket_{i}", .056, .008, pos-.005*Z, segments=12, material="seal")

    tiled = tile_finish(palette)
    body = spin("backshell", [(0, 5.09), (cone(5.09), 5.09), (cone(8.08), 8.08),
                              (1.045, 8.115), (0, 8.115)], tiled, 96)
    tiling.cyl_uv(body, math.tau/8, .945, 1)
    for z in (6.05, 7.18):
        ring("bay_joint", cone(z)+.007, z-.01, z+.01, "alloy", sides=96)

    for name, a, w, h, mat in (("roundel", -127, .77, .64, mark("insignia")),
                               ("flag", -105, .49, .258, flag(palette))):
        n = radial(a)
        parts.decal(name, body, n*cone(6.53) + Z*6.53, -n - SLOPE*Z, Z, w, h, mat,
                    step=.065, lift=.0026)

    glazing = [(1, -.004, 0), (.97, .023, 0), (.87, .033, 1), (.81, .034, 0),
               (.76, .014, 0), (.74, .014, 2)]
    for i, a in enumerate((-86, -55, -29, 2), 1):
        forward = i in (2, 3)
        insert(f"crew_window_{i}", a, 6.51, .62 if forward else .53, .64 if forward else .46,
               glazing, ["seal", "alloy", "window"])
    # Dark overhang above the two forward panes, visible in ART002E012476.
    insert("window_hood", -42, 6.994, 1.37, .239,
           [(1, -.003, 0), (.974, .037, 0), (.85, .041, 1), (.76, .017, 1)],
           ["alloy", "seal"], power=4, count=36)
    # The observing-window diagram places the side hatch a quarter turn
    # from the pair of forward panes and the docking hatch at the apex.
    hatch = insert("side_hatch", 48, 6.23, 1.12, 1.22,
                   [(1, -.004, 0), (.99, .008, 0), (.945, .015, 1), (.92, .011, 0), (.878, .019, 2)],
                   ["seal", "tape", tiled], count=32)
    tiling.cyl_uv(hatch, math.tau/8, .945, 1)
    insert("hatch_window", 48, 6.48, .38, .365,
           [(s, dz+.022, k) for s, dz, k in glazing], ["seal", "alloy", "window"], power=2)
    for z in (5.97, 6.5):
        insert("hatch_hinge", 33, z, .18, .12, [(1, 0, 0), (.82, .034, 1)],
               ["seal", "tape"], count=12)
    insert("hatch_release", 59, 6.15, .14, .25, [(1, .015, 0), (.72, .034, 1)], ["seal", "rim"])

    for i in range(6):
        a = 60*i - 90
        # Tall dark fairing traces running up the removable forward bay cover.
        insert("bay_cover_recess", a, 7.605, .28, .69,
               [(1, -.006, 0), (.88, .012, 0), (.7, .011, 1)], ["alloy", "seal"], power=2.6)
        if a not in (-30, 30):
            insert("attachment_cover", a, 6.94, .42, .37,
                   [(1, -.005, 0), (.96, .01, 0), (.9, .011, 1)], ["tape", "seal"], count=16)
        for side in (-1, 1):
            insert("capsule_rcs", a + (43 if a == 30 else 17) + side*5.4, 5.62, .324, .243,
                   [(1, -.007, 0), (.96, .009, 0), (.59, .014, 1), (.49, .025, 2), (.41, .004, 3)],
                   ["seal", "alloy", "tape", "window"], power=2, count=12)

    # No rendezvous ring protruding on Artemis II. Close the forward cover.
    ring("tunnel_trim", 1.05, 8.087, 8.125, "tape", sides=72)
    parts.cylinder("forward_bay", 1.026, .033, Z*8.107, segments=64, material="seal")
    ring("tunnel_wall", .71, 8.135, 8.19, "alloy", depth=.1)
    parts.cylinder("forward_hatch", .59, top-8.135, Z*8.135, segments=48, material="skirt")
    ring("hatch_lip", .575, 8.192, top+.002, "tape")
    # Hatch face, seal and central port. Relief is estimated from the guide
    # drawing. The bay cover stays on throughout the in-space configuration.
    ring("hatch_gasket", .426, top-.01, top+.003, "alloy", depth=.015, sides=40)
    ring("docking_window_seal", .169, top-.006, top+.016, "seal", depth=.027, sides=32)
    parts.cylinder("docking_window", .147, .012, Z*(top-.006), segments=32, material="window")
    ring("docking_window_trim", .174, top, top+.012, "tape", depth=.01, sides=32)
    for i in range(12):
        pos = radial(i*30)*.87 + Z*8.134
        parts.cylinder("bay_fastener", .037, .014, pos, segments=8, material="tape")


def engine_deck(r, palette):
    # OMS nozzle with a rolled lip, a shadowed inner wall and the throat
    # visible. Auxiliary nozzles ring the insulated aft face in pairs.
    spin("oms_bell", [(.625, 0), (.62, .052), (.591, .18), (.525, .42), (.447, .67),
                      (.355, .9), (.233, 1.12), (.205, 1.15), (.204, 1.35),
                      (.176, 1.35), (.176, 1.14), (.21, 1.105), (.333, .89),
                      (.426, .662), (.505, .413), (.571, .174), (.603, 0)],
         "oms_coating", 48, closed=True)
    ring("oms_lip", .637, 0, .033, "alloy", sides=48)
    ring("oms_hoop", .54, .385, .396, "skirt", sides=48)
    parts.cylinder("oms_throat", .19, .14, Z*1.184, material="seal")
    # Silver-white quilted insulation is especially clear in ART002E012583.
    maps = tiling.crinkled_foil("orion", "blanket", palette["skirt"]["hex"],
                               repeat=(.69, .69), facet=.028, tilt_deg=5.5,
                               wrinkle=.12, wrinkle_deg=4, pillow=.085, pillow_deg=9,
                               spread=.035, px_per_m=320)
    blanket = skin("orion_blanket", palette["skirt"], *maps)
    deck = spin("aft_blanket", [(0, 1.258), (.63, 1.238), (1.68, 1.263), (r-.04, 1.334),
                         (r, 1.405), (0, 1.46)], blanket)
    tiling.box_uv(deck, .69)
    ring("aft_seal", r+.012, 1.397, 1.45, "alloy", sides=72)
    ring("gimbal_sleeve", .446, 1.134, 1.275, "alloy", depth=.22)
    for i in range(8):
        a = 90*(i//2)+(i % 2)*18+36
        p = radial(a)*1.65 + Z*.752
        parts.cylinder("aux_pad", .195, .093, p + Z*.46, segments=16, material="white")
        ring("aux_mount", .16, 1.186, 1.228, "rim", depth=.065, sides=16, location=radial(a)*1.65)
        bell = spin(f"aux_bell_{i+1}", [(.165, 0), (.142, .147), (.085, .32), (.054, .414),
                                 (.059, .5), (.037, .5), (.041, .405), (.071, .32),
                                 (.127, .143), (.151, 0)], "aux_alloy", 16, location=p, closed=True)
        bell.data.materials.append(materials.get("heated_alloy"))
        for polygon in bell.data.polygons:
            if polygon.center.z > .177:
                polygon.material_index = 1
        spoke = radial(45*i)
        parts.strut("thermal_seam", spoke*.46 + Z*1.239, spoke*1.91 + Z*1.285, .017, 6, "white")


def service(d, palette, r):
    engine_deck(r, palette)
    base, normal = tiling.panel_grid("orion", "radiator", palette["white"]["hex"],
                                     cell=(math.tau*r/32, 2.35), cells=(3, 1),
                                     seam=.009, darken=.7, rivet=.009, rivet_pitch=.082,
                                     px_per_m=220)
    panel = skin("orion_radiator", palette["white"], base, normal)
    body = spin("radiators", [(0, 1.405), (r, 1.405), (r, 3.745), (0, 3.745)], panel)
    tiling.cyl_uv(body, math.tau*r/11, 2.35, r)
    ring("radiator_seal", r+.015, 3.675, 3.738, "alloy", sides=72)

    # Two sets of clusters at different levels avoid the array joints.
    for i, a in enumerate((0, 120, 240, 60, 180, 300)):
        n = radial(a)
        t = Z.cross(n)
        z = 3.15 if i < 3 else 1.75
        p = n*(r-.035) + Z*z
        parts.plate("rcs_block", .368, .405, .25, p, n, material="white")
        parts.plate("rcs_shield", .326, .345, .026, p+n*.24, n, material="gold")
        for k in range(4):
            edge = t*(1 if k % 2 else -1)
            start = p + .248*n + edge*.096 + Z*(.083 if k < 2 else -.083)
            axis = (.76*n + (edge if k < 2 else -Z*.79)).normalized()
            spin(f"pod_{i+1}_jet_{k+1}", [(.022, 0), (.024, .045), (.064, .17),
                                            (.052, .17), (.014, .05), (.014, 0)],
                 "carbon", 10, location=start, direction=axis, closed=True)
    for i in range(12):
        a = i*30+15
        n = radial(a)
        p = n*(r-.015) + Z*2.58
        parts.plate("tie_down", .136, .165, .042, p, n, material="skirt")
        parts.cylinder("stud", .032, .116, p + .036*n, n, 8, "gold")

    # Flared adapter. Face towards the ESM carries small logos in addition
    # to the much larger wordmark visible from a wing camera.
    R = d["adapter_diameter"]/2
    top = d["service_height"]
    adapter = spin("adapter", [(0, 3.71), (R, 3.71), (R, top), (0, top)], "skirt", 96)
    # Silver tape and bolted panels on the wide adapter.
    base, normal = tiling.panel_grid("orion", "adapter", palette["skirt"]["hex"],
                                     cell=(math.tau*R/28, 1.18), cells=(2, 1), seam=.008,
                                     rivet=.012, rivet_pitch=.081, darken=.86, px_per_m=260)
    adapter.data.materials[0] = skin("orion_adapter", palette["skirt"], base, normal)
    tiling.cyl_uv(adapter, math.tau*R/14, 1.18, R)
    ring("skirt_edge", R+.006, 3.71, 3.76, "seal", sides=96)
    ring("adapter_joint", R+.004, 4.747, top, "rim", sides=96)
    wordmark = mark("worm")
    parts.decal("nasa_worm", adapter, (0, -R, 4.25), (0, 1, 0), Z,
                2.57, .716, wordmark, step=.093, lift=.0026)
    for name, logo, radius, w, h in (("nasa_aft", wordmark, 2.359, .58, .162),
                                      ("esa", mark("esa"), 2.20, .29, .105)):
        parts.decal(name, adapter, (0, -radius, 3.71), Z, (0, -1, 0), w, h, logo,
                    step=.062, lift=.0025)
    for i in range(12):
        if i in (8, 9):
            continue
        n = radial(15+i*30)
        parts.strut("adapter_split", n*R + Z*3.76, n*R + Z*4.74, .008, 6, "alloy")

    # Separate faces under the heat shield, including a shallow support cradle.
    ring("heat_shield_cradle", 2.48, 4.787, 5.028, "skirt", depth=.05, sides=96)
    ring("cradle_foil", 2.485, 4.807, 4.99, "alloy", sides=96)
    # Exposed after separation. Low relief rings and thermal blankets sit
    # below the convex aft face of the heat shield, with six supports.
    ring("cradle_bearing", 2.234, 4.79, 4.872, "tape", depth=.084)
    ring("coupler", 1.375, 4.794, 4.838, "alloy", depth=.048)
    for i in range(6):
        n = radial(60*i)
        t = Z.cross(n)
        for sign in (-1, 1):
            parts.strut("support_brace", 1.97*n + Z*4.881,
                        1.38*n + sign*.21*t + Z*4.812, .026, 6, "alloy")
        parts.cylinder("separation_post", .107, .136, 1.96*n + Z*4.782, segments=16, material="rim")
    n = radial(-42)
    # Flight-photo estimate of the wedge-shaped, shielded cable run.
    t = Z.cross(n)
    parts.plate("umbilical", .59, 1.01, .22, 2.31*n+Z*4.982, n, material="white")
    parts.plate("umbilical_foot", .588, .126, .141, 2.41*n + Z*4.46, n, material="alloy")
    for side in (-1, 1):
        for z in (4.61, 5.29):
            parts.cylinder("umbilical_fastener", .016, .009, 2.527*n + .227*side*t + z*Z,
                           n, segments=8, material="alloy")
        parts.strut("umbilical_rail", 2.523*n + .279*side*t + 4.512*Z,
                    2.523*n + .279*side*t + 5.43*Z, .018, 6, "rim")
        parts.strut("umbilical_return", 2.52*n + .279*side*t + 5.43*Z,
                    2.25*n + .279*side*t + 5.424*Z, .022, 6, "alloy")
    parts.plate("umbilical_strip", .64, .045, .235, 2.31*n + Z*5.40, n, material="rim")
    parts.plate("umbilical_head", .526, .143, .195, 2.205*n + Z*5.39, n, material="skirt")


def solar_finish(palette):
    # A blue-black field, pale bus bars and four hold-down fittings per
    # section. One shared image keeps all twelve panels cheap to draw.
    y, x = np.mgrid[:500, :500]
    rng = np.random.default_rng(9)

    def colour(key):
        return tiling.srgb(palette[key]["hex"])

    tone = rng.uniform(.82, 1.23, (50, 25))[y//10, x//20]
    rgb = tone[..., None]*colour("cells")
    rgb[(x % 20 == 0) | (y % 10 == 0)] *= 1.7
    rgb[(x % 20 < 2) & (y % 10 < 3)] = colour("alloy")
    rgb[(x % 167) < 4] = colour("gold")
    for i in (82, 417):
        for j in (102, 397):
            dx, dy = np.abs(x-i), np.abs(y-j)
            rgb[(dx < 18) & (dy < 18)] = colour("seal")
            rgb[(dx < 14) & (dy < 14)] = colour("gold")*.7
            rgb[(dx*dx + dy*dy < 150)] = colour("skirt")
            rgb[(dx*dx + dy*dy < 90)] = colour("seal")
    return skin("orion_cells", palette["cells"], tiling.image("orion", "solar_cells", rgb.astype(np.float32), "sRGB"))


def wing(i, deg, r, d, panel):
    n = radial(deg)
    t = Z.cross(n)
    height = 1.83
    base = n*r + Z*height
    pivot = base + .27*n
    w, length = d["panel_width"], d["panel_length"]
    span = d["wing_span"]/2
    gap = .049
    first = span - 3*length - 2*gap
    with parts.assembly("service_module", core=True):
        parts.cylinder(f"wing_base_{i}", .168, .292, base, n, 16, "alloy")
        parts.cylinder("sweep_bearing", .135, .326, pivot-.163*t, t, 16, "gold")
    with parts.assembly(f"solar_wing_{i}"):
        joint = parts.joint(f"wing_{i}", pivot, -t)
        parts.cylinder("drive", .108, .25, pivot, n, 16, "white", parent=joint)
        parts.cylinder("sweep_hub", .15, .21, pivot-.105*t, t, 16, "skirt", parent=joint)
        for sign in (-1, 1):
            end = first*n + Z*height + sign*t*.643
            parts.strut("yoke", pivot+.122*n, end, .053, 6, "white", parent=joint)
            parts.strut("power_lead", pivot + .06*n + .068*Z,
                        end + .028*Z, .012, 6, "gold", parent=joint)
        for j in range(3):
            start = n*(first + j*(length+gap)) + height*Z
            mid = start + n*(length/2)
            name = f"panel_{i}_{j+1}"
            # Local +Z along the span for the dimensional check.
            backing = parts.box(name, (w, .045, length), mid, n, material="skirt", parent=joint)
            backing.matrix_world = Matrix.Translation(mid) @ Matrix((t, Z, n)).transposed().to_4x4()
            parts.plate(name+"_cells", length-.032, w-.032, .006, mid+Z*.022,
                        Z, t, panel, parent=joint)
            for side, edge in ((1, "l"), (-1, "r")):
                rail = f"panel_edge_{edge}" if i == 1 and j == 0 else name + f"_{edge}"
                parts.strut(rail, start+side*t*w/2, start+n*length+side*t*w/2,
                            .014, 6, "alloy", parent=joint)
                hinge = start + t*side*.645 - gap*.5*n
                parts.cylinder(name+"_hinge", .048, .161, hinge-.08*t, t,
                               8, "gold", parent=joint)
                parts.strut(name+"_strap", start+t*side*.645-.025*Z,
                            start + n*length+t*side*.645-.025*Z, .012, 5, "alloy", parent=joint)
        tip = n*span + height*Z
        parts.strut(f"wing_tip_{i}", tip - t*w/2, tip + t*w/2, .017, 8, "alloy", parent=joint)
        parts.plate(f"saw_camera_{i}", .114, .18, .108, tip - .007*n + .065*Z, n,
                    material="white", parent=joint)
        parts.plate("camera_foot", .114, .136, .053, tip-.098*n+.026*Z, Z, t,
                    material="alloy", parent=joint)
        parts.cylinder("saw_lens", .046, .052, tip - .005*n + .103*Z,
                       -n, 12, "seal", parent=joint)
        parts.cylinder("saw_glass", .034, .008, tip - .054*n + .103*Z,
                       -n, 12, "window", parent=joint)


def build(spec):
    d = {key: item["value"] for key, item in spec["dimensions"].items()}
    palette = spec["materials"]
    r = d["wing_span"]/2 - d["wing_length"]
    with parts.assembly("crew_module"):
        cabin(d, palette)
    with parts.assembly("service_module", core=True):
        service(d, palette, r)
    panel = solar_finish(palette)
    for i, angle in enumerate((35, 145, 215, 325), 1):
        wing(i, angle, r, d, panel)
    parts.pose({name: j["angle"] for name, j in spec["joints"].items()})
