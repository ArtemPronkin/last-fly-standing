def choose_rewards(game):
    """Advance a wave through real server choices without changing health limits."""
    for player in game.connected():
        for rarity, cards in list(player.reward_offers.items()):
            if rarity not in player.reward_choices:
                card = next(key for key in cards if key not in ("tough_fly", "energy_reserve"))
                assert game.choose_reward(player.id, game.waves_cleared, rarity, card) is None
