const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8").replace(/\r\n/g, "\n");
const assets = JSON.parse(html.match(/const ZHUKOV = (\{[\s\S]*?\n});/)[1]);
const source = html.slice(html.indexOf("function zhukovLines("), html.indexOf("function frame("));

test("Zhukov keeps supplied portrait, changes embarrassed face and animates legs", () => {
  const {zhukovLines} = vm.runInNewContext(source + ";({zhukovLines})", {ZHUKOV: assets});
  assert.deepEqual(Array.from(zhukovLines({moving: false}, false)), assets.body);
  assert.equal(assets.body.length, 20);
  assert.ok(assets.body.includes(" |     ЖУКОВ    _|| |"));
  const blush = Array.from(zhukovLines({moving: false}, true));
  assert.notEqual(blush[3], assets.body[3]);
  assert.ok(blush[4].includes("///"));
  const first = Array.from(zhukovLines({moving: true, step: 0}, false));
  const second = Array.from(zhukovLines({moving: true, step: 1}, false));
  assert.deepEqual(first.slice(0, 17), assets.body.slice(0, 17));
  assert.notDeepEqual(first.slice(17), second.slice(17));
  assert.ok(first.every(line => line.length <= 22));
});

test("death renders Terminator inscription and hides live boss and book", () => {
  const calls = [];
  const {drawZhukov} = vm.runInNewContext(source + ";({drawZhukov})", {ZHUKOV: assets, put: (...args) => calls.push(args)});
  drawZhukov({hp: 0, x: 10, y: 10}, {questions: [], keyboards: [], book: [[1, 1, "BOOK"]]}, "zhukov_death", "red");
  assert.ok(calls.some(([text]) => text.includes("I will be back")));
  assert.ok(!calls.some(([text]) => text.includes("КИРИЛЛ") || text === "BOOK"));
});

test("questions use server colors and interviews display alternating typing", () => {
  const calls = [];
  const {drawZhukov} = vm.runInNewContext(source + ";({drawZhukov})", {ZHUKOV: assets, put: (...args) => calls.push(args)});
  const state = {questions: [{cells: [[1, 2, "Q"]], hue: 123, reflected: true}], keyboards: [],
    book: [], state: "interview", typing: "sout", blush: false};
  drawZhukov({hp: 1, x: 10, y: 10}, state, "", "white");
  assert.ok(calls.some(([text, , , color]) => text === "Q" && color.includes("123")));
  assert.ok(calls.some(([text]) => text.includes("sout")));
});

test("building has a facade and an overhead label; crate keeps its original look", () => {
  const calls = [];
  const {drawZhukov} = vm.runInNewContext(source + ";({drawZhukov})", {ZHUKOV: assets, put: (...args) => calls.push(args)});
  const state = {questions: [], keyboards: [], book: [], state: "interview", typing: "sout", blush: false,
    obstacles: [{x: 10, y: 5, w: 19, h: 5, style: 0, label: "Skillbox"},
      {x: 50, y: 5, w: 19, h: 5, style: 1, label: "Project Maneger"}]};
  drawZhukov({hp: 1, x: 100, y: 20}, state, "", "white");
  assert.ok(calls.some(([text, x, y]) => text === "+-----------------+" && x === 10 && y === 5));
  assert.ok(calls.some(([text, , y]) => text === "Project Maneger" && y === 4));
  assert.ok(calls.some(([text, x]) => text.includes("[] [] []") && x === 50));
  assert.ok(calls.some(([text, x]) => text.includes("|___|") && x === 50));
});

test("stun stops local prediction even during a previously active dash", () => {
  const movement = html.slice(html.indexOf("function moveFly("), html.indexOf("function mentorLines("));
  const {predictMovement} = vm.runInNewContext(movement + ";({predictMovement})", {W: 200, H: 60, FLY_W: 7, FLY_H: 4});
  const result = predictMovement({x: 40, y: 20}, {stunned: true, dash_remaining: .5, dash_vx: 100, dash_vy: 0}, 1, 1, .5, 0, 38);
  assert.equal(result.x, 40);
  assert.equal(result.y, 20);
});
