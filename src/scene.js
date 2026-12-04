// The 3D stage. On the home page a sealed block is cut like an engineering section view and shows
// eight mechanisms inside it. A tool page shows one of them, running. Each mechanism is drawn from
// the tool's captured result.
import {
  AmbientLight, BoxGeometry, BufferGeometry, CanvasTexture, CapsuleGeometry, Color, CylinderGeometry,
  DirectionalLight, DoubleSide, EdgesGeometry, Float32BufferAttribute, GridHelper, Group, HemisphereLight,
  InstancedMesh, Line, LineBasicMaterial, LineLoop, LineSegments, MathUtils, Matrix4, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, OctahedronGeometry, PerspectiveCamera, PlaneGeometry, Plane, PointLight, Quaternion, Raycaster, RepeatWrapping,
  Scene, Shape, ShapeGeometry, SphereGeometry, Path, Sprite, SpriteMaterial, SRGBColorSpace, TorusGeometry,
  Vector2, Vector3, WebGLRenderer,
} from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

const C = {
  bg: 0x0c0f11, surface: 0x14181b, raised: 0x1c2227, metal: 0x39434a, line: 0x6b787f, ink: 0xece8df,
  signal: 0xe8a33d, trace: 0x6cc4b8, ok: 0x6cb8ee, bad: 0xff8a5c,
};
const css = (hex) => "#" + hex.toString(16).padStart(6, "0");
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const smooth = (v) => { const t = clamp(v); return t * t * (3 - 2 * t); };
const span = (t, a, b) => smooth((t - a) / (b - a));
const mix = MathUtils.lerp;

/* ------------------------------------------------------------------ helpers */
const matte = (color, extra = {}) => new MeshStandardMaterial({ color, roughness: 0.62, metalness: 0.25, ...extra });
const glow = (color, k = 0.55, extra = {}) =>
  new MeshStandardMaterial({ color, emissive: color, emissiveIntensity: k, roughness: 0.5, metalness: 0.1, ...extra });
const stroke = (color, opacity = 1) => new LineBasicMaterial({ color, transparent: opacity < 1, opacity });
const paint = (mesh, color, k) => { mesh.material.color.setHex(color); mesh.material.emissive.setHex(color); mesh.material.emissiveIntensity = k; };

function mesh(parent, geometry, material, x = 0, y = 0, z = 0) {
  const m = new Mesh(geometry, material);
  m.position.set(x, y, z);
  parent.add(m);
  return m;
}
function edged(parent, geometry, material, edgeColor, x, y, z) {
  const m = mesh(parent, geometry, material, x, y, z);
  const e = new LineSegments(new EdgesGeometry(geometry, 25), stroke(edgeColor, 0.75));
  m.add(e);
  e.userData.outline = true;
  m.userData.edge = e;
  return m;
}
function segment(parent, a, b, color, opacity = 1) {
  const g = new BufferGeometry().setFromPoints([a, b]);
  const l = new Line(g, stroke(color, opacity));
  l.material.transparent = true;
  parent.add(l);
  return l;
}
const V = (x, y, z = 0) => new Vector3(x, y, z);

/* Text drawn to a texture. Labels are hidden while a mechanism is miniature. */
function label(parent, text, { color = C.ink, size = 0.2, x = 0, y = 0, z = 0, align = "center", plate = true } = {}) {
  const px = 44, pad = 14;
  const canvas = document.createElement("canvas");
  const g = canvas.getContext("2d");
  const font = `600 ${px}px "JetBrains Mono", monospace`;
  g.font = font;
  canvas.width = Math.ceil(g.measureText(text).width) + pad * 2;
  canvas.height = px + pad * 2;
  g.font = font;
  if (plate) { g.fillStyle = "rgba(12,15,17,.82)"; g.fillRect(0, 0, canvas.width, canvas.height); }
  g.fillStyle = css(color);
  g.textBaseline = "middle";
  g.fillText(text, pad, canvas.height / 2 + 2);
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  const s = new Sprite(new SpriteMaterial({ map, transparent: true, depthTest: false, toneMapped: false }));
  const h = size * (canvas.height / px);
  s.scale.set(h * canvas.width / canvas.height, h, 1);
  s.center.set(align === "left" ? 0 : align === "right" ? 1 : 0.5, 0.5);
  s.position.set(x, y, z);
  s.renderOrder = 10;
  s.userData.label = true;
  parent.add(s);
  return s;
}

/* --------------------------------------------------------------- mechanisms */
// Each returns { group, still, update(seconds) }. `still` is the moment shown when motion is paused.
const builders = {
  "mcp-lantern"(d) {
    const group = new Group();
    const hubs = {
      untrusted_input: { at: V(0, 0.82), name: "untrusted input" },
      private_data: { at: V(-0.95, -0.55), name: "private data" },
      egress: { at: V(0.95, -0.55), name: "egress" },
    };
    const places = { github: V(0, -1.3), web: V(1.8, 0.55), files: V(-1.55, 0.55), notes: V(-1.2, 1.45), timeserver: V(1.35, 1.45), "remote-tools": V(1.5, -1.05) };
    for (const [key, h] of Object.entries(hubs)) {
      h.mesh = edged(group, new OctahedronGeometry(0.24), glow(C.signal, 0.35), C.ink, h.at.x, h.at.y, 0);
      label(group, h.name, { size: 0.15, color: C.signal, x: h.at.x, y: h.at.y + (key === "untrusted_input" ? 0.42 : -0.4) });
    }
    const pairs = [["untrusted_input", "private_data"], ["private_data", "egress"], ["egress", "untrusted_input"]];
    const sides = pairs.map(([a, b]) => ({ a, b, line: segment(group, hubs[a].at, hubs[b].at, C.signal) }));
    const shape = new Shape();
    shape.moveTo(0, 0.82); shape.lineTo(-0.95, -0.55); shape.lineTo(0.95, -0.55);
    const face = mesh(group, new ShapeGeometry(shape), new MeshBasicMaterial({ color: C.signal, transparent: true, opacity: 0.16, side: DoubleSide, depthWrite: false }), 0, 0, -0.05);
    const servers = d.servers.map((s) => {
      const at = places[s.id] || V(0, 1.5);
      const g = new Group();
      g.position.copy(at);
      group.add(g);
      const box = edged(g, new BoxGeometry(0.34, 0.34, 0.34), matte(s.caps.length ? C.metal : C.raised), s.caps.length ? C.trace : C.line);
      label(g, s.id, { size: 0.14, color: s.caps.length ? C.ink : C.line, y: -0.36 });
      const links = s.caps.filter((c) => hubs[c]).map((c) => segment(group, at, hubs[c].at, C.trace, 0.6));
      return { id: s.id, g, box, links, at, caps: s.caps };
    });
    const note = label(group, "lethal trifecta: HIGH", { size: 0.16, color: C.bad, y: -0.02, z: 0.3 });
    const fixed = label(group, "remove " + d.remove.join(" + "), { size: 0.16, color: C.trace, y: -0.02, z: 0.3 });
    return {
      group, still: 1.5,
      update(t) {
        const p = t % 8;
        const out = span(p, 3.2, 4.2) * (1 - span(p, 7, 7.8));
        const gone = out > 0.5;
        for (const s of servers) {
          const removed = d.remove.includes(s.id);
          const k = removed ? out : 0;
          s.g.position.copy(s.at).multiplyScalar(1 + k * 0.22);
          s.box.rotation.y = t * 0.4;
          for (const l of s.links) l.material.opacity = removed ? 0.6 * (1 - k) : 0.6;
        }
        const live = (c) => servers.some((s) => s.caps.includes(c) && !(gone && d.remove.includes(s.id)));
        for (const e of sides) {
          const on = live(e.a) && live(e.b);
          e.line.material.color.setHex(on ? C.signal : C.line);
          e.line.material.opacity = on ? 1 : 0.25;
        }
        for (const [c, h] of Object.entries(hubs)) paint(h.mesh, live(c) ? C.signal : C.line, live(c) ? 0.45 : 0.08);
        face.visible = !gone;
        note.visible = !gone;
        fixed.visible = gone;
      },
    };
  },

  ramnesia(d) {
    const group = new Group();
    const cols = 20, rows = 12, step = 0.128, left = -2.08, top = 0.76;
    const grid = new InstancedMesh(new BoxGeometry(0.098, 0.098, 0.07), new MeshStandardMaterial({ roughness: 0.6, metalness: 0.15 }), cols * rows);
    const cell = (i) => V(left + (i % cols) * step, top - Math.floor(i / cols) * step, 0);
    const hits = d.turns.map((turn) => Math.min(cols * rows - 1, Math.floor(turn.offset / d.size * cols * rows)));
    const found = [...new Set(hits)];
    const m = new Matrix4(), q = new Quaternion(), base = new Color(0x4d5c66), lit = new Color(C.signal), scan = new Color(C.trace), tmp = new Color();
    for (let i = 0; i < cols * rows; i++) { m.setPosition(cell(i)); grid.setMatrixAt(i, m); grid.setColorAt(i, base); }
    group.add(grid);
    // Cells where something was found stand out from the grid and carry a frame.
    const frameShape = new EdgesGeometry(new BoxGeometry(0.2, 0.2, 0.07));
    const frames = found.map((i) => {
      const f = new LineSegments(frameShape, stroke(C.ink, 0.9));
      f.position.copy(cell(i)).setZ(0.08);
      group.add(f);
      return { f, row: Math.floor(i / cols) };
    });
    const middle = left + (cols - 1) * step / 2;
    label(group, `${d.size.toLocaleString("en-US")} byte dump`, { size: 0.15, color: C.ink, x: middle, y: 1.12 });
    const colour = { system: C.line, user: C.ok, assistant: C.trace, tool: C.signal };
    const name = (turn) => turn.kind === "tool" ? "tool result" : turn.kind === "prompt" ? turn.role : turn.kind.replace("-", " ");
    const width = 1.4, column = 1.46;
    const slabs = d.turns.map((turn, i) => {
      const g = new Group();
      group.add(g);
      const tone = colour[turn.role] || C.line;
      edged(g, new BoxGeometry(width, 0.23, 0.1), glow(tone, 0.22), C.ink);
      label(g, `#${i} ${name(turn)}`, { size: 0.13, z: 0.12 });
      const from = cell(hits[i]), to = V(column, 1.18 - i * 0.295, 0.1);
      // A thread from the cell to its turn, so the offset stays visible after the turn has moved.
      const thread = segment(group, V(from.x, from.y, 0.1), V(to.x - width / 2, to.y, 0.1), tone, 0.55);
      return { g, from, to, thread };
    });
    label(group, `${d.turns.length} turns, by offset`, { size: 0.15, color: C.signal, x: middle, y: -1.06 });
    const big = V(1.55, 1.55, 1.8), one = V(1, 1, 1);
    return {
      group, still: 7,
      update(t) {
        const p = t % 10;
        const row = span(p, 0, 2.6) * (rows + 1);
        for (let i = 0; i < cols * rows; i++) {
          const r = Math.floor(i / cols);
          const on = r < row && found.includes(i);
          tmp.copy(on ? lit : base);
          if (p < 2.6 && Math.abs(r - row) < 0.8) tmp.lerp(scan, 0.7);
          grid.setColorAt(i, tmp);
          m.compose(cell(i).setZ(on ? 0.05 : 0), q, on ? big : one);
          grid.setMatrixAt(i, m);
        }
        grid.instanceColor.needsUpdate = grid.instanceMatrix.needsUpdate = true;
        for (const x of frames) x.f.visible = x.row < row;
        slabs.forEach((s, i) => {
          const k = span(p, 2.6 + i * 0.3, 3.6 + i * 0.3);
          s.g.visible = k > 0.001;
          s.g.position.lerpVectors(s.from, s.to, k);
          s.g.position.z += Math.sin(k * Math.PI) * 0.7;
          s.g.scale.setScalar(mix(0.06, 1, k));
          s.thread.visible = k > 0.9;
          s.thread.material.opacity = 0.55 * span(k, 0.9, 1);
        });
      },
    };
  },

  ruleglass(d) {
    const group = new Group();
    const shift = new Group();
    shift.position.x = 0.66;
    group.scale.setScalar(0.88);
    group.add(shift);
    const rules = d.rules.filter((r) => r.chain === "INPUT");
    const short = (r) => {
      const x = r.text;
      const port = (x.match(/--dports? ([\d,]+)/) || [])[1];
      if (x.includes("-i lo")) return "loopback";
      if (x.includes("--ctstate")) return "established";
      if (r.target === "ADMIN") return "jump ADMIN";
      const src = (x.match(/-s (\S+)/) || [])[1];
      return `tcp ${port}${src ? " from " + src : ""}${x.includes("--limit") ? " limit" : ""}`;
    };
    const gap = 0.31, top = 1.35;
    const plates = rules.map((r, i) => {
      const y = top - i * gap;
      const p = edged(shift, new BoxGeometry(1.5, 0.07, 0.8), glow(C.metal, 0.05), C.line, -0.35, y, 0);
      label(shift, `${r.line}  ${short(r)}`, { size: 0.105, x: -1.2, y, align: "right", z: 0.4 });
      return { p, y, hit: r.line === d.uncertainLine };
    });
    const policyY = top - rules.length * gap - 0.14;
    const policy = edged(shift, new BoxGeometry(1.5, 0.14, 0.8), glow(C.bad, 0.12), C.bad, -0.35, policyY, 0);
    label(shift, "policy: DROP", { size: 0.105, color: C.bad, x: -1.2, y: policyY, align: "right", z: 0.4 });
    const ball = (c) => mesh(shift, new SphereGeometry(0.13, 20, 14), glow(c, 0.8), -0.35, 1.8, 0.2);
    const packet = ball(C.ink), yes = ball(C.ok), no = ball(C.bad);
    const start = label(shift, "tcp 8080, NEW", { size: 0.13, x: -0.35, y: 1.68 });
    const stop = plates.find((q) => q.hit);
    const verdict = label(shift, "UNCERTAIN", { size: 0.18, color: C.signal, x: 1.25, y: stop.y + 0.42, z: 0.4 });
    const a = label(shift, "ACCEPT?", { size: 0.13, color: C.ok, x: 1.35, y: stop.y, z: 0.4 });
    const b = label(shift, "DROP?", { size: 0.13, color: C.bad, x: 0.9, y: policyY, z: 0.4 });
    return {
      group, still: 5,
      update(t) {
        const p = t % 8;
        const fall = span(p, 0.4, 3.2);
        const y = mix(1.75, stop.y + 0.12, fall);
        const split = span(p, 3.4, 4.6);
        packet.position.set(-0.35, y, 0.2);
        packet.visible = split < 0.02;
        start.visible = p < 0.5;
        for (const q of plates) {
          const passing = !q.hit && Math.abs(y - q.y) < 0.14 && fall < 1;
          const waiting = q.hit && fall > 0.97;
          paint(q.p, waiting ? C.signal : passing ? C.trace : C.metal, waiting ? 0.5 : passing ? 0.4 : 0.05);
        }
        yes.visible = no.visible = split >= 0.02;
        yes.position.set(mix(-0.35, 0.72, split), stop.y + 0.12 * (1 - split), 0.4);
        no.position.set(mix(-0.35, 0.55, split), mix(stop.y + 0.12, policyY + 0.14, split), 0.4);
        verdict.visible = a.visible = b.visible = split > 0.6;
        policy.material.emissiveIntensity = split > 0.8 ? 0.45 : 0.12;
      },
    };
  },

  scopekeeper(d) {
    const group = new Group();
    const ring = mesh(group, new TorusGeometry(1.02, 0.035, 10, 72), glow(C.trace, 0.5), -0.55, 0.38, 0);
    mesh(ring, new ShapeGeometry(new Shape().absarc(0, 0, 1.0, 0, Math.PI * 2)),
      new MeshBasicMaterial({ color: C.trace, transparent: true, opacity: 0.07, side: DoubleSide, depthWrite: false }));
    label(group, "written scope", { size: 0.13, color: C.trace, x: -0.55, y: 1.62 });
    const inside = [V(-0.55, 0.7), V(-0.55, 0.05)], outside = [V(1.15, 1.15), V(1.15, 0.45), V(1.15, -0.25)];
    let i = 0, o = 0;
    const targets = d.results.map((r, n) => {
      const ok = r.state === "IN";
      const to = ok ? inside[i++] : outside[o++];
      const g = new Group();
      group.add(g);
      edged(g, new BoxGeometry(0.2, 0.2, 0.2), glow(ok ? C.ok : C.bad, 0.4), C.ink);
      label(g, r.target, { size: 0.105, color: ok ? C.ok : C.bad, y: -0.25 });
      return { g, to, from: V(-3, 1.4 - n * 0.4, 0.4), ok };
    });
    const links = [];
    for (let n = 0; n < d.entries; n++) {
      const link = mesh(group, new TorusGeometry(0.23, 0.05, 10, 36), glow(C.line, 0.15), -1.05 + n * 0.37, -1.15, 0);
      link.rotation.y = n % 2 ? 1.15 : 0;
      links.push(link);
    }
    const good = label(group, "log chain intact", { size: 0.13, color: C.ok, x: -0.5, y: -1.62 });
    const bad = label(group, "entry 2 edited: chain fails", { size: 0.13, color: C.bad, x: -0.5, y: -1.62 });
    return {
      group, still: 6,
      update(t) {
        const p = t % 9;
        targets.forEach((q, n) => {
          const k = span(p, n * 0.35, n * 0.35 + 1.4);
          q.g.position.lerpVectors(q.from, q.to, k);
          q.g.rotation.y = t * 0.5 + n;
        });
        const broke = span(p, 4.2, 4.8) * (1 - span(p, 8.2, 8.8));
        links.forEach((l, n) => {
          const hit = n === 1 && broke > 0.3;
          paint(l, hit ? C.bad : C.line, hit ? 0.6 : 0.15);
          l.position.y = -1.15 - (n === 1 ? broke * 0.16 : 0);
          l.position.x = -1.05 + n * 0.37 + (n > 1 ? broke * 0.14 : 0);
        });
        good.visible = broke <= 0.3;
        bad.visible = broke > 0.3;
      },
    };
  },

  cryptoscan(d) {
    const group = new Group();
    const tone = { BROKEN: C.bad, WEAK: C.signal, OK: C.trace };
    const short = (n) => n.startsWith("Non-crypto") ? "weak RNG" : n.startsWith("SHA-2") ? "SHA-2/3" : n.startsWith("Elliptic") ? "elliptic" : n;
    const rank = { BROKEN: 1.9, WEAK: 1.35, OK: 0.8 };
    const columns = d.algorithms.map((a, i) => {
      const x = -1.7 + i * 0.85, h = rank[a.status] || 0.8;
      const g = new Group();
      g.position.set(x, -0.95, 0);
      group.add(g);
      const body = edged(g, new CylinderGeometry(0.25, 0.3, 1, 6), glow(tone[a.status], 0.2, { transparent: true, opacity: 0.92 }), tone[a.status]);
      label(g, short(a.name), { size: 0.115, y: -0.27 - (i % 2) * 0.24 });
      const tag = label(g, a.status, { size: 0.11, color: tone[a.status], y: h + 0.22 });
      let ring = null;
      if (a.quantum === "vulnerable") {
        ring = mesh(g, new TorusGeometry(0.42, 0.014, 8, 48), glow(C.ink, 0.5), 0, h * 0.6, 0);
        ring.rotation.x = Math.PI / 2.3;
      }
      return { body, ring, h, tag };
    });
    label(group, "ring = quantum-vulnerable", { size: 0.12, color: C.ink, y: 1.5 });
    return {
      group, still: 4,
      update(t) {
        columns.forEach((c, i) => {
          const k = span(t, i * 0.25, i * 0.25 + 1.1);
          c.body.scale.y = Math.max(0.02, c.h * k);
          c.body.position.y = c.h * k / 2;
          c.body.rotation.y = t * 0.15;
          c.tag.visible = k > 0.9;
          if (c.ring) { c.ring.visible = k > 0.9; c.ring.rotation.z = t * 0.7 + i; }
        });
      },
    };
  },

  lockdiff(d) {
    const group = new Group();
    const names = [...new Set([...Object.keys(d.old), ...Object.keys(d.new)])];
    const rules = (n) => d.findings.filter((f) => f.package === n).map((f) => f.rule);
    label(group, "old lockfile", { size: 0.13, color: C.line, x: -1.2, y: 1.45 });
    label(group, "new lockfile", { size: 0.13, color: C.line, x: 1.0, y: 1.45 });
    const rows = names.map((n, i) => {
      const y = 0.85 - i * 0.82;
      const flagged = rules(n);
      let left = null;
      if (n in d.old) {
        left = edged(group, new BoxGeometry(1.35, 0.4, 0.4), matte(C.metal), C.line, -1.2, y, 0);
        label(group, `${n} ${d.old[n]}`, { size: 0.11, x: -1.2, y, z: 0.3 });
      }
      const g = new Group();
      g.position.set(1.0, y, 0);
      group.add(g);
      const right = edged(g, new BoxGeometry(1.35, 0.4, 0.4), glow(C.metal, 0.05), C.line);
      label(g, `${n} ${d.new[n] ?? "removed"}`, { size: 0.11, z: 0.3 });
      let why = null;
      if (flagged.includes("LD001")) why = "same version, new hash + host";
      else if (flagged.includes("LD003")) why = "new install script";
      const note = why ? label(g, why, { size: 0.105, color: flagged.includes("LD001") ? C.bad : C.signal, y: -0.36, z: 0.3 }) : null;
      const link = left ? segment(group, V(-0.5, y), V(0.3, y), C.trace) : null;
      return { g, right, link, note, y, bad: flagged.includes("LD001"), added: flagged.includes("LD003") };
    });
    return {
      group, still: 4,
      update(t) {
        const p = t % 8;
        const k = span(p, 1.4, 2.4) * (1 - span(p, 7.2, 7.9));
        for (const r of rows) {
          const tone = r.bad ? C.bad : r.added ? C.signal : null;
          if (tone) paint(r.right, k > 0.2 ? tone : C.metal, k * 0.45);
          r.g.position.set(1.0 + (tone ? k * 0.2 : 0), r.y, tone ? k * 0.35 : 0);
          if (r.note) r.note.visible = k > 0.6;
          if (r.link) { r.link.material.color.setHex(r.bad && k > 0.2 ? C.bad : C.trace); r.link.material.opacity = r.bad ? 1 - k * 0.75 : 0.7; }
        }
      },
    };
  },

  tabletop(d) {
    const group = new Group();
    const table = new Group();
    table.position.set(0, 0.35, 0);
    table.rotation.x = 0.55;
    group.add(table);
    edged(table, new CylinderGeometry(0.95, 0.95, 0.1, 40), matte(C.raised), C.line);
    const short = ["Eng lead", "On-call", "Support", "Operations", "Counsel"];
    d.roles.forEach((role, i) => {
      const a = i / d.roles.length * Math.PI * 2 + 0.35;
      const x = Math.cos(a) * 1.35, z = Math.sin(a) * 1.2;
      mesh(table, new CapsuleGeometry(0.13, 0.2, 4, 12), matte(C.metal), x, 0.18, z);
      label(table, short[i] || role, { size: 0.1, color: C.line, x, y: 0.62, z });
    });
    segment(group, V(-1.9, -1.15), V(1.9, -1.15), C.line);
    const last = d.injects[d.injects.length - 1].t || 1;
    const marks = d.injects.map((inj, i) => {
      const x = -1.8 + inj.t / last * 3.6;
      const dot = edged(group, new OctahedronGeometry(0.14), glow(C.metal, 0.1), C.line, x, -1.15, 0);
      const text = label(group, `T+${inj.t} ${inj.title}`, { size: 0.1, x, y: -1.45 - (i % 2) * 0.25 });
      const card = edged(table, new BoxGeometry(0.34, 0.03, 0.24), glow(C.signal, 0.3), C.ink, -0.5 + i * 0.25, 0.09 + i * 0.035, (i % 2) * 0.18 - 0.09);
      card.rotation.y = i * 0.4 - 0.8;
      return { dot, text, card, x };
    });
    const hand = mesh(group, new SphereGeometry(0.07, 16, 12), glow(C.signal, 1), -1.8, -1.15, 0.15);
    return {
      group, still: 6.5,
      update(t) {
        const p = t % 9;
        const at = mix(-1.8, 1.8, clamp(p / 5.5));
        hand.position.x = at;
        for (const m of marks) {
          const on = at >= m.x - 0.02;
          paint(m.dot, on ? C.signal : C.metal, on ? 0.55 : 0.1);
          m.card.visible = m.text.visible = on;
        }
        table.rotation.y = Math.sin(t * 0.25) * 0.25;
      },
    };
  },

  tracecheck(d) {
    const group = new Group();
    const board = new Group();
    board.rotation.x = 0.42;
    group.add(board);
    edged(board, new BoxGeometry(2.9, 0.18, 1.9), matte(C.raised), C.line, 0, -1.05, 0);
    const plane = new GridHelper(2.9, 12, C.line, C.line);
    plane.scale.z = 0.66;
    plane.position.y = 0.5;
    plane.material.transparent = true;
    plane.material.opacity = 0.5;
    board.add(plane);
    const n = d.checks.length;
    const missed = d.checks.filter((c) => c.blind).length;
    const spot = (i) => V((i % 3 - 1) * 0.85, 0, (Math.floor(i / 3) - 1) * 0.52);
    // a blind check passes through the log and leaves a hole; a seen one stops on it
    const ball = new SphereGeometry(0.08, 14, 10);
    const ring = new TorusGeometry(0.15, 0.016, 8, 28).rotateX(Math.PI / 2);
    const marks = d.checks.map((c, i) => {
      const colour = c.blind ? C.bad : C.signal;
      const pulse = new Mesh(ball, glow(colour, 0.8)), hole = new Mesh(ring, glow(colour, 0.6));
      hole.position.set(spot(i).x, 0.5, spot(i).z);
      board.add(pulse, hole);
      label(board, c.technique, { size: 0.1, color: C.ink, x: spot(i).x, y: -0.84, z: spot(i).z + 0.2 });
      return { pulse, hole, blind: c.blind };
    });
    label(group, `${missed} of ${n} predicted blind`, { size: 0.15, color: C.bad, y: 1.5 });
    label(group, missed < n ? `${n - missed} expected in the log` : "log: nothing recording", { size: 0.12, color: C.line, y: 1.15 });
    label(group, "host", { size: 0.12, color: C.line, y: -1.55 });
    return {
      group, still: 5.4,
      update(t) {
        const p = t % 8;
        marks.forEach((mark, i) => {
          const k = clamp((p - i * 0.35) / 1.9);
          const s = spot(i);
          const y = mix(-0.92, 1.05, k);
          mark.pulse.position.set(s.x, mark.blind ? y : Math.min(y, 0.5), s.z);
          mark.pulse.visible = k > 0 && (k < 1 || !mark.blind);
          mark.hole.visible = k > 0.72;
        });
      },
    };
  },
};

/* A miniature is the mechanism's still frame baked into one mesh and one line set,
   so the cut view costs a couple of draw calls per compartment. */
function bake(root) {
  root.updateMatrixWorld(true);
  const solids = [], lines = [], out = new Group();
  const colour = new Color();
  const walk = (o) => {
    if (!o.visible || o.userData.label || o.userData.outline) return;
    if (o.isInstancedMesh) {
      const copy = o.clone();
      copy.applyMatrix4(new Matrix4().copy(o.matrixWorld).multiply(new Matrix4().copy(o.matrix).invert()));
      out.add(copy);
    } else if (o.isMesh || o.isLine) {
      let g = o.geometry.clone();
      if (o.isMesh && g.index) g = g.toNonIndexed();
      if (o.isLine && !o.isLineSegments && !o.isLineLoop) g = g.index ? g.toNonIndexed() : g;
      g.applyMatrix4(o.matrixWorld);
      colour.copy(o.material.color);
      if (o.material.emissive) colour.lerp(o.material.emissive, clamp(o.material.emissiveIntensity));
      const faint = o.material.transparent ? o.material.opacity : 1;
      if (faint >= 0.2) {
        const n = g.attributes.position.count;
        const colours = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) colour.toArray(colours, i * 3);
        const slim = new BufferGeometry();
        slim.setAttribute("position", g.attributes.position);
        slim.setAttribute("color", new Float32BufferAttribute(colours, 3));
        if (o.isMesh) { slim.setAttribute("normal", g.attributes.normal); solids.push(slim); }
        else if (n === 2) lines.push(slim);
      }
    }
    o.children.forEach(walk);
  };
  walk(root);
  if (solids.length) {
    out.add(new Mesh(mergeGeometries(solids), new MeshStandardMaterial({ vertexColors: true, roughness: 0.55, metalness: 0.15, emissive: 0x1a1a1a })));
  }
  if (lines.length) out.add(new LineSegments(mergeGeometries(lines), new LineBasicMaterial({ vertexColors: true })));
  return out;
}

/* -------------------------------------------------------------- the block */
const W = 5.2, H = 3.0, D = 2.4, T = 0.14;

function hatchTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d");
  g.fillStyle = "#2a3238"; g.fillRect(0, 0, 64, 64);
  g.strokeStyle = css(C.signal); g.lineWidth = 5;
  for (let x = -64; x <= 64; x += 21.333) { g.beginPath(); g.moveTo(x, 64); g.lineTo(x + 64, 0); g.stroke(); }
  const t = new CanvasTexture(c);
  t.wrapS = t.wrapT = RepeatWrapping;
  t.repeat.set(3.4, 3.4);
  t.colorSpace = SRGBColorSpace;
  return t;
}

function makeBlock() {
  const group = new Group();
  const plane = new Plane(V(0, 0, -1), D / 2 + 0.2); // keeps z < constant
  const clipped = (color, edgeColor) => ({
    body: new MeshStandardMaterial({ color, roughness: 0.5, metalness: 0.55, clippingPlanes: [plane], transparent: true, side: DoubleSide }),
    edge: new LineBasicMaterial({ color: edgeColor, clippingPlanes: [plane], transparent: true, opacity: 0.8 }),
  });
  const shell = clipped(0x37434b, C.line);
  const wall = (w, h, d, x, y, z) => {
    const g = new BoxGeometry(w, h, d);
    const m = mesh(group, g, shell.body, x, y, z);
    m.add(new LineSegments(new EdgesGeometry(g), shell.edge));
  };
  wall(W, H, T, 0, 0, D / 2 - T / 2);
  wall(W, H, T, 0, 0, -D / 2 + T / 2);
  wall(T, H - T * 2, D - T * 2, -W / 2 + T / 2, 0, 0);
  wall(T, H - T * 2, D - T * 2, W / 2 - T / 2, 0, 0);
  wall(W, T, D - T * 2, 0, H / 2 - T / 2, 0);
  wall(W, T, D - T * 2, 0, -H / 2 + T / 2, 0);
  // Ribs between the eight compartments.
  const ribZ = -0.35, ribD = D - T * 2 - 0.7;
  for (const x of [-1.25, 0, 1.25]) wall(0.05, H - T * 2, ribD, x, 0, ribZ - 0.1);
  wall(W - T * 2, 0.05, ribD, 0, 0, ribZ - 0.1);

  // Sealed front face: an inset panel, fasteners and a drawing title block.
  const front = D / 2 + 0.006;
  const inset = [V(-W / 2 + 0.3, -H / 2 + 0.3), V(W / 2 - 0.3, -H / 2 + 0.3), V(W / 2 - 0.3, H / 2 - 0.3), V(-W / 2 + 0.3, H / 2 - 0.3)];
  const panel = new LineLoop(new BufferGeometry().setFromPoints(inset), shell.edge);
  panel.position.z = front;
  group.add(panel);
  const bolts = new InstancedMesh(new CylinderGeometry(0.055, 0.055, 0.04, 6).rotateX(Math.PI / 2), shell.body.clone(), 14);
  bolts.material.color.setHex(C.line);
  bolts.material.clippingPlanes = [plane];
  const at = new Matrix4();
  let n = 0;
  for (const x of [-2.45, -1.225, 0, 1.225, 2.45]) for (const y of [-1.35, 1.35]) bolts.setMatrixAt(n++, at.makeTranslation(x, y, front));
  for (const x of [-2.45, 2.45]) for (const y of [-0.45, 0.45]) bolts.setMatrixAt(n++, at.makeTranslation(x, y, front));
  group.add(bolts);
  const plate = document.createElement("canvas");
  plate.width = 640; plate.height = 200;
  const g = plate.getContext("2d");
  g.strokeStyle = "#8a969d"; g.lineWidth = 4;
  g.strokeRect(2, 2, 636, 196);
  g.beginPath(); g.moveTo(2, 100); g.lineTo(638, 100); g.moveTo(420, 100); g.lineTo(420, 198); g.stroke();
  g.fillStyle = css(C.ink); g.font = '600 52px "JetBrains Mono", monospace'; g.textBaseline = "middle";
  g.fillText("SECTION A\u2013A", 28, 52);
  g.font = '600 36px "JetBrains Mono", monospace'; g.fillStyle = "#a3aab0";
  g.fillText("8 mechanisms", 28, 150); g.fillText("MAAK", 462, 150);
  const plateMap = new CanvasTexture(plate);
  plateMap.colorSpace = SRGBColorSpace;
  const title = mesh(group, new PlaneGeometry(2.15, 0.672),
    new MeshBasicMaterial({ map: plateMap, transparent: true, clippingPlanes: [plane], toneMapped: false }), 1.1, -0.68, front + 0.002);
  title.position.set(0.9, -0.6, front + 0.002);

  // Section lining: the hatched face an engineer draws where material has been cut.
  const hatch = new MeshBasicMaterial({ map: hatchTexture(), transparent: true, side: DoubleSide, toneMapped: false });
  const face = new Group();
  group.add(face);
  const frame = new Shape();
  frame.moveTo(-W / 2, -H / 2); frame.lineTo(W / 2, -H / 2); frame.lineTo(W / 2, H / 2); frame.lineTo(-W / 2, H / 2);
  const hole = new Path();
  const w = W / 2 - T, h = H / 2 - T;
  hole.moveTo(-w, -h); hole.lineTo(-w, h); hole.lineTo(w, h); hole.lineTo(w, -h);
  frame.holes.push(hole);
  mesh(face, new ShapeGeometry(frame), hatch);
  const lamp = new LineBasicMaterial({ color: C.signal, transparent: true });
  const outline = new LineLoop(new BufferGeometry().setFromPoints(
    [V(-W / 2 - 0.2, -H / 2 - 0.2), V(W / 2 + 0.2, -H / 2 - 0.2), V(W / 2 + 0.2, H / 2 + 0.2), V(-W / 2 - 0.2, H / 2 + 0.2)]), lamp);
  group.add(outline);

  // The marked section line A-A on the sealed top face.
  const marks = new Group();
  group.add(marks);
  for (let x = -W / 2 + 0.15; x < W / 2 - 0.15; x += 0.42) segment(marks, V(x, H / 2 + 0.012, 0), V(x + 0.26, H / 2 + 0.012, 0), C.signal);
  label(marks, "A", { size: 0.22, color: C.signal, x: -W / 2 - 0.28, y: H / 2 + 0.2 });
  label(marks, "A", { size: 0.22, color: C.signal, x: W / 2 + 0.28, y: H / 2 + 0.2 });

  return {
    group,
    set(cut, alpha) {
      const z = mix(D / 2 + 0.2, 0.02, cut);
      plane.constant = z;
      const open = z < D / 2 - 0.01;
      face.visible = open && alpha > 0.02;
      face.position.z = z;
      outline.position.z = z;
      outline.visible = alpha > 0.02 && cut > 0.005 && cut < 0.999;
      lamp.opacity = alpha;
      marks.visible = cut < 0.04 && alpha > 0.9;
      shell.body.opacity = alpha;
      shell.body.depthWrite = alpha > 0.6;
      shell.edge.opacity = 0.8 * alpha;
      hatch.opacity = alpha;
      bolts.material.opacity = alpha;
      title.material.opacity = alpha;
      group.visible = alpha > 0.02;
      return z;
    },
  };
}

/* ----------------------------------------------------------------- Pixel */
function makePixel() {
  const group = new Group();
  const body = new Group();
  group.add(body);
  mesh(body, new RoundedBoxGeometry(1.0, 1.04, 0.72, 5, 0.3), matte(0x232d2f, { metalness: 0.4 }));
  const rim = mesh(body, new TorusGeometry(0.44, 0.022, 8, 48), glow(C.signal, 0.7), 0, 0, 0.37);
  rim.scale.set(1, 1.05, 1);
  mesh(body, new RoundedBoxGeometry(0.66, 0.5, 0.1, 4, 0.18), matte(C.bg, { roughness: 0.3 }), 0, 0.06, 0.34);
  const eyes = [-0.16, 0.16].map((x) => mesh(body, new SphereGeometry(0.075, 18, 14), glow(C.trace, 1), x, 0.09, 0.4));
  const mouth = mesh(body, new TorusGeometry(0.1, 0.017, 8, 24, Math.PI), glow(C.signal, 0.8), 0, -0.07, 0.4);
  mouth.rotation.z = Math.PI;
  mesh(body, new CylinderGeometry(0.018, 0.018, 0.3, 8), glow(C.trace, 0.5), 0, 0.66, 0);
  mesh(body, new SphereGeometry(0.075, 16, 12), glow(C.trace, 1), 0, 0.85, 0);
  const arm = (side) => {
    const pivot = new Group();
    pivot.position.set(side * 0.49, 0.02, 0);
    body.add(pivot);
    mesh(pivot, new CapsuleGeometry(0.075, 0.28, 4, 10), matte(0x232d2f), side * 0.04, -0.2, 0);
    return pivot;
  };
  const left = arm(-1), right = arm(1);
  const lantern = mesh(left, new SphereGeometry(0.12, 18, 14), glow(0xffd08a, 1.4), -0.08, -0.5, 0.08);
  const light = new PointLight(C.signal, 9, 9, 1.8);
  lantern.add(light);
  return {
    group,
    update(t, look, wave, still) {
      body.position.y = still ? 0 : Math.sin(t * 1.5) * 0.06;
      const blink = !still && t % 5 > 4.85 ? 0.15 : 1;
      for (const [i, e] of eyes.entries()) {
        e.position.set((i ? 0.16 : -0.16) + look.x * 0.04, 0.09 - look.y * 0.035, 0.4);
        e.scale.y = blink;
      }
      body.rotation.y = look.x * 0.22;
      left.rotation.z = -0.35;
      right.rotation.z = 0.15 + wave * (2.1 + (still ? 0 : Math.sin(t * 5) * 0.35));
    },
  };
}

/* ----------------------------------------------------------------- stage */
// Hand the main thread back between pieces of start-up work, so a tap or scroll is not kept waiting.
const rest = () => globalThis.scheduler?.yield?.() ?? new Promise((done) => setTimeout(done, 0));
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

export async function createScene(canvas, data, { tool, onLost, onSlow } = {}) {
  await Promise.all([document.fonts.load('600 44px "JetBrains Mono"')]).catch(() => {});
  await rest();

  const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.localClippingEnabled = true;
  renderer.debug.checkShaderErrors = false; // reading shader logs makes the browser wait for each compile
  const coarse = matchMedia("(pointer: coarse)").matches;
  const maxRatio = Math.min(devicePixelRatio || 1, coarse ? 1.5 : 2);
  let ratio = maxRatio;
  renderer.setPixelRatio(ratio);

  const scene = new Scene();
  const camera = new PerspectiveCamera(32, 1, 0.1, 80);
  scene.add(new HemisphereLight(0xbfd6dc, 0x14100c, 1.25), new AmbientLight(0xffffff, 0.25));
  const key = new DirectionalLight(0xffe2b8, 2.5);
  key.position.set(3.5, 5, 6);
  const rim = new DirectionalLight(C.trace, 0.9);
  rim.position.set(-6, 1.5, -3);
  scene.add(key, rim);

  const floor = new GridHelper(40, 56, C.line, C.line);
  floor.position.y = -2.35;
  floor.material.transparent = true;
  floor.material.opacity = 0.13;
  scene.add(floor);

  await rest();
  const pixel = makePixel();
  scene.add(pixel.group);
  const view = tool ? await toolView(scene, data, tool) : await homeView(scene, data, canvas);

  let paused = false, visible = true, time = 0, last = 0, frame = 0, alive = true;
  const look = { x: 0, y: 0 }, aim = { x: 0, y: 0 };
  let width = 0, height = 0;

  function pose(dt) {
    const [radius, azimuth, elevation] = view.update(paused ? 0 : dt, paused);
    const half = MathUtils.degToRad(camera.fov / 2);
    const fit = radius / Math.sin(Math.atan(Math.tan(half) * Math.min(camera.aspect * 1.02, 1.12)));
    const sway = paused ? 0 : Math.sin(time * 0.22) * 0.025;
    const az = azimuth + sway + look.x * 0.07, el = elevation - look.y * 0.04;
    camera.position.set(Math.sin(az) * Math.cos(el) * fit, Math.sin(el) * fit, Math.cos(az) * Math.cos(el) * fit);
    camera.lookAt(0, 0, 0);

    const [px, py, pz, ps] = view.guide;
    // Narrow stages pull the guide inwards so it never leaves the frame.
    pixel.group.position.set(px * clamp(camera.aspect * 0.78, 0.72, 1), py, pz);
    pixel.group.scale.setScalar(ps);
    pixel.update(time, look, view.wave, paused);
  }

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    if (w !== width || h !== height) {
      width = w; height = h;
      renderer.setPixelRatio(ratio);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      view.resize?.(w);
    }
    request();
  }

  // One loop for everything. It rests when paused, off screen, or when the tab is hidden.
  let frames = 0, spent = 0, slow = 0, drawn = 0;
  function tick(now) {
    frame = 0;
    if (!alive) return;
    const raw = last ? (now - last) / 1000 : 0.016;
    const dt = Math.min(raw, 0.05);
    last = now;
    if (!paused) time += dt;
    look.x += (aim.x - look.x) * (1 - Math.exp(-5 * dt));
    look.y += (aim.y - look.y) * (1 - Math.exp(-5 * dt));
    pose(dt);
    renderer.render(scene, camera);
    // Quality governor: lower the pixel ratio on slow devices, raise it again when there is headroom.
    if (!paused && raw < 1) { // longer gaps are stalls, not the frame rate
      frames++; spent += raw;
      if (spent >= 2) {
        const fps = frames / spent;
        frames = 0; spent = 0;
        slow = fps < 20 ? slow + 1 : 0;
        if (slow === 3) onSlow?.();
        const next = fps < 48 ? Math.max(0.75, ratio - 0.25) : fps > 57 ? Math.min(maxRatio, ratio + 0.25) : ratio;
        if (next !== ratio) { ratio = next; renderer.setPixelRatio(ratio); renderer.setSize(width, height, false); }
      }
    }
    canvas.dataset.calls = renderer.info.render.calls;
    canvas.dataset.triangles = renderer.info.render.triangles;
    canvas.dataset.frames = ++drawn;
    if (!paused) request();
  }
  function request() {
    if (alive && visible && !frame && !document.hidden) frame = requestAnimationFrame(tick);
  }
  const visibility = () => { last = 0; request(); };
  const lost = (e) => { e.preventDefault(); onLost?.(); };
  canvas.addEventListener("webglcontextlost", lost);
  // Where the browser can compile shaders in the background, let it finish before drawing.
  // The time limit covers a browser that never reports completion.
  await rest();
  if (renderer.extensions.has("KHR_parallel_shader_compile")) {
    await Promise.race([renderer.compileAsync(scene, camera).catch(() => {}), wait(4000)]);
  }
  await rest();
  if (renderer.getContext().isContextLost()) {
    canvas.removeEventListener("webglcontextlost", lost);
    renderer.dispose();
    throw new Error("graphics context lost during start-up");
  }
  document.addEventListener("visibilitychange", visibility);

  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();

  return {
    setPaused(value) { paused = value; last = 0; request(); },
    setVisible(value) {
      visible = value;
      last = 0;
      if (!visible) { cancelAnimationFrame(frame); frame = 0; }
      request();
    },
    setPointer(x, y) { if (!paused) { aim.x = clamp(x, -1, 1); aim.y = clamp(y, -1, 1); } },
    /* Which compartment is under a point of the canvas (-1 to 1 on each axis)? Marks it and returns its name. */
    hover(x, y) {
      const name = view.pick?.(x === null ? null : new Vector2(x, -y), camera) ?? null;
      request();
      return name;
    },
    resize,
    destroy() {
      alive = false;
      cancelAnimationFrame(frame);
      observer.disconnect();
      document.removeEventListener("visibilitychange", visibility);
      canvas.removeEventListener("webglcontextlost", lost);
      scene.traverse((o) => {
        o.geometry?.dispose();
        for (const m of [].concat(o.material || [])) { m.map?.dispose(); m.dispose(); }
      });
      renderer.dispose();
    },
  };
}

/* One mechanism, running. */
async function toolView(scene, data, name) {
  const m = builders[name](data.tools[name]);
  m.group.position.set(-0.08, 0.04, 0.5);
  scene.add(m.group);
  // Labels keep a readable size when the stage is narrow.
  const labels = [];
  m.group.traverse((o) => { if (o.userData.label) labels.push([o, o.scale.clone()]); });
  let clock = 0, boost = 1;
  m.update(m.still);
  return {
    guide: [2.05, -1.75, 0.7, 0.3],
    wave: 0,
    resize(width) { boost = width < 520 ? 1.22 : 1; },
    update(dt, paused) {
      if (!paused) clock += dt;
      m.update(paused ? m.still : clock);
      for (const [o, size] of labels) o.scale.copy(size).multiplyScalar(boost); // after update, which may rescale
      return [2.45, 0.08, 0.07];
    },
  };
}

/* The block, sealed at first, then cut open to show every mechanism. */
async function homeView(scene, data, canvas) {
  const block = makeBlock();
  scene.add(block.group);
  await rest();
  // Light spilling into the opened block.
  const inner = new PointLight(0xffd9a0, 0, 7, 1.4);
  inner.position.set(0, 0.2, 0.9);
  scene.add(inner);

  const slots = [-1.875, -0.625, 0.625, 1.875];
  const cells = [];
  for (const [i, name] of data.order.entries()) {
    await rest();
    const m = builders[name](data.tools[name]);
    m.update(m.still);
    const holder = new Group();
    holder.add(bake(m.group));
    const at = V(slots[i % 4], i < 4 ? 0.7 : -0.7, -0.3);
    holder.position.copy(at);
    // An invisible face over the compartment, for pointing at it.
    const face = new Mesh(new PlaneGeometry(1.18, 1.32), new MeshBasicMaterial({ visible: false }));
    face.position.set(at.x, at.y, 0.03);
    face.userData.name = name;
    const tag = label(scene, name, { size: 0.19, x: at.x, y: at.y, z: 0.5 });
    tag.visible = false;
    scene.add(holder, face);
    cells.push({ name, holder, face, tag, lift: 0 });
  }

  const ray = new Raycaster();
  const faces = cells.map((c) => c.face);
  let age = 0, over = null;
  const view = {
    guide: [2.4, -1.45, 2.0, 0.55],
    wave: 0,
    update(dt, paused) {
      // A moment on the sealed block, then the cut. With motion paused the block is simply open.
      age = paused ? Math.max(age, 3.5) : age + dt;
      const held = { sealed: 0, cut: 1 }[canvas.dataset.hold]; // set while the still pictures are taken
      const cut = held ?? span(age, 0.9, 3.1);
      view.cut = cut;
      const z = block.set(cut, 1);
      inner.intensity = 5 * cut;
      view.wave = clamp(1 - age / 3.5);
      for (const c of cells) {
        c.holder.visible = cut > 0.02;
        const want = over === c.name ? 1 : 0;
        c.lift = paused ? want : c.lift + (want - c.lift) * (1 - Math.exp(-12 * dt));
        c.holder.scale.setScalar(0.265 * (1 + c.lift * 0.18));
        c.holder.position.z = -0.3 + c.lift * 0.45;
        c.tag.visible = want === 1 && cut > 0.9;
        c.face.position.z = Math.max(z, 0.03);
      }
      // The guide rises from beside the sealed block to look into it once it is open.
      view.guide.splice(0, 4, mix(2.3, 2.5, cut), mix(-1.4, 1.85, cut), mix(2.0, 0.3, cut), mix(0.55, 0.44, cut));
      return [mix(3.45, 2.95, cut), mix(0.5, 0.2, cut), mix(0.3, 0.17, cut)];
    },
    pick(point, camera) {
      over = null;
      if (point && view.cut > 0.9) {
        ray.setFromCamera(point, camera);
        over = ray.intersectObjects(faces, false)[0]?.object.userData.name ?? null;
      }
      return over;
    },
  };
  return view;
}
