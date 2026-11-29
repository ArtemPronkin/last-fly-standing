# Спецификации проекта

Документы описывают реализацию на 29 ноября 2026 года, включая классы мух, финал с двумя
боссами, бесконечные волны и пятифазного `@krios2146`. Это исходный контекст для дальнейших изменений; обновляй затронутые
разделы при изменении кода. Нереализованные идеи нужно явно помечать отдельно.

| Задача | Что прочитать | Основной код |
|---|---|---|
| Волны, счётчик, добавление босса | [waves.md](waves.md), [architecture.md](architecture.md) | `encounters.py`, `ENCOUNTERS`, `Game._begin_wave()` |
| Послематчевые рейтинги урона и выживания | [statistics.md](statistics.md), [waves.md](waves.md) | `Game.match_results`, `Game._damage_boss()`, `renderMatchResults()` |
| Классы, пассивки, Q/E, выбор персонажа | [classes.md](classes.md), [architecture.md](architecture.md) | `fly_classes.py`, `Game`, клиентская панель навыков |
| Карточки между волнами, стаки и личные характеристики | [progression.md](progression.md), [waves.md](waves.md) | `progression.py`, `Game`, экран карточек |
| Новая атака, фаза, движение или урон | [gameplay.md](gameplay.md) | `multiplayer/game.py` |
| Сердечки, лазеры игрока, ядерка и новые улучшения | [pickups.md](pickups.md), [settings.md](settings.md) | `pickups.py`, `UPGRADES`, `Game._damage_boss()` |
| IT MENTOR, тройные лучи и торпеды | [mentor.md](mentor.md) | `Game._tick_mentor()`, `Torpedo`, клиентский `MENTOR` |
| Кирилл Жуков, стан, вопросы, смена состояний | [zhukov.md](zhukov.md) | `Game._tick_zhukov()`, `zhukov.py`, `java-core-questions.txt` |
| @krios2146: пять фаз, ульты, снаряды, меч | [krios.md](krios.md) | `Game._tick_krios()`, `krios.py` |
| Баланс или настройка комнаты | [settings.md](settings.md) | `RoomSettings`, `SETTING_FIELDS` |
| Комнаты, WebSocket, snapshot | [architecture.md](architecture.md) | `multiplayer/app.py`, `Game.snapshot()` |
| Плейлист и локальная музыка | [architecture.md](architecture.md) | `multiplayer/music.py`, `createBattleMusic()`, `music/` |
| Локальный запуск и проверки | [development.md](development.md) | `multiplayer/tests/` |
| Обновление продакшена | [deployment.md](deployment.md) | Compose, Docker, Caddy |

Общие инструкции агенту находятся в [корневом AGENTS.md](../AGENTS.md).
Пользовательский запрос задаёт новое желаемое поведение; при его реализации
обновляй спецификацию, а не сохраняй устаревший пункт любой ценой.
