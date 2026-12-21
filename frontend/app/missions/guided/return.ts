import * as THREE from 'three';
import { batch, frame, release, spacecraft, stars, type Maps } from './space';
import { orionOffset } from '../artemis2/timeline';
import { mains, pacific, wake } from './atmosphere';

const ease = THREE.MathUtils.smoothstep;
const mix = THREE.MathUtils.lerp;
const fov = 34;
const field = 2 * Math.tan(fov * Math.PI / 360);

function atmosphere() {
  return new THREE.Mesh(new THREE.SphereGeometry(1.014, 112, 64), new THREE.ShaderMaterial({
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying float edge;
      void main() {
        vec4 p=modelViewMatrix*vec4(position,1.);
        edge=abs(dot(normalMatrix*normal,normalize(-p.xyz)));
        gl_Position=projectionMatrix*p;
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying float edge;
      void main() {
        #include <logdepthbuf_fragment>
        gl_FragColor=vec4(.18,.51,1.,smoothstep(0.,.16,edge)*exp(-4.7*abs(edge-.16))*.86);
      }`,
  }));
}

function corona() {
  // Radial, filamentary glow on a plane just behind the occulting sphere.
  const glow = new THREE.Mesh(new THREE.PlaneGeometry(5, 5), new THREE.ShaderMaterial({
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec2 xy;
      void main() {
        xy=position.xy;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying vec2 xy;
      void main() {
        #include <logdepthbuf_fragment>
        float a=atan(xy.y,xy.x);
        float d=max(0.,length(xy)-1.);
        float filaments=.5+.26*sin(a*17.+sin(59.*a))+.17*cos(53.*a)+.07*sin(193.*a);
        float radial=exp(-5.*d)*(.14+.22*filaments+.21*pow(abs(cos(a)),8.));
        float bead=exp(-11.*length(xy-vec2(.79,.61)));
        gl_FragColor=vec4(vec3(1.,.91,.78)*(radial+.73*exp(-29.*d)+1.9*bead),1.);
      }`,
  }));
  return glow;
}

function orbit(earthMap: THREE.Texture, lunarMap: THREE.Texture) {
  const sky = new THREE.Group();
  const earth = new THREE.Mesh(new THREE.SphereGeometry(1, 120, 72), new THREE.MeshLambertMaterial({
    map: earthMap, color: 0xeff7ff, emissive: 0x05101f,
  }));
  earth.add(atmosphere());
  const moon = new THREE.Mesh(new THREE.SphereGeometry(1, 136, 80), new THREE.MeshLambertMaterial({
    map: lunarMap, color: 0xdad8d7, emissive: 0x010102,
  }));
  const glow = corona();
  sky.add(earth, moon, stars(), glow);
  // Distances in the background layer are compressed. Compute the horizon from
  // the tangent ray, so it crosses the requested fraction of the camera frame.
  function limb(globe: typeof earth, edge: number, roll: number) {
    const angle = Math.asin(0.73) - Math.atan(edge * field);
    const d = 680;
    globe.position.set(Math.sin(roll) * Math.sin(angle), -Math.cos(roll) * Math.sin(angle), -Math.cos(angle)).multiplyScalar(d);
    globe.scale.setScalar(d * 0.73);
    globe.rotation.set(-0.42, 1.1 + roll, roll, 'ZXY');
  }
  function disc(body: typeof moon, x: number, y: number, radius: number, depth = 680) {
    body.position.set(field * x * depth, field * y * depth, -depth);
    body.scale.setScalar(depth * field * radius);
    body.rotation.set(-0.26, -1.73, 0.35);
  }
  return { sky, earth, moon, glow, limb, disc };
}

export function splitCapsule(model: THREE.Group, orion: boolean) {
  const cm = new THREE.Group();
  const sm = new THREE.Group();
  const probe = new THREE.Group();
  const wings: { pivot: THREE.Object3D; axis: THREE.Vector3 }[] = [];
  for (const part of [...model.children]) {
    const assembly = part.userData.assembly;
    if (assembly === (orion ? 'crew_module' : 'command_module')) cm.add(part);
    else if (assembly === 'docking_probe') probe.add(part);
    else sm.add(part);
  }
  batch(cm);
  // Retain the array pivots but batch all the panels on each wing together.
  for (const part of [...sm.children]) {
    if (!/^wing_[1-4]$/.test(part.name)) continue;
    const [x, y, z] = part.userData.joint_axis;
    sm.remove(part);
    batch(part);
    wings.push({ pivot: part, axis: new THREE.Vector3(x, z, -y).normalize() });
  }
  batch(sm);
  for (const wing of wings) sm.add(wing.pivot);
  const shield = new THREE.Box3().setFromObject(cm, true).min.y;
  if (!Number.isFinite(shield)) throw new Error('Capsule missing');
  const carrier = new THREE.Group();
  batch(probe);
  carrier.add(sm, cm, probe);
  carrier.position.y = -shield;
  model.add(carrier);
  return { cm, sm, wings, shield, probe };
}

export async function loadReturn(renderer: THREE.WebGLRenderer, signal: AbortSignal, shot: 'orion' | 'columbia', maps: Maps) {
  const orion = shot === 'orion';
  const [planet, lunar] = await Promise.all([maps.get('/models/aether-launch/earth.jpg'), maps.get('/moon.jpg')]);
  signal.throwIfAborted();
  const craft = await spacecraft(shot, signal);
  const { sm, wings, probe } = splitCapsule(craft, orion);
  // The upper stage borrows the deployed vehicle before free flight. Clone
  // transforms only so late seeks never inherit a chute or capsule pose.
  const visitor = orion ? craft.clone() : undefined;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(fov, 1, .06, 2700);
  scene.environment = maps.environment(renderer);
  scene.background = new THREE.Color(0x010208);
  const backdrop = orbit(planet, lunar);
  const { sky, moon, earth, glow, limb, disc } = backdrop;
  const key = new THREE.DirectionalLight(0xfff4e6, 3.45);
  const rim = new THREE.DirectionalLight(0x9dcbff, 1.72);
  const fill = new THREE.HemisphereLight(0xa4c6ff, 0xb8b2a0, .41);
  const plasma = wake(orion ? 2.5 : 1.956);
  const chutes = mains(orion);
  chutes.root.position.y = orion ? 2.83 : 2.65;
  const sea = pacific();
  craft.add(plasma.group, chutes.root);
  scene.add(sky, sea, craft, key, rim, fill);
  const separation = orion ? 66 : 101;
  const entry = orion ? 74 : 107;
  const descent = orion ? 81 : 113;
  const axis = new THREE.Vector3();
  const cmCentre = new THREE.Vector3();

  function render(t: number, visitor?: THREE.Group) {
    if (orion) t -= orionOffset;
    const aspect = frame(renderer, camera);
    const width = Math.min(aspect, 1.45);
    const fit = Math.max(1, 1.04 / aspect);
    function place(size: number, x: number, y: number, pitch: number, yaw: number, roll: number, centre = 0) {
      craft.rotation.set(pitch, yaw, roll, 'ZXY');
      cmCentre.set(0, centre, 0).applyQuaternion(craft.quaternion);
      craft.position.set(x * width * size, y * size, -size / field).sub(cmCentre);
    }
    sky.visible = t < descent;
    sea.visible = t >= descent;
    moon.visible = glow.visible = false;
    earth.visible = true;
    moon.material.color.setHex(0xdad8d7);
    sm.visible = t < entry;
    probe.visible = t < separation;
    sm.position.setScalar(0);
    sm.rotation.set(0, 0, 0);
    chutes.root.visible = t >= descent;
    plasma.group.visible = t >= entry && t < descent;
    key.position.set(-6, 5, 4);
    key.intensity = 3.55;
    rim.position.set(3, 2, -5);
    rim.intensity = 1.84;
    fill.intensity = .33;
    scene.environmentIntensity = .84;
    for (const w of wings) w.pivot.quaternion.setFromAxisAngle(w.axis, -.24 * ease(t, 5, 15));

    if (t >= descent) {
      const p = ease(t, descent, orion ? 89 : 119);
      const seconds = t - descent;
      const size = mix(22, orion ? 80 : 66, ease(p, 0, .64)) * fit;
      const free = .57 - .37 * ease(p, 0, .78);
      place(size, .06 * Math.cos(seconds * .72), free - .52 - .02 * p, .39, .88 + seconds * .049, Math.sin(seconds * 1.12) * .065);
      chutes.swing(seconds);
      sea.material.uniforms.seconds.value = seconds;
      sea.material.uniforms.horizon.value = .55 - .13 * p;
      sea.material.uniforms.aspect.value = aspect;
      fill.intensity = 1.42;
      rim.intensity = .77;
      key.intensity = 2.46;
    } else if (t >= entry) {
      const p = ease(t, entry, descent);
      const heat = .56 + .41 * Math.sin(p * Math.PI) + .03 * Math.sin(23 * t);
      const size = (orion ? 11 : 9) * fit * (1 + .95 * p);
      limb(earth, -.32 + .55 * p, .23 - .47 * p);
      earth.rotation.y += p * .34;
      place(size, -.1 + .04 * p, -.05, -.21 + .16 * p, t * .35, -1.04 - .22 * p, 1.35);
      plasma.update(t, heat);
      key.position.set(-3, -4, 1);
      key.intensity = 1.8;
      rim.intensity = .9;
    } else if (t >= separation) {
      const p = ease(t, separation, entry);
      const seconds = t - separation;
      const gap = seconds * (orion ? 2.22 : 2.7);
      const size = (orion ? 21 : 16) * fit + gap * .79;
      limb(earth, -.21 + .12 * p, -.34 + .24 * p);
      place(size, -.02 + .23 * p, -.02 + .11 * p, .19 + .37 * p, -.47 + .63 * p, -1.06 - .27 * p, orion ? -1 : -2.55);
      // Pull the service module away along the original docking axis.
      sm.position.y = -gap;
      sm.rotation.x = -.16 * p;
      sm.rotation.y = .38 * p;
    } else if (!orion && t < 31) {
      const p = ease(t, 14, 23);
      limb(earth, -.31 + .18 * p, -.24 + .48 * p);
      place((14.7 + 3.3 * p) * fit, 0, .02, .18 + Math.sin(p * Math.PI) * 1.16, .45 - p * .92, -.8 - p * Math.PI, -2.38);
    } else if (!orion) {
      const p = ease(t, 91, 97);
      moon.visible = true;
      limb(moon, -.26 - .08 * p, .15 - .31 * p);
      disc(earth, -width * .25, .235, .042, 1400);
      place((22.5 - 7.4 * p) * Math.max(1, 1.26 / aspect), -.19, -.06, -.05, -.65 + .82 * p, -1.24, -2.7);
      if (visitor) {
        // Only the ascent stage comes back. Both craft share their +Y docking axis.
        visitor.quaternion.copy(craft.quaternion);
        visitor.rotateZ(Math.PI);
        visitor.rotateY(.32);
        axis.set(0, 1, 0).applyQuaternion(craft.quaternion);
        // Soft capture at the tip of Columbia's probe and Eagle's recessed
        // tunnel face. Local stations from probes/columbia.py and eagle.py.
        const contact = 3.4798 + .425 + 6.296;
        visitor.position.copy(craft.position).addScaledVector(axis, contact + 6 * (1 - p));
        scene.add(visitor);
      }
    } else if (t < 23) {
      const p = ease(t, 5, 15);
      limb(earth, -.19 + .14 * p, -.33 + p * .51);
      place(mix(10.5, 23.8, p) * fit, .04 - p * .08, .04, .21 + .56 * p, -.52 + 1.05 * p, -.74 + p * 1.12, .85 - 2.3 * p);
    } else if (t < 37) {
      const p = ease(t, 23, 32);
      earth.visible = false;
      moon.visible = true;
      disc(moon, width * (.32 - .18 * p), .12 - .17 * p, .23 + .26 * p);
      moon.rotation.y = -1.1 + p * .41;
      key.position.set(-6, 2.5, 1);
      place((24 + 10 * p) * fit, -.18 + .055 * p, -.015, -.72 + .39 * p, .4 - p, -.56 + p * .4, -1.91);
    } else if (t < 49) {
      const p = ease(t, 37, 44);
      moon.visible = true;
      limb(moon, -.065, -.11);
      disc(earth, .19 * width, .16 - .37 * p, .067, 1400);
      key.position.set(-3, 2, -2);
      place((35 + 7 * p) * fit, -.21, .077, .7 + .1 * p, -.37 - .43 * p, -.85 - p * .3, -1.58);
    } else {
      const p = ease(t, 49, 53);
      const eclipse = ease(t, 53, 57);
      moon.visible = true;
      earth.visible = false;
      const x = (.22 - .14 * p) * width;
      disc(moon, x, .03, .43 - .121 * p - .026 * eclipse);
      moon.material.color.multiplyScalar((1 - p) ** 2);
      glow.visible = t >= 53;
      glow.position.copy(moon.position).multiplyScalar(1.22);
      glow.scale.setScalar(moon.scale.x * 1.245);
      key.position.set(-3 + p * 4, 2 - p * 1.6, -5);
      rim.position.set(3, 4, -4);
      scene.environmentIntensity = .58 - .42 * p;
      fill.intensity = .16;
      place((30 + 15 * p) * fit, -.17 - .05 * eclipse, -.16 + .065 * eclipse, -.45, -.3 + p, .76 + p * .45 + .22 * eclipse, -1.91);
    }
    try { renderer.render(scene, camera); }
    finally { visitor?.removeFromParent(); }
  }
  return { render, visitor, dispose() { release(scene); } };
}
