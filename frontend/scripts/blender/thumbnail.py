# Renders a published model's thumbnail for the /models grid:
#   blender --background --factory-startup --python thumbnail.py -- <in.glb> <out.webp> [pivot]
# The card shows it until the live model has loaded, then swaps to the model spinning from the
# same view, so the camera and lights here copy the site's grid card (app/models/PublishedModels.tsx).
import json, math, sys
from pathlib import Path
import bpy
from mathutils import Matrix, Vector

PX = 512
FOV = math.radians(35)       # the card camera's vertical field of view
FIT = 1.15                   # bounding-sphere margin, as the card camera
# The card camera's direction from the model's centre, in three.js axes (y up) -> Blender (x, -z, y).
VIEW = Vector((0.6, -0.66, 0.45)).normalized()
# The site's directional lights (three.js position -> Blender axes, intensity).
LIGHTS = (((5, -6, 7), 3.0), ((-6, 3, -1), 0.6))

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[:2]
pivot = argv[2] if len(argv) > 2 else None   # the spec's viewer.pivot: a part to turn about
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.context.view_layer.update()
lo, hi = Vector((math.inf,) * 3), Vector((-math.inf,) * 3)
for o in meshes:
    for c in o.bound_box:
        p = o.matrix_world @ Vector(c)
        lo = Vector(map(min, lo, p)); hi = Vector(map(max, hi, p))
centre, radius = (lo + hi) / 2, (hi - lo).length / 2
if pivot:
    # Turn about that part's centre (a craft's body, not its long booms), far enough out that
    # every vertex stays in view, as the card does.
    obj = bpy.data.objects[pivot]
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    centre = sum(pts, Vector()) / len(pts)
    radius = max((o.matrix_world @ v.co - centre).length for o in meshes for v in o.data.vertices)
    # for the card, in three.js axes (Blender x, y, z -> x, z, -y): the grid copy it spins has
    # its parts joined, so the part can't be found by name there
    print("PIVOT", round(centre.x, 4), round(centre.z, 4), round(-centre.y, 4))

views = Path(__file__).resolve().parents[2] / "app/models/views.json"
view = json.loads(views.read_text()).get(Path(out).stem, {})
steel = Path(out).stem in ("starship", "superheavy")
def blender_xyz(v):
    x, y, z = v
    return Vector((x, -z, y))

if view:
    VIEW = blender_xyz(view["direction"]).normalized()
    radius = view.get("radius", radius) * view.get("scale", 1)
    if "target" in view:
        centre = blender_xyz(view["target"])
    if view.get("rim"):
        LIGHTS = (((4, -1, 6), 2.1), ((-3, 5, 2), 4.4))

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = scene.render.resolution_y = PX
scene.render.film_transparent = True
scene.render.image_settings.file_format = "WEBP"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.quality = 90
scene.view_settings.view_transform = "Standard"  # three.js shows plain sRGB, not Filmic/AgX
scene.eevee.taa_render_samples = 32
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.25, 0.25, 0.25, 1)  # ambient + studio fill
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0

if steel:
    # Use the same studio cards as the live viewer. Project the nearest
    # rectangle along each ray into a small, in-memory linear panorama.
    import numpy as np
    studio = json.loads(views.with_name("steel.json").read_text())
    def linear(colour):
        rgb = np.array(list(bytes.fromhex(colour[1:]))) / 255
        return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)

    w, h = 512, 256
    lat, lon = np.mgrid[0:h, 0:w]
    lat = math.pi * ((lat + .5) / h - .5)
    lon = math.tau * (.5 - (lon + .5) / w)
    rays = np.stack([np.cos(lat)*np.cos(lon), np.sin(lat), -np.cos(lat)*np.sin(lon)], axis=-1)
    pixels = np.ones((h, w, 4), dtype=np.float32)
    pixels[:, :, :3] = linear(studio["background"])
    nearest = np.full((h, w), np.inf)
    for card in studio["cards"]:
        pos = np.array(card["position"])
        normal = pos / np.linalg.norm(pos)
        right = np.cross(normal, [0, 1, 0]) if abs(normal[1]) < 1 else np.array([1, 0, 0])
        right = right / np.linalg.norm(right)
        up = np.cross(right, normal)
        distance = np.linalg.norm(pos) / np.maximum(rays @ normal, 1e-6)
        width, height = card["size"]
        hit = ((distance < nearest) & (np.abs(rays @ right)*distance < width/2)
               & (np.abs(rays @ up)*distance < height/2))
        pixels[hit, :3] = linear(card["color"]) * card["intensity"]
        nearest[hit] = distance[hit]
    texture = bpy.data.images.new("Studio", width=w, height=h, float_buffer=True)
    texture.pixels.foreach_set(pixels.ravel())
    nodes = world.node_tree.nodes
    env = nodes.new("ShaderNodeTexEnvironment")
    env.image = texture
    # Keep the highlights inside the Standard colour transform used for thumbnails.
    nodes["Background"].inputs["Strength"].default_value = .67
    world.node_tree.links.new(env.outputs[0], nodes["Background"].inputs["Color"])
    LIGHTS = [(blender_xyz(lamp["position"]), lamp["intensity"]) for lamp in studio["lights"]]

for i, (pos, energy) in enumerate(LIGHTS):
    light = bpy.data.objects.new(f"Sun{i}", bpy.data.lights.new(f"Sun{i}", "SUN"))
    light.data.energy = energy
    if steel:
        light.data.color = linear(studio["lights"][i]["color"])
    light.rotation_euler = (-Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(light)

cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(cam)
cam.data.sensor_fit = "VERTICAL"
cam.data.angle = FOV
dist = radius * FIT / math.sin(FOV / 2)
look = -VIEW
right = look.cross(Vector((0, 0, 1))).normalized()
up = right.cross(look)
cam.matrix_world = Matrix.Translation(centre + VIEW * dist) @ Matrix((right, up, -look)).transposed().to_4x4()
cam.data.clip_start, cam.data.clip_end = dist / 100, dist * 10
scene.camera = cam
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
# The gallery can show a tiny interior next to the case without downloading
# a second, multi-megabyte GLB. Reuse a named crop from the same review.
if detail := view.get("cutaway"):
    tile = bpy.data.images.load(str(Path(src).parent / "closeups" / f"{detail}.png"))
    tile.scale(224, 224)
    tile.save_render(str(Path(out).with_suffix(".inside.webp")), scene=scene)
print("THUMB_OK", out)
