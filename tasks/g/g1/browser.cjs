const { createServer } = require('node:http');
const { createReadStream } = require('node:fs');
const { realpath, stat } = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require('playwright-core');

const MIME = {
  '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.wav': 'audio/wav',
  '.woff2': 'font/woff2', '.wasm': 'application/wasm',
};

async function serve(directory) {
  const root = await realpath(directory);
  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url, 'http://127.0.0.1');
      const name = decodeURIComponent(url.pathname);
      const file = await realpath(path.join(root, name === '/' ? 'index.html' : name));
      if (!file.startsWith(root + path.sep) || !(await stat(file)).isFile() || !['GET', 'HEAD'].includes(req.method)) {
        res.writeHead(404).end();
        return;
      }
      res.writeHead(200, {
        'Content-Type': MIME[path.extname(file)] || 'application/octet-stream',
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
      });
      if (req.method === 'HEAD') res.end();
      else createReadStream(file).on('error', () => res.destroy()).pipe(res);
    } catch {
      if (!res.headersSent) res.writeHead(req.url === '/favicon.ico' ? 204 : 404);
      res.end();
    }
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  return { server, url: 'http://127.0.0.1:' + server.address().port };
}

async function withBrowser(directory, fn) {
  const { server, url } = await serve(directory);
  let browser;
  try {
    browser = await chromium.launch({ args: ['--disable-dev-shm-usage', '--no-sandbox'] });
    return await fn(browser, url);
  } finally {
    try {
      if (browser) await browser.close();
    } finally {
      server.closeAllConnections();
      server.close();
    }
  }
}

async function newPage(browser, url, width = 1280, height = 800) {
  const page = await browser.newPage({ viewport: { width, height }, serviceWorkers: 'block' });
  const errors = [];
  const append = text => { if (errors.length < 100) errors.push(String(text).slice(0, 500)); };
  page.setDefaultTimeout(1500);
  await page.addInitScript(() => {
    let seed = 17217;
    Math.random = () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    };
  });
  page.on('pageerror', error => append(error.message));
  page.on('console', message => {
    if (message.type() === 'error') append(message.text());
  });
  await page.context().route('**/*', route => {
    const request = route.request().url();
    return request.startsWith(url + '/') ? route.continue() : route.abort();
  });
  try {
    await page.clock.install({ time: new Date('2026-01-01T00:00:00Z') });
    await page.clock.pauseAt(new Date('2026-01-01T00:00:01Z'));
    const response = await page.goto(url + '/', { waitUntil: 'load', timeout: 5000 });
    if (!response?.ok()) throw new Error('index.html returned HTTP ' + response?.status());
  } catch (error) {
    await page.context().close();
    throw error;
  }
  return { page, errors };
}

module.exports = { newPage, withBrowser };
