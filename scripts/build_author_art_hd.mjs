// 默认全尺寸；--thumbnails 从原图单次缩放至 384px，再无损编码。
import { createRequire } from 'node:module';
import { readFile, readdir, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const sharp = require('sharp');
const source = new URL('../assets/author-art/selected/', import.meta.url);
const output = new URL('../frontend/public/art/authors/', import.meta.url);
const thumbnails = process.argv.includes('--thumbnails');
const files = (await readdir(source)).filter(name => (thumbnails ? /-avatar\.png$/ : /-(avatar|hero)\.png$/).test(name)).sort();
if (files.length !== (thumbnails ? 20 : 40)) throw new Error(`原图数量不匹配：${files.length}`);
const manifest = [];
for (const name of files) {
  const original = await readFile(new URL(name, source));
  const pipeline = sharp(original);
  if (thumbnails) pipeline.resize({ width: 384, height: 384, fit: 'inside', withoutEnlargement: true });
  const before = await pipeline.ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const encoded = await sharp(before.data, { raw: before.info }).webp({ lossless: true, effort: 6 }).toBuffer();
  const after = await sharp(encoded).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  if (before.info.width !== after.info.width || before.info.height !== after.info.height || !before.data.equals(after.data)) {
    throw new Error(`像素校验失败：${name}`);
  }
  const sha256 = createHash('sha256').update(encoded).digest('hex');
  const stem = name.replace('.png', '');
  const filename = `${stem}-${thumbnails ? 'thumb384' : 'hd'}-${sha256.slice(0, 12)}.webp`;
  await writeFile(new URL(filename, output), encoded);
  manifest.push({ stem, filename, width: after.info.width, height: after.info.height,
    byte_size: encoded.length, sha256, pixel_verified: true });
}
await writeFile(new URL(`../assets/author-art/${thumbnails ? 'thumbnail' : 'hd'}-manifest.json`, import.meta.url), JSON.stringify(manifest, null, 2) + '\n');
console.log(JSON.stringify({ count: manifest.length, bytes: manifest.reduce((sum, file) => sum + file.byte_size, 0), pixel_verified: true }));
