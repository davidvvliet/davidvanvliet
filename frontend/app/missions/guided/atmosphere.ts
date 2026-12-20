import * as THREE from 'three';

// Screen-filling sky behind the three-dimensional canopies. Long perspective
// waves and short capillaries share one noise function with the high cloud.
export function pacific() {
  const surface = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false,
    uniforms: { seconds: { value: 0 }, horizon: { value: 0.37 }, aspect: { value: 1 } },
    vertexShader: 'varying vec2 st; void main() {st=uv; gl_Position=vec4(position.xy,1.,1.);}',
    fragmentShader: `
      varying vec2 st;
      uniform float seconds, horizon, aspect;
      float hash(vec2 p) { vec3 a=fract(p.xyx*vec3(.1031,.103,.0973)); a+=dot(a,a.yzx+33.33); return fract((a.x+a.y)*a.z); }
      float n(vec2 p) {
        vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
        return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
      }
      void main() {
        float y=st.y-horizon;
        float x=(st.x-.5)*aspect;
        vec3 col;
        if(y>=0.) {
          vec2 q=vec2(5.*x,y*14.)+seconds*.021;
          float w=n(q)*.5+n(2.1*q)*.26+n(q*5.)*.17+n(q*11.)*.07;
          col=mix(vec3(.87,.865,.82),vec3(.13,.37,.62),sqrt(min(1.,1.35*y)));
          col=mix(col,vec3(1.,.992,.958),.52*smoothstep(.51,.87,w));
          col+=vec3(.23,.133,.059)*exp(-5.*length(vec2(x+.43,y-.12)));
        } else {
          float h=-y+.012;
          vec2 p=vec2(12.*x/h,14./h);
          float glint=exp(-7.*abs(x+.43));
          float a=n(p+seconds*1.14)*.7+.3*n(p*2.5-seconds*2.);
          col=mix(vec3(.04,.15,.22),vec3(.22,.49,.63),a);
          col+=glint*vec3(1.,.79,.55)*(.24+smoothstep(.65,.93,a));
          col=mix(col,vec3(.74,.82,.86),.75*exp(15.*y));
        }
        gl_FragColor=vec4(col,1.);
      }`,
  }));
  surface.frustumCulled = false;
  surface.renderOrder = -100;
  return surface;
}

// Bow shock and turbulent wake in local metres, beginning just ahead of
// the heat shield. Radiance and particle paths are illustrative.
export function wake(radius: number) {
  const group = new THREE.Group();
  const profile = [
    [0, -0.22], [0.52, -0.17], [0.87, -0.11], [1.01, -0.018], [1.065, 0.09],
    [1.12, 0.23], [1.20, 0.65], [1.32, 1.7], [1.69, 4], [1.84, 6], [2.05, 9],
  ].map(([r, y]) => new THREE.Vector2(r * radius, y * radius));
  const plasma = new THREE.Mesh(new THREE.LatheGeometry(profile, 96), new THREE.ShaderMaterial({
    uniforms: { seconds: { value: 0 }, strength: { value: 1 }, radius: { value: radius } },
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec3 coord;
      uniform float radius;
      void main() {
        coord=position/radius;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying vec3 coord;
      uniform float seconds, strength;
      void main() {
        #include <logdepthbuf_fragment>
        float a=atan(coord.z,coord.x);
        float y=max(0.,coord.y);
        float w=seconds*6.-y*1.4;
        float filament=.55+.24*sin(a*23.+sin(a*7.+w)+w)+.21*cos(61.*a-w*2.2);
        float power=exp(-y*2.7)+filament*exp(-y*.41);
        vec3 col=mix(vec3(1.,.18,.036),vec3(1.,.9,.68),clamp(power-.42,0.,1.));
        gl_FragColor=vec4(col, power*strength*(.99-.42*smoothstep(.09,.81,y))*(1.-smoothstep(4.,9.,y)));
      }`,
  }));
  const light = new THREE.PointLight(0xff5414, 45, 7, 1.4);
  light.position.set(0, -1.25 * radius, radius);
  group.add(plasma, light);
  return { group, update(t: number, heat: number) {
    light.intensity = 70 * heat;
    plasma.material.uniforms.seconds.value = t;
    plasma.material.uniforms.strength.value = heat;
  }};
}

// Three ring-sail canopies. Each scalloped gore is part of a single coloured
// mesh. Lines converge on the riser, so canopy swing never detaches a cable.
export function mains(orion: boolean) {
  const root = new THREE.Group();
  const projected = orion ? 12.3 : 9.2;
  const height = orion ? 44 : 36;
  const fabric = new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide});
  const cord = new THREE.LineBasicMaterial({color: 0x402f2b, transparent: true, opacity: 0.52});
  const rigs: THREE.Group[] = [];
  const cream = new THREE.Color(0xfff9e9), orange = new THREE.Color(orion ? 0xf2390d : 0xe94a1c);
  for (let c = 0; c < 3; c++) {
    const rig = new THREE.Group();
    rigs.push(rig);
    const positions: number[] = [], colors: number[] = [], lines: number[] = [];
    const steps = 48;
    const point = (i: number, j: number) => {
      const a = Math.PI * 2 * i / (steps * 3);
      const v = 0.1 + 1.47 * j / 12;
      const r = projected * Math.sin(v) * (1 - (i % 3 === 0 ? 0.024 : 0));
      return [r * Math.cos(a), height + projected * 0.77 * Math.cos(v), r * Math.sin(a)];
    };
    for (let i = 0; i < steps * 3; i++) {
      if (i % 3 === 0) lines.push(0, 0, 0, ...point(i, 12));
      for (let j = 0; j < 12; j++) {
        const a = point(i, j), b = point(i, j + 1), d = point(i + 1, j), e = point(i + 1, j + 1);
        positions.push(...a, ...b, ...d, ...b, ...e, ...d);
        const stripe = orion ? (j < 2 || (j >= 4 && j < 7) || j > 9) : Math.floor(i / 12) % 2 === 0;
        const base = stripe ? orange : cream;
        for (let k = 0; k < 6; k++) colors.push(base.r, base.g, base.b);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
    g.computeVertexNormals();
    const line = new THREE.BufferGeometry();
    line.setAttribute('position', new THREE.Float32BufferAttribute(lines, 3));
    rig.add(new THREE.Mesh(g, fabric), new THREE.LineSegments(line, cord));
    root.add(rig);
  }
  function swing(seconds: number) {
    rigs.forEach((obj, i) => {
      obj.rotation.set(0, i * 2 * Math.PI / 3 + seconds * 0.042, 0.335 + 0.022 * Math.cos(seconds * 1.21 + i), 'YXZ');
    });
    root.rotation.z = Math.sin(seconds * 1.02) * 0.04;
  }
  return { root, swing };
}
