const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const html = fs.readFileSync(path.join(__dirname, "..", "static", "index.html"), "utf8");

test("Krios has five phase portraits, a hair layer and a sword label", () => {
  const bodies = vm.runInNewContext(
    "(" + html.match(/const KRIOS_BODIES = (\[[\s\S]*?\n\]);/)[1] + ")", {});
  const hair = html.match(/const KRIOS_HAIR = String\.raw`([\s\S]*?)`\.split/)[1].split("\n");
  assert.equal(bodies.length, 5);
  assert.ok(bodies.every(body => body.length === 18));
  assert.ok(hair.length === 8);
  assert.ok(html.includes("@krios2146"));
  assert.ok(hair.join("\n").includes("~~"));
  assert.ok(html.includes('const KRIOS_SWORD_LABEL = "Z ЛИБЕРАЛОВ";'));
  assert.ok(html.includes("const KRIOS_GUITAR = String.raw`"));
  assert.ok(html.includes("const KRIOS_GUITAR_BLINK = "));
  assert.ok(html.includes("const KRIOS_HEAL_COLOR = "));
  assert.ok(html.includes("const KRIOS_HURT_COLOR = "));
  assert.ok(html.includes('guitar.state === "warning"'));
  assert.ok(html.includes("guitarBlink"));
  assert.ok(html.includes("krios.gifts"));
  assert.ok(html.includes('bruno.heal'));
  assert.ok(html.includes("KRIOS_HEAL_COLOR"));
  assert.ok(html.includes('"#22c55e"'));
  assert.ok(html.includes("KRIOS_SHIELD_COLOR"));
  assert.ok(html.includes("krios.mentor"));
  assert.ok(html.includes("KRIOS_MENTOR"));
  assert.ok(html.includes("100$ ОТ СЕРГЕЯ"));
  assert.ok(html.includes('ult.state === "hop"'));
});

test("the Krios settings category exposes every network field", () => {
  const fields = vm.runInNewContext(
    "(" + html.match(/const SETTING_FIELDS = (\{[\s\S]*?\n});/)[1] + ")", {});
  for (const key of ["krios_hp", "krios_speed", "krios_text_interval", "krios_text_speed",
                     "krios_text_damage", "krios_hair_interval", "krios_hair_warning",
                     "krios_hair_duration", "krios_hair_speed", "krios_hair_radius",
                     "krios_hair_damage", "krios_drone_interval", "krios_drone_speed",
                     "krios_drone_damage", "krios_frenzy_multiplier", "krios_sword_cooldown",
                     "krios_sword_range", "krios_sword_damage",
                     "krios_sword_warning", "krios_sword_speed",
                     "krios_ult_interval", "krios_ult_count", "krios_bruno_interval"]) {
    assert.ok(fields[key], `missing ${key}`);
    assert.ok(html.includes(`id="${fields[key]}"`), `missing input ${fields[key]}`);
  }
  assert.ok(html.includes('data-settings-category="krios"'));
  assert.ok(html.includes('value="krios"'));
  assert.ok(html.includes('id="kriosPresetSelect"'));
  assert.ok(html.includes('id="applyKriosPresetBtn"'));
});

test("the renderer draws hair, chocolate and the sword with their own colours", () => {
  const source = html.slice(html.indexOf("function drawKriosBackdrop("),
                            html.indexOf("// Register one renderer for a new encounter"));
  const calls = [];
  const context = {
    W: 200, H: 60, cw: 8, ch: 16,
    KRIOS_BODY: ["body"], KRIOS_HAIR: ["~~"], KRIOS_SWORD_LABEL: "IQ Z ЛИБЕРАЛОВ",
    KRIOS_HAIR_COLOR: "#f97316", KRIOS_HAIR_LIGHT: "#fdba74", KRIOS_HAIR_SHADOW: "#7c2d12",
    KRIOS_CHOCOLATE: "#5b2c0e", KRIOS_CHOCOLATE_LIGHT: "#7c3f18",
    KRIOS_DRONE: ["drone"], put: (...args) => calls.push(args),
    ctx: {save() {}, restore() {}, fillText() {}, font: "", textAlign: "", textBaseline: "", fillStyle: ""},
  };
  const api = vm.runInNewContext(source + ";({drawKriosChocolate, drawKriosText, drawKriosSword})", context);
  api.drawKriosChocolate({x: 10, y: 10});
  assert.ok(calls.some(call => call[3] === "#5b2c0e"));
  api.drawKriosSword({state: "active", cells: [[50, 30, "/"]], label: "IQ Z ЛИБЕРАЛОВ"},
                     {x: 10, y: 10, w: 27, h: 20});
  assert.ok(calls.some(call => call[3] === "#f87171"));
  assert.ok(html.includes("BOSS_RENDERERS = {"));
  assert.ok(html.includes("krios: (state, color, now) => drawKrios(state.krios, state, color, now)"));
});
