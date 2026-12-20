import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import type { SceneExtension, SceneHandles } from "../../components/SolarSystem";
import { moonSceneQuaternion, SCENE_FROM_FIXED } from "../../components/moonOrientation";
import { groupOf, blenderSize, m2 } from "../parts";
import { Site, terrainGeometry, terrainTiles, surfaceOf, regolithTexture, trackGeometry, trackTexture, SINK } from "./ground";
import { buildPad } from "./pad";
import { reflectionRig } from "../reflectionRig";
import {
  R, GM, R_A, ACC, V, TRACK, T_SHOT, DV, BURN_S, HALF_S, PERIOD_MIN, PREP, SLOW, BURN, ROLL, AFTER,
  P_COAST, P_BURN, P_REVEAL, P_ACT, TOTAL, T_IN, RAMP, RATE, missionSeconds, sledStation,
} from "./flight";

// Altair Aether's launch, placed into the site's solar-system scene: the Sun, the Earth, the Moon and the
// stars are that scene's own, on the launch date. This adds the ground around the track (fixed to the
// Moon, turning with it), the craft and its flight, the lights, and the camera's shots.
// The numbers are the spec's (scripts/blender/specs/aether.json): a flat shot off a 12.0 km track at
// 14 g reaches 1.815 km/s; half an orbit later, 700 km up over the north pole, the 20 N engine burns
// 124.3 m/s to make the orbit circular at 700 km (polar, one plane of a constellation); then the wings unfold.
const R_P = R_A;  // the burn lifts the low point to make a circular orbit
const NOTE = 4;

// Sled parts leave the craft at the track's end; the model's own short rails are replaced by the long track.
const MODEL_TRACK = ["rail0", "rail1", "stator"];
const RAIL_TOP = 0.19;                   // ground.ts trackGeometry: the rails' top above the bed

type Hinge = { node: THREE.Object3D; axis: THREE.Vector3; rest: THREE.Quaternion; restDeg: number };
/** The orbit inset: the craft in the orbit frame (metres, x along the motion at the low point, y up
 * through the high point) and the current orbit's low-point radius. */
export type OrbitInset = { x: number; y: number; rp: number; target: number; moon: number; ra: number };
/** The part under the pointer, else the focused one: its name and size, as the models viewer labels it. */
export type PartLabel = { name: string; size: string } | null;
export type LaunchUi = { phase: string; caption: string; readout: string; orbit?: OrbitInset;
  /** A note shown where a hovered label goes (the clock's rate changing). */
  note?: string };

const ease = (u: number) => { const c = Math.min(1, Math.max(0, u)); return c * c * (3 - 2 * c); };
const shot = { a: (R + R_A) / 2, e: (R_A - R) / (R_A + R) };
const target = { a: (R_P + R_A) / 2, e: (R_A - R_P) / (R_A + R_P) };
// Orbit frame: periselene (the track's end) at -y, moving +x, so the high point is over the north pole.
const orbitPoint = (o: { a: number; e: number }, nu: number) => {
  const r = (o.a * (1 - o.e * o.e)) / (1 + o.e * Math.cos(nu));
  return new THREE.Vector3(r * Math.sin(nu), -r * Math.cos(nu), 0);
};
const trueAnomaly = (M: number, e: number) => {
  let E = M + e * Math.sin(M);
  for (let i = 0; i < 12; i++) E -= (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E));
  return 2 * Math.atan2(Math.sqrt(1 + e) * Math.sin(E / 2), Math.sqrt(1 - e) * Math.cos(E / 2));
};
const km = (m: number) => Math.round(m / 1000).toLocaleString("en-US");
// The craft's velocity direction on an orbit at true anomaly nu (orbit frame).
const orbitTangent = (o: { a: number; e: number }, nu: number, out: THREE.Vector3) =>
  out.copy(orbitPoint(o, nu + 1e-5)).sub(orbitPoint(o, nu)).normalize();
const utc = (jd: number) => new Date((jd - 2440587.5) * 86400e3).toISOString().slice(0, 16).replace("T", " ");


const CAP = THREE.MathUtils.degToRad(15);   // the polar caps reach 15° from each pole
/** A grid on the Moon's sphere (in the sphere mesh's frame: body-fixed x, z, -y), from colatitude c0 to c1 with
 * `rows` rings of `seg` segments; uv(colat, lon) gives each vertex's texture coordinates. Faces point outward. */
function sphereGrid(radius: number, c0: number, c1: number, rows: number, seg: number,
  uv: (colat: number, lon: number) => [number, number]) {
  const pos: number[] = [], nrm: number[] = [], uvs: number[] = [], idx: number[] = [];
  for (let k = 0; k <= rows; k++) {
    const colat = c0 + ((c1 - c0) * k) / rows, lat = Math.PI / 2 - colat;
    for (let j = 0; j <= seg; j++) {
      const lon = (2 * Math.PI * j) / seg - Math.PI;   // as SphereGeometry: u = 0 at longitude -180°
      const x = Math.cos(lat) * Math.cos(lon), y = Math.cos(lat) * Math.sin(lon), z = Math.sin(lat);
      nrm.push(x, z, -y); pos.push(x * radius, z * radius, -y * radius); uvs.push(...uv(colat, lon));
    }
  }
  for (let k = 0; k < rows; k++) for (let j = 0; j < seg; j++) {
    const a = k * (seg + 1) + j, b = a + seg + 1;
    idx.push(a, b, a + 1, b, b + 1, a + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(nrm, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  g.setIndex(idx);
  return g;
}

/** A frame given in the Moon's body-fixed axes (metres), as a matrix in a Moon-aligned scene object. */
function frameMatrix(origin: number[], ax: number[], ay: number[], az: number[], unitsPerM: number) {
  const v = (a: number[]) => new THREE.Vector3(a[0], a[1], a[2]).applyMatrix4(SCENE_FROM_FIXED);
  const m = new THREE.Matrix4().makeBasis(v(ax), v(ay), v(az));
  m.scale(new THREE.Vector3(unitsPerM, unitsPerM, unitsPerM));
  const o = v(origin).multiplyScalar(unitsPerM);
  return m.setPosition(o);
}

export type AetherLaunch = SceneExtension & {
  start(from?: number): void;
  pause(paused: boolean): void;
};

function disposeMeshes(object: THREE.Object3D) {
  const textures = new Set<THREE.Texture>();
  object.traverse((node) => {
    if (!(node instanceof THREE.Mesh)) return;
    if (node instanceof THREE.InstancedMesh) node.dispose();
    node.geometry.dispose();
    for (const m of Array.isArray(node.material) ? node.material : [node.material]) {
      for (const value of Object.values(m)) if (value instanceof THREE.Texture) textures.add(value);
      m.dispose();
    }
  });
  textures.forEach((t) => t.dispose());
}

const Y = new THREE.Vector3(0, 1, 0);
const ZERO = new THREE.Vector3();
// As the models viewer (ModelsDashboard.tsx): the hover tint, and the others' opacity while a part is focused.
const HIGHLIGHT = new THREE.Color("#1d4f66");
const FADED = 0.12, HOVER_FADED = 0.35;
const X_AXIS = new THREE.Vector3(1, 0, 0);
function setUp(camera: THREE.Camera, controls: SceneHandles["controls"], up: THREE.Vector3) {
  camera.up.copy(up);
  const c = controls as unknown as { _quat: THREE.Quaternion; _quatInverse: THREE.Quaternion };
  c._quat.setFromUnitVectors(camera.up, Y);
  c._quatInverse.copy(c._quat).invert();
}

// The 20 N engine's exhaust. Hydrazine's decomposed gas is nearly clear, so the plume is faint: a bright core
// out of the 33 mm nozzle (ArianeGroup 20N: "Nozzle end diameter 33 mm", area ratio 60) spreading into a wide
// haze, as gas does into vacuum, flickering. The catalyst bed behind the throat runs above 600 °C ("At higher
// temperatures (typically above 600°C) a thermal equilibrium is reached across the complete catalyst bed"), so it
// glows a dull red that builds through the burn and fades after it. Craft frame: the nozzle exit at x = 0.055 m.
const NOZZLE_X = 0.055, NOZZLE_R = 0.0165;
const PLUME_VERT = `
  varying float vAlong; varying vec3 vN; varying vec3 vV; varying float vAngle;
  void main() {
    vAlong = uv.y; vAngle = uv.x * 6.2832;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vN = normalMatrix * normal; vV = -mv.xyz;
    gl_Position = projectionMatrix * mv;
  }`;
const PLUME_FRAG = `
  uniform float uK; uniform float uTime; uniform vec3 uColor; uniform float uFall; uniform float uEdge;
  varying float vAlong; varying vec3 vN; varying vec3 vV; varying float vAngle;
  float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
  float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.0), f.x), f.y); }
  void main() {
    float edge = pow(abs(dot(normalize(vN), normalize(vV))), uEdge);           // soft at the silhouette
    float fall = pow(1.0 - vAlong, uFall);                                       // fading downstream
    float flick = 0.75 + 0.5 * noise(vec2(vAlong * 9.0 - uTime * 14.0, vAngle * 1.5));
    vec3 c = uColor * uK * edge * fall * flick;
    gl_FragColor = vec4(c, max(c.r, max(c.g, c.b)));
  }`;
// Light added, with the canvas's alpha raised only as much as the light is bright: the canvas is
// transparent over the page, so alpha 1 shows the plume's dark parts as a black cone, and alpha 0
// makes the browser drop the light altogether.
const GLOW = {
  blending: THREE.CustomBlending, blendEquation: THREE.AddEquation,
  blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor,
  blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor,
} as const;
function makePlume() {
  const group = new THREE.Group();
  const layer = (rFar: number, len: number, colour: string, fall: number, edgePow: number) => {
    const mat = new THREE.ShaderMaterial({
      uniforms: { uK: { value: 0 }, uTime: { value: 0 }, uColor: { value: new THREE.Color(colour) }, uFall: { value: fall }, uEdge: { value: edgePow } },
      vertexShader: PLUME_VERT, fragmentShader: PLUME_FRAG,
      transparent: true, depthWrite: false, side: THREE.DoubleSide, ...GLOW,
    });
    // A cylinder from the nozzle's 33 mm exit (bottom) to rFar, turned to run back along -x.
    const m = new THREE.Mesh(new THREE.CylinderGeometry(rFar, NOZZLE_R, len, 48, 1, true), mat);
    m.rotation.z = Math.PI / 2; m.position.x = NOZZLE_X - len / 2;
    group.add(m);
    return mat;
  };
  const core = layer(0.07, 0.55, "#e8f0ff", 2.5, 1.2);    // the dense jet just out of the nozzle
  const haze = layer(0.45, 1.6, "#7f9cc8", 1.8, 2.0);      // the gas spreading wide into vacuum
  const bed = new THREE.Mesh(new THREE.CylinderGeometry(0.0118, 0.0118, 0.07, 24, 1, true),
    new THREE.MeshBasicMaterial({ color: "#ff4a14", transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending }));
  bed.rotation.z = Math.PI / 2; bed.position.x = 0.165;    // the catalyst bed, between the valve and the throat
  group.add(bed);
  return {
    group,
    update(t: number) {
      // On in a third of a second, off in half; the bed heats over the burn and cools over 4 s after it.
      const k = Math.min(ease((t - P_BURN) / 0.3), 1 - ease((t - P_REVEAL) / 0.5));
      const heat = ease((t - P_BURN) / BURN) * (1 - ease((t - P_REVEAL) / 4));
      for (const [mat, s] of [[core, 1.2], [haze, 0.4]] as const) { mat.uniforms.uK.value = k * s; mat.uniforms.uTime.value = t; }
      (bed.material as THREE.MeshBasicMaterial).opacity = 0.7 * heat;
      group.visible = k > 0 || heat > 0;
    },
  };
}

export function aetherLaunch(site: Site, bin: ArrayBuffer, on: { ui(u: LaunchUi): void; done(): void; ready(): void; error(): void; part(p: PartLabel): void }): AetherLaunch {
  const JD0 = site.meta.jd;
  if (Math.abs(site.meta.length - TRACK) > 1e-4 || site.meta.R !== R) throw new Error("Inconsistent launch data");
  let startAt: number | null = null, pausedAt: number | null = null;
  let loaded = false, drawn = false, ready = false;
  const sceneTime = () => startAt === null ? -PREP : (pausedAt ?? performance.now() / 1000) - startAt;

  // The craft (filled in when the model arrives), the sled, the wing hinges.
  const craft = new THREE.Group(), sled = new THREE.Group(), model = new THREE.Group();
  craft.add(model);
  let hinges: Hinge[][] = [];
  const catches: { mesh: THREE.Mesh; rest: THREE.Vector3; travel: THREE.Vector3 }[] = [];
  let lift = RAIL_TOP + 0.603;
  const plume = makePlume();
  craft.add(plume.group);

  const regolith = regolithTexture();
  const ground = terrainGeometry(site, bin);
  const groundY = surfaceOf(site, ground);
  const terrain = terrainTiles(site, ground, new THREE.MeshLambertMaterial({
    color: "#a4a4a7", map: regolith, vertexColors: true, shadowSide: THREE.DoubleSide,
    emissive: "#343744", emissiveMap: regolith,
  }));
  const end = site.meta.profile.s[site.meta.profile.s.length - 1];
  const track = new THREE.Mesh(trackGeometry(site, -12, end + 2),
    new THREE.MeshStandardMaterial({ map: trackTexture(), metalness: 0.38, roughness: 0.49 }));
  track.receiveShadow = track.castShadow = true;
  const { pad, arm } = buildPad(site);

  // Frames: the launch frame turns with the Moon; the orbit frame is the body-fixed frame at the launch,
  // held still in space (it rides with the Moon's centre).
  const launchFrame = new THREE.Group(), orbitFrame = new THREE.Group();
  launchFrame.matrixAutoUpdate = false; orbitFrame.matrixAutoUpdate = false;
  const launchSet = new THREE.Group();
  launchSet.add(terrain, track, pad);
  launchFrame.add(launchSet, craft, sled);

  // Light: the Sun (with the terrain's and the craft's shadows) and the Earth's glow, both from where they are.
  const sunLight = new THREE.DirectionalLight("#ffffff", 2.2);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.set(2048, 2048);
  sunLight.shadow.bias = -0.000001; sunLight.shadow.normalBias = 0.04;
  // The shadow box is in metres: the scene is drawn in metres around the camera (SolarSystem's renderRelative).
  Object.assign(sunLight.shadow.camera, { left: -8, right: 8, top: 8, bottom: -8, near: 1, far: 60000 });
  sunLight.shadow.camera.updateProjectionMatrix();
  const earthshine = new THREE.DirectionalLight("#cfdcff", 0.1);
  // Short-range keys light the vehicle without changing the day/night boundary
  // of either globe. The camera-relative renderer uses metres during the draw.
  const fill = new THREE.PointLight("#d2e2ff", 29, 11);
  const edge = new THREE.PointLight("#ffefe3", 31, 11);
  let probe: THREE.WebGLRenderTarget | null = null;
  const illuminate = (object: THREE.Object3D) => object.traverse((m) => {
    if (!(m instanceof THREE.Mesh)) return;
    for (const material of Array.isArray(m.material) ? m.material : [m.material]) {
      if (material instanceof THREE.MeshStandardMaterial && probe) {
        material.envMap = probe.texture;
        material.envMapIntensity = 0.76;
        material.needsUpdate = true;
      }
    }
  });
  // The Earth as a sunlit globe (the main page draws it as a wireframe with outlines): Solar System Scope's
  // Earth day map (https://www.solarsystemscope.com/textures/, 8k_earth_daymap.jpg, CC BY 4.0),
  // with clouds taken from NASA SVS 3615 (https://svs.gsfc.nasa.gov/3615/; scripts/aether/earth_clouds.py), 2048 x 1024.
  // Equirectangular; a sphere puts its middle (longitude 0) on +x, the globe on -x.
  const earthTex = new THREE.TextureLoader().load("/models/aether-launch/earth.jpg");
  earthTex.colorSpace = THREE.SRGBColorSpace;
  let earthGlobe: THREE.Mesh | null = null;
  const hiddenOnGlobe: THREE.Object3D[] = [];

  let h0: SceneHandles | null = null;
  let loadOrbitMaps: (() => void) | null = null;
  let unitsPerM = 1;
  let saved: { geometry: THREE.BufferGeometry; material: THREE.Material | THREE.Material[]; ambient: number; shadows: boolean } | null = null;
  let litMoon: THREE.MeshStandardMaterial | null = null, sunkMoon: THREE.BufferGeometry | null = null;
  const moonMaps: THREE.Texture[] = [];
  const caps: THREE.Mesh[] = [];

  // Camera shots. Each opens on its planned view; once the viewer turns or zooms, only the point the
  // camera circles follows the craft (the camera moves with it), so their angle and zoom stay.
  let touched = false, done = false, lastUi = "", placed = false, followed = false;
  const offLocal = new THREE.Vector3();
  // While it flies, the camera is our own, not OrbitControls': its turn is kept as a rotation in the flight
  // frame (forward, away from the Moon, left) and its distance from the point it circles, in metres.
  // Dragging sideways turns about "away from the Moon", up and down about the camera's own sideways axis,
  // so the view passes straight up or down smoothly (OrbitControls' two angles break at the poles).
  const view = new THREE.Quaternion(), qB = new THREE.Quaternion(), qd = new THREE.Quaternion(), mL = new THREE.Matrix4();
  let viewDist = 11.3;
  const pointers = new Map<number, { x: number; y: number }>();
  let pinch = 0;
  // Parts, grouped as the models viewer groups them (the assembly each was built in). Hovering one tints it;
  // clicking one flies the camera to it, the rest turning see-through, at any moment of the launch.
  // Each mesh gets its own materials, so a tint or fade stays on its part.
  const parts = new Map<string, THREE.Mesh[]>(), partSize = new Map<string, THREE.Vector3>(), partBoxes = new Map<string, THREE.Box3>();
  let hoverPart: string | null = null, focusPart: string | null = null;
  // A part let go while the camera is inside the craft (looking at it through the see-through rest): the rest
  // stays see-through until the camera is out, or the hull, solid again, would hide the whole craft from inside.
  let ghost: string | null = null;
  // Inside the hull: the camera within any piece of the structure (decks, side panels, cone), each tested in its
  // own frame, so the box is the drum's and not the whole craft's (the wings would make that metres wide).
  const lp = new THREE.Vector3();
  const insideHull = (p: THREE.Vector3) => (parts.get("structure") ?? []).some((m) => {
    if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
    return m.geometry.boundingBox!.containsPoint(m.worldToLocal(lp.copy(p)));
  });
  let focusK = 0;            // 0: the camera circles the chase point; 1: the focused part's centre
  let framed = true;         // the fly-in to a part's framing distance is done (or the viewer zoomed)
  let homing = false;        // flying back to the chase view after a part was let go
  let movedAt = 0;           // when the viewer last turned or zoomed the camera (s); 3 s later it goes back to the chase view
  let padHoming = false;     // the same, on the pad before launch (OrbitControls)
  const partBox = new THREE.Box3(), pb = new THREE.Box3(), pc = new THREE.Vector3(), planned = new THREE.Quaternion();
  let padAspect = 0;
  const padTarget = new THREE.Vector3();
  const mats = (m: THREE.Mesh) => (Array.isArray(m.material) ? m.material : [m.material]) as THREE.MeshStandardMaterial[];
  const restyle = () => {
    for (const [g, ms] of parts) for (const m of ms) for (const mat of mats(m)) {
      const u = mat.userData;
      if (u.restOpacity === undefined) { u.restOpacity = mat.opacity; u.restTransparent = mat.transparent; u.rest = mat.emissive?.clone(); }
      const keep = focusPart ?? ghost;
      const fade = !!keep && g !== keep;
      mat.transparent = fade || u.restTransparent;
      mat.opacity = fade ? (g === hoverPart ? HOVER_FADED : FADED) : u.restOpacity;
      mat.depthWrite = !fade;
      mat.needsUpdate = true;
      if (mat.emissive && u.rest) mat.emissive.copy(g === hoverPart ? HIGHLIGHT : u.rest);
    }
    const g = hoverPart ?? focusPart, size = g ? partSize.get(g) : undefined;
    on.part?.(g && size ? { name: g.replace(/_/g, " "), size: blenderSize(size).map(m2).join(" × ") } : null);
  };
  const shown = (o: THREE.Object3D | null) => { for (; o; o = o.parent) if (!o.visible) return false; return true; };
  // The part under the ray: while one is focused (the rest see-through), it wins anywhere along the ray.
  const pick = (ray: THREE.Raycaster) => {
    const groups = ray.intersectObjects([model, sled], true)
      .filter((i) => typeof i.object.userData.part === "string" && shown(i.object)).map((i) => i.object.userData.part as string);
    return focusPart && groups.includes(focusPart) ? focusPart : groups[0] ?? null;
  };
  const partCentre = (g: string, out: THREE.Vector3) => {
    partBox.makeEmpty();
    for (const m of parts.get(g) ?? []) partBox.union(pb.setFromObject(m));
    return partBox.getCenter(out);
  };
  const focusOn = (g: string) => {
    focusPart = g; ghost = null; framed = false; homing = padHoming = false; aimView = null;
    if (startAt !== null) touched = true;      // keep the current direction; only the point circled moves
    restyle();
  };
  const letGo = () => {
    if (!focusPart) return;
    ghost = focusPart; focusPart = null; framed = true;
    if (startAt !== null) homing = true; else padHoming = true;
    restyle();
  };
  const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") letGo(); };
  const lookQuat = (dirLocal: THREE.Vector3, out: THREE.Quaternion) =>
    out.setFromRotationMatrix(mL.lookAt(dirLocal, ZERO, Y));   // the camera at dirLocal, looking at the centre
  // A clicked star: the camera swings round the craft until the star stands just above it, and
  // stays so until the viewer turns the view.
  let aimView: THREE.Vector3 | null = null, aimT0 = 0, loads = 0;
  const aimFrom = new THREE.Vector3(), aimQ = new THREE.Quaternion(), aimQk = new THREE.Quaternion();
  const grab = () => { movedAt = performance.now() / 1000; touched = true; aimView = null; framed = true; padHoming = false; };
  const tmp = new THREE.Vector3(), q = new THREE.Quaternion();
  const v = { pos: new THREE.Vector3(), up: new THREE.Vector3(), fwd: new THREE.Vector3(), side: new THREE.Vector3(),
    sun: new THREE.Vector3(), m: new THREE.Matrix4(), cw: new THREE.Vector3(), ew: new THREE.Vector3(),
    up2: new THREE.Vector3(), fwd2: new THREE.Vector3(), side2: new THREE.Vector3(), m2: new THREE.Matrix4(),
    bx: new THREE.Vector3(), by: new THREE.Vector3(), bz: new THREE.Vector3(), b: new THREE.Matrix4(), binv: new THREE.Matrix4(),
    off: new THREE.Vector3() };

  const flying = () => startAt !== null && !!h0;
  const zoom = (f: number) => { movedAt = performance.now() / 1000; viewDist = THREE.MathUtils.clamp(viewDist * f, 0.05, 2e8); touched = true; framed = true; homing = false; };
  const onDown = (e: PointerEvent) => {
    if (!flying()) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch = Math.hypot(a.x - b.x, a.y - b.y); }
  };
  const onMove = (e: PointerEvent) => {
    const p = pointers.get(e.pointerId);
    if (!p || !flying()) return;
    const dx = e.clientX - p.x, dy = e.clientY - p.y;
    p.x = e.clientX; p.y = e.clientY;
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      if (pinch > 0 && d > 0) zoom(pinch / d);
      pinch = d;
      return;
    }
    if (!dx && !dy) return;
    touched = true; aimView = null; homing = false; movedAt = performance.now() / 1000;
    // As OrbitControls: a drag across the canvas's height turns the view a full circle.
    const k = (2 * Math.PI) / h0!.renderer.domElement.clientHeight;
    view.premultiply(qd.setFromAxisAngle(Y, -dx * k));           // about "away from the Moon"
    view.multiply(qd.setFromAxisAngle(X_AXIS, -dy * k));         // about the camera's own sideways axis
  };
  const onUp = (e: PointerEvent) => { pointers.delete(e.pointerId); pinch = 0; };
  const onWheel = (e: WheelEvent) => {
    if (!flying()) return;
    e.preventDefault();
    zoom(Math.exp(e.deltaY * 0.001));
  };

  return {
    pause(paused) {
      if (startAt === null) return;
      if (paused) pausedAt ??= performance.now() / 1000;
      else if (pausedAt !== null) { startAt += performance.now() / 1000 - pausedAt; pausedAt = null; }
    },

    start(from = -PREP) {
      if (!ready) return;
      if (startAt !== null || from > -PREP) {
        focusPart = hoverPart = ghost = null;
        focusK = 0;
        restyle();
      }
      loadOrbitMaps?.();
      loadOrbitMaps = null;
      startAt = performance.now() / 1000 - from;
      pausedAt = null; followed = false; touched = false; done = false;
      homing = padHoming = false; aimView = null; lastUi = "";
      if (h0) h0.controls.enabled = false;              // the flight camera takes over (see `view`)
    },

    init(h) {
      h0 = h;
      unitsPerM = h.unitsPerKm / 1000;
      const { renderer, moon, controls } = h;
      // Avoid rendering millions of extra pixels on high-density phones.
      renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
      saved = { geometry: moon.geometry, material: moon.material, ambient: h.ambient.intensity, shadows: renderer.shadowMap.enabled };
      // The Moon lit by the Sun, and sunk a little below the lowest ground here, so its sphere never
      // shows through the terrain; the terrain's edges come down to meet it.
      const map = (moon.material as THREE.MeshBasicMaterial).map;
      litMoon = new THREE.MeshStandardMaterial({ map, roughness: 1, metalness: 0 });
      moon.material = litMoon;
      sunkMoon = new THREE.SphereGeometry(h.moonRadius * (R + SINK) / R, 256, 128);
      moon.geometry = sunkMoon;
      // Up close the main page's 2k map is a blur: here an 8k colour map and a relief (normal) map, and the poles
      // as separate caps with their own top-down (polar stereographic) maps, so they don't pinch. NASA's Scientific
      // Visualization Studio, CGI Moon Kit (https://svs.gsfc.nasa.gov/4720/): the LROC colour map, and normals
      // computed from its LOLA elevation map (16 px/deg, km above 1737.4 km). Swapped in once all have arrived.
      const mat = litMoon, aniso = renderer.capabilities.getMaxAnisotropy();
      const loader = new THREE.TextureLoader();
      const names = ["moon-8k", "moon-normal", "moon-cap-n", "moon-cap-n-normal", "moon-cap-s", "moon-cap-s-normal"];
      // The 8k colour, normal and polar maps cost about 276 MiB with mipmaps.
      // Keep the existing 2k Moon on phones and constrained GPUs. The optional
      // set is only requested once the flight has actually started.
      const small = matchMedia("(pointer: coarse), (max-width: 768px)").matches;
      const memory = (navigator as Navigator & { deviceMemory?: number }).deviceMemory;
      if (!small && renderer.capabilities.maxTextureSize >= 8192 && (memory ?? 8) > 4)
        loadOrbitMaps = () => Promise.all(names.map((n) =>
        loader.loadAsync(`/models/aether-launch/${n}.jpg`).catch(() => null))).then((images) => {
        const tex = images.filter((t): t is THREE.Texture => !!t);
        if (tex.length !== names.length) { tex.forEach((t) => t.dispose()); return; }
        if (litMoon !== mat) { tex.forEach((t) => t.dispose()); return; }
        tex.forEach((t, i) => { t.anisotropy = aniso; if (i % 2 === 0) t.colorSpace = THREE.SRGBColorSpace; });
        moonMaps.push(...tex);
        mat.map = tex[0]; mat.normalMap = tex[1]; mat.needsUpdate = true;
        const r = h.moonRadius * (R + SINK) / R, seg = 256;
        const band = sphereGrid(r, CAP, Math.PI - CAP, 107, seg, (c, lon) => [(lon + Math.PI) / (2 * Math.PI), 1 - c / Math.PI]);
        // Caps: image x along body-fixed +x, image up along +y, out to the cap's edge (tan(colat / 2) scales the plane).
        const capUv = (c: number, lon: number): [number, number] => {
          const q = Math.tan(c / 2) / Math.tan(CAP / 2);
          return [0.5 + 0.5 * q * Math.cos(lon), 0.5 + 0.5 * q * Math.sin(lon)];
        };
        const north = sphereGrid(r, 0, CAP, 40, seg, capUv);
        const south = sphereGrid(r, Math.PI - CAP, Math.PI, 40, seg, (c, lon) => capUv(Math.PI - c, lon));
        sunkMoon?.dispose(); sunkMoon = band; moon.geometry = band;
        for (const [g, m, n] of [[north, tex[2], tex[3]], [south, tex[4], tex[5]]] as const) {
          const cap = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map: m, normalMap: n, roughness: 1, metalness: 0 }));
          caps.push(cap); moon.add(cap);
        }
      });
      h.ambient.intensity = 0.03;
      h.showOrbits(false);   // the planets' rings would cross the sky from the ground
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;

      launchFrame.matrix.copy(frameMatrix(site.origin, site.ex, site.ey, site.ez, unitsPerM));
      moon.add(launchFrame);
      orbitFrame.matrix.copy(frameMatrix([0, 0, 0], site.ox, site.oy, site.oz, unitsPerM))
        // Body-fixed at the moment the craft leaves the track, so the hand-over from the turning ground is seamless.
        .premultiply(new THREE.Matrix4().makeRotationFromQuaternion(moonSceneQuaternion(JD0 + T_SHOT / 86400)));
      h.moonFrame.add(orbitFrame);
      probe = reflectionRig(renderer);
      illuminate(pad); illuminate(track);
      h.scene.add(sunLight, sunLight.target, earthshine, earthshine.target, fill, edge);
      earthGlobe = new THREE.Mesh(new THREE.SphereGeometry(h.earthRadius, 96, 48), new THREE.MeshLambertMaterial({ map: earthTex }));
      earthGlobe.rotation.y = Math.PI;
      h.globe.add(earthGlobe);

      const load = ++loads;   // a later init (React's dev double mount) supersedes this load
      new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).load("/models/aether.glb", (gltf) => {
        if (load !== loads) { disposeMeshes(gltf.scene); return; }
        const root = gltf.scene;
        root.updateMatrixWorld(true);
        // The model's own rail tops, so the shoes sit on the long track's rails.
        const rails = new THREE.Box3();
        for (const n of ["rail0", "rail1"]) { const o = root.getObjectByName(n); if (o) rails.union(new THREE.Box3().setFromObject(o)); }
        lift = RAIL_TOP - (rails.isEmpty() ? -0.53 : rails.max.y);
        // Parts and their sizes, in the model's own metres (before the sled is split off).
        parts.clear(); partSize.clear(); partBoxes.clear();
        root.traverse((o) => {
          const m = o as THREE.Mesh;
          if (!m.isMesh) return;
          const g = groupOf(m, root);
          if (g === "track") return;               // the model's own short rails, hidden here
          m.material = Array.isArray(m.material) ? m.material.map((x) => x.clone()) : m.material.clone();
          m.userData.part = g;
          parts.set(g, [...(parts.get(g) ?? []), m]);
          partBoxes.set(g, (partBoxes.get(g) ?? new THREE.Box3()).union(new THREE.Box3().setFromObject(m)));
        });
        // The four launch locks are placeholders in the Blender design. Show
        // them withdrawing into the upper sloping panels before the yokes lift.
        for (const mesh of parts.get("hold_downs") ?? []) {
          const travel = new THREE.Vector3(0, -0.5, -Math.sign(mesh.position.z) * Math.sqrt(0.75)).multiplyScalar(0.036);
          catches.push({ mesh, rest: mesh.position.clone(), travel });
        }
        for (const [g, b] of partBoxes) partSize.set(g, b.getSize(new THREE.Vector3()));
        // Split the sled off in the model's own space (a group not yet in the scene), then hang it on the track.
        const sledParts = new THREE.Group();
        // Sled guides and fasteners follow the same assembly as the pusher.
        // Use the authoring tags, as the clearance check does.
        for (const mesh of parts.get("sled") ?? []) sledParts.attach(mesh);
        sled.add(sledParts);
        for (const n of MODEL_TRACK) { const o = root.getObjectByName(n); if (o) o.visible = false; }
        const byName = new Map<string, Hinge>();
        root.traverse((o) => {
          if ((o as THREE.Mesh).isMesh) o.castShadow = o.receiveShadow = true;
          const u = o.userData;
          if (!Array.isArray(u.joint_axis)) return;
          byName.set(o.name, { node: o, axis: new THREE.Vector3(u.joint_axis[0], u.joint_axis[2], -u.joint_axis[1]).normalize(),
            rest: o.quaternion.clone(), restDeg: typeof u.angle_deg === "number" ? u.angle_deg : 0 });
        });
        sled.traverse((o) => { if ((o as THREE.Mesh).isMesh) o.castShadow = o.receiveShadow = true; });
        // Unfolding order: the yoke, the first panel, then the others outward.
        const order = (s: string) => [`yoke_${s}_j`, ...[0, 1, 2, 3, 4].map((n) => `panel_${s}${n}_j`)];
        const left = order("l"), right = order("r");
        hinges = left.map((n, i) => [byName.get(n), byName.get(right[i])].filter((x): x is Hinge => !!x));
        model.add(root);
        illuminate(model); illuminate(sled);
        loaded = true;
      }, undefined, () => { if (load === loads) on.error(); });

      controls.addEventListener("start", grab);
      controls.minDistance = 0.05 * unitsPerM; controls.maxDistance = 2e8 * unitsPerM;
      const el = h.renderer.domElement;
      el.addEventListener("pointerdown", onDown); el.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp); window.addEventListener("pointercancel", onUp);
      el.addEventListener("wheel", onWheel, { passive: false });
      window.addEventListener("keydown", onKey);
    },

    clock() {
      return JD0 + missionSeconds(sceneTime()) / 86400;
    },

    frame(h, jd, dt) {
      const { camera, controls } = h;
      // Only the textured Earth: the wireframe, outlines and dots (some added later, as they load) stay hidden.
      for (const c of h.globe.children) if (c !== earthGlobe && c.visible) { c.visible = false; hiddenOnGlobe.push(c); }
      if (loaded && !ready) {
        if (drawn) {
          ready = true;
          on.ready();
        }
        drawn = true;
      }
      const running = startAt !== null;
      const t = sceneTime(), progress = missionSeconds(t);
      const onTrack = t < T_SHOT;
      plume.update(t);
      arm.position.z = 0.99 * ease((t + PREP) / 1.25);
      // Give the camera back before a selected sled recedes by kilometres.
      if (t > T_SHOT + 0.4 && focusPart === "sled") {
        focusPart = null;
        focusK = 0; homing = true;
        restyle();
      }
      sled.visible = t < P_COAST + 2;
      if (onTrack && craft.parent !== launchFrame) launchFrame.add(craft);
      if (!onTrack && craft.parent !== orbitFrame) orbitFrame.add(craft);
      launchFrame.updateWorldMatrix(true, false);
      orbitFrame.updateWorldMatrix(true, false);
      const frame = onTrack ? launchFrame : orbitFrame;
      const portrait = Math.max(1, 0.83 / camera.aspect);
      if (!placed || (!running && !touched && !focusPart && !padHoming && padAspect !== camera.aspect)) {
        placed = true; padAspect = camera.aspect;
        setUp(camera, controls, tmp.setFromMatrixColumn(launchFrame.matrixWorld, 1).normalize());
        const centre = new THREE.Vector3(0.7, 1.01, 0);
        const eye = new THREE.Vector3(-2.25, 1.88, -1.66).sub(centre).multiplyScalar(portrait).add(centre);
        controls.target.copy(launchFrame.localToWorld(centre));
        camera.position.copy(launchFrame.localToWorld(eye));
        padTarget.copy(controls.target);
      }

      // Wings: folded until activation, then unfolded hinge by hinge.
      const a = t - P_ACT;
      for (const { mesh, rest, travel } of catches) mesh.position.copy(rest).addScaledVector(travel, ease((a - 0.2) / 1.1));
      const spans = [[1.5, 3.5], [3.5, 5.5], [5.5, 6.7], [6.7, 7.9], [7.9, 9.1], [9.1, 10.3]];
      hinges.forEach((pair, i) => {
        const k = ease((a - spans[i][0]) / (spans[i][1] - spans[i][0]));
        for (const hg of pair) hg.node.quaternion.copy(q.setFromAxisAngle(hg.axis, THREE.MathUtils.degToRad(-hg.restDeg * k)).multiply(hg.rest));
      });

      // Where the craft is, and its flight frame (forward along the motion, up away from the Moon), in `frame`.
      let u: LaunchUi = { phase: "", caption: "", readout: "" };
      let roll = 0, rp = R;
      const xs = sledStation(progress);
      if (onTrack) {
        site.trackAt(xs, v.pos, v.up, v.fwd);
        v.pos.addScaledVector(v.up, lift);
        u = t < 0 ? { phase: "Release arm", caption: "The service connection retracts before the sled moves.", readout: "" }
          : { phase: "Launch", caption: "A magnetic sled accelerates the relay 17 km from the lunar south pole.",
            readout: `speed   ${(ACC * t).toFixed(0)} m/s  ·  14 g\ntrack   ${(xs / 1000).toFixed(1)} / ${(TRACK / 1000).toFixed(1)} km` };
      } else {
        // Off the track: on the shot's orbit, by mission time since the track's end, up to the high point.
        // Its low point is drawn at the track's end (the bed less the 1737.4 km sphere, plus the craft's lift).
        const tau = Math.min(progress - T_SHOT, HALF_S);
        // Held at the high point through the burn, then round the circular orbit.
        const circling = tau >= HALF_S, path = circling ? target : shot;
        const nu = circling ? Math.PI + (Math.max(0, progress - T_IN) * 2 * Math.PI) / (PERIOD_MIN * 60)
          : trueAnomaly((Math.PI * tau) / HALF_S, shot.e);
        const zEnd = site.meta.profile.z[site.meta.profile.exit] + lift;
        v.pos.copy(orbitPoint(path, nu));
        v.up.copy(v.pos).normalize();
        v.pos.addScaledVector(v.up, zEnd);
        orbitTangent(path, nu, v.fwd);
        const r = v.pos.length(), vel = Math.sqrt(GM * (2 / r - 1 / shot.a));
        if (t < P_COAST) {
          const local = launchFrame.worldToLocal(orbitFrame.localToWorld(v.pos.clone()));
          const surface = groundY(local.x, local.z);
          const height = surface === undefined ? `altitude   ${km(r - R)} km` : `centre     ${(local.y - surface).toFixed(1)} m above ground`;
          u = { phase: "Separation", caption: "The relay flies free. Its sled brakes on a proposed recovery rail.",
            readout: `speed      ${(vel / 1000).toFixed(3)} km/s\n${height}` };
        } else if (t < P_BURN) {
          u = { phase: "Coast", caption: `Coasting half an orbit, ${Math.round(HALF_S / 60)} minutes, up to ${km(R_A - R)} km over the north pole.`,
            readout: `UTC    ${utc(jd)}\nT+     ${Math.round(tau / 60)} min\nheight ${km(r - R)} km\nspeed  ${(vel / 1000).toFixed(3)} km/s` };
        } else if (t < P_REVEAL) {
          const f = (t - P_BURN) / BURN;
          rp = R + (R_P - R) * f;
          u = { phase: "Orbit insertion", caption: "The 20 N thruster lifts the low point to 700 km. Position held here to illustrate the burn.",
            readout: `Δv     ${(DV * f).toFixed(1)} / ${DV.toFixed(1)} m/s\nburn   ${Math.round(BURN_S * f)} / ${BURN_S} s` };
        } else if (t < P_ACT) {
          rp = R_P;
          u = { phase: "In orbit", caption: `The relay now circles the Moon with its user antennas pointing down.`,
            readout: `orbit  ${km(R_A - R)} km circular, polar\nperiod ${Math.round(PERIOD_MIN)} min` };
        } else {
          rp = R_P;
          const step = a < 1.5 ? "The hold-downs release." : a < 10.3 ? "The yokes swing out, then the panels unfold in pairs."
            : "The wings turn toward the Sun. Estimated output in sunlight is 663 W.";
          u = t < TOTAL ? { phase: "Activation", caption: step, readout: `orbit  ${km(R_A - R)} km circular, polar\nwings  2 × 5 panels` }
            : { phase: "In orbit", caption: step, readout: `UTC    ${utc(jd)}\nclock  ${AFTER}× true speed\norbit  ${km(R_A - R)} km, ${Math.round(PERIOD_MIN)} min` };
        }
        // Before the burn the craft rolls over: the engine still along the motion, the top now down to the Moon.
        roll = Math.PI * ease((t - (P_BURN - ROLL)) / ROLL);
        u.orbit = { x: v.pos.x, y: v.pos.y, rp, target: R_P, moon: R, ra: R_A };
        // Each change of the clock's rate, named where a hovered label goes for a few seconds.
        if (t < T_SHOT + SLOW) u.note = "Slow motion · 0.1×";
        else if (t < T_SHOT + SLOW + RAMP) u.note = `Speeding up to ${Math.round(RATE)}×`;
        else if (t >= P_BURN && t < P_BURN + NOTE) u.note = `Slowing to ${Math.round(BURN_S / BURN)}× for the burn`;
        else if (t >= P_REVEAL && t < P_REVEAL + NOTE) u.note = "Slowing to true speed (1×)";
        else if (t >= TOTAL && t < TOTAL + NOTE) u.note = `Speeding up to ${AFTER}×`;
      }
      // Follow the grade on the rail. Level out at the exit tangent.
      if (onTrack) v.up.sub(tmp.copy(v.fwd).multiplyScalar(v.fwd.dot(v.up))).normalize();
      else v.fwd.sub(tmp.copy(v.up).multiplyScalar(v.fwd.dot(v.up))).normalize();
      v.side.crossVectors(v.fwd, v.up).normalize();
      v.m.makeBasis(v.fwd, v.up, v.side);
      craft.quaternion.setFromRotationMatrix(v.m).multiply(q.setFromAxisAngle(X_AXIS, roll));
      craft.position.copy(v.pos);
      // The sled brakes to a stop on the track.
      site.trackAt(xs, tmp, v.up2, v.fwd2);
      v.side2.crossVectors(v.fwd2, v.up2).normalize();
      sled.position.copy(tmp).addScaledVector(v.up2, lift);
      v.up2.crossVectors(v.side2, v.fwd2).normalize();
      sled.quaternion.setFromRotationMatrix(v.m2.makeBasis(v.fwd2, v.up2, v.side2));

      // The camera rides with the craft, in its flight frame: behind and to the left on the track,
      // rising to look down past it at the Moon as it climbs. The viewer's own angle and zoom, once they
      // turn or zoom, are kept in that frame, so the Moon stays below.
      craft.getWorldPosition(v.cw);
      v.bx.copy(v.fwd).transformDirection(frame.matrixWorld);
      v.by.copy(v.up).transformDirection(frame.matrixWorld);
      v.bz.copy(v.side).transformDirection(frame.matrixWorld);
      v.b.makeBasis(v.bx, v.by, v.bz);

      // Use this frame's pose for eclipse and tracking, including on chapter jumps.
      h.sun.getWorldPosition(v.sun).sub(v.cw).normalize();
      h.moon.getWorldPosition(v.ew).sub(v.cw);
      const along = v.ew.dot(v.sun);
      const lit = onTrack || along <= 0 || v.ew.lengthSq() - along * along > h.moonRadius * h.moonRadius;
      sunLight.intensity = lit ? 2.2 : 0;
      if (!lit && t >= TOTAL) u.readout += "\nin the Moon's shadow";
      // The existing twelve hinges fold about craft X. After the roll the
      // cells face down, so drive each complete wing about its span (local Z).
      if (a > 10.3) {
        const angle = Math.atan2(-v.sun.dot(v.bx), -v.sun.dot(v.by));
        for (const wing of hinges[0] ?? []) wing.node.rotateZ(angle * ease((a - 10.3) / 2.7));
      }
      // A focused part: where its centre is now (it rides the craft, the sled or an unfolding wing), and the
      // distance that frames it, as the models viewer frames a part.
      const ez = 1 - Math.exp(-dt * 5);   // easing per frame for the flights to and from a part
      let frameDist = 0;
      if (focusPart) {
        craft.updateWorldMatrix(true, true); sled.updateWorldMatrix(true, true);
        partCentre(focusPart, pc);
        const fov = THREE.MathUtils.degToRad(camera.fov) * Math.min(1, camera.aspect);
        frameDist = Math.max((partBox.getSize(tmp).length() / unitsPerM) * 0.65, 0.15) / Math.sin(fov / 2);   // metres
      }
      focusK += ((focusPart ? 1 : 0) - focusK) * ez;
      if (running) {
        qB.setFromRotationMatrix(v.b);
        if (!followed) {
          followed = true; controls.enabled = false;
          // Launched while a part is focused: keep looking at it from where the camera is.
          touched = !!focusPart;
          if (focusPart) {
            view.copy(qd.copy(qB).invert().multiply(camera.quaternion));
            viewDist = camera.position.distanceTo(controls.target) / unitsPerM;
          }
        }
        camera.up.copy(v.by);
        const alt = onTrack ? 0 : v.pos.length() - R;
        const k = ease(alt / 500e3);                     // 0 on the ground, 1 from 500 km up
        const since = t - T_SHOT;
        const close = ease((since + 2.5) / 2.5) * (1 - ease((since - 1.25) / 2.25));
        const chase = ease((t + PREP) / 2.3);
        const unfold = ease((a + 0.7) / 10.6);
        // Follow both halves in the slow shot, letting the rail fall away below the relay.
        const gap = Math.max(0, (progress - T_SHOT) * V - (xs - TRACK));
        const targetX = 0.7 + 0.2 * chase - 0.35 * k - close * (0.42 + Math.min(1.5, gap * 0.44));
        const look = tmp.set(targetX, (0.22 - close * 0.19) * (1 - k), 0);
        controls.target.copy(v.cw).add(look.applyMatrix4(v.b).multiplyScalar(unitsPerM));
        if (focusK > 1e-4) controls.target.lerp(pc, focusK);
        const climb = ease(since / (P_BURN - T_SHOT)) ** 2;
        const dip = onTrack ? 0 : Math.acos(Math.min(1, R / v.pos.length()));
        const el = 0.255 - 0.065 * chase + 0.08 * close - 0.20 * ease(since / 4) + dip - 0.16 * climb;
        const az = 0.51 + 0.11 * chase + 0.73 * close + 0.14 * climb + 1.64 * ease((t - P_REVEAL) / 12);
        const near = 3.50 + chase + (1 - k) * ease((t - 1) / 4) * 0.9;
        const detail = 3 + Math.min(3.5, gap * 1.25);
        const stowed = (near + (detail - near) * close) * portrait;
        const spread = Math.max(8.8, 9.25 / camera.aspect);
        const plannedDist = THREE.MathUtils.lerp(stowed, spread, unfold);
        lookQuat(offLocal.set(-Math.cos(el) * Math.cos(az), Math.sin(el), -Math.cos(el) * Math.sin(az)), planned);
        if (focusPart && !framed) {
          viewDist += (frameDist - viewDist) * ez;
          if (Math.abs(viewDist - frameDist) < frameDist * 0.01) framed = true;
        }
        if (touched && !homing && !focusPart && !aimView && !pointers.size && performance.now() / 1000 - movedAt > 3) homing = true;
        if (aimView) {
          // Swinging to a clicked star: the planned direction, eased, taken into the flight frame.
          aimQ.setFromUnitVectors(aimFrom, aimView);
          aimQk.identity().slerp(aimQ, ease((performance.now() / 1000 - aimT0) / 1.5));
          lookQuat(tmp.copy(aimFrom).applyQuaternion(aimQk).applyQuaternion(qd.copy(qB).invert()), view);
        } else if (homing) {
          // A part let go: back to the chase view, from wherever the viewer had turned.
          view.slerp(planned, ez);
          viewDist += (plannedDist - viewDist) * ez;
          if (view.angleTo(planned) < 0.002 && Math.abs(viewDist - plannedDist) < plannedDist * 0.01 && focusK < 0.01) {
            homing = false; touched = false;
          }
        } else if (!touched) {
          view.copy(planned);
          viewDist = plannedDist;
        }
        camera.quaternion.copy(qB).multiply(view);
        camera.position.copy(controls.target).add(tmp.set(0, 0, viewDist * unitsPerM).applyQuaternion(camera.quaternion));
        if (t < P_COAST) {
          // Never inside a cutting's wall or under the ground, also when flying to a clicked part or turned by hand
          // (the ground hid the craft until a zoom pulled the camera back out).
          const lc = launchFrame.worldToLocal(camera.position.clone());
          const floor = groundY(lc.x, lc.z);
          if (floor !== undefined) lc.y = Math.max(lc.y, floor + 0.65);
          camera.position.copy(launchFrame.localToWorld(lc));
          camera.lookAt(controls.target);
        }
      }

      // Soft off-camera keys make the silhouette legible in the shadowed cut.
      fill.position.copy(v.cw).addScaledVector(v.bx, -3.5 * unitsPerM).addScaledVector(v.by, 2.5 * unitsPerM).addScaledVector(v.bz, -2 * unitsPerM);
      edge.position.copy(v.cw).addScaledVector(v.bx, 4.25 * unitsPerM).addScaledVector(v.by, 2 * unitsPerM).addScaledVector(v.bz, 1.6 * unitsPerM);
      // The lights: from the Sun and the Earth as they stand now, the Sun's shadow box riding with the craft.
      h.sun.getWorldPosition(v.sun).sub(v.cw).normalize();
      sunLight.target.position.copy(v.cw);
      sunLight.position.copy(v.cw).addScaledVector(v.sun, 59000 * unitsPerM);
      sunLight.target.updateMatrixWorld();
      h.earthSystem.getWorldPosition(v.ew).sub(v.cw).normalize();
      earthshine.position.copy(v.cw).addScaledVector(v.ew, 1e4 * unitsPerM);
      earthshine.target.position.copy(v.cw); earthshine.target.updateMatrixWorld();

      if (running && t >= TOTAL && !done) { done = true; on.done(); }
      if (aimView && !running) {
        aimQ.setFromUnitVectors(aimFrom, aimView);
        aimQk.identity().slerp(aimQ, ease((performance.now() / 1000 - aimT0) / 1.5));
        const d = camera.position.distanceTo(controls.target);
        camera.position.copy(controls.target).add(tmp.copy(aimFrom).applyQuaternion(aimQk).multiplyScalar(d));
      }
      if (ghost && !insideHull(camera.position)) { ghost = null; restyle(); }
      // Near plane: a little in front of whatever the camera circles, so a close-up of the craft isn't clipped.
      const dist = camera.position.distanceTo(controls.target);
      camera.near = Math.max(dist * 1e-3, 0.01 * unitsPerM);
      if (!running) {
        // On the pad (OrbitControls): fly to a focused part, or back to the opening view's point.
        if (focusPart || padHoming) {
          const goal = focusPart ? pc : padTarget;
          const off = tmp.copy(camera.position).sub(controls.target);
          controls.target.lerp(goal, ez);
          if (focusPart && !framed) {
            off.setLength(THREE.MathUtils.lerp(off.length(), frameDist * unitsPerM, ez));
            if (Math.abs(off.length() / unitsPerM - frameDist) < frameDist * 0.01) framed = true;
          }
          camera.position.copy(controls.target).add(off);
          if (padHoming && controls.target.distanceTo(padTarget) < 0.01 * unitsPerM) padHoming = false;
        }
        controls.update();
      }

      const key = u.phase + u.caption + u.readout + (u.note ?? "") + (u.orbit ? `${u.orbit.x.toFixed(0)},${u.orbit.y.toFixed(0)},${u.orbit.rp.toFixed(0)}` : "");
      if (key !== lastUi) { lastUi = key; on.ui(running ? u : { phase: "", caption: "", readout: "" }); }
    },

    hover(ray) {
      const g = pick(ray);
      if (g !== hoverPart) { hoverPart = g; restyle(); }
      return g !== null;
    },

    click(ray) {
      const g = pick(ray);
      if (!g) return false;
      if (g === focusPart) letGo(); else focusOn(g);
      return true;
    },

    clickEmpty() { letGo(); },

    aimAt(dir) {
      const h = h0;
      if (!h) return;
      // Look a little below the star, so it shows just above the craft rather than behind it.
      const right = new THREE.Vector3().crossVectors(dir, h.camera.up).normalize();
      aimView = dir.clone().applyAxisAngle(right, -THREE.MathUtils.degToRad(10)).negate();
      aimFrom.copy(h.camera.position).sub(h.controls.target).normalize();
      aimT0 = performance.now() / 1000;
      touched = true;
    },

    dispose() {
      loads++;
      const h = h0;
      if (!h || !saved) return;
      h.controls.removeEventListener("start", grab);
      const el = h.renderer.domElement;
      el.removeEventListener("pointerdown", onDown); el.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp); window.removeEventListener("pointercancel", onUp);
      el.removeEventListener("wheel", onWheel);
      window.removeEventListener("keydown", onKey);
      h.controls.enabled = true;
      setUp(h.camera, h.controls, Y.clone());
      h.moon.remove(launchFrame); h.moonFrame.remove(orbitFrame);
      h.scene.remove(sunLight, sunLight.target, earthshine, earthshine.target, fill, edge);
      for (const c of hiddenOnGlobe) c.visible = true;
      hiddenOnGlobe.length = 0;
      if (earthGlobe) { h.globe.remove(earthGlobe); earthGlobe.geometry.dispose(); (earthGlobe.material as THREE.Material).dispose(); earthGlobe = null; }
      h.moon.geometry = saved.geometry; h.moon.material = saved.material;
      h.ambient.intensity = saved.ambient;
      h.renderer.shadowMap.enabled = saved.shadows;
      litMoon?.dispose(); sunkMoon?.dispose(); litMoon = null;
      for (const t of moonMaps) t.dispose();
      for (const c of caps) { h.moon.remove(c); c.geometry.dispose(); (c.material as THREE.Material).dispose(); }
      caps.length = 0;
      moonMaps.length = 0;
      earthTex.dispose();
      disposeMeshes(launchSet); disposeMeshes(craft); disposeMeshes(sled);
      probe?.dispose(); probe = null;
      sunLight.dispose(); earthshine.dispose(); fill.dispose(); edge.dispose();
      model.clear(); sled.clear(); hinges = []; catches.length = 0;
      loaded = drawn = ready = placed = false;
      loadOrbitMaps = null;
      h0 = null;
    },
  };
}
