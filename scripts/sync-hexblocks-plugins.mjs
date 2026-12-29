#!/usr/bin/env node
// Sync built @hexblocks/dsh-* packages from a sibling ../hexblocks checkout into
// server/hexblocks-plugins/ so ShallowGroove builds, tests, and packages
// cleanly without requiring external sibling repositories on CI or clean machines.
import { cp, mkdir, readdir, rm } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { basename, join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const sourceRoot = resolve(process.argv[2] || join(root, '../hexblocks/packages'));
const targetRoot = join(root, 'server/hexblocks-plugins');
const packages = ['dsh-service', 'dsh-tools', 'dsh-skills'];

for (const name of packages) {
  const src = join(sourceRoot, name);
  if (!existsSync(join(src, 'package.json')) || !existsSync(join(src, 'lib'))) {
    throw Error(`Missing built HexBlocks package at ${src} (expected package.json and lib/)`);
  }
}

await rm(targetRoot, { recursive: true, force: true });
await mkdir(targetRoot, { recursive: true });

for (const name of packages) {
  const src = join(sourceRoot, name);
  const dst = join(targetRoot, name);
  await mkdir(dst, { recursive: true });
  await cp(join(src, 'package.json'), join(dst, 'package.json'));
  if (existsSync(join(src, 'README.md'))) {
    await cp(join(src, 'README.md'), join(dst, 'README.md'));
  }
  await cp(join(src, 'lib'), join(dst, 'lib'), {
    recursive: true,
    filter: p => !basename(p).endsWith('.map'),
  });
  if (existsSync(join(src, 'skills'))) {
    await cp(join(src, 'skills'), join(dst, 'skills'), { recursive: true });
  }
  const files = await readdir(join(dst, 'lib'));
  console.log(`Synced @hexblocks/${name} (${files.length} files in lib/)`);
}
