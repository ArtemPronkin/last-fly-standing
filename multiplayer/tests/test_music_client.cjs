const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8");
const source = html.match(/function createBattleMusic\([\s\S]*?\r?\n}\r?\n\/\/ End room music controller\./)[0];
const flush = () => new Promise(resolve => setImmediate(resolve));

function setup(saved = null, tracks = [{url: "/audio/track.mp3", duration: 120}]) {
  const values = new Map(saved === null ? [] : [["lfs-music-volume", saved]]);
  let now = 0;
  const element = () => ({value: "", hidden: false, textContent: "", events: {}, attrs: {},
    addEventListener(name, fn) { this.events[name] = fn; },
    setAttribute(name, value) { this.attrs[name] = value; }});
  const audio = Object.assign(element(), {
    duration: 120, currentTime: 0, paused: true, volume: 1, muted: false,
    mode: "success", playCalls: 0,
    play() {
      this.playCalls++;
      if (this.mode === "blocked") return Promise.reject(Object.assign(new Error(), {name: "NotAllowedError"}));
      this.paused = false;
      if (this.mode === "pending") return new Promise(resolve => { this.release = resolve; });
      return Promise.resolve();
    },
    pause() { this.paused = true; },
    load() { this.currentTime = 0; this.paused = true; },
  });
  const slider = element(), output = element(), resume = element();
  const create = vm.runInNewContext(source + "\n;createBattleMusic", {
    store: {get: (_, key) => values.get(key) ?? null, set: (_, key, value) => values.set(key, value)},
    performance: {now: () => now},
  });
  let catalogCalls = 0;
  const music = create(audio, slider, output, resume, async () => {
    catalogCalls++;
    return typeof tracks === "function" ? tracks() : tracks;
  });
  return {audio, slider, output, resume, values, music, get catalogCalls() { return catalogCalls; },
    advance(ms) { now += ms; }};
}

test("defaults to the minimum nonzero volume and never plays in the lobby", () => {
  const t = setup();
  assert.equal(t.audio.volume, 0.01);
  assert.equal(t.audio.muted, false);
  assert.equal(t.slider.value, 1);
  assert.equal(t.output.textContent, "1%");
  assert.equal(t.audio.playCalls, 0);
  assert.equal(t.audio.loop, false);
});

test("invalid saved preferences fall back to quiet volume", () => {
  for (const value of ["", "bad", "-1", "101", "Infinity"]) assert.equal(setup(value).audio.volume, 0.01);
});

test("plays continuously across room updates and stops and rewinds on game over", async () => {
  const t = setup();
  t.music.sync({playing: true, position: 0}, "ROOM:1");
  await flush();
  assert.equal(t.audio.paused, false);
  t.audio.currentTime = 4;
  t.music.sync({playing: true, position: 4}, "ROOM:1");
  await flush();
  assert.equal(t.audio.playCalls, 1);
  t.music.sync({playing: false, position: 4}, "ROOM:1");
  assert.equal(t.audio.paused, true);
  assert.equal(t.audio.currentTime, 0);
});

test("volume is local, persists, and zero mutes without stopping the room clock", async () => {
  const first = setup(), second = setup();
  first.music.sync({playing: true, position: 3}, "ROOM:1");
  await flush();
  first.slider.value = "40";
  first.slider.events.input();
  assert.equal(first.audio.volume, 0.4);
  assert.equal(first.values.get("lfs-music-volume"), "40");
  assert.equal(second.audio.volume, 0.01);
  first.slider.value = "0";
  first.slider.events.input();
  assert.equal(first.audio.muted, true);
  assert.equal(first.audio.paused, false);
  assert.equal(setup("0").audio.volume, 0);
});

test("late joins and metadata loading seek to the room's looped playback position", async () => {
  const t = setup();
  t.audio.duration = NaN;
  t.music.sync({playing: true, position: 245}, "ROOM:1");
  await flush();
  t.advance(2000);
  t.audio.duration = 120;
  t.audio.events.loadedmetadata();
  assert.equal(t.audio.currentTime, 7);
});

test("new attempt restarts the track but keeps the player's chosen volume", async () => {
  const t = setup("25");
  t.music.sync({playing: true, position: 20}, "ROOM:1");
  await flush();
  assert.equal(t.audio.currentTime, 20);
  t.music.sync({playing: true, position: 0}, "ROOM:2");
  await flush();
  assert.equal(t.audio.currentTime, 0);
  assert.equal(t.audio.volume, 0.25);
  assert.equal(t.audio.playCalls, 2);
});

test("autoplay denial offers a gesture retry without repeatedly calling play", async () => {
  const t = setup();
  t.audio.mode = "blocked";
  t.music.sync({playing: true, position: 4}, "ROOM:1");
  await flush();
  assert.equal(t.resume.hidden, false);
  for (let i = 0; i < 30; i++) t.music.sync({playing: true, position: 4}, "ROOM:1");
  await flush();
  assert.equal(t.audio.playCalls, 1);
  t.audio.mode = "success";
  t.resume.events.click();
  await flush();
  assert.equal(t.audio.paused, false);
  assert.equal(t.resume.hidden, true);
});

test("stopping while play is pending never restarts music after game over", async () => {
  const t = setup();
  t.audio.mode = "pending";
  t.music.sync({playing: true, position: 5}, "ROOM:1");
  await flush();
  t.music.stop();
  t.audio.release();
  await flush();
  assert.equal(t.audio.paused, true);
  assert.equal(t.audio.currentTime, 0);
  t.audio.events.loadedmetadata();
  assert.equal(t.audio.playCalls, 1);
});

test("loop wrapping follows the room position and small timing drift does not seek", async () => {
  const t = setup(null, [{url: "/audio/track.mp3", duration: 10}]);
  t.audio.duration = 10;
  t.music.sync({playing: true, position: 9.8}, "ROOM:1");
  await flush();
  t.audio.currentTime = 0.1;
  t.music.sync({playing: true, position: 10.1}, "ROOM:1");
  assert.ok(Math.abs(t.audio.currentTime - 0.1) < 1e-6);
  t.music.sync({playing: true, position: 13}, "ROOM:1");
  assert.equal(t.audio.currentTime, 3);
});

test("plays every track once per shuffled cycle and keeps the room order shared", async () => {
  const tracks = ["a", "b", "c", "d"].map(name => ({url: `/audio/${name}.mp3`, duration: 10}));
  const first = setup(null, tracks), second = setup(null, tracks);
  const played = [];
  for (let i = 0; i < 8; i++) {
    for (const t of [first, second]) t.music.sync({playing: true, position: i * 10, seed: "shared"}, "ROOM:1");
    await flush();
    assert.equal(first.audio.src, second.audio.src);
    played.push(first.audio.src);
  }
  assert.equal(new Set(played.slice(0, 4)).size, 4);
  assert.equal(new Set(played.slice(4)).size, 4);
  assert.notDeepEqual(played.slice(0, 4), played.slice(4));
  assert.equal(first.catalogCalls, 1);
});

test("ended advances to another track even just before the server duration boundary", async () => {
  const t = setup(null, [{url: "/audio/a.mp3", duration: 10}, {url: "/audio/b.mp3", duration: 10}]);
  t.music.sync({playing: true, position: 0}, "ROOM:1");
  await flush();
  const first = t.audio.src;
  t.audio.paused = true;
  t.audio.events.ended();
  await flush();
  assert.notEqual(t.audio.src, first);
  assert.equal(t.audio.paused, false);
  assert.equal(t.audio.currentTime, 0);
  t.music.sync({playing: true, position: 9.99}, "ROOM:1");
  assert.notEqual(t.audio.src, first);
});

test("empty or unavailable catalog stays silent without repeated requests", async () => {
  for (const tracks of [[], () => Promise.reject(new Error("offline"))]) {
    const t = setup(null, tracks);
    for (let i = 0; i < 30; i++) t.music.sync({playing: true, position: i}, "ROOM:1");
    await flush();
    assert.equal(t.audio.playCalls, 0);
    assert.equal(t.resume.hidden, true);
    assert.equal(t.catalogCalls, 1);
  }
});

test("a catalog response arriving after game over cannot start audio", async () => {
  let finish;
  const t = setup(null, () => new Promise(resolve => { finish = resolve; }));
  t.music.sync({playing: true, position: 0}, "ROOM:1");
  t.music.stop();
  finish([{url: "/audio/a.mp3", duration: 10}]);
  await flush();
  assert.equal(t.audio.playCalls, 0);
});

test("new seed restarts and refreshes the library even with the same attempt number", async () => {
  const t = setup();
  t.music.sync({playing: true, position: 20, seed: "first"}, "ROOM:1");
  await flush();
  t.music.sync({playing: true, position: 0, seed: "second"}, "ROOM:1");
  await flush();
  assert.equal(t.catalogCalls, 2);
  assert.equal(t.audio.currentTime, 0);
});

test("broken tracks are skipped and all broken tracks leave the game silent", async () => {
  const t = setup(null, [{url: "/audio/a.mp3", duration: 10}, {url: "/audio/b.mp3", duration: 10}]);
  t.music.sync({playing: true, position: 0}, "ROOM:1");
  await flush();
  const broken = t.audio.src;
  t.audio.events.error();
  await flush();
  assert.notEqual(t.audio.src, broken);
  t.audio.events.error();
  t.music.sync({playing: true, position: 15}, "ROOM:1");
  await flush();
  assert.equal(t.audio.paused, true);
  assert.equal(t.audio.playCalls, 2);
});

test("a pending play cannot restart audio after the last usable track fails", async () => {
  const t = setup();
  t.audio.mode = "pending";
  t.music.sync({playing: true, position: 0}, "ROOM:1");
  await flush();
  t.audio.events.error();
  t.audio.paused = false; // Simulate a delayed successful play() resolving after the error.
  t.audio.release();
  await flush();
  assert.equal(t.audio.paused, true);
});
