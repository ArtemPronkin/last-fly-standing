const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8");

function setup() {
  const events = {}, keys = {}, messages = [];
  let now = 1000;
  const state = {phase: "playing", players: [{id: 1, alive: true}], settings: {attack_cooldown: .5}};
  const canvas = {addEventListener: (name, fn) => events[name] = fn,
    getBoundingClientRect: () => ({left: 100, top: 50, width: 1000, height: 600})};
  const controls = {play: {hidden: false}, attackBtn: {addEventListener: (name, fn) => events.fire = fn}};
  const context = vm.createContext({W: 200, H: 60, state, canvas, myId: 1, nextAttackAt: 0,
    performance: {now: () => now}, send: message => {messages.push(message); return true;},
    $: id => controls[id], addEventListener: (name, fn) => keys[name] = fn,
    held: new Set(), syncInput() {}, dash() {}});
  vm.runInContext(html.slice(html.indexOf("let aim = null;"), html.indexOf("function dash()")), context);
  vm.runInContext(html.slice(html.indexOf("const KEYS ="), html.indexOf('addEventListener("keyup"')), context);
  vm.runInContext(html.match(/\$\("attackBtn"\)\.addEventListener\("click"[^\n]+/)[0], context);
  const pointer = (extra = {}) => ({button: 0, pointerType: "mouse", clientX: 350, clientY: 200, preventDefault() {}, ...extra});
  return {events, keys, messages, state, pointer, advance: ms => now += ms};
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
