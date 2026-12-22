"""What `realrec learn` keeps: a rolling log of mouse use, and counts of how keys were pressed. No Windows calls here.

Mouse: seg-<UTC start>-a<active s>-c<clicks>.csv.gz
  First line: settings as JSON. Then `@<n> <mouse|touchpad>` names a device, `-` marks left-out input, and
  `ms since the row before,x,y,device[,button flags,wheel]` is one sample.
Keys: keys-<UTC start>-n<keys>.json
  Histograms of at least MIN_KEYS keys together, by kind of key. No key, no text, no order.
"""
import bisect
import datetime as dt
import gzip
import json
import math
import os
import re
import zlib

MAX_ACTIVE = 10 * 3600      # seconds of movement kept
MAX_BYTES = 100 * 2 ** 20
MAX_KEYS = 100_000
SEG_ACTIVE, SEG_AGE = 600, 86400
IDLE = 2.0                  # a longer gap ends a burst and is not active time
FLUSH = 30.0
TICK_MS = 8                 # 125 samples a second, whatever the mouse reports
LEFT_DOWN = 0x0001          # RI_MOUSE_* flag
SEG = re.compile(r"seg-(\d{8}T\d{6}Z)(?:\.\d+)?-a(\d+)-c(\d+)\.csv\.gz$")
KEYS = re.compile(r"keys-(\d{8}T\d{6}Z)(?:\.\d+)?-n(\d+)\.json$")


# --- mouse segments -------------------------------------------------------------------------------

def read_text(path):
    """Text of a segment, up to the last whole line when the writer died."""
    unzip, out = zlib.decompressobj(31), []
    with open(path, "rb") as f:
        while block := f.read(256):  # a damaged tail takes only its own small block with it
            try:
                out.append(unzip.decompress(block))
            except zlib.error:
                break
    text = b"".join(out).decode("ascii", "ignore")
    return text[:text.rfind("\n") + 1]


def rows(text):
    """(gap ms or None after left-out input, x, y, device, button flags, wheel) per sample."""
    cut = False
    for line in text.splitlines()[1:]:
        if line[0] == "-":
            cut = True
        elif line[0] != "@":
            v = [int(p) for p in line.split(",")]
            yield (None if cut else v[0], v[1], v[2], v[3], *(v[4:] or (0, 0)))
            cut = False


def totals(text):
    active = clicks = 0
    for gap, _, _, _, buttons, _ in rows(text):
        active += gap if gap is not None and gap <= IDLE * 1000 else 0
        clicks += bool(buttons & LEFT_DOWN)
    return active / 1000, clicks


def store(home, stem, text):
    """Write a finished segment, named after what is in it; None and nothing written for an empty one."""
    active, clicks = totals(text)
    if not (active or clicks):
        return None
    done, tmp = home / f"{stem}-a{active:.0f}-c{clicks}.csv.gz", home / f"{stem}.tmp"
    with gzip.open(tmp, "wb", 9) as f:
        f.write(text.encode("ascii"))
    os.replace(tmp, done)
    return done


def seal(part):
    """Turn a .part, whole or cut off, into a finished segment; an empty one goes away."""
    store(part.parent, part.name[:-len(".part")], read_text(part))
    part.unlink()


def segments(home):
    """[(path, active s, clicks, bytes)], oldest first."""
    out = []
    for p in sorted(home.glob("seg-*.csv.gz")):
        if m := SEG.match(p.name):
            out.append((p, int(m[2]), int(m[3]), p.stat().st_size))
    return out


def key_blocks(home):
    """[(path, keys, bytes)], oldest first."""
    return [(p, int(m[2]), p.stat().st_size) for p in sorted(home.glob("keys-*.json")) if (m := KEYS.match(p.name))]


def stamp(when=None):
    return (when or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")


def epoch(text):
    return dt.datetime.strptime(text, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc).timestamp()


def free_stem(home, kind):
    """A name for a new file that no other has, also within the same second."""
    n, now = 0, stamp()
    while list(home.glob((stem := f"{kind}-{now}.{n:03d}" if n else f"{kind}-{now}") + "[-.]*")):
        n += 1
    return stem


def cut_out(text, begun, lo, hi):
    """(text without the samples from lo to hi, how many went). Times are epoch s, `begun` the first row's."""
    head, *lines = text.splitlines()
    out, ms, held, cut, gone = [head], 0, 0, False, 0
    for line in lines:
        if line[0] == "@":
            out.append(line)
            continue
        if line[0] != "-":
            gap, rest = line.split(",", 1)
            ms += int(gap)
            held += int(gap)  # a row stores the time since the row before: removed rows hand theirs on
            if not lo <= begun + ms / 1000 <= hi:
                out.append(f"{held},{rest}")
                held, cut = 0, False
                continue
            gone += 1
        if not cut:
            out.append("-")
            cut = True
    return "\n".join(out) + "\n", gone


def drop(home, lo, hi):
    """Remove lo..hi (epoch s): (mouse samples, active s, clicks, keys) removed. Recorder stopped.
    Counts of keys have no times inside, so every block that touches the range goes whole."""
    for p in home.glob("seg-*.part"):
        seal(p)
    samples = active = clicks = keys = 0
    for path, *_ in segments(home):
        text = read_text(path)
        kept, gone = cut_out(text, epoch(SEG.match(path.name)[1]), lo, hi)
        if not gone:
            continue
        before, after = totals(text), totals(kept)
        if store(home, path.name[:path.name.rindex("-a")], kept) != path:
            path.unlink()
        samples, active, clicks = samples + gone, active + before[0] - after[0], clicks + before[1] - after[1]
    for path, n, _ in key_blocks(home):
        block = json.loads(path.read_text())
        if epoch(block["start"]) <= hi and epoch(block["end"]) + 1 >= lo:
            path.unlink()
            keys += n
    return samples, active, clicks, keys


class Log:
    """Writes mouse samples into segments and keeps the folder under its caps. The caller passes the time."""

    def __init__(self, home, settings=lambda: {}, max_active=MAX_ACTIVE, max_bytes=MAX_BYTES):
        self.home, self.settings, self.max_active, self.max_bytes = home, settings, max_active, max_bytes
        self.f, self.sealed = None, 0
        for p in home.glob("seg-*.part"):
            seal(p)
        for p in home.glob("*.tmp"):
            p.unlink()
        self.trim()

    def trim(self):
        kept = segments(self.home)
        while kept and (sum(s[1] for s in kept) > self.max_active or sum(s[3] for s in kept) > self.max_bytes):
            kept.pop(0)[0].unlink()

    def _open(self, t):
        stem = free_stem(self.home, "seg")
        self.part = self.home / f"{stem}.part"
        self.f, self.zip = open(self.part, "wb"), zlib.compressobj(6, zlib.DEFLATED, 31)
        self.begun = self.ms0 = self.flushed = t
        self.ms, self.active, self.known, self.cut = 0, 0.0, set(), False
        self.now_set = self.settings()
        self.buf = [json.dumps({"start": stem[4:20], **self.now_set}) + "\n"]

    def skip(self):
        """Something was left out here: the next sample does not continue the one before."""
        if self.f and not self.cut:
            self.buf.append("-\n")
            self.cut = True

    def add(self, t, x, y, dev, kind, buttons=0, wheel=0):
        if self.f:
            gap = t - self.ms0 - self.ms / 1000
            if self.active >= SEG_ACTIVE or t - self.begun >= SEG_AGE or (gap > IDLE and self.settings() != self.now_set):
                self.close()
        if not self.f:
            self._open(t)
        ms = round((t - self.ms0) * 1000)
        step, self.ms = ms - self.ms, ms
        if dev not in self.known:
            self.known.add(dev)
            self.buf.append(f"@{dev} {kind}\n")
        if not self.cut and step <= IDLE * 1000:
            self.active += step / 1000
        self.cut = False
        self.buf.append(f"{step},{x},{y},{dev},{buttons},{wheel}\n" if buttons or wheel else f"{step},{x},{y},{dev}\n")
        if t - self.flushed >= FLUSH:
            self.flush(t)

    def flush(self, t):
        if self.f and self.buf:
            self.f.write(self.zip.compress("".join(self.buf).encode("ascii")) + self.zip.flush(zlib.Z_SYNC_FLUSH))
            self.f.flush()
            os.fsync(self.f.fileno())
            self.buf = []
        self.flushed = t

    def close(self):
        if not self.f:
            return
        self.flush(self.flushed)
        self.f.write(self.zip.flush())
        self.f.close()
        self.f, self.sealed = None, self.sealed + 1
        seal(self.part)
        self.trim()


# --- keys: how, never what ------------------------------------------------------------------------

TYPED = "letter", "digit", "space", "punctuation", "enter", "backspace"
SHORTCUT = "modifier"                     # Ctrl, Alt, Win: what is pressed with them is no typing
SHIFT, OTHER = "shift", "other"
# Nothing is written before this many keys are counted together. A password of 8 to 30 keys is then at
# most 6% of what it is mixed with, and there is no smaller state on disk to compare with.
MIN_KEYS = 500
MIN_CELL = 20                             # a histogram with fewer entries is thrown away: a single one could stand out
EDGES = [10 * 2 ** (i / 8) for i in range(62)]  # ms, 9% apart, 10 ms to 2 s
LONG = 4                                  # Backspaces in a row that delete a word instead of a slip
STALE = 5.0                               # s after which a key that never came up is forgotten


def kind_of(vk):
    """The coarse class of a virtual key. The only place that sees which key it was."""
    if 0x41 <= vk <= 0x5A:
        return "letter"
    if 0x30 <= vk <= 0x39 or 0x60 <= vk <= 0x69:
        return "digit"
    if vk in (0x10, 0xA0, 0xA1):
        return SHIFT
    if vk in (0x11, 0x12, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C):
        return SHORTCUT
    if 0xBA <= vk <= 0xC0 or 0xDB <= vk <= 0xDF or vk == 0xE2 or 0x6A <= vk <= 0x6F:
        return "punctuation"
    return {0x20: "space", 0x0D: "enter", 0x08: "backspace"}.get(vk, OTHER)


def bin_of(ms):
    return bisect.bisect_right(EDGES, ms)


def middle(i):
    """ms in the middle of a bin."""
    return EDGES[0] if i == 0 else EDGES[i - 1] * 2 ** (1 / 16)


class Counts:
    """Counts of one or more blocks: histograms {bin: n} by kind, nothing else."""

    def __init__(self):
        self.keys, self.gaps, self.holds, self.overlaps, self.bursts = 0, {}, {}, {}, {}

    def add(self, block):
        self.keys += block["keys"]
        for mine, theirs in ((self.gaps, block["gaps"]), (self.holds, block["holds"])):
            for name, cells in theirs.items():
                own = mine.setdefault(name, {})
                for i, n in cells.items():
                    own[int(i)] = own.get(int(i), 0) + n
        for mine, theirs in ((self.overlaps, block["overlaps"]), (self.bursts, block["bursts"])):
            for name, n in theirs.items():
                mine[name] = mine.get(name, 0) + n


class KeyStats:
    """Counts how keys are pressed. `key` is any number that tells held keys apart; it is kept only while the key is down."""

    def __init__(self, home=None, min_keys=MIN_KEYS, max_keys=MAX_KEYS, clock=stamp):
        self.home, self.min_keys, self.max_keys, self.clock = home, min_keys, max_keys, clock
        self.held, self.last, self.run = {}, None, 0
        self.now, self.start = Counts(), None

    def skip(self):
        """Other input came between: what follows does not continue what was typed before."""
        self._burst()
        self.last = None

    def forget_held(self):
        self.skip()
        self.held = {}

    def press(self, t, key, kind):
        """True when a block was written."""
        self.held = {k: v for k, v in self.held.items() if t - v[2] < STALE}
        if key in self.held:  # auto-repeat
            self.held[key][2] = t
            if kind == "backspace" and self.run:
                self.run = LONG
            return False
        self.held[key] = [kind, t, t, False]
        if kind == SHIFT:
            return False
        mods = [v for v in self.held.values() if v[0] == SHORTCUT]
        if mods or kind not in TYPED:
            for v in mods:
                v[2] = t
            self.held[key][3] = True  # its hold time is not counted
            self.skip()
            return False
        now = self.now
        self.start = self.start or self.clock()
        now.keys += 1
        if self.last and t - self.last[1] <= IDLE:
            before, when, which = self.last
            pair = f"{before}>{kind}"
            cells, i = now.gaps.setdefault(pair, {}), bin_of((t - when) * 1000)
            cells[i] = cells.get(i, 0) + 1
            now.overlaps[pair] = now.overlaps.get(pair, 0) + (which in self.held)
        else:
            self._burst()
        if kind == "backspace":
            self.run += 1
        else:
            self._burst()
        self.last = kind, t, key
        return now.keys >= self.min_keys and self.write()

    def release(self, t, key):
        kind, down, _, left_out = self.held.pop(key, (None, 0, 0, True))
        if kind in TYPED and not left_out and t - down <= IDLE:
            cells, i = self.now.holds.setdefault(kind, {}), bin_of((t - down) * 1000)
            cells[i] = cells.get(i, 0) + 1

    def _burst(self):
        if self.run:
            size = str(min(self.run, LONG))
            self.now.bursts[size] = self.now.bursts.get(size, 0) + 1
        self.run = 0

    def write(self):
        """One finished block."""
        done, self.now = self.now, Counts()
        gaps, holds = ({k: {i: c[i] for i in sorted(c)} for k, c in sorted(side.items()) if sum(c.values()) >= MIN_CELL} for side in (done.gaps, done.holds))
        out = {"start": self.start, "end": self.clock(), "keys": done.keys, "gaps": gaps, "holds": holds,
               "overlaps": {k: done.overlaps[k] for k in gaps}, "bursts": dict(sorted(done.bursts.items()))}
        self.start = None
        if not self.home:
            self.last_block = out
            return True
        tmp = self.home / "keys.tmp"
        tmp.write_text(json.dumps(out))
        os.replace(tmp, self.home / f"{free_stem(self.home, 'keys')}-n{done.keys}.json")
        blocks = key_blocks(self.home)
        while blocks and sum(b[1] for b in blocks) > self.max_keys:
            blocks.pop(0)[0].unlink()
        return True


def quantile(cells, q):
    """Value (ms) below which the share q of a histogram lies."""
    total, seen = sum(cells.values()), 0
    for i in sorted(cells):
        if seen + cells[i] >= q * total:
            return middle(i) * 2 ** (((q * total - seen) / cells[i] - 0.5) / 8)
        seen += cells[i]
    return math.nan
