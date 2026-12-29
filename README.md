<h1 align="center">ShallowGroove</h1>

<p align="center"><strong>Lo-Fi Embodied AI Digital Audio Workstation</strong><br>
<sub>低保真具身智能 · 数字音频工作站</sub></p>

<p align="center"><em>Everything is a Plugin… including a Digital Audio Workstation.</em><br>
An embodied, hackable DAW uniting live Faust DSP, physical HexBlocks hardware, and plugin-native LLM collaboration.<br>
Inspired by the everything-is-a-plugin architecture of <a href="https://github.com/deepseek-ai/deepseek-harness">DeepSeek Harness</a> (<a href="https://arxiv.org/abs/2608.25512">paper</a>).</p>

<p align="center"><a href="README.zh-CN.md">简体中文</a> · <a href="https://github.com/zmk5566/shallowgroove/releases">Download for macOS or Windows</a> · <a href="headless/README.md">Headless &amp; MCP</a></p>

![Korobeiniki playing in Arrangement view, with the mixer, device chain and piano roll below the timeline](media/arrangement.png)

### Why "Lo-Fi Embodied AI DAW"?

- **Lo-Fi, not black-box**: Instead of opaque end-to-end audio generation, every synth and effect is transparent, live-editable **Faust DSP** source code with real-time waveform, spectrum, and spectrogram inspection. You can open any device, read the signal flow, tweak a filter or delay line, and hear it immediately in the mix.
- **Embodied**: Through built-in **HexBlocks Connect** and native DeepSeek Harness hardware plugins, both you and the AI share the same physical loop — sensing knobs, touch pads, IMUs, and microphones, mapping hardware directly to DSP/mixer parameters, and even triggering physical actuators or Hub ECA rules alongside music.
- **Plugin-native Workstation**: Arrangement, Session, and Performance views backed by a native JUCE/Faust engine (LLVM &amp; Wasmtime Cranelift JIT, plus standalone **ShallowGroove Rack** and **ShallowGroove FX** VST3 plugins), WebAssembly fallback, and a headless CLI / MCP server controllable from Codex or DeepSeek Harness. [Headless setup](headless/README.md)

### Compose and perform

Record MIDI with a metronome and count-in, import audio tracks, or draw notes and edit velocity in the piano roll. In Session view, launch individual clips or whole scenes. Place the same clip at several points in an arrangement and edit the phrase once, or fork an independent variation for the next section. In Performance view, wire MIDI, OSC, live audio envelopes, and HexBlocks sensors into a live modulation graph.

<img src="media/session.png" width="560" alt="Session view with the bass, lead, arpeggio and hi-hat clips from Korobeiniki">

### Shape the sound with Faust &amp; AI

[Faust](https://faust.grame.fr/) is a functional programming language for audio signal processing. ShallowGroove compiles Faust instruments and effects natively (LLVM / Wasmtime JIT / interpreter) and in the browser (WebAssembly). Open a device’s DSP panel to edit its source, audition it live, and inspect its waveform, spectrum, or spectrogram while it plays.

<img src="media/inspect.png" width="316" alt="Waveform, spectrum and spectrogram of the keys accompaniment">

With your own DeepSeek API key, the built-in assistant can inspect workspace state, edit MIDI notes, arrange clips, author Faust patches (with local `stdfaust.lib` API lookup and headless acoustic sandbox verification), and orchestrate HexBlocks hardware.

<img src="media/assistant.png" width="317" alt="Assistant prompts for exploring a selected sound, with the message and attachment controls">

### Play with HexBlocks

[HexBlocks](https://github.com/zmk5566/Hexblocks) is a set of magnetic hexagonal hardware modules that snap together. Connect knobs, buttons, touch pads, IMUs, or actuators to a Hub to play and modulate ShallowGroove physically.

<img src="media/hexblocks-hardware.jpg" width="500" alt="Three joined HexBlocks hardware modules with a button and a rotary control">

Inspect live topology in the bundled **HexBlocks Connect**, map any physical or self-describing channel to a synth, effect, or mixer parameter, record hardware movement as automation, and edit the envelope on the track. The topology below shows two simulated knobs you can use to try mappings without physical hardware.

<img src="media/hexblocks-knob-topology.png" width="400" alt="Simulated Hub with Demo Knob on F1 and Inverse Knob on F2">

### Development &amp; Release

ShallowGroove is self-contained in this repository (including `hexconnect/` and vendored `@hexblocks/dsh-*` plugins under `server/hexblocks-plugins/`).

```sh
npm ci
npm run check:release   # Verify version sync, self-contained deps, and bundled runtimes
npm test
npm run build
npm run dev             # Browser workstation
npm run dev:desktop     # Electron desktop app with native audio preview
```

To cut a new cross-platform release (macOS arm64 + Windows x64 installer &amp; ZIP):

```sh
npm run release:bump -- 0.6.0-pre.5
npm run check:release && npm test && npm run build
git add package.json package-lock.json native/CMakeLists.txt
git commit -m "chore(release): v0.6.0-pre.5"
git tag v0.6.0-pre.5
git push origin HEAD v0.6.0-pre.5
```

Pushing any `v*` tag triggers [`.github/workflows/public-preview.yml`](.github/workflows/public-preview.yml), which runs fast preflight checks first, builds and tests the native Windows/macOS engines, packages both platforms, and publishes the GitHub Release automatically.

### Credits

The *Daisy Bell* example pays tribute to Max Mathews, who programmed the accompaniment for the 1961 Bell Labs recording. The *Korobeiniki* example draws on Spino2006’s 2018 SID arrangement. [The Bell Labs recording](https://blogs.loc.gov/now-see-hear/2014/05/singing-circuits/)

Thanks to the Faust team at GRAME and the contributors to its WebAssembly tools. [Faust WebAssembly tools](https://github.com/grame-cncm/faustwasm) · [Credits and licenses](NOTICE.md)

Created by [Zhengyang Kenny Ma](https://zmk5566.github.io/) ([@zmk5566](https://github.com/zmk5566)).
