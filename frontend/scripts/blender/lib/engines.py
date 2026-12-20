# Rocket and jet engines, built from an engine spec's "engine" block (every number sourced, as
# in any spec). An engine is a model of its own (specs/<engine>.json + a two-line probe) and a
# part other models use: a vehicle lists it in its spec's "engines" and calls `place`, so the
# vehicle is marked behind when the engine's spec changes and carries the engine's credits.
#
# Frame: the thrust axis is local z, pointing up through the engine; the nozzle exit (a jet's
# exhaust plane) is at z = 0 and the engine stands above it. `place` moves it into a vehicle.
#
# Rocket ("kind": "rocket"), lengths in metres:
#   nozzle:    exit_diameter, throat_diameter or area_ratio, length (throat to exit, along the
#              axis), wall, contour: "parabola" (initial_angle_deg, exit_angle_deg: a quadratic
#              Bezier from the throat to the exit with those wall angles, the usual approximation
#              of a thrust-optimised bell), "cone" (straight wall) or "traced" (profile: [[r, z],
#              ...] as fractions of the exit radius and of the length, measured from a side photo,
#              from the exit up to the throat)
#   chamber:   diameter, length (cylinder), convergent_length (throat to the cylinder), optional
#              hollow (open at the throat, its inside in materials.chamber_inside; full lod), optional
#              outside "cylinder" (a straight cylinder from the throat plane up)
#   powerhead: diameter, height (injector dome and the block above it)
#   gimbal:    diameter, height (the mount on top), optional
#   nozzle.outer_profile: optional [(r, z)] outside of the bell where it is wider than the wall
#   nozzle.ribs: optional flat strips down the bell {count, width, stands_out, from, to}, full lod
#   nozzle.tubes: optional tube-wall texture {count, split_below_throat, per_tile, groove (brightness
#              between tubes, 0-1, default 0.5), inner (the
#              coated inside, see _tube_wall)}, full lod only
#   nozzle.hoops (one group or a list), extension.hoops: optional stiffening rings {count, height, stands_out, from,
#              to, studs} (from and to: fractions of that part's length from its exit; studs
#              {shape "post"|"plate", count or angles {"ring": [deg]}, dense {count, bands},
#              post: diameter, height, segments, every, on "band"|"wall"; plate: size [thick,
#              across, up], resting on the ring's top}, straps {width, angles {"gap": [deg]}}:
#              flat links between ring gap and gap + 1, double {gap}: each ring a pair), full lod only
#   extension: optional nozzle extension below the nozzle {exit_diameter, length, wall}: a cone
#              from the nozzle's exit down to its own; the engine's z = 0 is then its exit
#   manifold:  optional torus round the nozzle {diameter (centreline) or inner_diameter (the
#              circle its inside edge hugs), tube_diameter (at the
#              inlet), end_diameter (at the far end, for a tapering one), inlet_deg, and z (its
#              centre plane) or sits_on (the plane its underside rests on, so a tapering one tilts),
#              joints {count, width, stands_out}: raised expansion joints round the tube}
#   parts:     [{"kind": "pump" | "pipe" | "box" | "actuator" | "lathe", "name": ..., ...}, ...]
#              in the engine's frame: pump {diameter, length, at, axis}, pipe {diameter, points},
#              box {size, at}, actuator {diameter, from, to}, lathe {profile [[r, z], ...], at,
#              axis, smooth (false for flat-ended discs)}; pipes may have flanges [fractions
#              of their length] (flange_size [stands out, half length], flange_material,
#              flange_segments: thin clamps on small lines); each may set its material; each
#              with its own source
#   powerhead: optional shape "dome" (rounded up to the gimbal), or profile [[r, dz], ...] traced
#              from a side photo, dz above the chamber's top, from the bottom up (then height and
#              diameter are not used)
#   parts kind lathe: optional segments, closed, sweep_deg, roll_deg, scale [x, y, z] (squashed
#              about `at` along the engine's axes: a flat housing); kind box: optional roll_deg
#   parts kind bolts: a ring of posts {count, diameter, length, radius, at, axis, sides, radial,
#              start_deg, skip [indices left out]}
#   parts "texture": optional {kind "mottle" (spread, blob, streak, patches) | "braid" (carriers,
#              groove), repeat [w, h] metres}: a generated texture in the part's material colour,
#              full lod only (see _texture)
#   parts "keep": true also builds the part at lod simple, "low" at simple and low (silhouette
#              parts: the big pipes and pumps); the rest are full lod only
#   materials: {"nozzle", "chamber", "powerhead", "parts"}: material names (spec or shared)
# Jet ("kind": "jet"), the intake at the top (z = length), exhaust at z = 0:
#   nacelle:   length, max_diameter, inlet_diameter, exit_diameter, wall; optional profile
#              [[r, z], ...] (fractions of max radius and length) traced from a side photo
#   fan:       diameter, hub_diameter, blades, depth (inlet to fan face), pitch_deg, chord
#   spinner:   length
#   core:      exit_diameter, plug_length (the exhaust cone behind the core), optional
#   materials: {"nacelle", "fan", "spinner", "core"}
#
# Every leaf may be a bare value or {"value": ..., "source": ...}. `lod="simple"` drops the
# parts, the fan's blades and most segments, for vehicles with a few engines; `lod="low"`
# drops more segments still, for clusters of dozens (Super Heavy's 33).
import json, math, os
import bmesh
from mathutils import Matrix, Vector
from lib import materials, parts

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Per level of detail: segments round the axis, nozzle contour steps, chamber blend steps.
LOD = {"full": (64, 24, 8), "simple": (20, 10, 4), "low": (12, 6, 2)}

def _v(x):
    """A spec leaf's value: {"value": v, ...} or v itself (lists and dicts recursively)."""
    if isinstance(x, dict):
        return _v(x["value"]) if "value" in x else {k: _v(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_v(i) for i in x]
    return x

def load(spec, engine):
    """The "engine" block of specs/<engine>.json, for a vehicle whose spec lists it in
    "engines" (that list is what marks the vehicle behind when the engine changes). Makes the
    engine spec's materials available to the build, under the vehicle's own."""
    if engine not in spec.get("engines", []):
        raise ValueError(f"{engine}: list it in the spec's \"engines\" before using it")
    with open(os.path.join(HERE, "specs", f"{engine}.json")) as f:
        es = json.load(f)
    materials.extend(es.get("materials", {}))       # the engine's own finishes, if not defined
    return es["engine"]

# --- Rocket ----------------------------------------------------------------------------

def nozzle_profile(nz, steps=24):
    """The nozzle's inner wall as [(r, z)] from the exit (z = 0) up to the throat
    (z = length)."""
    re = nz["exit_diameter"] / 2
    rt = nz["throat_diameter"] / 2 if "throat_diameter" in nz else re / math.sqrt(nz["area_ratio"])
    L = nz["length"]
    kind = nz.get("contour", "parabola")
    if kind == "traced":
        pts = [(r * re, z * L) for r, z in nz["profile"]]
        return [(re, 0.0)] + [p for p in pts if 0 < p[1] < L] + [(rt, L)]
    if kind == "cone":
        return [(re + (rt - re) * i / steps, L * i / steps) for i in range(steps + 1)]
    # Quadratic Bezier, x downstream from the throat: from (0, rt) leaving at the initial wall
    # angle, to (L, re) arriving at the exit angle; the control point is where the two
    # tangents meet.
    tn, te = math.radians(nz["initial_angle_deg"]), math.radians(nz["exit_angle_deg"])
    xq = (re - rt - L * math.tan(te)) / (math.tan(tn) - math.tan(te))
    q = (xq, rt + xq * math.tan(tn))
    out = []
    for i in range(steps + 1):
        t = 1 - i / steps                               # exit first
        x = 2 * t * (1 - t) * q[0] + t * t * L
        r = (1 - t) ** 2 * rt + 2 * t * (1 - t) * q[1] + t * t * re
        out.append((r, L - x))
    return out

def _hoops(name, h, outer, length, material, seg):
    """Stiffening rings on a shell whose outer wall is `outer` [(r, z)] (z from its exit), at half
    the shell's segments: a ring's chord sags less than it stands out."""
    objs = []
    zs_all = []
    n = h["count"]
    for i in range(n):
        f = h["from"] + (h["to"] - h["from"]) * (i / (n - 1) if n > 1 else 0.5)
        z = f * length
        r = _interp(outer, z)
        zs_all.append(z)
        # Bottom, outer and top faces; the inside face is buried in the wall.
        # With `double` {gap}: two rings `height` tall each, `gap` apart, the wall between them.
        bm = bmesh.new()
        m = max(16, seg // 2)
        dbl = h.get("double")
        offs = ((-(dbl["gap"] + h["height"]) / 2, (dbl["gap"] + h["height"]) / 2) if dbl else (0.0,))
        for dz in offs:
            zb, zt = z + dz - h["height"] / 2, z + dz + h["height"] / 2
            rb_, rt_ = _interp(outer, zb), _interp(outer, zt)
            prof = ((rb_ - 0.005, zb), (rb_ + h["stands_out"], zb), (rt_ + h["stands_out"], zt),
                    (rt_ - 0.005, zt))
            rows = [[bm.verts.new((rr * math.cos(2 * math.pi * k / m),
                                   rr * math.sin(2 * math.pi * k / m), zz)) for rr, zz in prof]
                    for k in range(m)]
            for k in range(m):
                a, b = rows[k], rows[(k + 1) % m]
                for j in range(3):
                    bm.faces.new((a[j], b[j], b[j + 1], a[j + 1]))
        objs.append(parts._object(f"{name}_{i:02d}", bm, material, Matrix()))
        st = h.get("studs")
        if st and i % st.get("every", 1) == 0:
            # Studs or brackets on ring i, at the angles listed for it in `angles` ({"i": [deg]}),
            # else `count` evenly round (dense.count on the rings in dense.bands; index from the
            # exit, -1 the last), staggered on alternate rows. shape "post": `segments`-sided
            # posts (4: square) `diameter` across flats, `height` out, standing on the band;
            # shape "plate": flat plates `size` [thick, across, up] lying on the wall with their
            # lower edge on the band's top. on "wall" (posts): on the wall just below the band.
            dense = st.get("dense", {})
            full = {b % n for b in dense.get("bands", [])}
            listed = st.get("angles", {}).get(str(i))
            if listed is not None:
                angs = [math.radians(d) for d in listed]
            else:
                cnt = dense["count"] if i in full else st["count"]
                off = math.pi / cnt * (i // st.get("every", 1) % 2)
                angs = [2 * math.pi * k / cnt + off for k in range(cnt)]
            bm = bmesh.new()
            if st.get("shape", "post") == "plate":
                t, w, u = st["size"]
                zs = z + h["height"] / 2 + u / 2
                ro = _interp(outer, zs) + t / 2
                for a in angs:
                    # Four faces: the back lies on the wall and the bottom on the band.
                    m = (Matrix.Translation((ro * math.cos(a), ro * math.sin(a), zs))
                         @ Matrix.Rotation(a, 4, "Z"))
                    v = [bm.verts.new(m @ Vector((x * t / 2, y * w / 2, q * u / 2)))
                         for x in (-1, 1) for y in (-1, 1) for q in (-1, 1)]
                    for f in ((4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3)):
                        bm.faces.new([v[k] for k in f])
            else:
                sg = st.get("segments", 8)
                rad = st["diameter"] / 2 / math.cos(math.pi / sg)
                if st.get("on", "band") == "wall":
                    zs = z - h["height"] / 2 - st["diameter"] / 2 - 0.01
                    if zs < st["diameter"]:                  # no room below: above the band
                        zs = z + h["height"] / 2 + st["diameter"] / 2 + 0.01
                    ro = _interp(outer, zs) + st["height"] / 2 - 0.003
                else:
                    zs, ro = z, r + h["stands_out"] + st["height"] / 2 - 0.003
                for a in angs:
                    m = (Matrix.Translation((ro * math.cos(a), ro * math.sin(a), zs))
                         @ Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y")
                         @ Matrix.Rotation(math.pi / sg, 4, "Z"))  # a flat face up
                    bmesh.ops.create_cone(bm, cap_ends=True, segments=sg, radius1=rad,
                                          radius2=rad, depth=st["height"], matrix=m)
            objs.append(parts._object(f"{name}_{i:02d}_studs", bm, st.get("material", material),
                                      Matrix()))
    sp = h.get("straps")
    if sp:
        # Straps: short flat links between neighbouring rings, flush with their faces, at the
        # angles listed per gap (`angles` {"i": [deg]} joins ring i and ring i + 1).
        bm = bmesh.new()
        t, w = h["stands_out"], sp["width"]
        for gi, degs in sp["angles"].items():
            g = int(gi)
            half = h["height"] / 2 + ((h["double"]["gap"] + h["height"]) / 2 if h.get("double") else 0)
            z0, z1 = zs_all[g] + half, zs_all[g + 1] - half
            r0, r1 = _interp(outer, z0), _interp(outer, z1)
            for d in degs:
                a = math.radians(d)
                c, s_, tx, ty = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
                v = []
                for (rr, zz) in ((r0, z0), (r1, z1)):
                    for side in (-1, 1):
                        for dr in (-0.005, t):
                            v.append(bm.verts.new(((rr + dr) * c + side * w / 2 * tx,
                                                   (rr + dr) * s_ + side * w / 2 * ty, zz)))
                # v index: end*4 + side*2 + (0 inner, 1 outer)
                for f in ((1, 3, 7, 5), (0, 1, 5, 4), (3, 2, 6, 7)):
                    bm.faces.new([v[k] for k in f])
        objs.append(parts._object(f"{name}_straps", bm, sp.get("material", material), Matrix()))
    return objs

def _ribs(name, rb, outer, length, material):
    """Flat strips running down a shell whose outer wall is `outer` [(r, z)]: rb {count, width,
    stands_out, from, to} (from and to: fractions of the length from the exit)."""
    z0, z1 = rb["from"] * length, rb["to"] * length
    zs = [z0 + (z1 - z0) * i / rb.get("rows", 5) for i in range(rb.get("rows", 5) + 1)]
    t, w = rb["stands_out"], rb["width"]
    bm = bmesh.new()
    for k in range(rb["count"]):
        a = 2 * math.pi * k / rb["count"]
        c, s_, tx, ty = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
        rows = []
        for z in zs:
            r = _interp(outer, z)
            rows.append([bm.verts.new(((r + dr) * c + side * w / 2 * tx,
                                       (r + dr) * s_ + side * w / 2 * ty, z))
                         for side, dr in ((-1, -0.005), (-1, t), (1, t), (1, -0.005))])
        for lo, hi in zip(rows, rows[1:]):
            for i in range(3):                          # side, face, side (the back is hidden)
                bm.faces.new((lo[i], lo[i + 1], hi[i + 1], hi[i]))
    return parts._object(name, bm, material, Matrix())

def _interp(prof, z):
    """Radius of a profile [(r, z)] at height z (profile in either z order)."""
    pts = sorted(prof, key=lambda p: p[1])
    for (r0, z0), (r1, z1) in zip(pts, pts[1:]):
        if z0 <= z <= z1:
            return r0 + (r1 - r0) * (z - z0) / ((z1 - z0) or 1)
    return pts[0][0] if z < pts[0][1] else pts[-1][0]

def _torus(name, m, seg, material):
    """A torus whose tube narrows from tube_diameter at the inlet to end_diameter all the way
    round (a turbine exhaust manifold), both ends capped."""
    R0 = m["diameter"] / 2 if "diameter" in m else None
    r0 = m["tube_diameter"] / 2
    r1 = m.get("end_diameter", m["tube_diameter"]) / 2
    a0 = math.radians(m.get("inlet_deg", 0.0))
    ring_n = max(8, seg // 3)
    bm = bmesh.new()
    rings = []
    for i in range(seg + 1):
        t = i / seg
        phi = a0 + 2 * math.pi * t * 0.995
        rr = r0 + (r1 - r0) * t
        # "inner_diameter": the tube's inside edge hugs that circle, so a tapering torus's
        # centreline moves in as it narrows; else "diameter" is the centreline.
        R = R0 if R0 is not None else m["inner_diameter"] / 2 + rr
        # "sits_on": the tube's underside rests on that plane, so a tapering torus tilts.
        z = m["sits_on"] + rr if "sits_on" in m else m["z"]
        radial = Vector((math.cos(phi), math.sin(phi), 0))
        c = radial * R + Vector((0, 0, z))
        rings.append([bm.verts.new(c + radial * rr * math.cos(th) + Vector((0, 0, rr * math.sin(th))))
                      for th in (2 * math.pi * k / ring_n for k in range(ring_n))])
    for a, b in zip(rings, rings[1:]):
        for k in range(ring_n):
            bm.faces.new((a[k], a[(k + 1) % ring_n], b[(k + 1) % ring_n], b[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs = [parts._object(name, bm, material, Matrix(), smooth=True)]
    j = m.get("joints")
    if j:
        # Expansion joints: raised rings round the tube, evenly spaced from the inlet.
        bm = bmesh.new()
        for k in range(j["count"]):
            t = (k + 0.5) / j["count"]
            phi = a0 + 2 * math.pi * t * 0.995
            rr = r0 + (r1 - r0) * t
            R = R0 if R0 is not None else m["inner_diameter"] / 2 + rr
            z = m["sits_on"] + rr if "sits_on" in m else m["z"]
            c = Vector((math.cos(phi) * R, math.sin(phi) * R, z))
            tan = Vector((-math.sin(phi), math.cos(phi), 0))
            w, o = j["width"], j["stands_out"]
            parts._lathe(bm, [(rr - 0.01, -w / 2), (rr + o, -w / 2), (rr + o, w / 2), (rr - 0.01, w / 2),
                              (rr - 0.01, -w / 2)], ring_n, parts.frame(tuple(c), tuple(tan)))
        objs.append(parts._object(f"{name}_joints", bm, material, Matrix()))
    return objs

def _hex(mat_name):
    col, metallic, rough = materials.definition(mat_name)
    return "#" + "".join(f"{int(round(255 * (c ** (1 / 2.2)))):02x}" for c in col), metallic, rough

def _bell_finish(obj, name, mat_name, finish, length):
    """Coated bell. Paint the outside, the thin cut edge and the shaded
    bore in a single atlas. Keeping one primitive matters in large clusters."""
    import numpy as np
    from lib import tiling
    outer, metallic, rough = _hex(mat_name)
    bright = tiling.srgb(_hex(finish["edge"])[0])
    coating = tiling.srgb(outer)
    # Shallow variations in the coating. Use periodic noise so the seam at
    # the back of the bell does not show. The neck is occluded by the wall.
    h, w = 256, 384
    grain = tiling._noise(h, w, 14, 24, 41) + 0.35*tiling._noise(h, w, 3, 5, 42)
    wall = coating[None, None] * (1 + finish["spread"] * grain[..., None])
    v = np.clip((np.arange(h)[:, None] + 0.5) / h, 0, 1)
    inner = (coating + (bright - coating) * finish["lining"]) * (1 - finish["falloff"] * v)
    inner = np.tile(inner[:, None], (1, w, 1))
    rim = np.tile(bright, (32, w, 1))
    image = np.concatenate((wall, rim, inner))
    tex = tiling.image(name, name + "_finish", image.astype(np.float32), "sRGB")
    me = obj.data
    me.materials[0] = materials.image(name + "_finish", tex, metallic=metallic,
                                     roughness=finish["roughness"])
    uv = me.uv_layers.new(name="UVMap")
    for f in me.polygons:
        ac = math.atan2(f.center.y, f.center.x)
        inside = f.normal.xy.dot(f.center.xy) < 0
        for li in f.loop_indices:
            p = me.vertices[me.loops[li].vertex_index].co
            a = math.atan2(p.y, p.x)
            u = ((a - ac + math.pi) % (2 * math.pi) - math.pi + ac) / (2 * math.pi)
            y = 4 + p.z / length * (h - 8)
            y += h + len(rim) if inside else 0
            uv.data[li].uv = (u, 0.5 if abs(f.normal.z) > 0.9999 else y / len(image))

def _tube_wall(obj, name, t, L, mat_name):
    """Give the nozzle the tube-wall texture: t {count (tubes round the top), split_below_throat
    (where each tube splits in two; omit for none), per_tile}. u counts tubes round the axis,
    v runs from the exit (0) to the throat (1), with the split at v = 0.5. Optional inner
    {material, per_tile, soot {material, from, to}, rays {material, from, width}}: the inside
    faces get their own texture (a coated wall, see tiling.tube_wall), no split."""
    import bpy
    from lib import tiling
    hexs, metallic, rough = _hex(mat_name)
    per = t.get("per_tile", 2)
    zs = L - t["split_below_throat"] if 0 < t.get("split_below_throat", 0) < L else None
    base, nrm = tiling.tube_wall(name, f"{name}_tube_wall", hexs, per,
                                 split=0.5 if zs is not None else 0.0, groove=t.get("groove", 0.5))
    obj.data.materials.clear()
    obj.data.materials.append(materials.image(f"{name}_tube_wall", base, nrm, metallic=metallic,
                                              roughness=rough))
    reps = t["count"] / per
    inn = t.get("inner")
    if inn:
        ih, im_, ir = _hex(inn["material"])
        so = dict(inn["soot"], hex=_hex(inn["soot"]["material"])[0]) if "soot" in inn else None
        ra = dict(inn["rays"], hex=_hex(inn["rays"]["material"])[0]) if "rays" in inn else None
        ib, inr = tiling.tube_wall(name, f"{name}_tube_wall_inner", ih, inn["per_tile"], split=0.0,
                                   soot=so, rays=ra, groove=inn.get("groove", 0.5))
        obj.data.materials.append(materials.image(f"{name}_tube_wall_inner", ib, inr, metallic=im_,
                                                  roughness=ir))
        reps_in = t["count"] / inn["per_tile"]
    me = obj.data
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        ac = math.atan2(poly.center.y, poly.center.x)
        inside = bool(inn) and (poly.normal.x * poly.center.x + poly.normal.y * poly.center.y) < 0
        poly.material_index = 1 if inside else 0
        rp = reps_in if inside else reps
        for li in poly.loop_indices:
            p = me.vertices[me.loops[li].vertex_index].co
            a = math.atan2(p.y, p.x)
            a = ac + ((a - ac + math.pi) % (2 * math.pi) - math.pi)
            if zs is None:
                vv = p.z / L
            else:
                vv = 0.5 * p.z / zs if p.z < zs else 0.5 + 0.5 * (p.z - zs) / (L - zs)
            # Keep inward-facing gradients away from the opposite edge
            # when the sampler wraps at the throat or exit.
            if inside:
                pad = inn.get("edge_margin", 0)
                vv = pad + (1 - 2 * pad) * p.z / L
            uv.data[li].uv = (a / (2 * math.pi) * rp, vv)

def _flanges(name, p, material):
    """Rings round a pipe at fractions of its length along its straight runs (bends ignored)."""
    pts = [Vector(q) for q in p["points"]]
    lens = [(b - a).length for a, b in zip(pts, pts[1:])]
    total = sum(lens)
    r = p["diameter"] / 2
    out, h = p.get("flange_size", (0.035, 0.03))      # how far it stands out, half its length
    bm = bmesh.new()
    for f in p["flanges"]:
        d = f * total
        for a, b, l in zip(pts, pts[1:], lens):
            if d <= l:
                c = a + (b - a) * (d / l)
                parts._lathe(bm, [(r - 0.01, -h), (r + out, -h), (r + out, h),
                                  (r - 0.01, h), (r - 0.01, -h)], p.get("flange_segments", 16),
                             parts.frame(tuple(c), tuple(b - a)))
                break
            d -= l
    return parts._object(name, bm, material, Matrix())

def _bolts(name, p, material):
    """A ring of `count` bolts (studs, nut heads): `sides`-sided posts `diameter` across flats and
    `length` long, on a circle of `radius` round `at` in the plane normal to `axis`, standing
    along `axis` (or pointing out from the circle with `radial`), the first at `start_deg`
    from the frame's x."""
    m0 = parts.frame(tuple(p["at"]), tuple(p.get("axis", (0, 0, 1))), 0.0)
    sg, n, R, L = p.get("sides", 6), p["count"], p["radius"], p["length"]
    rad = p["diameter"] / 2 / math.cos(math.pi / sg)
    bm = bmesh.new()
    skip = set(p.get("skip", []))                     # left out (an opening in the ring)
    for i in range(n):
        if i in skip:
            continue
        a = math.radians(p.get("start_deg", 0.0)) + 2 * math.pi * i / n
        if p.get("radial"):
            m = (Matrix.Translation(((R + L / 2) * math.cos(a), (R + L / 2) * math.sin(a), 0))
                 @ Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y"))
        else:
            m = Matrix.Translation((R * math.cos(a), R * math.sin(a), L / 2))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=sg, radius1=rad, radius2=rad,
                              depth=L, matrix=m0 @ m)
    return parts._object(name, bm, material, Matrix())

def _path_uv(obj, pts, diameter, rep):
    """UVs that follow a pipe: v = length along its points / rep[1], u = angle round it, a whole
    number of repeats of rep[0] round the pipe (a frame carried along the bends, so no twist)."""
    pts = [Vector(q) for q in pts]
    segs, cum, ref = [], 0.0, None
    for a, b in zip(pts, pts[1:]):
        d = (b - a)
        L = d.length or 1e-9
        t = d / L
        if ref is None:
            ref = t.orthogonal().normalized()
        else:
            ref = (ref - t * ref.dot(t)).normalized()
        segs.append((a, t, L, cum, ref.copy(), t.cross(ref)))
        cum += L
    n_round = max(1, round(math.pi * diameter / rep[0]))
    me, mw = obj.data, obj.matrix_world
    uv = me.uv_layers.new(name="UVMap")
    def map_(p):
        best = None
        for a, t, L, c0, r, s in segs:
            k = min(max((p - a).dot(t), 0.0), L)
            dd = (p - (a + t * k)).length
            if best is None or dd < best[0]:
                best = (dd, a, t, k, c0, r, s)
        _, a, t, k, c0, r, s = best
        w = p - (a + t * k)
        return math.atan2(w.dot(s), w.dot(r)), (c0 + k) / rep[1]
    for poly in me.polygons:
        ac, _ = map_(mw @ poly.center)
        for li in poly.loop_indices:
            ang, v = map_(mw @ me.vertices[me.loops[li].vertex_index].co)
            ang = ac + ((ang - ac + math.pi) % (2 * math.pi) - math.pi)
            uv.data[li].uv = (ang / (2 * math.pi) * n_round, v)

def _axis_uv(obj, at, axis, radius, rep):
    """UVs round a lathe or pump part's own axis: u = angle (a whole number of repeats round
    `radius`), v = height along the axis / rep[1]."""
    inv = parts.frame(tuple(at), tuple(axis)).inverted()
    n_round = max(1, round(2 * math.pi * radius / rep[0]))
    me, mw = obj.data, obj.matrix_world
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        c = inv @ (mw @ poly.center)
        ac = math.atan2(c.y, c.x)
        for li in poly.loop_indices:
            q = inv @ (mw @ me.vertices[me.loops[li].vertex_index].co)
            a = math.atan2(q.y, q.x) if math.hypot(q.x, q.y) > 1e-6 else ac
            a = ac + ((a - ac + math.pi) % (2 * math.pi) - math.pi)
            uv.data[li].uv = (a / (2 * math.pi) * n_round, q.z / rep[1])

def _box_uv(obj, rep):
    """UVs projected along each face's main axis, rep metres per repeat."""
    me, mw = obj.data, obj.matrix_world
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = poly.normal
        k = max(range(3), key=lambda i: abs(n[i]))
        i, j = [x for x in range(3) if x != k]
        for li in poly.loop_indices:
            p = mw @ me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (p[i] / rep[0], p[j] / rep[1])

_TEX = {}
def _texture(obj, p, name, mat_name):
    """A part's "texture": {kind "mottle" | "braid", repeat [w, h] metres, ...} (see
    tiling.mottle and tiling.braid), on its own UVs: along a pipe, round a lathe's or pump's
    axis, or projected on a box. Parts with the same texture and material share the images."""
    from lib import tiling
    t = p["texture"]
    hexs, metallic, rough = _hex(mat_name)
    key = json.dumps([mat_name, t], sort_keys=True)
    if key not in _TEX:
        tag = f"{name}_{t['kind']}_{len(_TEX)}"
        if t["kind"] == "braid":
            base, nrm = tiling.braid(name, tag, hexs, carriers=t.get("carriers", 6),
                                     groove=t.get("groove", 0.45))
        else:
            base = tiling.mottle(name, tag, hexs, spread=t.get("spread", 0.12),
                                 blob=t.get("blob", (0.25, 0.25)), streak=t.get("streak"),
                                 patches=t.get("patches"), repeat=t["repeat"], seed=len(_TEX) + 1)
            nrm = None
        _TEX[key] = materials.image(tag, base, nrm, metallic=metallic, roughness=rough)
    obj.data.materials.clear()
    obj.data.materials.append(_TEX[key])
    rep = t["repeat"]
    if p["kind"] == "pipe":
        _path_uv(obj, p["points"], p["diameter"], rep)
    elif p["kind"] in ("lathe", "pump"):
        r = p.get("diameter", 0) / 2 or max(q[0] for q in p["profile"])
        _axis_uv(obj, p["at"], p.get("axis", (0, 0, 1)), r, rep)
    else:
        _box_uv(obj, rep)

def _rocket(name, e, lod, *, installed=False, shielded=False):
    nz, ch, ph = e["nozzle"], e["chamber"], e["powerhead"]
    mats = e.get("materials", {})
    seg, steps, n = LOD[lod]
    wall = nz.get("wall", 0.01)
    # Viewed from the aft end the exit reads first. Spend the installed
    # engine budget on its circumference instead of the hidden machinery.
    bell_seg = seg
    if installed:
        bell_seg, steps = (20, 5) if lod == "low" else (32, 8)
    inner = nozzle_profile(nz, steps)
    L = nz["length"]
    rt = inner[-1][0]
    # Nozzle: a hollow shell, open at both ends (the chamber closes the top).
    outer = [(r + wall, z) for r, z in inner]
    op = nz.get("outer_profile") if lod != "low" else None   # bands too small for a cluster
    if op:
        # The outside of the bell where it is wider than the wall (bands, manifolds, cover):
        # [(r, z)] with z above the nozzle's exit; between its points the larger radius wins.
        z0, z1 = min(z for _, z in op), max(z for _, z in op)
        zs_ = sorted({z for _, z in outer} | {z for _, z in op if z <= L})
        outer = [(max(_interp(outer, z), _interp(op, z)) if z0 <= z <= z1 else _interp(outer, z), z)
                 for z in zs_]
    ring = outer + [(r, z) for r, z in reversed(inner)]
    objs = [parts.lathe(f"{name}_nozzle", ring, closed=True, segments=bell_seg,
                        material=mats.get("nozzle", "dark_metal"))]
    if installed or "finish" in nz or "inner" in nz.get("tubes", {}):
        # Keep the narrow radial end faces out of the smooth wall normals.
        # Otherwise the lip rolls the last strip of the wall through 45°.
        for face in objs[0].data.polygons:
            if abs(face.normal.z) > 0.9999:
                face.use_smooth = False
    if (lod == "full" or installed) and "tubes" in nz:
        _tube_wall(objs[0], name, nz["tubes"], L, mats.get("nozzle", "dark_metal"))
    elif (lod == "full" or installed) and "finish" in nz:
        _bell_finish(objs[0], name, mats["nozzle"], nz["finish"], L)
    # Chamber: from the throat, a cosine blend out to the chamber's radius over the convergent
    # length, the cylinder, then the injector dome into the powerhead.
    rc = ch["diameter"] / 2
    zc = L + ch["convergent_length"]
    if ch.get("outside") == "cylinder":                # the convergent section hidden in a sleeve
        prof = [(rc, L - wall), (rc, zc)]
    else:
        prof = [(rt + wall, L - wall)]
        prof += [(rt + wall + (rc - rt - wall) * (1 - math.cos(math.pi * i / n)) / 2,
                  L + ch["convergent_length"] * i / n) for i in range(1, n + 1)]
    top = zc + ch["length"]
    if ch.get("hollow") and lod == "full" and ch.get("outside") != "cylinder":
        # Open at the throat, so the chamber is seen from the exit: a shell `wall` thick up to
        # the injector face, its inside in the "chamber_inside" material.
        out = prof + [(rc, top), (0, top)]
        inn = [(0, top - wall), (rc - wall, top - wall)] + [(r - wall, z) for r, z in reversed(prof)]
        objs.append(parts.lathe(f"{name}_chamber", out + inn, closed=True, segments=seg, smooth=False,
                                material=[mats.get("chamber", "dark_metal"),
                                          mats.get("chamber_inside", mats.get("chamber", "dark_metal"))]))
        me = objs[-1].data
        for poly in me.polygons:
            c = poly.center
            r = math.hypot(c.x, c.y)
            poly.material_index = 1 if (c.z < top - wall / 2 and r < _interp(prof, c.z) - wall / 2) else 0
    else:
        prof += [(rc, top), (0, top)]
        objs.append(parts.lathe(f"{name}_chamber", [(0, L - wall)] + prof, segments=seg,
                                material=mats.get("chamber", "dark_metal")))
    if shielded:
        # Nothing above this shoulder shows through the closed plate.
        return objs
    rp, hp = ph.get("diameter", 0) / 2, ph.get("height", 0)
    if "profile" in ph:                                # traced: [[r, dz]] above the chamber's top
        pp = ph["profile"]
        if lod == "low":                               # every other step, ends kept
            pp = pp[:-1:2] + [pp[-1]]
        prof_ph = [(0, top - 0.01)] + [(r, top + dz) for r, dz in pp]
        hp = ph["profile"][-1][1]
        prof_ph += [(0, top + hp)]
    elif ph.get("shape") == "dome":                    # a rounded dome up to the gimbal
        rg = e.get("gimbal", {}).get("diameter", rp) / 2
        prof_ph = [(0, top - 0.01), (rp, top - 0.01)]
        prof_ph += [(max(rp * math.cos(math.radians(t)), rg), top + hp * math.sin(math.radians(t)))
                    for t in range(10, 91, 10)]
        prof_ph += [(0, top + hp)]
    else:
        prof_ph = [(0, top - 0.01), (rp * 0.8, top - 0.01), (rp, top + hp * 0.25),
                   (rp, top + hp * 0.8), (rp * 0.6, top + hp), (0, top + hp)]
    objs.append(parts.lathe(f"{name}_powerhead", prof_ph,
                            segments=seg, material=mats.get("powerhead", "dark_metal")))
    if "gimbal" in e:
        g = e["gimbal"]
        objs.append(parts.cylinder(f"{name}_gimbal", g["diameter"] / 2, g["height"] + 0.01,
                                   location=(0, 0, top + hp - 0.01), segments=seg // 2,
                                   material=mats.get("parts", "dark_metal")))
    if lod == "full" and "ribs" in nz:
        objs.append(_ribs(f"{name}_nozzle_ribs", nz["ribs"], outer, L, nz["ribs"].get(
            "material", mats.get("hoops", mats.get("nozzle", "dark_metal")))))
    if (lod == "full" or installed) and "hoops" in nz:
        # One group of rings, or a list of groups (layers with their own spacing and fittings).
        groups = nz["hoops"] if isinstance(nz["hoops"], list) else [nz["hoops"]]
        for gi, g in enumerate(groups):
            tag = f"{name}_nozzle_hoop" + (f"{gi}" if len(groups) > 1 else "")
            objs += _hoops(tag, g, outer, L, g.get("material", mats.get("hoops", mats.get(
                "nozzle", "dark_metal"))), 2 * bell_seg if installed else seg)
    # Nozzle extension: everything so far stands on it, so z = 0 becomes its exit.
    ext = e.get("extension")
    if ext:
        ze = ext["length"]
        for o in objs:
            o.matrix_world = Matrix.Translation((0, 0, ze)) @ o.matrix_world
        r_top, r_lip, w = inner[0][0], ext["exit_diameter"] / 2, ext.get("wall", wall)
        e_in = [(r_lip + (r_top - r_lip) * i / steps, ze * i / steps) for i in range(steps + 1)]
        e_out = [(r + w, z) for r, z in e_in]
        em = mats.get("extension", mats.get("nozzle", "dark_metal"))
        objs.append(parts.lathe(f"{name}_extension", e_out + list(reversed(e_in)), closed=True,
                                segments=seg, material=em))
        if lod == "full" and "hoops" in ext:
            objs += _hoops(f"{name}_extension_hoop", ext["hoops"], e_out, ze, em, seg)
    if "manifold" in e:
        objs += (_torus(f"{name}_manifold", e["manifold"], seg,
                           mats.get("manifold", mats.get("nozzle", "dark_metal"))))
    pm = mats.get("parts", "dark_metal")
    # Full detail builds every part; simple and low only the parts marked "keep" (the ones that
    # shape the silhouette), with fewer segments round them.
    few = {"full": None, "simple": 12, "low": 6}[lod]
    for p in e.get("parts", []):
        if lod != "full" and not p.get("keep") or lod == "low" and p.get("keep") != "low":
            continue
        if few:
            sides = few
            if installed and p["kind"] == "lathe" and p.get("closed") and p["at"][:2] == [0, 0]:
                # A coarse hoop can cut through a thin nozzle between its
                # vertices. Trade vertical facets for twice as many around it.
                if len(p["profile"]) >= 12 and len(p["profile"]) % 2 == 0:
                    p = dict(p, profile=p["profile"][::2])
                    sides *= 2
            p = dict(p, segments=min(p.get("segments", 24), sides))
            p.pop("flanges", None)
            if lod == "low":
                p["bend_radius"] = 0.0                 # straight runs, no bends
        k, pn = p["kind"], f"{name}_{p['name']}"
        n0 = len(objs)
        if k == "pump":
            r, l = p["diameter"] / 2, p["length"]
            cap = min(r * 0.6, l / 3)
            objs.append(parts.lathe(pn, [(0, 0), (r * 0.7, 0), (r, cap), (r, l - cap),
                                         (r * 0.7, l), (0, l)],
                                    location=p["at"], direction=p.get("axis", (0, 0, 1)),
                                    segments=p.get("segments", 24), material=p.get("material", pm)))
        elif k == "bolts":
            objs.append(_bolts(pn, p, p.get("material", pm)))
        elif k == "pipe":
            objs.append(parts.tube(pn, p["points"], p["diameter"] / 2, segments=p.get("segments", 12),
                                   bend_radius=p.get("bend_radius", p["diameter"]), material=p.get("material", pm),
                                   bend_steps=6 if lod == "full" else 2))
            if p.get("flanges"):
                objs.append(_flanges(f"{pn}_flanges", p, p.get("flange_material", p.get("material", pm))))
        elif k == "box":
            objs.append(parts.box(pn, p["size"], location=p["at"], roll_deg=p.get("roll_deg", 0.0),
                                  material=p.get("material", pm)))
        elif k == "actuator":
            objs.append(parts.strut(pn, p["from"], p["to"], radius=p["diameter"] / 2,
                                    segments=10, material=p.get("material", pm)))
        elif k == "lathe":
            objs.append(parts.lathe(pn, [tuple(q) for q in p["profile"]], location=p["at"],
                                    direction=p.get("axis", (0, 0, 1)),
                                    segments=p.get("segments", 24), closed=p.get("closed", False),
                                    sweep_deg=p.get("sweep_deg", 360.0),
                                    roll_deg=p.get("roll_deg", 0.0),
                                    smooth=p.get("smooth", True), material=p.get("material", pm)))
            if p.get("scale"):                        # squash it along the engine's axes, about `at`
                o = objs[-1]
                o.data.transform(o.matrix_world)
                o.matrix_world = Matrix()
                at = Vector(p["at"])
                o.data.transform(Matrix.Translation(at) @ Matrix.Diagonal(Vector(p["scale"])).to_4x4()
                                 @ Matrix.Translation(-at))
                o.data.update()
        else:
            raise ValueError(f"{pn}: unknown engine part kind {k!r}")
        if lod == "full" and p.get("texture"):
            _texture(objs[n0], p, name, p.get("material", pm))
    return objs

# --- Jet -------------------------------------------------------------------------------

def _blade(name, r0, r1, z, chord, pitch, angle, thickness, material):
    """A flat fan blade from radius r0 to r1 at height z, its chord set `pitch` off the
    plane of rotation, turned `angle` about the axis."""
    bm = bmesh.new()
    vs = []
    for r in (r0, r1):
        for c in (-chord / 2, chord / 2):
            for t in (-thickness / 2, thickness / 2):
                # tangential (y) and axial (z) parts of the chord, plus thickness across it
                y = c * math.cos(pitch) - t * math.sin(pitch)
                dz = c * math.sin(pitch) + t * math.cos(pitch)
                vs.append(bm.verts.new((r, y, z + dz)))
    idx = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    for f in idx:
        bm.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return parts._object(name, bm, material, Matrix.Rotation(angle, 4, "Z"))

def _jet(name, e, lod):
    nc, fan = e["nacelle"], e["fan"]
    mats = e.get("materials", {})
    seg = LOD[lod][0]
    L, R = nc["length"], nc["max_diameter"] / 2
    ri, rx = nc["inlet_diameter"] / 2, nc["exit_diameter"] / 2
    wall = nc.get("wall", 0.03)
    if "profile" in nc:
        outer = [(r * R, z * L) for r, z in nc["profile"]]
    else:
        # Rounded lip at the inlet, widest a quarter of the way back, tapering to the exhaust.
        outer = [(rx, 0.0)] + [(rx + (R - rx) * math.sin(math.pi / 2 * i / 6), L * 0.75 * i / 6)
                               for i in range(1, 7)]
        outer += [(R - (R - ri - wall) * (1 - math.cos(math.pi / 2 * i / 4)), L * 0.75 + L * 0.25 * i / 4)
                  for i in range(1, 5)]
    inner = [(max(r - wall, 0.01), z) for r, z in reversed(outer)]
    objs = [parts.lathe(f"{name}_nacelle", outer + inner, closed=True, segments=seg,
                        material=mats.get("nacelle", "white_paint"))]
    zf = L - fan["depth"]
    rh = fan["hub_diameter"] / 2
    sp = e.get("spinner", {"length": rh})
    objs.append(parts.lathe(f"{name}_spinner",
                            [(0, zf - 0.05), (rh, zf - 0.05), (rh, zf)] +
                            [(rh * math.cos(math.pi / 2 * i / 6), zf + sp["length"] * math.sin(math.pi / 2 * i / 6))
                             for i in range(1, 7)],
                            segments=seg // 2, material=mats.get("spinner", "dark_metal")))
    fm = mats.get("fan", "dark_metal")
    if lod == "full":
        for i in range(fan["blades"]):
            objs.append(_blade(f"{name}_fan_blade_{i:02d}", rh * 0.95, fan["diameter"] / 2 - 0.01,
                               zf - fan["chord"] / 2, fan["chord"], math.radians(fan["pitch_deg"]),
                               2 * math.pi * i / fan["blades"], 0.01, fm))
    else:
        objs.append(parts.cylinder(f"{name}_fan", fan["diameter"] / 2 - 0.01, 0.02,
                                   location=(0, 0, zf - 0.02), segments=seg, material=fm))
    # Core: a disc closing the fan duct behind the fan, and the exhaust cone behind the core.
    core = e.get("core")
    if core:
        rcx = core["exit_diameter"] / 2
        objs.append(parts.lathe(f"{name}_core",
                                [(0, -core["plug_length"]), (rcx * 0.3, -core["plug_length"] * 0.9),
                                 (rcx, 0.0), (rcx, zf - fan["chord"] - 0.02), (rh, zf - fan["chord"] - 0.02),
                                 (0, zf - fan["chord"] - 0.02)],
                                segments=seg // 2, material=mats.get("core", "dark_metal")))
    return objs

# --- Building and placing --------------------------------------------------------------

def build(e, name, lod="full"):
    """Build the engine `e` (an "engine" block) at the origin in its own frame. Returns its
    objects."""
    e = _v(e)
    if lod not in LOD:
        raise ValueError(f"lod must be one of {sorted(LOD)}, not {lod!r}")
    _TEX.clear()                                       # texture materials are per build
    if e["kind"] == "rocket":
        return _rocket(name, e, lod)
    if e["kind"] == "jet":
        return _jet(name, e, lod)
    raise ValueError(f"unknown engine kind {e['kind']!r}")

def place(e, name, location=(0, 0, 0), direction=(0, 0, 1), roll_deg=0.0, lod="simple", omit=()):
    """Build the engine `e` and move it so its exit centre is at `location` and its thrust axis
    (exit to top) points along `direction`. For a vehicle's engines, `direction` is usually
    up the vehicle: (0, 0, 1) for a rocket standing on its engines. `omit`: names of the
    engine's parts to leave out in this vehicle (mount fittings its airframe replaces)."""
    m = parts.frame(location, direction, roll_deg)
    if omit:
        e = dict(e, parts=[p for p in e.get("parts", []) if _v(p.get("name")) not in omit])
    objs = build(e, name, lod)
    for o in objs:
        o.matrix_world = m @ o.matrix_world
    return objs


def cluster(engine, lod="simple", *, shielded=False):
    """Return a placer for one family of identical installed rocket engines.

    Build once in local coordinates and link mesh data in each copy. Each
    installation keeps its own object names, pose and selection metadata.
    Use within one parts.assembly block. A shielded cluster ends at the
    chamber shoulder, for a closed heat shield at precisely that height.
    """
    proto = []

    def install(name, location, roll_deg):
        transform = parts.frame(location, (0, 0, 1), roll_deg)
        if not proto:
            objs = _rocket(name, _v(engine), lod, installed=True, shielded=shielded)
            proto.extend((o, o.name[len(name):], o.matrix_world.copy()) for o in objs)
        else:
            objs = []
            for src, suffix, _ in proto:
                obj = src.copy()
                obj.name = name + suffix
                parts.collection().objects.link(obj)
                objs.append(obj)
        for obj, (_, _, local) in zip(objs, proto):
            obj.matrix_world = transform @ local
        return objs

    return install
