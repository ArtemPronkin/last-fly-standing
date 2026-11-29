const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8").replace(/\r\n/g, "\n");

function setup() {
  const elements = {}, messages = [];
  const element = () => ({children: [], dataset: {}, attributes: {}, listeners: {}, textContent: "",
    append(...items) { this.children.push(...items); }, replaceChildren(...items) { this.children = items; },
    setAttribute(key, value) { this.attributes[key] = value; },
    addEventListener(key, callback) { this.listeners[key] = callback; }});
  const $ = id => elements[id] ||= element();
  const card = {id: "quick_feet", name: "Быстрые лапки", description: "+8% к частоте стрельбы.", stacks: 2,
    stats: [{label: "Скорость атаки", current: 2.3328, after: 2.519424, unit: "выстрела / сек"}]};
  const me = {rewards: {wave: 2, waiting: ["Fly", "Друг"], groups: [
    {rarity: "common", selected: null, cards: [card, {...card, id: "heavy_caliber"}, {...card, id: "ballistics"}]},
    {rarity: "rare", selected: null, cards: [{...card, id: "long_run"}, {...card, id: "extra_tank"}, {...card, id: "overclocked_reactor"}]}]}};
  const state = {phase: "upgrading", round: 1, waves_cleared: 2};
  const context = vm.createContext({state, $, document: {createElement: element},
    send: message => {messages.push(message); return true;}});
  vm.runInContext(html.slice(html.indexOf("function updateRewardsUi("), html.indexOf("function updateUi(")), context);
  return {state, me, $, messages, render: () => context.updateRewardsUi(me)};
}

test("six cards show permanent before/after stats, rarity and stack count", () => {
  const t = setup(); t.render();
  assert.equal(t.$("rewardPanel").hidden, false);
  assert.match(t.$("rewardTitle").textContent, /Волна 2/);
  const groups = t.$("rewardGroups").children;
  assert.equal(groups.length, 2);
  assert.match(groups[0].children[0].textContent, /СЕРЫЕ/);
  assert.match(groups[1].children[0].textContent, /СИНИЕ/);
  assert.equal(groups[0].children[1].children.length, 3);
  const card = groups[0].children[1].children[0];
  assert.match(card.children[2].textContent, /Уже выбрано: 2 · Уровень 3/);
  assert.match(card.children[3].textContent, /Сейчас: 2,33 выстрела/);
  assert.match(card.children[3].children[0].textContent, /После выбора: 2,52/);
  t.render();
  assert.equal(t.$("rewardGroups").children[0], groups[0], "snapshots keep focus and scroll stable");
});

test("selection sends only intention and locks repeated clicks until server response", () => {
  const t = setup(); t.render();
  const cards = t.$("rewardGroups").children[0].children[1].children;
  cards[0].listeners.click(); cards[1].listeners.click();
  assert.deepEqual(JSON.parse(JSON.stringify(t.messages)), [{t: "choose_reward", wave: 2, rarity: "common", card_id: "quick_feet"}]);
  assert.equal(t.me.rewards.groups[0].selected, null);
  assert.ok(cards.every(card => card.disabled));
  t.$("rewardGroups").dataset.pending = "";
  t.me.rewards.groups[0].selected = "quick_feet";
  t.render();
  const chosen = t.$("rewardGroups").children[0].children[1].children[0];
  assert.equal(chosen.attributes["aria-pressed"], "true");
  assert.equal(chosen.disabled, true);
  assert.equal(t.$("rewardGroups").children[1].children[1].children[0].disabled, false);
});

test("ready player waits for team, new spectator waits without cards, resume hides panel", () => {
  const t = setup();
  t.me.rewards.groups.forEach(group => group.selected = group.cards[0].id);
  t.me.rewards.waiting = ["Друг"]; t.render();
  assert.match(t.$("rewardMessage").textContent, /Вы готовы. Ожидаем: Друг/);
  t.me.rewards.groups = []; t.render();
  assert.match(t.$("rewardMessage").textContent, /присоединились между волнами/);
  for (const phase of ["countdown", "playing", "cutscene", "round_over"]) {
    t.state.phase = phase; t.render();
    assert.equal(t.$("rewardPanel").hidden, true);
  }
});

test("stale buttons cannot choose outside upgrade phase and names remain text", () => {
  const t = setup();
  t.me.rewards.groups[0].cards[0].name = "<img src=x onerror=alert(1)>";
  t.render();
  const card = t.$("rewardGroups").children[0].children[1].children[0];
  assert.equal(card.children[0].textContent, "<img src=x onerror=alert(1)>");
  t.state.phase = "playing"; card.listeners.click();
  assert.equal(t.messages.length, 0);
});
