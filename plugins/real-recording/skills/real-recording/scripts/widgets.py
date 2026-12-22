"""Find the controls of a native Linux program through its accessibility tree (AT-SPI).

Tree starts a message bus for the program and asks this file, run by the system's Python as the program's
user, for a list of what is on screen. Flows use it as ui.widget(name, role, nth).
"""
import json
import os
import subprocess
import sys
import time

NOISE = {"application", "frame", "filler", "panel", "separator", "redundant object", "unknown", "root pane", "viewport"}


class Tree:
    def __init__(self, who, env, programs, screen):
        from Xlib import display  # not there for the system's Python, which runs serve()
        self.who, self.env, self.ask, self.logs = who, env, None, screen.logs
        # An earlier run's accessibility bus is gone, but its address stays on the screen's root window.
        d = display.Display()
        d.screen().root.delete_property(d.intern_atom("AT_SPI_BUS"))
        d.sync()
        d.close()
        bus = screen.run(*who, "dbus-daemon", "--session", "--nofork", "--print-address", stdout=subprocess.PIPE, env=env)
        programs.append(bus)
        env["DBUS_SESSION_BUS_ADDRESS"] = bus.stdout.readline().decode().strip()
        env["QT_LINUX_ACCESSIBILITY_ALWAYS_ON"] = "1"
        # Up before the program: one that starts it by asking for it can hang until the message times out.
        programs.append(screen.run(*who, "/usr/libexec/at-spi-bus-launcher", "--launch-immediately", env=env))
        d, end = display.Display(), time.time() + 5
        while not d.screen().root.get_full_property(d.intern_atom("AT_SPI_BUS"), 0) and time.time() < end:
            time.sleep(0.05)
        d.close()

    def rows(self):
        """[{role, name, text, box, on}] of every control on screen."""
        if not self.ask or self.ask.poll() is not None:
            self.ask = subprocess.Popen([*self.who, "/usr/bin/python3", __file__], env=self.env, text=True,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.logs)
        self.ask.stdin.write("\n")
        self.ask.stdin.flush()
        line = self.ask.stdout.readline()
        if not line:
            raise RuntimeError("this program shows no accessibility tree: use (x, y, w, h) in window px")
        return json.loads(line)

    def inventory(self):
        """What ui.widget can find, one line each."""
        return [f'{r["role"]} {json.dumps(r["name"], ensure_ascii=False)}' + (f' text={json.dumps(r["text"][:40], ensure_ascii=False)}' if r["text"] else "")
                + " at {:.0f},{:.0f} {:.0f}x{:.0f}".format(*r["box"]) for r in self.rows() if r["role"] not in NOISE and (r["name"] or r["role"] != "label")]

    def find(self, name, role, nth):
        return Widget(self, name, role, nth)

    def close(self):
        if self.ask:
            self.ask.kill()
            self.ask.wait()


class Widget:
    """Looked up afresh at each use, like a Playwright locator."""

    def __init__(self, tree, name, role, nth):
        self.tree, self.name, self.role, self.nth = tree, name, role, nth

    def __repr__(self):
        return f"widget(name={self.name!r}, role={self.role!r}, nth={self.nth})"

    def _hits(self):
        rows = [r for r in self.tree.rows() if not self.role or self.role in r["role"]]
        if self.name is None:
            return rows
        return [r for r in rows if r["name"] == self.name] or [r for r in rows if self.name.lower() in r["name"].lower()]

    def _row(self, timeout=3):
        end = time.time() + timeout
        while True:
            hits = self._hits()
            if len(hits) > self.nth:
                return hits[self.nth]
            if time.time() > end:
                raise RuntimeError(f"no {self}; on screen: " + "; ".join(self.tree.inventory()[:25]))
            time.sleep(0.1)

    def count(self):
        return len(self._hits())

    def bounding_box(self):
        return dict(zip(("x", "y", "width", "height"), self._row()["box"]))

    def text(self):
        """What it contains: typed text, a number, else its label."""
        r = self._row()
        return r["text"] or r["name"]

    def checked(self):
        return self._row()["on"]


def serve():
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    def walk(node, out, depth=0, scale=1):
        if node is None or depth > 40 or len(out) > 3000:
            return
        try:
            states = node.get_state_set()
            if depth > 1 and not states.contains(Atspi.StateType.SHOWING):
                return
            role, text = node.get_role_name(), ""
            if depth > 1:
                box = node.get_extents(Atspi.CoordType.SCREEN)
                if role in ("text", "entry", "spin button", "terminal", "paragraph", "document text", "password text", "combo box"):
                    part = node.get_text_iface()
                    text = Atspi.Text.get_text(part, 0, min(4000, Atspi.Text.get_character_count(part))) if part else ""
                if box.width > 0 and box.height > 0:
                    out.append({"role": role, "name": node.get_name() or "", "text": text, "box": [v * scale for v in (box.x, box.y, box.width, box.height)],
                                "on": states.contains(Atspi.StateType.CHECKED) or states.contains(Atspi.StateType.SELECTED)})
            if depth == 1 and "gtk" in (node.get_toolkit_name() or "").lower():
                scale = int(os.environ.get("GDK_SCALE", 1))  # GTK tells places in its own, unscaled pixels
            for i in range(min(node.get_child_count(), 500)):
                walk(node.get_child_at_index(i), out, depth + 1, scale)
        except gi.repository.GLib.Error:
            return  # it closed meanwhile

    for _ in sys.stdin:
        Atspi.get_desktop(0).clear_cache()
        out = []
        walk(Atspi.get_desktop(0), out)
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    serve()
