"""Lightweight first-pass baseball game loop with RE24 and WPA tracking."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Literal

EventType = Literal["OUT", "1B", "2B", "3B", "HR", "BB"]
HalfInning = Literal["TOP", "BOT"]

# Standard 24-state Run Expectancy matrix (MLB ~4.5 R/G environment, FanGraphs/Tango).
# Key: (on_1b, on_2b, on_3b) -> [0 outs, 1 out, 2 outs]
RE24_MATRIX: dict[tuple[bool, bool, bool], tuple[float, float, float]] = {
    (False, False, False): (0.481, 0.254, 0.098),
    (True, False, False): (0.859, 0.509, 0.224),
    (False, True, False): (1.100, 0.664, 0.319),
    (False, False, True): (1.350, 0.950, 0.353),
    (True, True, False): (1.437, 0.884, 0.429),
    (True, False, True): (1.784, 1.130, 0.478),
    (False, True, True): (1.964, 1.376, 0.580),
    (True, True, True): (2.292, 1.541, 0.752),
}

AVG_RUNS_PER_HALF_INNING = RE24_MATRIX[(False, False, False)][0]
RUN_DIFF_SD_PER_INNING = 1.40  # ~4.20 runs SD over 9 innings


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def get_re(bases: tuple[bool, bool, bool], outs: int) -> float:
    """Return expected runs for the current half-inning from this base-out state."""
    if outs >= 3:
        return 0.0
    return RE24_MATRIX[bases][outs]


def format_bases(bases: tuple[bool, bool, bool]) -> str:
    """Render bases as e.g. '1B 2B --' or '-- -- --'."""
    labels = ("1B", "2B", "3B")
    return " ".join(label if occ else "--" for label, occ in zip(labels, bases))


@dataclass(frozen=True)
class PlateAppearance:
    """A single synthetic plate appearance event."""

    event: EventType
    batter: str = "Batter"
    note: str = ""


@dataclass
class TeamBoxScore:
    """Accumulated box-score totals for one team."""

    name: str
    inning_runs: list[int] = field(default_factory=lambda: [0] * 9)
    pa: int = 0
    ab: int = 0
    hits: int = 0
    doubles: int = 0
    triples: int = 0
    home_runs: int = 0
    walks: int = 0
    outs: int = 0
    re24_total: float = 0.0
    wpa_total: float = 0.0

    @property
    def runs(self) -> int:
        return sum(self.inning_runs)


@dataclass
class GameState:
    """Mutable state of a 9-inning baseball game."""

    away_name: str = "AWAY"
    home_name: str = "HOME"
    inning: int = 1
    half: HalfInning = "TOP"
    outs: int = 0
    bases: tuple[bool, bool, bool] = (False, False, False)
    away_score: int = 0
    home_score: int = 0
    game_over: bool = False
    away_box: TeamBoxScore = field(init=False)
    home_box: TeamBoxScore = field(init=False)

    def __post_init__(self) -> None:
        self.away_box = TeamBoxScore(name=self.away_name)
        self.home_box = TeamBoxScore(name=self.home_name)

    @property
    def batting_box(self) -> TeamBoxScore:
        return self.away_box if self.half == "TOP" else self.home_box

    def base_out_str(self) -> str:
        return f"[{format_bases(self.bases)}] {self.outs} out{'s' if self.outs != 1 else ''}"


def home_win_expectancy(state: GameState) -> float:
    """Estimate Home team win probability in [0.0, 1.0] for the given state."""
    diff = state.home_score - state.away_score

    if state.game_over:
        if diff > 0:
            return 1.0
        if diff < 0:
            return 0.0
        return 0.5

    # Walk-off check if we're in the bottom of the 9th+ and home is ahead
    if state.inning >= 9 and state.half == "BOT" and diff > 0:
        return 1.0

    # Remaining half-innings after the current one for each team
    if state.half == "TOP":
        away_future_halves = max(0, 9 - state.inning)
        home_future_halves = max(0, 9 - state.inning + 1)
        away_exp = get_re(state.bases, state.outs) + away_future_halves * AVG_RUNS_PER_HALF_INNING
        home_exp = home_future_halves * AVG_RUNS_PER_HALF_INNING
        rem_innings = (
            (3 - state.outs) / 6.0 + away_future_halves * 0.5 + home_future_halves * 0.5
        )
    else:
        away_future_halves = max(0, 9 - state.inning)
        home_future_halves = max(0, 9 - state.inning)
        away_exp = away_future_halves * AVG_RUNS_PER_HALF_INNING
        home_exp = get_re(state.bases, state.outs) + home_future_halves * AVG_RUNS_PER_HALF_INNING
        rem_innings = (
            (3 - state.outs) / 6.0 + away_future_halves * 0.5 + home_future_halves * 0.5
        )

    if rem_innings <= 0.0:
        if diff > 0:
            return 1.0
        if diff < 0:
            return 0.0
        return 0.5

    expected_final_diff = diff + (home_exp - away_exp)
    sd = RUN_DIFF_SD_PER_INNING * math.sqrt(rem_innings)
    return _norm_cdf(expected_final_diff / sd)


def _advance_runners(
    bases: tuple[bool, bool, bool], event: EventType
) -> tuple[tuple[bool, bool, bool], int, int]:
    """
    Resolve basic runner advances and outs for a plate appearance.

    Rules (station-to-station):
      - OUT: +1 out, runners hold
      - BB: forced advance only
      - 1B: all runners advance 1 base, batter to 1B
      - 2B: all runners advance 2 bases, batter to 2B
      - 3B: all runners advance 3 bases, batter to 3B
      - HR: all runners + batter score

    Returns: (new_bases, runs_scored, outs_added)
    """
    b1, b2, b3 = bases

    if event == "OUT":
        return bases, 0, 1

    if event == "BB":
        runs = 1 if (b1 and b2 and b3) else 0
        new_b3 = b3 or (b1 and b2)
        new_b2 = b2 or b1
        new_b1 = True
        return (new_b1, new_b2, new_b3), runs, 0

    if event == "1B":
        runs = int(b3)
        return (True, b1, b2), runs, 0

    if event == "2B":
        runs = int(b3) + int(b2)
        return (False, True, b1), runs, 0

    if event == "3B":
        runs = int(b3) + int(b2) + int(b1)
        return (False, False, True), runs, 0

    if event == "HR":
        runs = 1 + int(b1) + int(b2) + int(b3)
        return (False, False, False), runs, 0

    raise ValueError(f"Unsupported event type: {event}")


@dataclass(frozen=True)
class PlayResult:
    """Snapshot of a single resolved plate appearance."""

    inning: int
    half: HalfInning
    event: EventType
    batter: str
    note: str
    before_base_out: str
    after_base_out: str
    runs_scored: int
    away_score: int
    home_score: int
    re24_delta: float
    home_we_before: float
    home_we_after: float
    batting_wpa: float
    inning_ended: bool
    game_ended: bool


def step_plate_appearance(state: GameState, pa: PlateAppearance) -> PlayResult:
    """Apply one plate appearance to GameState, updating box score, RE24, and WPA."""
    if state.game_over:
        raise RuntimeError("Cannot step plate appearance after game is over.")

    inning_now = state.inning
    half_now = state.half
    before_base_out = state.base_out_str()
    re_before = get_re(state.bases, state.outs)
    we_before = home_win_expectancy(state)

    new_bases, runs, outs_added = _advance_runners(state.bases, pa.event)
    new_outs = state.outs + outs_added

    # Update box score for batting team
    box = state.batting_box
    box.pa += 1
    if pa.event != "BB":
        box.ab += 1
    if pa.event == "BB":
        box.walks += 1
    elif pa.event == "OUT":
        box.outs += 1
    else:
        box.hits += 1
        if pa.event == "2B":
            box.doubles += 1
        elif pa.event == "3B":
            box.triples += 1
        elif pa.event == "HR":
            box.home_runs += 1

    if runs:
        if inning_now <= 9:
            box.inning_runs[inning_now - 1] += runs
        if half_now == "TOP":
            state.away_score += runs
        else:
            state.home_score += runs

    # RE24 uses the half-inning state after the PA (0.0 if 3rd out ends the half-inning)
    re_after = 0.0 if new_outs >= 3 else get_re(new_bases, new_outs)
    re24_delta = re_after - re_before + runs
    box.re24_total += re24_delta

    # Determine half-inning / game transitions
    inning_ended = False
    game_ended = False

    if half_now == "BOT" and inning_now >= 9 and state.home_score > state.away_score:
        # Walk-off win for home team
        state.bases = new_bases
        state.outs = new_outs
        state.game_over = True
        game_ended = True
    elif new_outs >= 3:
        inning_ended = True
        state.bases = (False, False, False)
        state.outs = 0
        if half_now == "TOP":
            if inning_now >= 9 and state.home_score > state.away_score:
                state.game_over = True
                game_ended = True
            else:
                state.half = "BOT"
        else:
            if inning_now >= 9 and state.away_score != state.home_score:
                state.game_over = True
                game_ended = True
            else:
                state.inning += 1
                state.half = "TOP"
    else:
        state.bases = new_bases
        state.outs = new_outs

    after_base_out = "END HALF" if inning_ended else state.base_out_str()
    we_after = home_win_expectancy(state)
    home_wpa = we_after - we_before
    batting_wpa = -home_wpa if half_now == "TOP" else home_wpa
    box.wpa_total += batting_wpa

    return PlayResult(
        inning=inning_now,
        half=half_now,
        event=pa.event,
        batter=pa.batter,
        note=pa.note,
        before_base_out=before_base_out,
        after_base_out=after_base_out,
        runs_scored=runs,
        away_score=state.away_score,
        home_score=state.home_score,
        re24_delta=re24_delta,
        home_we_before=we_before,
        home_we_after=we_after,
        batting_wpa=batting_wpa,
        inning_ended=inning_ended,
        game_ended=game_ended,
    )
