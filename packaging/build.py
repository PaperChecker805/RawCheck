"""Makes dist/RawCheck.exe (the window) and the two files of a release: dist/release/RawCheck-<version>.exe and RawCheck-cli-<version>.zip (the command line with its skill).
Needs: pip install -r requirements.txt pyinstaller. "python packaging/build.py cli" makes only the command line. WB_BUILD: another folder for the working files. WB_DIST: another folder for the results."""
import os, shutil, subprocess, sys; from importlib import metadata; H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(H); sys.path.insert(0, H); T = os.environ.get('WB_BUILD', os.path.join(H, 'build')); DIST = os.environ.get('WB_DIST', os.path.join(H, 'dist')); REL = os.path.join(DIST, 'release'); ONLY = sys.argv[1] if sys.argv[1:] else ''
import glob; [compile(open(f, encoding='utf-8').read(), f, 'exec') for f in glob.glob('rawcheck/**/*.py', recursive=True)]
sys.path.insert(0, os.path.join(H, 'packaging')); import icons; os.makedirs(T, exist_ok=True); icons.make('rawcheck/web'); shutil.copyfile('rawcheck/web/icon.ico', os.path.join(T, 'icon.ico'))
from rawcheck.version import VERSION, key, notes
if not notes(): sys.exit(f'CHANGELOG.md says nothing about {VERSION}')
V = key(VERSION) + (0,); q = lambda k, v: f"StringStruct('{k}', '{v}')"; open(os.path.join(T, 'version.txt'), 'w', encoding='utf-8').write(f"VSVersionInfo(ffi=FixedFileInfo(filevers={V}, prodvers={V}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)), kids=[StringFileInfo([StringTable('040904B0', [{', '.join(q(*x) for x in (('FileDescription', 'RawCheck'), ('FileVersion', VERSION), ('ProductName', 'RawCheck'), ('ProductVersion', VERSION), ('OriginalFilename', 'RawCheck.exe')))}])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])")          # what Windows shows under Properties, Details
S = os.pathsep; A = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed', '--name', 'RawCheck', '--icon', os.path.join(T, 'icon.ico'), '--version-file', os.path.join(T, 'version.txt'), '--distpath', os.path.join(T, 'out'), '--workpath', os.path.join(T, 'work'), '--specpath', T, '--paths', os.path.join(H, 'rawcheck', 'engine'), '--paths', H, '--add-data', os.path.join(H, 'rawcheck', 'web') + S + 'rawcheck/web', '--add-data', os.path.join(H, 'rawcheck', 'reports', 'contacts.json') + S + 'rawcheck/reports', '--add-data', os.path.join(H, 'rawcheck', 'engine', 'rnd_other.py') + S + '.', '--collect-all', 'pypdfium2_raw', '--collect-data', 'pdfminer']
for f in ('other_x2000.f32', 'other_names.txt'): A += ['--add-data', os.path.join(H, 'rawcheck', 'engine', 'tables', f) + S + 'tables']
own = [f[:-3].replace(os.sep, '.') for f in glob.glob('rawcheck/**/*.py', recursive=True) if 'engine' not in f and '__' not in f] + [os.path.basename(f)[:-3] for f in glob.glob('rawcheck/engine/*.py')]      # the engine goes by plain names
for m in (*own, 'websocket', 'scipy.special', 'scipy.stats', 'scipy.io', 'h5py', 'xlrd', 'pypdfium2', 'pdfplumber', 'lxml.etree'): A += ['--hidden-import', m]
import numpy, pkgutil                                                                    # the library for the graphics card is fetched later (ai/gpu.py) and brings neither Python's own modules nor NumPy: what the program itself does not import has to be here for it
LEAVE = {'tkinter', 'turtle', 'turtledemo', 'idlelib', 'test', 'lib2to3', 'ensurepip', 'venv', 'msilib', 'this', 'antigravity', 'pydoc_data'}; MORE = [m for m in sorted(sys.stdlib_module_names - LEAVE) if m[0] != '_']
for p in (numpy, *map(__import__, ('concurrent', 'ctypes', 'email', 'importlib', 'json', 'logging', 'multiprocessing', 'unittest', 'urllib', 'zipfile'))): MORE += [m.name for m in pkgutil.walk_packages(p.__path__, p.__name__ + '.', onerror=lambda n: None) if not any(x.startswith('_') or x in ('tests', 'conftest', 'distutils') for x in m.name.split('.')[1:])]
for m in MORE: A += ['--hidden-import', m]
for m in ('tkinter', 'matplotlib', 'pytest', 'IPython', 'pandas', 'setuptools'): A += ['--exclude-module', m]
L = ['这个程序用到下面这些开源组件，感谢它们的作者。\n']
for n in ('numpy', 'scipy', 'lxml', 'h5py', 'xlrd', 'websocket-client', 'flask', 'werkzeug', 'jinja2', 'click', 'blinker', 'itsdangerous', 'markupsafe', 'pypdfium2', 'pdfplumber', 'pdfminer.six', 'pillow', 'cryptography', 'cffi', 'charset-normalizer', 'pyinstaller'):
    m = metadata.metadata(n); L.append(f"\n{'=' * 70}\n{m['Name']} {m['Version']}  {m.get('License-Expression') or (m.get('License') or '').splitlines()[0][:80] if (m.get('License-Expression') or m.get('License')) else ''}\n")
    for f in metadata.files(n) or []:
        if any(k in f.name.upper() for k in ('LICENSE', 'COPYING', 'NOTICE')) and f.name.lower().endswith(('.txt', '.md', '.rst', '')) and f.locate().is_file() and f.locate().stat().st_size < 90000: L.append(f.locate().read_text(encoding='utf-8', errors='replace'))
def command_line():
    """A folder instead of one file: it starts at once, which matters when an AI runs many commands."""
    import hashlib, re, zipfile
    B = [x for x in A if x not in ('--onefile', '--windowed')]; B[B.index('--name') + 1] = 'rawcheck'; B[B.index('--workpath') + 1] = os.path.join(T, 'work-cli'); B[B.index('--distpath') + 1] = os.path.join(T, 'out-cli')
    r = subprocess.run(B + ['--onedir', '--console', os.path.join('rawcheck', 'cli.py')], capture_output=True, text=True, encoding='utf-8', errors='replace'); open(os.path.join(T, 'build-cli.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
    if r.returncode: sys.exit(r.stderr[-2500:])
    os.makedirs(REL, exist_ok=True); D = os.path.join(T, 'out-cli', 'rawcheck'); Z = os.path.join(REL, f'RawCheck-cli-{VERSION}.zip')
    with zipfile.ZipFile(Z, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for a, _, fs in os.walk(D):
            for f in fs: p = os.path.join(a, f); z.write(p, 'rawcheck/' + os.path.relpath(p, D).replace(os.sep, '/'))
        z.write('skills/rawcheck/SKILL.md', 'skill/SKILL.md'); z.writestr('rawcheck/THIRD-PARTY-LICENSES.txt', '\n'.join(L)); z.write('LICENSE.md', 'rawcheck/LICENSE.md')
    h = hashlib.sha256(open(Z, 'rb').read()).hexdigest(); s = open('docs/install.ps1', encoding='utf-8').read(); s = re.sub(r"\$version = '[^']*'", f"$version = '{VERSION}'", s); s = re.sub(r"\$sha256 = '[^']*'", f"$sha256 = '{h}'", s); open('docs/install.ps1', 'w', encoding='utf-8', newline='\n').write(s)          # the installer takes this file and no other
    print(Z, round(os.path.getsize(Z) / 1e6, 1), 'MB', h)
command_line() if ONLY in ('', 'cli') else None
if ONLY == 'cli': sys.exit()
r = subprocess.run(A + [os.path.join('rawcheck', 'app.py')], capture_output=True, text=True, encoding='utf-8', errors='replace'); open(os.path.join(T, 'build.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
if r.returncode: sys.exit(r.stderr[-2500:])
X = os.path.join(T, 'out', 'RawCheck.exe'); os.makedirs(REL, exist_ok=True); shutil.copyfile(X, os.path.join(REL, f'RawCheck-{VERSION}.exe'))
N = 'RawCheck.exe'                                                                       # in the language of Windows; the settings can fix it
try: shutil.copyfile(X, os.path.join(DIST, N))
except PermissionError: N = 'RawCheck_new.exe'; shutil.copyfile(X, os.path.join(DIST, N)); print('旧的正开着，新的另存为', N)
for f in os.listdir('packaging'):
    if f.endswith('.txt'): shutil.copyfile(os.path.join('packaging', f), os.path.join(DIST, f))
open(os.path.join(DIST, '第三方许可.txt'), 'w', encoding='utf-8').write('\n'.join(L)); print(os.path.getsize(os.path.join(DIST, N)) / 1e6, 'MB')
