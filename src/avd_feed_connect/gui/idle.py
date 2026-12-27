"""Hold off the desktop's idle timer while a session is open on mains power.

sdl-freerdp is launched with +sdl-allow-screensaver, so it no longer inhibits
idle for the whole session. Instead the app holds one inhibitor while at least
one session is running and the machine is on mains power. On battery the
desktop's own idle dim, lock and suspend settings apply. The app never
suspends the machine itself.

GTK-free so it can be tested: the caller passes the inhibit/uninhibit calls,
a main-thread dispatcher and the timer functions.
"""

import threading

from ..power import on_ac_power

CHECK_SECONDS = 15


class IdleInhibitor:
    def __init__(self, inhibit, uninhibit, run_on_main, add_timer, remove_timer,
                 on_ac=on_ac_power, interval=CHECK_SECONDS, on_empty=None):
        """``inhibit()`` returns a cookie (0 or None on failure);
        ``uninhibit(cookie)`` releases it. ``run_on_main(fn)`` runs ``fn`` on
        the GTK main thread. ``add_timer(seconds, fn)`` repeats ``fn`` while it
        returns True and returns an id for ``remove_timer(id)``. ``on_empty()``
        runs on the main thread when the last session ends."""
        self._inhibit = inhibit
        self._uninhibit = uninhibit
        self._run_on_main = run_on_main
        self._add_timer = add_timer
        self._remove_timer = remove_timer
        self._on_ac = on_ac
        self._interval = interval
        self._on_empty = on_empty
        self._lock = threading.Lock()
        self._sessions = {}   # key -> callable returning False once the session is gone
        self._cookie = None   # main thread only
        self._timer = None    # main thread only

    @property
    def inhibited(self):
        return bool(self._cookie)

    @property
    def running(self):
        """Whether any counted session is still open."""
        with self._lock:
            return bool(self._sessions)

    def session_started(self, key, alive=None):
        """Count a running session. Safe from any thread. ``alive`` lets the
        periodic check drop a session whose process has gone."""
        with self._lock:
            self._sessions[key] = alive or (lambda: True)
        self._run_on_main(self.update)

    def session_ended(self, key):
        """Stop counting a session. Safe from any thread; unknown keys are fine."""
        with self._lock:
            self._sessions.pop(key, None)
        self._run_on_main(self.update)

    def update(self, _from_timer=False):
        """Re-check sessions and power, and take or release the inhibitor.
        Main thread only."""
        with self._lock:
            for key, alive in list(self._sessions.items()):
                try:
                    gone = not alive()
                except Exception:
                    gone = True
                if gone:
                    del self._sessions[key]
            running = bool(self._sessions)
        try:
            ac = bool(self._on_ac()) if running else False
        except Exception:
            ac = True
        want = running and ac
        if want and not self._cookie:
            try:
                self._cookie = self._inhibit() or None
            except Exception:
                self._cookie = None   # retried on the next check
        elif not want and self._cookie:
            cookie, self._cookie = self._cookie, None
            try:
                self._uninhibit(cookie)
            except Exception:
                pass
        if running and self._timer is None:
            self._timer = self._add_timer(self._interval, self._tick)
        elif not running and self._timer is not None:
            timer, self._timer = self._timer, None
            if not _from_timer:   # a firing timer ends itself by returning False
                self._remove_timer(timer)
            if self._on_empty:
                self._on_empty()
        return False

    def _tick(self):
        self.update(_from_timer=True)
        return self._timer is not None

    def release(self):
        """Drop every session and the inhibitor (app shutdown). Main thread."""
        with self._lock:
            self._sessions.clear()
        self.update()
