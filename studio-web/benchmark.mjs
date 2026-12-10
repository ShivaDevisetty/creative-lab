import { chromium } from 'playwright';
import { readdir, readFile } from 'node:fs/promises';
import { gzipSync } from 'node:zlib';
import { performance } from 'node:perf_hooks';

const baseURL = 'http://127.0.0.1:8765';
const browser = await chromium.launch({ channel: process.env.STUDIO_BROWSER || undefined });
const output = { initial_ms: [], api: {}, scripts: [] };
try {
  for (let iteration = 0; iteration < 5; iteration++) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 960 }, reducedMotion: 'reduce' });
    const start = performance.now();
    await page.goto(baseURL);
    await page.getByRole('heading', { name: /^(Continue working|Start a project)$/ }).waitFor();
    output.initial_ms.push(Math.round(performance.now() - start));
    if (iteration === 4) {
      for (const route of ['catalog', 'projects', 'jobs', 'engines']) {
        output.api[route] = await page.evaluate(async route => {
          const ms = [];
          let bytes = 0;
          for (let sample = 0; sample < 15; sample++) {
            const start = performance.now();
            const response = await fetch('/api/' + route);
            if (!response.ok) throw new Error('Benchmark request failed: ' + response.status);
            const body = await response.arrayBuffer();
            ms.push(performance.now() - start);
            bytes = body.byteLength;
          }
          ms.sort((a, b) => a - b);
          return { p50_ms: ms[7], p95_ms: ms[14], bytes };
        }, route);
      }
    }
    await page.close();
  }
  const assetDirectory = new URL('dist/assets/', import.meta.url);
  for (const name of (await readdir(assetDirectory)).sort()) {
    if (!name.endsWith('.js')) continue;
    const data = await readFile(new URL(name, assetDirectory));
    output.scripts.push({ name, bytes: data.length, gzip: gzipSync(data).length });
  }
  console.log(JSON.stringify(output, null, 2));
} finally {
  await browser.close();
}
