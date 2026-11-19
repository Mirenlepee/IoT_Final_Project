"""Tests of the game logic, built from the worked examples of docs/game-design.md (#4)."""

import math
import random

import pytest

from game import (
    DEFAULT_CONFIG,
    Difficulty,
    GameConfig,
    GameSession,
    InvalidGuessError,
    Quantity,
    Question,
    Tolerance,
    base_score,
    max_session_total,
    round_half_up,
    streak_multiplier,
    tolerance,
)

EASY, NORMAL, HARD = Difficulty.EASY, Difficulty.NORMAL, Difficulty.HARD
LIGHT, TEMP, HUM = Question.LIGHT, Question.TEMPERATURE, Question.HUMIDITY
DIST, DIST_YOU = Question.DISTANCE_OBJECT, Question.DISTANCE_YOU


# --- Worked examples: base score of a single guess -------------------------

# (example #, level, question, guess, actual, tolerance, base score, whisperer, hit)
WORKED_EXAMPLES = [
    (1, NORMAL, TEMP, 18.0, 18.0, 2, 100, True, True),
    (2, NORMAL, TEMP, 18.5, 18.3, 2, 90, True, True),
    (3, NORMAL, TEMP, 19.0, 18.0, 2, 50, False, True),
    (4, NORMAL, TEMP, 21.0, 18.0, 2, 0, False, False),
    (5, NORMAL, HUM, 64, 65, 10, 90, True, True),
    (6, NORMAL, HUM, 60, 65, 10, 50, False, True),
    (7, NORMAL, HUM, 80, 65, 10, 0, False, False),
    (8, NORMAL, LIGHT, 1100, 1000, 300, 67, False, True),
    (9, NORMAL, LIGHT, 800, 1000, 300, 33, False, False),
    (10, NORMAL, LIGHT, 30000, 20000, 6000, 0, False, False),
    (11, NORMAL, LIGHT, 5, 0, 10, 50, False, True),
    (12, NORMAL, DIST, 121, 120, 20, 95, True, True),
    (13, NORMAL, DIST, 125, 120, 20, 75, False, True),
    (14, NORMAL, DIST, 110, 120, 20, 50, False, True),
    (15, NORMAL, DIST, 150, 120, 20, 0, False, False),
    (16, EASY, TEMP, 20.0, 18.0, 3, 33, False, False),
    (17, EASY, DIST, 140, 120, 30, 33, False, False),
    (18, HARD, TEMP, 19.0, 18.0, 1.5, 33, False, False),
    (19, HARD, HUM, 62, 65, 7.5, 60, False, True),
    (20, HARD, LIGHT, 900, 1000, 225, 56, False, True),
    (21, HARD, LIGHT, 3, 0, 7.5, 60, False, True),
]


@pytest.mark.parametrize(
    "example, level, question, guess, actual, expected_tolerance, expected_score, whisperer, hit",
    WORKED_EXAMPLES,
    ids=[f"example-{row[0]}" for row in WORKED_EXAMPLES],
)
def test_worked_example(
    example, level, question, guess, actual, expected_tolerance, expected_score, whisperer, hit
):
    assert tolerance(question, actual, level) == pytest.approx(expected_tolerance)
    score = base_score(question, guess, actual, level)
    assert score == expected_score
    assert (score >= DEFAULT_CONFIG.whisperer_threshold) is whisperer
    assert (score >= DEFAULT_CONFIG.hit_threshold) is hit


# --- Worked examples: whole sessions ---------------------------------------


def play_all(session, guesses_and_actuals):
    return [session.play(guess, actual) for guess, actual in guesses_and_actuals]


def test_normal_session_example():
    session = GameSession(NORMAL, order=[TEMP, HUM, LIGHT, DIST])
    results = play_all(session, [(19.0, 18.0), (64, 65), (1100, 1000), (150, 120)])

    assert [r.base_score for r in results] == [50, 90, 67, 0]
    assert [r.streak for r in results] == [1, 2, 3, 0]
    assert [r.multiplier for r in results] == [1.0, 1.0, 1.2, 1.0]
    assert [r.bonus for r in results] == [0, 20, 0, 0]
    assert [r.points for r in results] == [50, 110, 80, 0]
    assert session.total == 240
    assert session.whisperer_count == 1
    assert session.best_streak == 3
    assert session.finished


def test_hard_session_example():
    session = GameSession(HARD, order=[TEMP, HUM, LIGHT, DIST, DIST_YOU])
    results = play_all(session, [(18.0, 18.0), (62, 65), (900, 1000), (121, 120), (52, 50)])

    assert [r.base_score for r in results] == [100, 60, 56, 93, 87]
    assert [r.streak for r in results] == [1, 2, 3, 4, 5]
    assert [r.multiplier for r in results] == [1.0, 1.0, 1.2, 1.2, 1.5]
    # Round 5: 87 × 1.5 = 130.5, rounded half up to 131 (Python's round gives 130).
    assert [r.points for r in results] == [120, 60, 67, 132, 131]
    assert session.total == 510
    assert session.whisperer_count == 2
    assert session.best_streak == 5


def test_void_round_scores_nothing_and_keeps_the_streak():
    session = GameSession(NORMAL, order=[TEMP, DIST, HUM, LIGHT])
    session.play(18.0, 18.0)
    void = session.play(120, None)

    assert void.void
    assert void.points == 0
    assert void.streak == 1
    assert session.streak == 1
    assert session.total == 120
    # The next hit continues the streak from 1.
    assert session.play(65, 65).streak == 2


# --- Edge cases -------------------------------------------------------------


@pytest.mark.parametrize("question, value", [(TEMP, -20), (TEMP, 50), (HUM, 0), (LIGHT, 0), (DIST, 400)])
def test_guess_equal_to_actual_scores_100(question, value):
    for level in Difficulty:
        assert base_score(question, value, value, level) == 100


@pytest.mark.parametrize("question, guess, actual", [(TEMP, 50, -20), (HUM, 100, 0), (LIGHT, 100_000, 0), (DIST, 400, 0)])
def test_huge_error_scores_0_never_negative(question, guess, actual):
    assert base_score(question, guess, actual) == 0
    assert base_score(question, actual, guess) == 0  # same error in the other direction


def test_error_exactly_at_tolerance_scores_0():
    assert base_score(TEMP, 20.0, 18.0) == 0
    assert base_score(DIST, 100, 120) == 0


def test_light_tolerance_never_below_floor():
    assert tolerance(LIGHT, 0) == 10
    assert tolerance(LIGHT, 20) == 10
    assert tolerance(LIGHT, 1000) == pytest.approx(300)
    assert tolerance(LIGHT, 0, HARD) == pytest.approx(7.5)


@pytest.mark.parametrize(
    "question, guess",
    [
        (TEMP, -20.5),
        (TEMP, 50.5),
        (TEMP, 18.3),  # not a multiple of 0.5
        (HUM, -1),
        (HUM, 101),
        (HUM, 64.5),
        (LIGHT, -1),
        (LIGHT, 100_001),
        (DIST, 400.5),
        (DIST, math.nan),
        (DIST, math.inf),
        (TEMP, "18"),
        (TEMP, None),
        (TEMP, True),
    ],
)
def test_invalid_guess_is_rejected(question, guess):
    with pytest.raises(InvalidGuessError):
        base_score(question, guess, 20)


def test_invalid_guess_does_not_consume_the_round():
    session = GameSession(NORMAL, order=[TEMP, HUM, LIGHT, DIST])
    with pytest.raises(InvalidGuessError):
        session.play(99, 18.0)
    assert session.rounds == []
    assert session.current_question is TEMP


def test_cannot_play_a_finished_session():
    session = GameSession(EASY, order=[LIGHT, TEMP, DIST])
    play_all(session, [(1000, 1000), (18.0, 18.0), (120, 120)])
    assert session.finished
    assert session.current_question is None
    with pytest.raises(RuntimeError):
        session.play(120, 120)


# --- Rounding, streaks and difficulty --------------------------------------


@pytest.mark.parametrize("value, expected", [(0.5, 1), (1.5, 2), (2.5, 3), (130.5, 131), (80.4, 80), (111.6, 112), (0.49, 0)])
def test_round_half_up(value, expected):
    assert round_half_up(value) == expected


def test_round_half_up_ignores_float_noise():
    assert round_half_up(130.49999999999997) == 131


@pytest.mark.parametrize("streak, expected", [(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.2), (4, 1.2), (5, 1.5), (9, 1.5)])
def test_streak_multiplier(streak, expected):
    assert streak_multiplier(streak) == expected


def test_miss_resets_the_streak():
    session = GameSession(NORMAL, order=[TEMP, HUM, LIGHT, DIST])
    play_all(session, [(18.0, 18.0), (65, 65), (2000, 1000)])
    assert session.streak == 0
    assert session.best_streak == 2


def test_whisperer_bonus_is_not_multiplied():
    session = GameSession(HARD, order=[TEMP, HUM, LIGHT, DIST, DIST_YOU])
    results = play_all(session, [(18.0, 18.0), (65, 65), (1000, 1000), (120, 120), (50, 50)])
    assert [r.points for r in results] == [120, 120, 140, 140, 170]


@pytest.mark.parametrize("level, expected", [(EASY, 380), (NORMAL, 520), (HARD, 690)])
def test_max_session_total(level, expected):
    assert max_session_total(level) == expected


@pytest.mark.parametrize(
    "level, questions, hints",
    [
        (EASY, {LIGHT, TEMP, DIST}, True),
        (NORMAL, {LIGHT, TEMP, HUM, DIST}, False),
        (HARD, {LIGHT, TEMP, HUM, DIST, DIST_YOU}, False),
    ],
)
def test_each_level_asks_each_question_once(level, questions, hints):
    for seed in range(20):
        session = GameSession(level, rng=random.Random(seed))
        assert len(session.questions) == len(questions)
        assert set(session.questions) == questions
        assert session.hints is hints


def test_hard_always_ends_with_distance_you():
    for seed in range(20):
        assert GameSession(HARD, rng=random.Random(seed)).questions[-1] is DIST_YOU


def test_question_order_is_shuffled():
    orders = {tuple(GameSession(NORMAL, rng=random.Random(seed)).questions) for seed in range(20)}
    assert len(orders) > 1


@pytest.mark.parametrize(
    "level, order",
    [
        (NORMAL, [TEMP, HUM, LIGHT]),  # missing a question
        (NORMAL, [TEMP, TEMP, LIGHT, DIST]),  # repeated question
        (HARD, [DIST_YOU, TEMP, HUM, LIGHT, DIST]),  # Distance (you) not last
    ],
)
def test_invalid_order_is_rejected(level, order):
    with pytest.raises(ValueError):
        GameSession(level, order=order)


# --- Configuration ----------------------------------------------------------


def test_tolerances_are_configurable():
    config = GameConfig(
        tolerances={**DEFAULT_CONFIG.tolerances, Quantity.TEMPERATURE: Tolerance(absolute=4.0)}
    )
    assert base_score(TEMP, 20.0, 18.0, config=config) == 50
    assert base_score(TEMP, 20.0, 18.0) == 0


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"absolute": 2.0, "relative": 0.3, "floor": 1.0}, {"relative": 0.3}],
)
def test_tolerance_must_be_absolute_or_relative_with_floor(kwargs):
    with pytest.raises(ValueError):
        Tolerance(**kwargs)
