import * as THREE from 'three';
import { random } from './terrain';

const V = THREE.Vector3;
const tau = Math.PI * 2;

// The landed GLB has the three contact probes bent inward along the ground. The long
// runs are part of the gold and silver trim batches. Keep the short brackets and give
// the lower runs a pivot, so their full length is visible until the tips touch down.
// See scripts/blender/probes/eagle.py, landing_leg, and NASA TN D-6850, p. 8.
export function contactProbes(stage: THREE.Group) {
  const pivotRadius = 8.512556 / 2 - 0.438;
  const length = 1.70688 - Math.hypot(0.188, 0.095, 0.1);
  for (const name of ['descent_eagle_gold', 'descent_eagle_silver']) {
    const mesh = stage.getObjectByName(name);
    if (!(mesh instanceof THREE.Mesh)) continue;
    mesh.updateMatrix();
    const index = mesh.geometry.index;
    const positions = mesh.geometry.attributes.position;
    const center = new V(), v = new V();
    const kept: number[] = [];
    for (let i = 0; i < index.count; i += 3) {
      const a = index.getX(i), b = index.getX(i + 1), c = index.getX(i + 2);
      center.fromBufferAttribute(positions, a).add(v.fromBufferAttribute(positions, b))
        .add(v.fromBufferAttribute(positions, c)).multiplyScalar(1 / 3).applyMatrix4(mesh.matrix);
      if (center.y < 0.064 && Math.hypot(center.x, center.z) < pivotRadius + 0.036) continue;
      kept.push(a, b, c);
    }
    mesh.geometry.setIndex(kept);
  }
  const rods = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.013, 0.013, length, 6),
    new THREE.MeshStandardMaterial({color: 0xf0b454, metalness: 0.65, roughness: 0.38}), 3);
  const tips = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.022, 0.022, length * 0.064, 6),
    new THREE.MeshStandardMaterial({color: 0xd7d2c4, metalness: 0.65, roughness: 0.34}), 3);
  rods.frustumCulled = tips.frustumCulled = false;
  stage.add(rods, tips);
  const up = new V(0, 1, 0);
  const legs = [1, 2, 3].map(k => {
    const a = k * Math.PI / 2;
    const radial = new V(Math.sin(a), 0, Math.cos(a));
    const side = up.clone().cross(radial).multiplyScalar(k === 1 ? -1 : 1);
    const pivot = radial.clone().multiplyScalar(pivotRadius).addScaledVector(side, 0.15).setY(0.033);
    const bend = radial.multiplyScalar(-0.86).addScaledVector(side, 0.51).normalize();
    return {pivot, bend};
  });
  const rod = new THREE.Object3D(), axis = new V();
  return (height: number) => {
    const down = Math.min(height / length, 1);
    legs.forEach(({pivot, bend}, i) => {
      axis.copy(bend).multiplyScalar(Math.sqrt(1 - down * down)).setY(-down);
      rod.quaternion.setFromUnitVectors(up, axis);
      rod.position.copy(pivot).addScaledVector(axis, length / 2);
      rod.updateMatrix();
      rods.setMatrixAt(i, rod.matrix);
      rod.position.copy(pivot).addScaledVector(axis, length * 0.968);
      rod.updateMatrix();
      tips.setMatrixAt(i, rod.matrix);
    });
    rods.instanceMatrix.needsUpdate = tips.instanceMatrix.needsUpdate = true;
  };
}

// A faint expanding exhaust and a light on the nozzle skirt. The visible cue near
// the surface is the regolith being swept away, not a column of airborne smoke.
export function engine(parent: THREE.Group, exit: number, radius: number) {
  const geometry = new THREE.CylinderGeometry(radius, radius * 4.7, 1, 28, 14, true);
  geometry.translate(0, -0.5, 0);
  const positions = geometry.attributes.position;
  const color = new THREE.BufferAttribute(new Float32Array(positions.count * 4), 4);
  for (let i = 0; i < positions.count; i++) {
    const h = -positions.getY(i);
    color.setXYZW(i, 0.76 + 0.24 * h, 0.84 - 0.27 * h, 1 - 0.65 * h, Math.pow(1 - h, 4));
  }
  geometry.setAttribute('color', color);
  const exhaust = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
    vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  }));
  exhaust.position.y = exit;
  const glow = new THREE.PointLight(0xffcc90, 0, radius * 5, 2);
  glow.position.y = exit - 0.16;
  parent.add(exhaust, glow);
  return (power: number, clearance: number) => {
    exhaust.visible = power > 0 && clearance > 0;
    exhaust.scale.y = Math.min(clearance, radius * (6 + power * 6));
    exhaust.material.opacity = 0.17 * power;
    glow.intensity = 3.6 * power;
  };
}

// Apollo video photogrammetry places most ejected dust within 1–3° of the ground.
// https://ntrs.nasa.gov/api/citations/20120000657/downloads/20120000657.pdf
// Two thin sheets carry varying density outwards. Individual streaks use the same
// shallow angles. Their apparent speeds are slowed for the camera.
export function dust(scene: THREE.Scene) {
  const sheets = [0, 1].map(i => {
    const size = 256;
    const data = new Uint8Array(4 * size * size);
    for (let j = 0; j < size; j++) {
      for (let k = 0; k < size; k++) {
        const p = (j * size + k) * 4;
        data[p] = 237; data[p + 1] = 232; data[p + 2] = 215;
        data[p + 3] = 40 + 105 * random(k, i) + 65 * random(k, j >> 4) + 45 * random(k, j);
      }
    }
    const map = new THREE.DataTexture(data, size, size);
    map.magFilter = map.minFilter = THREE.LinearFilter;
    map.wrapS = map.wrapT = THREE.RepeatWrapping;
    map.needsUpdate = true;
    const geo = new THREE.PlaneGeometry(1, 1, 96, 14);
    const {position, uv} = geo.attributes;
    const colors = new THREE.BufferAttribute(new Float32Array(position.count * 4), 4);
    for (let k = 0; k < position.count; k++) {
      const a = tau * uv.getX(k), u = uv.getY(k);
      const r = 0.92 + (17 + 4 * i) * u;
      position.setXYZ(k, r * Math.sin(a), 0.085 + (0.021 + 0.026 * i) * r, r * Math.cos(a));
      const streak = 0.74 + 0.18 * Math.sin(13 * a + i) + 0.08 * Math.cos(21 * a);
      colors.setXYZW(k, 1, 1, 1, streak * THREE.MathUtils.smoothstep(u, 0, 0.19) * (1 - u));
    }
    geo.setAttribute('color', colors);
    const sheet = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({
      map, vertexColors: true, side: THREE.DoubleSide, transparent: true, depthWrite: false, forceSinglePass: true,
    }));
    scene.add(sheet);
    return sheet;
  });

  const count = 480;
  const trails = new THREE.BufferGeometry();
  const positions = new THREE.BufferAttribute(new Float32Array(6 * count), 3).setUsage(THREE.DynamicDrawUsage);
  trails.setAttribute('position', positions);
  const lines = new THREE.LineSegments(trails, new THREE.LineBasicMaterial({color: 0xf7eddf, transparent: true, depthWrite: false}));
  lines.frustumCulled = false;
  scene.add(lines);
  const particles = Array.from({length: count}, (_, i) => {
    const a = tau * random(i, 38);
    return {
      x: Math.sin(a), z: Math.cos(a), slope: 0.018 + 0.039 * random(i, 31),
      speed: 0.87 + 1.5 * random(i, 32), start: random(i, 69), length: 0.12 + 0.83 * random(i, 37),
    };
  });
  return (t: number, location: THREE.Vector3, amount: number) => {
    lines.visible = amount > 0;
    lines.position.set(location.x, 0, location.z);
    sheets.forEach((sheet, i) => {
      sheet.visible = amount > 0;
      sheet.position.copy(lines.position);
      sheet.material.opacity = 0.75 * amount;
      sheet.material.map!.offset.y = -t * (1.5 - 0.6 * i);
    });
    if (!lines.visible) return;
    lines.material.opacity = 0.32 * amount;
    particles.forEach(({x, z, start, speed, slope, length}, i) => {
      const r = 1.3 + 16 * ((t * speed + start) % 1);
      const end = r + length;
      positions.setXYZ(i * 2, x * r, 0.12 + r * slope, z * r);
      positions.setXYZ(i * 2 + 1, x * end, 0.12 + end * slope, z * end);
    });
    positions.needsUpdate = true;
  };
}
