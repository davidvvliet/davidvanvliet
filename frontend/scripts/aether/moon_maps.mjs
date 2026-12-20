// From frontend, run node scripts/aether/moon_maps.mjs to refresh the smaller
// orbital textures from the CGI Moon Kit maps already checked into the repo.
import sharp from "sharp";

const root = "public/models/aether-launch/";
sharp.concurrency(1);
for (const [name, target, width] of [
  ["moon-8k", "moon-4k", 4096],
  ["moon-normal", "moon-normal-2k", 2048],
]) {
  await sharp(root + name + ".jpg")
    .resize(width)
    // The tangent normal's X and Y components need full chroma resolution.
    .jpeg({ quality: 90, chromaSubsampling: "4:4:4" })
    .toFile(root + target + ".jpg");
}
