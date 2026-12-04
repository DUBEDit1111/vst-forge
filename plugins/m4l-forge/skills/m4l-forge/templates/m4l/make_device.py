"""
make_device.py - generate a Max for Live device (.amxd + readable .maxpat) from code.

    python make_device.py && python audit_device.py && python sim_twin.py

Never hand-edit the .amxd. Change DIALS / the patch below or the .genexpr, then rerun
all three scripts. The generator is the deliverable: keep it beside the device.

What it builds (KIND = "aaaa" audio effect, the template default):
    plugin~ 1 2 -> gen~ (codebox from GENEXPR, 2 in / 2 out) -> plugout~ 1 2
    live.dial x N -> prepend <gen Param> -> gen~ left inlet
For an instrument (KIND = "iiii") replace plugin~ with midiin -> midiparse -> ... -> gen~
and keep plugout~. For a MIDI effect (KIND = "mmmm") use midiin -> ... -> midiout and no
audio objects. Live's own templates are the reference for the object chain.

File format (layout copied from Live's own frozen devices; this exact writer has
produced devices that load in Live 12.4): little-endian chunks
    "ampf" <kind> | "meta" <u32 7> | "ptch" <mx@c archive>
and the archive is big-endian: "mx@c" header (16, 0, end-of-data offset), the
patcher JSON + "\n\0", any embedded files back to back, then a "dlst" directory with
one "dire" entry per file (type, fnam padded to 4, sz32, of32, vers, flag, mdat).
The patcher entry has flag 0x11; embedded dependency files flag 0. Without the
trailing NUL and dlst, Live reports "CreateDevice error 6: Device file broken".
"""
import json, os, struct

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "ToneDrive"
KIND = "aaaa"                    # aaaa audio effect, iiii instrument, mmmm MIDI effect
GENEXPR = "tonedrive.genexpr"
APPV = {"major": 8, "minor": 6, "revision": 2, "architecture": "x64", "modernui": 1}  # value verified loading in Live 12.4 / Max 9
DEVICE_H = 169                   # Live's fixed device height in pixels

# (varname, longname, shortname, gen Param, min, max, initial, exponent, unitstyle, units, hover text)
# unitstyle: 0 int, 1 float, 2 time (ms), 3 Hz, 4 dB, 5 %, 9 custom (units = printf format)
# initial is the real value (not pre-curved for the exponent). Ranges must equal the
# gen~ Param ranges; audit_device.py checks both.
DIALS = [
    ("td_tone", "Tone", "Tone", "tone", 20.0, 20000.0, 8000.0, 3.0, 3, "",
     "Lowpass cutoff. Turn down to darken; 20 kHz is open. Glides over 20 ms so sweeps never zipper."),
    ("td_drive", "Drive", "Drive", "drive", 0.0, 24.0, 0.0, 1.0, 4, "",
     "Saturation amount. 0 dB is clean and exactly linear; level is compensated as you push it."),
    ("td_output", "Output", "Output", "output", -24.0, 12.0, 0.0, 1.0, 4, "",
     "Output level after the tone filter."),
]

_id = 0
boxes, lines = [], []


def box(text, x, y, ins=1, outs=1, outlettype=None, w=None, h=22, maxclass="newobj", **attrs):
    global _id
    _id += 1
    b = {"id": "obj-%d" % _id, "maxclass": maxclass, "numinlets": ins, "numoutlets": outs,
         "patching_rect": [x, y, w or max(40, len(text or "") * 7 + 10), h]}
    if text is not None:
        b["text"] = text
    if outlettype is not None:
        b["outlettype"] = outlettype
    b.update(attrs)
    boxes.append(b)
    return b


def wire(s, so, d, di):
    lines.append({"source": [s["id"], so], "destination": [d["id"], di]})


GEN_CODE = open(os.path.join(HERE, GENEXPR), encoding="utf-8").read()
gen_patcher = {
    "fileversion": 1, "appversion": APPV, "classnamespace": "dsp.gen", "rect": [0, 0, 820, 640],
    "boxes": [
        {"box": {"id": "obj-1", "maxclass": "newobj", "text": "in 1", "numinlets": 0, "numoutlets": 1,
                 "outlettype": [""], "patching_rect": [30, 20, 30, 22]}},
        {"box": {"id": "obj-2", "maxclass": "newobj", "text": "in 2", "numinlets": 0, "numoutlets": 1,
                 "outlettype": [""], "patching_rect": [400, 20, 30, 22]}},
        {"box": {"id": "obj-3", "maxclass": "codebox", "numinlets": 2, "numoutlets": 2, "outlettype": ["", ""],
                 "patching_rect": [30, 60, 740, 480], "code": GEN_CODE}},
        {"box": {"id": "obj-4", "maxclass": "newobj", "text": "out 1", "numinlets": 1, "numoutlets": 0,
                 "patching_rect": [30, 570, 40, 22]}},
        {"box": {"id": "obj-5", "maxclass": "newobj", "text": "out 2", "numinlets": 1, "numoutlets": 0,
                 "patching_rect": [400, 570, 40, 22]}},
    ],
    "lines": [{"patchline": {"source": ["obj-1", 0], "destination": ["obj-3", 0]}},
              {"patchline": {"source": ["obj-2", 0], "destination": ["obj-3", 1]}},
              {"patchline": {"source": ["obj-3", 0], "destination": ["obj-4", 0]}},
              {"patchline": {"source": ["obj-3", 1], "destination": ["obj-5", 0]}}],
}

# ---- audio path ----
pin = box("plugin~ 1 2", 20, 20, ins=2, outs=2, outlettype=["signal", "signal"])
gen = box("gen~", 20, 300, ins=2, outs=2, outlettype=["signal", "signal"], w=160, patcher=gen_patcher)
pout = box("plugout~ 1 2", 20, 360, ins=2, outs=0)
wire(pin, 0, gen, 0)
wire(pin, 1, gen, 1)
wire(gen, 0, pout, 0)
wire(gen, 1, pout, 1)

# ---- dials -> gen~ Params (a "name value" message to the gen~ LEFT inlet) ----
PX0, PW, PGAP = 8, 50, 8
for i, (var, lng, sht, prm, lo, hi, init, ex, us, units, ann) in enumerate(DIALS):
    x = 220 + i * 90
    valueof = {"parameter_longname": lng, "parameter_shortname": sht, "parameter_type": 0,
               "parameter_mmin": lo, "parameter_mmax": hi, "parameter_initial_enable": 1,
               "parameter_initial": [init], "parameter_unitstyle": us, "parameter_modmode": 0}
    if ex != 1.0:
        valueof["parameter_exponent"] = ex
    if units:
        valueof["parameter_units"] = units
    d = box(None, x, 20, ins=1, outs=2, outlettype=["", "float"], w=44, h=48, maxclass="live.dial",
            varname=var, parameter_enable=1, showname=1, presentation=1,
            presentation_rect=[PX0 + i * (PW + PGAP), 30, PW, 48],
            annotation_name=lng, annotation=ann, hint=ann,
            saved_attribute_attributes={"valueof": valueof})
    p = box("prepend " + prm, x, 90, ins=1, outs=1, outlettype=[""])
    wire(d, 0, p, 0)
    wire(p, 0, gen, 0)

box(NAME.upper(), 400, 20, ins=1, outs=0, maxclass="comment", w=150, h=20, fontsize=12.0, fontface=1,
    presentation=1, presentation_rect=[PX0, 6, 150, 20])

DEVICE_W = max(PX0 * 2 + len(DIALS) * (PW + PGAP) - PGAP, 170)
patcher = {"patcher": {
    "fileversion": 1, "appversion": APPV, "classnamespace": "box", "rect": [100, 100, 1000, 700],
    "openinpresentation": 1, "gridsize": [15, 15], "devicewidth": DEVICE_W,
    "boxes": [{"box": b} for b in boxes], "lines": [{"patchline": l} for l in lines],
    "dependency_cache": [], "autosave": 0,
}}


def amxd(patch_json, kind, fname, embeds=()):
    """embeds: [(filename, typeTag, bytes)] e.g. ("engine.js", "TEXT", b"..."), ("x.gendsp", "gDSP", b"...")."""
    tag = lambda s: s.encode("ascii")
    be32 = lambda v: struct.pack(">I", v & 0xFFFFFFFF)
    field = lambda t, data: tag(t) + be32(8 + len(data)) + data
    MDAT = 3810000000            # fixed timestamp (seconds since 1904): byte-identical rebuilds
    files = [(fname, "JSON", patch_json.encode("utf-8") + b"\n\0", 0x11)]
    files += [(n, t, d, 0) for n, t, d in embeds]
    off, dires = 16, b""
    for name, typ, data, flag in files:
        nb = name.encode("utf-8")
        nb += b"\0" * (4 - len(nb) % 4)          # NUL-terminated, padded to 4
        body = (field("type", tag(typ)) + field("fnam", nb) + field("sz32", be32(len(data)))
                + field("of32", be32(off)) + field("vers", be32(0)) + field("flag", be32(flag))
                + field("mdat", be32(MDAT)))
        dires += tag("dire") + be32(8 + len(body)) + body
        off += len(data)
    arch = tag("mx@c") + be32(16) + be32(0) + be32(off) + b"".join(f[2] for f in files) \
        + tag("dlst") + be32(8 + len(dires)) + dires
    le = lambda t, data: tag(t) + struct.pack("<I", len(data)) + data
    return le("ampf", tag(kind)) + le("meta", struct.pack("<I", 7)) + le("ptch", arch)


if __name__ == "__main__":
    txt = json.dumps(patcher, indent=1, ensure_ascii=True)
    json.loads(txt)
    with open(os.path.join(HERE, NAME + ".maxpat"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    with open(os.path.join(HERE, NAME + ".amxd"), "wb") as f:
        f.write(amxd(txt, KIND, NAME + ".amxd"))
    print("wrote %s.amxd + .maxpat: %s, %d boxes, %d cords, %dx%d px"
          % (NAME, KIND, len(boxes), len(lines), DEVICE_W, DEVICE_H))
