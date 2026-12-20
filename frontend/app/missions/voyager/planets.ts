import * as THREE from 'three';

// Polar/equatorial radii at one bar, JPL NAIF PCK 11, BODY599_RADII to BODY899_RADII.
// Satellite radii from BODY501_RADII and BODY502_RADII.
// https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc
// Ring extents follow the radial strips already mapped in solarSystemData.ts.
const worlds = {
  jupiter: { polar: 66854 / 71492, tint: 0xffe9cd, haze: 0xffd9a0 },
  io: { polar: 1815.7 / 1829.4, tint: 0xfff3ce, haze: 0x000000 },
  europa: { polar: 1559.5 / 1562.6, tint: 0xfffaff, haze: 0x000000 },
  saturn: { polar: 54364 / 60268, tint: 0xffead3, haze: 0xffedbe, rings: [1.24, 2.27] },
  uranus: { polar: 24973 / 25559, tint: 0xb5ffff, haze: 0xaaf6ff, rings: [1.64, 2.02] },
  neptune: { polar: 24341 / 24764, tint: 0x91b5ff, haze: 0x82bcff },
} as const;
export type Planet = keyof typeof worlds;

// Both meshes use equatorial radii in a common frame. The sunlight and
// observer are transformed into it, so the shadow moves with the ring plane.
const vertexShader = `
  #include <common>
  #include <logdepthbuf_pars_vertex>
  varying vec3 p;
  varying vec2 coord;
  void main() {
    p = position;
    coord = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.);
    #include <logdepthbuf_vertex>
  }
`;

const shared = `
  #include <logdepthbuf_pars_fragment>
  varying vec3 p;
  varying vec2 coord;
  uniform vec3 sun, axis;
  uniform sampler2D strip;
  uniform vec2 span;
`;

const globeShader = shared + `
  uniform vec3 tint, haze, eye;
  uniform sampler2D surface;
  uniform float turn;
  void main() {
    #include <logdepthbuf_fragment>
    vec3 n = normalize(p / (axis * axis));
    float incidence = dot(n, sun);
    float limb = 1. - max(0., dot(n, normalize(eye - p)));
    float daylight = sqrt(max(0., incidence));
    // Trace the shadow of individual ring bands onto the sunlit clouds.
    if (span.x > 0. && abs(sun.y) > .0001 && sun.y * p.y < 0.) {
      float r = length(p.xz - sun.xz * (p.y / sun.y));
      float u = (r - span.x) / (span.y - span.x);
      if (u > 0. && u < 1.) daylight *= 1. - .79 * texture2D(strip, vec2(u, .5)).a;
    }
    vec3 albedo = texture2D(surface, vec2(coord.x + turn, coord.y)).rgb;
    // Small contrast boost on the ice giant resolves its faint cloud bands.
    #ifdef NEPTUNE
      albedo = max(vec3(.01), albedo * 1.9 - vec3(.174, .38, .506) * .9);
    #endif
    albedo *= tint;
    vec3 clouds = albedo * (.004 + 1.26 * daylight) * (1. - .28 * limb);
    float scattering = smoothstep(-.12, .32, incidence) * pow(limb, 3.);
    gl_FragColor = vec4(clouds + haze * scattering * .58, 1.);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

const ringShader = shared + `
  void main() {
    #include <logdepthbuf_fragment>
    vec3 ray = normalize(sun / axis);
    vec3 point = p / axis;
    float miss = length(cross(point, ray));
    float light = dot(point, ray) > 0. ? 1. : mix(.026, 1., smoothstep(.993, 1.007, miss));
    float u = (length(p.xz) - span.x) / (span.y - span.x);
    vec4 dust = texture2D(strip, vec2(u, .5));
    gl_FragColor = vec4(dust.rgb * vec3(2.35, 2.06, 1.78) * light, dust.a);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

export function createPlanet(name: Planet, map: (url: string) => THREE.Texture) {
  const spec = worlds[name];
  const rings = 'rings' in spec ? spec.rings : null;
  const surface = map('/' + name + '.jpg');
  surface.wrapS = THREE.RepeatWrapping;
  const axis = new THREE.Vector3(1, spec.polar, 1);
  const sun = new THREE.Vector3(), eye = new THREE.Vector3();
  const uniforms = {
    surface: { value: surface },
    tint: { value: new THREE.Color(spec.tint) },
    haze: { value: new THREE.Color(spec.haze) },
    axis: { value: axis }, sun: { value: sun }, eye: { value: eye },
    strip: { value: rings ? map('/' + name + '-ring.png') : surface },
    span: { value: new THREE.Vector2(rings?.[0], rings?.[1]) },
    turn: { value: 0 },
  };
  const body = new THREE.Group();
  const segments = name === 'io' || name === 'europa' ? 48 : 144;
  const globe = new THREE.SphereGeometry(1, segments, segments / 2).scale(1, spec.polar, 1);
  body.add(new THREE.Mesh(globe, new THREE.ShaderMaterial({
    vertexShader, fragmentShader: globeShader, uniforms, defines: name === 'neptune' ? { NEPTUNE: 1 } : {},
  })));
  if (rings) {
    const band = new THREE.RingGeometry(rings[0], rings[1], 320).rotateX(-Math.PI / 2);
    body.add(new THREE.Mesh(band, new THREE.ShaderMaterial({
      vertexShader, fragmentShader: ringShader, uniforms,
      side: THREE.DoubleSide, transparent: true, depthWrite: false, forceSinglePass: true,
    })));
  }
  const inverse = new THREE.Quaternion();
  function illuminate(camera: THREE.Camera, light: THREE.DirectionalLight, turn: number) {
    inverse.copy(body.quaternion).invert();
    sun.copy(light.position).normalize().applyQuaternion(inverse);
    eye.subVectors(camera.position, body.position).applyQuaternion(inverse).divideScalar(body.scale.x);
    uniforms.turn.value = turn;
  }
  return { body, illuminate };
}
