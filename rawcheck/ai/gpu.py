"""The library for the graphics card (CuPy and NVIDIA's own files): can this computer use it, fetch it, remove it. engine/card.py does the calculating.

It is not part of the program because it is large and only of use with an NVIDIA card. Fixed versions, checked against fixed checksums, so a mirror can stand in for PyPI. What CuPy wants but card.py never calls (cuSOLVER, cuSPARSE, cuRAND) is left out: 475 MB less to download."""
import ctypes, glob, hashlib, json, multiprocessing as mp, os, platform, shutil, sys, threading, time, urllib.error, urllib.request, zipfile
SITES = ('https://files.pythonhosted.org/packages/', 'https://pypi.tuna.tsinghua.edu.cn/packages/', 'https://mirrors.aliyun.com/pypi/packages/')
PINS = (('nvidia-cublas', '13.11.0.59', 'a9/c8/1cffcc871945b15f841dc38b0667cc9c47581e355765f6a334e5718bdf5f/nvidia_cublas-13.11.0.59-py3-none-win_amd64.whl', 382714188, 'd588500dea1bbb55139862456cfb9d869c984ffd408a28f04351a47f19eec3b0'),
        ('nvidia-cufft', '12.5.0.65', '29/cc/bcf51cdb1086e551c63af58ec0cd2d2bdf97c1e7319f7f751ef7cd028375/nvidia_cufft-12.5.0.65-py3-none-win_amd64.whl', 165610015, '4c14de5c90208d5d50c1e2edaa2be6777d9bc7938974a55add94606c0ce20ef7'),
        ('nvidia-cuda-nvrtc', '13.5.79', '9c/ee/fe8d7ad2c5b1622f468679ac61f2d45e046c93e9c53db5a22e8049ce1a02/nvidia_cuda_nvrtc-13.5.79-py3-none-win_amd64.whl', 50215425, '2c0103d6359b7e4cc772545e61cc0e0c7eb2cc5c20065bd6439293f20eea969f'),
        ('nvidia-nvjitlink', '13.5.79', '8c/e0/386cbba6ed9cf24475c44c4e85275c5e3c07fdc7a398c5dc6468cacadb39/nvidia_nvjitlink-13.5.79-py3-none-win_amd64.whl', 42267627, '999db16f69b485ca0ce1c81fbdd28a308137662d8f6585790ab75b49510c83b8'),
        ('cupy-cuda13x', '14.3.0', '00/5b/10028670c075524cc8a15fffa584d2d9e9baa2d93b9350a1cb1b6900b113/cupy_cuda13x-14.3.0-cp312-cp312-win_amd64.whl', 49761391, '7962660bb1880e846b5bc3cc82f35e0acc71e603aa1337a00d694627e1e111b3'),
        ('nvidia-cuda-runtime', '13.5.76', '37/8c/a1a67a5279c74ee8c81645b7525f20fe9a7470015d5af6c6a0146a9b6977/nvidia_cuda_runtime-13.5.76-py3-none-win_amd64.whl', 2799982, '424d690b162ede9cfca058fb9f48a195d34cd67a424040a75fceb467b5caf9c8'),
        ('nvmath-python', '1.1.0', '63/0a/169944b127b353c0bbfcf5c394070bffb96f191feb475f2fd7e09187af44/nvmath_python-1.1.0-cp312-cp312-win_amd64.whl', 4747576, '1d1120219eb282c3261dbc40403a3844db6231449225483d99183978590572f5'),
        ('cuda-bindings', '13.5.1', '72/1a/bf0f94cc32e3285d75a59365574e824a3d2b9460c6e705c6a7ef58e250b9/cuda_bindings-13.5.1-cp312-cp312-win_amd64.whl', 8490455, '48f07db5c8b6181bfb6c8af29fecea42d2d854e99db86db50670f5a0874a16cd'),
        ('cuda-core', '1.3.1', 'f3/e0/b4c221cc830eb45bc6daca97686062b276bb18295c4928139358d407c4ae/cuda_core-1.3.1-cp312-cp312-win_amd64.whl', 6444951, '77d9f60ec5e284ecd171218d81565d0ae5c9a041afa1f56b35a7fc6e8c2c7a25'),
        ('cuda-pathfinder', '1.10.2', '57/a1/f429c98a636585afdbfdbcc54b60572b5f355326e2e4d4137640d4fa8bb3/cuda_pathfinder-1.10.2-py3-none-any.whl', 65121, '8852df4715c81592b3eda8aa51dc5c1303116507eda5f4e0250305628ae8c8af'))          # name, version, place, size, SHA-256; the largest first, so that the most room is needed while the folder is still empty
SIZE = sum(p[3] for p in PINS); ROOM = 2e9; FAST = 7e5; LOCK = threading.Lock()
S = dict(busy=False, got=0, step='', error='', stop=False)                               # the download that runs, for the page and the command line
class Stop(Exception): pass


def probe():
    """(name of the card, '') or (name or '', why it cannot be used). Asks NVIDIA's driver directly."""
    if sys.platform != 'win32' or platform.machine().upper() != 'AMD64': return '', 'system'
    if sys.version_info[:2] != (3, 12): return '', 'python'
    try: c = ctypes.WinDLL('nvcuda.dll')
    except OSError: return '', 'none'
    v = ctypes.c_int(); d = ctypes.c_int(); a = ctypes.c_int(); b = ctypes.c_int(); m = ctypes.c_size_t(); n = ctypes.create_string_buffer(200)
    if c.cuInit(0) or c.cuDeviceGet(ctypes.byref(d), 0): return '', 'none'
    c.cuDeviceGetName(n, 200, d); c.cuDriverGetVersion(ctypes.byref(v)); c.cuDeviceGetAttribute(ctypes.byref(a), 75, d); c.cuDeviceGetAttribute(ctypes.byref(b), 76, d); c.cuDeviceTotalMem_v2(ctypes.byref(m), d); name = n.value.decode(errors='replace')
    return name, 'old' if (a.value, b.value) < (7, 5) else 'memory' if m.value * .7 < 2.5e9 else 'driver' if v.value < 13000 else ''          # the limits of CUDA 13 and of card.start


def fetch(pin, to, rate):
    """One package. Goes on where it was interrupted. rate: bytes per second of each site so far; a slow one is only kept when the others are no better."""
    name, _, path, size, sha = pin; at = S['got']; tries = 0; why = ''
    while True:
        site = next((s for s in SITES if rate.get(s, 0) >= FAST), None) or next((s for s in SITES if s not in rate), None) or (max(SITES, key=lambda s: rate[s]) if any(rate.values()) else SITES[tries % len(SITES)]); new = site not in rate; tries += 1
        if tries > 8: raise OSError(why or 'download')
        try:
            have = os.path.getsize(to) if os.path.exists(to) else 0
            if have < size:
                r = urllib.request.urlopen(urllib.request.Request(site + path, headers={'User-Agent': 'RawCheck', **({'Range': f'bytes={have}-'} if have else {})}), timeout=30); have = have if r.status == 206 else 0; t = time.time(); n = 0
                with r, open(to, 'ab' if have else 'wb') as f:
                    while b := r.read(1 << 18):
                        f.write(b); n += len(b); have += len(b); S['got'] = at + have
                        if S['stop']: raise Stop()
                        if new and time.time() - t > 12: rate[site] = n / (time.time() - t); new = False
                        if not new and rate[site] < FAST and len(rate) < len(SITES): break                    # look whether another site is faster
                if n > 1e6: tries = 0                                                         # it moves, if only in pieces
                n > 5e6 and rate.__setitem__(site, n / max(time.time() - t, .01))
            if have < size: continue
            h = hashlib.sha256()
            with open(to, 'rb') as f:
                while b := f.read(1 << 22): h.update(b)
            if h.hexdigest() == sha: S['got'] = at + size; return
            os.remove(to); rate[site] = 0; why = 'checksum'
        except (OSError, urllib.error.URLError) as e:
            if getattr(e, 'errno', 0) == 28: raise
            rate[site] = 0; why = str(getattr(e, 'reason', e))[:200]; time.sleep(min(tries, 5))


def trial(pipe, engine, folder):
    sys.path.insert(0, engine)
    try: import card; pipe.send((card.start(folder), card.WHY[0]))
    except Exception as e: pipe.send(('', f'{type(e).__name__}: {str(e)[:200]}'))
def attempt(engine, folder):
    """Does it work? In a process of its own, which gives the memory of the card back. (name, reason)"""
    a, b = mp.get_context('spawn').Pipe(); p = mp.get_context('spawn').Process(target=trial, args=(b, engine, folder), daemon=True); p.start(); b.close()
    try: r = a.recv() if a.poll(180) else ('', 'timeout')
    except EOFError: r = ('', 'crash')
    p.terminate(); p.join(10); return r


def install(folder, engine, ready):
    """Fetch the library into folder. ready(): called before the new folder takes its place. Runs in the background, see S."""
    with LOCK:
        if S['busy']: return
        S.update(busy=True, got=0, step='get', error='', stop=False)
    threading.Thread(target=_install, args=(folder, engine, ready), daemon=True).start()
def _install(folder, engine, ready):
    part = folder + '.part'; mark = os.path.join(part, 'installed.json')
    try:
        os.makedirs(part, exist_ok=True); done = json.load(open(mark, encoding='utf-8')) if os.path.exists(mark) else []
        if shutil.disk_usage(part).free < ROOM * (1 - sum(p[3] for p in PINS if p[4] in done) / SIZE): S['error'] = 'disk'; return
        rate = {}
        for p in PINS:
            if p[4] in done: S['got'] += p[3]; continue
            w = os.path.join(part, p[0] + '.whl'); fetch(p, w, rate)
            with zipfile.ZipFile(w) as z: z.extractall(part)
            os.remove(w); done.append(p[4]); json.dump(done, open(mark, 'w', encoding='utf-8'))
            if S['stop']: raise Stop()
        S['step'] = 'try'; name, why = attempt(engine, part)
        if not name: S['error'] = 'start: ' + why; return
        ready(); remove(folder); unlink(part)
        for k in range(20):
            try: os.rename(part, folder); break
            except PermissionError:                                                          # a virus scanner looks at the new files
                if k == 19: raise
                time.sleep(1)
    except Stop: S['error'] = 'stopped'
    except Exception as e: S['error'] = 'disk' if getattr(e, 'errno', 0) == 28 else 'net: ' + str(e)[:200] if isinstance(e, OSError) else f'{type(e).__name__}: {str(e)[:200]}'
    finally: S.update(busy=False, step='')


def unlink(folder):
    """Take away the second name that card.plain_path gave the folder. Only the name: what is in the folder stays."""
    for b in (os.environ.get('ProgramData', ''), os.environ.get('PUBLIC', ''), os.path.splitdrive(folder)[0] + os.sep):
        for q in glob.glob(os.path.join(b, 'RawCheck', 'gpu-*')) if b else ():
            try:
                if os.path.normcase(os.readlink(q).removeprefix('\\\\?\\')) == os.path.normcase(os.path.abspath(folder)): os.rmdir(q)
            except OSError: pass
def remove(folder):
    """Delete the library, also a half fetched one if folder is that. A program that has just ended can hold its files for a moment."""
    unlink(folder)
    for k in range(20):
        if not os.path.isdir(folder): return
        try: shutil.rmtree(folder); return
        except OSError:
            if k == 19: raise
            time.sleep(.5)
