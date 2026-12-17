"""Reference flow for the GTK program, by the names of its controls."""
LAUNCH = ["python3", "labels/labels.py"]
FILES = ["../apps/labels"]
PACKAGES = ["python3-gi", "python3-gi-cairo", "gir1.2-gtk-3.0"]
START = (900, 620)


def perform(ui):
    name, copies = ui.widget(role="text"), ui.widget(role="spin button")
    ui.read()
    ui.click(name)
    ui.type("Dried apricots, unsulphured, 500 g", fixes=(1, 1))
    assert name.text() == "Dried apricots, unsulphured, 500 g"
    ui.click(copies, times=2)
    ui.type("3\t", typo=0, retype=0)
    ui.click(ui.widget("Make label"))
    ui.wait_until(lambda: ui.widget("3 x Dried apricots").count())
    ui.mark("label")
    ui.read(1.6, 2.0)
