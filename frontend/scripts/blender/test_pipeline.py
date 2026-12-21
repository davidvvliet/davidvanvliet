"""Regression cases for the publish guard. Run from scripts/blender with python3 -m unittest."""
from pathlib import Path
import json
import struct
import tempfile
import unittest
from unittest.mock import patch

import packing
from lib import published


class Inputs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        here = patch.object(published, "HERE", folder.name)
        here.start()
        self.addCleanup(here.stop)

    def put(self, name, value="{}"):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(value)
        return file

    def test_nested_reference_add_edit_remove(self):
        for name, source in (("cassini", "meshes/prop_blanket.json"), ("hubble", "logo/mask_nasa.png"),
                             ("kv1310", "labels/sony_plate.png"), ("x15", "livery/nose-dart-yellow.png")):
            with self.subTest(name=name):
                rel = f"refs/{name}/{source}"
                before = published.inputs(name)
                file = self.put(rel)
                self.assertEqual(published.since_build(name, before), [rel])
                built = published.inputs(name)
                file.write_text("changed")
                self.assertEqual(published.since_build(name, built), [rel])
                file.unlink()
                self.assertEqual(published.since_build(name, built), [rel])

    def test_engine_and_nested_payload(self):
        self.put("specs/ship.json", json.dumps({"includes": ["pod"]}))
        self.put("specs/pod.json", json.dumps({"engines": ["jet"]}))
        self.put("specs/jet.json")
        self.put("refs/pod/meshes/strut_2.json")
        built = published.inputs("ship")
        seen = published.snapshot("ship")
        self.put("refs/pod/reference-sheet.png")
        self.assertEqual(published.snapshot("ship"), seen)
        self.put("specs/jet.json", '{"nozzle": {}}')
        self.assertNotEqual(published.snapshot("ship"), seen)
        self.assertEqual(published.since_build("ship", built), ["specs/jet.json"])
        self.assertIn("refs/pod/meshes/strut_2.json", built)

    def test_card_source_keeps_child_transforms_and_binary(self):
        src, dst = self.root / "full.glb", self.root / "card.glb"
        node = {"mesh": 0, "extras": {"assembly": "cabin"}, "children": [1], "translation": [1, 2, 3]}
        doc = {"nodes": [node, {"mesh": 1}]}
        meta = json.dumps(doc).encode()
        meta += b" " * (-len(meta) % 4)
        chunk = struct.pack("<I4s", 4, b"BIN\0") + b"data"
        header = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(meta) + len(chunk), len(meta), b"JSON")
        src.write_bytes(header + meta + chunk)
        packing.card_source(src, dst, ["cabin"])
        self.assertEqual(packing.document(src), doc)
        del node["mesh"]
        self.assertEqual(packing.document(dst), doc)
        self.assertTrue(dst.read_bytes().endswith(chunk))
        with self.assertRaises(ValueError):
            packing.card_source(src, dst, ["renamed"])

    def test_stale_export(self):
        files = {k: self.put(k) for k in ("sheet", "glb", "glb_internal")}
        entry = {**files, "exports": {k: published.fingerprint(p) for k, p in files.items()}}
        self.assertTrue(packing.checked_exports(entry, published.fingerprint))
        self.assertFalse(packing.checked_exports({**entry, "error": "failed"}, published.fingerprint))
        self.assertFalse(packing.checked_exports(files, published.fingerprint))
        self.put("glb_internal", "unreviewed")
        self.assertFalse(packing.checked_exports(entry, published.fingerprint))

    def test_animation_targets_survive_helper_nodes(self):
        node = {"name": "panel", "extras": {"angle_deg": 0.0}}
        def model(index, name="panel", value=0):
            return {"nodes": [{}, {"name": name, "extras": {"angle_deg": value}}],
                    "animations": [{"name": "deploy", "channels": [
                        {"target": {"node": index, "path": "rotation"}}]}]}
        raw = model(0)
        raw["nodes"] = [node]
        self.assertEqual(packing.roles(raw), packing.roles(model(1)))
        for changed in (model(0), model(1, value=2), model(1, "other")):
            self.assertNotEqual(packing.roles(raw), packing.roles(changed))
