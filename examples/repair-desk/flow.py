"""The clip at the top of the README: realrec examples/repair-desk/flow.py --out out"""
URL = "index.html"
SCALE = 1.75
START = (760, 470)


def perform(ui):
    page = ui.page
    ui.read()
    ui.click(page.get_by_label("What is broken?"))
    ui.type("Toaster, lever won't stay down", fixes=(1, 1))
    assert page.get_by_label("What is broken?").input_value() == "Toaster, lever won't stay down"
    ui.click(page.locator(".slots label", has_text="14:30"))
    ui.click(page.get_by_role("button", name="Book the bench"))
    ui.wait_until(lambda: "Booked for 14:30" in page.get_by_role("status").inner_text())
    ui.mark("booked")
    ui.move(page.locator(".job.new"), loose=True)
    ui.read(1.8, 2.2)
