import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { Resvg } from '@resvg/resvg-js';

// Input is the renderer's private directory of generated SVG frames.
const [, , directory, frames] = process.argv;
const count = Number(frames);
if (!directory || !Number.isInteger(count) || count < 1 || count > 720) {
  throw new Error('Invalid motion frame sequence');
}
for (let index = 0; index < count; index++) {
  const stem = 'frame-' + String(index).padStart(5, '0');
  const source = readFileSync(join(directory, stem + '.svg'));
  const renderer = new Resvg(source, { font: { loadSystemFonts: true } });
  writeFileSync(join(directory, stem + '.png'), renderer.render().asPng(), { flag: 'wx' });
}
