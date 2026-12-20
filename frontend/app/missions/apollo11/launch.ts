import * as THREE from 'three';
import { batch, frame, release, spacecraft } from '../guided/space';
import { reflectionRig } from '../../models/reflectionRig';
import { pad, sky, smoke } from './pad';

const { smoothstep: ease, lerp: mix } = THREE.MathUtils;

// Engine layout in metres from the Saturn V station drawing and Apollo 11
// press kit. See scripts/blender/specs/saturn-v.json for the source drawings.
// J-2 exit plane estimated from its gimbal station. Plumes are illustrative.
function cluster(upper: boolean) {
  const group = new THREE.Group();
  const offset = (upper ? 2.667 : 5.0292) / Math.SQRT2;
  const r = upper ? 1.02 : 1.7653;
  const profile = [0, .03, .17, .45, .71, 1].map(v =>
    new THREE.Vector2(r * (1 + 2 * v + .44 * Math.sin(3 * v)), -(upper ? 30 : 52) * v));
  const jet = new THREE.LatheGeometry(profile, 22);
  const fire = new THREE.ShaderMaterial({
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { seconds: { value: 0 }, hydrogen: { value: +upper } },
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec2 st;
      void main(){
        st=uv;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying vec2 st;
      uniform float seconds, hydrogen;
      void main() {
        #include <logdepthbuf_fragment>
        float t=st.y, x=st.x*6.283185;
        float f=.72+.18*cos(8.*x+sin(seconds*31.-7.*t))+.1*sin(71.*t+13.*x-seconds*58.);
        float v=f*(1.-smoothstep(.01,.98,t));
        vec3 kerosene=mix(vec3(1.,.18,.018),vec3(1.,.94,.63),smoothstep(.41,.97,v));
        vec3 hydro=mix(vec3(.19,.37,.98),vec3(.98,.71,.69),.5+.4*sin(32.*t));
        gl_FragColor=vec4(mix(kerosene,hydro,hydrogen),v*mix(1.,.36,hydrogen));
      }`,
  });
  for (const [x,z] of [[0,0],[1,1],[1,-1],[-1,1],[-1,-1]]) {
    const obj = new THREE.Mesh(jet, fire);
    obj.position.set(offset * x, 0, offset * z);
    group.add(obj);
  }
  group.position.y = upper ? 42.401744 : 0;
  const light = new THREE.PointLight(upper ? 0x97c5ff : 0xff9346, upper ? 65 : 950, upper ? 10 : 35, 1.65);
  light.position.y = -3;
  group.add(light);
  return { group, update(t: number, power: number) {
    group.visible = power > 0;
    group.scale.y = power;
    fire.uniforms.seconds.value = t;
  }};
}

export function stage(model: THREE.Group) {
  const first = new THREE.Group();
  const upper = new THREE.Group();
  for (const part of [...model.children]) {
    (part.userData.assembly === 'sic' ? first : upper).add(part);
  }
  if (!first.children.length || !upper.children.length) throw new Error('Saturn V staging data missing');
  batch(first);
  batch(upper);
  model.add(first, upper);
  return { first, upper };
}

export async function loadSaturn(renderer: THREE.WebGLRenderer, signal: AbortSignal) {
  const craft = await spacecraft('saturn-v', signal);
  const { first, upper } = stage(craft);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, .2, 2100);
  const env = reflectionRig(renderer);
  scene.environment = env.texture;
  scene.environmentIntensity = .6;
  const tower = pad();
  const air = sky();
  const steam = smoke();
  const primary = cluster(false);
  const secondary = cluster(true);
  first.add(primary.group);
  upper.add(secondary.group);
  const sunlight = new THREE.DirectionalLight(0xffefd5, 3.2);
  sunlight.position.set(-4, 5, 3);
  const edge = new THREE.DirectionalLight(0xadcfff, 1.8);
  edge.position.set(6, 3, -4);
  const diffuse = new THREE.HemisphereLight(0xd6e9ff, 0xa37556, 1.35);
  scene.add(tower.root, air, steam.obj, sunlight, edge, diffuse, craft);
  const pivot = new THREE.Vector3();

  function render(t: number) {
    const aspect = frame(renderer, camera);
    const flying = t >= 5.75;
    const separation = Math.max(0, t - 8);
    const p = ease(t, 5.75, 14);
    const released = ease(t, 8, 14);
    tower.root.visible = steam.obj.visible = !flying;
    tower.arms.rotation.y = 1.38 * ease(t, 0, 1.2);
    air.material.uniforms.time.value = t;
    air.material.uniforms.climb.value = +flying;
    primary.update(t, 1 - ease(t, 7.6, 8));
    secondary.update(t, ease(t, 8.32, 9.57));
    first.position.y = -2.4 * separation - .8 * separation * separation;
    first.rotation.z = .075 * released;
    diffuse.intensity = flying ? .52 : 1.18;
    if (!flying) {
      const seconds = Math.max(0, t - .45);
      const rise = seconds * seconds * 1.24;
      const angle = -1.07 - .24 * ease(t, 0, 5.75);
      const distance = (240 - .82 * t * t) * Math.max(1, .78 / aspect);
      craft.rotation.set(0, 0, 0);
      craft.position.set(0, rise, 0);
      camera.position.set(Math.sin(angle) * distance, 41 + rise * .42, Math.cos(angle) * distance);
      camera.lookAt(0, 46.5 + rise * .94, -6);
      steam.update(t, renderer.domElement.height);
    } else {
      // Keep the camera between the two separating stages, tracking the J-2s.
      const zoom = ease(t, 5.75, 8.38);
      const size = (146 - 31 * zoom + 32 * released) * Math.max(1, 1.14 / aspect);
      const roll = -.39 - .74 * p;
      camera.position.setScalar(0);
      camera.quaternion.identity();
      craft.rotation.set(.09 + .18 * p, .68 - .97 * p, roll, 'ZXY');
      pivot.set(0, mix(54, 55.3, zoom) + first.position.y * .5, 0).applyQuaternion(craft.quaternion);
      craft.position.set(0, .025 * size, -size / .63).sub(pivot);
    }
    renderer.render(scene, camera);
  }
  return { render, dispose() { release(scene); env.dispose(); } };
}
