import * as THREE from 'three';

// The wetlands, crawlerway and coast are an illustration of the setting in
// NASA rollout photo 6900846. Render the entire apron and horizon in one draw.
function shoreline() {
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(3400, 3400).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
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
      float hash(vec2 a) {
        vec3 b=fract(a.xyx*vec3(.1031,.103,.0973));
        b+=dot(b,b.yzx+33.33);
        return fract((b.x+b.y)*b.z);
      }
      float noise(vec2 a){
        vec2 i=floor(a), f=fract(a); f=f*f*(3.-2.*f);
        return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
      }
      float stripe(float d,float w){
        float aa=max(.09,.65*fwidth(d));
        return 1.-smoothstep(w-aa,w+aa,abs(d));
      }
      float box(vec2 d,vec2 halfSize){vec2 q=abs(d)-halfSize;return max(q.x,q.y);}
      void main() {
        #include <logdepthbuf_fragment>
        float grain=noise(p*.6);
        float marsh=.57*noise(p*.027)+.31*noise(p*.089)+.12*grain;
        vec3 land=mix(vec3(.22,.30,.17),vec3(.61,.61,.38),marsh);
        land=mix(vec3(.22,.385,.38),land,smoothstep(.265,.33,marsh));
        float coast=p.x-335.+67.*sin(p.y*.006)+28.*marsh;
        land=mix(land,vec3(.81,.77,.64),smoothstep(-22.,-3.,coast));
        land=mix(land,vec3(.22,.49,.59)+.065*noise(p*vec2(.13,.022)),smoothstep(-4.,6.,coast));
        float road=min(abs(p.x+52.+.00088*p.y*p.y),abs(length(p)-102.));
        land=mix(land,vec3(.75,.71,.62),stripe(road,5.));
        land=mix(land,vec3(.39,.41,.41),stripe(road,3.9));
        float tracks=abs(p.y+6.+.00062*p.x*p.x);
        land=mix(land,vec3(.73,.68,.59),stripe(tracks-7.,5.)*step(p.x,0.));
        float apron=box(p+vec2(0.,6.),vec2(51.,66.));
        float joint=min(abs(fract(p.x/6.)-.5),abs(fract(p.y/6.)-.5));
        vec3 concrete=vec3(.63,.615,.57)+.042*grain+.035*hash(floor(p/6.));
        concrete-=.09*stripe(joint,.012);
        land=mix(land,concrete,1.-smoothstep(-3.,.5,apron+4.*grain));
        float channel=box(p,vec2(8.7,61.));
        land=mix(land,vec3(.21,.20,.18),1.-smoothstep(-.4,.5,channel));
        float base=box(p+vec2(0.,5.),vec2(26.,26.));
        float tank=min(length(p-vec2(39.,51.))-8.,length(p-vec2(46.,-104.))-9.);
        float shadow=box(p-vec2(6.,-11.),vec2(25.,28.));
        land*=1.-.62*exp(-.16*max(0.,min(base,tank)))-.24*(1.-smoothstep(-1.,2.,shadow));
        land=mix(land,vec3(.50,.66,.78),smoothstep(180.,1140.,length(p)));
        gl_FragColor=vec4(land,1.);
      }`,
  }));
  ground.position.y = -14.6;
  return ground;
}

// Pad 39A is a silhouette and scale reference. Individual truss, service arm
// and pipe positions are estimates. An instanced box draws the entire tower.
export function pad() {
  const root = new THREE.Group();
  const structure = new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshLambertMaterial(), 900);
  const arms = new THREE.InstancedMesh(structure.geometry, structure.material, 90);
  const part = new THREE.Object3D();
  const color = new THREE.Color();
  let target = structure;
  let next = 0;
  function beam(x: number, y: number, z: number, w: number, h: number, d: number, paint: number, roll = 0, pitch = 0) {
    part.position.set(x, y, z - target.position.z);
    part.rotation.set(pitch, 0, roll);
    part.scale.set(w, h, d);
    part.updateMatrix();
    target.setMatrixAt(next, part.matrix);
    target.setColorAt(next++, color.setHex(paint));
  }
  const red = 0xae422a, orange = 0xf1ad42, grey = 0x949593;
  const rear = -20;
  const deck = -2.3;
  for (let floor = 0; floor <= 18; floor++) {
    const y = floor * 6.1;
    beam(0, y, rear, 13.2, .54, 12, red);
    beam(0, y + .82, rear, 13.1, .14, 12, grey);
    beam(-1, y + 3.05, rear, 4.2, 6.1, 5, 0x682d20);
    for (const sign of [-1, 1]) {
      for (const side of [-1, 1]) {
        beam(sign * 6, y + 3.05, rear + 5 * side, .56, 6.1, .56, red);
        beam(sign * 6, y + 3.05, rear, .32, 11.8, .32, red, 0, side * 1.025);
        beam(0, y + 3.05, rear + 5 * sign, .33, 13.5, .31, red, side * 1.1);
      }
    }
  }
  beam(0, 116, rear, 13, .7, 11.4, red);
  beam(0, 118.1, rear, 4.4, 4.2, 4.5, red);
  beam(0, 121.6, rear - 5, 3.3, .45, 34, red);
  beam(0, 119.9, rear - 5, 3.3, .45, 34, red);
  for (let k = -11; k < 11; k++) beam(0, 120.72, rear - 5 + k * 1.45, 1.3, 2.16, .16, red, 0, k % 2 ? -.72 : .72);
  beam(0, 126, rear, .58, 8, .58, 0xeeeeee);
  for (let j = 0; j < 5; j++) beam(6.5, 54 - j * 5, rear + j - 1, .22, 108 - j * 10, .22, grey);
  arms.position.z = rear + 5.7;
  const resume = next;
  next = 0;
  target = arms;
  for (const y of [10, 26, 42, 53, 65, 73, 79, 86, 96]) {
    const tip = y < 73 ? -5.4 : y < 86 ? -3.8 : -2.6;
    const start = rear + 5.7, span = tip - start, mid = (tip + start) / 2;
    beam(0, y, mid, 2.1, .44, span, 0xce5730);
    beam(0, y + 1.25, mid, 2, .23, span, grey);
    beam(-.6, y - 1.12, start + 2.3, .33, 5.2, .36, red, 0, 1.13);
    for (let k = 0; k < 5; k++) beam(-.9, y + .6, start + (k + .5) * span / 5, .2, 2.35, .2, red, 0, k % 2 ? 1.04 : -1.04);
    beam(0, y + .67, tip, 2, 1.37, .5, orange);
  }
  arms.count = next;
  target = structure;
  next = resume;
  // Nearby propellant storage, scaled for the view across the apron.
  const vessels = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 28, 16), new THREE.MeshLambertMaterial({ color: 0xe0dfda }), 2);
  for (const [i, x, z, r] of [[0, 39, 51, 7.5], [1, 46, -104, 9]]) {
    part.position.set(x, r - 12, z);
    part.rotation.set(0, 0, 0);
    part.scale.setScalar(r);
    part.updateMatrix();
    vessels.setMatrixAt(i, part.matrix);
    beam(x, -14, z, r * 2.5, 1.3, r * 2.5, grey);
    for (const dx of [-1, 1]) for (const dz of [-1, 1]) beam(x + dx * 3, -11.6, z + dz * 3, .68, 5, .68, 0x494c49);
    beam(x, 2 * r - 12, z, 3.1, 1.1, 3.1, grey);
    beam(x, 2 * r - 9, z, .21, 6, .21, grey);
    beam(x - r, -7.9, z, .38, 12, .32, grey);
  }
  // Two load-bearing piers straddle the open flame trench.
  for (const side of [-1, 1]) {
    const x = side * 15;
    beam(x, deck, -6, 12, 3, 48, 0x45494c);
    beam(x, -9.3, -6, 12, 11, 46, 0x726e64);
    beam(side * 23, -14.4, -6, 16, 1.6, 54, 0x817e75);
    for (let k = -4; k <= 4; k++) {
      beam(side * 21, -9.3, k * 5 - 6, .53, 10.8, 1, grey);
      beam(side * 21, -.19, k * 5 - 6, .13, 1.4, .13, orange);
    }
    beam(side * 21, .46, -6, .16, .16, 46, orange);
    for (let j = 0; j < 3; j++) beam(side * 21.4, -2.2 + j * .52, -6, .31, .33, 46, grey);
    beam(0, deck, side * 14 - (side < 0 ? 6 : 0), 18, 3, side > 0 ? 8 : 20, 0x4f5152);
    beam(side * 9, -14, 0, 1, 2.2, 122, grey);
  }
  for (let j = 0; j < 3; j++) beam(39 + j, -12.8, 32, .46, .45, 39, 0xd5d7d1);
  for (const x of [-20, 20]) {
    beam(x, -8.2, 7, 17.5, 12.9, 13, 0x8b8b86);
    beam(x, -1.6, 13.5, 18, .28, .31, orange);
    for (let i = -3; i <= 3; i++) beam(x + i * 2.4, -6.7, 13.5, .65, 9.6, .44, 0x5e6469);
  }

  structure.count = next;
  root.add(structure, arms, shoreline(), vessels);
  return { root, arms };
}

// Deterministic expanding puffs in 3D. The launch table redirects the flow to
// each side before it rises, with the exhaust light strongest in the trench.
export function smoke() {
  const count = 264;
  const geom = new THREE.BufferGeometry();
  const xyz = new THREE.BufferAttribute(new Float32Array(count * 3), 3);
  const radius = new THREE.BufferAttribute(new Float32Array(count), 1);
  geom.setAttribute('position', xyz);
  geom.setAttribute('radius', radius);
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { pixels: { value: 600 } },
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      uniform float pixels;
      attribute float radius;
      varying vec3 local;
      void main(){
        local=position;
        vec4 mv=modelViewMatrix*vec4(position,1.);
        gl_PointSize=max(1.,radius*pixels*projectionMatrix[1][1]/-mv.z);
        gl_Position=projectionMatrix*mv;
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying vec3 local;
      void main() {
        #include <logdepthbuf_fragment>
        vec2 q=gl_PointCoord*2.-1.;
        float d=length(q);
        float lump=.065*sin(q.x*12.+local.y)*cos(15.*q.y-local.z)+.025*sin(23.*q.x+17.*q.y);
        float w=1.-smoothstep(.32,1.,d+lump);
        float heat=exp(-length(local.xy)*.063);
        vec3 col=mix(vec3(.44,.43,.42),vec3(.92,.914,.89),.45-.39*q.y+.13*sin(local.z));
        gl_FragColor=vec4(col+heat*vec3(1.,.36,.01),w*.78);
      }`,
  });
  const obj = new THREE.Points(geom, material);
  obj.frustumCulled = false;
  let seed = 37;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const motes = Array.from({ length: count }, () => [random(), random(), random(), random()]);
  return { obj, update(t: number, pixels: number) {
    material.uniforms.pixels.value = pixels;
    motes.forEach(([born, a, b, c], i) => {
      const dt = Math.max(0, t + 1.23 - born * 5.8);
      const side = i % 2 === 0 ? 1 : -1;
      // The trench runs north/south. Expand along the trench before drifting
      // laterally across the apron, leaving a gap for the rising engines.
      xyz.setXYZ(i, (c - .52) * (14 + 8 * dt), -7 + 3 * b + dt * dt * (.6 + .46 * b),
        side * (5 + dt * (12 + 9 * a)));
      radius.setX(i, dt ? 6.7 + 3.9 * dt + b * 4 : 0);
    });
    xyz.needsUpdate = radius.needsUpdate = true;
  }};
}

// Ray colour is in display space. The horizon curves and the sky fades
// through cobalt to black in the high-altitude tracking shot.
export function sky() {
  const sheet = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false, uniforms: { climb: { value: 0 }, time: { value: 0 } },
    vertexShader: 'varying vec2 st; void main(){st=uv; gl_Position=vec4(position.xy,1.,1.);}',
    fragmentShader: `
      varying vec2 st;
      uniform float climb, time;
      float hash(vec2 p) {
        vec3 a=fract(p.xyx*vec3(.1031,.103,.0973));
        a+=dot(a,a.yzx+33.33);
        return fract((a.x+a.y)*a.z);
      }
      float n(vec2 p) {
        vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
        return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
      }
      void main() {
        float y=st.y;
        vec2 p=vec2(3.*st.x-time*.013, y*6.);
        float w=.48*n(p)+.28*n(2.2*p)+.16*n(4.7*p)+.08*n(10.4*p);
        vec3 air=mix(vec3(.96,.94,.89),vec3(.09,.36,.64),pow(y,.56));
        air=mix(air,vec3(.97,.96,.9),.77*smoothstep(.51,.83,w)*max(0.,1.-y*.9));
        air=mix(vec3(.51,.67,.79),air,smoothstep(.36,.72,y));
        float h=y-.43+.34*st.x+.23*pow(abs(st.x-.45),2.);
        vec3 edge=vec3(.008,.021,.047)+vec3(.19,.52,.96)*exp(-8.*max(h,0.));
        if(h<0.) {
          vec2 q=vec2(st.x*9.+time*.04,h*42.);
          float cloud=n(q)*.47+n(q*2.2)*.28+n(q*5.3)*.17+n(q*11.)*.08;
          edge=mix(vec3(.05,.19,.35),vec3(.83,.88,.95),smoothstep(.31,.82,cloud));
        }
        edge+=vec3(.54,.77,1.)*exp(-abs(h)*32.);
        gl_FragColor=vec4(mix(air,edge,climb),1.);
      }`,
  }));
  sheet.frustumCulled = false;
  sheet.renderOrder = -100;
  return sheet;
}
