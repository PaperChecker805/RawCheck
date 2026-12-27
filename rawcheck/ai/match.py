"""Random numbers are searched for in several papers at once. Going through the number tables costs about a minute, however little is compared with them, so papers that are ready at the same time share it. One process keeps the tables, and the graphics card if there is one, from one batch to the next.

Each paper gets the same hits as if it had been searched alone: see `papers` in engine/scan.py."""
import multiprocessing as mp, os, sys, threading, time, traceback
MOST = 12000; MANY = 16; PATIENT = 45; IDLE = 600                                       # columns and papers in one batch; how long a paper waits for company; when the process ends (seconds)


def child(pipe, env, folder):
    os.environ.update(env); sys.path.insert(0, env['WB_ENGINE'])
    try:
        import scan, card
        name = card.start(folder) if folder else ''; scan.CARD[0] = card if name else None; lib = scan.Library(); pipe.send(('ready', name, card.WHY[0])); last = [0.]
        def tick(f):
            if time.time() - last[0] > .5: last[0] = time.time(); pipe.send(('tick', float(f)))
        while True:
            q = pipe.recv()
            if q is None: return
            try: H = scan.find_all(list(enumerate(q[0])), lib, log=lambda *a: None, tick=tick, groups=q[1], papers=q[2]); pipe.send(('ok', H, card.WHY[0] if name and scan.CARD[0] is None else '')); card.tidy()
            except MemoryError: pipe.send(('error', '内存不够'))
            except Exception: pipe.send(('error', traceback.format_exc()[-900:]))
    except (EOFError, BrokenPipeError): return
    except Exception:
        try: pipe.send(('error', traceback.format_exc()[-900:]))
        except Exception: pass


class Job:
    def __init__(self, pid, series, groups): self.pid = pid; self.series = series; self.groups = groups; self.at = time.time(); self.done = threading.Event(); self.hits = None; self.error = ''; self.gone = False; self.tried = 0
class Match:
    def __init__(self, env, folder, say, coming, rate, learned):
        """env, folder: called when the process starts. say(pid, text, share): progress. coming(): are more papers being read right now? rate(): seconds per column so far; learned(x): keep a new one."""
        self.env = env; self.folder = folder; self.say = say; self.coming = coming; self.rate = rate; self.learned = learned; self.lock = threading.Condition(); self.wait = []; self.now = []; self.proc = self.pipe = None; self.name = ''; self.why = ''; self.used = 0.; self.on = False; self.stale = False
    def find(self, pid, series, groups, stopped):
        """Blocks until the paper's hits are there. stopped(): the user does not want it any more."""
        if not series: return []
        j = Job(pid, series, groups)
        with self.lock:
            self.wait.append(j); self.lock.notify()
            if not self.on: self.on = True; threading.Thread(target=self.loop, daemon=True).start()
        self.say(pid, '等着一起比对随机数', 0)
        while not j.done.wait(.5):
            if stopped():
                with self.lock: j.gone = True; j in self.wait and self.wait.remove(j)
                return None
        if j.error: raise RuntimeError(j.error)
        return j.hits
    def seconds(self, n): return n * self.rate()
    def take(self):
        """The next batch: small papers together first, a huge one by itself when nothing else waits."""
        W = sorted(self.wait, key=lambda j: (j.tried, len(j.series))); out = []; n = 0
        for j in W:
            if out and (n + len(j.series) > MOST or len(out) >= MANY or j.tried): break
            out.append(j); n += len(j.series)
            if j.tried: break
        return out, n
    def loop(self):
        while True:
            with self.lock:
                while not self.wait:
                    if not self.lock.wait(IDLE) and not self.wait: self.end(); self.on = False; return
                B, n = self.take(); full = n >= MOST / 2 or len(B) >= MANY or len(B) < len(self.wait); old = time.time() - min(j.at for j in self.wait) > PATIENT
                if not (full or old) and self.coming(): self.lock.wait(1); continue
                [self.wait.remove(j) for j in B]; self.now = B
            try: self.run(B, n)
            except Exception as e:
                self.end()
                if len(B) > 1 or not B[0].tried:                                         # perhaps one of them was too much: each by itself, once
                    with self.lock:
                        for j in B: j.tried += 1; j.gone or self.wait.append(j)
                else: B[0].error = f'比对随机数时出错：{str(e)[:300]}'; B[0].done.set()
            with self.lock: self.now = []
    def run(self, B, n):
        if self.stale: self.end(); self.stale = False
        if not (self.proc and self.proc.is_alive()): self.begin()
        S, G, P = [], [], []
        for j in B: G += [[len(S) + i for i in g] for g in j.groups]; P += [j.pid] * len(j.series); S += j.series
        t = time.time(); self.pipe.send((S, G, P)); word = f'比对随机数，{len(B)} 篇一起' if len(B) > 1 else '比对随机数'
        while True:
            r = self.pipe.recv()
            if r[0] == 'tick':
                left = (time.time() - t) / r[1] * (1 - r[1]) if r[1] > .1 else 0; [self.say(j.pid, word + (f'，还要约 {round(left / 60)} 分钟' if left > 90 else ''), r[1]) for j in B if not j.gone]
            elif r[0] == 'ok': break
            else: raise RuntimeError(r[1].strip().splitlines()[-1])
        if r[2]: self.name = ''; self.why = r[2]
        if n > 1500: self.learned((time.time() - t) / n)
        at = 0; own = {j.pid: [] for j in B}; base = {}
        for j in B: base[j.pid] = at; at += len(j.series)
        for h in r[1]: p = P[h['key']]; own[p].append(dict(h, key=h['key'] - base[p], **({'other': h['other'] - base[p]} if 'other' in h else {})))
        for j in B: j.hits = own[j.pid]; j.done.set()
    def begin(self):
        a, b = mp.get_context('spawn').Pipe(); self.pipe = a; self.proc = mp.get_context('spawn').Process(target=child, args=(b, self.env(), self.folder()), daemon=True); self.proc.start(); b.close(); r = self.pipe.recv()
        if r[0] != 'ready': raise RuntimeError(r[1].strip().splitlines()[-1])
        self.name, self.why = r[1], r[2]
    def renew(self):
        """The graphics card was switched on or off, or its library came or went: the process has to start anew. False: only after the batch that runs now."""
        with self.lock:
            if self.now: self.stale = True; return False
            p = self.proc; self.end(); self.name = self.why = ''
        p and p.join(10); return True
    def end(self):
        try: self.proc and self.proc.terminate()
        except Exception: pass
        self.proc = self.pipe = None
