"""The browser uses these packed meshes directly for the receiver and gun."""
import json
from pathlib import Path
import unittest

from packing import document


HERE = Path(__file__).resolve().parent
MODELS = HERE.parents[1] / "public/models"


class Receiver(unittest.TestCase):
    def surface(self, doc, name):
        node, = (n for n in doc["nodes"] if n.get("name") == name)
        primitive, = doc["meshes"][node["mesh"]]["primitives"]
        coords = doc["accessors"][primitive["attributes"]["TEXCOORD_0"]]
        self.assertEqual(coords["type"], "VEC2")
        return node

    def test_switch_dial_and_glass(self):
        outside = document(MODELS / "kv1310.glb")
        face = self.surface(outside, "faceplate")
        self.assertEqual(face["extras"]["assembly"], "screen")
        nodes = {n.get("name"): n for n in outside["nodes"]}
        self.assertIn("power_knob_cap", nodes)
        self.assertNotIn("speaker_cone", nodes)
        dial = nodes["dial_turn"]["extras"]
        self.assertEqual(dial["joint_group"], "channel_dial")
        self.assertEqual(dial["joint_move_to"], (9 - 6) * 22)

    def test_single_raster_follows_gun_timing(self):
        inside = document(MODELS / "internal/kv1310.glb")
        spec = json.loads((HERE / "specs/kv1310.json").read_text())
        facts = spec["facts"]
        timing = spec["estimates"]["beam_animation"]["value"]
        sheet = self.surface(inside, "raster")
        self.assertEqual([n for n in inside["nodes"] if n.get("extras", {}).get("assembly") == "phosphor_glow"], [sheet])
        lines, start, period, active, fill, persist = sheet["extras"]["raster"]
        self.assertEqual((lines, start, fill, persist), tuple(timing[k] for k in ("lines", "to_start", "line_fill", "persist")))
        slowdown = facts["beam_slowdown"]["value"]
        self.assertAlmostEqual(period, slowdown * facts["line_period"]["value"])
        self.assertAlmostEqual(period - active, slowdown * facts["line_blanking"]["value"])
        self.assertEqual(sheet["extras"]["show_from"], start)
        targets = {c["target"]["path"] for clip in inside["animations"] for c in clip["channels"]
                   if inside["nodes"][c["target"]["node"]]["name"] == "beam_pivot"}
        self.assertTrue({"rotation", "scale"} <= targets)
