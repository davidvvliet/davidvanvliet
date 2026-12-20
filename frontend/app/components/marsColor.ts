import type { MeshBasicMaterial } from 'three';

// Approximate visible colour with the same surface features and UVs. Reference:
// https://science.nasa.gov/asset/hubble/true-color-image-of-mars/
// The middle 170px square of the 482px STScI image has median sRGB 172/122/59,
// vs 135/86/64 for the middle 60% in latitude of our equirectangular texture.
// Match the midtones and narrower contrast of the dusty globe, preserving ice.
// This is a display approximation, not a seasonally varying atmosphere model.
export function marsColor(material: MeshBasicMaterial) {
  material.onBeforeCompile = shader => {
    shader.vertexShader = 'varying float incidence;\n' + shader.vertexShader.replace('#include <project_vertex>', `
      #include <project_vertex>
      incidence = max(0., dot(normalize(normalMatrix * normal), normalize(-mvPosition.xyz)));
    `);
    shader.fragmentShader = 'varying float incidence;\n' + shader.fragmentShader.replace('#include <map_fragment>', `
      #include <map_fragment>
      #ifdef USE_MAP
        vec3 original = sRGBTransferOETF(diffuseColor).rgb;
        vec3 dust = original * vec3(.75, .68, .64) + vec3(.277, .249, .075);
        vec3 surface = mix(dust, original, smoothstep(.54, .82, original.g));
        float edge = pow(1. - clamp(incidence, 0., 1.), 2.);
        surface = mix(surface, vec3(.72, .76, .84), .36 * edge);
        diffuseColor.rgb = sRGBTransferEOTF(vec4(surface * (1. - .22 * edge), 1.)).rgb;
      #endif
    `);
  };
}
