#!/usr/bin/env node
// Synchronize version across package.json, package-lock.json, and native/CMakeLists.txt.
// Usage:
//   node scripts/version.mjs --current
//   node scripts/version.mjs 0.6.0-pre.5
//   node scripts/version.mjs 0.7.0
import { readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const pkgPath = join(root, 'package.json');
const lockPath = join(root, 'package-lock.json');
const cmakePath = join(root, 'native/CMakeLists.txt');

const SEMVER_RE = /^(\d+\.\d+\.\d+)(?:-(?:pre|alpha|beta|rc)\.\d+)?$/;

const arg = process.argv[2];
const pkg = JSON.parse(await readFile(pkgPath, 'utf8'));
const lock = JSON.parse(await readFile(lockPath, 'utf8'));
const cmake = await readFile(cmakePath, 'utf8');
const cmakeMatch = cmake.match(/project\(ShallowGrooveNative VERSION (\d+\.\d+\.\d+) LANGUAGES C CXX\)/);

if (!arg || arg === '--current') {
  console.log(`package.json:          ${pkg.version}`);
  console.log(`package-lock.json:     ${lock.version} (packages[""]: ${lock.packages?.['']?.version})`);
  console.log(`native/CMakeLists.txt: ${cmakeMatch?.[1] ?? 'NOT FOUND'}`);
  process.exit(0);
}

const nextVersion = arg.replace(/^v/, '');
const match = nextVersion.match(SEMVER_RE);
if (!match) {
  console.error(`Invalid version "${arg}". Expected X.Y.Z or X.Y.Z-(pre|alpha|beta|rc).N`);
  process.exit(1);
}
const baseVersion = match[1];
if (!cmakeMatch) {
  console.error('Could not find project(ShallowGrooveNative VERSION ...) in native/CMakeLists.txt');
  process.exit(1);
}

const prevVersion = pkg.version;
pkg.version = nextVersion;
lock.version = nextVersion;
if (lock.packages?.['']) lock.packages[''].version = nextVersion;

const updatedCmake = cmake.replace(
  /project\(ShallowGrooveNative VERSION \d+\.\d+\.\d+ LANGUAGES C CXX\)/,
  `project(ShallowGrooveNative VERSION ${baseVersion} LANGUAGES C CXX)`,
);

await writeFile(pkgPath, JSON.stringify(pkg, null, 2) + '\n');
await writeFile(lockPath, JSON.stringify(lock, null, 2) + '\n');
await writeFile(cmakePath, updatedCmake);

console.log(`Bumped version: ${prevVersion} -> ${nextVersion} (native CMake base: ${baseVersion})`);
console.log('');
console.log('Next steps to trigger GitHub release build:');
console.log('  1. npm run check:release && npm test && npm run build');
console.log(`  2. git add package.json package-lock.json native/CMakeLists.txt && git commit -m "chore(release): v${nextVersion}"`);
console.log(`  3. git tag v${nextVersion} && git push origin HEAD v${nextVersion}`);
