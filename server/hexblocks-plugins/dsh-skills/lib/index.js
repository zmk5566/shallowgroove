import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { BUNDLED_SKILL_RANK } from '@deepseek-ai/dsh-skill';
export const name = 'hexblocks-skills';
export const inject = ['skills'];
const PROVIDER_NAME = 'hexblocks';
const SKILLS_DIR = fileURLToPath(new URL('../skills/', import.meta.url));
const RESOURCE_BASE = { kind: 'directory', path: SKILLS_DIR };
const SKILL_SPECS = [
    {
        name: 'hexblocks-eca-v4',
        file: 'hexblocks-eca-v4.md',
        description: 'Complete HexBlocks ECA v4 rule schema, reference types (SLOT/CONST/VC/VAR), virtual channel ops, actuator commands, and cooperative timing semantics (TRIGGER/WHILE_TRUE/STREAM). Load before authoring or repairing HexBlocks ECA programs.',
    },
    {
        name: 'hexblocks-hardware-catalog',
        file: 'hexblocks-hardware-catalog.md',
        description: 'HexBlocks physical kit BOM, sensor/actuator capabilities, channel maps, HEX25 spiral touch mapping, Motor Hub, and Luckfox Faust synthesizer details. Load when recommending modules or diagnosing physical hardware.',
    },
    {
        name: 'hexblocks-diy-device',
        file: 'hexblocks-diy-device.md',
        description: 'Guide to building self-describing $D custom hardware (channels 128..239), standalone BLE NUS firmware, and Python /api/ingress bridges (e.g. joysticks, CyHulu, cameras, virtual sensors) for HexBlocks.',
    },
    {
        name: 'hexblocks-cross-ecosystem',
        file: 'hexblocks-cross-ecosystem.md',
        description: 'Patterns for combining HexBlocks physical sensors/actuators/ECA with ShallowGroove audio/Faust DSP, CyHulu/stage visuals, OSC, and other DSH plugins (coding, voice, schedule, MCP).',
    },
];
const CANDIDATES = SKILL_SPECS.map(spec => ({
    name: spec.name,
    description: spec.description,
    invocation: { modelInvocable: true, userInvocable: true },
    provider: PROVIDER_NAME,
    source: 'bundled',
    resourceBase: RESOURCE_BASE,
    rank: BUNDLED_SKILL_RANK,
    locator: new URL(`../skills/${spec.file}`, import.meta.url),
}));
const SPEC_BY_NAME = new Map(SKILL_SPECS.map(s => [s.name, s]));
const provider = {
    name: PROVIDER_NAME,
    list: () => Promise.resolve([...CANDIDATES]),
    async get(candidate) {
        const spec = SPEC_BY_NAME.get(candidate.name);
        if (!spec)
            throw new Error(`Unknown HexBlocks skill: ${candidate.name}`);
        const url = new URL(`../skills/${spec.file}`, import.meta.url);
        return {
            name: spec.name,
            description: spec.description,
            invocation: candidate.invocation,
            provider: PROVIDER_NAME,
            source: 'bundled',
            resourceBase: RESOURCE_BASE,
            content: await readFile(url, 'utf8'),
        };
    },
};
export function apply(ctx) {
    ctx.skills.registerProvider(() => provider);
}
//# sourceMappingURL=index.js.map