"""Reference flow for the pair: the same actions in both builds (--url or --before/--after)."""
URL = "http://localhost:8000/app/before/index.html"
START = (900, 520)


def prepare(ui):
    ui.page.wait_for_selector("#lines li")


def perform(ui):
    ui.read(1.2, 1.6)
    ui.click(ui.page.get_by_role("button", name="Remove Olive oil"))
    ui.wait_until(lambda: ui.page.locator("#lines li").count() == 3)
    ui.mark("removed")
    ui.move(ui.page.locator("#total"), loose=True)
    ui.read(2.0, 2.4)
