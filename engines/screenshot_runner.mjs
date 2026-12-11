// One authorized page screenshot for the Auto Video Editor, using the pinned puppeteer-core from the
// HyperFrames engine and a fresh temporary browser profile (no cookies, logins or extensions).
// Every request is checked: only https (or data/blob) to hosts that resolve to public addresses.
// Usage: node screenshot_runner.mjs <puppeteer-core dir> <browser> <url> <out.png> <width> <height>
import { createRequire } from 'node:module';
import { lookup } from 'node:dns/promises';
import net from 'node:net';
import path from 'node:path';

const [moduleDir, browserPath, url, out, width, height] = process.argv.slice(2);
const require = createRequire(path.resolve(moduleDir, 'package.json'));
const puppeteer = require('puppeteer-core');

const blocked = new net.BlockList();
for (const [address, prefix] of [['0.0.0.0', 8], ['10.0.0.0', 8], ['100.64.0.0', 10], ['127.0.0.0', 8], ['169.254.0.0', 16],
  ['172.16.0.0', 12], ['192.0.0.0', 24], ['192.168.0.0', 16], ['198.18.0.0', 15], ['224.0.0.0', 3]]) blocked.addSubnet(address, prefix, 'ipv4');
for (const [address, prefix] of [['::', 127], ['fc00::', 7], ['fe80::', 10], ['ff00::', 8], ['64:ff9b::', 96]]) blocked.addSubnet(address, prefix, 'ipv6');

// IPv4 rules also match IPv4-mapped IPv6 addresses (::ffff:a.b.c.d), so those need no rule of their own.
const hosts = new Map();
// ponytail: checks DNS once per host; Chrome resolves again, so DNS rebinding is not fully prevented. Add a pinned proxy if needed.
async function publicHost(host) {
  if (!hosts.has(host)) {
    hosts.set(host, lookup(host, { all: true, verbatim: true })
      .then(rows => rows.length > 0 && rows.every(row => !blocked.check(row.address, row.family === 6 ? 'ipv6' : 'ipv4')))
      .catch(() => false));
  }
  return hosts.get(host);
}

const browser = await puppeteer.launch({
  executablePath: browserPath, headless: true,
  args: ['--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-sync', '--disable-background-networking',
    '--disable-component-update', '--disable-features=Translate,OptimizationHints,MediaRouter', '--hide-scrollbars'],
});
const report = { requested: url, requests: 0, blocked: [] };
try {
  const page = await browser.newPage();
  await page.setBypassServiceWorker(true);
  await page.setViewport({ width: Number(width), height: Number(height), deviceScaleFactor: 1 });
  await page.setRequestInterception(true);
  page.on('request', request => {
    const target = new URL(request.url());
    report.requests += 1;
    const check = ['data:', 'blob:'].includes(target.protocol) ? Promise.resolve(true)
      : target.protocol === 'https:' && !target.username && !target.password ? publicHost(target.hostname) : Promise.resolve(false);
    check.then(ok => {
      if (ok) return request.continue();
      if (report.blocked.length < 50) report.blocked.push(target.protocol + '//' + target.hostname);
      return request.abort('blockedbyclient');
    }).catch(() => {});
  });
  const response = await page.goto(url, { waitUntil: 'networkidle2', timeout: 45000 });
  await new Promise(resolve => setTimeout(resolve, 600));
  await page.screenshot({ path: out, type: 'png' });
  Object.assign(report, { final_url: page.url(), status: response ? response.status() : null, title: (await page.title()).slice(0, 200),
    browser: await browser.version() });
} finally {
  await browser.close();
}
process.stdout.write(JSON.stringify(report));
