"""Runnable synthetic 9-inning game script demonstrating the game loop."""

from __future__ import annotations

from game_loop import (
    EventType,
    GameState,
    PlateAppearance,
    PlayResult,
    step_plate_appearance,
)

# Clean, in-order synthetic 9-inning game (18 half-innings).
# Away wins 5-3 after Home strands the tying run on deck in the bottom of the 9th.
# Exercises OUT, 1B, 2B, 3B, HR, BB, and multi-runner advances.
SYNTHETIC_GAME_EVENTS: list[tuple[EventType, str]] = [
    # --- Inning 1 ---
    # TOP 1 (0 runs): 1B, OUT, OUT, OUT
    ("1B", "leadoff single"),
    ("OUT", "flyout to center"),
    ("OUT", "groundout"),
    ("OUT", "strikeout"),
    # BOT 1 (1 run): BB, 2B, OUT, OUT, 1B (scores 2B? station-to-station: BB->2B on 2B? Wait: BB on 1B + 2B -> 2B on 2B, BB to 3B! Then 1B scores 3B!)
    ("BB", "walk"),
    ("2B", "double, runner to 3B"),
    ("OUT", "popout"),
    ("OUT", "strikeout"),
    ("1B", "RBI single, runner from 3B scores"),
    ("OUT", "groundout"),
    # --- Inning 2 ---
    # TOP 2 (0 runs): OUT, OUT, OUT
    ("OUT", "strikeout"),
    ("OUT", "lineout"),
    ("OUT", "groundout"),
    # BOT 2 (0 runs): OUT, 1B, OUT, OUT
    ("OUT", "flyout"),
    ("1B", "single"),
    ("OUT", "strikeout"),
    ("OUT", "groundout"),
    # --- Inning 3 ---
    # TOP 3 (2 runs): BB, 1B, HR (Wait: HR scores 3? Let's do 3B + OUT + OUT for 2 runs!)
    ("BB", "walk"),
    ("1B", "single"),
    ("3B", "2-run triple"),
    ("OUT", "strikeout"),
    ("OUT", "flyout"),
    ("OUT", "groundout"),
    # BOT 3 (1 run): HR, OUT, OUT, OUT
    ("HR", "solo home run"),
    ("OUT", "strikeout"),
    ("OUT", "groundout"),
    ("OUT", "flyout"),
    # --- Inning 4 ---
    # TOP 4 (0 runs): OUT, BB, OUT, OUT
    ("OUT", "groundout"),
    ("BB", "walk"),
    ("OUT", "flyout"),
    ("OUT", "strikeout"),
    # BOT 4 (0 runs): OUT, OUT, OUT
    ("OUT", "strikeout"),
    ("OUT", "groundout"),
    ("OUT", "lineout"),
    # --- Inning 5 ---
    # TOP 5 (1 run): 2B, OUT, 1B, 1B, OUT, OUT
    ("2B", "leadoff double"),
    ("OUT", "groundout"),
    ("1B", "single, runner to 3B"),
    ("1B", "RBI single"),
    ("OUT", "strikeout"),
    ("OUT", "flyout"),
    # BOT 5 (2 runs): BB, BB, 2B (scores 2B->HP), OUT, OUT, OUT
    ("BB", "walk"),
    ("BB", "walk"),
    ("2B", "2-run double"),
    ("OUT", "strikeout"),
    ("OUT", "groundout"),
    ("OUT", "popout"),
    # --- Inning 6 ---
    # TOP 6 (0 runs): OUT, OUT, 1B, OUT
    ("OUT", "flyout"),
    ("OUT", "strikeout"),
    ("1B", "single"),
    ("OUT", "groundout"),
    # BOT 6 (0 runs): OUT, OUT, OUT
    ("OUT", "groundout"),
    ("OUT", "flyout"),
    ("OUT", "strikeout"),
    # --- Inning 7 ---
    # TOP 7 (2 runs): 1B, HR, OUT, OUT, OUT
    ("1B", "single"),
    ("HR", "2-run home run"),
    ("OUT", "strikeout"),
    ("OUT", "groundout"),
    ("OUT", "flyout"),
    # BOT 7 (0 runs): BB, OUT, OUT, OUT
    ("BB", "walk"),
    ("OUT", "lineout"),
    ("OUT", "strikeout"),
    ("OUT", "groundout"),
    # --- Inning 8 ---
    # TOP 8 (0 runs): OUT, OUT, OUT
    ("OUT", "strikeout"),
    ("OUT", "groundout"),
    ("OUT", "flyout"),
    # BOT 8 (0 runs): 3B, OUT, OUT, OUT
    ("3B", "leadoff triple"),
    ("OUT", "strikeout"),
    ("OUT", "popout"),
    ("OUT", "groundout"),
    # --- Inning 9 ---
    # TOP 9 (0 runs): OUT, 1B, OUT, OUT
    ("OUT", "groundout"),
    ("1B", "single"),
    ("OUT", "flyout"),
    ("OUT", "strikeout"),
    # BOT 9 (0 runs): BB, BB, OUT, OUT, OUT (strands tying/winning runs!)
    ("BB", "leadoff walk"),
    ("BB", "walk, tying run on base"),
    ("OUT", "strikeout"),
    ("OUT", "flyout"),
    ("OUT", "strikeout to end game"),
]


def build_synthetic_pas(
    events: list[tuple[EventType, str]] | None = None,
) -> list[PlateAppearance]:
    """Convert raw (event, note) tuples into PlateAppearance objects with rotating batters."""
    source = SYNTHETIC_GAME_EVENTS if events is None else events
    return [
        PlateAppearance(event=ev, batter=f"Batter #{(i % 9) + 1}", note=note)
        for i, (ev, note) in enumerate(source)
    ]


def format_play_line(idx: int, res: PlayResult) -> str:
    """Format a single play-by-play output row."""
    runs_tag = f" (+{res.runs_scored}R)" if res.runs_scored else ""
    return (
        f"{idx:02d} | {res.half} {res.inning} | "
        f"{res.before_base_out:19s} -> {res.after_base_out:19s} | "
        f"{res.event:3s}{runs_tag:6s} | "
        f"Score {res.away_score}-{res.home_score} | "
        f"RE24 {res.re24_delta:+.3f} | "
        f"WPA {res.batting_wpa:+.3f} (HomeWE {res.home_we_after:5.1%}) | "
        f"{res.note}"
    )


def format_box_score(state: GameState) -> str:
    """Render inning-by-inning line score and team box-score totals."""
    innings_hdr = " ".join(f"{i:>2d}" for i in range(1, 10))
    lines = [
        "",
        "=== LINE SCORE ===",
        f"Team  | {innings_hdr} |  R  H BB",
        "-" * 47,
    ]
    for box in (state.away_box, state.home_box):
        inn_str = " ".join(f"{r:>2d}" for r in box.inning_runs)
        lines.append(
            f"{box.name:5s} | {inn_str} | {box.runs:>2d} {box.hits:>2d} {box.walks:>2d}"
        )

    lines.extend(
        [
            "",
            "=== BOX-SCORE TOTALS ===",
            "Team  |  PA  AB   H  2B  3B  HR  BB OUT |   RE24    WPA",
            "-" * 58,
        ]
    )
    for box in (state.away_box, state.home_box):
        lines.append(
            f"{box.name:5s} | {box.pa:>3d} {box.ab:>3d} {box.hits:>3d} "
            f"{box.doubles:>3d} {box.triples:>3d} {box.home_runs:>3d} "
            f"{box.walks:>3d} {box.outs:>3d} | {box.re24_total:+6.3f} {box.wpa_total:+6.3f}"
        )
    return "\n".join(lines)


def run_game(
    pas: list[PlateAppearance] | None = None,
    away_name: str = "AWAY",
    home_name: str = "HOME",
    verbose: bool = True,
) -> tuple[GameState, list[PlayResult]]:
    """Run a full game from a sequence of PlateAppearances."""
    state = GameState(away_name=away_name, home_name=home_name)
    results: list[PlayResult] = []
    sequence = build_synthetic_pas() if pas is None else pas

    if verbose:
        print(
            "PA | INN   | BEFORE              -> AFTER               | "
            "EVT        | SCORE     | RE24       | WPA (HomeWE)          | NOTE"
        )
        print("-" * 135)

    for idx, pa in enumerate(sequence, start=1):
        if state.game_over:
            break
        res = step_plate_appearance(state, pa)
        results.append(res)
        if verbose:
            print(format_play_line(idx, res))
            if res.inning_ended and not res.game_ended:
                print("-" * 135)

    if verbose:
        print(format_box_score(state))

    return state, results


if __name__ == "__main__":
    final_state, _ = run_game(verbose=True)
    if not final_state.game_over:
        raise SystemExit("Synthetic game did not reach game_over.")
