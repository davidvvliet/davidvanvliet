// From frontend, run npx tsx scripts/aether/check-moon.ts. Drive the map
// requests out of order without a DOM or a GPU, including disposal in flight.
import assert from "node:assert/strict";
import * as THREE from "three";
import { launchMoon, moonMapSize } from "../../app/models/aether/lunarSurface";

const tick = () => new Promise<void>((resolve) => setImmediate(resolve));
type Request = { finish: (ok: boolean) => void; priority: string; signal: AbortSignal };
const pending = new Map<string, Request>();
const bitmaps = new Set<string>();
Object.assign(globalThis, {
  fetch: (url: string, options: RequestInit) => new Promise((resolve) => {
    const name = url.split("/").pop()!.replace(".jpg", "");
    assert(!pending.has(name));
    pending.set(name, {
      priority: options.priority!, signal: options.signal!,
      finish: (ok) => resolve({ ok, blob: () => name }),
    });
  }),
  createImageBitmap: (name: string) => {
    bitmaps.add(name);
    return { close: () => assert(bitmaps.delete(name)) };
  },
});

async function check() {
  assert.equal(moonMapSize(8192, undefined, false), 8192);
  assert.equal(moonMapSize(8192, 8, true), 4096);
  assert.equal(moonMapSize(8192, 4, false), 4096);
  assert.equal(moonMapSize(4096, 8, false), 4096);
  assert.equal(moonMapSize(8192, 2, true), 2048);
  const base = new THREE.Texture();
  const material = new THREE.MeshBasicMaterial({map: base});
  const geometry = new THREE.SphereGeometry(1);
  const moon: THREE.Mesh = new THREE.Mesh(geometry, material);
  let released = false;
  base.addEventListener("dispose", () => { released = true; });

  for (const [size, downgrade] of [[8192, false], [8192, true], [4096, false], [2048, false]] as const) {
    pending.clear();
    const surface = launchMoon(moon, 1, size, 8);
    assert.equal(pending.size, 0);
    surface.start();
    surface.start();
    const [south, north] = moon.children as THREE.Mesh<THREE.BufferGeometry, THREE.MeshStandardMaterial>[];
    const band = moon.material as THREE.MeshStandardMaterial;
    assert.equal(moon.children.length, 2);
    // With all responses still blocked, the three meshes form one closed
    // sphere with matching colour coordinates at both shared rings.
    const boundary = (g: THREE.BufferGeometry, attr: string, end: boolean) => {
      const a = g.getAttribute(attr);
      const len = 257 * a.itemSize;
      return a.array.slice(end ? -len : 0, end ? undefined : len);
    };
    for (const attr of ["position", "normal", "uv"]) {
      assert.deepEqual(boundary(north.geometry, attr, true), boundary(moon.geometry, attr, false));
      assert.deepEqual(boundary(south.geometry, attr, false), boundary(moon.geometry, attr, true));
    }
    for (const part of [south, north]) {
      assert.equal(part.material.map, base);
      for (const x of part.geometry.attributes.uv1.array) assert(x >= 0 && x <= 1);
    }
    assert.equal(pending.get("moon-cap-s")?.priority, "high");
    assert.equal(pending.get("moon-cap-s-normal")?.priority, "high");
    assert.equal(pending.has("moon-8k"), size === 8192);
    assert.equal(pending.has("moon-4k"), size === 4096);
    assert.equal(pending.has("moon-normal"), size === 8192);
    pending.get("moon-cap-s-normal")!.finish(true);
    pending.get("moon-cap-n")!.finish(false);
    if (downgrade) {
      pending.get("moon-8k")!.finish(false);
      pending.get("moon-normal")!.finish(false);
    }
    await tick();
    const relief = south.material.normalMap;
    assert.equal(relief?.channel, 1);
    assert.equal(south.material.map, base);
    pending.get("moon-cap-s")!.finish(true);
    await tick();
    const polar = south.material.map;
    assert.equal(polar.channel, 1);
    assert.equal(polar.colorSpace, THREE.SRGBColorSpace);
    if (size > 2048) pending.get(size === 8192 && !downgrade ? "moon-8k" : "moon-4k")!.finish(true);
    pending.get(size === 8192 && !downgrade ? "moon-normal" : "moon-normal-2k")!.finish(true);
    await tick();
    assert.equal(north.material.map, band.map);
    assert.equal(north.material.normalMap, band.normalMap);
    assert.equal(band.map === base, size === 2048);
    assert.equal(band.normalMap?.channel, 0);
    assert.equal(south.material.map, polar);
    assert.equal(south.material.normalMap, relief);
    surface.dispose();
    surface.dispose();
    const late = pending.get("moon-cap-n-normal")!;
    assert(late.signal.aborted);
    late.finish(true);
    await tick();
    assert.equal(moon.children.length, 0);
    assert.equal(moon.geometry, geometry);
    assert.equal(moon.material, material);
    assert.equal(bitmaps.size, 0);
    assert(!released);
  }
  console.log("Moon geometry, polar priority, per-map fallback, replay and teardown passed.");
}
void check();
