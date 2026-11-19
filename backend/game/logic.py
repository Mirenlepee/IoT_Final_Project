"""Game logic of Nature Guess: scoring, Nature Whisperer bonus, streaks and difficulty.

Pure Python with no I/O (no sensors, no database, no clock), so the same code
can be used by the REST API and by the station, and tested without hardware.
The rules implemented here are specified in ``docs/game-design.md`` (#4).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum


class Quantity(str, Enum):
    """Physical quantity measured by the station; each one has its own tolerance."""

    LIGHT = "light"
    TEMPERATURE = "temperature"
    HUMIDITY = "humidity"
    DISTANCE = "distance"


class Question(str, Enum):
    """A question the player can be asked.

    Both distance questions measure the same quantity (and share its tolerance),
    but they are different questions: in the second one the player moves.
    """

    LIGHT = "light"
    TEMPERATURE = "temperature"
    HUMIDITY = "humidity"
    DISTANCE_OBJECT = "distance_object"
    DISTANCE_YOU = "distance_you"

    @property
    def quantity(self) -> Quantity:
        """The quantity that answers this question."""
        if self in (Question.DISTANCE_OBJECT, Question.DISTANCE_YOU):
            return Quantity.DISTANCE
        return Quantity(self.value)


class Difficulty(str, Enum):
    """Difficulty level chosen by the player at the start of a session."""

    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"


class InvalidGuessError(ValueError):
    """The guess is outside the valid range or not on the input step.

    The API turns this into a ``422`` and the player is asked again; an invalid
    guess is never scored.
    """


@dataclass(frozen=True)
class Tolerance:
    """Error at which a guess scores 0 (at half of it, the guess scores 50).

    ``absolute`` is in the unit of the quantity. ``relative`` is a fraction of the
    real value, with ``floor`` as a minimum so the tolerance is never 0 (light is
    0 lux at night, and dividing by 0 would crash).
    """

    absolute: float | None = None
    relative: float | None = None
    floor: float = 0.0

    def __post_init__(self) -> None:
        if (self.absolute is None) == (self.relative is None):
            raise ValueError("a tolerance is either absolute or relative, not both")
        if self.relative is not None and self.floor <= 0:
            raise ValueError("a relative tolerance needs a positive floor")

    def value_for(self, actual: float) -> float:
        """Tolerance in the unit of the quantity, before the difficulty factor."""
        if self.absolute is not None:
            return self.absolute
        return max(self.relative * abs(actual), self.floor)


@dataclass(frozen=True)
class InputRange:
    """Valid range and step of a guess, as shown in the UI."""

    minimum: float
    maximum: float
    step: float


@dataclass(frozen=True)
class LevelRules:
    """What changes between difficulty levels."""

    tolerance_factor: float
    questions: tuple[Question, ...]
    hints: bool
    # Questions that are always asked last instead of being shuffled.
    fixed_last: tuple[Question, ...] = ()


@dataclass(frozen=True)
class GameConfig:
    """Every tunable number of the game, with the values of the game design.

    The tolerances are a first proposal and will be revisited with the real
    sensor data, so they are configuration rather than constants in the code.
    """

    tolerances: dict[Quantity, Tolerance] = field(
        default_factory=lambda: {
            Quantity.TEMPERATURE: Tolerance(absolute=2.0),
            Quantity.HUMIDITY: Tolerance(absolute=10.0),
            Quantity.LIGHT: Tolerance(relative=0.30, floor=10.0),
            Quantity.DISTANCE: Tolerance(absolute=20.0),
        }
    )
    input_ranges: dict[Quantity, InputRange] = field(
        default_factory=lambda: {
            Quantity.LIGHT: InputRange(0, 100_000, 1),
            Quantity.TEMPERATURE: InputRange(-20, 50, 0.5),
            Quantity.HUMIDITY: InputRange(0, 100, 1),
            Quantity.DISTANCE: InputRange(0, 400, 1),
        }
    )
    levels: dict[Difficulty, LevelRules] = field(
        default_factory=lambda: {
            Difficulty.EASY: LevelRules(
                tolerance_factor=1.5,
                # Humidity is skipped: it is the least intuitive quantity.
                questions=(Question.LIGHT, Question.TEMPERATURE, Question.DISTANCE_OBJECT),
                hints=True,
            ),
            Difficulty.NORMAL: LevelRules(
                tolerance_factor=1.0,
                questions=(
                    Question.LIGHT,
                    Question.TEMPERATURE,
                    Question.HUMIDITY,
                    Question.DISTANCE_OBJECT,
                ),
                hints=False,
            ),
            Difficulty.HARD: LevelRules(
                tolerance_factor=0.75,
                questions=(
                    Question.LIGHT,
                    Question.TEMPERATURE,
                    Question.HUMIDITY,
                    Question.DISTANCE_OBJECT,
                    Question.DISTANCE_YOU,
                ),
                hints=False,
                fixed_last=(Question.DISTANCE_YOU,),
            ),
        }
    )
    hit_threshold: int = 50
    whisperer_threshold: int = 90
    whisperer_bonus: int = 20
    # (minimum streak, multiplier), checked from the highest streak down.
    streak_multipliers: tuple[tuple[int, float], ...] = ((5, 1.5), (3, 1.2))


DEFAULT_CONFIG = GameConfig()


def round_half_up(value: float) -> int:
    """Round to the nearest integer, with halves going up (130.5 -> 131).

    Python's built-in ``round`` rounds halves to the nearest even number
    (``round(130.5) == 130``), which is not what the game design specifies.
    Rounding to 9 decimals first removes binary noise such as 130.49999999999997.
    """
    return int(Decimal(repr(round(value, 9))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def validate_guess(question: Question, guess: float, config: GameConfig = DEFAULT_CONFIG) -> None:
    """Raise ``InvalidGuessError`` if the guess is out of range or not on the step."""
    allowed = config.input_ranges[question.quantity]
    if isinstance(guess, bool) or not isinstance(guess, (int, float)):
        raise InvalidGuessError(f"{question.value}: the guess must be a number")
    if guess != guess or not allowed.minimum <= guess <= allowed.maximum:  # NaN != NaN
        raise InvalidGuessError(
            f"{question.value}: the guess must be between {allowed.minimum} and {allowed.maximum}"
        )
    steps = guess / allowed.step
    if abs(steps - round(steps)) > 1e-9:
        raise InvalidGuessError(f"{question.value}: the guess must be a multiple of {allowed.step}")


def tolerance(
    question: Question,
    actual: float,
    difficulty: Difficulty = Difficulty.NORMAL,
    config: GameConfig = DEFAULT_CONFIG,
) -> float:
    """Tolerance for this question and real value, scaled by the difficulty.

    The factor scales the whole tolerance, including the light floor.
    """
    base = config.tolerances[question.quantity].value_for(actual)
    return base * config.levels[difficulty].tolerance_factor


def base_score(
    question: Question,
    guess: float,
    actual: float,
    difficulty: Difficulty = Difficulty.NORMAL,
    config: GameConfig = DEFAULT_CONFIG,
) -> int:
    """Score of a single guess, from 0 to 100: ``100 × max(0, 1 − error / tolerance)``.

    Raises ``InvalidGuessError`` if the guess is not a valid input.
    """
    validate_guess(question, guess, config)
    error = abs(guess - actual)
    allowed = tolerance(question, actual, difficulty, config)
    return round_half_up(100 * max(0.0, 1 - error / allowed))


def streak_multiplier(streak: int, config: GameConfig = DEFAULT_CONFIG) -> float:
    """Multiplier for a round, given the streak after that round."""
    for minimum, multiplier in config.streak_multipliers:
        if streak >= minimum:
            return multiplier
    return 1.0


@dataclass(frozen=True)
class RoundResult:
    """Everything the UI shows after the reveal of one round."""

    question: Question
    guess: float
    actual: float | None
    void: bool
    base_score: int
    hit: bool
    whisperer: bool
    streak: int
    multiplier: float
    bonus: int
    points: int


class GameSession:
    """One player, one spot, one difficulty level: a fixed list of rounds.

    The session only keeps the game state. Reading the sensors, storing the
    result and timing out abandoned sessions are done by whoever uses it.
    """

    def __init__(
        self,
        difficulty: Difficulty = Difficulty.NORMAL,
        config: GameConfig = DEFAULT_CONFIG,
        rng: random.Random | None = None,
        order: list[Question] | None = None,
    ) -> None:
        """Start a session; the question order is drawn now.

        ``order`` fixes the question order instead of drawing it (to resume a
        stored session, or in tests). It must contain exactly the level's
        questions, with the fixed ones at the end.
        """
        self.difficulty = difficulty
        self.config = config
        self.rules = config.levels[difficulty]
        if order is None:
            self.questions = self._draw_questions(rng or random.Random())
        else:
            self._check_order(order)
            self.questions = list(order)
        self.rounds: list[RoundResult] = []
        self.streak = 0
        self.best_streak = 0
        self.total = 0

    def _draw_questions(self, rng: random.Random) -> list[Question]:
        """Shuffle the level's questions, keeping the fixed ones at the end.

        Each question is asked once: light, temperature and humidity barely
        change in a few minutes, so a repeated question would give the answer away.
        """
        shuffled = [q for q in self.rules.questions if q not in self.rules.fixed_last]
        rng.shuffle(shuffled)
        return shuffled + list(self.rules.fixed_last)

    def _check_order(self, order: list[Question]) -> None:
        """Reject an order that does not follow the level's rules."""
        fixed = list(self.rules.fixed_last)
        if sorted(order) != sorted(self.rules.questions) or (
            fixed and order[-len(fixed):] != fixed
        ):
            raise ValueError(f"invalid question order for {self.difficulty.value}: {order}")

    @property
    def current_question(self) -> Question | None:
        """The question to ask now, or ``None`` when the session is finished."""
        if self.finished:
            return None
        return self.questions[len(self.rounds)]

    @property
    def finished(self) -> bool:
        return len(self.rounds) == len(self.questions)

    @property
    def whisperer_count(self) -> int:
        return sum(r.whisperer for r in self.rounds)

    @property
    def hints(self) -> bool:
        return self.rules.hints

    def play(self, guess: float, actual: float | None) -> RoundResult:
        """Score the guess for the current question and move to the next one.

        ``actual`` is ``None`` when the station could not get a valid reading:
        the round is void, scores nothing and leaves the streak unchanged.
        Raises ``InvalidGuessError`` (without consuming the round) for an invalid
        guess, and ``RuntimeError`` if the session is already finished.
        """
        question = self.current_question
        if question is None:
            raise RuntimeError("the session is already finished")
        validate_guess(question, guess, self.config)

        if actual is None:
            result = RoundResult(
                question=question, guess=guess, actual=None, void=True, base_score=0,
                hit=False, whisperer=False, streak=self.streak, multiplier=1.0,
                bonus=0, points=0,
            )
        else:
            score = base_score(question, guess, actual, self.difficulty, self.config)
            hit = score >= self.config.hit_threshold
            self.streak = self.streak + 1 if hit else 0
            self.best_streak = max(self.best_streak, self.streak)
            multiplier = streak_multiplier(self.streak, self.config)
            whisperer = score >= self.config.whisperer_threshold
            # The bonus is a fixed amount: the streak multiplier does not apply to it.
            bonus = self.config.whisperer_bonus if whisperer else 0
            points = round_half_up(score * multiplier) + bonus
            self.total += points
            result = RoundResult(
                question=question, guess=guess, actual=actual, void=False,
                base_score=score, hit=hit, whisperer=whisperer, streak=self.streak,
                multiplier=multiplier, bonus=bonus, points=points,
            )

        self.rounds.append(result)
        return result


def max_session_total(difficulty: Difficulty, config: GameConfig = DEFAULT_CONFIG) -> int:
    """Highest total a session can reach at this level (every guess perfect)."""
    rounds = len(config.levels[difficulty].questions)
    return sum(
        round_half_up(100 * streak_multiplier(streak, config)) + config.whisperer_bonus
        for streak in range(1, rounds + 1)
    )
