"""ONE SESSION, WHATEVER ROAD RUNS IT (the owner, 2026-12-08: "make everything one way for all ai's"). A task's live session is one thing to the
rest of Taskuary - what terminal.SESSIONS holds - whether its turns run in Taskuary's own loop (general.GeneralSession), over ACP
(acpcoding.ACPCoding), in a CLI's pane (terminal.Term) or off a recording (demo.Replay). What every kind is, is written here once: the output
its Terminal view shows, kept for whoever opens it late and sent to whoever watches. How a turn is sent, stopped and read is each road's own."""
import time
from collections import deque
from loguru import logger

SCROLLBACK = 200_000        # chars kept for late joiners / reconnects


class Session:
    cwd, dirty0, _files = '', None, ([], 0.)        # the checkout it works in and what was dirty there as it began: none, for one that edits no checkout
    def speaker(self) -> dict:
        "Who runs this session's turns, as each turn row records it (turnend.who_): its CLI's own name and its model - {} where it names none."
        from .clis import name_of
        label, model = name_of(getattr(self, 'cli', '') or '') or getattr(self, 'label', ''), getattr(self, 'model', '') or ''
        return {'speaker': f'{label} / {model}' if model else label} if label else {}
    def _stream(self): self.buf, self.n, self.subs, self.taps = deque(), 0, [], []
    def _append(self, s):
        if not s: return
        self.buf.append(s); self.n += len(s)
        while self.n > SCROLLBACK and len(self.buf) > 1: self.n -= len(self.buf.popleft())
    def _emit(self, data):
        "To every socket attached - None: it has ended."
        for loop, q in list(self.subs):
            try: loop.call_soon_threadsafe(q.put_nowait, data)
            except RuntimeError: pass                     # socket's loop is gone; unsubscribe follows
    def _out(self, s):
        "What it wrote: kept, sent to the sockets, and read by every server-side reader."
        if not s: return
        self._append(s); self._emit(s)
        for f in list(self.taps):
            try: f(s)
            except Exception as e: logger.debug(f'session tap failed: {e}')
    def subscribe(self, loop, q): self.subs.append((loop, q))
    def unsubscribe(self, q): self.subs = [(l, x) for l, x in self.subs if x is not q]
    def tap(self, fn): self.taps.append(fn)
    def untap(self, fn): self.taps = [f for f in self.taps if f is not fn]
    def scrollback(self): return ''.join(self.buf)
    def tail_chars(self, n):
        "The last n characters, without joining the whole 200 KB scrollback to slice off its end."
        out, got = [], 0
        for chunk in reversed(self.buf):
            out.append(chunk); got += len(chunk)
            if got >= n: break
        return ''.join(reversed(out))[-n:]
    def idle(self) -> float:
        """Seconds since this session last printed anything. An agent that has gone quiet is not working - it is waiting at its own prompt,
        which means it is waiting on YOU."""
        return round(time.time() - self.last, 1)
    def resize(self, rows, cols): self.rows, self.cols = int(rows), int(cols)
    def quiet_for(self, _secs: float): return None          # only a pane repaints as it is attached or resized (Term): nothing here to keep off its idle clock
    def phase(self) -> str: return 'working' if self.alive and self.busy else 'parked'
    def tail(self, n=3) -> list:
        "The last few readable lines - a card-sized peephole into what it is doing."
        from .terminal import plain
        return [l for l in plain(self.tail_chars(6000)).splitlines() if l.strip()][-n:]
    def look_files(self):
        """Dirty now minus dirty as it began, kept for files() - on the kept lists' clock (terminal.look_all_files), never a page's read (the
        owner's live log, 2026-12-08: /api/runs/live 8 s in git)."""
        if not (self.task_id and self.alive and self.cwd and self.dirty0 is not None): return
        from . import blackboard as bb
        try: self._files = (sorted(bb.dirty(self.cwd) - self.dirty0), time.time())
        except Exception: pass
    def _left(self):
        "What every session does as it idles out: the page it had open kept for the one that comes back, its browser closed, itself off the list, and its watchers and its run's record told."
        from . import browserview, handraise, terminal, workerstate
        try:
            st = browserview.state(self.sid, fresh=True)
            if st.get('open'): browserview.keep_page(self.task_id, st.get('url'))
            # ...and closed whether or not its view answers: a daemon whose screencast went quiet kept its Chrome alive past the session
            # (the product audit, 2026-11-08) - close() asks only agent-browser's own files whether there is one to close
            browserview.close(self.sid, self.task_id)
        except Exception as e: logger.debug(f'the browser of task {self.task_id} was not closed on idle: {e}')
        terminal.SESSIONS.pop(self.sid, None)
        self._emit(None)
        workerstate.idled(self.store, self.task_id, self.sid)
        handraise.moved(self.task_id)
