# backend/

REST API (with OpenAPI documentation), game logic (questions, scoring, streaks)
and the SQLite data-access layer for players, spots, rounds and scores.

## Game logic

[`game/`](game/) holds the game rules from
[`docs/game-design.md`](../docs/game-design.md): scoring, Nature Whisperer bonus,
streaks and difficulty levels. It is pure Python with no I/O, so the API and the
station can both use it and it can be tested without hardware.

```python
from game import Difficulty, GameSession

session = GameSession(Difficulty.NORMAL)
question = session.current_question          # e.g. Question.TEMPERATURE
result = session.play(guess=19.0, actual=18.0)
result.points, session.total, session.streak
```

## Tests

From `backend/`:

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows; on Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```
