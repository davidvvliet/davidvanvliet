"""Super Heavy B19, dry and unstacked. Dimensions and photo estimates in superheavy.json.

+Z up, the lowest three nozzle exits at Z=0. The rudder fin faces +X and
the tower and raceway face -X. No baked lighting or photographic textures.
"""
import math
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from lib import engines, materials, parts, tiling

TAU = math.tau
STEEL = "stainless_steel"
BRIGHT = "machined"
DARK = "skirt"


def _at(a, r=1, z=0):
    a = math.radians(a)
    return Vector((r * math.cos(a), r * math.sin(a), z))


def _frame(a, r, z):
    return parts.frame(_at(a, r, z), roll_deg=a)


def _copy(obj, name, pose):
    other = obj.copy()
    parts.collection().objects.link(other)
    other.name = name
    other.matrix_world = pose
    return other


def _sharp_caps(obj):
    for f in obj.data.polygons:
        if abs(f.normal.z) > .999:
            f.use_smooth = False
    return obj


def _grid(w, h):
    return np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h)


def _texture(name, rgb, metallic, roughness, height=None, size=None):
    base = tiling.image("superheavy", name, np.clip(rgb, 0, 1).astype('f'), "sRGB")
    normals = (tiling.relief("superheavy", name + "_relief", height, *size)
               if height is not None else None)
    return materials.image(name, base, normals, metallic=metallic, roughness=roughness)


def _gap(x):
    """Distance to nearest line of a periodic comb, in cycles."""
    return np.abs(x - np.round(x))


def _line(distance, width):
    return np.exp(-np.square(distance / width))


def _skin(r, z0, top, roll, weld, mat):
    # Four courses in one seamless tile. A shallow trough on both sides
    # of each bead catches a moving reflection as the stage rotates.
    u, v = _grid(512, 768)
    width, height = TAU * r / weld["repeat"], roll * weld["rings"]
    x, y = u * width, v * height
    course = np.floor(y / roll).astype(int)
    d = roll * _gap(y / roll)
    bead = _line(d, weld["line"] * .48)
    toe = _line(d - weld["line"], .009)
    # Offset alternating seams. The paired weaving pass and the spot
    # welds down the stringers are especially clear on the B19 lift.
    zig = .04 * np.sin(TAU * v * 112)
    seam_x = _gap(u + .13 + .46 * (course % 2)) * width
    seam = _line(seam_x - .081 - zig, .014)
    dots = _line(_gap(32*u + .23), .077) * _line(_gap(88*v), .145)
    spots = dots * (.75 + .25 * np.cos(TAU * 16 * u))
    wave = np.sin(TAU * (3*u + 2*v)) + .5 * np.cos(TAU * (8*u - 3*v))
    # Fixed periodic spatial frequencies keep the normals continuous.
    brush = np.sin(TAU * 63*u + wave) + .52*np.sin(TAU * 127*u - wave)
    crease = np.sin(TAU * (17*u + v) + 1.2 * wave)
    ripple = np.cos(TAU * (8*v - 2*u) + .63 * crease)
    tone = np.array([.02, -.016, .008, -.01])[course]
    shade = (1 + tone + .016 * wave + .014 * brush + .013 * crease
             - .29 * bead - .07 * toe - .44 * spots - .53 * seam)
    temp = (.73 * seam + .39 * spots + .25 * bead + .025 * ripple + tone)
    rgb = tiling.srgb(mat["hex"]) * shade[..., None] + temp[..., None] * [.122, .01, -.137]
    h = (weld["bead"] * (bead - .55*toe) - .0012*(spots + seam)
         + weld["ripple"] * (.45*wave + .2*crease + .4*ripple + .045*brush))
    finish = _texture("rolled_304", rgb, mat["metallic"], mat["roughness"], h, (width, height))
    # The dome and thrust plate close the two ends.
    shell = parts.cylinder("booster_tank", r, top - z0, location=(0, 0, z0), segments=80,
                           caps=False, material=finish)
    tiling.cyl_uv(shell, width, height, r)
    for loop in shell.data.uv_layers.active.data:
        loop.uv.y -= top / height


def _dome(r, top, h, fittings):
    # Angular UV follows the curve from the base weld to the boss.
    # Fluted edge of the protective skin from the B19 transport view.
    u, v = _grid(256, 512)
    edge = .37 + .094*np.cos(TAU*3*u + .5*np.sin(TAU*3*u))
    panel = _line(v-edge, .003)
    line = _line(_gap(3*u), .012)
    stitch = _line(_gap(3*u + .013*np.cos(TAU*47*v)), .012)
    dots = _line(_gap(16*u), .135) * _line(_gap(44*v), .15)
    zone = (v > edge) | (v < .14)
    rivets = dots * zone
    shade = (1 - .31*panel - .11*line - .3*stitch - .4*rivets
             - .12*_line(v-.153, .002) + .04*zone + .03*np.cos(TAU*3*u))
    finish = _texture("thermal_cap", shade[..., None] * [.81, .814, .82], .73, .4,
                      -.0017*(rivets+panel+line) + .0022*np.cos(TAU*6*u), (TAU*r/6, 5))
    profile = [(r*math.cos(i*math.pi/20), h*math.sin(i*math.pi/20)) for i in range(11)]
    o = parts.lathe("booster_dome", profile, location=(0, 0, top), segments=80, material=finish)
    tiling.cyl_uv(o, TAU*r/6, h, r)
    for loop in o.data.uv_layers.active.data:
        loop.uv.y = math.asin(min(1, max(0, loop.uv.y - top/h))) * 2/math.pi
    boss = [(.4, 0), (.38, .085), (.19, .085), (.16, .15), (0, .15)]
    _sharp_caps(parts.lathe("hotstage_boss", boss, location=(0, 0, top+h-.03),
                            segments=20, material=BRIGHT))
    pipe = fittings["pipe"]
    a, off = pipe["angle_deg"], pipe["stands_off"]
    pts = [_at(a, 0, top+h+.07), _at(a, 0, top+h+pipe["rise"])]
    for deg in (73, 54, 35, 18, 4):
        t = math.radians(deg)
        pts.append(_at(a, (r + off)*math.cos(t) - .2, top + (h + off)*math.sin(t)))
    parts.tube("hotstage_pipe", pts, pipe["diameter"]/2, 8, .24, material=BRIGHT, bend_steps=2)
    boxes, rods = bmesh.new(), bmesh.new()
    z = fittings["above_tank_top"]
    inside = r * math.sqrt(1 - (z/h)**2) - .02
    for a in fittings["angles_deg"]:
        d, w, b = fittings["box"]
        parts._box(boxes, (d, w, b), _frame(a, fittings["box_r"], top+z))
        parts._box(boxes, (.18, .48, .26), _frame(a, r-.14, top+z+.43))
        parts._box(rods, (.17, .14, 1.42), _frame(a, r-.24, top+z+.78))
        parts._box(boxes, (.26, .27, .18), _frame(a, r-.176, top+z+1.54))
        parts._cyl(rods, fittings["rod_diameter"]/2, fittings["box_r"]-inside,
                   8, parts.frame(_at(a, inside, top+z), _at(a)))
    parts._object("hotstage_actuators", boxes, DARK, Matrix())
    parts._object("hotstage_rods", rods, BRIGHT, Matrix())


def _crown(r, top, height, crown, truss):
    n = truss["v_pairs"]
    t, depth = crown["ring_height"], crown["ring_thickness"]
    # Machining lines and paired triangular bolt patterns on the outer lip.
    u, v = _grid(384, 80)
    metal = .89 + .048 * np.cos(16*TAU*v) - .26 * _line(_gap(v), .039)
    dots = 0
    for j in range(4):
        for k in range(j+1):
            dots += _line((u-.5) - (k-j/2)*.027, .009) * _line(v-.8+.19*j, .06)
    texture = _texture("hotstage_fasteners", (metal - .79*dots)[..., None] * [.91, .94, .96],
                       .8, .29, .002*dots, (TAU*r/n, t))
    ring = _sharp_caps(parts.lathe("hotstage_ring", [(r-depth, 0), (r, 0), (r, t), (r-depth, t)],
                                  location=(0, 0, height-t), segments=80, closed=True, material=texture))
    tiling.cyl_uv(ring, TAU*r/n, t, r)
    for loop in ring.data.uv_layers.active.data:
        loop.uv.x += .5
        loop.uv.y -= (height-t)/t
    # One V and its upper gussetry. Instance only the mesh data so it
    # remains exactly concentric with the bearing and the mating ring.
    sr, tip = truss["strut_diameter"]/2, crown["strut_end_diameter"]/2
    bm = bmesh.new()
    for sign in (-1, 1):
        base = _at(sign*.62, r-.046, top-.01)
        end = _at(sign*(180/n - 1.32), r-.063, height-t+.016)
        axis = end - base
        profile = [(tip, 0), (sr, crown["taper_bottom"]),
                   (sr, axis.length-crown["taper_top"]), (tip, axis.length)]
        parts._lathe(bm, profile, 8, parts.frame(base, axis))
    strut = parts._object("hotstage_v00", bm, STEEL, Matrix(), smooth=True)
    collars = bmesh.new()
    for sign in (-1, 1):
        base = _at(sign*.62, r-.046, top-.01)
        axis = _at(sign*(180/n - 1.32), r-.063, height-t+.016) - base
        for z in (crown["taper_bottom"], axis.length - crown["taper_top"]):
            parts._cyl(collars, sr+.014, .036, 6, parts.frame(base+axis.normalized()*(z-.018), axis), cap=False)
    collar = parts._object("hotstage_cuffs00", collars, BRIGHT, Matrix(), smooth=True)
    brackets, feet, gold, web = (bmesh.new() for _ in range(4))
    br = crown["bracket"]
    for i in range(n):
        a = i*360/n
        if i:
            _copy(strut, f"hotstage_v{i:02d}", _frame(a, 0, 0))
            _copy(collar, f"hotstage_cuffs{i:02d}", _frame(a, 0, 0))
        # Polished V-shaped webs on the inside face of the seating ring.
        for k in range(5):
            b = a + (k+.5)*360/(5*n)
            for s in (-1, 1):
                p = _at(b, r-depth, height-t)
                q = _at(b+s*180/(5*n), r-depth, height)
                _face(web, (p, q, q-_at(b, .12), p-_at(b, .12)))
        d, w, h, p = (br[key] for key in ("depth", "width", "height", "prong"))
        root = _frame(a, r+d/2-.067, top-h/2+.03)
        if round(a) in crown["steel_brackets_deg"]:
            parts._box(feet, (d, w, h-br["base"]), root @ Matrix.Translation((0, 0, br["base"]/2)))
            parts._box(gold, (d, w, br["base"]), root @ Matrix.Translation((0, 0, (br["base"]-h)/2)))
        else:
            for sign in (-1, 1):
                parts._box(brackets, (d, p, h), root @ Matrix.Translation((0, sign*(w-p)/2, 0)))
            parts._box(brackets, (d, w, .23), root @ Matrix.Translation((0, 0, h/2-.115)))
    parts._object("hotstage_forks", brackets, DARK, Matrix())
    parts._object("hotstage_lugs", feet, BRIGHT, Matrix())
    parts._object("hotstage_soles", gold, "bracket_gold", Matrix())
    parts._object("hotstage_webs", web, BRIGHT, Matrix())


def _face(bm, vertices):
    return bm.faces.new([bm.verts.new(p) for p in vertices])


def _fin_blades(fin, rudder):
    """A diamond pitch is one unit. Clip x +/- y = k to the octagonal plan.
    Each half-step on a diagonal is a crossing, hence a tooth. The upper
    edges are straight. The lower edges face the flow on descent.
    """
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    dx = (fin["stands_out"]-fin["root"])/9
    dy = fin["width"]/8
    t, notch = fin["thickness"]/2, fin["notch"]
    skew = fin["cant"] if rudder else 0
    basis = Vector((fin["root"], 0, 0))

    def blade(start, end, cells, rim=False):
        x, y = start
        a, b = end
        root = basis + Vector((x*dx, y*dy, 0))
        step = Vector(((a-x)*dx, (b-y)*dy, 0))/cells
        # Flat double-sided webs, with a narrow turned lip to catch
        # the light even in plan view. The blade mouths tilt on +X.
        lip = Vector((step.y, -step.x, 0)).normalized() * fin["wall"] * (1.9 if rim else 1)
        up = Vector((0, 0, t))
        low = Vector((0, 0 if rim else skew, -t))
        p, q = root+up, root+up+step*cells
        _face(bm, (p-lip/2, p+lip/2, q+lip/2, q-lip/2)).material_index = 1
        # An n-gon per web keeps the upper edge unbroken.
        path = [root+low]
        for i in range(cells):
            for f in ((.25, .5, .75) if rim else (.33, .67)):
                path.append(root + low + step*(i+f) + up*(notch/t*math.sin(math.pi*f)))
            path.append(root + low + step*(i+1))
        # The clipped corners run along whole-cell edges. A half-cell
        # intersection ends in the valley, halfway up the frame tooth.
        for index, x_end in ((0, x), (-1, a)):
            if x_end % 1:
                path[index].z += notch
        # The polished leading-edge UVs follow the actual curves.
        face = _face(bm, [*path, q, p])
        for loop in face.loops:
            co = loop.vert.co - root
            if not rim:
                co.y -= skew * (t-co.z)/(2*t)
            u = co.dot(step)/step.length_squared
            loop[uv].uv = (u, (co.z+t)/(4*t) + (.5 if rim else 0))

    corners = [(0,-1), (3,-4), (6,-4), (9,-1), (9,1), (6,4), (3,4), (0,1)]
    for p, q in zip(corners, corners[1:]+corners[:1]):
        blade(p, q, max(abs(q[1]-p[1]), abs(q[0]-p[0])), True)
    for sign in (-1, 1):
        for k in range(10):
            a = max(0, k-4, (k-1)/2)
            b = min(9, k+4, (k+10)/2)
            blade((a, sign*(a-k)), (b, sign*(b-k)), int(2*(b-a)))
    blade((3,-4), (3,4), 8)
    # The solid root delta carries the trunnion loads to the cross plate.
    for z in (-t+.018, t+.002):
        plate = _face(bm, [(fin["root"], -dy, z), (fin["root"]+3*dx, 0, z), (fin["root"], dy, z)])
        for loop in plate.loops:
            loop[uv].uv = (.5, .34)
    return bm


def _blade_finish(fin, material):
    u, v = _grid(128, 128)
    atlas = []
    for knots in ([0, .33, .67, 1], [0, .25, .5, .75, 1]):
        edge = np.interp(u, knots, np.sin(np.array(knots)*math.pi)) * fin["notch"]
        d = v*fin["thickness"]-edge
        tone = 1 + 1.07*_line(d, .024) + .12*tiling._noise(128, 128, 4, 6, 413)
        atlas.append(tiling.srgb(material["hex"])*tone[..., None])
    return _texture("scalloped_edges", np.concatenate(atlas), material["metallic"], material["roughness"])


def _fins(r, height, fin, hub, ports, finish):
    z = height-fin["top_below_booster_top"]-fin["thickness"]/2
    rad, out, b = hub["diameter"]/2, hub["stands_out"], hub["bevel"]
    # The curved skin recedes at the edges. Sink the back of the boss
    # into it so the ring stays seated all the way round.
    bearing = [(rad, -.08), (rad, b), (rad-b, 2*b), (rad-.099, 2*b),
               (rad-.099, out-b), (rad-.14, out), (0, out)]
    toothed, slats, pins = bmesh.new(), bmesh.new(), bmesh.new()
    for i in range(hub["teeth"]):
        a = i*360/hub["teeth"]
        p, q = _at(a-1.6, rad-.06, .078), _at(a+1.6, rad-.06, .078)
        high = _at(a, rad+.094, .045)
        low = _at(a, rad+.094, -.062)
        _face(toothed, (p, low, high))
        _face(toothed, (p, high, q))
        _face(toothed, (q, high, low))
    for i in range(-7, 8):
        length = 2*math.sqrt((rad-.14)**2 - (.052*i)**2)
        parts._box(slats, (length, .021, .037), Matrix.Translation((0, i*.052, out+.008)))
    for i, (a, tag) in enumerate(((90, "port"), (270, "starboard"), (0, "rudder"))):
        root = _frame(a, r, z)
        pivot = parts.frame(_at(a, r, z), _at(a))
        name = f"grid_fin_{tag}"
        if i == 0:
            pod = _sharp_caps(parts.lathe(name+"_pod", bearing, direction=_at(a), location=_at(a, r, z),
                                          material=BRIGHT, segments=32))
            teeth = parts._object(name+"_teeth", toothed, STEEL, pivot)
            grille = parts._object(name+"_grille", slats, DARK, pivot)
        else:
            _copy(pod, name+"_pod", pivot)
            _copy(teeth, name+"_teeth", pivot)
            _copy(grille, name+"_grille", pivot)
        if i != 1:
            vanes = parts._object(name, _fin_blades(fin, a == 0), [finish, "fin_lip"], root)
        else:
            _copy(vanes, name, root)
        if a != 0:
            # Only the catcher pair has a lift shoe.
            bottom = z - fin["thickness"]/2
            parts._box(pins, (.17, .17, .28), _frame(a, r+.41, bottom-.10))
            parts._box(pins, (.15, .52, .1), _frame(a, r+.41, bottom-.22)
                       @ Matrix.Translation((0, -.18, 0)))
    parts._object("grid_lift_shoes", pins, BRIGHT, Matrix())
    pads, sockets, bolts = bmesh.new(), bmesh.new(), bmesh.new()
    for a in ports["angles_deg"]:
        pos = _at(a, r-.032, height-ports["below_top"])
        mount = parts.frame(pos, _at(a), 22.5)
        # The two small feed penetrations have closely spaced flanges.
        if a in ports["feed_angles"]:
            parts._cyl(pads, .164, .073, 8, mount)
            continue
        d = ports["port_diameter"]/2
        parts._cyl(pads, ports["plate_diameter"]/2, .06, 8, mount)
        parts._lathe(sockets, [(d+.035, .026), (d+.035, .094), (d, .094), (d, .062),
                               (0, .062)], 16, mount)
        for i in range(8):
            parts._cyl(bolts, .024, .024, 5, mount @ Matrix.Translation(_at(i*45, d+.117, .059)))
    parts._object("booster_port_plates", pads, STEEL, Matrix())
    parts._object("booster_port_recesses", sockets, DARK, Matrix())
    parts._object("booster_port_studs", bolts, BRIGHT, Matrix())


def _bell_finish():
    # Separate coating, machined exit and lining in a single atlas.
    # Full channel runs are only hints at the scale of a whole vehicle.
    u, v = _grid(384, 224)
    grain = tiling._noise(224, 384, 33, 4, 219)
    heat = _line(v-.83, .16)
    band = _line(v-.739, .024)
    ribs = _line(_gap(u*76), .18)
    shade = 1 + .19*grain - .066*ribs + .24*band + .42*_line(v-.03, .012)
    outer = shade[..., None] * [.40, .42, .456] + heat[..., None] * [.065, .029, .01]
    edge = np.tile([.88, .85, .796], (32, 384, 1))
    # Very low reflectance deep in the bore, fading out at the throat.
    bore = np.maximum(0, 1-v)**1.65 * (1+.144*grain-.2*ribs-.2*_line(v-.12, .012))
    lining = bore[..., None] * [.295, .278, .26] + .024
    return _texture("raptor_bores", np.concatenate((outer, edge, lining)), .48, .53)


def _nozzle(name, nz, finish):
    inner = engines.nozzle_profile(nz, 4)
    outer = [(r+nz["wall"], z) for r, z in inner]
    bell = parts.lathe(name, inner[::-1]+outer, segments=20, material=finish)
    _sharp_caps(bell)
    tiling.cyl_uv(bell, TAU, nz["length"], 1)
    uv = bell.data.uv_layers.active.data
    for f in bell.data.polygons:
        inside = f.normal.xy.dot(f.center.xy) < 0
        for i in f.loop_indices:
            u, v = uv[i].uv
            y = (256 if inside else 0) + 6 + 212*v
            uv[i].uv = (u, .5 if abs(f.normal.z) > .999 else y/480)
    return bell


def _powerhead_finish():
    u, v = _grid(224, 224)
    z = 1.49 + v*1.37
    # Collar bands, shadow gaps and the circle of recessed fasteners
    # under the engine mount. UV follows the hardware before placement.
    collars = sum(_line(z-y, .016) for y in (1.61, 1.72, 1.89, 1.95, 2.03, 2.22, 2.44, 2.56))
    recess = _line(_gap(16*u), .21)*_line(z-2.489, .03)
    rings = _line(_gap(16*u), .32)*_line(z-2.489, .043)
    tone = ((.8+.09*np.cos(TAU*u*6)+.52*collars+.72*rings-1.36*recess)
            * np.clip((z-1.535)*17, .12, 1))
    return _texture("raptor_collars", tone[..., None]*[.523, .544, .56], .69, .38,
                    .003*collars+.008*rings-.017*recess, (1.48,1.37))


def _hardware(name, nz, shield, exposed, finish):
    # Simplified silhouettes for installed engines, full assemblies are
    # loaded by the viewer at the same bell frame on inspection.
    bm = bmesh.new()
    z = nz["length"]
    parts._lathe(bm, [(0, z), (.15, z), (.22, z+.18), (.22, 1.91)], 10)
    if exposed:
        parts._lathe(bm, [(.19, 1.86), (.318, 1.89), (.318, 2.05), (.203, 2.09),
                          (.203, 2.53), (.304, 2.59), (.304, 2.81)], 12)
        for side in (-1, 1):
            # Paired pumps nestled into the sides of the injector body.
            parts._cyl(bm, .134, .48, 8, Matrix.Translation((.044, side*.24, 2.04)))
    else:
        b = shield["boot_bottom_r"]
        parts._lathe(bm, [(.19, 1.7), (b, 1.74), (shield["boot_top_r"], 2.03)], 12)
    chamber = _sharp_caps(parts._object(name+"_chamber", bm, finish, Matrix(), smooth=True))
    tiling.cyl_uv(chamber, TAU, 1.37, 1)
    for loop in chamber.data.uv_layers.active.data:
        loop.uv.y -= 1.49/1.37
    lines = bmesh.new()
    # Gallery ring and coolant returns. The right and left ducts enter
    # at different heights on flight hardware.
    parts._lathe(lines, [(.344, 1.128), (.402, 1.146), (.402, 1.218), (.287, 1.245)], 12)
    if exposed:
        for side, low, reach in ((1, 1.16, .45), (-1, 1.45, .581)):
            path = [(.151, side*(.315 if side == 1 else .13), low),
                    (.183, side*reach, low+.06), (.124, side*reach, 1.958),
                    (.079, side*.174, 2.141)]
            pts = parts._round_corners([Vector(p) for p in path], .108, 2)
            parts._tube(lines, pts, .052, 5)
        parts._lathe(lines, [(.186, 1.428), (.274, 1.45), (.274, 1.52), (.144, 1.54)], 8)
        parts._lathe(lines, [(.204, 2.34), (.236, 2.35), (.236, 2.412), (.2, 2.415)], 10)
        parts._lathe(lines, [(.21, 1.74), (.244, 1.747), (.244, 1.816), (.21, 1.823)], 8)
        parts._lathe(lines, [(.28, 2.61), (.318, 2.616), (.318, 2.699), (.3, 2.706)], 10)
    flow = _sharp_caps(parts._object(name+"_flow", lines, "raptor_trim", Matrix(), smooth=True))
    return chamber, flow


def _engines(spec, counts, gaps, layout, shield):
    nz = engines._v(engines.load(spec, "raptor3"))["nozzle"]
    finish, head = _bell_finish(), _powerhead_finish()
    # Centre the 144-degree gap on the tower side, opposite the rudder.
    starts = [0, gaps[0], 360 - gaps[1]]
    rings = [(layout["centre_r"], starts, 0),
             (layout["middle_r"], [18+36*i for i in range(counts["middle"])], layout["middle_raised"]),
             (layout["outer_r"], [9+18*i for i in range(counts["outer"])], layout["outer_raised"])]
    proto = {}
    i = 0
    for radius, angles, z in rings:
        exposed = radius == layout["outer_r"]
        for a in angles:
            name = f"booster_engine_{i:02d}"
            transform = _frame(a, radius, z)
            if i == 0:
                nozzle = _nozzle(name+"_nozzle", nz, finish)
                nozzle.matrix_world = transform
            else:
                _copy(nozzle, name+"_nozzle", transform)
            if exposed not in proto:
                proto[exposed] = _hardware(name, nz, shield, exposed, head)
                for ob in proto[exposed]:
                    ob.matrix_world = transform
            else:
                for obj, suffix in zip(proto[exposed], ("_chamber", "_flow")):
                    _copy(obj, name+suffix, transform)
            i += 1


def _aft(r, aft, band, plate, shield):
    # Shield slopes down to the centre three. Its seams, recessed
    # rivet heads and bevels are small enough for one repeating tile.
    u, v = _grid(128, 128)
    d = np.minimum(_gap(u), _gap(v))
    studs = _line(_gap(2*u+.5), .048)*_line(_gap(2*v+.5), .048)
    gaps = _line(d, .016)
    tone = .94 - (1-plate["seam_darken"])*gaps + .12*_line(d-.04, .02) + .32*studs
    tiles = _texture("aft_tile", tone[..., None]*[.41, .424, .449], .61, .45,
                     .003*studs - .003*gaps, (plate["tile"],)*2)
    deck = parts.lathe("booster_thrust_plate", [(0, 1.96), (1.65, 1.96), (2.02, 2.26),
                       (shield["r"], 2.26), (shield["r"]+.104, 2.62),
                       (r, aft)], segments=60, material=tiles)
    tiling.box_uv(deck, plate["tile"])
    z1 = aft+band["skirt_height"]
    z2 = z1+band["ring_height"]
    z3 = z2+band["band_height"]
    # Recessed access holes between the engines with surrounds and
    # overlapping panels below the conduit gallery.
    u, v = _grid(192, 96)
    x = np.abs(u-.5)*TAU*r/band["holes"]
    y = np.abs(v-.5)*band["skirt_height"]
    hole = np.maximum(x-band["hole"][0]/2, y-band["hole"][1]/2)
    seam = _line(_gap(u), .006)
    shade = .94 - .92*(hole < 0) + .42*_line(hole, .012) - .5*seam + .26*_line(_gap(v), .027)
    panel = _texture("aft_panels", shade[..., None]*[.33, .33, .34], .6, .38,
                     -.012*(hole < 0)-.002*seam, (TAU*r/band["holes"], band["skirt_height"]))
    panels = parts.cylinder("booster_access", r, z1-aft, location=(0, 0, aft), segments=80,
                            caps=False, material=panel)
    tiling.cyl_uv(panels, TAU*r/band["holes"], z1-aft, r)
    for loop in panels.data.uv_layers.active.data:
        loop.uv.x += .5
        loop.uv.y -= aft/(z1-aft)
    profile = [(r, z1), (r+.085, z1+.02), (r+.085, z2-.03), (r, z2), (r, z3)]
    parts.lathe("booster_umbilical", profile, segments=80, material=DARK)
    # Each housing straddles the top collar of one unshielded Raptor.
    housings = bmesh.new()
    for i in range(band["holes"]):
        phi = (i+.5)*360/band["holes"]
        parts._cyl(housings, .307, .60, 10, _frame(phi, 4.39, aft-.052))
    _sharp_caps(parts._object("booster_sockets", housings, DARK, Matrix(), smooth=True))
    # Only the exposed arc is needed, the rest is behind the wall.
    bm = bmesh.new()
    for dz, diameter in band["tubes"] + [[h, band["pipe_d"]] for h in band["pipes_at"]]:
        q = diameter/2
        parts._lathe(bm, [(r-.008, z2+dz-q), (r+q*1.68, z2+dz-.68*q),
                          (r+q*1.68, z2+dz+.68*q), (r-.008, z2+dz+q)], 60)
    parts._object("booster_manifold", bm, "raptor_trim", Matrix(), smooth=True)
    box = bmesh.new()
    for i in range(band["clamps"]):
        a = i*360/band["clamps"]
        pivot = _frame(a, r+.058, z2+band["clamps_at"])
        dw, h, d = band["clamp"]
        parts._box(box, (d, dw, h), pivot)
        parts._box(box, (.04, dw*.78, .25), pivot @ Matrix.Translation((d/2, 0, 0)))
    parts._object("booster_clamps", box, DARK, Matrix())
    return z3


def _chines(r, low, ch):
    u, v = _grid(192, 256)
    fasteners = _line(_gap(12*v), .094) * _line(_gap(u-.05), .015)
    seam = _line(_gap(v), .005)
    shade = 1-.28*seam-.31*fasteners+.04*np.cos(TAU*u)+.016*np.cos(TAU*44*u)
    # Corrugated blankets at the cut ends, visible in B19's side view.
    crease = _line(_gap(v*11), .21)
    noise = tiling._noise(256, 192, 4, 6, 723)
    boot = _texture("chine_foil", (1+.13*noise-.16*crease-.32*fasteners)[..., None]*[.87,.87,.845],
                    .65, .45, .003*noise-.009*crease, (1.83,1.83))
    finish = _texture("chine_panels", shade[..., None]*[.705, .722, .733], .85, .32,
                      -.002*(seam+fasteners), (ch["width"], 1.83))
    # Chamfered leading and trailing edges. The bottom meets the upper
    # rail of the skirt on a bias, the upper end ramps into the tank.
    w, d = ch["width"]/2, ch["stands_out"]
    outline = [(-.09,-w), (.21,-w), (d-.155,-w*.78), (d,-w*.57),
               (d,w*.57), (d-.155,w*.78), (.21,w), (-.09,w)]
    for i, (a, top) in enumerate(zip(ch["angles_deg"], ch["tops"])):
        bm = bmesh.new()
        base = [bm.verts.new((r+x, y, low+max(0, x)*.82)) for x, y in outline]
        cap = [bm.verts.new((r+x, y, top-max(0, x)*ch["top_chamfer"]/d)) for x, y in outline]
        join = [bm.verts.new((r+x, y, low+2.4)) for x,y in outline]
        for j in range(len(outline)-1):
            bm.faces.new((base[j], base[j+1], join[j+1], join[j])).material_index = 1
            bm.faces.new((join[j], join[j+1], cap[j+1], cap[j]))
        bm.faces.new(list(reversed(base))).material_index = 1
        bm.faces.new(cap)
        o = parts._object(f"booster_chine_{i}", bm, [finish, boot], _frame(a, 0, 0))
        tiling.box_uv(o, 1.83)


def _raceway(r, height, low, race, band):
    z1 = height-band["top_below_booster_top"]
    z0 = z1-band["height"]
    u, v = _grid(64, 128)
    ribs = _line(_gap(u), .107)
    shade = .85 - .42*ribs + .19*_line(_gap(v-.02), .02) - .37*_line(_gap(v), .03)
    finish = _texture("band_stringers", shade[..., None]*[.745, .758, .772], .73, .396,
                      -band["rib_depth"]*ribs, (band["rib_spacing"], band["height"]))
    mid = r+band["stands_out"]
    belt = _sharp_caps(parts.lathe("booster_intertank", [(r-.02, z0), (mid,z0), (mid,z1), (r-.02,z1)],
                                   segments=80, material=finish))
    repeats = round(TAU*r/band["rib_spacing"])
    tiling.cyl_uv(belt, TAU*r/repeats, band["height"], r)
    for loop in belt.data.uv_layers.active.data:
        loop.uv.y -= z0/band["height"]
    a = race["angle_from_x_deg"]
    hi = height-race["fairing_top_below_top"]
    foot = hi-race["fairing_length"]
    w, d = race["width"]/2, race["fairing_width"]/2
    u, v = _grid(128, 64)
    seam = _line(_gap(v), .027)
    shade = 1-.47*seam-.42*_line(_gap(u), .046)*_line(_gap(v*3), .13)
    panels = _texture("conduit_panels", shade[..., None]*[.8, .818, .829], .82, .34,
                      -.0016*seam, (.3, .245))
    profile = [(w, z1-.17), (w, foot), (d, foot+race["fairing_taper"]),
               (d, hi-race["fairing_point"]), (d*.33, hi-.12), (0, hi)]
    pos = _at(a, r+race["stands_out"]-d, 0)
    shell = parts.lathe("booster_raceway", profile, segments=20, material=panels)
    tiling.cyl_uv(shell, TAU/6, .245, 1)
    shell.matrix_world = _frame(a, pos.length, 0)
    pipes = race["pipes"]
    saddles = bmesh.new()
    for i, (delta, dia, short) in enumerate(zip(pipes["offsets_deg"], pipes["diameters"],
                                               pipes["top_below_top"])):
        p, rad = a+delta, r+pipes["stands_out"]
        end = height-short
        low_end = z1-.18
        path = [_at(p, r-.05, low_end), _at(p, rad, low_end), _at(p, rad, end), _at(p, r-.017, end)]
        parts.tube(f"booster_pipes_{i}", path, dia/2, 10, .21, material=BRIGHT, bend_steps=3)
        z = end-.8
        while z > low_end+.2:
            parts._box(saddles, (pipes["stands_out"]+.085, dia*.85, .122),
                       _frame(p, r+pipes["stands_out"]/2, z))
            parts._cyl(saddles, dia/2+.026, .102, 8, _frame(p, rad, z-.051), cap=False)
            z -= pipes["clamp_spacing"]
    parts._object("booster_pipe_clamps", saddles, DARK, Matrix())


def _service(r, low, height, fittings):
    # Tower-facing pipe fork and two mirrored service pads, visible
    # before the engines were installed. Port functions are uncertain.
    stem = 180
    parts.tube("booster_feed", [_at(stem, r+.21, low+.8), _at(stem, r+.21, height-28.5),
               _at(stem, r-.08, height-28.5)], .096, 10, .22, BRIGHT)
    flange, boots, valves = bmesh.new(), bmesh.new(), bmesh.new()
    for i in range(20):
        parts._cyl(flange, .123, .118, 6, _frame(stem, r+.21, low+1+i*1.84), cap=False)
    for s in (-1, 1):
        points = [_at(stem, r+.21, low+.81), _at(stem+s*4.4, r+.22, low+.14),
                  _at(stem+s*6, r+.19, low-.78), _at(stem+s*6, r+.06, low-.87)]
        parts.tube("booster_fork_"+str(s), points, .067, 8, .18, BRIGHT, bend_steps=2)
        a = stem+s*fittings["angle"]
        z = low + fittings["z"]
        pad = parts.frame(_at(a, r-.03, z), _at(a))
        parts._lathe(boots, [(0,0), (.48,0), (.48,.11), (.376,.158), (0,.158)], 6, pad)
        for u,v in ((-.075,-.13),(.11,-.064),(.01,.16)):
            seat = pad @ Matrix.Translation((u,v,.15))
            parts._cyl(flange, .101, .058, 10, seat)
            parts._cyl(valves, .079, .017, 10, seat @ Matrix.Translation((0,0,.054)))
    parts._object("booster_service_collars", flange, "raptor_trim", Matrix())
    parts._object("booster_service_plates", boots, BRIGHT, Matrix())
    parts._object("booster_service_ports", valves, "service_caps", Matrix())


def build(spec):
    facts = {k: v["value"] for k, v in spec["facts"].items()}
    p = {k: v["value"] for k, v in spec["from_photos"].items()}
    height = spec["dimensions"]["height"]["value"]
    r = spec["dimensions"]["diameter"]["value"]/2
    aft = p["engines_below_skirt"]
    top = height-p["hot_stage_crown"]["height"]
    with parts.assembly("booster", core=True):
        low = _aft(r, aft, p["aft_manifold"], p["aft_plate_tiles"], p["inner_shielding"])
        _skin(r, low, top, facts["ring_height"],
              p["weld_lines"], spec["materials"][STEEL])
        _dome(r, top, p["hot_stage_struts"]["dome_height"], p["hot_stage_actuators"])
        _crown(r, top, height, p["hot_stage_crown"], p["hot_stage_struts"])
        blades = _blade_finish(p["grid_fin"], spec["materials"]["grid_fin"])
        _fins(r, height, p["grid_fin"], p["grid_fin_mount"], p["crown_ports"], blades)
        _engines(spec, facts["engine_rings"], facts["centre_engine_clocking_deg"],
                 p["engine_layout"], p["inner_shielding"])
        _chines(r, low, p["chines"])
        _service(r, low, height, p["service_plates"])
        _raceway(r, height, low, p["raceway"], p["band"])
