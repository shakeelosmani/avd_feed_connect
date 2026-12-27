"""IdleInhibitor: one idle inhibitor while a session runs on mains power."""

from avd_feed_connect.gui.idle import IdleInhibitor


class Harness:
    def __init__(self, ac=True):
        self.ac = ac
        self.held = set()
        self.next_cookie = 1
        self.timers = {}
        self.next_timer = 100
        self.guard = IdleInhibitor(
            inhibit=self.inhibit, uninhibit=self.uninhibit,
            run_on_main=lambda fn: fn(), add_timer=self.add_timer,
            remove_timer=self.remove_timer, on_ac=lambda: self.ac)

    def inhibit(self):
        cookie, self.next_cookie = self.next_cookie, self.next_cookie + 1
        self.held.add(cookie)
        return cookie

    def uninhibit(self, cookie):
        self.held.remove(cookie)

    def add_timer(self, seconds, fn):
        assert seconds == 15
        tid, self.next_timer = self.next_timer, self.next_timer + 1
        self.timers[tid] = fn
        return tid

    def remove_timer(self, tid):
        del self.timers[tid]

    def tick(self):
        for tid, fn in list(self.timers.items()):
            if not fn():
                del self.timers[tid]


def test_no_session_no_inhibitor():
    h = Harness()
    h.guard.update()
    assert not h.held and not h.timers


def test_session_on_ac_inhibits_until_it_ends():
    h = Harness(ac=True)
    h.guard.session_started("a")
    assert len(h.held) == 1 and len(h.timers) == 1
    h.guard.session_ended("a")
    assert not h.held and not h.timers


def test_session_on_battery_does_not_inhibit():
    h = Harness(ac=False)
    h.guard.session_started("a")
    assert not h.held
    assert len(h.timers) == 1   # still watching for the charger


def test_two_sessions_hold_one_inhibitor_until_the_last_ends():
    h = Harness()
    h.guard.session_started("a")
    h.guard.session_started("b")
    assert len(h.held) == 1 and len(h.timers) == 1
    h.guard.session_ended("a")
    assert len(h.held) == 1
    h.guard.session_ended("b")
    assert not h.held and not h.timers


def test_power_changes_mid_session():
    h = Harness(ac=True)
    h.guard.session_started("a")
    assert h.held
    h.ac = False
    h.tick()
    assert not h.held and h.timers
    h.ac = True
    h.tick()
    assert len(h.held) == 1


def test_dead_process_is_dropped_on_the_next_check():
    h = Harness()
    alive = {"a": True}
    h.guard.session_started("a", alive=lambda: alive["a"])
    alive["a"] = False
    h.tick()
    assert not h.held and not h.timers


def test_unknown_end_and_failed_inhibit_are_harmless():
    h = Harness()
    h.guard.session_ended("nope")
    h.inhibit = lambda: 0
    h.guard._inhibit = h.inhibit
    h.guard.session_started("a")
    assert not h.guard.inhibited
    h.guard._inhibit = Harness.inhibit.__get__(h)
    h.tick()
    assert h.guard.inhibited


def test_power_check_error_keeps_the_inhibitor():
    h = Harness()
    h.guard._on_ac = lambda: 1 / 0
    h.guard.session_started("a")
    assert h.held


def test_release_drops_everything():
    h = Harness()
    h.guard.session_started("a")
    h.guard.session_started("b")
    h.guard.release()
    assert not h.held and not h.timers


def test_on_empty_runs_when_the_last_session_ends():
    h = Harness()
    calls = []
    h.guard._on_empty = lambda: calls.append(1)
    h.guard.session_started("a")
    h.guard.session_started("b")
    assert h.guard.running
    h.guard.session_ended("a")
    assert calls == []
    h.guard.session_ended("b")
    assert calls == [1] and not h.guard.running
