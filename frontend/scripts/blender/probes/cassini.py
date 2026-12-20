# Cassini-Huygens, as launched: Huygens attached, magnetometer boom and RPWS antennas deployed.
# Built in the frame of NASA's model A (refs/cassini/reference-sheet.png) so the sheets overlay:
# z up with the dish on top, Huygens toward +x, magnetometer boom toward +y. That is the
# spacecraft frame turned 180 degrees about Y (spec note). Metres. Checked sizes come from the
# spec's `dimensions`; positions and sizes no document gives come from `from_reference_model`
# (measured on model A), every z stretched so the stack is the documented 6.8 m.
import math

import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from lib import includes, materials, parts, tiling

def _along(start, direction, s):
    return tuple(start[i] + direction[i] * s for i in range(3))

def _omit_buried_panels(obj, bus, bottom, top):
    """Drop only triangles completely inside the closed, convex bus core."""
    directions = [(math.cos(i * math.tau / bus["sides"]), math.sin(i * math.tau / bus["sides"]))
                  for i in range(bus["sides"])]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    buried = {v for v in bm.verts if bottom + .001 < v.co.z < top - .001
              and all(v.co.x * x + v.co.y * y < bus["apothem"] - .001 for x, y in directions)}
    hidden = [f for f in bm.faces if all(v in buried for v in f.verts)]
    bmesh.ops.delete(bm, geom=hidden, context='FACES')
    bm.to_mesh(obj.data)
    bm.free()


def _recess(blanket, origin):
    """Tuck the existing blanket inward following the Huygens back-cover profile.

    Keep all the reference's facets, including outside the dish-shaped relief. A
    shallow floor clears the antenna caps. Two slopes approximate the stepped cone.
    Distances are estimated from specs/huygens.json, not tank dimensions.
    """
    for v in blanket.data.vertices:
        rel = v.co - origin
        r = math.hypot(rel.y, rel.z)
        inset = .678 - .39 * max(r - .34, 0) - .8 * max(r - .615, 0)
        if inset > 0:
            v.co.x = min(v.co.x, origin.x - inset)
    blanket.data.update()
    blanket.data.set_sharp_from_angle(angle=math.radians(30))


def _adapter(origin, angles):
    """Carrier-side spin-eject interface, retained when Huygens releases.

    Place three spring housings at the SEPS recess azimuths. At each pad
    the cover's floor is 198.5 mm aft of the separation plane. The spring
    interiors and probe-side fittings are hidden when mated.
    """
    axis = (-1, 0, 0)
    with parts.assembly("bus", core=True):
        ring = parts.lathe("huygens_support", [(.748, .428), (.772, .421), (.798, .424), (.81, .452),
                           (.81, .492), (.794, .507), (.735, .507), (.735, .446)],
                           location=origin, direction=axis, closed=True, segments=48, material="dark_metal")
        ring.data.set_sharp_from_angle(angle=0.7)
        parts.lathe("huygens_support_rim", [(.795, .419), (.807, .42), (.814, .432), (.809, .447)],
                    location=origin, direction=axis, segments=48, material="foil_silver")
        for i, angle in enumerate(angles, start=1):
            a = math.radians(angle)
            pad = origin + Vector((-.199, .773 * math.sin(a), .773 * math.cos(a)))
            parts.lathe(f"seps_adapter_{i}", [(0, 0), (.047, 0), (.051, .013), (.043, .025),
                        (.026, .025), (.026, .128), (.041, .128), (.041, .196), (.054, .204),
                        (.054, .24), (.027, .26), (.027, .42), (0, .42)],
                        location=pad, direction=axis, segments=12, material="foil_silver")
            parts.lathe(f"seps_sleeve_{i}", [(.027, .065), (.033, .071), (.033, .119), (.028, .128)],
                        location=pad, direction=axis, segments=12, material="dark_metal")


def _check_clearance(blanket, probe):
    """Check the assembled probe including hidden hardware, not just its outer shell."""
    def tree(obj):
        return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                    [f.vertices[:] for f in obj.data.polygons])

    shell = tree(blanket)
    for obj in probe:
        if obj.type == "MESH" and shell.overlap(tree(obj)):
            raise ValueError(f"Propulsion blanket intersects Huygens {obj.name}")


def build(spec):
    d = {k: v["value"] for k, v in spec["dimensions"].items()}
    ref = {k: v["value"] for k, v in spec["from_reference_model"].items() if isinstance(v, dict) and "value" in v}
    k = ref["z_stretch"]
    Z = lambda z: z * k
    P = lambda p: (p[0], p[1], Z(p[2]))

    # High-gain antenna (facts.hga_optics): paraboloid with F = 1315 mm and D = 4000 mm, so
    # D^2/16F deep (hga_depth), its rim where NASA's assembly model has it; opening up (+z).
    hg = ref["hga"]
    R = d["hga_diameter"] / 2
    depth = d["hga_depth"]
    F = R * R / (4 * depth)
    vertex = Z(hg["rim_z"] - depth)
    surf = lambda r: vertex + r * r / (4 * F)          # dish surface height at radius r
    with parts.assembly("hga"):
        parts.dish("hga", diameter=d["hga_diameter"], depth=depth, location=(0, 0, vertex),
                   rings=16, segments=72, material="hga_white")
        # Back structure (NASA assembly model): six radial ribs in two segments each and a
        # stiffening ring, on the back of the shell.
        rb = hg["ribs"]
        for i, az in enumerate(rb["azimuths_deg"]):
            c, s = math.cos(math.radians(az)), math.sin(math.radians(az))
            for j, (r0, z0, r1, z1, rad) in enumerate(rb["segments"]):
                # NASA's shell is thicker than ours: hang each rib just under our 20 mm shell.
                z0, z1 = (min(Z(z), surf(r) - 0.02 - rad) for r, z in ((r0, z0), (r1, z1)))
                parts.strut(f"hga_rib_{i + 1}_{j + 1}", (r0 * c, r0 * s, z0), (r1 * c, r1 * s, z1),
                            radius=rad, material="hga_white")
        rg = hg["ring"]
        g0, g1 = Z(rg["z"][0]) - 0.021, Z(rg["z"][1]) - 0.021       # under our shell too
        parts.lathe("hga_ring", [(rg["r"][0], g0), (rg["r"][1], g0), (rg["r"][1], g1), (rg["r"][0], g1)],
                    closed=True, segments=64, material="hga_white")
        # Six-strut CFRP tripod (facts.hga_optics): from three feet on the dish, each foot to the
        # two nearest corners of the subreflector deck.
        tp = hg["tripod"]
        for i, az in enumerate(tp["foot_azimuths_deg"]):
            fa = math.radians(az)
            foot = (tp["foot_r"] * math.cos(fa), tp["foot_r"] * math.sin(fa), Z(tp["foot_z"]))
            # Seat each pair on a common shoe tangent to the curved shell.
            r = tp["foot_r"]
            norm = Vector((-r * math.cos(fa) / (2 * F), -r * math.sin(fa) / (2 * F), 1)).normalized()
            pad = Vector((foot[0], foot[1], surf(r))) - .004 * norm
            parts.lathe(f"hga_shoe_{i + 1}", [(.075, 0), (.075, .012), (.055, .017), (.041, .039), (0, .039)],
                        location=pad, direction=norm, segments=16, material="foil_silver")
            for j, side in enumerate((-60, 60)):
                ta = math.radians(az + side)
                top = (tp["top_r"] * math.cos(ta), tp["top_r"] * math.sin(ta), Z(tp["top_z"]))
                name = f"hga_tripod_{i + 1}_{j + 1}"
                parts.strut(name, foot, top, radius=tp["radius"], material="dark_metal")
                # Titanium end fittings (facts.hga_optics), proportions estimated.
                for side_name, a, b in (("deck", top, foot), ("foot", foot, top)):
                    parts.lathe(f"{name}_{side_name}", [(.026, 0), (.026, .049), (.02, .061),
                                (.02, .105), (.014, .11)], segments=10, location=a,
                                direction=Vector(b) - Vector(a), material="foil_silver")
        # Subreflector and Kevlar deck with the S-band feed and LGA1, and the X/Ku/Ka feed
        # cluster at the Cassegrain focus: copied from NASA's assembly model (no document gives
        # their shape; refs/cassini/meshes, cut with run.py cut, see from_reference_model.meshes).
        parts.mesh_file("hga_deck", "refs/cassini/meshes/hga_deck.json", material="hga_white")
        feed = parts.mesh_file("hga_feed", "refs/cassini/meshes/hga_feed.json", material="hga_white")
        # The donor assembly's central horn is cut off at its 84 mm neck.
        # Continue the neck down to the new reflector with a flared collar.
        neck = min(v.co.z for v in feed.data.vertices)
        parts.lathe("hga_feed_stem", [(.109, vertex - .004), (.109, vertex + .024),
                    (.062, vertex + .044), (.042, vertex + .112), (.042, neck + .005)],
                    segments=24, material="hga_white")
        parts.lathe("hga_feed_clamp", [(.042, neck - .056), (.053, neck - .053),
                    (.053, neck - .033), (.042, neck - .031)], segments=24, material="foil_silver")

    # Upper equipment module: the 12-bay electronics bus (facts.bus), bay 1 on spacecraft +X
    # (our -x), under its blanket (PIA04603); bay panels where NASA's assembly model has them.
    bus = ref["bus"]
    b0, b1 = Z(bus["z"][0]), Z(bus["z"][1])
    n = bus["sides"]
    corner = bus["apothem"] / math.cos(math.pi / n)
    hs = ref["hga_support"]
    h0, h1 = Z(hs["z"][0]), Z(hs["z"][1])
    with parts.assembly("bus", core=True):
        parts.prism("bus", sides=n, radius=corner, height=b1 - b0, location=(0, 0, b0),
                    roll_deg=180 / n, material="blanket_amber")
        parts.cylinder("bus_cover", radius=bus["apothem"] * 0.98, length=0.03, location=(0, 0, b1), segments=n * 3,
                       material="blanket_amber")
        # Louvres, connectors and brackets on the bay faces, and the struts, bipods and brackets
        # between the bus top and the dish support: copied from NASA's assembly model.
        for name in ("bus_faces", "bus_upper"):
            panels = parts.mesh_file(name, f"refs/cassini/meshes/{name}.json", material="foil_silver")
            _omit_buried_panels(panels, bus, b0, b1)
        # The cylinder under the dish and its bottom plate (NASA assembly model).
        # The assembly's flat cap used to protrude through the reflector.
        # A hollow drum meets its underside at the outer circumference.
        r = hs["radius"]
        h1 = min(h1, surf(r) - .018)
        drum = parts.lathe("hga_support", [(r - .056, h0), (r, h0), (r, h1),
                           (r - .018, h1 - .008), (r - .018, h0 + .026), (r - .056, h0 + .026)],
                           segments=64, closed=True, material="white_paint")
        drum.data.set_sharp_from_angle(angle=.72)
        parts.cylinder("hga_support_plate", radius=hs["plate_radius"], length=hs["plate_thickness"],
                       location=(0, 0, Z(hs["plate_z"])), segments=48, material="white_paint")
        # Propulsion module under its blanket, and the lower equipment module below it.
        # The blanket wrapped over the tanks and the black blanket panels on its +-y sides, as
        # flown: copied from NASA model A (no document gives the tank or blanket sizes, and the
        # assembly model has no tanks).
        blanket = parts.mesh_file("prop_module", "refs/cassini/meshes/prop_blanket.json", material="blanket_amber")
        parts.mesh_file("prop_black", "refs/cassini/meshes/prop_black.json", material="blanket_black")
        # Lower equipment module under its black blanket (NASA model A).
        parts.mesh_file("lem", "refs/cassini/meshes/lem.json", material="blanket_black")

    # Main engine assembly (facts.main_engines): the two engines with their gimbals and
    # actuators under the thrust plate, copied from NASA's assembly model, nozzles down.
    with parts.assembly("engines"):
        parts.mesh_file("engines", "refs/cassini/meshes/engines.json", material="foil_silver")

    # Three RTGs at the base, radial (facts.rtg_count), each with its mount and its black shade
    # above it: copied from NASA's assembly model (GPHS-RTG with its eight fins, facts.rtg_fins;
    # checked against the documents by rtg_length and rtg_fin_span).
    for i in range(3):
        with parts.assembly(f"rtg_{i + 1}"):
            parts.mesh_file(f"rtg_{i + 1}", f"refs/cassini/meshes/rtg_{i + 1}.json", material="dark_metal")
            parts.mesh_file(f"rtg_mount_{i + 1}", f"refs/cassini/meshes/rtg_mount_{i + 1}.json", material="foil_silver")
            parts.mesh_file(f"rtg_shade_{i + 1}", f"refs/cassini/meshes/rtg_shade_{i + 1}.json", material="blanket_black")

    # Four RCS thruster clusters (facts.rcs_clusters) at the ends of their arms: the clusters
    # from NASA's assembly model, the arms under their gold blankets from model A.
    for i in range(4):
        with parts.assembly(f"rcs_{i + 1}"):
            parts.mesh_file(f"rcs_{i + 1}", f"refs/cassini/meshes/rcs_{i + 1}.json", material="foil_silver")
            parts.mesh_file(f"rcs_arm_{i + 1}", f"refs/cassini/meshes/rcs_arm_{i + 1}.json", material="blanket_amber")

    # Huygens on +x (spacecraft -X): its own model (specs/huygens.json, probes/huygens.py), its
    # separation plane 375 mm above its nose (huygens_nose_x, from NASA's assembly model) and
    # its +Xp toward the orbiter (our -x). Roll about its axis not checked against photos.
    hy = ref["huygens"]
    sep = ref["huygens_nose_x"] - 0.375
    origin = Vector((sep, hy["centre"][1], Z(hy["centre"][2])))
    _recess(blanket, origin)
    _adapter(origin, includes.spec(spec, "huygens")["facts"]["ring_items"]["value"]["seps_fittings_deg"])
    probe = includes.place(spec, "huygens", location=origin, direction=(-1, 0, 0))
    _check_clearance(blanket, probe)

    # LGA2 below Huygens, pointing -X (our +x) (facts.lga2): 6.4 cm across and 33.5 cm long
    # (documents), on the axis and with its tip where NASA's assembly model has it (ref lga2);
    # its mount plate and stub support copied from that model.
    lg = ref["lga2"]
    L = d["lga2_length"]
    with parts.assembly("lga2"):
        parts.cylinder("lga2", radius=d["lga2_diameter"] / 2, length=L, location=(lg["tip_x"] - L, 0.0, lg["axis_z"]),
                       direction=(1, 0, 0), segments=16, material="white_paint")
        parts.mesh_file("lga2_mount", "refs/cassini/meshes/lga2_mount.json", material="white_paint")
        parts.mesh_file("lga2_boom", "refs/cassini/meshes/lga2_boom.json", material="white_paint")

    # Remote sensing pallet on our -x (spacecraft +X): the pallet under its gold blanket from NASA
    # model A, the instruments on it (cameras, spectrometers and their radiators) from NASA's
    # assembly model, one mesh per finish.
    with parts.assembly("rsp"):
        parts.mesh_file("rsp", "refs/cassini/meshes/rsp_blanket.json", material="blanket_amber")
        for name, mat in (("black", "blanket_black"), ("silver", "foil_silver"), ("white", "white_paint"),
                          ("gold", "blanket_amber")):
            parts.mesh_file(f"rsp_{name}", f"refs/cassini/meshes/rsp_{name}.json", material=mat)
    # Fields and particles pallet (our +x side, toward -y) under its black blanket, with the
    # instruments on it: all from NASA model A, the as-flown look (the assembly model's pallet is
    # bare and differs in places), one mesh per finish.
    with parts.assembly("fpp"):
        parts.mesh_file("fpp", "refs/cassini/meshes/fpp_black_krinkle.json", material="blanket_black")
        for name, mat in (("plastic_dark", "black"), ("plastic_white", "white_paint"), ("aluminum", "foil_silver")):
            parts.mesh_file(f"fpp_{name}", f"refs/cassini/meshes/fpp_{name}.json", material=mat)

    # Magnetometer boom along +y (facts.mag_sensors): a three-longeron mast ("coiled longeron
    # mast") 0.275 m across, apex down, from the canister to the tip fitting, placed as NASA's
    # assembly model has it (ref mag_boom). The sensors and their fittings are copied from that
    # model: flux-gate 5.814 m and helium magnetometer 11.015 m from the spacecraft centre
    # (checked: mag_fgm_distance, mag_vhm_distance). The canister under its blanket from model A.
    mb = ref["mag_boom"]
    parts.mesh_file("mag_canister", "refs/cassini/meshes/mag_canister.json", material="blanket_amber")
    with parts.assembly("mag_boom"):
        for name, (y0, y1) in (("mag_boom", (mb["root_y"], mb["gap_y"][0])), ("mag_boom_2", (mb["gap_y"][1], mb["tip_y"]))):
            parts.boom(name, length=y1 - y0, width=mb["width"], location=(0, y0, mb["axis_z"]),
                       direction=(0, 1, 0), material="dark_metal")
        for name in ("mag_fgm_bracket", "mag_fgm", "mag_fgm_mount", "mag_tip", "mag_vhm"):
            parts.mesh_file(name, f"refs/cassini/meshes/{name}.json", material="foil_silver")

    # RPWS: three 10 m monopoles, 2.86 cm across (facts.rpws_layout), pointing as Table III of
    # Gurnett et al. 2004 gives them (facts.rpws_angles: polar angle from the spacecraft +Z,
    # azimuth from +X), turned into our frame (the spacecraft frame turned 180 deg about Y).
    # Roots from model A, each on a short mount back to the boom canister (estimated: model A's
    # roots sit just off it).
    for i, (r0, ant) in enumerate(zip(ref["rpws_roots"], ("Ev", "Eu", "Ew"))):
        th, ph = (math.radians(a) for a in spec["facts"]["rpws_angles"]["value"][ant])
        v = (-math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), -math.cos(th))
        parts.strut(f"rpws_mount_{i + 1}", P(r0), P(ref["mag_canister"]["centre"]), radius=0.03, material="blanket_amber")
        parts.cylinder(f"rpws_{i + 1}", radius=d["rpws_antenna_diameter"] / 2, length=d["rpws_antenna_length"],
                       location=P(r0), direction=v, segments=6, material="dark_metal")

    # Thermal blankets: every part in the gold or black blanket finish gets crinkled foil (the
    # spec's sampled colours; crease sizes estimated by eye from pia04603, no document gives
    # them), mapped by box projection since most blankets are copied meshes, not lathes.
    sm = spec["materials"]
    foils = {}
    for name in ("blanket_amber", "blanket_black"):
        fb, fn = tiling.crinkled_foil("cassini", f"{name}_foil", sm[name]["hex"], facet=0.06, tilt_deg=9,
                                      wrinkle=0.25, wrinkle_deg=8, spread=0.06, stretch=1.5,
                                      repeat=(FOIL_TILE, FOIL_TILE), px_per_m=700)
        foils[name] = materials.image(f"{name}_crinkled", fb, normal=fn, metallic=sm[name]["metallic"],
                                      roughness=sm[name]["roughness"])
    for obj in list(parts.collection().objects):
        if obj.type != "MESH" or not obj.data.materials:
            continue
        mats = obj.data.materials
        hit = [i for i, m in enumerate(mats) if m and m.name in foils]
        if not hit:
            continue
        for i in hit:
            mats[i] = foils[mats[i].name]
        tiling.box_uv(obj, FOIL_TILE)


FOIL_TILE = 0.6  # metres per foil tile
