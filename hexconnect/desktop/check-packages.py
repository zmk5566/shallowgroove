"""Verify desktop artifacts after extraction outside the source checkout."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

project = Path(__file__).resolve().parents[1]
platform = sys.argv[1]
root = Path(tempfile.mkdtemp(prefix='hexblocks-desktop-', dir='/private/tmp'))
if platform == 'darwin':
    subprocess.run(['ditto','-x','-k',str(project/'release/HexblocksConnect-macOS-arm64.zip'),str(root)],check=True)
    app = root/'Hexblocks Connect.app'
    for p in app.rglob('*'):
        if p.is_symlink():
            assert p.resolve().is_relative_to(app), f'External symlink: {p}'
    subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
    service = app/'Contents/Resources/service'
    subprocess.run([str(service/'backend/connect-backend/connect-backend'),'--hexblocks-source',str(service/'shared/frontend/bridge'),'--smoke'],cwd=root,check=True,timeout=30)
    report = root/'window.json'
    subprocess.run([str(app/'Contents/MacOS/Hexblocks Connect')],cwd=root,env={**os.environ,'HEXBLOCKS_SMOKE':'1','HEXBLOCKS_SMOKE_OUTPUT':str(report)},check=True,timeout=40)
    result = json.loads(report.read_text())
    assert result['modules']==2 and result['sim']=='sim' and result['theme']==200
    assert 'CONNECT' in result['text']
    try:
        os.kill(result['backendPid'],0)
    except ProcessLookupError:
        pass
    else:
        raise AssertionError('Backend survived closing the window')
    print('PASS: standalone Mac ZIP, internal symlinks, signature, rendered window, clean backend shutdown')
else:
    if platform == 'win32-portable':
        subprocess.run(['7zz','x',str(project/'release/portable/HexblocksConnect-Portable.exe'),'-o'+str(root/'outer'),'-y'],check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['7zz','x',str(root/'outer/$PLUGINSDIR/app-64.7z'),'-o'+str(root/'app'),'-y'],check=True,stdout=subprocess.DEVNULL)
        service = root/'app/resources/service'
    else:
        from zipfile import ZipFile
        with ZipFile(project/'release/HexblocksConnect-Windows-x64.zip') as archive:
            assert archive.testzip() is None
            archive.extractall(root)
        service = root/'HexblocksConnect/resources/service'
    env = {**os.environ,'WINEPREFIX':'/private/tmp/shallowgroove-wine-check','WINEDEBUG':'-all','MVK_CONFIG_LOG_LEVEL':'0','PYTHONUTF8':'1'}
    with (root/'backend.log').open('w') as log:
        result=subprocess.run(['wine',str(service/'python/python.exe'),'Z:'+str(service/'desktop/launcher.py'),'--hexblocks-source','Z:'+str(service/'shared/frontend/bridge'),'--smoke'],cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,timeout=60)
    print((root/'backend.log').read_text())
    result.check_returncode()
    with (root/'lifecycle.log').open('w') as log:
        result=subprocess.run(['wine',str(service/'python/python.exe'),'Z:'+str(service/'desktop/launcher.py'),'--hexblocks-source','Z:'+str(service/'shared/frontend/bridge'),'--port','0','--server',''],cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,timeout=30)
    result.check_returncode()
    assert 'HEXBLOCKS_READY ' in (root/'lifecycle.log').read_text()
    print('PASS: Windows runtime, startup handshake and EOF shutdown from final Windows artifact under Wine')
print(root)
