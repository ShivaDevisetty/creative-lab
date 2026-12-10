import { readFileSync, writeFileSync } from 'node:fs';
import { Resvg } from '@resvg/resvg-js';

const [, , source, output] = process.argv;
const svg = readFileSync(source);
writeFileSync(output, new Resvg(svg).render().asPng(), { flag: 'wx' });
