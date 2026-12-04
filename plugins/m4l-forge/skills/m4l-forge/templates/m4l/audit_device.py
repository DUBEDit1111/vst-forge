"""
audit_device.py - static audit of a generated M4L device. No Ableton needed, < 1 s.

    python audit_device.py [Device.maxpat]

Max and Live fail silently: a duplicate longname, a cord to a missing inlet or a gen~
Param typo produces no error, just a broken device. This audit catches them.
  1. Live parameter contract: parameter_enable 1, parameter_modmode 0, unique longnames,
     shortname <= 15 chars, initial inside range, hover text (annotation) present,
     percent (unitstyle 5) params ranged 0-100.
  2. Cords: every id exists, every port index is inside the box's inlet/outlet count.
  3. Layout: every presentation box inside devicewidth x 169, no overlaps (1 px gap).
  4. gen~ lint: ASCII only; no scientific notation in History initialisers; no Param or
     History named after a gen~ operator; every dial reaches a declared Param through
     "prepend <name>" with the same min, max and default.
  5. sim_twin.py's PARAMS dict equals the genexpr Params (names, defaults, ranges),
     so the twin cannot silently drift from the device it claims to mirror.
  6. gen~ clamp()/clip() bounds are plain numbers. A bound built from a variable
     (e.g. 0.45 * samplerate) makes gen~ emit a hidden max(lo, hi) that the per-sample
     code sometimes cannot see: 'undeclared identifier max_NN' and a silent device,
     intermittently, so one good load in Live proves nothing.
Exit 1 on any failure.
"""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) > 1:
    path = sys.argv[1]
else:
    found = glob.glob(os.path.join(HERE, "*.maxpat"))
    if len(found) != 1:      # a stale copy beside the real device would be audited instead
        sys.exit("audit: found %d .maxpat files here; pass the one to audit as an argument" % len(found))
    path = found[0]
P = json.load(open(path, encoding="utf-8"))["patcher"]
BOXES = {b["box"]["id"]: b["box"] for b in P["boxes"]}
LINES = [l["patchline"] for l in P["lines"]]
fails = []
err = fails.append

# gen~ operator and keyword names that must not be used as Param/History names
# (a Param named "fract", "fold" or "gate" broke real devices).
GEN_OPS = set("""abs absdiff accum acos acosh and asin asinh atan atan2 atanh atodb bool buffer
ceil change clamp clip cos cosh counter cycle data dbtoa dcblock degrees delay delta div elapsed
eq exp exp2 fixdenorm fixnan floor fold fract ftom gate gen gt gte history interp isdenorm isnan
latch log log10 log2 lt lte mix mod mstosamps mtof mul neq noise not or param peek phasewrap
phasor plusequals poke pow radians rate round sah sample samplerate sampstoms scale selector
sign sin sinh slide smoothstep sqrt step sub switch t60 t60time tan tanh train trunc triangle
vectorsize wrap xor in out pi twopi halfpi e ln2 ln10 invpi sqrt2 sqrt1_2 degtorad radtodeg
min max mix float int return if else for while break continue""".split())

# 1. parameter contract
longnames = set()
for b in BOXES.values():
    if not b["maxclass"].startswith("live.") or b.get("parameter_enable") is None:
        continue
    vo = b.get("saved_attribute_attributes", {}).get("valueof", {})
    n = b.get("varname") or b["id"]
    if b.get("parameter_enable") != 1: err(n + ": parameter_enable != 1")
    if vo.get("parameter_modmode") != 0: err(n + ": parameter_modmode must be 0")
    ln = vo.get("parameter_longname")
    if not ln or ln in longnames: err(n + ": longname missing or duplicate (Live rejects silently)")
    longnames.add(ln)
    sn = vo.get("parameter_shortname", "")
    if not sn or len(sn) > 15: err(n + ": shortname missing or > 15 chars")
    if not b.get("annotation"): err(n + ": no hover text (annotation)")
    lo, hi = vo.get("parameter_mmin", 0), vo.get("parameter_mmax", 1)
    init = (vo.get("parameter_initial") or [lo])[0]
    if not lo <= init <= hi: err(n + ": initial %s outside %s..%s" % (init, lo, hi))
    # % style formats the raw value, it does not scale: a 0-1 range would read 0-1 %.
    # Any real percent range (0-100, 0-200, -100..100) passes; fractions fail.
    if vo.get("parameter_unitstyle") == 5 and max(abs(lo), abs(hi)) <= 1:
        err(n + ": %% param ranged as a fraction (%s..%s); use 0-100 and divide in the DSP" % (lo, hi))

# 2. cords
for l in LINES:
    (s, so), (d, di) = l["source"], l["destination"]
    if s not in BOXES or d not in BOXES:
        err("cord to missing box %s -> %s" % (s, d)); continue
    label = lambda b: b.get("text") or b.get("varname") or b["maxclass"]
    if so >= BOXES[s]["numoutlets"]: err("%s has no outlet %d" % (label(BOXES[s]), so))
    if di >= BOXES[d]["numinlets"]: err("%s has no inlet %d" % (label(BOXES[d]), di))

# 3. layout
W = P.get("devicewidth", 0)
pres = [b for b in BOXES.values() if b.get("presentation") == 1]
for b in pres:
    x, y, w, h = b["presentation_rect"]
    if x < 0 or y < 0 or x + w > W or y + h > 169:
        err("%s outside %dx169" % (b.get("varname") or b.get("text"), W))
for i, a in enumerate(pres):
    for c in pres[i + 1:]:
        A, C = a["presentation_rect"], c["presentation_rect"]
        if A[0] < C[0] + C[2] + 1 and C[0] < A[0] + A[2] + 1 and A[1] < C[1] + C[3] + 1 and C[1] < A[1] + A[3] + 1:
            err("overlap %s / %s" % (a.get("varname") or a.get("text"), c.get("varname") or c.get("text")))

# 4. gen~ lint and dial -> Param wiring
for gen in [b for b in BOXES.values() if (b.get("text") or "").split(" ")[0] == "gen~" and "patcher" in b]:
    code = next(x["box"]["code"] for x in gen["patcher"]["boxes"] if x["box"]["maxclass"] == "codebox")
    if any(ord(ch) > 127 for ch in code): err("gen~ code has non-ASCII characters")
    params = {}
    for m in re.finditer(r"^\s*Param\s+(\w+)\s*\(([^)]*)\)", code, re.M):
        name, args = m.group(1), [a.strip() for a in m.group(2).split(",")]
        kw = dict(a.split("=") for a in args[1:] if "=" in a)
        params[name] = (float(args[0]), float(kw.get("min", "nan")), float(kw.get("max", "nan")))
    for m in re.finditer(r"^\s*(Param|History)\s+(\w+)\s*\(([^)]*)\)", code, re.M):
        if m.group(2).lower() in GEN_OPS: err("gen~ %s '%s' is a gen operator name (compiles to silence); rename it, e.g. '%shz' or '%samt', here, in the dial's prepend and in the twin" % (m.group(1), m.group(2), m.group(2), m.group(2)))
        if m.group(1) == "History" and re.search(r"\d[eE][-+]?\d", m.group(3)):
            err("History %s: scientific notation in initialiser" % m.group(2))
    feeds = {l["source"][0] for l in LINES if l["destination"][0] == gen["id"]}
    for l in LINES:
        dial, pre = BOXES.get(l["source"][0]), BOXES.get(l["destination"][0])
        if not (dial and pre and dial["maxclass"].startswith("live.") and pre["id"] in feeds):
            continue
        t = (pre.get("text") or "").split()
        if len(t) != 2 or t[0] != "prepend": continue
        vo = dial["saved_attribute_attributes"]["valueof"]
        if t[1] not in params:
            err("%s -> '%s': no such gen~ Param" % (vo["parameter_longname"], t[1])); continue
        dflt, lo, hi = params[t[1]]
        if (lo, hi) != (vo["parameter_mmin"], vo["parameter_mmax"]):
            err("%s range %s..%s != Param %s..%s" % (t[1], vo["parameter_mmin"], vo["parameter_mmax"], lo, hi))
        if dflt != vo["parameter_initial"][0]:
            err("%s initial %s != Param default %s" % (t[1], vo["parameter_initial"][0], dflt))

# 5. sim twin declares the same Params as the genexpr (name, default, min, max)
twin = os.path.join(os.path.dirname(os.path.abspath(path)), "sim_twin.py")
if os.path.exists(twin):
    m = re.search(r"^PARAMS\s*=\s*(\{.*?\})\s*$", open(twin, encoding="utf-8").read(), re.M | re.S)
    if not m:
        err("sim_twin.py has no PARAMS dict to compare with the genexpr")
    else:
        tw = {k: tuple(float(x) for x in v) for k, v in eval(m.group(1), {}).items()}
        for gen in [b for b in BOXES.values() if (b.get("text") or "").split(" ")[0] == "gen~" and "patcher" in b]:
            code = next(x["box"]["code"] for x in gen["patcher"]["boxes"] if x["box"]["maxclass"] == "codebox")
            gp = {}
            for mm in re.finditer(r"^\s*Param\s+(\w+)\s*\(([^)]*)\)", code, re.M):
                a = [s.strip() for s in mm.group(2).split(",")]
                kw = dict(s.split("=") for s in a[1:] if "=" in s)
                gp[mm.group(1)] = (float(a[0]), float(kw.get("min", "nan")), float(kw.get("max", "nan")))
            if gp != tw:
                err("sim twin PARAMS %s != genexpr Params %s" % (tw, gp))

# 6. clamp()/clip() bounds must be numeric literals (intermittent max_NN compile trap)
def _top_args(s, i):
    depth, start, out = 0, i, []
    for j in range(i - 1, len(s)):
        c = s[j]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                out.append(s[start:j].strip())
                return out
        elif c == "," and depth == 1:
            out.append(s[start:j].strip())
            start = j + 1
    return out


for gen in [b for b in BOXES.values() if (b.get("text") or "").split(" ")[0] == "gen~" and "patcher" in b]:
    code = next(x["box"]["code"] for x in gen["patcher"]["boxes"] if x["box"]["maxclass"] == "codebox")
    code = re.sub(r"//[^\n]*", "", code)
    for mm in re.finditer(r"\b(clamp|clip)\(", code):
        for bound in _top_args(code, mm.end())[1:3]:
            if not re.fullmatch(r"-?\d+(\.\d+)?", bound):
                err("gen~ %s() bound %r is not a plain number: intermittent 'max_NN' compile trap. "
                    "Use a numeric bound, then an if for the variable ceiling" % (mm.group(1), bound))

print("\n".join("FAIL " + f for f in fails) or "AUDIT OK: %d params, %d cords, %d presentation boxes"
      % (len(longnames), len(LINES), len(pres)))
sys.exit(1 if fails else 0)
