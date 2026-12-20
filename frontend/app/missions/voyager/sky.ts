import * as THREE from 'three';

// Seeded star field, denser in a diagonal band. Static positions also keep
// paused and reverse-seeked frames identical.
export function sky() {
  const count = 4800;
  const position = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);
  let seed = 809;
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < count; i++) {
    const band = i < 1750;
    const x = 2400 * (rand() - .5);
    position[3 * i] = x;
    position[3 * i + 1] = band ? .35 * x + (rand() + rand() + rand() - 1.5) * 195 : 1400 * (rand() - .5);
    position[3 * i + 2] = -1320;
    const magnitude = .019 + (band ? .14 : .84) * rand() ** 7;
    const warm = rand() < .16;
    colors[3 * i] = (warm ? 1 : .65) * magnitude;
    colors[3 * i + 1] = .81 * magnitude;
    colors[3 * i + 2] = (warm ? .52 : 1) * magnitude;
  }
  const field = new THREE.BufferGeometry();
  field.setAttribute('position', new THREE.BufferAttribute(position, 3));
  field.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  const stars = new THREE.Points(field, new THREE.PointsMaterial({
    size: .9, sizeAttenuation: false, vertexColors: true,
  }));

  // The solar disk is unresolved in the final shot. Its exposure bloom
  // contracts as we pull away. One depth-tested quad lets the bus occult it.
  const sun = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec2 offset;
      void main() {
        offset = uv - .5;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
        #include <logdepthbuf_vertex>
      }
    `,
    fragmentShader: `
      #include <logdepthbuf_pars_fragment>
      varying vec2 offset;
      void main() {
        #include <logdepthbuf_fragment>
        vec2 d = abs(offset);
        float r = length(d);
        float bloom = .065 / (1. + 165. * r*r) + .5 / (1. + 4100. * r*r);
        float flare = .3 * exp(-160. * r * r - 200. * min(d.x, d.y));
        vec3 light = vec3(1., .71, .4) * bloom + vec3(flare + 3. * exp(-16000. * r*r));
        gl_FragColor = vec4(light, 1. - smoothstep(.22, .5, r));
        #include <colorspace_fragment>
      }
    `,
  }));
  return { stars, sun };
}
