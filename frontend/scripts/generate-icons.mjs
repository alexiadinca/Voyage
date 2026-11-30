// Renders src/app/icon.svg into the raster icons Next.js serves from src/app:
//   favicon.ico    16, 32 and 48 px (for browsers and tools that ignore SVG icons)
//   apple-icon.png 180 px (iOS home screen)
// Run after changing the logo: node scripts/generate-icons.mjs
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import sharp from "sharp";

const appDir = fileURLToPath(new URL("../src/app/", import.meta.url));
const svg = await readFile(`${appDir}icon.svg`);

const png = (size) =>
  sharp(svg, { density: 72 * (size / 64) * 4 })
    .resize(size, size)
    .png()
    .toBuffer();

/** Packs PNG images into an .ico container (PNG-in-ICO, supported by every current browser). */
function toIco(images) {
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(images.length, 4);

  let offset = 6 + images.length * 16;
  const entries = images.map(({ size, data }) => {
    const entry = Buffer.alloc(16);
    entry.writeUInt8(size >= 256 ? 0 : size, 0);
    entry.writeUInt8(size >= 256 ? 0 : size, 1);
    entry.writeUInt8(0, 2);
    entry.writeUInt8(0, 3);
    entry.writeUInt16LE(1, 4);
    entry.writeUInt16LE(32, 6);
    entry.writeUInt32LE(data.length, 8);
    entry.writeUInt32LE(offset, 12);
    offset += data.length;
    return entry;
  });

  return Buffer.concat([header, ...entries, ...images.map(({ data }) => data)]);
}

const icoSizes = [16, 32, 48];
const icoImages = await Promise.all(
  icoSizes.map(async (size) => ({ size, data: await png(size) })),
);
await writeFile(`${appDir}favicon.ico`, toIco(icoImages));
await writeFile(`${appDir}apple-icon.png`, await png(180));

console.log("Wrote src/app/favicon.ico and src/app/apple-icon.png");
