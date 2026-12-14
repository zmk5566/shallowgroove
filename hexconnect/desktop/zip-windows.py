"""Create a Windows ZIP with a short root directory and verify every member."""
from pathlib import Path
import os
import sys
from zipfile import ZipFile, ZIP_DEFLATED

source = Path(sys.argv[1])
output = Path(sys.argv[2])
longest = 0
with ZipFile(output, 'w', ZIP_DEFLATED, compresslevel=6) as archive:
    for directory, _, files in os.walk(source, followlinks=True):
        for name in files:
            path = Path(directory) / name
            relative = Path('HexblocksConnect') / path.relative_to(source)
            longest = max(longest, len(str(relative)))
            archive.write(path, relative)
with ZipFile(output) as archive:
    assert archive.testzip() is None
print(f'{output} ({output.stat().st_size/1024**2:.1f} MiB; longest path {longest} characters)')
