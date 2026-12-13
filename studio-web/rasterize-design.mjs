import { readFileSync, writeFileSync } from 'node:fs';
import { Resvg } from '@resvg/resvg-js';

const [, , source, output] = process.argv;
const svg = readFileSync(source);
// Without a default, text falls back to the first system font (a condensed display face on Windows).
writeFileSync(output, new Resvg(svg, { font: { loadSystemFonts: true, defaultFontFamily: 'Arial' } }).render().asPng(), { flag: 'wx' });
