# Building Self-Describing DIY & Virtual HexBlocks Devices

HexBlocks supports arbitrary custom hardware and software sensors without modifying `channel_catalog.json` or recompiling the bridge.

## 1. Self-Describing `$D` Channels (Recommended Custom Range `128..239`)
Include an explicit `channels` array in the module's `$D` JSON descriptor:
```json
{
  "name": "My DIY Controller",
  "type": "custom",
  "color": "#4FA7A1",
  "channels": [
    { "id": 128, "label": "Joy X", "min": -1, "max": 1, "kind": "axis", "unit": "norm" },
    { "id": 129, "label": "Fire Button", "min": 0, "max": 1, "kind": "button", "context": "1 when pressed" }
  ]
}
```
- Valid `kind` values: `continuous`, `axis`, `trigger`, `button`, `touch`, `event`, `pitch`, `state`.
- Channels with `kind` in `button | touch | event` (or `immediate: true`) bypass 30 Hz coalescing so short presses are never dropped.

## 2. Standalone BLE NUS Firmware (No CAN Hub Required)
- Advertise Nordic UART Service UUID `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` (or name prefix `HEX-`).
- Emit standard `$H` (hello), `$D` (descriptor JSON), and `$S` (sensor) newline-delimited frames.
- Reference firmware: `hardware/firmware/examples/standalone_ble_joystick/standalone_ble_joystick.ino`.

## 3. Software / External Device Ingress (`ws://127.0.0.1:<port>/api/ingress`)
Any local script (gamepad, camera/MediaPipe, CyHulu Wi-Fi bridge, web API poller) can register as a first-class HexBlocks module:
1. Connect to `ingressUrl` from `hex_list_sources`.
2. Send `{ "type": "register", "source_id": "my-script", "label": "My Script" }`.
3. Send `{ "type": "hello", "uid": "C1C2C3C4", "id": "my_device" }`.
4. Send `{ "type": "descriptor", "uid": "C1C2C3C4", "data": { "name": "...", "channels": [...] } }`.
5. Stream `{ "type": "sensor", "uid": "C1C2C3C4", "channel_id": 128, "value": 0.75 }`.

Once registered, the device is immediately visible to `ctx.hexblocks`, `hex_inspect_topology`, `hex_read_sensors`, OSC forwarding, HexBlocks Studio, and ShallowGroove.
