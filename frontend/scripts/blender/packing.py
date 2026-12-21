"""Verify compressed assets before publication. Plain Python, no Blender import."""
from collections import Counter
import json
import struct
from pathlib import Path


def document(path):
    with open(path, 'rb') as f:
        magic, version, size, length, kind = struct.unpack('<4sIII4s', f.read(20))
        if (magic, version, size, kind) != (b'glTF', 2, Path(path).stat().st_size, b'JSON'):
            raise ValueError(f'{path}: invalid GLB header')
        return json.loads(f.read(length))


def card_source(src, dest, omit):
    """Detach detail-only meshes before the grid optimizer prunes unused data.
    Keep every transform and child reference intact, including nested pivots.
    The binary chunk and all accessor offsets within it are unchanged."""
    doc = document(src)
    missing = set(omit)
    for node in doc["nodes"]:
        group = node.get("extras", {}).get("assembly")
        if group in omit and "mesh" in node:
            del node["mesh"]
            missing.discard(group)
    if missing:
        raise ValueError(f"Unknown grid exclusions: {sorted(missing)}")
    data = Path(src).read_bytes()
    end = 20 + struct.unpack_from("<I", data, 12)[0]
    meta = json.dumps(doc, separators=(",", ":")).encode()
    meta += b" " * (-len(meta) % 4)
    header = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(meta) + len(data) - end, len(meta), b"JSON")
    Path(dest).write_bytes(header + meta + data[end:])
    return dest


def roles(doc):
    nodes = doc.get('nodes', [])
    # glTF JSON treats 1 and 1.0 as the same value. Preserve array order
    # and object keys while comparing metadata after the JS encoder runs.
    def freeze(v):
        if isinstance(v, dict):
            return tuple((k, freeze(value)) for k, value in sorted(v.items()))
        if isinstance(v, list):
            return tuple(map(freeze, v))
        return v
    tags = Counter((n.get('name'), freeze(n['extras']))
                   for n in nodes if n.get('extras'))
    def channel(c):
        t = c['target']
        return nodes[t['node']].get('name', ''), t['path']
    animations = Counter((a.get('name'), tuple(sorted(map(channel, a['channels']))))
                         for a in doc.get('animations', []))
    return tags, animations


def validate(src, dest, grid=False):
    raw, packed = document(src), document(dest)
    if not packed.get('meshes') or 'EXT_meshopt_compression' not in packed.get('extensionsUsed', []):
        raise ValueError(f'{dest}: missing compressed meshes')
    if not grid and roles(raw) != roles(packed):
        raise ValueError(f'{dest}: node metadata or animation targets changed in compression')
    if raw.get('images') and not packed.get('images'):
        raise ValueError(f'{dest}: all textures lost')
    return {'bytes': Path(dest).stat().st_size, 'nodes': len(packed['nodes']),
            'images': len(packed.get('images', [])),
            'primitives': sum(len(packed['meshes'][n['mesh']]['primitives'])
                              for n in packed['nodes'] if 'mesh' in n)}


def checked_exports(entry, fingerprint):
    """A stale preview carried across a Blender exception is never an export."""
    if not entry or entry.get('error') or not entry.get('exports'):
        return False
    keys = {'sheet', 'glb'} | ({'glb_internal'} if entry.get('glb_internal') else set())
    return keys == set(entry['exports']) and all(
        entry.get(k) and Path(entry[k]).is_file() and fingerprint(entry[k]) == entry['exports'][k]
        for k in keys)
