const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8").replace(/\r\n/g, "\n");

function setup() {
  const events = {}, keys = {}, messages = [], documentEvents = {};
  let now = 1000;
  const state = {phase: "playing", players: [{id: 1, alive: true}], settings: {attack_cooldown: .5}};
  const canvas = {addEventListener: (name, fn) => events[name] = fn,
    getBoundingClientRect: () => ({left: 100, top: 50, width: 1000, height: 600})};
  const controls = {play: {hidden: false}, dashBtn: {}, attackBtn: {addEventListener: (name, fn) => events[name === "click" ? "fire" : "fire_" + name] = fn}};
  const document = {hidden: false, addEventListener: (name, fn) => documentEvents[name] = fn};
  const context = vm.createContext({W: 200, H: 60, state, canvas, myId: 1, nextAttackAt: 0,
    performance: {now: () => now}, send: message => {messages.push(message); return true;},
    $: id => controls[id], addEventListener: (name, fn) => keys[name] = fn,
    document, lastFrame: now, requestAnimationFrame() {}, held: new Set(), syncInput() {}, dash() {}});
  vm.runInContext(html.slice(html.indexOf("let aim = null;"), html.indexOf("function dash()")), context);
  vm.runInContext(html.slice(html.indexOf("const KEYS ="), html.indexOf('addEventListener("keyup"')), context);
  vm.runInContext(html.match(/addEventListener\("blur"[^\n]+/)[0], context);
  vm.runInContext(html.slice(html.indexOf("function frame("), html.indexOf("  ctx.clearRect", html.indexOf("function frame("))) + "}", context);
  vm.runInContext(html.slice(html.indexOf('$("attackBtn").addEventListener("click"'), html.indexOf('$("dashBtn").addEventListener("click"')), context);
  const pointer = (extra = {}) => ({button: 0, buttons: 1, pointerId: 1, pointerType: "mouse", clientX: 350, clientY: 200, preventDefault() {}, ...extra});
  return {events, keys, messages, state, document, documentEvents, controls, pointer,
    advance: ms => now += ms, frame: () => vm.runInContext("frame(performance.now())", context)};
}

test("left click converts CSS canvas position into arena aim and respects cooldown", () => {
  const t = setup();
  t.events.pointerdown(t.pointer());
  assert.deepEqual(JSON.parse(JSON.stringify(t.messages)), [{t: "attack", x: 50, y: 15}]);
  t.events.pointermove(t.pointer({clientX: 800, clientY: 500}));
  assert.equal(t.messages.length, 1);
  t.events.pointerdown(t.pointer());
  assert.equal(t.messages.length, 1);
  t.advance(500);
  t.events.pointerdown(t.pointer({clientX: 1100, clientY: 650}));
  assert.equal(t.messages[1].x, 200);
  assert.equal(t.messages[1].y, 60);
});

test("eye lasers refresh at 20Hz independently of shot cooldown and stop on release", () => {
  const t = setup();
  t.state.players[0].effects = [{id: "eye_laser", remaining: 10}];
  t.events.pointerdown(t.pointer());
  assert.deepEqual(JSON.parse(JSON.stringify(t.messages)), [{t: "fire", active: true, x: 50, y: 15}]);
  t.advance(49); t.frame();
  assert.equal(t.messages.length, 1);
  t.events.pointermove(t.pointer({clientX: 800, clientY: 500}));
  t.advance(1); t.frame();
  assert.deepEqual(JSON.parse(JSON.stringify(t.messages[1])), {t: "fire", active: true, x: 140, y: 45});
  t.keys.pointerup(t.pointer({buttons: 0}));
  assert.deepEqual(JSON.parse(JSON.stringify(t.messages.at(-1))), {t: "fire", active: false});
  t.advance(1000); t.frame();
  assert.equal(t.messages.length, 3);
});

test("lightning and cryolator use held beam intent and stop on pointer cancellation", () => {
  for (const kind of ["lightning", "cryo"]) {
    const t = setup();
    t.state.players[0].effects = [{id: kind, remaining: 10}];
    t.events.pointerdown(t.pointer());
    t.advance(50); t.frame();
    assert.equal(t.messages.length, 2);
    assert.equal(t.messages[0].t, "fire");
    t.keys.pointercancel(t.pointer());
    assert.equal(t.messages.at(-1).active, false);
    t.advance(500); t.frame();
    assert.equal(t.messages.length, 3);
  }
});

test("lightning rendering keeps endpoints and jitter inside the interception width", () => {
  const points = vm.runInNewContext(html.slice(html.indexOf("function lightningPoints("),
    html.indexOf("function drawLightning(")) + ";lightningPoints");
  for (const end of [[100, 10], [10, 50], [150, 55]]) {
    const start = [10, 10], line = points(start, end, 12.5);
    assert.deepEqual(Array.from(line[0]), start);
    assert.deepEqual(Array.from(line.at(-1)), end);
    const dx = end[0] - start[0], dy = (end[1] - start[1]) * 2;
    for (const [x, y] of line) {
      const distance = Math.abs(dx * (y - start[1]) * 2 - dy * (x - start[0])) / Math.hypot(dx, dy);
      assert.ok(distance <= .8);
    }
  }
});

test("touch Fire holds the eye laser and its release click never restarts it", () => {
  const t = setup();
  t.state.players[0].effects = [{id: "eye_laser", remaining: 10}];
  t.events.pointermove(t.pointer());
  t.events.fire_pointerdown(t.pointer({pointerType: "touch"}));
  assert.equal(t.messages.at(-1).active, true);
  t.advance(50); t.frame();
  assert.equal(t.messages.filter(m => m.active === true).length, 2);
  t.keys.pointerup(t.pointer({buttons: 0}));
  t.events.fire();
  assert.equal(t.messages.at(-1).active, false);
  t.advance(100); t.frame();
  assert.equal(t.messages.length, 3);
});

test("laser pause, focus loss and death stop intent; resuming needs another press", () => {
  for (const stop of [t => {t.state.phase = "cutscene";}, t => {t.state.players[0].alive = false;},
    t => t.keys.blur(), t => {t.document.hidden = true; t.documentEvents.visibilitychange();}]) {
    const t = setup();
    t.state.players[0].effects = [{id: "eye_laser", remaining: 10}];
    t.events.pointerdown(t.pointer());
    stop(t); t.advance(50); t.frame();
    assert.equal(t.messages.at(-1).active, false);
    t.state.phase = "playing"; t.state.players[0].alive = true; t.document.hidden = false;
    t.advance(50); t.frame();
    assert.equal(t.messages.length, 2);
    t.events.pointerdown(t.pointer());
    assert.equal(t.messages.at(-1).active, true);
  }
});

test("laser stun stops damage intent and expiration returns held fire to ordinary shots", () => {
  const t = setup();
  t.state.players[0].effects = [{id: "eye_laser", remaining: 10}];
  t.events.pointerdown(t.pointer());
  t.state.players[0].stunned = true;
  t.advance(50); t.frame();
  assert.equal(t.messages.at(-1).active, false);
  t.state.players[0].stunned = false;
  t.advance(50); t.frame();
  assert.equal(t.messages.at(-1).active, true);
  t.state.players[0].effects = [];
  t.advance(50); t.frame();
  assert.equal(t.messages.at(-2).active, false);
  assert.equal(t.messages.at(-1).t, "attack");
});

test("right click and space do not fire; touching the arena aims and fires", () => {
  const t = setup();
  t.events.pointerdown(t.pointer({button: 2}));
  t.keys.keydown({code: "Space", target: {tagName: "BODY"}, preventDefault() {}});
  assert.equal(t.messages.length, 0);
  t.events.pointerdown(t.pointer({pointerType: "touch"}));
  assert.equal(t.messages.length, 1);
  assert.equal(t.messages[0].x, 50);
});

test("touch fire button requires a selected aim and preserves it without auto targeting", () => {
  const t = setup();
  t.events.fire();
  assert.equal(t.messages.length, 0);
  t.events.pointermove(t.pointer({clientX: 100, clientY: 50}));
  t.events.fire();
  assert.equal(t.messages[0].x, 0);
  assert.equal(t.messages[0].y, 0);
});

test("cutscenes, countdown and spectators cannot shoot", () => {
  const t = setup();
  for (const phase of ["lobby", "countdown", "cutscene", "round_over", "match_over"]) {
    t.state.phase = phase;
    t.events.pointerdown(t.pointer());
  }
  t.state.phase = "playing";
  t.state.players[0].alive = false;
  t.events.pointerdown(t.pointer());
  assert.equal(t.messages.length, 0);
});

test("stunned flies cannot shoot until the server releases the stun", () => {
  const t = setup();
  t.state.players[0].stunned = true;
  t.events.pointerdown(t.pointer());
  assert.equal(t.messages.length, 0);
  t.state.players[0].stunned = false;
  t.events.pointerdown(t.pointer());
  assert.equal(t.messages.length, 1);
});

test("holding left mouse repeats at cooldown and follows the latest cursor position", () => {
  const t = setup();
  t.events.pointerdown(t.pointer());
  t.advance(499); t.frame();
  assert.equal(t.messages.length, 1);
  t.events.pointermove(t.pointer({clientX: 800, clientY: 500}));
  t.advance(1); t.frame();
  assert.equal(t.messages.length, 2);
  assert.equal(t.messages[1].x, 140);
  assert.equal(t.messages[1].y, 45);
  t.advance(500); t.frame();
  assert.equal(t.messages.length, 3);
  t.keys.pointerup(t.pointer({button: 2}));
  t.advance(500); t.frame();
  assert.equal(t.messages.length, 4);
  t.keys.pointerup(t.pointer({buttons: 0}));
  t.advance(1000); t.frame();
  assert.equal(t.messages.length, 4);
});

test("release outside canvas, cancelled pointer, lost capture, blur and hidden tab stop held fire", () => {
  const stops = [
    t => t.keys.pointerup(t.pointer({buttons: 0})),
    t => t.keys.pointercancel(t.pointer({button: -1})),
    t => t.events.lostpointercapture(t.pointer()),
    t => t.keys.blur(),
    t => { t.document.hidden = true; t.documentEvents.visibilitychange(); t.document.hidden = false; },
    t => t.events.pointermove(t.pointer({buttons: 0})),
  ];
  for (const stop of stops) {
    const t = setup();
    t.events.pointerdown(t.pointer());
    stop(t);
    t.advance(1000); t.frame();
    assert.equal(t.messages.length, 1);
  }
});

test("pause and death clear held fire; resume requires a new mouse press", () => {
  for (const phase of ["countdown", "cutscene", "round_over", "match_over"]) {
    const t = setup();
    t.events.pointerdown(t.pointer());
    t.state.phase = phase;
    t.advance(1000); t.frame();
    t.events.pointerdown(t.pointer());
    t.state.phase = "playing";
    t.advance(1000); t.frame();
    assert.equal(t.messages.length, 1);
    t.events.pointerdown(t.pointer());
    assert.equal(t.messages.length, 2);
  }
  const t = setup();
  t.events.pointerdown(t.pointer());
  t.state.players[0].alive = false;
  t.advance(1000); t.frame();
  t.state.players[0].alive = true;
  t.frame();
  assert.equal(t.messages.length, 1);
});

test("stun suspends held fire until recovery; touch remains a single shot", () => {
  const t = setup();
  t.events.pointerdown(t.pointer());
  t.state.players[0].stunned = true;
  t.advance(1000); t.frame();
  assert.equal(t.messages.length, 1);
  t.state.players[0].stunned = false;
  t.frame();
  assert.equal(t.messages.length, 2);
  const touch = setup();
  touch.events.pointerdown(touch.pointer({pointerType: "touch"}));
  touch.advance(1000); touch.frame();
  assert.equal(touch.messages.length, 1);
});
