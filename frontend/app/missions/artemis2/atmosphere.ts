import * as THREE from 'three';

// A shared, wrapping noise tile. All three effects sample it directly, with
// independent scroll rates. No downloaded textures, render targets or history.
export function noiseTile() {
  const pixels = new Uint8Array(256 * 256);
  let seed = 113;
  for (let i = 0; i < pixels.length; i++) {
    seed = seed * 16807 % 2147483647;
    pixels[i] = seed >>> 23;
  }
  const tile = new THREE.DataTexture(pixels, 256, 256, THREE.RedFormat);
  tile.wrapS = tile.wrapT = THREE.RepeatWrapping;
  tile.minFilter = THREE.LinearMipMapLinearFilter;
  tile.magFilter = THREE.LinearFilter;
  tile.generateMipmaps = tile.needsUpdate = true;
  return tile;
}

const turbulence = `
  uniform sampler2D tile;
  float n(vec2 p) { return texture2D(tile,p/256.).r; }
  float cloud(vec2 p) {
    mat2 m=mat2(1.74,1.26,-1.26,1.74);
    return .48*n(p)+.26*n(m*p)+.15*n(m*m*p)+.075*n(m*m*m*p)+.035*n(22.*p);
  }`;

// The horizon is a screen-space backdrop in display colours. During ascent
// its tilt follows the tracking camera and the scattering layer thins out.
export function sky(tile: THREE.Texture) {
  const uniforms = {
    tile: { value: tile }, time: { value: 0 }, aspect: { value: 1 },
    roll: { value: 0 }, edge: { value: 0 }, altitude: { value: 0 },
  };
  const sheet = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    uniforms, depthTest: false, depthWrite: false,
    vertexShader: 'varying vec2 st; void main() { st=uv; gl_Position=vec4(position.xy,1.,1.); }',
    fragmentShader: `
      varying vec2 st;
      uniform float time, aspect, roll, edge, altitude;
      ${turbulence}
      void main(){
        vec2 p=(st-.5)*vec2(aspect,1.);
        float sun=clamp(.55-p.x*.65,0.,1.);
        vec3 colour;
        if(altitude<0.) {
          float h=clamp(st.y+edge,0.,1.);
          vec2 uv=vec2(p.x*3.+time*.022,p.y*19.);
          float mist=cloud(uv+vec2(0.,n(uv*.4)*2.));
          colour=mix(vec3(.82,.83,.84),vec3(.075,.20,.39),pow(h,.66));
          colour+=vec3(.21,.13,.054)*sun*exp(-h*3.);
          colour=mix(colour,vec3(.98,.894,.816),smoothstep(.54,.91,mist)*(.41-.31*h));
        } else {
          p=mat2(cos(roll),sin(roll),-sin(roll),cos(roll))*p;
          float h=p.y-edge+p.x*p.x*(.04+.16*altitude);
          vec3 night=vec3(.004,.009,.026);
          vec3 air=mix(vec3(.20,.45,.73),vec3(.11,.38,.85),altitude);
          float scatter=exp(-max(0.,h)*mix(2.5,25.,altitude));
          colour=mix(night,air,scatter);
          if(h<0.) {
            vec2 uv=vec2(p.x*12.+time*.31,h*33.);
            uv/=sqrt(.23-h);
            float w=cloud(uv+3.*vec2(n(uv*.27),n(uv*.2-4.)));
            float shade=.72+.26*n(uv*4.)+.12*n(uv*11.);
            vec3 ocean=mix(vec3(.05,.16,.31),vec3(.19,.42,.66),.3+.55*sun);
            colour=mix(ocean,vec3(.88,.93,1.)*shade,smoothstep(.34,.73,w));
            colour=mix(colour,air,.63*exp(9.*h));
          }
          colour+=vec3(.50,.68,.86)*exp(-abs(h)*(14.+56.*altitude));
          colour+=vec3(.49,.27,.11)*sun*sun*exp(-abs(h)*16.);
        }
        gl_FragColor=vec4(colour+(n(gl_FragCoord.xy)-.5)*.009,1.);
      }`,
  }));
  sheet.frustumCulled = false;
  sheet.renderOrder = -100;
  return { sheet, update(time: number, aspect: number, edge: number, roll: number, altitude: number) {
    uniforms.time.value = time;
    uniforms.aspect.value = aspect;
    uniforms.edge.value = edge;
    uniforms.roll.value = roll;
    uniforms.altitude.value = altitude;
  }};
}

// Steam starts with the RS-25s. Two banks leave the trench, then roll
// upwards. Depth-tested instanced quads avoid hardware point size limits.
export function steam(tile: THREE.Texture) {
  const count = 168;
  const geo = new THREE.InstancedBufferGeometry();
  const quad = new THREE.PlaneGeometry(2, 2);
  geo.setIndex(quad.index);
  geo.setAttribute('position', quad.attributes.position);
  const seeds = new Float32Array(count * 4);
  let seed = 361;
  for (let i = 0; i < seeds.length; i++) seeds[i] = (seed = seed * 16807 % 2147483647) / 2147483647;
  // The negative Z bank stays behind the stack, the nearer bank in front.
  geo.setAttribute('seed', new THREE.InstancedBufferAttribute(seeds, 4));
  geo.instanceCount = count;
  const time = { value: 0 };
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { time, tile: { value: tile } },
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      attribute vec4 seed;
      uniform float time;
      varying vec2 xy;
      varying vec3 flow;
      void main() {
        xy=position.xy;
        float side=gl_InstanceID<84 ? -1. : 1.;
        float age=max(0.,time+1.65-7.2*seed.x);
        float steam=smoothstep(-.4,.32,time-age);
        float a=age*mix(.47,1.,steam);
        float radius=(3.6+3.8*a+7.*seed.w)*smoothstep(0.,.55,age);
        vec3 centre=vec3((seed.z-.48)*(18.+11.*a),
          -8.+(seed.w*1.6+.54)*a*a*1.13,
          side*(4.+(8.+seed.y*9.)*a));
        float heat=exp(-.022*length(centre))*smoothstep(-.3,.8,time);
        flow=vec3(seed.y*59.+a*.32,heat,seed.z);
        vec4 v=modelViewMatrix*vec4(centre,1.);
        v.xy+=xy*radius;
        gl_Position=projectionMatrix*v;
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying vec2 xy;
      varying vec3 flow;
      ${turbulence}
      void main() {
        #include <logdepthbuf_fragment>
        float d=dot(xy,xy);
        if(d>1.) discard;
        float w=cloud(flow.x+xy*3.6);
        float edge=d+.65*(w-.45);
        float a=1.-smoothstep(.32,.97,edge);
        float light=.52+.35*xy.y-.32*xy.x+.22*flow.z-.45*w;
        vec3 c=mix(vec3(.23,.22,.26),vec3(1.,.96,.88),light);
        c+=vec3(1.42,.62,.16)*flow.y*(1.25-w);
        gl_FragColor=vec4(c,a*.87);
      }`,
  });
  const obj = new THREE.Mesh(geo, material);
  obj.frustumCulled = false;
  return { obj, update(t: number) { time.value = t; } };
}

// Each sheet rotates about its nozzle axis to face the camera. Bright cores,
// faint hydrogen shock cells and their soft halos share a single pass.
export function exhaust(tile: THREE.Texture, solid: boolean) {
  const power = { value: 0 }, seconds = { value: 0 };
  const material = new THREE.ShaderMaterial({
    uniforms: { tile: { value: tile }, power, seconds, solid: { value: +solid } },
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec2 st;
      uniform float power;
      void main(){
        st=vec2(position.x,.5-position.y);
        vec4 p=modelViewMatrix*vec4(0.,-st.y*power,0.,1.);
        vec3 across=normalize(cross(modelViewMatrix[1].xyz,-p.xyz));
        // Interpolate the actual transverse distance across each trapezoid.
        st.x*=3.5+13.*st.y;
        p.xyz+=across*st.x*length(modelViewMatrix[0].xyz);
        gl_Position=projectionMatrix*p;
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying vec2 st;
      uniform float power, seconds, solid;
      ${turbulence}
      void main(){
        #include <logdepthbuf_fragment>
        float t=st.y;
        float x=st.x;
        float edge=n(vec2(2.*x,19.*t-seconds*19.))-.5;
        float streak=n(vec2(6.*x,7.*t-seconds*11.));
        float spread=mix(2.1,5.1,solid);
        float radius=.98+t*(spread+1.45*edge+.52*streak);
        float r=abs(x)/radius;
        float fade=(1.-smoothstep(.09+.17*solid,1.,t))*power;
        float glow=exp(-r*1.52);
        vec3 c;
        if(solid>.5) {
          float core=1.-smoothstep(.54,1.1+.23*edge,r);
          c=vec3(1.,.86,.64)*core*(1.29+.49*streak);
          c+=vec3(1.,.44,.13)*(glow*1.43+exp(-r*.55)*.21);
        } else {
          float cell=sin(39.*sqrt(t+.03)-1.);
          float core=1.-smoothstep(.32,1.02+.11*cell,r);
          c=vec3(.21,.41,1.)*glow*.55+mix(vec3(.18,.39,.96),vec3(.95,.69,.64),.5+.5*cell)*core*(.6+.25*streak);
        }
        gl_FragColor=vec4(c,fade*(1.-smoothstep(.72,1.,abs(x)/(3.5+13.*t))));
      }`,
  });
  const quad = new THREE.PlaneGeometry(2, 1);
  // Looking into the bell exposes the circular exit behind the axial sheet.
  const exit = new THREE.CircleGeometry(.94, 24).rotateX(Math.PI / 2);
  const heat = new THREE.MeshBasicMaterial({
    color: solid ? 0xffe2ae : 0xe7e7ff, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const jets: THREE.Group[] = [];
  return {
    nozzle(x: number, y: number, z: number, radius: number, length: number) {
      const jet = new THREE.Mesh(quad, material);
      jet.frustumCulled = false;
      jet.renderOrder = 2;
      jet.scale.set(radius, length, radius);
      const lip = new THREE.Mesh(exit, heat);
      lip.scale.setScalar(radius);
      const nozzle = new THREE.Group();
      nozzle.position.set(x, y, z);
      nozzle.add(lip, jet);
      jets.push(nozzle);
      return nozzle;
    },
    update(t: number, throttle: number) {
      seconds.value = t;
      power.value = heat.opacity = throttle;
      for (const jet of jets) jet.visible = throttle > 0;
    },
  };
}
