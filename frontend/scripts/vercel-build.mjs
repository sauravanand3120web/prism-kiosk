// Build the static frontend for Vercel (ADR-0034).
//
// The checked-in page leaves <meta name="prism-api-base"> empty so local development and the
// browser E2E suite talk to their own backend, and the VPS deploy serves page + API on one origin.
// On Vercel the API is a separate project, so this copies the site into dist/ and writes the API
// origin from PRISM_API_BASE into that copy. Nothing in the source tree is modified.
//
//   PRISM_API_BASE=https://prism-api.example.vercel.app node scripts/vercel-build.mjs
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const OUT = join(ROOT, 'dist');
const ASSETS = ['index.html', 'css', 'js'];
const EMPTY_META = '<meta name="prism-api-base" content="">';

function fail(msg) {
    console.error(`vercel-build: ${msg}`);
    process.exit(1);
}

const base = (process.env.PRISM_API_BASE || '').trim().replace(/\/+$/, '');
if (!base && process.env.VERCEL) {
    // A Vercel build without it would ship a page whose every check 404s — the bug this fixes.
    fail('PRISM_API_BASE is not set for this Vercel environment. Set it to the API origin, e.g. https://<api>.vercel.app');
}
if (base && !/^https:\/\/[A-Za-z0-9.-]+(:\d+)?$/.test(base)) {
    fail(`PRISM_API_BASE must be a bare https origin with no path, got "${base}"`);
}

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
for (const a of ASSETS) {
    if (!existsSync(join(ROOT, a))) fail(`missing ${a}`);
    cpSync(join(ROOT, a), join(OUT, a), { recursive: true });
}

const page = join(OUT, 'index.html');
const html = readFileSync(page, 'utf8');
if (html.split(EMPTY_META).length !== 2) fail(`expected exactly one ${EMPTY_META} in index.html`);
writeFileSync(page, html.replace(EMPTY_META, `<meta name="prism-api-base" content="${base}">`));
console.log(`vercel-build: dist/ ready; API base = ${base || '(same origin)'}`);
