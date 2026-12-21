"""Check the published web models, including contracts between different files."""
from io import BytesIO
import json
from pathlib import Path
import unittest

from packing import document

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"
MODELS = PUBLIC / "models"


def nodes(name):
    return document(MODELS / (name + ".glb"))["nodes"]


def maps(filename):
    # GLB layout: header, JSON chunk with padding, BIN chunk. The home-page
    # cover has half-resolution copies of both of Voyager's engraved maps.
    from PIL import Image
    data = filename.read_bytes()
    start = int.from_bytes(data[12:16], "little") + 28
    gltf = document(filename)
    result = {}
    for image in gltf["images"]:
        name = image.get("name", "")
        if name.startswith("golden_record_"):
            view = gltf["bufferViews"][image["bufferView"]]
            pos = start + view.get("byteOffset", 0)
            buf = BytesIO(data[pos:pos + view["byteLength"]])
            result[name] = Image.open(buf).convert("RGB").resize((512, 512))
    return result


class PublishedModels(unittest.TestCase):
    def test_engraving(self):
        from PIL import ImageChops, ImageStat
        home = maps(PUBLIC / "golden-record.glb")
        ship = maps(MODELS / "voyager.glb")
        self.assertEqual(set(home), {"golden_record_base", "golden_record_normal"})
        for name in home:
            with self.subTest(name=name):
                diff = ImageChops.difference(home[name], ship[name])
                self.assertLess(max(ImageStat.Stat(diff).mean), 1.0)

    def test_selectable_nozzles(self):
        for stage, expected in [
                ("starship", {f"ship_engine_{kind}_{i}_nozzle" for kind in ("sl", "vac") for i in range(3)}),
                ("superheavy", {f"booster_engine_{i:02d}_nozzle" for i in range(33)})]:
            nozzles = [n["name"] for n in nodes(stage) if n.get("name", "").endswith("_nozzle")]
            self.assertCountEqual(nozzles, expected)

    def test_assemblies(self):
        def groups(name, within=None):
            tags = [n.get("extras", {}) for n in nodes(name)]
            return {t.get("assembly") for t in tags if t.get("within") == within and "assembly" in t}
        self.assertEqual(groups("eagle"), {"Descent stage", "Ascent stage"})
        self.assertEqual(groups("cassini", "huygens"), {"front_shield", "descent_module", "back_cover"})
        self.assertIn("light_path", groups("internal/hubble"))
        self.assertNotIn("light_path", groups("hubble"))
        self.assertTrue({"beam_1", "beam_2", "beam_3"} <= {n.get("name") for n in nodes("internal/gg1320")})

    def test_b29_glazing_and_grid(self):
        plane = document(MODELS / "b29.glb")
        materials = {m["name"]: m for m in plane["materials"]}
        pane = materials["canopy_glass"]
        self.assertEqual(pane["alphaMode"], "BLEND")
        self.assertTrue(0 < pane["pbrMetallicRoughness"]["baseColorFactor"][3] < .4)
        self.assertIn("emissiveTexture", materials["b29_instruments"])
        detail = {"b29_instruments", "b29_luminous", "cabin_tones"}
        self.assertTrue(detail <= {i["name"] for i in plane["images"]})
        grid = document(MODELS / "grid/b29.glb")
        self.assertTrue(detail.isdisjoint({i.get("name") for i in grid["images"]}))
        self.assertLess((MODELS / "grid/b29.glb").stat().st_size, 220_000)
        self.assertLess((MODELS / "b29.glb").stat().st_size, 1_250_000)

    def test_framing(self):
        presets = json.loads((ROOT / "app/models/views.json").read_text())
        for name, preset in presets.items():
            with self.subTest(name=name):
                self.assertTrue(any((PUBLIC / folder / (name + ".glb")).exists()
                                    for folder in ["models", "circuits"]))
                extra = [preset[k] for k in ("interior", "separated", "released") if k in preset]
                if "cutaway" in preset:
                    self.assertTrue((MODELS / f"{name}.inside.webp").is_file())
                for view in [preset, *preset.get("views", []), *preset.get("sections", []), *extra]:
                    self.assertEqual(len(view["direction"]), 3)
                    self.assertTrue(any(view["direction"]))
                    self.assertGreater(view.get("radius", 1), 0)
                    self.assertGreater(view.get("scale", 1), 0)
                    if "station" in view:
                        self.assertIn("target", view)
                        self.assertGreater(view["station"]["distance"], 0)
                        self.assertTrue(0 < view["station"]["fov"] < 120)
                    if "target" in view:
                        self.assertEqual(len(view["target"]), 3)


if __name__ == "__main__":
    unittest.main()
