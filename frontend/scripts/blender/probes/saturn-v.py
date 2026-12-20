"""Apollo 11, SA-506. Vehicle station dimensions and photo tracings in specs/saturn-v.json.

Blender Z is height in metres from the center F-1 lip. Positions I and II are X and Y.
Small details without station callouts are exterior approximations from Figs. 4-1 and
5-1 of MSFC-MAN-504, or from the rollout and tower photos scaled on each barrel.
"""
import math
import os
import numpy as np
from mathutils import Vector
from lib import engines, materials, parts, textures

TAU = math.tau
WHITE, BLACK, METAL = "enamel", "roll", "alloy"
OUT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "out", "saturn-v", "textures")


def pos(r, angle, h):
    return Vector((r * math.cos(angle), r * math.sin(angle), h))


def barrel(name, radius, z0, z1, mat=WHITE, segments=80, caps=False):
    return parts.cylinder(name, radius, z1 - z0, (0, 0, z0), segments=segments, material=mat, caps=caps)


# Normalized outlines, traced by hand from the originals of KSC-69P-397 (USA)
# and 6900553 (upper stage). A pair of paths cuts out the counter of A or D.
STENCILS = {
    "U": ["00 20 27 38 68 77 70 90 98 79 29 08"],
    "S": ["10 80 91 92 72 62 32 23 24 74 95 98 89 19 08 07 27 77 76 26 05 01"],
    "A": ["40 60 99 79 67 37 29 09", "52 45 65"],
    "N": ["00 20 76 70 90 99 79 23 29 09"],
    "I": ["30 60 69 39"],
    "T": ["00 90 92 62 69 39 32 02"],
    "E": ["00 90 92 22 24 74 76 26 27 97 99 09"],
    "D": ["00 60 91 98 69 09", "22 62 73 76 67 27"],
}


def letters(canvas, text, w, height, cx, top, stride, color):
    for i, letter in enumerate(text):
        if letter == " ":
            continue
        left, row = int(cx - w / 2), int(top + stride * i)
        y, x = np.mgrid[:height, :w] * np.array([9 / height, 9 / w])[:, None, None]
        mask = np.zeros_like(x, dtype=bool)
        for path in STENCILS[letter]:
            trace = [(int(p[0]), int(p[1])) for p in path.split()]
            for (a, b), (u, v) in zip(trace, trace[1:] + trace[:1]):
                if b != v:
                    mask ^= ((b > y) != (v > y)) & (x < a + (u - a) * (y - b) / (v - b))
        canvas[row:row + height, left:left + w][mask] = color


def paint(spec, name, h0, h1, bands, ribs):
    """One quarter-circumference wrap. The black bands follow the original photos.
    The stringers are a repeating tangent normal field on the skirt skin, with
    seam edges and external tunnels added in geometry.
    """
    w = 384
    height = max(128, round((h1 - h0) * 48))
    z = np.linspace(h1, h0, height)[:, None]
    x = (np.arange(w)[None, :] + .5) / w
    white, black, red, blue = [materials.colour(spec["materials"][k]) for k in
                               (WHITE, BLACK, "lettering", "canton")]
    pixels = np.empty((height, w, 3), np.float32)
    pixels[:] = white
    for lo, hi, width in bands:
        mark = np.abs(x - .5) < width / 2 if name == "sii" else np.abs(x - .5) >= (1 - width) / 2
        pixels[(z >= lo) & (z <= hi) & mark] = black
    if name == "sic":
        letters(pixels, "USA", 65, 81, w // 2, (h1 - 20.65) * 48, 99, red)
        # Four flags on the LOX tank. The canton contains nine alternating
        # rows of six and five stars, represented at this scale by small dots.
        y0, x0 = int((h1 - 34.2) * 48), (w - 182) // 2
        for i in range(0, 13, 2):
            pixels[y0 + 7 * i:y0 + 7 * i + 7, x0:x0 + 182] = red
        pixels[y0:y0 + 49, x0:x0 + 73] = blue
        for i in range(9):
            for j in range(6 - i % 2):
                u, v = x0 + 5 + j * 12 + 6 * (i % 2), y0 + 4 + 5 * i
                pixels[v:v + 2, u:u + 2] = white
    elif name == "sii":
        letters(pixels, "UNITED STATES", 32, 37, w // 2, (h1 - 63.16) * 48, 40, red)
    slope = np.zeros((height, w), dtype=np.float32)
    for lo, hi, n in ribs:
        rows = ((z >= lo) & (z <= hi))[:, 0]
        phase = (x * n) % 1.
        slope[rows] = .52 * np.sin(TAU * phase) ** 5
        pixels[rows] *= (1 - .13 * np.cos(TAU * phase) ** 4)[:, :, None]
    os.makedirs(OUT, exist_ok=True)
    base = textures._save(name + "_livery", pixels[::-1], OUT, "sRGB")
    normal = np.stack([slope, slope * 0, np.sqrt(1 - slope ** 2)], axis=2)
    normals = textures._save(name + "_flutes", normal[::-1] * .5 + .5, OUT, "Non-Color")
    return materials.image(name + "_shell", base, normals, metallic=.08, roughness=.53)


def wrap(obj, zero, height, quarter=0):
    """Split UVs on each repeat boundary. Keep the same paint density on the taper."""
    mesh = obj.data
    uv = mesh.uv_layers.new()
    for face in mesh.polygons:
        mid = math.atan2(face.center.y, face.center.x) * 4 / TAU
        cell = math.floor(mid + quarter)
        for k in face.loop_indices:
            p = mesh.vertices[mesh.loops[k].vertex_index].co
            u = math.atan2(p.y, p.x) * 4 / TAU
            u += round((mid - u) / 4) * 4
            uv.data[k].uv = (u + quarter - cell, .002 + .996 * (p.z - zero) / height)


def cluster(engine, label, radius, exit_z):
    for i in range(5):
        name = label + ("_center" if i == 0 else "_" + str(i))
        angle = (i - .5) * math.pi / 2
        root = pos(radius if i else 0, angle, exit_z)
        installed = engines.place(engine, name, root, roll_deg=math.degrees(angle))
        for obj in installed:
            if obj.name.endswith(("_extension", "_nozzle")):
                for face in obj.data.polygons:
                    if abs(face.normal.z) > .999:
                        face.use_smooth = False


def shell_band(name, radius, z0, z1, thickness=.056, material=WHITE, segments=80):
    return parts.lathe(name, [(radius, z0), (radius, z1), (radius - thickness, z1),
                              (radius - thickness, z0)], closed=True, segments=segments, material=material)


def conduit(name, angle, radius, z0, z1, width=.26, depth=.14, mat=WHITE):
    return parts.box(name, (depth, width, z1 - z0), pos(radius + depth / 2 - .012, angle, (z1 + z0) * .5),
                     roll_deg=math.degrees(angle), material=mat)


def first_stage(spec, r, z, station):
    dims = spec["facts"]["first_stage"]["value"]
    foot, tip = station(dims["fairing_start"]), station(dims["fairing_top"])
    top = z["sic"]
    with parts.assembly("sic", core=True):
        cluster(engines.load(spec, "f1"), "f1", r, 0)
        mat = paint(spec, "sic", foot, top, [(foot, 21.1, .47), (39, top, .47)],
                    [(foot, 10, 42), (21.1, 27.7, 48), (39, top, 42)])
        skin = barrel("sic_skin", r, foot, top, mat, 96)
        wrap(skin, 0, top - foot)
        for i, h in enumerate([foot, 10, 21.1, 27.7, 39, z["splice"]]):
            barrel(f"sic_join_{i}", r + .033, h, h + .075, METAL)
        # A rolled rim and shallow convex LOX closeout become visible on release.
        parts.lathe("sic_crown", [(0, top - 1.03), (r, top - 1.03), (r, top - .98),
                                  (r * .75, top - .62), (r * .42, top - .42), (0, top - .39)], segments=64, material=METAL)
        shell_band("sic_lip", r, top - .13, top)
        barrel("sic_crown_cap", .56, top - .41, top - .34, "dark_metal", 24, caps=True)
        for i in range(12):
            a = TAU * i / 12
            parts.strut(f"dome_seam_{i}", pos(r * .42, a, top - .42),
                        pos(r * .75, a, top - .62), .018, 5, "dark_metal")
        barrel("heat_shield", r, foot + .02, foot + .15, "dark_metal", caps=True)
        for i in range(4):
            a = (i + .5) * TAU / 4
            fair = dims["fairing_radius"]
            # The scoops are open underneath. The fin root follows the sloping fairing.
            parts.lathe(f"fairing_{i}", [(fair, foot), (.38, tip - .28), (.22, tip), (0, tip + .06)],
                        location=pos(r, a, 0), segments=32, material=WHITE)
            shell_r = dims["fin_radius"]
            parts.surface(f"fin_{i}", pos(r + .93, a, foot + 4.65), 3.15,
                          pos(shell_r, a, foot + 2.58), 1.08, .075, kind="lens",
                          chord_dir=(0, 0, -1), chords=5, material=METAL)
            for j in range(-3, 4):
                angle = a + j * .42
                root = pos(r, a, 0)
                parts.strut(f"shroud_{i}_{j}", root + pos(fair, angle, foot),
                            root + pos(.38, angle, tip - .28), .032, 5, METAL)
            # Heat shield under the shroud. The engine throat passes through the central hole.
            parts.lathe(f"skirt_sheath_{i}", [(.71, .0), (fair, .0), (fair, .12), (.71, .12)],
                        location=pos(r, a, foot), closed=True, material="dark_metal", segments=28)
            for j in (-1, 1):
                angle = a + j * .59
                root = pos(r, a, 0) + pos(1.5, angle, foot - .14)
                parts.cylinder(f"retro_{i}_{j}", .196, 1.66, root, segments=12, material=METAL)
                parts.cylinder(f"retro_mount_{i}_{j}", .24, .13, root, segments=12, material="dark_metal")
            # F-1 extension reinforcements stand proud of each bell.
            for j, h in enumerate((.14, .57, 1.0, 1.43)):
                rr = 1.795 - (1.765 - 1.396) * h / 1.6637
                for k in ([i, 4] if i == 0 else [i]):
                    parts.cylinder(f"extension_ring_{k}_{j}", rr + .028, .064,
                                   pos(0 if k == 4 else r, a, h), segments=20, material=METAL, caps=False)
        for i, angle in enumerate((0, math.pi)):
            conduit(f"sic_raceway_{i}", angle, r, foot, top, .34, .18)
            for j in range(11):
                conduit(f"sic_clamp_{i}_{j}", angle, r, 6.4 + j * 3.3,
                        6.49 + j * 3.3, .39, .202, METAL)


def upper_stages(spec, r, small, z, pitch, engine, bell):
    lo, hi, top = z["sic"], z["interstage"], z["sii"]
    with parts.assembly("sii_interstage"):
        skin = barrel("sii_interstage_skin", r, lo, hi,
                      paint(spec, "interstage", lo, hi, [(lo, hi, .47)], [(lo, hi, 44)]), 96)
        wrap(skin, 0, hi - lo)
        for i, h in enumerate((lo, hi - .11)):
            shell_band(f"interstage_rim_{i}", r + .04, h, h + .11, .14)
        for i in range(4):
            conduit(f"interstage_guide_{i}", i * TAU / 4, r, lo, lo + .83, .35, .15)
    with parts.assembly("sii"):
        cluster(engine, "j2", pitch, z["j2"] - bell)
        mount = z["j2"]
        parts.lathe("sii_thrust", [(0, mount), (3.2, mount), (3.39, mount + .27),
                                  (r, hi + .35), (0, hi + .35)], segments=64, material=METAL)
        barrel("sii_shield", 4.47, mount - .28, mount - .19, "foil_silver", 56, caps=True)
        for i in range(16):
            a = i * TAU / 16
            parts.strut(f"sii_longeron_{i}", pos(3.22, a, mount), pos(r, a, hi), .066, 6)
        mat = paint(spec, "sii", hi, top, [(hi, 51.29, .47), (51.29, 51.95, .95)],
                    [(hi, 51.29, 44), (63.52, top, 44)])
        skin = barrel("sii_skin", r, hi, top, mat, 96)
        wrap(skin, 0, top - hi, .5)
        for i, h in enumerate([hi, 51.29, 63.52, top - .08]):
            barrel(f"sii_joint_{i}", r + .048, h, h + .08, METAL)
        for i in range(4):
            conduit(f"sii_service_{i}", (i + .5) * TAU / 4, r, hi, top)
        # The tapered S-II/S-IVB interstage leaves with the spent second stage.
        end = z["taper"]
        paintwork = paint(spec, "adapter", top, end, [(top, top + .45, .96),
                          (top + .45, top + 3.21, .5)], [(top, end, 40)])
        cone = parts.lathe("sii_taper", [(r, top), (small, end)], segments=96, material=paintwork)
        wrap(cone, top, end - top)
        shell_band("sii_top_joint", small + .06, end - .16, end, .16)
        barrel("sii_dome", r, top - .26, top, METAL, 64, caps=True)
    with parts.assembly("sivb"):
        engines.place(engine, "third_j2", (0, 0, z["third_gimbal"] - bell))
        parts.lathe("sivb_thrust", [(0, z["third_gimbal"]), (1, z["third_gimbal"]),
                                   (small, z["taper"] + .5), (0, z["taper"] + .5)],
                    segments=48, material=METAL)
        base, top = z["taper"], z["sivb"]
        mat = paint(spec, "sivb", base, top, [(top - 1.12, top, 1)],
                    [(base, base + 2.09, 32), (top - 2.32, top, 32)])
        skin = barrel("sivb_skin", small, base, top, mat)
        wrap(skin, 0, top - base)
        for i, h in enumerate((base + .12, base + 2.09, top - 2.32, top - 1.18)):
            barrel(f"sivb_joint_{i}", small + .027, h, h + .06, METAL)
        for i in range(4):
            a = i * TAU / 4
            conduit(f"third_tunnel_{i}", a, small, base, top - 1.12, .2, .11)
            conduit(f"sivb_pack_{i}", a + .31, small, base + .13, base + 1.85, .51, .29)
            conduit(f"iu_panel_{i}", a, small, top - .64, top - .27, .45, .08)
        barrel("instrument_unit", small, top, z["iu"], BLACK, caps=True)


def payload(z, r, service, tower):
    # Slightly raised panel seams outline the four doors of the lunar module adapter.
    base, joint, top, shoulder = z["iu"], z["sla_joint"], z["sla"], z["sm"]
    with parts.assembly("sla"):
        parts.lathe("adapter", [(r, base), (service, top)], segments=64)
        rj = r + (service - r) * (joint - base) / (top - base)
        barrel("door_band", rj + .03, joint - .064, joint + .064, METAL, 64)
        for i in range(4):
            a = (i + .5) * TAU / 4
            parts.strut(f"sla_rail_{i}", pos(r, a, base), pos(service, a, top), .032, 6, WHITE)
            conduit(f"sla_hinge_{i}", a + .24, rj, joint - .12, joint + .2, .36, .155, METAL)
    with parts.assembly("csm"):
        barrel("service_module", service, top, shoulder, METAL, 64, caps=True)
        for i, h in enumerate([top + .12, top + 1.38, shoulder - .35]):
            barrel(f"sm_frame_{i}", service + .014, h, h + .032, "foil_silver", 64)
        for i in range(8):
            conduit(f"sm_panel_{i}", TAU * i / 8 + .2, service, top, shoulder,
                    .037, .025, "dark_metal")
        for i in range(4):
            a = i * TAU / 4
            # Thermal control banks between bright service module panels (S69-39961).
            parts.lathe(f"radiator_{i}", [(0, 0), (service + .026, 0),
                       (service + .026, .93), (0, .93)], segments=12, sweep_deg=51,
                       roll_deg=i * 90 + 42, material=WHITE, location=(0, 0, top + .28))
            for j in range(4):
                h = top + .41 + .19 * j
                parts.lathe(f"radiator_seam_{i}_{j}", [(0, 0), (service + .029, 0),
                            (service + .029, .022), (0, .022)], segments=12,
                            sweep_deg=51, roll_deg=i * 90 + 42, material=METAL, location=(0, 0, h))
            # Reaction control quads. Paired cones exhaust along tangent and axial directions.
            conduit(f"umbilical_{i}", a + .52, service, shoulder - .69,
                    shoulder - .41, .43, .05, WHITE)
            mid = shoulder - 1.19
            conduit(f"rcs_{i}", a, service, mid - .17, mid + .17, .34, .29, "foil_silver")
            for j in range(4):
                direction = pos(math.cos(j * TAU / 4), a + TAU / 4, math.sin(j * TAU / 4))
                parts.lathe(f"thruster_{i}_{j}", [(.048, 0), (.12, .204), (.104, .204), (.032, 0)],
                            closed=True, location=pos(service + .19, a, mid) + .145 * direction,
                            direction=direction, segments=12, material="dark_metal")
        barrel("cm_rim", service + .043, shoulder - .09, shoulder + .12, WHITE, 64)
        parts.lathe("boost_cover", [(service, shoulder), (service, shoulder + .16),
                    (.82, shoulder + 2.17), (.6, shoulder + 2.72), (.59, z["cm"]), (0, z["cm"])],
                    segments=64, material=WHITE)
        barrel("cover_joint", .64, shoulder + 2.68, shoulder + 2.75, "alloy", 40)
        for i in range(8):
            a = (i + .5) * TAU / 8
            parts.strut(f"cover_seam_{i}", pos(service, a, shoulder + .16),
                        pos(.82, a, shoulder + 2.17), .023, 5, WHITE)
    with parts.assembly("les"):
        foot = shoulder + 1.81
        mount = z["tip"] - 6.03
        for i in range(4):
            a = TAU / 4 * i + TAU / 8
            parts.strut(f"tower_leg_{i}", pos(1, a, foot), pos(.56, a, mount + .07), .08, 8, WHITE)
            for level in range(2):
                low, high = foot + .18 + level * 1.86, foot + .18 + (level + 1) * 1.86
                r1 = 1 - .44 * (low - foot) / (mount - foot)
                r2 = 1 - .44 * (high - foot) / (mount - foot)
                for j in (-1, 1):
                    parts.strut(f"tower_web_{i}_{level}_{j}", pos(r1, a, low),
                                pos(r2, a + j * TAU / 4, high), .039, 6, WHITE)
                parts.strut(f"tower_rail_{i}_{level}", pos(r2, a, high),
                            pos(r2, a + TAU / 4, high), .055, 6, WHITE)
            parts.lathe(f"escape_exhaust_{i}", [(.079, 0), (.176, .44), (.154, .44), (.059, 0)],
                        location=pos(.28, a + TAU / 8, mount + .23), direction=pos(.44, a + TAU / 8, -1),
                        segments=16, closed=True, material="dark_metal")
        shell_band("escape_bracket", .689, mount, mount + .07, .08, "alloy", 32)
        parts.lathe("tower_skirt", [(0, 0), (.68, 0), (tower, .45), (0, .45)],
                    location=(0, 0, mount), material=WHITE)
        barrel("escape_motor", tower, mount + .39, z["tip"] - .77, WHITE, 32, caps=True)
        for i, h in enumerate([mount + .62, mount + 1.05, z["tip"] - 1.9, z["tip"] - .83]):
            barrel(f"escape_band_{i}", tower + .015, h, h + .048, METAL, 32)
        parts.lathe("q_ball", [(tower, z["tip"] - .77), (.186, z["tip"] - .23),
                              (.086, z["tip"] - .04), (0, z["tip"])], segments=32, material="dark_metal")


def build(spec):
    facts = {k: e["value"] for k, e in spec["facts"].items()}
    dims = {k: e["value"] for k, e in spec["dimensions"].items()}
    s = facts["station_in"]
    def height(station):
        return (station - s["exit"]) * .0254
    z = {k: height(v) for k, v in s.items()}
    r, small = dims["barrel"] / 2, dims["third"] / 2
    first_stage(spec, r, z, height)
    upper_stages(spec, r, small, z, dims["sii_engines"] / 2, facts["j2"],
                 facts["j2_exit_from_gimbal_in"] * .0254)
    payload(z, small, dims["service"] / 2, dims["escape"] / 2)
