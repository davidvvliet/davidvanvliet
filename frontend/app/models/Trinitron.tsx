import { useEffect, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";

// The numbers match the existing two detents of the model's channel dial.
// These are demonstration signals, not a reconstruction of a broadcast schedule.
export type Channel = 6 | 9;

// A static colour and geometry test card. Draw once per tune, never per frame.
function testCard() {
  const canvas = document.createElement("canvas");
  canvas.width = 768;
  canvas.height = 640;
  const g = canvas.getContext("2d")!;
  const rect = (colour: string, x: number, y: number, w: number, h: number) => {
    g.fillStyle = colour;
    g.fillRect(x, y, w, h);
  };
  const bars = ["#f8f6ed", "#f4dd37", "#32d5d8", "#40c560", "#d046bd", "#eb4238", "#364ebe"];
  const ink = "#131728", white = "#f5f5ec";
  rect("#4d565c", 0, 0, 768, 640);
  for (let i = 0; i <= 12; i++) {
    rect("#b5bdba", 64 * i - 1, 0, 2, 640);
    rect("#b5bdba", 0, 64 * i - 1, 768, 2);
  }
  for (let i = 0; i < 24; i++) {
    const colour = i % 2 ? ink : white;
    for (const y of [0, 608]) rect(colour, i * 32, y, 32, 32);
    for (const x of [0, 736]) rect(colour, x, i * 32, 32, 32);
  }
  g.beginPath();
  g.arc(384, 320, 275, 0, Math.PI * 2);
  g.strokeStyle = white;
  g.lineWidth = 7;
  g.stroke();
  g.clip();
  rect(ink, 0, 0, 768, 640);
  bars.forEach((c, i) => rect(c, 104 + 80 * i, 115, 80, 180));
  for (let i = 0; i < 8; i++) {
    const value = 255 - i * 35;
    rect(`rgb(${value},${value},${value})`, 104 + i * 70, 348, 70, 90);
  }
  for (let i = 0; i < 5; i++) {
    const step = 12 - 2.5 * i;
    for (let x = 144 + 96 * i; x < 240 + 96 * i; x += step)
      rect(white, x, 453, step / 2, 70);
  }
  rect(white, 0, 318, 768, 4);
  rect(white, 382, 0, 4, 640);
  rect(ink, 359, 295, 50, 50);
  rect(white, 365, 318, 38, 4);
  rect(white, 382, 301, 4, 38);
  return new THREE.CanvasTexture(canvas);
}

// Use the actual cylindrical glass. Leave its specular reflections in place.
// Filter out the simulated field lines and aperture grille once they become
// subpixel. The horizontal pitch is the midpoint of the small-tube range in
// Ohkoshi (1973), as in the cutaway. The warm-up timing is illustrative.
function phosphor(shader: THREE.WebGLProgramParametersWithUniforms, warm: { value: number }, crop: THREE.Vector2) {
  shader.uniforms.crop = { value: crop };
  shader.uniforms.warm = warm;
  shader.fragmentShader = "uniform vec2 crop; uniform float warm;\n" + shader.fragmentShader.replace("#include <emissivemap_fragment>", `
    vec2 picture = (vEmissiveMapUv - .5) * vec2(272./256., 231./215.);
    float edge = smoothstep(.46, .53, max(abs(picture.x), abs(picture.y)));
    vec2 signalUV = picture * crop + .5;
    vec3 signal = texture2D(emissiveMap, signalUV).rgb;
    #ifdef DECODE_VIDEO_TEXTURE_EMISSIVE
      signal = sRGBTransferEOTF(vec4(signal,1.)).rgb;
    #endif
    float row = (picture.y + .5) * 240.;
    float triad = (picture.x + .5) * (256. / .55);
    float scan = 1. - .18 * cos(6.283185 * row) * (1. - smoothstep(.18, .5, fwidth(row)));
    vec3 grille = 1. + .28 * cos(6.283185 * triad + vec3(0., 2.094, 4.189))
                 * (1. - smoothstep(.18, .5, fwidth(triad)));
    float open = smoothstep(abs(picture.y), abs(picture.y) + .075, .6 * warm);
    float gain = open * (1. - edge) * (1. - .64 * dot(picture, picture));
    diffuseColor.rgb *= 1. - .88 * open;
    totalEmissiveRadiance += 1.27 * gain * signal * grille * scan;
  `);
}

export default function Trinitron({ scene, channel, reduced }: {
  scene: THREE.Object3D; channel: Channel; reduced: boolean;
}) {
  const warm = useRef({ value: 0 });
  useFrame((_, dt) => { warm.current.value = Math.min(1, warm.current.value + 2.6 * dt); });
  useEffect(() => {
    const face = scene.getObjectByName("faceplate") as THREE.Mesh | undefined;
    if (!face || !(face.material instanceof THREE.MeshStandardMaterial)) return;
    const glass = face.material;
    const original = glass.onBeforeCompile;
    const cacheKey = glass.customProgramCacheKey;
    let active = true;
    let stopVideo: (() => void) | undefined;
    let movie: THREE.VideoTexture | undefined;
    let still: THREE.Texture | undefined;
    const crop = new THREE.Vector2();
    const tune = (source: THREE.Texture) => {
      if (!active) return;
      // Overscan the longer axis so the archive keeps its original proportions.
      const image = source.image as HTMLVideoElement | HTMLImageElement | HTMLCanvasElement;
      const ratio = "videoWidth" in image ? image.videoWidth / image.videoHeight : image.width / image.height;
      const scale = ratio / (256 / 215);
      crop.set(Math.min(1, 1 / scale), Math.min(1, scale));
      source.colorSpace = THREE.SRGBColorSpace;
      source.flipY = false; // glTF origin is upper left
      source.needsUpdate = true;
      glass.emissiveMap = source;
      glass.needsUpdate = true;
    };
    warm.current.value = reduced ? 1 : 0;
    glass.onBeforeCompile = shader => phosphor(shader, warm.current, crop);
    glass.customProgramCacheKey = () => "kv1310-phosphor";
    const card = testCard();
    tune(card);
    if (channel === 9) {
      // NASA's restored first step. Use the still with reduced motion, while
      // buffering, or if the browser blocks playback or can't decode WebM.
      still = new THREE.TextureLoader().load("/apollo11-step.jpg", image => {
        if (!movie) tune(image);
      });
      if (!reduced) {
        const clip = document.createElement("video");
        clip.muted = clip.playsInline = clip.loop = true;
        clip.onplaying = () => {
          if (!active || movie) return;
          movie = new THREE.VideoTexture(clip);
          tune(movie);
        };
        clip.onerror = () => {
          movie?.dispose();
          movie = undefined;
          tune(still?.image ? still : card);
        };
        clip.src = "/apollo11-step.webm";
        const sync = () => {
          if (document.hidden) clip.pause();
          else void clip.play().catch(() => {}); // the still remains usable
        };
        document.addEventListener("visibilitychange", sync);
        sync();
        stopVideo = () => {
          document.removeEventListener("visibilitychange", sync);
          clip.onerror = clip.onplaying = null;
          clip.pause();
          clip.removeAttribute("src");
          clip.load();
        };
      }
    }
    return () => {
      active = false;
      stopVideo?.();
      glass.onBeforeCompile = original;
      glass.customProgramCacheKey = cacheKey;
      glass.emissiveMap = null;
      glass.needsUpdate = true;
      card.dispose();
      still?.dispose();
      movie?.dispose();
    };
  }, [scene, channel, reduced]);
  return null;
}

// A single GLB surface replaces a mesh, material and fade per line segment.
// The exported timing is also what drives the deflection yoke in Blender.
// In glTF, (0, 0) is the upper left, where the first line starts.
export function Sweep({ scene, start }: { scene: THREE.Object3D; start: number | null }) {
  const time = useRef({ value: -1 });
  const sheet = useRef<{ material: THREE.Material; end: number } | null>(null);
  useFrame(() => {
    time.current.value = start === null ? -1 : (performance.now() - start) / 1000;
    if (sheet.current) sheet.current.material.visible = time.current.value < sheet.current.end;
  });
  useEffect(() => {
    const raster = scene.getObjectByName("raster") as THREE.Mesh | undefined;
    if (!raster || !(raster.material instanceof THREE.MeshStandardMaterial)) return;
    const [lines, t0, period, active, fill, persist] = raster.userData.raster;
    const mat = raster.material;
    sheet.current = { material: mat, end: t0 + lines * period + persist };
    mat.onBeforeCompile = shader => {
      shader.uniforms.elapsed = time.current;
      shader.uniforms.scan = { value: new THREE.Vector4(lines, t0, period, active) };
      shader.uniforms.trail = { value: new THREE.Vector2(fill, persist) };
      shader.vertexShader = "varying vec2 scanUV;\n" + shader.vertexShader.replace(
        "#include <uv_vertex>", "#include <uv_vertex>\nscanUV = uv;");
      shader.fragmentShader = `
        varying vec2 scanUV;
        uniform vec4 scan;
        uniform vec2 trail;
        uniform float elapsed;
      ` + shader.fragmentShader.replace("#include <color_fragment>", `
        #include <color_fragment>
        float line = scanUV.y * scan.x;
        float age = elapsed - (scan.y + floor(line) * scan.z + scanUV.x * scan.w);
        float aa = clamp(fwidth(line), .01, .5);
        float light = 1. - smoothstep(.5 * trail.x - aa, .5 * trail.x + aa, abs(fract(line) - .5));
        if (age < 0. || age > trail.y || light <= 0.) discard;
        diffuseColor.a *= light * (1. - smoothstep(0., trail.y, age));
      `);
    };
    mat.needsUpdate = true;
  }, [scene]);
  return null;
}
