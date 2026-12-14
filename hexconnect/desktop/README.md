# Desktop builds

The Electron window owns a separate Python backend. It defaults to loopback port
8766 and falls back once to an OS-assigned port if occupied or access is denied (including Windows 10013). The backend announces readiness on
stdout and exits cleanly on stdin EOF when its window closes. The ShallowGroove
WebSocket defaults to `ws://127.0.0.1:5198/hexblocks/ws`.

## Build on Apple Silicon macOS

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pyinstaller
npm ci --ignore-scripts
npm run package:mac
```

The Mac build uses PyInstaller to include Python, aiohttp, Bleak and
PyObjC. It preserves relative Python framework symlinks and applies an ad-hoc
signature. This is not an Apple-notarized release. Bluetooth usage descriptions
are embedded in the application plist.

Windows uses the official Python 3.13.9 amd64 embedded ZIP at
`https://www.python.org/ftp/python/3.13.9/python-3.13.9-embed-amd64.zip`, saved as
`release/downloads/python-3.13.9-embed-amd64.zip`, and
`https://bootstrap.pypa.io/get-pip.py`, saved as `release/downloads/get-pip.py`.
Prepare its Windows-native dependencies with `python3 desktop/prepare-windows.py`
(requires Wine and the isolated `/private/tmp/shallowgroove-wine-check` prefix),
then run `npm run package:win`. The default result is
`release/HexblocksConnect-Windows-x64.zip`, with a short `HexblocksConnect` root.
Extract the entire folder and run `Hexblocks Connect.exe`. The executable is not
Authenticode-signed. `npm run package:win:portable` remains available for the
optional NSIS single-file format.

The build copies the three shared bridge modules, channel catalog and theme from
`../Hexblocks/frontend`; these are bundled resources at runtime. It does not
include pairing tokens or API credentials.

## Verification

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python desktop/check-packages.py darwin
.venv/bin/python desktop/check-packages.py win32
```

Artifact checks extract outside the checkout. The backend smoke test loads the
platform BLE modules, checks static resources and API protection, forces
a port conflict, and forwards simulated sensor data to an isolated WebSocket
peer. No physical hardware is accessed. The Mac check additionally opens the
window and verifies the backend exits with it. The Windows check extracts the ZIP by default; `win32-portable` checks the optional EXE. It uses Wine;
Windows GUI and physical BLE still need native-machine verification.
