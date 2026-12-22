"""Read a flow without running it: its settings, and the mistakes that can be seen in the text."""
import ast
from pathlib import Path

SETTINGS = {"URL", "LAUNCH", "SERVE", "BEFORE", "AFTER", "FILES", "PACKAGES", "BASE", "NETWORK", "WINDOWS", "START", "SCALE", "VALUES"}
UI = {"click", "move", "drag", "type", "scroll", "read", "mark", "wait_until", "hand", "page", "widget", "box", "aim", "out"}
ACTS = {"click", "dblclick", "fill", "press", "press_sequentially", "type", "check", "uncheck", "select_option", "hover", "tap",
        "drag_to", "set_input_files", "goto", "reload", "dispatch_event", "clear", "focus"}


def settings(tree):
    """The flow's constant settings."""
    got = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in SETTINGS:
            try:
                got[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass  # computed; the container sees the value
    return got


def root(node):
    while isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else None


def through_ui(func):
    """ui.click(...) or ui.hand.hotkey(...), but not ui.page....click()."""
    while isinstance(func, ast.Attribute):
        if func.attr == "page":
            return False
        func = func.value
    return isinstance(func, ast.Name) and func.id == "ui"


def check(path, pair=False):
    """(settings, [problem, ...])."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return {}, [f"line {e.lineno}: {e.msg}"]
    got, bad = settings(tree), []
    names = {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    if not names & {"URL", "LAUNCH", "BEFORE"}:
        bad.append('needs URL = "http://..." or "app/index.html", or LAUNCH = ["program"]')
    if "perform" not in funcs:
        return got, bad + ["needs def perform(ui)"]
    calls, checks = [], 0
    for name, func in funcs.items():
        if name in ("prepare", "reset"):
            continue
        for n in ast.walk(func):
            checks += isinstance(n, ast.Assert)
            if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
                continue
            what, owner = n.func.attr, root(n.func)
            calls.append(what)
            checks += what == "wait_until"
            if owner == "time" and what == "sleep":
                bad.append(f"line {n.lineno}: time.sleep: use ui.read() for the viewer or ui.wait_until() for the app")
            elif isinstance(n.func.value, ast.Name) and owner == "ui" and what not in UI:
                bad.append(f"line {n.lineno}: ui.{what} does not exist; there are {', '.join(sorted(UI - {'box', 'aim', 'out', 'hand', 'page'}))}")
            elif what in ACTS and not through_ui(n.func):
                bad.append(f"line {n.lineno}: .{what}() acts on the page without the pointer: use ui.{'type' if what in ('fill', 'press', 'press_sequentially') else 'click'}")
    if not checks:
        bad.append("perform() checks nothing: assert the result, or ui.wait_until(lambda: ...) on it")
    if pair and "mark" not in calls:
        bad.append("a pair needs ui.mark(name) at the moment to compare")
    last = funcs["perform"].body[-1]
    if not (isinstance(last, ast.Expr) and isinstance(last.value, ast.Call) and getattr(last.value.func, "attr", "") == "read"):
        bad.append("perform() must end with ui.read(1.4, 1.9), so that the result stays on screen")
    return got, bad
