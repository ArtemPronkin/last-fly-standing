const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8").replace(/\r\n/g, "\n");
const sprite = JSON.parse(html.match(/const MENTOR = (\[[\s\S]*?\]);/)[1]);
const source = html.slice(html.indexOf("function mentorLines("), html.indexOf("function frame("));
const {mentorLines, mentorBeamRects} = vm.runInNewContext(source + ";({mentorLines, mentorBeamRects})", {
  MENTOR: sprite, W: 200, H: 60,
});

test("mentor keeps the supplied ASCII portrait and animates only legs within his bounds", () => {
  assert.equal(sprite.length, 27);
  assert.ok(sprite.includes(" |  | MENTOR  |  |"));
  assert.ok(sprite.includes("   \\__\\/  HELLO   /"));
  assert.deepEqual(mentorLines({moving: false}), sprite);
  const first = Array.from(mentorLines({moving: true, step: 0}));
  const second = Array.from(mentorLines({moving: true, step: 1}));
  assert.deepEqual(first.slice(0, 24), sprite.slice(0, 24));
  assert.notDeepEqual(first, second);
  for (const frame of [sprite, first, second]) {
    assert.equal(frame.length, 27);
    assert.ok(frame.every(line => line.length <= 20));
  }
});

test("beam drawing covers full arena length and preserves equal screen thickness on both axes", () => {
  for (const thickness of [1, 2, 8, 20]) {
    const horizontal = mentorBeamRects({axis: "horizontal", thickness, positions: [15, 30, 45]});
    const vertical = mentorBeamRects({axis: "vertical", thickness, positions: [50, 100, 150]});
    assert.equal(horizontal.length, 3);
    assert.equal(vertical.length, 3);
    horizontal.forEach((rect, i) => {
      assert.equal(rect.x, 0);
      assert.equal(rect.w, 200);
      assert.equal(rect.h * 2, thickness);
      assert.equal(rect.y + rect.h / 2, 15 * (i + 1));
    });
    vertical.forEach((rect, i) => {
      assert.equal(rect.y, 0);
      assert.equal(rect.h, 60);
      assert.equal(rect.w, thickness);
      assert.equal(rect.x + rect.w / 2, 50 * (i + 1));
    });
  }
});

test("settings form sends the boss selector as a string and numeric settings as numbers", () => {
  const events = {}, elements = {}, messages = [];
  const fields = vm.runInNewContext("(" + html.match(/const SETTING_FIELDS = (\{[\s\S]*?\n});/)[1] + ")");
  for (const [key, id] of Object.entries(fields)) elements[id] = key === "boss_type"
    ? {value: "mentor", valueAsNumber: NaN} : {valueAsNumber: 3};
  elements.settingsForm = {reportValidity: () => true, addEventListener: (_, fn) => events.submit = fn};
  elements.settingsStatus = {};
  const context = vm.createContext({SETTING_FIELDS: fields, $: id => elements[id], state: {host: 1, phase: "lobby"},
    myId: 1, settingsPending: false, validateSettings: () => true, updateUi() {}, send: message => { messages.push(message); return true; }});
  const handler = html.slice(html.indexOf('$("settingsForm").addEventListener("submit"'), html.indexOf('$("copyBtn").addEventListener'));
  vm.runInContext(handler, context);
  events.submit({preventDefault() {}});
  assert.equal(messages[0].settings.boss_type, "mentor");
  assert.equal(messages[0].settings.mentor_beam_thickness, 3);
  assert.equal(messages[0].settings.mentor_torpedo_damage, 3);
  assert.equal(messages[0].settings.mentor_money_radius, 3);
  assert.equal(messages[0].settings.mentor_money_rate, 3);
  for (const id of Object.values(fields)) assert.ok(html.includes(`id="${id}"`));
});

test("money aura matches screen-unit radius and each particle flies towards mentor", () => {
  const calls = [], particles = [];
  const ctx = Object.fromEntries(["save", "beginPath", "ellipse", "fill", "setLineDash", "stroke", "restore"]
    .map(method => [method, (...args) => calls.push([method, ...args])]));
  const draw = vm.runInNewContext(html.slice(html.indexOf("function drawMentorMoney("),
    html.indexOf("function zhukovLines(")) + ";drawMentorMoney", {
    ctx, cw: 2, ch: 4, drawPickup: item => particles.push(item),
  });
  draw({active: false});
  assert.equal(calls.length, 0);
  draw({active: true, center: [50, 30], radius: 10, particles: [
    {x: 30, y: 20, progress: 0}, {x: 30, y: 20, progress: .5},
  ]});
  assert.deepEqual(calls.find(([method]) => method === "ellipse").slice(1, 5), [100, 120, 20, 20]);
  assert.equal(particles.length, 2);
  assert.equal(particles[0].icon, "💸");
  assert.equal(particles[0].x, 30);
  assert.equal(particles[1].x, 40);
  assert.equal(particles[1].y, 25);
});

test("saving reveals the first invalid field even when its category is hidden", () => {
  const selected = [], reported = [];
  const elements = {
    hp: {validity: {valid: true}},
    laser: {validity: {valid: false}, closest: () => ({dataset: {settingsCategory: "pickups"}}),
      reportValidity: () => reported.push("laser")},
    damage: {validity: {valid: false}, closest: () => ({dataset: {settingsCategory: "damage"}}),
      reportValidity: () => reported.push("damage")},
  };
  const validate = vm.runInNewContext(html.slice(html.indexOf("function validateSettings("),
    html.indexOf("function closeSettings(")) + ";validateSettings", {
    SETTING_FIELDS: {player_hp: "hp", eye_laser_dps: "laser", arrow_damage: "damage"},
    $: id => elements[id], selectSettingsCategory: category => selected.push(category),
  });
  assert.equal(validate(), false);
  assert.deepEqual(selected, ["pickups"]);
  assert.deepEqual(reported, ["laser"]);
  elements.laser.validity.valid = elements.damage.validity.valid = true;
  assert.equal(validate(), true);
});

test("health labels preserve half hearts in HUD and on canvas without rounding", () => {
  const healthText = vm.runInNewContext(html.slice(html.indexOf("function healthText("),
    html.indexOf("function updateUi(")) + ";healthText");
  assert.equal(healthText({hp: 3, max_hp: 3}), "♥♥♥");
  assert.equal(healthText({hp: 2.5, max_hp: 3}), "♥ 2.5/3");
  assert.equal(healthText({hp: .5, max_hp: 3}), "♥ 0.5/3");
  assert.equal(healthText({hp: 0, max_hp: 3}), "♡♡♡");
});
