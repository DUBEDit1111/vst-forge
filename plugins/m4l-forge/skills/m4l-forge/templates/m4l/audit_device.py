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
  7. Dead controls: every Live dial reaches gen~ through "prepend <Param>" (a dial whose cord
     is missing moves nothing and raises no error), every gen~ Param is set by exactly one
     dial, and every Param is used in the code after its declaration.
  8. Max patch traps, each found in a real device after every other check passed: #0 in a
     device patcher; dspstate~ beside a latency report; bare 'change' (integer mode); a comma
     message into line~/curve~; a live.text parameter (Live shows val1/val2); a cord from
     live.thisdevice (WARN only); a meter or a DSP-fed readout stored instead of hidden; a stored
     parameter written by a load-time chain (loadbang, live.thisdevice, metro).
  9. js/jsui files: present beside the device, and ES5 only (no let/const/arrows/ES6 Math).
 10. gen~ code traps that compile to silence or only sometimes: scientific notation and
     literals above int32 anywhere; function definitions after other statements; a top-level
     ?: on Params only; a value first assigned in a for loop and read after it. A local
     reassigned 20+ times prints WARN (the trigger is not known; maxcheck.py --runs 3 proves it).
Exit 1 on any failure; WARN lines never fail.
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
warns = []      # printed, never fail the audit: risks the audit cannot settle either way
_vo = lambda b: b.get("saved_attribute_attributes", {}).get("valueof", {})

# gen~ operator and keyword names that must not be used as Param/History names
# Measured 2026-12-06 (Live 12.4.16): Params named mix, gate, fract, fold, delay and rate compiled
# and worked. The ban stays as a free safe default (Histories and older Max are untested; the old
# "fract" failure was a BOM and a 1e9 History start).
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
        if m.group(2).lower() in GEN_OPS: err("gen~ %s '%s' is a gen operator name (safe default: Params named mix, gate, fract, fold, delay, rate compiled fine in Live 12.4, Histories and older Max untested); rename it, e.g. '%shz' or '%samt', here, in the dial's prepend and in the twin" % (m.group(1), m.group(2), m.group(2), m.group(2)))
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
            err("%s initial %s != Param default %s%s" % (t[1], vo["parameter_initial"][0], dflt,
                " (exponent dial: store the plain default; Live loads parameter_initial as shown, it is not pre-curved)"
                if vo.get("parameter_exponent", 1) != 1 else ""))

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

# 7. dead controls: dial -> prepend -> gen~ left inlet for every dial; every Param set by one dial and used
GENS = [b for b in BOXES.values() if (b.get("text") or "").split(" ")[0] == "gen~" and "patcher" in b]
gen_ids = {g["id"] for g in GENS}
reached = {}
for b in BOXES.values():
    if not (b["maxclass"].startswith("live.") and b.get("parameter_enable") == 1):
        continue
    if b["maxclass"] == "live.meter" or _vo(b).get("parameter_invisible") == 2:
        continue                       # a display the device drives, not a control
    ln =b.get("saved_attribute_attributes", {}).get("valueof", {}).get("parameter_longname", b["id"])
    names = []
    for l in LINES:
        if l["source"][0] != b["id"]:
            continue
        pre = BOXES.get(l["destination"][0], {})
        t = (pre.get("text") or "").split()
        if len(t) == 2 and t[0] == "prepend" and any(
                m["source"][0] == pre["id"] and m["destination"][0] in gen_ids and m["destination"][1] == 0
                for m in LINES):
            names.append(t[1])
    if not names:
        err("%s: dial reaches no gen~ Param (no cord dial -> prepend -> gen~ left inlet): a dead control" % ln)
    for n in names:
        reached.setdefault(n, []).append(ln)
for g in GENS:
    code = next(x["box"]["code"] for x in g["patcher"]["boxes"] if x["box"]["maxclass"] == "codebox")
    body = re.sub(r"//[^\n]*", "", code)
    for m in re.finditer(r"^\s*Param\s+(\w+)\s*\([^)]*\)\s*;?", body, re.M):
        n = m.group(1)
        if n not in reached:
            err("gen~ Param '%s' has no dial: nothing can move it" % n)
        elif len(reached[n]) > 1:
            err("gen~ Param '%s' is set by %d dials (%s): they fight" % (n, len(reached[n]), ", ".join(reached[n])))
        if not re.search(r"\b%s\b" % re.escape(n), body[:m.start()] + body[m.end():]):
            err("gen~ Param '%s' is declared but never used in the code: its dial is dead" % n)

# 8. Max patch traps (every patcher except gen~ ones; each passed real devices' other checks)
def _walk(p):
    yield p
    for x in p["boxes"]:
        sp = x["box"].get("patcher")
        if sp and sp.get("classnamespace") != "dsp.gen":
            yield from _walk(sp)


DEV_DIR = os.path.dirname(os.path.abspath(path))
SIGNAL_TAPS = {"snapshot~", "peakamp~", "average~", "avg~", "meter~", "number~", "levelmeter~"}
LOAD_SOURCES = {"loadbang", "loadmess", "live.thisdevice", "metro", "qmetro"}
for pp in _walk(P):
    bx = {x["box"]["id"]: x["box"] for x in pp["boxes"]}
    ln_ = [x["patchline"] for x in pp["lines"]]
    tok = lambda b: (b.get("text") or "").split()
    has_latency = any(re.search(r"\blatency\b", b.get("text") or "") for b in bx.values())
    for b in bx.values():
        t = tok(b)
        name = b.get("varname") or b.get("text") or b["maxclass"]
        if "#0" in (b.get("text") or ""):
            err("'%s': #0 does not substitute in a device's patcher (send/receive silently dead); use the --- prefix" % b["text"])
        if t[:1] == ["dspstate~"] and has_latency:
            err("dspstate~ with a latency report: Live ignores every 'latency N' while dspstate~ is in the "
                "device; take the sample rate from gen~ (out N = samplerate -> snapshot~)")
        if t == ["change"]:
            err("bare 'change' runs in integer mode (127.5 comes out 127): write 'change 0.' for floats, 'change 0' for ints")
        if b["maxclass"] == "live.text" and b.get("parameter_enable") == 1:
            err("%s: a live.text parameter shows val1/val2 in Live's automation and API; use live.tab for named states" % name)
        if b["maxclass"].startswith("live.") and b.get("parameter_enable") == 1 and _vo(b).get("parameter_invisible") != 2:
            fed_by_dsp = any(tok(bx.get(l["source"][0], {}))[:1] and tok(bx[l["source"][0]])[0] in SIGNAL_TAPS
                             for l in ln_ if l["destination"][0] == b["id"])
            if b["maxclass"] == "live.meter" or fed_by_dsp:
                err("%s: a readout the device drives must be hidden (parameter_invisible 2); stored, Live writes "
                    "it many times a second" % name)
            # walk upstream: a stored parameter written by a load-time chain races Live's set restore
            seen, todo = set(), [b["id"]]
            while todo:
                cur = todo.pop()
                for l in ln_:
                    s = l["source"][0]
                    if l["destination"][0] == cur and s not in seen:
                        seen.add(s); todo.append(s)
            src = {(bx[s].get("text") or bx[s]["maxclass"]).split()[0] for s in seen if s in bx}
            if src & LOAD_SOURCES:
                err("%s: stored parameter written at load (from %s): Live may restore the set after it and save "
                    "the wrong value; write stored parameters only from a user action" % (name, ", ".join(sorted(src & LOAD_SOURCES))))
    for l in ln_:
        s, d = bx.get(l["source"][0], {}), bx.get(l["destination"][0], {})
        if s.get("maxclass") == "live.thisdevice" or tok(s)[:1] == ["live.thisdevice"]:
            # measured 2026-12-06 (Live 12.4.16): live.thisdevice chains fired in generated devices, as did
            # loadbang; one hand-edited device (2026-11-29) logged 'patchcord source not found'
            if "thisdevice" not in " ".join(warns):
                warns.append("cord from live.thisdevice: fires in a generated device (measured, Live 12.4), but one edited "
                             "patch dropped such cords; load it in Live once and check the Max window for 'patchcord source not found'")
        if s.get("maxclass") == "message" and "," in (s.get("text") or "") and tok(d)[:1] in (["line~"], ["curve~"]):
            err("message '%s' -> %s: commas send separate messages in one tick and the last replaces the rest; "
                "send one list" % (s["text"], tok(d)[0]))

# 9. js files: present beside the device, and ES5 only (Max's js/jsui engine; v8 objects are exempt)
ES6 = [(r"=>", "arrow function"), (r"\blet\s", "let"), (r"\bconst\s", "const"), (r"\bclass\s+\w", "class"),
       (r"`", "template string"), (r"\.\.\.", "spread"),
       (r"Math\.(log10|log2|sinh|cosh|tanh|asinh|acosh|atanh|trunc|sign|cbrt|hypot|expm1|log1p)\b", "ES6 Math"),
       (r"\b(Float32Array|Float64Array|Int32Array|Uint8Array|Promise|Symbol)\b|\bnew\s+(Map|Set)\b", "ES6 type"),
       (r"\.(includes|startsWith|endsWith|padStart|padEnd|findIndex)\(", "ES6 method")]
for pp in _walk(P):
    for x in pp["boxes"]:
        b = x["box"]
        t = (b.get("text") or "").split()
        if b["maxclass"] == "jsui":
            fn = b.get("filename")
        elif t[:1] == ["js"] and len(t) > 1:
            fn = t[1]
        else:
            continue
        if not fn:
            continue
        fn = fn if os.path.splitext(fn)[1] else fn + ".js"
        fp = os.path.join(DEV_DIR, fn)
        if not os.path.exists(fp):
            err("%s not found beside the device: Max takes whatever copy its search path finds, or none" % fn)
            continue
        src = open(fp, encoding="utf-8", errors="replace").read()
        src = re.sub(r"/\*.*?\*/|//[^\n]*", "", src, flags=re.S)
        src = re.sub(r"\"(\\.|[^\"\\\n])*\"|'(\\.|[^'\\\n])*'", '""', src)
        for rx, what in ES6:
            m = re.search(rx, src)
            if m:
                err("%s: %s (%r) is not ES5: Max's js engine fails at run time, not at load" % (fn, what, m.group(0)))

# 10. gen~ code traps that compile to silence (or compile only sometimes); none raises an error in Live
KEYWORDS = {"if", "else", "for", "while", "return", "break", "continue"}
CONSTS = {"samplerate", "vectorsize", "pi", "twopi", "halfpi", "e", "invpi", "ln2", "ln10", "sqrt2", "sqrt1_2",
          "degtorad", "radtodeg"}
# a statement-start assignment (not "min=0" inside a Param declaration or a call)
ASSIGN = r"(?:^|[;{}])\s*([A-Za-z_]\w*)\s*[-+*/]?=(?!=)"


def _match(s, i, o, c):
    depth = 0
    for j in range(i, len(s)):
        depth += (s[j] == o) - (s[j] == c)
        if depth == 0:
            return j
    return len(s) - 1


for g in GENS:
    code = next(x["box"]["code"] for x in g["patcher"]["boxes"] if x["box"]["maxclass"] == "codebox")
    body = re.sub(r"//[^\n]*", "", code)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    for m in re.finditer(r"(?<![\w.])\d+(\.\d*)?[eE][-+]?\d+", body):
        err("gen~ scientific notation %r: the codebox fails to parse (silent device); write it out with a decimal point" % m.group(0))
    for m in re.finditer(r"(?<![\w.])\d+(\.\d*)?(?![\w.])", body):
        if float(m.group(0)) > 2147483647:
            err("gen~ literal %s is above int32: comparisons with it silently go wrong; use a smaller value with a decimal point" % m.group(0))
    params = set(re.findall(r"^\s*Param\s+(\w+)", body, re.M))
    hist = set(re.findall(r"^\s*(?:History|Data|Buffer|Delay)\s+(\w+)", body, re.M))
    # top level scan: function definitions first; control-rate ?: ; statement order
    depth, par, cur, seen_stmt, ctrl = 0, 0, "", False, set(params) | CONSTS
    for ch in body:
        par += (ch == "(") - (ch == ")")
        if ch == "{":
            if depth == 0:
                h = re.match(r"\s*([A-Za-z_]\w*)\s*\([^)]*\)\s*$", cur)
                if h and h.group(1) not in KEYWORDS:
                    if seen_stmt:
                        err("gen~ function '%s' defined after other statements: function definitions must precede "
                            "all statements (Param and History included) or the codebox fails to compile" % h.group(1))
                else:
                    seen_stmt = True
                cur = ""
            depth += 1
        elif ch == "}":
            depth -= 1
            cur = ""
        elif ch == ";" and depth == 0 and par == 0:
            st, cur, seen_stmt = cur.strip(), "", True
            a = re.match(r"([A-Za-z_]\w*)\s*=(?!=)(.*)$", st, re.S)
            if not a or a.group(1) in hist:
                continue
            ids = set(re.findall(r"\b([A-Za-z_]\w*)\b(?!\s*\()", a.group(2)))
            if ids <= ctrl:
                ctrl.add(a.group(1))
                if "?" in a.group(2):
                    err("gen~ top-level '%s': a ?: on Params only compiles intermittently ('undeclared identifier "
                        "cond_N/iffalse_N'); write it as an if block or arithmetic" % st)
            else:
                ctrl.discard(a.group(1))
        elif depth == 0:
            cur += ch
    # a value first assigned inside a for loop and read after it fails the compile ('failed to compile genpatcher')
    for m in re.finditer(r"\bfor\s*\(", body):
        hdr_end = _match(body, m.end() - 1, "(", ")")
        ob = body.index("{", hdr_end)
        cb = _match(body, ob, "{", "}")
        before = set(re.findall(ASSIGN, body[:m.start()], re.M)) | params | hist
        for n in set(re.findall(ASSIGN, body[ob:cb], re.M)) - before:
            if re.search(r"\b%s\b" % re.escape(n), body[cb + 1:]):
                err("gen~ '%s' is first assigned inside a for loop and read after it: the codebox fails to compile; "
                    "assign it once before the loop" % n)
    # many reassignments of one local: 'redefinition of v_N' on the first compile of a Max session
    # counted outside function bodies: a function's locals are its own
    main, k = body, 0
    for h in list(re.finditer(r"^\s*([A-Za-z_]\w*)\s*\([^)]*\)\s*\{", body, re.M))[::-1]:
        if h.group(1) not in KEYWORDS:
            main = main[:h.start()] + main[_match(main, h.end() - 1, "{", "}") + 1:]
    counts = {}
    for n in re.findall(ASSIGN, main, re.M):
        if n not in hist and n not in params:
            counts[n] = counts.get(n, 0) + 1
    for n, k in counts.items():
        if k >= 20:   # a warning: working devices carry longer chains, so the trigger is not known
            warns.append("gen~ local '%s' is assigned %d times: a 60-assignment chain failed the first compile of "
                         "every Max session ('redefinition of v_N'); prove it with maxcheck.py --runs 3 (cold starts) "
                         "or give each stage its own name" % (n, k))

if warns:
    print("\n".join("WARN " + w for w in warns))
print("\n".join("FAIL " + f for f in fails) or "AUDIT OK: %d params, %d cords, %d presentation boxes"
      % (len(longnames), len(LINES), len(pres)))
sys.exit(1 if fails else 0)
