const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8").replace(/\r\n/g, "\n");

function setup() {
  const messages = [], elements = {};
  function element() {
    const parts = {}, classes = new Set();
    return {children: [], dataset: {}, attributes: {}, hidden: false, textContent: "", listeners: {},
      classList: {toggle(name, active) { active ? classes.add(name) : classes.delete(name); }, contains: name => classes.has(name)},
      append(...items) { this.children.push(...items); }, replaceChildren(...items) { this.children = items; },
      setAttribute(key, value) { this.attributes[key] = value; },
      addEventListener(key, fn) { this.listeners[key] = fn; },
      querySelector(key) { return parts[key] ||= element(); }};
  }
  const $ = id => elements[id] ||= element();
  const skills = [
    {key: "passive", name: "Выводок", symbol: "w", description: "Рост спутников"},
    {key: "q", name: "На цель!", symbol: ">w", description: "Атакующая формация"},
    {key: "e", name: "Защитный рой", symbol: "(w)", description: "30 секунд защиты"}];
  const state = {phase: "playing", classes: [
    {id: "queen", name: "Муха-матка", role: "Рой", skills},
    {id: "ace", name: "Муха-ас", role: "Скорость", skills}],
    players: [{id: 1, class_id: "queen", alive: true, connected: true,
      skills: {passive: "2 / 3", brood: 2, q_cooldown: 0, e_cooldown: 0}}]};
  const context = vm.createContext({state, myId: 1, aim: {x: 100, y: 30}, $,
    document: {createElement: element, createTextNode: textContent => ({textContent})},
    send: message => {messages.push(message); return true;}});
  vm.runInContext(html.slice(html.indexOf("function useSkill("), html.indexOf('$("skillQ").addEventListener')), context);
  vm.runInContext(html.slice(html.indexOf("function updateClassUi("), html.indexOf('let settingsCategory =')), context);
  return {state, messages, $, context, use: key => context.useSkill(key), render: () => context.updateClassUi(state.players[0])};
}

test("skill intentions use the current aim and respect phase, life, stun, cooldown and brood", () => {
  const t = setup(), p = t.state.players[0];
  t.use("q");
  assert.deepEqual(JSON.parse(JSON.stringify(t.messages)), [{t: "skill", key: "q", x: 100, y: 30}]);
  for (const phase of ["cutscene", "countdown", "round_over"]) {
    t.state.phase = phase; t.use("e");
  }
  t.state.phase = "playing";
  p.stunned = true; t.use("e"); p.stunned = false;
  p.alive = false; t.use("e"); p.alive = true;
  p.skills.e_cooldown = 1; t.use("e"); p.skills.e_cooldown = 0;
  p.skills.brood = 0; t.use("e");
  assert.equal(t.messages.length, 1);
  p.skills.brood = 1; t.use("e");
  assert.equal(t.messages.length, 2);
});

test("lobby choice belongs to this player, survives snapshots and locks during a match", () => {
  const t = setup(); t.state.phase = "lobby"; t.render();
  const choices = t.$("classChoices").children;
  assert.equal(choices.length, 2);
  assert.equal(choices[0].attributes["aria-pressed"], "true");
  choices[1].listeners.click();
  assert.equal(t.messages.at(-1).class_id, "ace");
  t.render();
  assert.equal(t.$("classChoices").children[0], choices[0]);
  assert.equal(t.$("skillBar").hidden, true);
  t.state.phase = "playing"; t.render();
  assert.equal(t.$("skillBar").hidden, false);
  assert.equal(choices[0].disabled, true);
  t.state.phase = "round_over"; t.render();
  assert.equal(choices[0].disabled, false);
});

test("HUD shows frozen active duration and charges during scenes and resumes controls", () => {
  const t = setup(), p = t.state.players[0];
  Object.assign(p.skills, {e_remaining: 29, e_cooldown: 39, charges: 6, defending: true});
  t.state.phase = "cutscene"; t.render();
  assert.match(t.$("skillE").querySelector(".skill-state").textContent, /6 зарядов · 29с/);
  assert.equal(t.$("skillQ").disabled, true);
  assert.match(t.$("heroSkillStatus").textContent, /Пауза/);
  t.state.phase = "playing"; t.render();
  assert.equal(t.$("skillQ").disabled, false);
  assert.equal(t.$("skillE").disabled, true);
  assert.equal(t.$("skillE").title, "30 секунд защиты");
});

test("saving class settings refreshes descriptions and tooltips without changing class", () => {
  const t = setup(); t.state.phase = "lobby"; t.render();
  const before = t.$("classDescription").children[0];
  t.render();
  assert.equal(t.$("classDescription").children[0], before);
  t.state.classes[0].skills[0].description = "Максимум 3 спутника, рост каждые 0.5 с";
  t.render();
  assert.notEqual(t.$("classDescription").children[0], before);
  assert.equal(t.$("classDescription").children[0].children[1].textContent, "Максимум 3 спутника, рост каждые 0.5 с");
  assert.equal(t.$("skillPassive").title, "Максимум 3 спутника, рост каждые 0.5 с");
  assert.equal(t.$("skillPassive").querySelector(".skill-state").textContent, "2 / 3");
});

test("personal upgrade descriptions override base room descriptions in skill HUD", () => {
  const t = setup();
  t.state.players[0].class_info = {...t.state.classes[0], skills: t.state.classes[0].skills.map(skill =>
    ({...skill, description: "Личное улучшение: максимум 5 спутников"}))};
  t.state.phase = "upgrading"; t.render();
  assert.match(t.$("skillPassive").title, /максимум 5/);
  assert.match(t.$("heroSkillStatus").textContent, /Пауза/);
  assert.equal(t.$("skillQ").disabled, true);
  t.state.phase = "playing"; t.render();
  assert.equal(t.$("skillQ").disabled, false);
});

test("queen defense outline uses the room radius with double-height rows", () => {
  const cells = [];
  const draw = vm.runInNewContext(html.slice(html.indexOf("function drawClassEffects("),
    html.indexOf("function drawNuke(")) + ";drawClassEffects", {
    state: {settings: {queen_swarm_radius: 20}},
    put: (glyph, x, y) => cells.push([glyph, x, y]), drawEffectLabel() {},
  });
  draw({x: 40, y: 20, skills: {defending: true, charges: 9}});
  assert.equal(cells.length, 48);
  for (const [glyph, x, y] of cells) {
    assert.equal(glyph, "·");
    assert.ok(Math.abs(Math.hypot(x - 42.5, (y - 21.5) * 2) - 20) < 1e-9);
  }
});

test("Q and E use physical keys, do not repeat and ignore text fields", () => {
  const calls = [], handlers = {};
  const context = vm.createContext({addEventListener: (key, fn) => handlers[key] = fn,
    state: {phase: "playing"}, $: () => ({hidden: false}), held: new Set(), syncInput() {}, dash() {}, useSkill: key => calls.push(key)});
  vm.runInContext(html.slice(html.indexOf("const KEYS ="), html.indexOf('addEventListener("keyup"')), context);
  const event = {code: "KeyQ", key: "й", target: {tagName: "BODY"}, preventDefault() {}, repeat: false};
  handlers.keydown(event);
  handlers.keydown({...event, repeat: true});
  handlers.keydown({...event, code: "KeyE"});
  handlers.keydown({...event, target: {tagName: "INPUT"}});
  vm.runInContext('state.phase = "upgrading"', context);
  handlers.keydown({...event, code: "KeyQ"});
  assert.deepEqual(calls, ["q", "e"]);
});

test("cached turnstile drawing returns independent translated cells", () => {
  const cells = vm.runInNewContext(html.slice(html.indexOf("function turnstileCells("),
    html.indexOf("function drawWritingProps(")) + ";turnstileCells");
  const first = cells(10, 20, .37);
  const expected = first.map(([x, y, glyph]) => [x - 13, y - 12, glyph]);
  first[0][0] = -1000;
  assert.deepEqual(JSON.parse(JSON.stringify(cells(-3, 8, .37))), JSON.parse(JSON.stringify(expected)));
});
