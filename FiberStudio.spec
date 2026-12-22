# Reproducible Windows portable build: python -m PyInstaller FiberStudio.spec
from pathlib import Path

root = Path(SPECPATH)
excluded = [
    'PySide6', 'PyQt6', 'tkinter', 'IPython', 'jupyter', 'notebook',
    'torch', 'tensorflow', 'sympy', 'bokeh', 'plotly', 'numba',
    'tables', 'sqlalchemy', 'pytest', 'pyarrow', 'fsspec', 'sphinx',
    'numexpr', 'bottleneck', 'xarray', 'dask', 'distributed', 'jedi',
]
import sys
sys.path.insert(0, str(root))
from sync_docs import sync
sync(root)
a = Analysis([str(root / 'main.py')], pathex=[str(root)],
             binaries=[], datas=[(str(root / 'demo'), 'demo'), (str(root / 'assets'), 'assets'), (str(root / 'README.md'), '.'), (str(root / 'README.en.md'), '.'), (str(root / 'CHANGELOG.md'), '.'), (str(root / 'CHANGELOG.en.md'), '.')],
             hiddenimports=['matplotlib.backends.backend_svg', 'matplotlib.backends.backend_pdf'],
             hookspath=[], hooksconfig={'matplotlib': {'backends': ['QtAgg']}},
             runtime_hooks=[], excludes=excluded, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='FiberStudio',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False, icon=str(root / 'assets' / 'logo.png'))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='FiberStudio')
