"""The icon next to the clock. The program itself has no window (the page in Edge is only what it shows), so without this nobody could see that it is still working or end it."""
import ctypes, os, threading, time
from ctypes import wintypes as W
from rawcheck import ROOT
import lang
U = ctypes.WinDLL('user32', use_last_error=True); K = ctypes.WinDLL('kernel32', use_last_error=True); S = ctypes.WinDLL('shell32', use_last_error=True); LR = ctypes.c_ssize_t; PROC = ctypes.WINFUNCTYPE(LR, W.HWND, W.UINT, W.WPARAM, W.LPARAM); CLASS = 'RawCheckTray'; NOTE = 0x8001; OPEN, PAUSE, QUIT = 1, 2, 3
class CLS(ctypes.Structure): _fields_ = [('style', W.UINT), ('proc', PROC), ('a', ctypes.c_int), ('b', ctypes.c_int), ('inst', W.HINSTANCE), ('icon', W.HICON), ('cur', W.HANDLE), ('back', W.HBRUSH), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]
class NID(ctypes.Structure): _fields_ = [('size', W.DWORD), ('win', W.HWND), ('id', W.UINT), ('flags', W.UINT), ('msg', W.UINT), ('icon', W.HICON), ('tip', W.WCHAR * 128), ('state', W.DWORD), ('mask', W.DWORD), ('info', W.WCHAR * 256), ('version', W.UINT), ('title', W.WCHAR * 64), ('kind', W.DWORD), ('guid', ctypes.c_byte * 16), ('big', W.HICON)]
def sig(f, res, *a): f.restype = res; f.argtypes = a
sig(U.DefWindowProcW, LR, W.HWND, W.UINT, W.WPARAM, W.LPARAM); sig(U.CreateWindowExW, W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, *[ctypes.c_int] * 4, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID); sig(U.LoadImageW, W.HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, ctypes.c_int, ctypes.c_int, W.UINT); sig(K.GetModuleHandleW, W.HMODULE, W.LPCWSTR)
sig(U.CreatePopupMenu, W.HMENU); sig(U.AppendMenuW, W.BOOL, W.HMENU, W.UINT, ctypes.c_size_t, W.LPCWSTR); sig(U.TrackPopupMenu, ctypes.c_int, W.HMENU, W.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.LPVOID); sig(U.DestroyMenu, W.BOOL, W.HMENU); sig(U.SetMenuDefaultItem, W.BOOL, W.HMENU, W.UINT, W.UINT)
sig(U.SetTimer, ctypes.c_size_t, W.HWND, ctypes.c_size_t, W.UINT, W.LPVOID); sig(U.PostMessageW, W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM); sig(U.SetForegroundWindow, W.BOOL, W.HWND); sig(U.ShowWindow, W.BOOL, W.HWND, ctypes.c_int); sig(U.IsIconic, W.BOOL, W.HWND); sig(U.IsWindowVisible, W.BOOL, W.HWND); sig(U.GetWindowTextW, ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int); sig(U.GetClassNameW, ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int); sig(S.Shell_NotifyIconW, W.BOOL, W.DWORD, ctypes.POINTER(NID)); sig(U.GetMessageW, ctypes.c_int, ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
T = lambda zh, en: en if lang.EN[0] else zh
def front():
    """Brings our window to the front, if one is open. It is an Edge or Chrome window, so it is known by its title."""
    hit = []
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def look(h, _):
        a, b = ctypes.create_unicode_buffer(80), ctypes.create_unicode_buffer(40)
        if U.IsWindowVisible(h) and U.GetWindowTextW(h, a, 80) and a.value.startswith('RawCheck ·') and U.GetClassNameW(h, b, 40) and b.value.startswith('Chrome_WidgetWin'): hit.append(h); return False
        return True
    U.EnumWindows(look, 0)
    if hit: U.IsIconic(hit[0]) and U.ShowWindow(hit[0], 9); U.SetForegroundWindow(hit[0])
    return bool(hit)
class Tray:
    """count(): (papers being checked, papers waiting, paused); open_, pause, quit_: what the menu does"""
    def __init__(s, count, open_, pause, quit_): s.count, s.open, s.pause, s.quit = count, open_, pause, quit_; s.win = None; s.last = None; s.told = False; s.up = False
    def start(s): threading.Thread(target=s.run, daemon=True).start()
    def run(s):
        try: U.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))                             # sharp on enlarged screens
        except Exception: pass
        h = K.GetModuleHandleW(None); n = U.GetSystemMetrics(49); s.icons = [U.LoadImageW(None, os.path.join(ROOT, 'web', f), 1, n, n, 0x10) for f in ('icon.ico', 'busy.ico')]
        s.proc = PROC(s.on); c = CLS(proc=s.proc, inst=h, name=CLASS); U.RegisterClassW(ctypes.byref(c)); s.win = U.CreateWindowExW(0, CLASS, 'RawCheck', 0, 0, 0, 0, 0, None, None, h, None); s.again = U.RegisterWindowMessageW('TaskbarCreated')
        if not s.win: return
        s.refresh(); U.SetTimer(s.win, 1, 2500, None); m = W.MSG()
        while U.GetMessageW(ctypes.byref(m), None, 0, 0) > 0: U.TranslateMessage(ctypes.byref(m)); U.DispatchMessageW(ctypes.byref(m))
    def send(s, what, **k): d = NID(size=ctypes.sizeof(NID), win=s.win, id=1, **k); return bool(S.Shell_NotifyIconW(what, ctypes.byref(d)))
    def words(s):
        a, b, p = s.count(); w = T(f'，还有 {b} 篇排队', f', {b} waiting') if b else ''
        return T(f'正在查 {a} 篇', f'checking {a}') + w if a else T(f'排队暂停了{w}', f'paused{w}') if p and b else T(f'{b} 篇排队', f'{b} waiting') if b else T('没有在查的论文', 'nothing to check')
    def refresh(s):
        t = 'RawCheck · ' + s.words(); busy = s.count()[0] > 0
        if s.up and (t, busy) == s.last: return
        k = dict(flags=1 | 2 | 4, msg=NOTE, icon=s.icons[busy], tip=t[:127]); s.up = s.send(1, **k) if s.up else s.send(0, **k); s.last = (t, busy)
    def closed(s):
        """The window was closed while papers are being checked: say once where it went."""
        if s.told or not s.up or not s.count()[0] + s.count()[1]: return
        s.told = True; s.send(1, flags=0x10, title=T('RawCheck 还在后台查', 'RawCheck goes on in the background'), info=T(f'{s.words()}。点右下角的图标可以打开窗口，右键可以退出。', f'{s.words()}. Click the icon next to the clock to open the window, right-click to quit.')[:255], kind=4)
    def remove(s): s.up and s.send(2); s.up = False
    def menu(s):
        m = U.CreatePopupMenu(); a, b, p = s.count(); U.AppendMenuW(m, 0x2, 0, s.words()); U.AppendMenuW(m, 0x800, 0, None); U.AppendMenuW(m, 0, OPEN, T('打开 RawCheck', 'Open RawCheck')); U.SetMenuDefaultItem(m, OPEN, 0); (b or p) and U.AppendMenuW(m, 0, PAUSE, T('继续排队', 'Resume queue') if p else T('暂停排队', 'Pause queue')); U.AppendMenuW(m, 0x800, 0, None); U.AppendMenuW(m, 0, QUIT, T('退出', 'Quit'))
        q = W.POINT(); U.GetCursorPos(ctypes.byref(q)); U.SetForegroundWindow(s.win); r = U.TrackPopupMenu(m, 0x100 | 0x80 | 0x2, q.x, q.y, 0, s.win, None); U.PostMessageW(s.win, 0, 0, 0); U.DestroyMenu(m); r and s.do(r)
    def do(s, r):
        if r == OPEN: threading.Thread(target=s.open, daemon=True).start()
        elif r == PAUSE: s.pause(not s.count()[2]); s.refresh()
        elif r == QUIT:
            a = s.count()[0]
            if a and not os.environ.get('WB_NOSHOW') and U.MessageBoxW(s.win, T(f'还在查 {a} 篇论文。现在退出吗？\n\n已经查出来的都会留着，没查完的下次打开会重新查。', f'{a} paper{"s are" if a > 1 else " is"} still being checked. Quit now?\n\nEverything found so far is kept. What is not finished starts again next time.'), 'RawCheck', 0x4 | 0x20 | 0x40000) != 6: return
            s.remove(); threading.Thread(target=s.quit, daemon=True).start()
    def on(s, h, m, w, l):
        try:
            if m == 0x113: s.refresh(); return 0
            if m == NOTE and l in (0x202, 0x405): s.do(OPEN); return 0
            if m == NOTE and l == 0x205: s.menu(); return 0
            if m == 0x111: s.do(w & 0xffff); return 0
            if m == s.again: s.send(2); s.up = False; s.refresh(); return 0                              # Explorer was restarted
        except Exception: pass
        return U.DefWindowProcW(h, m, w, l)
