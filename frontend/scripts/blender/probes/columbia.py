"""Columbia, Apollo 11 CSM-107, just before rendezvous.

Distances are in metres. Z is the thrust axis, -Y is the hatch side.
The mission can remove the probe and then the service module independently.
The spec gives the measured stations. Secondary profiles and fittings are
estimates from the station drawing, S69-32370 and the view from Eagle.
"""

from math import cos, degrees, pi, radians, sin
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

from lib import materials, parts, tiling


UP = Vector((0, 0, 1))
REF = Path(__file__).resolve().parents[1] / "refs" / "columbia"


def radial(a):
    return Vector((sin(a), -cos(a), 0))


def station(r, a, z):
    return radial(a) * r + z * UP


def angles(n):
    return (2 * pi * i / n for i in range(n))


def sharpen(o):
    o.data.set_sharp_from_angle(angle=0.78)
    return o


class Fittings:
    """Collect the small panel, trim and piping details of one removable unit."""

    def __init__(self, name):
        self.name = name
        self.meshes = {}

    def mesh(self, m):
        if m not in self.meshes:
            self.meshes[m] = bmesh.new()
        return self.meshes[m]

    def spin(self, m, profile, n=12, at=(0, 0, 0), direction=UP):
        parts._lathe(self.mesh(m), profile, n, parts.frame(at, direction))

    def pipe(self, m, r, *points, sides=6):
        parts._tube(self.mesh(m), list(points), r, sides)

    def ring(self, m, r, z, width, depth, n=64):
        # Open on the inward side where the lip is let into its parent skin.
        s = width / 2
        self.spin(m, [(r, z-s), (r+depth, z-s), (r+depth, z+s), (r, z+s)], n)

    def plate(self, m, a, width, r, lo, hi, depth):
        """Arc of a cylindrical equipment bay. Width is arc length on the hull."""
        profile = [(r, lo), (r+depth, lo), (r+depth, hi), (r, hi)]
        matrix = Matrix.Rotation(a - pi / 2, 4, 'Z')
        rings = parts._lathe(self.mesh(m), profile, 1 + int(12 * width), matrix, degrees(width / r))
        for i in (0, -1):
            end = [p[i] for p in rings]
            self.mesh(m).faces.new(end if i == 0 else end[::-1])

    def box(self, m, centre, size, a=0):
        parts._box(self.mesh(m), size, parts.frame(centre, UP, degrees(a)))

    def finish(self):
        for m, bm in self.meshes.items():
            sharpen(parts._object(self.name + "_" + m, bm, m, Matrix(), smooth=True))


def service_body(d):
    r, z0, top = d["barrel_diameter"] / 2, d["nozzle_extension"], d["service_height"]
    # The upper deck is dished to receive the command module's convex heat shield.
    hull = sharpen(parts.lathe("service_skin", [
        (0, z0), (r-.12, z0), (r, z0+.07), (r, top), (r-.08, top),
        (1.65, top-.23), (.86, top-.39), (0, top-.39)
    ], segments=112, material="steel"))
    body = Fittings("service")
    for z, width, depth in [(z0+.09, .055, .032), (z0+.22, .024, .028), (z0+1.42, .021, .015),
                            (top-.68, .055, .018), (top-.12, .018, .017), (top-.035, .04, .025)]:
        body.ring("rim", r-.005, z, width, depth, 96)
    # Panel breaks, access points, rivet lines and thruster access panels.
    for i, a in enumerate(angles(12)):
        body.plate("panel" if i % 2 else "rim", a, .013, r-.002, z0+.26, top-.68, .006)
        body.plate("panel", a, .012, r, top-.64, top-.13, .01)
        if i % 3:
            body.plate("bronze", a+.047, .13, r-.01, z0+.37, z0+.82, .02)
            body.plate("rim", a+.047, .094, r+.007, z0+.67, z0+.77, .011)
        else:
            for s in (-1, 1):
                b = a+s*.209
                body.plate("white", b, .031, r-.001, z0+1.43, top-.68, .01)
                for j in range(7):
                    body.box("rim", station(r+.012, b, z0+1.52+.369*j), (.018, .011, .025), b)

    # The two lower glycol panels carry nine parallel horizontal tubes.
    for a in (-pi/4, 3*pi/4):
        for j in range(7):
            b = a+(j-3)*.124
            body.plate("panel", b, .016, r+.023, z0+.298, z0+1.384, .026)
        body.plate("white", a, 2.56, r-.007, z0+.27, z0+1.39, .03)
        for j in range(9):
            body.plate("steel", a, 2.35, r+.017, z0+.35+j*.115, z0+.383+j*.115, .019)
        for s in (-1, 1):
            body.plate("steel", a+.625*s, .066, r+.017, z0+.31, z0+1.34, .028)
    # Eight heat rejection panels on the fairing, interleaved with bare metal.
    for a in angles(8):
        body.plate("white", a, .77, r-.006, top-.625, top-.151, .019)
        for j in range(3):
            body.plate("bronze", a, .706, r+.008, top-.58+j*.144, top-.55+j*.144, .022)
        for s in (-1, 1):
            body.plate("amber", a+.225*s, .074, r-.002, top-.604, top-.17, .02)
        body.plate("panel", a+.36, .16, r, top-.49, top-.328, .015)
        body.plate("dark", a+.36, .11, r+.012, top-.453, top-.374, .018)
    # The high-contrast alignment marks and projecting targets stand out
    # against the lunar surface in the nose-on view from Eagle.
    for s in (-1, 1):
        a = radians(56*s)
        normal = radial(a)
        base = station(r-.008, a, 7.292)
        length = .77 if s == 1 else .18
        body.pipe("steel", .047, base, base+.098*normal)
        body.pipe("white", .017, base+.084*normal, base+length*normal)
        body.pipe("rim", .033, base+(length-.038)*normal, base+length*normal)
        for j in range(12):
            body.box("rim", station(r+.004, a-.22*s, 4.597+.113*j), (.023, .019, .023), a)
    # Two scimitar antenna blades and a dark umbilical running into the crew module.
    for a in (-pi/4+.055, 3*pi/4+.055):
        body.box("rim", station(r+.03, a, 5.05), (.12, .08, .56), a)
        body.box("steel", station(r+.144, a, 5.01), (.035, .245, .33), a)
    body.box("dark", station(r+.082, pi, top-.06), (.47, .23, .83))
    body.pipe("rim", .15, station(r+.08, pi, top+.27), station(r-.17, pi, top+.52))
    for s in (-1, 1):
        body.box("bronze", station(r+.187, pi, top-.06)+Vector((s*.21, 0, 0)), (.016, .024, .82))
    body.finish()
    # Restrict the stock NASA artwork to the two printed fields.
    image = bpy.data.images.load(str(REF / "APOLLO6.jpg"), check_existing=True)
    paint = materials.image("CSM insignia", image, metallic=.12, roughness=.46)
    for side, a in (("port", -pi/4), ("starboard", 3*pi/4)):
        o = parts.decal(side+"_insignia", hull, station(r, a, 6.397), -radial(a), UP,
                        .9, .77, paint, step=.063)
        for data in o.data.uv_layers.active.data:
            u, v = data.uv
            data.uv = (.473+.156*u, .747+.142*v)


def propulsion(d):
    edge, length = d["nozzle_exit"]/2, d["nozzle_extension"]
    # Double wall and dark inner throat. Stiffeners follow the changing slope.
    bell = [(edge, 0), (edge-.055, .37), (1.06, .85), (.949, 1.32),
            (.801, 1.8), (.625, 2.26), (.384, 2.74), (.31, length)]
    sharpen(parts.lathe("sps_nozzle", bell + [(r-.023, z) for r, z in bell[::-1]],
                        closed=True, segments=64, material="bell"))
    sps = Fittings("sps")
    sps.spin("dark", [(0, 2.81), (.335, 2.81), (.34, length)], 32)
    for i, (r, z) in enumerate(bell):
        sps.ring("rim" if i % 3 else "bronze", r-.024, z+.017 if i < 7 else z-.017, .034, .047)
        if i in (2, 4, 6):
            sps.ring("rim", r-.01, z-.053, .017, .05)
    for a in angles(14):
        sps.pipe("rim", .012, *(station(r, a, z) for r, z in bell[1:-1]), sides=4)
    sps.spin("bronze", [(.56, 2.763), (1.76, 2.815), (1.81, length)], 48)
    sps.ring("steel", .43, 2.76, .14, .16)
    for a in angles(12):
        sps.pipe("steel", .024, station(.56, a, 2.758), station(1.71, a, 2.81))
        sps.box("rim", station(1.61, a, 2.8), (.128, .205, .098), a)
    sps.finish()


def quads(d):
    r, h = d["barrel_diameter"]/2, 5.98
    radius, length = d["quad_exit"]/2, d["quad_length"]
    fittings = Fittings("thruster")
    profile = [(.035, 0), (.042, .089), (.028, .143), (.052, .222), (radius, length),
               (radius-.006, length), (.021, .142), (0, .139)]
    for i, a in enumerate(angles(4)):
        outward, across = radial(a), radial(a+pi/2)
        center = station(r+.228, a, h)
        fittings.plate("panel", a, .76, r-.006, 4.33, 6.795, .018)
        fittings.box("white", center-.133*outward, (.414, .264, .402), a)
        fittings.box("steel", center, (.301, .21, .307), a)
        fittings.box("rim", center+.109*outward, (.214, .044, .209), a)
        for s in (-1, 1):
            fittings.box("bronze", center+.135*outward+.072*s*UP, (.155, .016, .021), a)
            fittings.box("chrome", center+.135*outward+.072*s*across, (.019, .016, .156), a)
        for j, direction in enumerate([UP, -UP, across, -across]):
            offset = (across if j < 2 else UP)*(.052 if j % 2 else -.052)
            origin = center + offset + .064*direction
            bell = parts.lathe("rcs_"+str(4*i+j+1), profile, location=origin, direction=direction,
                               segments=12, material="bell")
            sharpen(bell)
            fittings.spin("bronze", [(.034, .093), (.053, .101), (.053, .134), (.026, .139)],
                          12, origin, direction)
            fittings.spin("steel", [(.065, length-.019), (radius+.003, length-.017),
                                     (radius+.003, length), (radius, length)], 12, origin, direction)
        for s in (-1, 1):
            origin = center+s*.141*across-.069*outward
            fittings.pipe("amber", .014, origin, origin+.3*s*UP,
                          origin+.38*s*UP-.119*outward, origin+.39*s*UP-.23*outward)
    fittings.finish()


def array(d, square):
    # Estimate clocking and tilt from AS11-37-5445. Four independent feeds
    # surround the central square on a cruciform frame.
    a = radians(-137)
    base = station(1.735, a, 2.691)
    hinge = station(3.207, a, 2.691)
    n = Vector((-.55, -.626, .56)).normalized()
    u = UP.cross(n).normalized()
    v = n.cross(u)
    target = hinge + .19*n
    side = radial(a+pi/2)
    truss = Fittings("boom")
    truss.box("dark", base, (.33, .28, .37), a)
    truss.spin("chrome", [(.12, -.204), (.12, .204)], 12, base, side)
    for s in (-1, 1):
        truss.pipe("steel", .048, base+.116*s*side, hinge+.054*s*side)
        truss.pipe("amber", .019, base+.118*s*UP, hinge+.064*s*UP)
    for i in range(6):
        truss.pipe("rim", .018, base.lerp(hinge, i/6)+.085*(-1)**i*side,
                   base.lerp(hinge, (i+1)/6)-.085*(-1)**i*side)
    truss.pipe("rim", .131, hinge-.072*n, target)
    parts._box(truss.mesh("white"), (square, square, .13),
               Matrix.Translation(target) @ Matrix((u, v, n)).transposed().to_4x4())
    r = d["dish"]/2
    for i, ray in enumerate((u, v, -u, -v)):
        c = target + ray*.589
        truss.pipe("rim", .039, hinge, c)
        parts.dish("s_band_"+str(i+1), 2*r, .117, c, n, .008, rings=5, segments=24, material="steel")
        truss.spin("bronze", [(r-.006, .108), (r+.007, .114), (r+.007, .125), (r-.006, .125)], 24, c, n)
        truss.spin("white", [(.04, -.015), (.037, .278), (.069, .3), (.063, .34), (0, .34)], 10, c, n)
        for b in angles(3):
            truss.pipe("steel", .009, c+n*.11+r*(u*sin(b)+v*cos(b)), c+n*.292)
    truss.finish()


def capsule(d, facts, film):
    radius = d["capsule_diameter"]/2
    bottom = facts["shield"]
    apex = bottom + d["capsule_height"]
    seam = d["service_height"]
    shoulder = seam + .168
    neck = apex - .244
    slope = (radius-.033-.546)/(neck-shoulder)

    def skin(z):
        return radius - .033 - (z-shoulder)*slope

    # The convex afterbody remains visible when the carrier falls away.
    sharpen(parts.lathe("ablator", [
        (0, bottom), (.53, bottom+.016), (1.04, bottom+.066), (1.4, bottom+.136),
        (1.7, bottom+.223), (1.859, seam-.029), (1.93, seam+.026),
        (1.904, seam+.083), (0, seam+.083)
    ], segments=80, material="bell"))
    # Fine variation across the reflective tape, much subtler than a thermal blanket.
    tile = 2*pi*radius/12
    base, normal = tiling.crinkled_foil(
        "columbia", "tape", film["hex"], repeat=(tile, tile), facet=.09,
        tilt_deg=3.4, wrinkle=.195, wrinkle_deg=3.3, spread=.052, stretch=.64,
        px_per_m=175, seed=107)
    metallic = materials.image("CSM tape", base, normal, film["metallic"], film["roughness"])
    cone = sharpen(parts.lathe("capsule", [
        (0, seam+.028), (1.907, seam+.028), (radius-.016, seam+.052),
        (radius, seam+.08), (radius-.005, seam+.125), (skin(shoulder), shoulder),
        (skin(neck), neck), (.535, neck+.091), (.504, neck+.137), (.504, apex),
        (.417, apex), (.417, neck-.086), (0, neck-.086)
    ], segments=112, material=metallic))
    tiling.cyl_uv(cone, tile, tile, radius)
    detail = Fittings("cm")
    detail.ring("dark", radius-.031, seam+.049, .026, .035, 96)
    detail.ring("steel", radius-.015, seam+.129, .024, .026, 96)
    for z, width in ((7.98, .014), (9.845, .019), (10.382, .031)):
        detail.ring("rim", skin(z)-width, z, width, width+.004, 96)
    # Straight foil joints vary slightly in width. Each line follows a cone generator.
    for i, a in enumerate(angles(48)):
        detail.pipe("steel" if i % 4 else "bronze", .003 if i % 4 else .005,
                    station(skin(shoulder), a, shoulder), station(skin(neck), a, neck), sides=4)

    def point(a, z, x, y, depth):
        """A point on the tapered shell, in the tangent plane of a fitting."""
        h = z + y / (1+slope*slope)**.5
        return station(skin(h)+depth, a+x/skin(h), h)

    def port(a, z, border, layers):
        # A curved aperture with recessed glass, thermal break and bright bevels.
        # Each ring is scaled about the centre on the local cone. Use a central fan
        # for the lens so that a chord never cuts through the conical shell.
        def ring(scale, depth):
            return [point(a, z, x*scale, y*scale, depth) for x, y in border]

        previous = ring(layers[0][0], -.006)
        for scale, depth, finish in layers:
            current = ring(scale, depth)
            bm = detail.mesh(finish)
            before = [bm.verts.new(p) for p in previous]
            after = [bm.verts.new(p) for p in current]
            for i in range(len(border)):
                bm.faces.new([before[i-1], before[i], after[i], after[i-1]])
            previous = current
        centre = bm.verts.new(point(a, z, 0, 0, depth+.005))
        for i in range(len(border)):
            bm.faces.new([after[i-1], after[i], centre])

    hatch_h, hatch_w, window, side, rendezvous = facts["apertures"]
    glazing = [(1.37, .036, "dark"), (1.26, .054, "steel"), (1.09, .059, "bronze"),
               (1.0, .043, "dark"), (.96, .044, "pane")]

    def corners(w, h):
        return [(w*.5*x, h*.5*y) for x, y in [
            (-.72, -1), (.72, -1), (1, -.72), (1, .72), (.72, 1), (-.72, 1), (-1, .72), (-1, -.72)]]

    # Side hatch. The hatch skin shares the hull. The surround, lock and pull
    # handle are raised, leaving the five apertures separately legible.
    h = 8.788
    points = [point(0, h, x, y, .017) for x, y in corners(hatch_w, hatch_h)]
    for i, p in enumerate(points):
        q = points[i-1]
        middle = p.lerp(q, .5)
        middle.y = -skin(middle.z)-.01
        if abs(q.x-p.x) < .4:
            middle = p.lerp(q, .5)
        detail.pipe("rim", .024, p, middle, q)
    for s in (-1, 1):
        for j in (-1, 1):
            a = s*.341
            z = h+j*.184
            detail.pipe("steel", .029, point(a, z, 0, -.058, .022), point(a, z, 0, .058, .022))
    port(0, h+.048, [(window*.5*cos(a), window*.5*sin(a)) for a in angles(20)], glazing)
    detail.pipe("amber", .02, point(0, h, -.107, -.259, .005), point(0, h, -.088, -.26, .06),
                point(0, h, .093, -.26, .06), point(0, h, .117, -.26, .005))
    for s in (-1, 1):
        port(s*.885, h-.233, corners(side, side), glazing)
        # Right and left mirror images with consistent winding.
        shape = [(-.45, -.46), (.35, -.50), (.48, -.38), (.29, .47), (-.42, -.22)]
        port(s*.566, h+.39, [(s*x*rendezvous, y*side) for x, y in shape[::s]], glazing)
        # Two aft optical ports and the handholds that arc up past the glass.
        port(pi+s*.27, h+.115, corners(.123, .23), glazing)
        a = .653*s
        detail.pipe("white", .017, *(point(a, h, 0, y, depth) for y, depth in
                    [(-.35, .008), (-.296, .085), (.102, .085), (.155, .009)]))
        # Two apex jets and five scarfed ports per side of the aft compartment.
        for i in range(6):
            z = 7.866 if i < 5 else 10.136
            a = s*(.46+.563*i if i < 5 else 2.58)
            port(a, z, [(.051*cos(b), .069*sin(b)) for b in angles(10)],
                 [(1.29, .019, "rim"), (1, .026, "bronze"), (.92, .023, "dark")])

    detail.ring("dark", .506, neck+.124, .034, .025)
    detail.ring("bronze", .498, apex-.041, .052, .028)
    # Six-point pressure hatch remains shut beneath the detachable docking hardware.
    detail.spin("dark", [(.414, neck+.065), (.414, neck-.04), (0, neck-.04)], 40)
    detail.spin("bronze", [(.38, neck-.04), (.368, neck-.026), (.33, neck+.019),
                           (.16, neck+.03), (0, neck+.03)], 28)
    detail.ring("rim", .211, neck+.027, .021, .021, 24)
    for a in angles(6):
        detail.box("steel", station(.33, a, neck+.043), (.064, .149, .058), a)
    for a in angles(12):
        detail.box("steel", station(.441, a, apex-.041), (.093, .136, .09), a)
        detail.box("dark", station(.441, a, apex+.003), (.068, .086, .021), a)
    for a in angles(6):
        detail.spin("rim", [(.088, 0), (.081, .018), (.059, .024), (0, .024)],
                    10, station(1.646, a, bottom+.208), -UP)
    detail.finish()
    return apex


def probe(apex):
    yoke = Fittings("soft_capture")
    yoke.spin("bronze", [(0, -.223), (.222, -.223), (.216, -.212), (.127, -.191), (.084, -.084),
                         (.081, .26), (.124, .289), (.095, .367), (.05, .42), (0, .425)], 20, UP*apex)
    yoke.ring("rim", .076, apex+.196, .112, .025, 16)
    yoke.ring("steel", .061, apex+.399, .042, .014, 16)
    for a in angles(3):
        t = radial(a+pi/2)
        for s in (-1, 1):
            hinge = station(.259, a, apex+.021) + s*.027*t
            yoke.pipe("steel", .021, station(.348, a, apex-.234)+s*.039*t,
                      hinge, station(.083, a, apex+.191)+s*.027*t)
            yoke.pipe("chrome", .014, hinge, station(.086, a, apex-.141))
        yoke.box("amber", station(.266, a, apex+.013), (.125, .067, .054), a)
    yoke.finish()


def build(spec):
    d = {key: dim["value"] for key, dim in spec["dimensions"].items()}
    facts = {key: entry["value"] for key, entry in spec["facts"].items() if "value" in entry}
    with parts.assembly("service_module", core=True):
        service_body(d)
    with parts.assembly("service_propulsion"):
        propulsion(d)
    with parts.assembly("reaction_control"):
        quads(d)
    with parts.assembly("high_gain_antenna"):
        array(d, facts["antenna"])
    with parts.assembly("command_module"):
        apex = capsule(d, facts, spec["materials"]["chrome"])
    with parts.assembly("docking_probe"):
        probe(apex)
