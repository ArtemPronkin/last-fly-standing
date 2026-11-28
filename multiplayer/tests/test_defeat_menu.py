import random
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from app import ROOMS, app


def defeated():
    game = g.Game(random.Random(4))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    guest = game.add_player("Guest")
    game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.boss_hp = 151
    game.bruno_active = True
    game.arrows = [g.Arrow(0, 0, 20)]
    game.balls = [g.Ball(0, 0, 10, 0, 0)]
    for p in (host, guest):
        game._eliminate(p, "down")
    game._resolve_round()
    return game, host, guest


def test_defeat_stops_arena_and_never_restarts_automatically():
    game, host, guest = defeated()
    assert game.phase == g.ROUND_OVER and game.timer == 0
    assert game.message == "All flies are down!"
    assert not game.arrows and not game.balls and not game.bruno_active
    arena = (game.man_x, game.man_y, game.elapsed, game.boss_hp, game.round)
    for _ in range(1000):
        game.tick(1)
    assert game.phase == g.ROUND_OVER and not host.alive and not guest.alive
    assert (game.man_x, game.man_y, game.elapsed, game.boss_hp, game.round) == arena
    assert not game.attack(host.id, g.W / 2, g.H / 2)


def test_only_host_can_change_settings_and_restart_after_defeat():
    game, host, guest = defeated()
    assert game.update_settings(guest.id, {"player_hp": 7}) == "host_only"
    assert not game.start(guest.id)
    assert game.update_settings(host.id, {"player_hp": 7, "boss_hp": 100,
                                          "bruno_hp": 5, "mouth_damage": 2}) is None
    assert game.phase == g.ROUND_OVER and host.hp == guest.hp == 0
    assert game.snapshot()["boss"]["hp"] <= game.snapshot()["boss"]["max_hp"]
    assert game.start(host.id)
    assert game.phase == g.COUNTDOWN and game.round == 2
    assert host.hp == guest.hp == 7 and host.alive and guest.alive
    assert game.boss_hp == 200 and game.bruno_hp == 10 and not game.bruno_summoned
    assert game.settings.mouth_damage == 2
    game.tick(g.COUNTDOWN_SECONDS)
    assert game.phase == g.PLAYING


def test_new_host_can_start_after_original_host_leaves_defeat_menu():
    game, host, guest = defeated()
    game.disconnect(host.id)
    assert game.host_id == guest.id
    assert not game.start(host.id)
    assert game.update_settings(guest.id, {"player_hp": 4}) is None
    assert game.start(guest.id)
    assert game.phase == g.COUNTDOWN and guest.hp == 4
    assert host.id not in game.players


def receive_until(ws, predicate):
    for _ in range(120):
        message = ws.receive_json()
        if predicate(message):
            return message
    raise AssertionError("Expected WebSocket state was not received")


def test_websocket_defeat_menu_accepts_settings_and_manual_start():
    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as ws:
            ws.send_json({"t": "join", "name": "Host"})
            host = ws.receive_json()
            ws.send_json({"t": "start"})
            receive_until(ws, lambda m: m.get("phase") == g.COUNTDOWN)
            game = ROOMS[code].game
            game._eliminate(game.players[host["id"]], "down")
            state = receive_until(ws, lambda m: m.get("phase") == g.ROUND_OVER)
            assert state["timer"] == 0
            ws.send_json({"t": "settings", "settings": {"player_hp": 6}})
            result = receive_until(ws, lambda m: m["t"] == "settings_result")
            assert result["ok"]
            state = receive_until(ws, lambda m: m.get("phase") == g.ROUND_OVER and m["settings"]["player_hp"] == 6)
            assert not state["players"][0]["alive"]
            ws.send_json({"t": "start"})
            state = receive_until(ws, lambda m: m.get("phase") == g.COUNTDOWN)
            assert state["round"] == 2 and state["players"][0]["hp"] == 6
        ROOMS[code].task.cancel()
