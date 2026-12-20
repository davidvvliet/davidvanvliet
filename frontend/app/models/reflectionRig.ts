import * as THREE from "three";

// Shared studio reflections for metallic surfaces. No HDR download.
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
