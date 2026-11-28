const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8");
const source = html.slice(html.indexOf("function moveFly("), html.indexOf("function frame("));
const {moveFly, predictMovement} = vm.runInNewContext(source + ";({moveFly, predictMovement})", {
  W: 200, H: 60, FLY_W: 7, FLY_H: 4,
});

test("prediction uses room speed and keeps vertical and diagonal movement aligned with server", () => {
  for (const speed of [1, 38, 76, 200]) {
    for (const [dx, dy] of [[1, 0], [0, 1], [1, 1]]) {
      const pos = moveFly({x: 50, y: 40}, dx, dy, .1, speed);
      assert.equal(pos.x, 50 + dx * speed * .1);
      assert.equal(pos.y, 40 + dy * speed * .05);
    }
  }
});

test("movement with a custom speed clamps to arena edges", () => {
  const pos = moveFly({x: 190, y: 55}, 1, 1, 1, 200);
  assert.equal(pos.x, 193);
  assert.equal(pos.y, 56);
});

test("dash prediction keeps dash velocity then resumes configured player speed", () => {
  const player = {dash_remaining: .25, dash_vx: 60, dash_vy: 0};
  const pos = predictMovement({x: 10, y: 15}, player, 1, 0, .5, 0, 76);
  assert.equal(pos.x, 44);
  assert.equal(pos.y, 15);
  const later = predictMovement({x: 10, y: 15}, player, 1, 0, .5, .1, 76);
  assert.ok(Math.abs(later.x - 45.6) < 1e-6);
});
