// Behaviour test of app/web/static/index.html's script under Node, with a stub DOM.
// Run by app/tests/test_web.py::test_page_dead_man_kill_and_cap_behaviour:
//   node web_page_harness.js <path to index.html>
// Exits non-zero (node:assert) on the first failed check; prints "ok <name>" per scenario.
"use strict";
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const html = fs.readFileSync(process.argv[2], "utf8");
const script = html.match(/<script>([\s\S]*)<\/script>/)[1];

function listeners() {
  const map = {};
  return {
    add: (type, fn) => { (map[type] = map[type] || []).push(fn); },
    fire: (type, ev) => (map[type] || []).forEach(fn => fn(ev)),
  };
}
class El {
  constructor(id) {
    this.id = id; this.style = {}; this.dataset = {}; this.hidden = false; this.className = "";
    this.textContent = ""; this.innerHTML = ""; this.disabled = false; this._l = listeners();
    const set = new Set();
    this.classList = { toggle: (c, on) => { (on ?? !set.has(c)) ? set.add(c) : set.delete(c); return set.has(c); },
                       add: c => set.add(c), remove: c => set.delete(c), contains: c => set.has(c) };
    this._knob = null;
  }
  addEventListener(t, fn) { this._l.add(t, fn); }
  fire(t, ev) { this._l.fire(t, ev); }
  setAttribute(k, v) { (this.attrs = this.attrs || {})[k] = String(v); } blur() {} focus() {} append() {}
  querySelector() { return this._knob || (this._knob = new El(this.id + ".knob")); }
  querySelectorAll() { return []; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 100, height: 100 }; }
  setPointerCapture() {} hasPointerCapture() { return true; }
  closest(sel) { return sel.includes(".pad") && this.id.endsWith("pad") ? this : null; }
}

const els = {};
const win = listeners();
const docL = listeners();
const sent = [];        // WebSocket messages, parsed
const posts = [];       // fetch() calls
const intervals = [];
const rafs = [];        // requestAnimationFrame callbacks, run by hand
class FakeWS {
  constructor() { this.readyState = 1; FakeWS.last = this; }
  send(t) { sent.push(JSON.parse(t)); }
  close() {}
}
const document = {
  hidden: false,
  getElementById: id => els[id] || (els[id] = new El(id)),
  querySelectorAll: () => [],
  addEventListener: (t, fn) => docL.add(t, fn),
  createElement: () => new El("created"),
};
const ctx = {
  document, console, Math, JSON, Promise, Set, Object, Number, String,
  location: { protocol: "http:", host: "test" },
  performance: { now: () => Date.now() },
  navigator: {},
  WebSocket: FakeWS,
  addEventListener: (t, fn) => win.add(t, fn),
  setInterval: fn => { intervals.push(fn); return intervals.length; },
  requestAnimationFrame: fn => { rafs.push(fn); return rafs.length; },
  setTimeout: () => 0, clearTimeout: () => {},
  matchMedia: () => ({ matches: false }),
  confirm: () => ctx.confirmAnswer !== false, confirmAnswer: true,
  fetch: (url, opt) => { posts.push([url, opt && opt.method]); return Promise.resolve({ json: async () => [] }); },
};
vm.createContext(ctx);
vm.runInContext(script, ctx);
const run = code => vm.runInContext(code, ctx);

const tick = (n = 1) => { for (let i = 0; i < n; i++) intervals.forEach(fn => fn()); };
const key = (type, code, extra = {}) => win.fire(type, { code, repeat: false, preventDefault() {}, ...extra });
const lastJoy = () => sent.filter(m => m.type === "joy").pop();
const status = mode => ({ mode, wheel: 50, speed: 0, lap_counting: false, errors: 0, client_ok: true });
const ok = name => console.log("ok " + name);

run("show")(status("manual"));

// throttle held -> joy speed ramps to the cap; keyup -> 0 at once
key("keydown", "KeyW"); tick(20);
assert.strictEqual(lastJoy().speed, 60, "ramps to the default 60 % cap in ~1 s");
key("keyup", "KeyW");
assert.strictEqual(lastJoy().speed, 0, "throttle release sends 0 at once");
ok("throttle_and_release");

// auto-repeat keydown does not change anything; Space repeat does not re-send kill
key("keydown", "KeyW"); key("keydown", "KeyW", { repeat: true }); tick(20);
assert.strictEqual(lastJoy().speed, 60);
key("keyup", "KeyW");
const kills0 = sent.filter(m => m.cmd === "kill").length, posts0 = posts.length;
key("keydown", "Space"); key("keydown", "Space", { repeat: true }); key("keydown", "Space", { repeat: true });
assert.strictEqual(sent.filter(m => m.cmd === "kill").length, kills0 + 1, "one WS kill per press");
assert.deepStrictEqual(posts.slice(posts0), [["/api/kill", "POST"]], "one HTTP kill per press");
key("keyup", "Space");
ok("repeat_and_kill_two_paths");

// context menu (right click / Menu key) swallows the keyup: dead man must release
key("keydown", "KeyW"); key("keydown", "KeyA"); tick(10);
assert.ok(lastJoy().speed > 0);
win.fire("contextmenu", { target: new El("x"), preventDefault() {} });
assert.strictEqual(lastJoy().speed, 0, "context menu releases throttle");
assert.strictEqual(lastJoy().wheel, 50, "context menu centres the wheel");
tick(5);
assert.strictEqual(lastJoy().speed, 0, "stays released with no keyup");
ok("contextmenu_dead_man");

// window blur and hidden tab release
key("keydown", "KeyW"); tick(10);
win.fire("blur", {}); assert.strictEqual(lastJoy().speed, 0, "blur");
key("keydown", "KeyW"); tick(10);
document.hidden = true; docL.fire("visibilitychange", {}); document.hidden = false;
assert.strictEqual(lastJoy().speed, 0, "hidden tab");
ok("blur_and_hidden");

// Cmd held (macOS drops other keyups): release
key("keydown", "KeyW"); tick(10);
key("keydown", "MetaLeft", { metaKey: true });
tick(1); assert.strictEqual(lastJoy().speed, 0, "meta key releases");
ok("meta_release");

// speed cap: 1-9 = 10-90 %, 0 = 100 %; lowering the cap clamps at once
key("keydown", "Digit9"); key("keydown", "KeyW"); tick(30);
assert.strictEqual(lastJoy().speed, 90);
key("keydown", "Digit2"); tick(1);
assert.strictEqual(lastJoy().speed, 20, "lower cap applies on the next tick");
key("keydown", "Digit0"); assert.strictEqual(run("kb.max"), 100);
key("keydown", "Digit1"); assert.strictEqual(run("kb.max"), 10);
key("keyup", "KeyW"); key("keydown", "Digit6");
ok("speed_cap");

// ramp is gentle: one tick after W is pressed the speed is only a few %
key("keydown", "KeyW"); tick(1);
assert.ok(lastJoy().speed > 0 && lastJoy().speed <= 6, "first tick <= 6 %");
key("keyup", "KeyW");
// - / = step the cap by 5 % within 5..100
key("keydown", "Minus"); assert.strictEqual(run("kb.max"), 55);
key("keydown", "Equal"); key("keydown", "Equal"); assert.strictEqual(run("kb.max"), 65);
key("keydown", "Digit1"); key("keydown", "Minus"); key("keydown", "Minus"); assert.strictEqual(run("kb.max"), 5);
key("keydown", "Digit6");
ok("ramp_and_fine_cap");

// cruise (Q): holds the cap with no key held; S, Q, Space, blur and leaving manual each stop it
key("keydown", "KeyQ"); tick(20);
assert.strictEqual(lastJoy().speed, 60, "cruise reaches the cap without W");
key("keydown", "Digit3"); tick(1);
assert.strictEqual(lastJoy().speed, 30, "cruise follows a lower cap at once");
key("keydown", "KeyS"); tick(1);
assert.strictEqual(lastJoy().speed, 0, "S stops cruise");
key("keyup", "KeyS"); tick(5);
assert.strictEqual(lastJoy().speed, 0, "and cruise stays off after S is released");
key("keydown", "KeyQ"); tick(5); key("keydown", "KeyQ");
assert.strictEqual(lastJoy().speed, 0, "Q again stops at once");
key("keydown", "KeyQ"); tick(5); win.fire("blur", {});
tick(5); assert.strictEqual(lastJoy().speed, 0, "blur ends cruise");
key("keydown", "KeyQ"); tick(5); key("keydown", "Space"); key("keyup", "Space");
assert.strictEqual(run("kb.cruise"), false, "Space (kill) ends cruise");
key("keydown", "KeyQ"); tick(5); run("show")(status("idle")); tick(1);
assert.strictEqual(run("kb.cruise"), false, "leaving manual ends cruise");
run("show")(status("manual")); tick(5);
assert.strictEqual(lastJoy().speed, 0, "back in manual: no surprise throttle");
key("keydown", "Digit6");
ok("cruise");

// touch pad: pointercancel (e.g. a system gesture) releases speed
const sp = els["speedpad"];
sp.fire("pointerdown", { preventDefault() {}, pointerId: 1, clientX: 50, clientY: 10 });
assert.ok(lastJoy().speed >= 80, "pad drives");
sp.fire("pointercancel", { pointerId: 1 });
assert.strictEqual(lastJoy().speed, 0, "pointercancel releases");
ok("pad_pointercancel");

// phone: a thumb resting on a pad (long press = touch context menu) keeps driving; a right click still releases
let prevented = 0;
sp.fire("pointerdown", { preventDefault() {}, pointerId: 1, clientX: 50, clientY: 40 });
win.fire("contextmenu", { pointerType: "touch", target: sp, preventDefault() { prevented++; } }); tick(3);
assert.strictEqual(lastJoy().speed, 60, "long press on the speed pad keeps the speed");
assert.strictEqual(prevented, 1, "and no menu opens");
win.fire("contextmenu", { pointerType: "mouse", target: sp, preventDefault() {} });
assert.strictEqual(lastJoy().speed, 0, "right click on the pad releases");
ok("pad_long_press");

// phone: the driving screen (two pads) only in Manual; leaving it, or turning the phone, lets go of a held pad
assert.ok(els["app"].classList.contains("driving"), "manual -> driving screen");
for (const leave of ["killed", "idle", "race"]) {
  sp.fire("pointerdown", { preventDefault() {}, pointerId: 1, clientX: 50, clientY: 40 });
  assert.strictEqual(lastJoy().speed, 60);
  run("show")(status(leave));
  assert.ok(!els["app"].classList.contains("driving"), leave + " -> normal screen");
  run("show")(status("manual")); tick(3);
  assert.strictEqual(lastJoy().speed, 0, leave + " and back: the old thumb does not drive");
}
sp.fire("pointerdown", { preventDefault() {}, pointerId: 1, clientX: 50, clientY: 40 });
win.fire("orientationchange", {});
assert.strictEqual(lastJoy().speed, 0, "turning the phone releases");
ok("driving_screen");

// not in manual mode: only pings go out, never a joystick command
run("show")(status("killed"));
const n = sent.length;
key("keydown", "KeyW"); tick(5);
assert.ok(sent.slice(n).every(m => m.type !== "joy"), "no joy while killed");
key("keyup", "KeyW");
ok("no_joy_when_not_manual");

// S15b HUD: wheel caption = front-wheel angle from the status' max_steer_deg; rim amber past the
// saturation knee, red at full lock; speed number exact, dial arc eased over animation frames;
// the page's cap (keys 1-0) drawn as a mark on the dial
const frame = ms => { const fs = rafs.splice(0); fs.forEach(fn => fn(ms)); };
const rot = id => +els[id].attrs.transform.match(/rotate\(([-\d.]+)/)[1];
run("show")({ ...status("race"), wheel: 100, speed: 40, max_steer_deg: 18.7, steer_knee: 0.9 });
assert.strictEqual(els["wheel"].textContent, "R 18.7° · 100 %");
assert.ok(els["h-wheel"].className.includes("lock"), "full lock -> red rim");
assert.strictEqual(els["speed"].textContent, "40");
frame(1000); frame(1016);
const early = rot("h-wrot");
assert.ok(early > 0 && early < 90, "the drawn wheel eases toward the command, not a jump: " + early);
for (let t = 1032; t < 2000; t += 16) frame(t);
assert.strictEqual(rot("h-wrot"), 90, "settles at full drawn lock");
assert.strictEqual(els["h-sarc"].attrs["stroke-dasharray"], "39.96 100", "arc settles at the speed");
run("show")({ ...status("race"), wheel: 3, speed: 0, max_steer_deg: 18.7, steer_knee: 0.9 });
assert.strictEqual(els["wheel"].textContent, "L 17.6° · 3 %");
assert.ok(els["h-wheel"].className.includes("sat") && !els["h-wheel"].className.includes("lock"), "past the knee -> amber");
run("show")({ ...status("idle"), wheel: 60 });           // no config values: % only, plain rim
assert.strictEqual(els["wheel"].textContent, "60 %");
assert.strictEqual(els["h-wheel"].className.trim(), "dial");
key("keydown", "Digit5");
assert.strictEqual(rot("h-cap"), 0, "cap 50 % -> mark at the top of the dial");
assert.strictEqual(els["h-captxt"].textContent, "cap 50 %");
key("keydown", "Digit0");
assert.strictEqual(rot("h-cap"), 135, "cap 100 % -> end of the arc");
assert.ok(rafs.length === 1, "one animation loop, re-armed every frame");
ok("hud_wheel_speed_cap");

// S15f dial colours: blue = the speed (eased arc above), red = from the cap to 100 and it moves with the cap;
// no fixed red ticks / numbers any more. Wheel: amber arcs where the saturation zone starts (none without a knee)
key("keydown", "Digit7");
assert.strictEqual(els["h-sred"].attrs["stroke-dasharray"], "0 70 30", "red from the 70 % cap to the end");
key("keydown", "Minus");
assert.strictEqual(els["h-sred"].attrs["stroke-dasharray"], "0 65 35", "red follows a fine cap step");
assert.ok(!els["h-ticks"].innerHTML.includes("red"), "no fixed red zone ticks");
run("show")({ ...status("race"), wheel: 50, speed: 30, max_steer_deg: 18.7, steer_knee: 0.9 });
const kd = els["h-knee"].attrs.d;
assert.ok(/^M [\d.]+ [\d.]+ A 52 52 0 0 1 112\.00 60\.00 M 8\.00 60\.00 A 52 52/.test(kd), "two arcs, knee -> lock: " + kd);
const kx = +kd.split(" ")[1];
assert.ok(Math.abs(kx - (60 + 52 * Math.sin(0.9 * 90 * Math.PI / 180))) < 0.01, "arc starts at knee * 90 deg");
run("show")({ ...status("idle"), wheel: 50 });          // sim: no knee -> no arc
assert.strictEqual(els["h-knee"].attrs.d, "");
key("keydown", "Digit6");
ok("dial_colours_and_knee_arcs");

// S15f mini-map: a sim track shape is fitted into the tile, the car dot follows the status pose
run("mapShape")({ name: "sq", lane_w: 0.1, xy: [[0, 0], [2, 0], [2, 2], [0, 2]] });
assert.strictEqual(els["mapcap"].textContent, "sq");
assert.ok(els["h-mapg"].innerHTML.includes("<polygon"), "track drawn");
assert.strictEqual(els["h-mapnone"].style.display, "none");
run("show")({ ...status("race"), source: "sim", pose: { x: 2, y: 2, psi: Math.PI / 2 } });
assert.strictEqual(els["h-car"].style.display, "");
assert.strictEqual(els["h-car"].attrs.transform, "translate(106.0 14.0) rotate(-90)", "top-right corner, heading up");
run("show")({ ...status("race"), source: "sim", pose: null });
assert.strictEqual(els["h-car"].style.display, "none", "no pose -> no dot");
run("mapImage")("");
assert.strictEqual(els["h-mapnone"].textContent, "no map");
ok("mini_map");

// S15i source picker: the rows follow the picked source; Switch asks to confirm, then posts the source with its
// track / video; disabled unless Idle (manual / race / recording / killed); a new running source reloads the stream
run("srcInfo = {source: 'sim', can_switch: true, track: 'oval', video: null, tracks: ['oval', 'chicane'], " +
    "videos: [{id: 'raw:sample_fpv', label: 'sample_fpv (data/raw)'}]}");
run("show")({ ...status("idle"), source: "sim", track: "oval" });
assert.strictEqual(els["b-src"].disabled, false, "Idle: Switch enabled");
els["srcsel"].value = "video"; els["srcsel"].fire("change", {});
assert.strictEqual(els["vidrow"].hidden, false, "Video picked -> video list shown");
els["vidsel"].value = "raw:sample_fpv";
const p0 = posts.length;
ctx.confirmAnswer = false; els["b-src"].fire("click", {});
assert.strictEqual(posts.length, p0, "confirm cancelled -> nothing sent");
ctx.confirmAnswer = true; els["b-src"].fire("click", {});
assert.deepStrictEqual(posts.slice(p0), [["/api/source/video?video=raw%3Asample_fpv", "POST"]]);
run("switching = false");
for (const m of ["manual", "race", "killed"]) {
  run("show")({ ...status(m), source: "sim" });
  assert.strictEqual(els["b-src"].disabled, true, "Switch disabled in " + m);
}
run("show")({ ...status("idle"), source: "sim", recording: "web_manual_x" });
assert.strictEqual(els["b-src"].disabled, true, "Switch disabled while recording");
const src0 = document.getElementById("video").src;
run("show")({ ...status("idle"), source: "video" });          // the switch landed
assert.ok(els["video"].src !== src0 && els["video"].src.startsWith("/video.mjpg?"), "stream reloaded");
els["srcsel"].value = "sim"; els["srcsel"].fire("change", {});
assert.strictEqual(els["trackrow"].hidden, false, "Sim picked while video runs -> track list for the switch");
assert.strictEqual(els["b-track"].hidden, true, "the in-place Run button only when the sim runs");
els["tracksel"].value = "chicane";
const p1 = posts.length; els["b-src"].fire("click", {});
assert.deepStrictEqual(posts.slice(p1), [["/api/source/sim?track=chicane", "POST"]]);
run("switching = false");
els["srcsel"].value = "real"; els["srcsel"].fire("change", {});
assert.strictEqual(els["vidrow"].hidden, true);
assert.strictEqual(els["trackrow"].hidden, true, "Real picked while video runs: no track / video rows");
ok("source_picker");

// S15i: the sim track list in three groups (real boards first, then stress tests, then development tracks)
const grouped = run(`trackOpts(["oval", "m_tight", "x_board2", "x_home", "holdout", "m_holdout"], "x_board2")`);
const labels = [...grouped.matchAll(/<optgroup label="([^"]+)"/g)].map(m => m[1]);
assert.deepStrictEqual(labels, ["Real boards (real car)", "Stress tests: exits expected", "Development tracks"]);
assert.ok(/Real boards[^]*x_board2" selected[^]*x_home[^]*Stress[^]*m_tight[^]*m_holdout[^]*Development[^]*oval[^]*holdout/.test(grouped));
assert.strictEqual(run(`trackOpts(["oval"])`).includes("Real boards"), false, "empty groups are left out");
ok("track_groups");
