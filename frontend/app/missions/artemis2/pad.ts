import * as THREE from 'three';

// NASA ML-1 dimensions, working levels and mount heights
// https://www.nasa.gov/humans-in-space/exploration-ground-systems/mobile-launcher/
// https://www.nasa.gov/sites/default/files/718660main_mobile-launcher.pdf
// 64 x 32 ft opening per https://oig.nasa.gov/wp-content/uploads/2024/02/ig-15-012.pdf
// The origin is the SLS nozzle plane. The deck is five feet below the SRB skirts.
const ft = .3048, deck = .42, grade = deck - 47 * ft;
const tower = -15, half = 20 * ft, front = tower + half;
const steel = 0x909799, zinc = 0xbcc0be, slate = 0x545f69, dark = 0x303c47;
const white = 0xe5e4dd, ochre = 0xd7a252, red = 0xb74338;
const signs = [-1, 1];

type Point = [number, number, number];

// One draw per family of parts. A moving assembly has its own local pivot.
class Parts {
  private matrices: number[] = [];
  private colors: number[] = [];
  private part = new THREE.Object3D();
  private up = new THREE.Vector3(0, 1, 0);
  private axis = new THREE.Vector3();
  private paint = new THREE.Color();

  private add(color: number) {
    this.part.updateMatrix();
    this.part.matrix.toArray(this.matrices, this.matrices.length);
    this.paint.setHex(color).toArray(this.colors, this.colors.length);
  }

  box(x: number, y: number, z: number, w: number, h: number, d: number, color: number) {
    this.part.position.set(x, y, z);
    this.part.scale.set(w, h, d);
    this.part.quaternion.identity();
    this.add(color);
  }

  rod([x, y, z]: Point, [a, b, c]: Point, width: number, color: number) {
    this.axis.set(a - x, b - y, c - z);
    this.part.position.set((x + a) / 2, (y + b) / 2, (z + c) / 2);
    this.part.scale.set(width, this.axis.length(), width);
    this.part.quaternion.setFromUnitVectors(this.up, this.axis.normalize());
    this.add(color);
  }

  mesh(geometry: THREE.BufferGeometry, finish: THREE.Material) {
    const parts = new THREE.InstancedMesh(geometry, finish, this.colors.length / 3);
    parts.instanceMatrix.array.set(this.matrices);
    parts.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(this.colors), 3);
    return parts;
  }
}

// Layout and bracing are estimates from NASA images KSC-01172026-Artemis II_Rollout-24 and -26.
function mobileLauncher(frame: Parts, pipes: Parts) {
  const w = 66.5 * ft, h = 25 * ft, length = 158 * ft, z = -6;
  const xHole = 32 * ft, zHole = 16 * ft, base = deck - h;
  const face = z + length / 2;
  for (const s of signs) {
    const side = s * w;
    frame.box(s * (w + xHole) / 2, deck - h / 2, z, w - xHole, h, length, slate);
    const end = z + s * length / 2;
    frame.box(0, deck - h / 2, (s * zHole + end) / 2, 2 * xHole, h, Math.abs(end) - zHole, slate);
    for (const offset of [-18, 0, 18]) {
      const x = s * 15;
      frame.box(x, (base + grade) / 2, z + offset, 3.9, base - grade, 4, steel);
      frame.box(x, base - .55, z + offset, 5.1, 1.1, 5.8, dark);
      frame.box(x, grade + .5, z + offset, 6, 1, 6.4, slate);
    }
    for (let i = 0; i <= 12; i++) {
      const p = z + (i / 12 - .5) * length;
      frame.box(side, deck - h / 2, p, .9, h, .42, steel);
      frame.box(side, deck + .51, p, .085, 1.1, .085, ochre);
      if (i < 12) for (const b of signs)
        frame.rod([side, deck - .5, p + 2 + b * 2], [side, deck - 4.9, p + 2], .22, zinc);
      if (i % 2 === 0) frame.box(side + s * .71, base + 1.62, p, .56, 2, .23, slate);
    }
    for (const level of [deck - .4, deck - 4.9, base + .35]) {
      frame.box(side, level, z, 1, .56, length, steel);
      frame.box(0, level, end, 2 * w, .56, .48, steel);
    }
    for (let i = -6; i <= 6; i++) frame.box(i * 3, deck - h / 2, end, .33, h, .56, steel);
    frame.box(side, deck + 1, z, .11, .11, length, ochre);
    for (let i = 0; i < 3; i++) pipes.rod([side + s * .7, base + 1 + i * .62, z - length / 2], [side + s * .7, base + 1 + i * .62, face], .46, zinc);
    // Four cantilevered rise-off posts pick up each SRB at the skirt ring.
    for (const a of signs) for (const b of signs) {
      const x = s * 6.2 + a * 2.4 * Math.SQRT1_2, p = b * 2.4 * Math.SQRT1_2;
      frame.box(x, deck - .63, (p + b * zHole) / 2, 1.35, 1.25, zHole - Math.abs(p) + .16, dark);
      frame.rod([x, deck - .9, p], [x, deck - 4.2, b * zHole], .8, steel);
      frame.box(x, deck + .76, p, .9, 1.52, .9, steel);
      frame.box(x, deck + 1.4, p, 1.2, .24, 1.2, dark);
    }
    // Branches to the sound suppression outlets.
    pipes.rod([s * 12, deck + .46, -13], [s * 12, deck + .46, 12], .92, zinc);
    for (const p of [-12, 12]) {
      pipes.box(s * 12, deck + .2, p, .96, .7, .96, steel);
      frame.box(s * 12, deck + .6, p, 1.43, 1.24, 1.5, slate);
      frame.box(s * 12, deck + 1.23, p, 1.5, .14, 1.56, steel);
    }
    for (const p of [-6, 6]) {
      frame.box(s * 5, deck + .28, p, 1.35, .58, 1.35, dark);
      for (const x of [6.3, 10.5]) pipes.rod([s * x, deck + .46, p], [s * (x + .25), deck + .46, p], 1, slate);
      pipes.rod([s * 12, deck + .46, p], [s * 5, deck + .46, p], .84, zinc);
      pipes.rod([s * 5, deck + .46, p], [s * 5, deck + 1.2, p * .91], .78, steel);
    }
    for (const b of signs) {
      const bottom: Point = [s * 14, deck, tower + b * 8.4];
      frame.rod(bottom, [s * half, deck + 24, tower + b * half], .78, steel);
      frame.rod(bottom, [s * half, deck + 12, tower + b * half], .36, steel);
      frame.rod([s * 10, deck + 12, tower + b * 7.2], [s * half, deck + 6, tower + b * half], .36, zinc);
    }
  }
  // Deck perimeter catwalk and the banks of equipment on the front face.
  frame.box(0, deck - 1, face + .21, 40.5, .36, .55, zinc);
  for (let i = 0; i < 5; i++) {
    const x = -17 + i * 4.5;
    frame.box(x, deck - 3.6, face + .48, 4.15, 5.7, .92, slate);
    frame.box(x, deck - 3.6, face + 1, 3.73, 5.31, .18, steel);
    for (let k = 0; k < 5; k++) frame.box(x, deck - 3 - .3 * k, face + 1.13, 3.14, .17, .12, dark);
    frame.box(x, deck - 1.72, face + 1.13, 1.76, .35, .12, white);
  }
  // Front flag panel.
  for (let i = 0; i < 13; i++) frame.box(12.4, deck - .8 - i * .49, face + .36, 11.9, .49, .12, i % 2 ? white : red);
  frame.box(8.8, deck - 2.27, face + .46, 4.75, 3.43, .12, 0x263c64);
  for (let i = 0; i < 9; i++) for (let j = 0; j < 6 - i % 2; j++)
    frame.box(6.82 + (j + .5 * (i % 2)) * .79, deck - .8 - i * .37, face + .54, .15, .15, .06, white);
}

function serviceTower(frame: Parts, pipes: Parts) {
  const height = 355 * ft;
  frame.box(-2, deck + height / 2, tower - 2.3, 4.2, height, 4.5, dark);
  for (const s of signs) for (const b of signs)
    frame.box(s * half, deck + height / 2, tower + b * half, .68, height, .68, zinc);
  for (let i = 0; i <= 17; i++) {
    const y = deck + i * half;
    frame.box(0, y, tower, 12.7, .48, 12.7, slate);
    frame.box(-1, y + 1.6, tower + 2.5, 4.6, 2.8, 2.3, i % 3 ? slate : steel);
    for (const s of signs) {
      const x = s * half;
      frame.box(x, y, tower, .54, .61, 12.9, steel);
      frame.box(0, y, tower + x, 12.9, .61, .54, steel);
      frame.box(x, y + 1.1, tower, .105, .105, 12.8, zinc);
      frame.box(0, y + 1.1, tower + x, 12.8, .105, .105, zinc);
      for (const offset of [-3, 0, 3]) {
        frame.box(x, y + .58, tower + offset, .09, 1, .09, steel);
        frame.box(offset, y + .58, tower + x, .09, 1, .09, steel);
      }
      if (i === 17) continue;
      // Cable trays, valve cabinets and external pipe clamps.
      if (i % 3 !== 2) {
        frame.box(x + s * .45, y + 1.6, tower - 3, 1.3, 2.85, 3.9, steel);
        frame.box(x + s * 1.14, y + 2.5, tower - 3, .16, .36, 3.6, dark);
        frame.box(x + s * 1.14, y + 1.6, tower - 2.3, .16, .36, .36, ochre);
      }
      frame.box(x + s * .71, y + .3, tower, .68, .32, 7.6, slate);
      frame.box(x, y + 2.5, tower + half, .98, 1.48, .82, steel);
      for (const b of signs) {
        const delta = i % 2 ? half : 0;
        frame.rod([x, y + delta, tower + b * half], [x, y + half - delta, tower], .34, zinc);
        frame.rod([b * half, y + delta, tower + x], [0, y + half - delta, tower + x], .34, steel);
      }
      // Switchback stair and its handrail, inside the open east face.
      const start = y + (s + 1) * half / 4;
      for (let j = 0; j < 8; j++)
        frame.box(3 + s * .75, start + (j + .5) * half / 16, tower + s * (j - 3.5) * .62, 1.45, .16, .68, steel);
      frame.rod([3 + s * .75, start + .91, tower - s * 2.45], [3 + s * .75, start + 3.95, tower + s * 2.45], .1, zinc);
      frame.box(3, start + half / 2, tower + s * 3, 3, .2, 1.2, steel);
    }
  }
  for (let j = 0; j < 8; j++) {
    const z = tower + (j - 3.5) * .83, h = (j % 3 + 5) * 12;
    const x = j < 5 ? 6.68 : -6.68;
    pipes.box(x, deck + h / 2, z, .44, h, .44, j % 3 ? zinc : slate);
    pipes.rod([x, deck + h, z], [x * .68, deck + h, z], .44, zinc);
  }
  for (const s of signs) {
    for (let i = 0; i < 3; i++) {
      const x = s * (4.01 + i * .46), y = deck + (12 + i * 2) * half;
      pipes.rod([x, deck, front + .54], [x, y, front + .54], .32, i === 1 ? slate : zinc);
      pipes.rod([x, y, front + .54], [x, y, front - 1.7], .32, zinc);
    }
    frame.box(s * 6.24, deck + height + .51, tower, .09, 1.1, 12.8, slate);
    frame.box(0, deck + height + .51, tower + s * 6.24, 12.8, 1.1, .09, steel);
    frame.box(s * 6, deck + height + 1.21, front, .32, .36, .32, red);
  }
  frame.box(0, deck + height, tower, 13.2, .6, 13.2, steel);
  frame.box(-1, deck + height - 2.35, tower, 6.3, 4.6, 9, slate);
  // Crew arm stowed alongside the tower. Its white room is clear of Orion.
  const bridge = deck + 274 * ft;
  frame.box(7.5, bridge - .6, tower - 3, 3.35, .67, 18, slate);
  frame.box(7.5, bridge + 2.4, tower - 3, 3.35, .24, 18, zinc);
  for (let i = 0; i < 8; i++) for (const s of signs) {
    const x = 7.5 + s * 1.51, p = front - 2.25 * i;
    frame.rod([x, bridge + (i % 2) * 2.35, p], [x, bridge + (1 - i % 2) * 2.35, p - 2.25], .19, steel);
  }
  frame.box(7.5, bridge + 1.17, tower - 11.5, 4.1, 3.3, 4.6, white);
  frame.box(9.6, bridge + 1.4, tower - 11.5, .16, 1, 2.6, dark);
}

// Umbilical types and levels from NASA's Artemis II Reference Guide, pp. 21-22.
// https://www.nasa.gov/wp-content/uploads/2026/01/a2-reference-guide-012825.pdf
// Each pivot is addressed directly in film time so seeking works in either direction.
function umbilicals(group: THREE.Group, box: THREE.BoxGeometry, finish: THREE.Material) {
  const moves: ((t: number) => void)[] = [];
  function pivot(parts: Parts, position: Point, axis: 'x' | 'y', angle: number, when: number) {
    const arm = parts.mesh(box, finish);
    arm.position.set(...position);
    group.add(arm);
    moves.push(t => {
      // Withdraw the quick disconnect first so the inside corner clears the stage.
      if (axis === 'y') arm.position.z = position[2] - .24 * THREE.MathUtils.smoothstep(t, when - .12, when);
      arm.rotation[axis] = angle * THREE.MathUtils.smoothstep(t, when, when + .78);
    });
  }
  // Deck level, interface elevation on the model, radius, swing and estimated release beat.
  for (const [level, height, radius, angle, release] of [
    [140, 46.4, 4.205, -1.43, -.08], [180, 63.3, 4.205, 1.43, -.4], [240, 75, 2.54, -1.43, -.66],
  ]) {
    const arm = new Parts(), y = deck + level * ft, rise = height - y, span = -front - radius - .56;
    arm.box(0, 0, span / 2, 2.8, .6, span, slate);
    for (const s of signs) {
      arm.box(s * 1.05, 1.33, span / 2, .21, .21, span, zinc);
      arm.rod([s, 0, 0], [s, rise, span], .4, steel);
      arm.rod([s, rise, span], [s, 0, span], .28, zinc);
      arm.rod([s * .47, rise, 0], [s * .47, rise, span], .44, zinc);
      arm.rod([s * .47, rise, 0], [s * .47, 0, 0], .44, steel);
    }
    arm.box(0, rise, span, 2.5, 1.45, 1.12, slate);
    arm.box(0, rise, span + .395, 1.63, 1.16, .33, ochre);
    pivot(arm, [0, y, front], 'y', angle, release);
  }
  // Vehicle stabilizer drops, Orion service module umbilical tilts back toward the tower.
  for (const [level, height, radius, angle, release] of [
    [200, 61, 4.22, 1.19, 0], [280, 81.5, 2.7, .78, -.81],
  ]) {
    const arm = new Parts(), y = deck + level * ft, tip = -front - radius - .48;
    for (const s of signs) {
      arm.rod([s * 1.8, 0, 0], [s, height - y, tip], .52, steel);
      arm.rod([s * 1.8, 1.5, 0], [s, height - y, tip], .28, zinc);
    }
    arm.box(0, height - y, tip, 2.45, 1.22, .96, slate);
    pivot(arm, [0, y, front], 'x', angle, release);
  }
  const tails = new Parts();
  for (const s of signs) {
    const x = s * 1.41;
    tails.rod([x, 0, 0], [x, 8.6, -1.6], 1.95, steel);
    tails.rod([x, 0, .91], [x, 8.6, -.69], .55, zinc);
    for (let j = 0; j < 5; j++) {
      const y = j * 1.5 + 1;
      tails.box(x, y, 1.15 - y * .186, 2.05, .22, .48, slate);
    }
    tails.box(x, .42, 0, 2.38, .84, 3.36, dark);
    tails.box(x, 9, -2.24, 2.16, 2, 2.95, slate);
    tails.box(x, 9.96, -2.24, 2.28, .22, 3.15, steel);
    tails.box(x, 9.51, -.72, 1.56, .19, .11, ochre);
    tails.box(x, 8.6, -3.89, 1.64, 1.16, .55, zinc);
  }
  pivot(tails, [0, deck, 8.25], 'x', .41, -.52);
  return (t: number) => { for (const move of moves) move(t); };
}

// Three 500 ft steel lightning towers with 100 ft insulated masts. The site
// layout, water tank and horizon are illustrative, not surveyed coordinates.
// https://www.nasa.gov/humans-in-space/exploration-ground-systems/launch-pad-39b/
// https://www3.nasa.gov/centers/kennedy/pdf/306246main_jan23color.pdf
function complex(frame: Parts, pipes: Parts) {
  const towers = [[-100, 92], [130, 35], [-30, -133]];
  const top = grade + 600 * ft;
  towers.forEach(([x, z], i) => {
    for (let j = 0; j < 10; j++) {
      const r = 12 - j, y = grade + j * 50 * ft, next = y + 50 * ft;
      for (const a of signs) for (const b of signs) {
        const foot: Point = [x + a * r, y, z + b * r];
        frame.rod(foot, [x + a * (r - 1), next, z + b * (r - 1)], .6, steel);
        frame.rod(foot, [x + a * (r - 1), next, z], .27, zinc);
        frame.rod(foot, [x, next, z + b * (r - 1)], .27, zinc);
        if (a === 1) frame.box(x, y, z + b * r, r * 2, .44, .44, steel);
        if (b === 1) frame.box(x + a * r, y, z, .44, .44, r * 2, steel);
      }
      if (j % 3 === 0) frame.box(x + r, y, z, 3.6, 1.25, 8, slate);
    }
    frame.box(x, top - 100 * ft, z, 6, 1.18, 6, slate);
    pipes.box(x, top - 50 * ft, z, 1.87, 100 * ft, 1.87, white);
    pipes.box(x, top, z, 1.94, .88, 1.94, red);
    const [nx, nz] = towers[(i + 1) % 3];
    const cable = (u: number): Point => [x + (nx - x) * u, top - 36 * u * (1 - u), z + (nz - z) * u];
    for (let k = 0; k < 12; k++) frame.rod(cable(k / 12), cable((k + 1) / 12), .088, slate);
  });
  for (const s of signs) {
    frame.box(s * 10, grade + .82, 0, .92, 1.64, 450 * ft, steel);
    frame.box(s * 46, grade + 2.65, -24, 18, 5.3, 30, slate);
    frame.box(s * 46, grade + 5.4, -24, 18.8, .33, 31, zinc);
    for (let j = 0; j < 4; j++) pipes.box(s * (40 + j * 3.6), grade + 3, -3, 2.8, 6, 2.8, white);
  }
  const x = -92, z = -64;
  for (const a of signs) for (const b of signs) {
    pipes.box(x + a * 5, grade + 21, z + b * 5, .79, 42, .79, white);
    frame.rod([x + a * 5, grade, z + b * 5], [x - a * 5, grade + 42, z + b * 5], .28, zinc);
  }
  pipes.box(x, grade + 21, z, 2.6, 42, 2.6, zinc);
  pipes.box(x, grade + 46.5, z, 15, 10, 15, white);
  pipes.box(x, grade + 51.4, z, 15.4, .6, 15.4, zinc);
  pipes.box(x, grade + 52, z, 7, .7, 7, white);
}

function coast() {
  const surface = new THREE.Mesh(new THREE.PlaneGeometry(4000, 4000).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
    transparent: true,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec2 p;
      void main() {
        p = position.xz;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <logdepthbuf_pars_fragment>
      varying vec2 p;
      float hash(vec2 v) {
        vec3 a = fract(vec3(v.xyx) * .1031);
        a += dot(a, a.yzx + 33.33);
        return fract((a.x + a.y) * a.z);
      }
      float noise(vec2 v) {
        vec2 q = floor(v), a = smoothstep(0.,1.,fract(v));
        return mix(mix(hash(q),hash(q+vec2(1,0)),a.x),mix(hash(q+vec2(0,1)),hash(q+1.),a.x),a.y);
      }
      float rect(vec2 v,vec2 h) { vec2 d=abs(v)-h; return max(d.x,d.y); }
      void main() {
        #include <logdepthbuf_fragment>
        float d=length(p), grain=noise(.54*p);
        float marsh=.67*noise(.018*p)+.25*noise(.086*p)+.08*grain;
        vec3 grass=mix(vec3(.17,.26,.16),vec3(.61,.56,.32),marsh);
        vec3 sea=vec3(.17,.35,.46)+.09*noise(p*vec2(.18,.027));
        vec3 c=mix(sea,grass,smoothstep(.29,.34,marsh));
        float shore=p.x+425.+48.*sin(p.y*.006)+22.*marsh;
        c=mix(sea,mix(vec3(.76,.71,.58),c,smoothstep(6.,30.,shore)),smoothstep(-4.,3.,shore));
        float road=min(abs(d-145.),abs(p.x+57.-.00074*p.y*p.y));
        c=mix(c,vec3(.39,.395,.38),1.-smoothstep(4.,5.,road));
        c=mix(c,vec3(.67,.61,.51),step(0.,p.y)*(1.-smoothstep(5.,6.,abs(abs(p.x)-9.))));
        float apron=rect(p,vec2(62.,77.));
        vec3 slab=vec3(.52,.51,.49)+.054*grain+.034*hash(floor(p/6.));
        c=mix(c,slab,1.-smoothstep(-1.,1.,apron+2.*grain));
        c*=1.-.8*(1.-smoothstep(-.1,.1,rect(p,vec2(9.8,68.58))));
        c*=1.-.63*exp(-.16*max(0.,rect(p+vec2(0.,6.),vec2(21.,25.))));
        float services=rect(vec2(abs(p.x)-46.,p.y+24.),vec2(9.,15.));
        float tank=length(p+vec2(92.,64.))-7.;
        c*=1.-.45*exp(-.3*max(0.,min(services,tank)));
        gl_FragColor=vec4(mix(c,vec3(.55,.63,.74),smoothstep(145.,1280.,d)),1.-smoothstep(830.,1610.,d));
      }`,
  }));
  surface.position.y = grade;
  surface.renderOrder = -10;
  return surface;
}

// Four fans of spray. Evaluate the ballistic arcs on the GPU so neither
// scrubbing nor playing the shot requires updating a particle buffer.
function deluge() {
  const geometry = new THREE.BufferGeometry();
  const origins: number[] = [];
  for (const a of signs) for (const b of signs) for (let i = 0; i < 192; i++)
    origins.push(a * 5, deck + 1.2, b * 5.46);
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(origins, 3));
  const spray = new THREE.Points(geometry, new THREE.ShaderMaterial({
    uniforms: { t: { value: 0 } }, transparent: true, depthWrite: false,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      uniform float t;
      varying float alpha;
      void main() {
        float i = float(gl_VertexID);
        float seed = fract(i*.75487767), r = fract(i*.56984029);
        float u = fract(seed + t*.86);
        vec3 p = position + u*vec3(8.*r-4., 11.+3.*r-15.*u, -sign(position.z)*(4.+3.*fract(i*.317)));
        vec4 eye = modelViewMatrix * vec4(p,1.);
        gl_Position = projectionMatrix * eye;
        gl_PointSize = clamp((430.+880.*u)/max(1.,-eye.z),1.,42.);
        alpha = .49*(1.-u)*smoothstep(-2.8,-2.,t-u)*(1.-smoothstep(.4,2.2,t));
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <logdepthbuf_pars_fragment>
      varying float alpha;
      void main(){
        #include <logdepthbuf_fragment>
        gl_FragColor=vec4(.92,.95,.99,alpha*(1.-smoothstep(.1,.5,length(gl_PointCoord-.5))));
      }`,
  }));
  geometry.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 14);
  return spray;
}

export function pad() {
  const group = new THREE.Group();
  const frame = new Parts(), pipes = new Parts();
  const box = new THREE.BoxGeometry(), finish = new THREE.MeshLambertMaterial();
  mobileLauncher(frame, pipes);
  serviceTower(frame, pipes);
  complex(frame, pipes);
  const retract = umbilicals(group, box, finish);
  const water = deluge();
  group.add(frame.mesh(box, finish), pipes.mesh(new THREE.CylinderGeometry(.5, .5, 1, 12), finish), coast(), water);
  function update(t: number) {
    retract(t);
    water.visible = t > -2.8 && t < 2.2;
    water.material.uniforms.t.value = t;
  }
  update(-4);
  return { group, update };
}
