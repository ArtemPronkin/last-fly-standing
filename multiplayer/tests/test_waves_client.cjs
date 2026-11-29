const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8").replace(/\r\n/g, "\n");

function setup() {
  const elements = {};
  const element = () => ({textContent: "", hidden: false, style: {}, options: [], children: [],
    setAttribute() {}, append(...children) { this.children.push(...children); }, classList: {toggle() {}},
    replaceChildren(...children) { this.options = this.children = children; }});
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
    playerColor: () => "green", updateClassUi() {}, closeSettings() {}, SETTING_FIELDS: {boss_type: "settingBossType"}});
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

test("Zhukov death scene promises upgrade selection in endless mode", () => {
  const {state, $, update} = setup();
  state.boss.type = "zhukov"; state.boss.name = "Кирилл Жуков";
  state.zhukov = {state: "vu"}; state.phase = "cutscene"; state.scene = "zhukov_death"; state.message = "";
  update();
  assert.match($("status").textContent, /Выбор улучшений через 3с/);
  state.settings.boss_type = "zhukov";
  update();
  assert.match($("status").textContent, /Конец боя через 3с/);
});

test("VU intro pauses the controls and the resumed fight keeps the phase title in the HUD", () => {
  const {state, $, update} = setup();
  state.boss.type = "zhukov"; state.boss.name = "Кирилл Жуков";
  state.zhukov = {state: "interview"}; state.phase = "cutscene";
  state.scene = "zhukov_vu_intro"; state.message = "I will be back";
  update();
  assert.match($("status").textContent, /Выход на ВУ · Бой на паузе/);
  assert.equal($("banner").textContent, "I will be back");
  state.zhukov.state = "vu"; state.phase = "playing"; state.scene = "";
  state.players[0].alive = true;
  update();
  assert.match($("bossName").textContent, /Выход на ВУ/);
  assert.match($("status").textContent, /Молния обезвреживает кокосы/);
  assert.equal($("banner").hidden, true);
});

test("defeat shows both server rankings, marks self and clears the panel for a new match", () => {
  const {state, $, update} = setup();
  const first = {id: 1, name: "Fly", color: 0, damage: 14, survival_time: 65.34};
  const second = {id: 2, name: "<img>Guest", color: 1, damage: 9, survival_time: 125.1};
  state.phase = "round_over";
  state.match_results = {waves_cleared: 4, damage_ranking: [first, second], survival_ranking: [second, first]};
  update();
  assert.equal($("matchResults").hidden, false);
  assert.equal($("resultsWaves").textContent, "4");
  const damage = $("damageRanking").children, survival = $("survivalRanking").children;
  assert.deepEqual(damage[0].children.map(el => el.textContent), ["1", "Fly (вы)", "14"]);
  assert.equal(damage[0].className, "ranking-me");
  assert.equal(damage[1].children[1].textContent, "<img>Guest");
  assert.deepEqual(survival[0].children.map(el => el.textContent), ["1", "<img>Guest", "2:05.1"]);
  assert.equal(survival[1].children[2].textContent, "1:05.3");
  update();
  assert.equal($("damageRanking").children, damage, "unchanged snapshots keep the table DOM");
  state.phase = "countdown"; state.match_results = null;
  update();
  assert.equal($("matchResults").hidden, true);
});
