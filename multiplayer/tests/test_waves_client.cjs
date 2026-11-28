const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8").replace(/\r\n/g, "\n");

function setup() {
  const elements = {};
  const element = () => ({textContent: "", hidden: false, style: {}, options: [],
    setAttribute() {}, append() {}, classList: {toggle() {}},
    replaceChildren(...children) { this.options = children; }});
  const $ = id => elements[id] ||= element();
  $("settingsForm").hidden = true;
  const state = {phase: "playing", wave: 5, waves_cleared: 4, host: 1, timer: 3,
    boss: {type: "mentor", name: "IT MENTOR", hp: 5, max_hp: 10},
    bruno: {active: false, laser: {}}, mentor: {beam: {state: "cooldown", timer: 3}},
    encounters: [{id: "mentor", name: "IT MENTOR"}, {id: "new_boss", name: "New boss"}],
    players: [{id: 1, name: "Fly", alive: true, connected: true, hp: 3, max_hp: 3, stamina: 100, max_stamina: 100}],
    settings: {boss_type: "waves", wave_boss_hp_growth: 20, player_hp: 3, attack_cooldown: .5}};
  const context = vm.createContext({state, myId: 1, settingsPending: false, $,
    document: {createElement: element, querySelectorAll: () => []},
    playerColor: () => "green", closeSettings() {}, SETTING_FIELDS: {boss_type: "settingBossType"}});
  const update = vm.runInContext(html.slice(html.indexOf("function healthText("), html.indexOf("function resize(")) + ";updateUi", context);
  return {state, $, update};
}

test("HUD, defeat menu and fresh match show current and completed waves", () => {
  const {state, $, update} = setup();
  update();
  assert.equal($("roundLabel").textContent, "Волна 5 · Пройдено 4");
  assert.equal($("bossName").textContent, "IT MENTOR");
  assert.match($("settingsSummary").textContent, /\+20% за каждую следующую волну/);
  state.phase = "round_over";
  update();
  assert.match($("lobbyText").textContent, /Волна 5 · Пройдено волн: 4/);
  assert.equal($("lobby").hidden, false);
  state.phase = "countdown"; state.wave = 1; state.waves_cleared = 0;
  update();
  assert.equal($("roundLabel").textContent, "Волна 1 · Пройдено 0");
  assert.equal($("count").textContent, "Волна 1 · 3");
  assert.equal($("lobby").hidden, true);
});

test("catalog supplies new training options and spectator waits for next wave", () => {
  const {state, $, update} = setup();
  state.players[0].alive = false;
  update();
  assert.deepEqual(Array.from($("settingBossType").options, o => o.value), ["waves", "mentor", "new_boss"]);
  assert.equal($("settingBossType").value, "waves");
  assert.match($("status").textContent, /Возрождение в следующей волне/);
  state.phase = "countdown"; state.players[0].alive = true;
  update();
  assert.equal($("count").hidden, false);
  assert.equal($("settingBossType").disabled, true);
  state.phase = "playing";
  update();
  assert.equal($("count").hidden, true);
});

test("Zhukov death scene promises next wave in endless mode", () => {
  const {state, $, update} = setup();
  state.boss.type = "zhukov"; state.boss.name = "Кирилл Жуков";
  state.zhukov = {}; state.phase = "cutscene"; state.scene = "zhukov_death"; state.message = "I will be back";
  update();
  assert.match($("status").textContent, /Следующая волна через 3с/);
  state.settings.boss_type = "zhukov";
  update();
  assert.match($("status").textContent, /Конец боя через 3с/);
});
