import * as THREE from "three";
import { Site } from "./ground";

// A concept service apron in launch-frame metres. +X follows the shot. Keep
// everything fixed outside the swept width, except the retractable service head.
export function buildPad(site: Site) {
  const pad = new THREE.Group(), depot = new THREE.Group(), arm = new THREE.Group();
  pad.add(depot);
  depot.add(arm);
  const metal = (color: number, metalness = 0.48, roughness = 0.43) =>
    new THREE.MeshStandardMaterial({ color, metalness, roughness });
  const ceramic = metal(0xe3e4dd, 0.2), carbon = metal(0x181d26, 0.25), steel = metal(0x63707c);
  const nickel = metal(0xb9c6ce, 0.78, 0.29), brass = metal(0xd49445, 0.72, 0.3), paint = metal(0xe49535, 0.14);
  const lamp = new THREE.MeshBasicMaterial({ color: 0xf6fcff });
  const amber = new THREE.MeshBasicMaterial({ color: 0xffaf4b });
  const unit = new THREE.BoxGeometry(), cylinder = new THREE.CylinderGeometry(1, 1, 1, 12);
  const move = new THREE.Object3D(), up = new THREE.Vector3(0, 1, 0);
  const batches = new Map<THREE.BufferGeometry, Map<THREE.Material, THREE.Matrix4[]>>();
  function instance(shape: THREE.BufferGeometry, material: THREE.Material) {
    move.updateMatrix();
    if (!batches.has(shape)) batches.set(shape, new Map());
    const group = batches.get(shape)!;
    if (!group.has(material)) group.set(material, []);
    group.get(material)!.push(move.matrix.clone());
  }
  function box(material: THREE.Material, x: number, y: number, z: number, w: number, h: number, d: number, angle = 0) {
    move.position.set(x, y, z);
    move.rotation.set(0, 0, angle);
    move.scale.set(w, h, d);
    instance(unit, material);
  }
  type Point = [number, number, number];
  function pipe(material: THREE.Material, from: Point, to: Point, radius: number) {
    const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to);
    move.position.lerpVectors(a, b, 0.5);
    move.scale.set(radius, a.distanceTo(b), radius);
    move.quaternion.setFromUnitVectors(up, b.sub(a).normalize());
    instance(cylinder, material);
  }
  function assemble(parent: THREE.Group) {
    for (const [shape, materials] of batches) for (const [material, matrices] of materials) {
      const mesh = new THREE.InstancedMesh(shape, material, matrices.length);
      matrices.forEach((m, i) => mesh.setMatrixAt(i, m));
      mesh.castShadow = mesh.receiveShadow = material instanceof THREE.MeshStandardMaterial;
      parent.add(mesh);
    }
    batches.clear();
  }

  // Cable trench, replaceable stator plates, wear strips and rail clamps.
  for (const side of [-1, 1]) {
    for (let x = -9; x < 16; x += 2) {
      box(carbon, x, 0.115, side * 1.02, 1.98, 0.11, 0.33);
      box(steel, x, 0.17, side * 1.02, 1.96, 0.025, 0.31);
      box(amber, x + 0.72, 0.186, side * 1.08, 0.33, 0.012, 0.055);
      for (let k = 0; k < 7; k++) box(carbon, x - 0.78 + k * 0.25, 0.185, side * 0.98, 0.105, 0.012, 0.06);
      for (let k = 0; k < 3; k++) {
        const z = side * (1.28 + k * 0.093);
        pipe(k ? carbon : brass, [x - 1, 0.097, z], [x + 1, 0.097, z], 0.04);
        box(nickel, x - 0.92, 0.10, z, 0.06, 0.092, 0.092);
      }
    }
    for (let x = -6; x < 10; x += 0.32) {
      box(steel, x, 0.1, side * 0.45, 0.12, 0.083, 0.29);
      for (const delta of [-0.106, 0.106]) pipe(nickel, [x, 0.14, side * 0.45 + delta], [x, 0.158, side * 0.45 + delta], 0.02);
    }
  }
  for (let x = -8; x < 10; x += 0.22) box(steel, x, 0.178, 0, 0.19, 0.017, 0.32);
  for (let x = -7; x < 12; x += 2) {
    box(steel, x, 0.01, -2.18, 1.99, 0.17, 1.18);
    box(nickel, x, 0.12, -2.74, 1.99, 0.06, 0.065);
    for (let k = -3; k <= 3; k++) box(carbon, x + k * 0.26, 0.10, -2.18, 0.225, 0.03, 1);
  }

  // A bank of converter enclosures and their radiator fins. All the service
  // connections face away from the moving vehicle.
  for (let x = -3; x <= 7; x += 2) {
    box(steel, x, 0.09, 2.4, 1.98, 0.42, 1.64);
    box(ceramic, x, 0.48, 2.4, 1.9, 0.48, 1.52);
    box(nickel, x, 0.71, 2.4, 1.9, 0.05, 1.58);
    box(carbon, x, 0.47, 1.62, 1.7, 0.30, 0.05);
    for (let k = -5; k <= 5; k++) box(steel, x + k * 0.14, 0.47, 1.59, 0.027, 0.265, 0.06);
    box(amber, x + 0.7, 0.66, 1.63, 0.23, 0.02, 0.04);
    box(brass, x + 0.91, 0.49, 1.61, 0.036, 0.38, 0.06);
  }
  for (let k = 0; k < 5; k++) {
    const x = 10 + k * 3.6;
    box(steel, x, 0.03, 3.4, 3.52, 0.4, 2.35);
    box(carbon, x, 1.16, 3.4, 3.43, 1.86, 2.15);
    box(ceramic, x, 2.13, 3.4, 3.56, 0.12, 2.23);
    box(ceramic, x, 1.15, 2.31, 3.32, 1.69, 0.04);
    box(carbon, x, 1.52, 2.28, 3.36, 0.51, 0.04);
    for (let j = -4; j <= 4; j++) box(nickel, x + 0.36 * j, 1.52, 2.23, 0.027, 0.54, 0.08);
    box(lamp, x, 1.91, 2.27, 3.26, 0.035, 0.045);
    box(paint, x - 1.2, 0.87, 2.28, 0.57, 0.07, 0.05);
    for (let j = -1; j <= 1; j++) box(steel, x + j * 0.22, 0.6, 2.28, 0.15, 0.016, 0.05);
  }

  for (const x of [-2.8, 6.4]) {
    box(carbon, x, 1.8, 2.36, 0.29, 2.22, 0.36);
    box(ceramic, x, 1.76, 2.36, 0.18, 2.18, 0.43);
    box(paint, x, 2.41, 2.36, 0.2, 0.18, 0.46);
    box(steel, x, 2.97, 2.36, 0.56, 0.33, 0.92);
    for (let j = -1; j <= 1; j++) box(lamp, x, 2.965 + j * 0.09, 1.895, 0.47, 0.047, 0.028);
    for (const k of [-1, 1]) pipe(nickel, [x, 2.3, 2.36], [x + k * 0.78, 0.71, 2.36], 0.044);
    box(amber, x, 3.18, 2.36, 0.15, 0.09, 0.15);
  }

  // A low four-wheel service cart parked on the outside of the cable trench.
  box(steel, 2.5, 0.02, -4.38, 6.2, 0.18, 2.5);
  box(carbon, 2.5, 0.43, -4.38, 1.85, 0.31, 1.13);
  box(ceramic, 2.5, 0.72, -4.38, 1.64, 0.32, 1);
  for (const side of [-1, 1]) {
    for (const x of [1.85, 3.15]) {
      const z = -4.38 + side * 0.59;
      pipe(carbon, [x, 0.38, z - 0.11], [x, 0.38, z + 0.11], 0.27);
      pipe(nickel, [x, 0.38, z - 0.13], [x, 0.38, z + 0.13], 0.14);
    }
    box(amber, 1.66, 0.77, -4.38 + side * 0.38, 0.05, 0.07, 0.16);
  }
  pipe(nickel, [2.98, 0.88, -4.38], [2.98, 1.22, -4.38], 0.05);
  box(steel, 2.98, 1.3, -4.38, 0.16, 0.17, 0.43);

  // The retracting arm slides into a sleeve before the stator comes on.
  box(steel, 0.44, 0.95, 2.34, 0.26, 0.43, 1.51);
  box(paint, 0.44, 0.95, 1.61, 0.28, 0.45, 0.084);
  assemble(depot);
  pipe(nickel, [0.44, 0.91, 0.66], [0.44, 0.91, 1.76], 0.063);
  pipe(carbon, [0.44, 1.035, 0.66], [0.44, 1.035, 1.76], 0.04);
  box(steel, 0.44, 0.95, 0.65, 0.19, 0.23, 0.16);
  box(amber, 0.44, 1.045, 0.64, 0.195, 0.017, 0.095);
  assemble(arm);

  // The pad gives way to isolated amber guides. Break up the instancing by
  // kilometre so the whole track doesn't have to draw during a close-up.
  const position = new THREE.Vector3(), normal = new THREE.Vector3(), forward = new THREE.Vector3(), side = new THREE.Vector3();
  for (let start = 0; start < site.meta.length; start += 1000) {
    for (let x = start; x < Math.min(start + 1000, site.meta.length); x += 10) {
      site.trackAt(x, position, normal, forward);
      side.crossVectors(forward, normal).normalize();
      for (const sign of [-1, 1]) {
        move.position.copy(position).addScaledVector(normal, 0.083).addScaledVector(side, sign * 1.12);
        move.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(forward, normal, side));
        move.scale.set(1.75, 0.025, 0.055);
        instance(unit, amber);
        if (x > 0 && x % 500 === 0) {
          move.position.copy(position).addScaledVector(normal, 1).addScaledVector(side, sign * 3.5);
          move.scale.set(0.19, 2.12, 0.19);
          instance(unit, ceramic);
          move.position.addScaledVector(normal, 0.9);
          move.scale.set(0.21, 0.16, 0.21);
          instance(unit, lamp);
        }
      }
    }
    assemble(pad);
  }
  return { pad, arm };
}

// Reflections on the silver radiators and the rails. Keep this off the Moon,
// Earth and sky, which use their actual sunlight and orbital maps.
export function reflectionRig(renderer: THREE.WebGLRenderer) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x242933);
  const shape = new THREE.PlaneGeometry();
  function strip(x: number, y: number, z: number, w: number, h: number, color: number, power: number) {
    const card = new THREE.Mesh(shape, new THREE.MeshBasicMaterial({
      side: THREE.DoubleSide, color: new THREE.Color(color).multiplyScalar(power),
    }));
    card.scale.set(w, h, 1);
    card.position.set(x, y, z);
    card.lookAt(0, 0, 0);
    scene.add(card);
  }
  strip(0, -5, 0, 14, 13, 0xbccada, 0.45);
  strip(5, 2, 4, 5, 2, 0xb5d4ff, 1.55);
  strip(-3, 2, -5, 7, 3, 0xe4edff, 1.8);
  strip(-2, 3, 4, 1, 6, 0xffdda6, 1.8);
  strip(4, 4, -2, 2, 8, 0xffecd4, 1.8);
  strip(0, 5, 0, 9, 4, 0xf6faff, 1.25);
  const generator = new THREE.PMREMGenerator(renderer);
  const probe = generator.fromScene(scene, 0.09, 0.1, 100, { size: 128 });
  generator.dispose();
  shape.dispose();
  for (const card of scene.children) (card as THREE.Mesh<THREE.PlaneGeometry, THREE.Material>).material.dispose();
  return probe;
}
