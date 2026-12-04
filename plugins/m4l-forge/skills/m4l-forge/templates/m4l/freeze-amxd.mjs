// freeze-amxd.mjs - freeze a Max for Live device without opening Max.
//
//   node freeze-amxd.mjs <Device.maxpat|Device.amxd> <out/Device.amxd> [aaaa|iiii|mmmm]
//
// An unfrozen .amxd is "ampf" + kind + "meta" 0 + "ptch" <patcher JSON>. A frozen one keeps the
// same header with meta 7, and its ptch is an "mx@c" archive: a 16-byte big-endian header, every
// embedded file back to back (the patcher first, null-terminated, flag 0x11), then a "dlst"
// directory of "dire" entries. Layout taken from Ableton's own frozen devices; make_device.py
// writes the same container.
//
// Dependencies are read out of the patcher itself: gen~ codeboxes (.gendsp), js and jsui files,
// poly~ / bpatcher sub-patchers (.maxpat, walked recursively for their own dependencies).
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { basename, dirname, join } from "node:path";

const [src, dst] = process.argv.slice(2);
if (!src || !dst) { console.error("usage: node freeze-amxd.mjs <in.amxd|in.maxpat> <out.amxd> [aaaa|iiii|mmmm]"); process.exit(2); }
const dir = dirname(src);
mkdirSync(dirname(dst), { recursive: true });
const buf = readFileSync(src);

// ---- split the container -----------------------------------------------------------------------
// A .amxd carries its own header. A bare .maxpat does not, so the device kind must be given:
// aaaa = audio effect, iiii = instrument, mmmm = MIDI effect.
let kind, ptch;
if (src.toLowerCase().endsWith(".maxpat")) {
  kind = process.argv[4];
  if (!/^(aaaa|iiii|mmmm)$/.test(kind ?? "")) { console.error("a .maxpat source needs a kind: aaaa, iiii or mmmm"); process.exit(2); }
  ptch = buf;
} else {
  if (buf.slice(0, 4).toString("ascii") !== "ampf") { console.error("not an .amxd (no ampf tag)"); process.exit(1); }
  const kindLen = buf.readUInt32LE(4);
  kind = buf.slice(8, 8 + kindLen).toString("ascii");
  let o = 8 + kindLen;
  while (o < buf.length) {
    const tag = buf.slice(o, o + 4).toString("ascii"), len = buf.readUInt32LE(o + 4);
    if (tag === "ptch") { ptch = buf.slice(o + 8, o + 8 + len); break; }
    o += 8 + len;
  }
  if (!ptch) { console.error("no ptch chunk"); process.exit(1); }
  if (ptch.slice(0, 4).toString("ascii") === "mx@c") { console.log(`${basename(src)}: already frozen, copied as is`); writeFileSync(dst, buf); process.exit(0); }
}

// ---- collect dependencies ----------------------------------------------------------------------
const json = ptch.toString("utf8").replace(/\0+$/, "");
const deps = [];                                  // [filename, typeTag]
const seen = new Set();
function add(file, type) {
  if (!file || seen.has(file)) return;
  if (!existsSync(join(dir, file))) { console.error(`  missing dependency: ${file}`); process.exit(1); }
  seen.add(file); deps.push([file, type]);
}
function walk(text) {
  const p = JSON.parse(text);
  (function boxes(node) {
    for (const entry of node.boxes ?? []) {
      const b = entry.box ?? entry;
      const t = (b.text ?? "").trim();
      if (b.maxclass === "gen~" || /^gen~ /.test(t)) {
        const nm = t.split(/\s+/)[1];
        // gen~ takes either a bare name (name.gendsp beside the patch) or an explicit
        // .gendsp / .genexpr file. A .genexpr is plain text, a .gendsp is a patcher.
        if (nm && !nm.startsWith("@")) {
          if (/\.genexpr$/.test(nm)) add(nm, "TEXT");
          else if (/\.gendsp$/.test(nm)) add(nm, "gDSP");
          else add(nm + ".gendsp", "gDSP");
        }
      }
      if (b.maxclass === "js" || b.maxclass === "jsui" || /^js(ui)? /.test(t)) {
        // a js box names its file in the box text; a jsui carries it in `filename`
        const nm = t.split(/\s+/).find((w) => /\.js$/.test(w)) ?? b.filename;
        if (nm) add(nm, "TEXT");
      }
      if (b.filename && /\.js$/.test(b.filename)) add(b.filename, "TEXT");
      if (/^poly~ /.test(t)) {
        const nm = t.split(/\s+/).find((w) => /\.maxpat$/.test(w)) ?? t.split(/\s+/)[1] + ".maxpat";
        if (nm) { add(nm, "JSON"); walk(readFileSync(join(dir, nm), "utf8")); }
      }
      if (b.maxclass === "bpatcher" && b.name) { add(b.name, "JSON"); walk(readFileSync(join(dir, b.name), "utf8")); }
      if (b.patcher) boxes(b.patcher);
    }
  })(p.patcher ?? p);
}
walk(json);

// ---- write the mx@c archive --------------------------------------------------------------------
const tag = (s) => Buffer.from(s, "ascii");
const u32le = (v) => { const b = Buffer.alloc(4); b.writeUInt32LE(v); return b; };
const u32be = (v) => { const b = Buffer.alloc(4); b.writeUInt32BE(v); return b; };
const field = (t, data) => Buffer.concat([tag(t), u32be(8 + data.length), data]);
const MDAT = 3810000000;   // fixed timestamp (seconds since 1904) so builds are byte-identical

// the embedded patcher is named after the device file, as Max's own Freeze does
const inner = src.toLowerCase().endsWith(".maxpat") ? basename(dst) : basename(src);
const EMBED = [[inner, "JSON", Buffer.concat([Buffer.from(json, "utf8"), Buffer.from("\n\0")]), 0x11]];
for (const [file, type] of deps) EMBED.push([file, type, readFileSync(join(dir, file)), 0]);

let off = 16;
const dires = [];
for (const [name, type, data, flag] of EMBED) {
  const nm = Buffer.alloc(Math.ceil((name.length + 1) / 4) * 4); nm.write(name, "ascii");
  const body = Buffer.concat([field("type", tag(type)), field("fnam", nm), field("sz32", u32be(data.length)),
    field("of32", u32be(off)), field("vers", u32be(0)), field("flag", u32be(flag)), field("mdat", u32be(MDAT))]);
  dires.push(Buffer.concat([tag("dire"), u32be(8 + body.length), body]));
  off += data.length;
}
const dl = Buffer.concat(dires);
const arch = Buffer.concat([tag("mx@c"), u32be(16), u32be(0), u32be(off), ...EMBED.map((e) => e[2]), tag("dlst"), u32be(8 + dl.length), dl]);
writeFileSync(dst, Buffer.concat([tag("ampf"), u32le(4), tag(kind), tag("meta"), u32le(4), u32le(7), tag("ptch"), u32le(arch.length), arch]));
console.log(`${basename(dst)}: ${kind}, frozen, ${EMBED.length} files (${deps.map((d) => d[0]).join(", ") || "patcher only"}), ${arch.length} bytes`);
