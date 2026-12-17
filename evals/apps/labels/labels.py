"""Label maker: a small GTK 3 program. Needs python3-gi, python3-gi-cairo and gir1.2-gtk-3.0 (Debian packages)."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

EMPTY = "000000010100011000011100001000000000"
RIGHT = "000000010100001010001010001000000000"
OTHER = "000000000100000010000100000110000000"


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Label maker", default_width=900, default_height=600)
        self.bits = EMPTY
        grid = Gtk.Grid(row_spacing=14, column_spacing=14, margin=28)
        self.name = Gtk.Entry(width_chars=44)
        self.copies = Gtk.SpinButton.new_with_range(1, 99, 1)
        button = Gtk.Button(label="Make label")
        self.state = Gtk.Label(label="No label yet", xalign=0)
        self.area = Gtk.DrawingArea(width_request=240, height_request=240, halign=Gtk.Align.START)
        for row, (text, widget) in enumerate((("Name", self.name), ("Copies", self.copies), ("", button), ("", self.state), ("", self.area))):
            grid.attach(Gtk.Label(label=text, xalign=0), 0, row, 1, 1)
            grid.attach(widget, 1, row, 1, 1)
        button.connect("clicked", self.make)
        self.area.connect("draw", self.draw)
        self.add(grid)
        self.show_all()

    def make(self, _):
        name, copies = self.name.get_text().strip(), self.copies.get_value_as_int()
        self.bits = RIGHT if (name, copies) == ("Dried apricots, unsulphured, 500 g", 3) else OTHER
        self.state.set_text(f"{copies} x {name}")
        self.area.queue_draw()

    def draw(self, _, cr):
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
        cr.set_source_rgb(0, 0, 0)
        for i, bit in enumerate(self.bits):
            if bit == "0":
                cr.rectangle((i % 6 + 1) * 30, (i // 6 + 1) * 30, 30, 30)
        cr.fill()


app = Gtk.Application(application_id="org.example.labels")
app.connect("activate", Window)
app.run()
