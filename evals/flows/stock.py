"""Reference flow: shows that the scenario can pass, and measures machine time without an agent."""
URL = "http://localhost:8000/app/index.html"
START = (900, 620)


def prepare(ui):
    ui.page.wait_for_selector("#rows tr")


def perform(ui):
    page = ui.page
    ui.read()
    cell = page.locator("#rows tr", has_text="Blue enamel mug").locator("td.q")
    ui.click(cell, times=2)
    ui.wait_until(lambda: page.locator("td.q input").count())
    ui.type("36\n", typo=0, retype=0)
    ui.wait_until(lambda: cell.inner_text() == "36")
    ui.click(page.locator("#note"))
    ui.type("Recounted on the back shelf, two boxes were hidden", fixes=(1, 2))
    assert page.locator("#note").input_value() == "Recounted on the back shelf, two boxes were hidden"
    ui.click(page.locator("#save"))
    ui.wait_until(lambda: "Saved" in page.locator("#state").inner_text())
    ui.mark("saved")
    ui.read(1.4, 1.9)
