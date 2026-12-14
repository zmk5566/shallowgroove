"""Prepare the official embedded Windows Python with Windows-native dependencies.

Runs natively on Windows (`win32`), or via Wine on macOS/Linux. Automatically
downloads Python 3.13.9 embeddable amd64 and `get-pip.py` if not already cached
under `release/downloads/`.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

PYTHON_EMBED_URL = 'https://www.python.org/ftp/python/3.13.9/python-3.13.9-embed-amd64.zip'
GET_PIP_URL = 'https://bootstrap.pypa.io/get-pip.py'


def download_if_missing(url: str, dest: Path) -> None:
    if dest.is_file() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + '.tmp')
    print(f'[prepare-windows] Downloading {url} -> {dest}', flush=True)
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    downloads = root / 'release/downloads'
    embed_zip = downloads / 'python-3.13.9-embed-amd64.zip'
    get_pip = downloads / 'get-pip.py'
    runtime = root / 'release/python-win'

    download_if_missing(PYTHON_EMBED_URL, embed_zip)
    download_if_missing(GET_PIP_URL, get_pip)

    if runtime.exists():
        shutil.rmtree(runtime)
    runtime.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(embed_zip) as archive:
        archive.extractall(runtime)
    (runtime / 'python313._pth').write_text(
        'python313.zip\n.\nLib/site-packages\nimport site\n',
        encoding='utf-8',
    )

    native_windows = sys.platform == 'win32'
    py_exe = str(runtime / 'python.exe')
    get_pip_arg = str(get_pip) if native_windows else ('Z:' + str(get_pip))
    req_arg = str(root / 'requirements.txt') if native_windows else ('Z:' + str(root / 'requirements.txt'))

    env = {
        **os.environ,
        'PYTHONUTF8': '1',
        'PIP_INDEX_URL': os.environ.get('PIP_INDEX_URL', 'https://pypi.org/simple'),
    }
    if not native_windows:
        env.update({
            'WINEPREFIX': os.environ.get('WINEPREFIX', '/private/tmp/shallowgroove-wine-check'),
            'WINEDEBUG': '-all',
            'MVK_CONFIG_LOG_LEVEL': '0',
        })

    commands = [
        [get_pip_arg, '--no-warn-script-location', '--disable-pip-version-check'],
        ['-m', 'pip', 'install', '--only-binary=:all:', '--no-cache-dir', '--no-warn-script-location', '--disable-pip-version-check', '-r', req_arg],
        ['-m', 'pip', 'uninstall', '-y', 'pyserial'],
        ['-c', 'import aiohttp, bleak; from bleak.backends.winrt.client import BleakClientWinRT; print("Windows BLE and HTTP imports OK")'],
    ]

    log_path = root / 'release/windows-python-build.log'
    with log_path.open('w', encoding='utf-8') as log:
        for args in commands:
            cmd = [py_exe, *args] if native_windows else ['wine', py_exe, *args]
            result = subprocess.run(
                cmd,
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=300,
            )
            if result.returncode:
                log.flush()
                print(log_path.read_text(encoding='utf-8', errors='replace'))
                result.check_returncode()

    print('Windows Python and native BLE dependencies prepared', flush=True)


if __name__ == '__main__':
    main()
