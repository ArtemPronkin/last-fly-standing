"""Encounter strategies and a shuffled rotation, independent of room/network code."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from krios import JUMP_INTERVAL

if TYPE_CHECKING:
    import random
    from game import Game


@dataclass(frozen=True)
class Encounter:
    name: str
    size: tuple[int, int]
    hp_setting: str
    tick_method: str
    finish_without_players: bool = False

    def reset(self, game: Game) -> None:
        """Initialize extra state when this encounter is selected for a wave."""
        pass

    def tick(self, game: Game, dt: float) -> None:
        getattr(game, self.tick_method)(dt)

    def tick_scene(self, game: Game, dt: float) -> bool:
        """Handle a custom cutscene; false delegates to the shared scenes."""
        return False

    def contact(self, game: Game, player) -> None:
        pass

    def step_limit(self, game: Game, step: float) -> float:
        return step

    def on_hit(self, game: Game) -> None:
        pass

    def pending_defeat(self, game: Game) -> bool:
        """Return true while this encounter still has a phase or ending to play."""
        return False


class TimurEncounter(Encounter):
    def contact(self, game: Game, player) -> None:
        game._timur_mouth_contact(player)

    def on_hit(self, game: Game) -> None:
        if not game.final_phase and not game.bruno_summoned and 0 < game.boss_hp <= game.boss_max_hp / 2:
            game.bruno_summoned = True
            game._begin_scene("bruno_intro")

    def pending_defeat(self, game: Game) -> bool:
        if game.turnstiles_active and not game.final_phase and game.alive():
            game._begin_absorption()
            return True
        return game.scene == "turnstile_absorb" or game.bruno_active


class MentorEncounter(Encounter):
    def step_limit(self, game: Game, step: float) -> float:
        game._prepare_mentor_attacks()
        return min(step, 1 / 30, game.mentor_beam_timer, game.mentor_torpedo_timer)

    def on_hit(self, game: Game) -> None:
        game._mentor_health_bursts()


class KriosEncounter(Encounter):
    def reset(self, game: Game) -> None:
        game.krios_phase = 1
        game.krios_chocolate = False
        game._stop_krios_attacks()
        game.krios_text_timer = .6
        game.krios_ult_timer = game.settings.krios_ult_interval
        game.krios_bruno_timer = game.settings.krios_bruno_interval
        game.krios_jump_timer = JUMP_INTERVAL
        game.krios_hair_timer = game.settings.krios_hair_interval

    def tick(self, game: Game, dt: float) -> None:
        game._tick_krios(dt)

    def step_limit(self, game: Game, step: float) -> float:
        return game._krios_step_limit(step)

    def on_hit(self, game: Game) -> None:
        game._advance_krios_phase()

    def tick_scene(self, game: Game, dt: float) -> bool:
        return game._tick_krios_scene(dt)


class ZhukovEncounter(Encounter):
    def tick_scene(self, game: Game, dt: float) -> bool:
        game._tick_zhukov_scene(dt)
        return True

    def step_limit(self, game: Game, step: float) -> float:
        step = min(step, 1 / 30, max(1e-9, game.zhukov_question_timer))
        if game.zhukov_state == "vu":
            return game._zhukov_vu_step_limit(step)
        step = min(step, max(1e-9, game.zhukov_stage_timer))
        return min(step, game.zhukov_book_timer) if game.zhukov_book_timer > 1e-9 else step

    def on_hit(self, game: Game) -> None:
        if game.boss_hp <= 0:
            game._resolve_round()

    def pending_defeat(self, game: Game) -> bool:
        if not game.zhukov_dead:
            game.zhukov_dead = True
            game._stop_zhukov_attacks()
            game._begin_scene("zhukov_death")
        return True


@dataclass
class WaveRotation:
    """Each registered encounter appears once per shuffled cycle."""
    remaining: list[str] = field(default_factory=list)

    def next(self, rng: random.Random, encounters: dict[str, Encounter]) -> str:
        if not self.remaining:
            self.remaining = list(encounters)
            rng.shuffle(self.remaining)
        return self.remaining.pop()
