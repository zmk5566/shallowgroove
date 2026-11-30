# ShallowGroove headless

Control an Arrangement project on disk from Codex, DeepSeek Harness or the terminal. Run from a source checkout with Node 24.12+ and the project dependencies installed. The client supplies its own model. Choose an existing music directory containing the project and any WAV sources. Relative paths in tool calls start in that directory. Render uses the local JUCE engine when available and falls back to the Faust WASM renderer.

## Codex

From the ShallowGroove checkout, set the music directory and register the local server. Start a new Codex session to discover its tools.

```sh
MUSIC_DIR="$HOME/Music"
codex mcp add shallowgroove -- node "$PWD/headless/cli.mjs" --workspace "$MUSIC_DIR" mcp
```

Example prompt: “Open Song/project.json and inspect bar 9. Add take.wav to an audio track there, mute the first two beats of the take, save the edit as variation.json and render variation.wav.”

## DeepSeek Harness

Add this plugin entry to the external Harness configuration. Replace the two absolute paths with the checkout and music directories on your machine.

```yaml
- id: mcp-shallowgroove
  name: '@deepseek-ai/dsh-mcp-client'
  config:
    serverName: shallowgroove
    transport: stdio
    command: node
    args: ['/absolute/path/to/ShallowGroove/headless/cli.mjs', '--workspace', '/absolute/path/to/Music', 'mcp']
    toolCallTimeoutMs: 300000
```

## CLI

The CLI and MCP expose the same tool names and JSON arguments. Run from the checkout.

```sh
node headless/cli.mjs tools
node headless/cli.mjs --workspace "$HOME/Music" create_project '{"name":"Sketch","output":"sketch.json"}'
node headless/cli.mjs --workspace "$HOME/Music" inspect_project '{"project":"sketch.json","bar":9}'
node headless/cli.mjs --workspace "$HOME/Music" edit_project '{"project":"sketch.json","output":"take-1.json","edits":[{"action":"add_track","trackType":"audio","trackId":"mic"},{"action":"import_audio","trackId":"mic","path":"take.wav","startTick":15360}]}'
node headless/cli.mjs --workspace "$HOME/Music" render_wav '{"project":"take-1.json","output":"take-1.wav","sampleRate":48000,"bitDepth":24}'
```

Use `list_files` to browse the workspace. Open a ShallowGroove saved JSON or its folder containing `project.json`. Inspect the project's meter and bar bounds before choosing ticks. The example above uses 4/4 and 480 ticks per quarter note. For MIDI, supply a synth track ID to `inspect_project` to read its notes.

`edit_project` accepts ordered edits for adding tracks, importing mono/stereo PCM or float32 WAV, moving/splitting/removing audio clips, muting/deleting/joining a range, adding notes, setting track mix and changing tempo. Each changed batch saves one undoable edit. Choose a new output filename in an existing directory. Later calls can open that file, including from a new client session. The desktop app can import the resulting project JSON.

These tools operate on the saved arrangement. A running desktop session and live Performance hardware have their own transport and unsaved state.
