# Super Heavy, Starship V3's booster. Built from lib/parts in metres; every number comes from
# specs/superheavy.json ("dimensions", "facts", "from_photos", each with its source).
# Frame: z up, engine bell exits at z = 0, axis on x = y = 0; +x is the heat-shield side
# of the ship it carries, away from the tower.
import math
import numpy as np
from mathutils import Vector
from lib import engines, materials, parts, tiling

def _at(angle_deg, r, z):
    a = math.radians(angle_deg)
    return (r * math.cos(a), r * math.sin(a), z)

def build(spec):
    D = {k: v["value"] for k, v in spec["dimensions"].items()}
    F = {k: v["value"] for k, v in spec["facts"].items()}
    P = {k: v["value"] for k, v in spec["from_photos"].items()}
    R = D["diameter"] / 2
    hb = D["height"]
    steel = "stainless_steel"
    sm = spec["materials"]
    wl = P["weld_lines"]
    welds, relief, roll_w, roll_h = tiling.rolled_steel("superheavy", sm[steel]["hex"], F["ring_height"], R, wl)
    steel_tex = materials.image("stainless_steel_textured", welds, relief, metallic=sm[steel]["metallic"],
                                roughness=sm[steel]["roughness"])

    with parts.assembly("booster", core=True):
        aft = P["engines_below_skirt"]
        tank_top = hb - P["hot_stage_crown"]["height"]   # the dome's base, where the struts stand
        tank = parts.cylinder("booster_tank", R, tank_top - aft, location=(0, 0, aft), segments=64,
                              material=steel_tex)
        for face in tank.data.polygons:
            if abs(face.normal.z) > 0.999:
                face.use_smooth = False
        tiling.cyl_uv(tank, roll_w, roll_h, R)

        # 33 Raptor 3s (facts.engine_rings): 3 centre and 10 middle hanging lowest (exits at
        # z = 0) from their own thrust structure, 20 outer on the aft skirt, beyond the tank wall,
        # their exits from_photos.engine_layout.outer_raised higher.
        el = P["engine_layout"]
        rap = engines.load(spec, "raptor3")
        c = F["centre_engine_clocking_deg"]
        centre = [90, 90 + c[0], 90 + c[0] + c[1]]
        rings = [(el["centre_r"], centre, 0), (el["middle_r"], [18 + 36 * k for k in range(10)], 0),
                 (el["outer_r"], [9 + 18 * k for k in range(20)], el["outer_raised"])]
        covered = engines.cluster(rap, lod="low", shielded=True)
        exposed = engines.cluster(rap, lod="low")
        k = 0
        for r, angles, z in rings:
            for a in angles:
                name = f"booster_engine_{k:02d}"
                if r < el["inner_structure"]["r"]:
                    # The inner 13 disappear into the closed shield.
                    covered(name, _at(a, r, z), a)
                else:
                    objs = exposed(name, _at(a, r, z), a)
                    top = max((o.matrix_world @ v.co).z for o in objs for v in o.data.vertices)
                    parts.cylinder(f"{name}_mount", el["mount_r"], aft - top + 0.04,
                                   location=_at(a, r, top - 0.06), segments=8,
                                   material="dark_metal")
                k += 1
        # The aft plate, covered in metallic tiles (from_photos.aft_plate_tiles): one tile in a
        # small repeating image, mapped flat from below.
        tl = P["aft_plate_tiles"]
        n = 64
        lin = materials.definition("dark_metal")[0]   # stored linear; the image is sRGB
        srgb = [c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in lin]
        base = np.tile(np.array(srgb, np.float32), (n, n, 1))
        base[:2, :] *= tl["seam_darken"]
        base[:, :2] *= tl["seam_darken"]
        tile_img = tiling.image("superheavy", "aft_plate_tiles", base, "sRGB")
        tile_mat = materials.image("aft_plate_tiles", tile_img, metallic=0.8, roughness=0.45)
        plate = parts.cylinder("booster_aft_plate", R - 0.05, 0.05, location=(0, 0, aft - 0.04),
                               segments=64, material=tile_mat)
        uvl = plate.data.uv_layers.new(name="UVMap")
        for loop in plate.data.loops:
            co = plate.matrix_world @ plate.data.vertices[loop.vertex_index].co
            uvl.data[loop.index].uv = (co.x / tl["tile"], co.y / tl["tile"])

        # Shielding round the inner 13's actuators (from_photos.inner_shielding): a plate
        # closing the inner structure, and a boot round each inner engine below it.
        sh = P["inner_shielding"]
        parts.cylinder("booster_inner_shield", el["inner_structure"]["r"], sh["thickness"],
                       location=(0, 0, sh["z"] - sh["thickness"] / 2), segments=48,
                       material="dark_metal")
        for j, (r, angles, _) in enumerate(rings[:2]):
            for a in angles:
                x, y, _ = _at(a, r, 0)
                parts.lathe(f"booster_inner_boot_{j}_{int(a) % 360:03d}",
                            [(sh["boot_bottom_r"], sh["z"] - sh["boot_height"]),
                             (sh["boot_top_r"], sh["z"]), (sh["boot_top_r"] - 0.03, sh["z"]),
                             (sh["boot_bottom_r"] - 0.03, sh["z"] - sh["boot_height"])],
                            closed=True, location=(x, y, 0), segments=10, smooth=False,
                            material="dark_metal")
        it = el["inner_structure"]                     # the inner 13's own thrust structure
        parts.lathe("booster_inner_structure",
                    [(it["r"] - 0.04, aft), (it["r"], aft), (it["r"], it["bottom"]),
                     (it["r"] - 0.04, it["bottom"])], closed=True, segments=48, smooth=False,
                    material="dark_metal")

        # Aft end (from_photos.aft_manifold), from the bottom up: a skirt round the outer
        # engines' tops with a square hole between each pair, a thick ring, then a band of
        # tubes round the body with clamp blocks, three thin pipes running between them.
        am = P["aft_manifold"]
        sk_top = aft + am["skirt_height"]
        ring_top = sk_top + am["ring_height"]
        band_top = ring_top + am["band_height"]
        parts.lathe("booster_aft_skirt",
                    [(R - 0.05, aft), (am["skirt_r"], aft), (am["skirt_r"], sk_top),
                     (am["ring_r"], sk_top), (am["ring_r"], ring_top), (am["band_r"], ring_top),
                     (am["band_r"], band_top), (R - 0.05, band_top)],
                    closed=True, segments=64, smooth=False, material="dark_metal")
        hw, hh = am["hole"]
        for i in range(am["holes"]):
            a = 360 * i / am["holes"]
            parts.box(f"booster_aft_skirt_hole_{i:02d}", (0.02, hw, hh),
                      location=_at(a, am["skirt_r"] + 0.005, aft + am["skirt_height"] / 2),
                      roll_deg=a, material="grid_fin")

        def ring(name, z, d, r):
            q = d / 2
            pr = [(r + q * math.cos(t), z + q * math.sin(t))
                  for t in [2 * math.pi * s / 6 for s in range(6)]]
            parts.lathe(name, pr, closed=True, segments=48, smooth=False, material="dark_metal")

        for n, (dz, d) in enumerate(am["tubes"]):
            ring(f"booster_aft_tube_{n}", ring_top + dz, d, am["band_r"] + d / 2)
        cw, ch_, cd = am["clamp"]
        for n, dz in enumerate(am["pipes_at"]):
            ring(f"booster_aft_pipe_{n}", ring_top + dz, am["pipe_d"], am["band_r"] + cd / 2)
        for i in range(am["clamps"]):
            a = 360 * (i + 0.5) / am["clamps"]
            parts.box(f"booster_aft_clamp_{i:02d}", (cd, cw, ch_),
                      location=_at(a, am["band_r"] + cd / 2 - 0.02, ring_top + am["clamps_at"]),
                      roll_deg=a, material="dark_metal")

        # Lower-body fairings (from_photos.chines): four box sections 90 degrees apart, their
        # tops chamfered back into the body.
        ch = P["chines"]
        depth = ch["stands_out"] + 0.05
        z_top = aft + ch["top_above_aft_end"]
        h = z_top - band_top
        c = ch["top_chamfer"] / h
        for i, a in enumerate(ch["angles_deg"]):
            t = Vector(_at(a + 90, 1, 0))
            mid = Vector(_at(a, R - 0.05 + depth / 2, (band_top + z_top) / 2))
            # The plate's u runs inward here (up x tangent), so u = 0 is the outer face.
            parts.outline_plate(f"booster_chine_{i}", [(1, 0), (0, 0), (0, 1 - c), (1, 1)],
                                depth, h, ch["width"], location=tuple(mid - t * ch["width"] / 2),
                                direction=tuple(t), material=steel)

        # Raceway (from_photos.raceway): a narrow cover down the body, swelling at its top into
        # a fairing with a pointed end; two pipes run beside it on clamps, the outer one bending
        # into the tank through a port at the top.
        rw = P["raceway"]
        ra = rw["angle_from_x_deg"]
        f_top = hb - rw["fairing_top_below_top"]
        f_bot = f_top - rw["fairing_length"]
        fw = rw["fairing_width"] / 2
        parts.lathe("booster_raceway_fairing",
                    [(0, f_bot), (rw["width"] / 2, f_bot), (fw, f_bot + rw["fairing_taper"]),
                     (fw, f_top - rw["fairing_point"]), (fw * 0.35, f_top - 0.15), (0, f_top)],
                    location=_at(ra, R + rw["stands_out"] - fw, 0), segments=16, material=steel)
        parts.box("booster_raceway", (rw["stands_out"] + 0.1, rw["width"], f_bot + 0.1 - (aft + 0.4)),
                  location=_at(ra, R + rw["stands_out"] / 2 - 0.05, (aft + 0.4 + f_bot + 0.1) / 2),
                  roll_deg=ra, material=steel)
        pp = rw["pipes"]
        z_lo = aft + 0.4
        for k, (off, dia, top_below) in enumerate(zip(pp["offsets_deg"], pp["diameters"], pp["top_below_top"])):
            a = ra + off
            r_out = R + pp["stands_out"]
            z_hi = hb - top_below
            parts.tube(f"booster_raceway_pipe_{k}",
                       [_at(a, r_out, z_lo), _at(a, r_out, z_hi), _at(a, R - 0.05, z_hi)],
                       dia / 2, segments=10, bend_radius=0.3, material=steel)
            z = z_hi - pp["clamp_spacing"]
            while z > z_lo + 0.3:
                parts.box(f"booster_raceway_clamp_{k}_{int(round(z * 10)):04d}",
                          (pp["stands_out"] + 0.05, 0.12, 0.15),
                          location=_at(a, R + pp["stands_out"] / 2 - 0.02, z), roll_deg=a,
                          material="grid_fin")
                z -= pp["clamp_spacing"]

        # Integrated hot stage: the methane tank's exposed dome inside a crown of V struts
        # that carries a ring the ship stands on.
        hsr = P["hot_stage_struts"]
        dh = hsr["dome_height"]
        dome = [(R, 0)] + [(R * math.cos(t), dh * math.sin(t))
                           for t in [math.radians(x) for x in range(15, 90, 15)]] + [(0, dh)]
        parts.lathe("booster_dome", dome, location=(0, 0, tank_top - 0.01), segments=48,
                    material=steel)
        # Top ring: a flat band the ship stands on (from_photos.hot_stage_crown).
        cr = P["hot_stage_crown"]
        ring_t, band_t = cr["ring_height"], cr["ring_thickness"]
        parts.lathe("hotstage_ring", [(R - band_t, hb - ring_t), (R, hb - ring_t), (R, hb),
                                      (R - band_t, hb)], closed=True, segments=64, smooth=False,
                    material=steel)
        # V struts: round tubes tapering at both ends, each pair's feet meeting in a bracket on
        # the tank's top edge, their heads spread round the ring.
        n = hsr["v_pairs"]
        sr = hsr["strut_diameter"] / 2
        re_ = cr["strut_end_diameter"] / 2
        r_axis = R - sr - 0.02
        for i in range(n):
            a = 360 * i / n
            foot = Vector(_at(a, r_axis, tank_top + cr["foot_above_tank_top"]))
            for j, da in enumerate((-180 / n, 180 / n)):
                head = Vector(_at(a + da, r_axis, hb - ring_t / 2))
                L = (head - foot).length
                tb, tt = cr["taper_bottom"], cr["taper_top"]
                parts.lathe(f"hotstage_strut_{i:02d}_{j}",
                            [(0, 0), (re_, 0), (sr, tb), (sr, L - tt), (re_, L), (0, L)],
                            location=tuple(foot), direction=tuple(head - foot), segments=10,
                            material=steel)
            # Bracket under the feet: a dark fork, or a steel box on a gold base
            # (from_photos.hot_stage_crown.brackets).
            br = cr["bracket"]
            z_top = tank_top + cr["foot_above_tank_top"] + 0.05
            out = Vector(_at(a, 1, 0))
            side = Vector((-out.y, out.x, 0))
            c = Vector(_at(a, R + br["depth"] / 2 - 0.05, z_top - br["height"] / 2))
            if round(a) in cr["steel_brackets_deg"]:
                parts.box(f"hotstage_bracket_{i:02d}", (br["depth"], br["width"], br["height"] - br["base"]),
                          location=tuple(c + Vector((0, 0, br["base"] / 2))), roll_deg=a, material=steel)
                parts.box(f"hotstage_bracket_{i:02d}_base", (br["depth"], br["width"], br["base"]),
                          location=tuple(c - Vector((0, 0, (br["height"] - br["base"]) / 2))), roll_deg=a,
                          material="bracket_gold")
            else:
                for k, sgn in enumerate((-1, 1)):
                    parts.box(f"hotstage_bracket_{i:02d}_{k}", (br["depth"], br["prong"], br["height"]),
                              location=tuple(c + side * sgn * (br["width"] - br["prong"]) / 2),
                              roll_deg=a, material="grid_fin")
                parts.box(f"hotstage_bracket_{i:02d}_top", (br["depth"], br["width"], br["prong"]),
                          location=tuple(c + Vector((0, 0, br["height"] / 2 - br["prong"] / 2))),
                          roll_deg=a, material="grid_fin")

        # Hot-stage actuators (from_photos.hot_stage_actuators): a box on the ring's inside and
        # a rod reaching in to the dome, shown extended; and a pipe up from the dome's top and
        # down its side.
        ha = P["hot_stage_actuators"]
        z_act = tank_top + ha["above_tank_top"]
        st = math.asin(min(ha["above_tank_top"] / dh, 1.0))
        r_dome = R * math.cos(st)                      # the dome's radius at the rods' height
        bd_, bw_, bh_ = ha["box"]
        for a in ha["angles_deg"]:
            parts.box(f"hotstage_actuator_{a:03d}", (bd_, bw_, bh_), location=_at(a, ha["box_r"], z_act),
                      roll_deg=a, material="dark_metal")
            r0 = ha["box_r"] - bd_ / 2 + 0.02
            parts.cylinder(f"hotstage_actuator_{a:03d}_rod", ha["rod_diameter"] / 2, r0 - r_dome + 0.08,
                           location=_at(a, r_dome - 0.08, z_act), direction=_at(a, 1, 0), segments=8,
                           material="raptor_steel")
        hp = ha["pipe"]
        off = hp["stands_off"]
        pts = [_at(hp["angle_deg"], 0.0, tank_top + dh - 0.05),
               _at(hp["angle_deg"], 0.0, tank_top + dh + hp["rise"])]
        for deg in (75, 55, 35, 15, 3):
            t_ = math.radians(deg)
            pts.append(_at(hp["angle_deg"], (R + off) * math.cos(t_) - 0.3,
                           tank_top + (dh + off) * math.sin(t_)))
        parts.tube("hotstage_pipe", pts, hp["diameter"] / 2, segments=8, bend_radius=0.3,
                   bend_steps=3, material=steel)

        # Round ports in octagonal plates below the crown (from_photos.crown_ports).
        cp = P["crown_ports"]
        for i, a in enumerate(cp["angles_deg"]):
            z = tank_top - cp["below_tank_top"]
            parts.prism(f"booster_port_plate_{i}", 8, cp["plate_diameter"] / 2, 0.04,
                        location=_at(a, R - 0.01, z), direction=_at(a, 1, 0), roll_deg=22.5,
                        material=steel)
            parts.cylinder(f"booster_port_{i}", cp["port_diameter"] / 2, 0.1,
                           location=_at(a, R, z), direction=_at(a, 1, 0), segments=20,
                           material="grid_fin")

        # A ribbed band of fittings round the booster (from_photos.band).
        bd = P["band"]
        b1 = hb - bd["top_below_booster_top"]
        b0 = b1 - bd["height"]
        # The ribbed band is barely visible at full length. A grooved relief
        # tile keeps the raised edges crisp in the close inspection view.
        stripe = (np.arange(64) + 0.5) / 64
        grooves = np.exp(-((stripe - 0.5) / 0.10)**2)
        tex = tiling.image("superheavy", "band_ribs", (np.tile(np.array(srgb), (8, 64, 1)) *
                           (1 - 0.3*grooves[None, :, None])).astype(np.float32), "sRGB")
        normal = tiling.relief("superheavy", "band_normal", np.tile(-bd["rib_depth"] * grooves, (8, 1)),
                               bd["rib_spacing"], bd["height"])
        rib = materials.image("band_ribs", tex, normal, metallic=0.8, roughness=0.45)
        band = parts.lathe("booster_band", [(R - 0.05, b0), (R + bd["stands_out"], b0),
                                     (R + bd["stands_out"], b1), (R - 0.05, b1)], closed=True,
                    segments=64, material=rib)
        for face in band.data.polygons:
            if abs(face.normal.z) > 0.999:
                face.use_smooth = False
        repeats = round(2 * math.pi * R / bd["rib_spacing"])
        tiling.cyl_uv(band, 2 * math.pi * R / repeats, bd["height"], R)

        # Grid fins: three, in a T (90/90/180): +y, -y and the heat-shield side (+x).
        gf = P["grid_fin"]
        zc = hb - gf["top_below_booster_top"] - gf["thickness"] / 2
        for a, tag in ((90, "left"), (-90, "right"), (0, "windward")):
            parts.grid_fin(f"grid_fin_{tag}", gf["stands_out"] + 0.1, gf["width"], gf["thickness"],
                           gf["pitch"], location=_at(a, R - 0.1, zc), direction=_at(a, 1, 0),
                           wall=gf["wall"], notch=gf["notch"], notch_top=0.0,
                           material="grid_fin")
            # The fin turns on a round, geared mount on the body (from_photos.grid_fin_mount).
            gm = P["grid_fin_mount"]
            r, d, b = gm["diameter"] / 2, gm["stands_out"], gm["bevel"]
            mount = parts.lathe(f"grid_fin_{tag}_mount",
                                [(r, -2*b), (r, b), (r-b, 2*b), (r-2*b, 2*b), (r-2*b, d-b),
                                 (r-b, d-b), (r-b, d), (0, d)],
                                location=_at(a, R, zc), direction=_at(a, 1, 0), segments=24,
                                material=["grid_fin", "dark_metal"])
            for face in mount.data.polygons:
                if abs(face.normal.z) > 0.999:
                    face.use_smooth = False
                if 2*b < face.center.z < d-b:
                    face.material_index = 1
