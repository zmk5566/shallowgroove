#!/usr/bin/env node
// Preflight guard run locally and in GitHub CI before spending macOS/Windows runner minutes.
// Catches version drift, external sibling-repo paths, SDK pinning drift, and missing bundled assets.
import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const errors = [];
const checks = [];

function pass(msg) { checks.push(`OK: ${msg}`); }
function fail(msg) { errors.push(msg); }

const tagIndex = process.argv.indexOf('--tag');
const expectedTag = tagIndex >= 0 ? process.argv[tagIndex + 1] : process.env.SG_RELEASE_TAG;

const pkg = JSON.parse(await readFile(join(root, 'package.json'), 'utf8'));
const lock = JSON.parse(await readFile(join(root, 'package-lock.json'), 'utf8'));
const cmake = await readFile(join(root, 'native/CMakeLists.txt'), 'utf8');
const editionSrc = await readFile(join(root, 'desktop/edition.mjs'), 'utf8');
const runtimeDepsSrc = await readFile(join(root, 'desktop/runtime-dependencies.mjs'), 'utf8');

// 1. Version consistency across package.json, package-lock.json, and native/CMakeLists.txt.
const versionMatch = String(pkg.version || '').match(/^(\d+\.\d+\.\d+)(?:-[0-9A-Za-z.-]+)?$/);
if (!versionMatch) {
  fail(`package.json version "${pkg.version}" is not valid SemVer.`);
} else {
  const baseVersion = versionMatch[1];
  if (lock.version !== pkg.version) {
    fail(`package-lock.json top-level version (${lock.version}) != package.json (${pkg.version}). Run: npm run release:bump -- ${pkg.version}`);
  }
  if (lock.packages?.['']?.version !== pkg.version) {
    fail(`package-lock.json packages[""].version (${lock.packages?.['']?.version}) != package.json (${pkg.version}). Run: npm run release:bump -- ${pkg.version}`);
  }
  const cmakeMatch = cmake.match(/project\(ShallowGrooveNative VERSION (\d+\.\d+\.\d+) LANGUAGES C CXX\)/);
  if (!cmakeMatch) {
    fail('native/CMakeLists.txt is missing project(ShallowGrooveNative VERSION X.Y.Z LANGUAGES C CXX).');
  } else if (cmakeMatch[1] !== baseVersion) {
    fail(`native/CMakeLists.txt VERSION (${cmakeMatch[1]}) != package.json base version (${baseVersion}). Run: npm run release:bump -- ${pkg.version}`);
  } else {
    pass(`version synchronized (${pkg.version}, native base ${baseVersion})`);
  }
}

// 2. Optional Git tag match (used in release CI).
if (expectedTag) {
  const wanted = `v${pkg.version}`;
  if (expectedTag !== wanted) {
    fail(`Git tag "${expectedTag}" does not match package.json version "${wanted}". Bump package.json first or push tag "${wanted}".`);
  } else {
    pass(`tag ${expectedTag} matches package.json`);
  }
}

// 3. No external sibling-repo file: dependencies in package.json or package-lock.json.
const stagedRoots = new Set(['desktop', 'server', 'src', 'dist']);
const allDeps = {
  ...(pkg.dependencies || {}),
  ...(pkg.devDependencies || {}),
  ...(pkg.optionalDependencies || {}),
};
for (const [name, spec] of Object.entries(allDeps)) {
  if (typeof spec !== 'string' || !spec.startsWith('file:')) continue;
  const rel = spec.slice('file:'.length);
  if (rel.startsWith('..') || rel.startsWith('/')) {
    fail(`package.json dependency "${name}: ${spec}" points outside the repository and will break CI & desktop packaging.`);
    continue;
  }
  const full = resolve(root, rel);
  if (!existsSync(join(full, 'package.json'))) {
    fail(`package.json local dependency "${name}: ${spec}" does not exist at ${rel}/package.json.`);
    continue;
  }
  const topDir = rel.split('/')[0];
  if (name in (pkg.dependencies || {}) && !stagedRoots.has(topDir)) {
    fail(`Runtime local dependency "${name}: ${spec}" lives under "${topDir}/", which desktop/edition.mjs does not copy into staged desktop builds.`);
  }
}
for (const [pkgKey, entry] of Object.entries(lock.packages || {})) {
  if (pkgKey.startsWith('..') || (typeof entry?.resolved === 'string' && entry.resolved.startsWith('..'))) {
    fail(`package-lock.json contains external sibling path "${pkgKey}" (resolved: "${entry?.resolved ?? ''}"). Regenerate lockfile without ../ references.`);
  }
}
if (!errors.some(e => e.includes('outside the repository') || e.includes('external sibling'))) {
  pass('all local file: dependencies are self-contained inside staged repo directories');
}

// 4. Verify desktop/runtime-dependencies.mjs SDK_VERSION matches @deepseek-ai/dsh-sdk-client.
const sdkPin = runtimeDepsSrc.match(/const SDK_VERSION\s*=\s*['"]([^'"]+)['"]/);
const pkgSdk = pkg.dependencies?.['@deepseek-ai/dsh-sdk-client'];
if (!sdkPin) {
  fail('Could not read SDK_VERSION from desktop/runtime-dependencies.mjs.');
} else if (pkgSdk && sdkPin[1] !== pkgSdk) {
  fail(`desktop/runtime-dependencies.mjs SDK_VERSION (${sdkPin[1]}) != package.json @deepseek-ai/dsh-sdk-client (${pkgSdk}).`);
} else {
  pass(`DSH SDK version pin matches (${sdkPin[1]})`);
}

// 5. Verify desktop/edition.mjs skips nested node_modules when staging server/.
if (!editionSrc.includes("basename(path)!=='node_modules'")) {
  fail("desktop/edition.mjs should exclude nested 'node_modules' when staging server/ so npm ci starts clean.");
} else {
  pass('desktop/edition.mjs excludes nested node_modules during staging');
}

// 6. Verify bundled HexConnect sources exist in-repo.
const requiredInRepo = [
  'hexconnect/connect.py',
  'hexconnect/requirements.txt',
  'hexconnect/desktop/launcher.py',
  'hexconnect/desktop/prepare-windows.py',
  'hexconnect/shared/frontend/channel_catalog.json',
  'server/music-plugin/index.mjs',
  'server/hexblocks-plugins/dsh-service/lib/index.js',
  'server/hexblocks-plugins/dsh-tools/lib/index.js',
  'server/hexblocks-plugins/dsh-skills/lib/index.js',
];
const missing = requiredInRepo.filter(rel => !existsSync(join(root, rel)));
if (missing.length) {
  fail(`Missing bundled in-repo runtime files: ${missing.join(', ')}`);
} else {
  pass('all bundled HexConnect and HexBlocks DSH plugin files are present in-repo');
}

for (const line of checks) console.log(line);
if (errors.length) {
  console.error('\nRelease preflight FAILED:');
  for (const err of errors) console.error(`  - ${err}`);
  process.exit(1);
}
console.log('\nRelease preflight passed.');
