"""Unit tests for the lightweight baseball game loop, RE24, and WPA."""

from __future__ import annotations

import unittest

from game_loop import (
    RE24_MATRIX,
    GameState,
    PlateAppearance,
    home_win_expectancy,
    step_plate_appearance,
)
from run_game import run_game


class TestGameLoop(unittest.TestCase):
    def test_forced_walk_advances_only_forced_runners(self) -> None:
        state = GameState()
        state.bases = (False, True, True)  # 2B & 3B occupied, 1B empty
        res = step_plate_appearance(state, PlateAppearance("BB"))
        self.assertEqual(res.runs_scored, 0)
        self.assertEqual(state.bases, (True, True, True))

        # Now bases loaded, walk forces in 1 run
        res2 = step_plate_appearance(state, PlateAppearance("BB"))
        self.assertEqual(res2.runs_scored, 1)
        self.assertEqual(state.bases, (True, True, True))

    def test_station_to_station_hits(self) -> None:
        state = GameState()
        step_plate_appearance(state, PlateAppearance("1B"))
        self.assertEqual(state.bases, (True, False, False))

        res_2b = step_plate_appearance(state, PlateAppearance("2B"))
        self.assertEqual(res_2b.runs_scored, 0)
        self.assertEqual(state.bases, (False, True, True))

        res_1b = step_plate_appearance(state, PlateAppearance("1B"))
        self.assertEqual(res_1b.runs_scored, 1)
        self.assertEqual(state.bases, (True, False, True))

        res_hr = step_plate_appearance(state, PlateAppearance("HR"))
        self.assertEqual(res_hr.runs_scored, 3)
        self.assertEqual(state.bases, (False, False, False))

    def test_re24_half_inning_conservation(self) -> None:
        state = GameState()
        events = ["1B", "2B", "OUT", "HR", "OUT", "OUT"]
        total_re24 = 0.0
        for ev in events:
            res = step_plate_appearance(state, PlateAppearance(ev))  # type: ignore[arg-type]
            total_re24 += res.re24_delta

        expected = state.away_score - RE24_MATRIX[(False, False, False)][0]
        self.assertAlmostEqual(total_re24, expected, places=6)

    def test_home_ahead_after_top_9_ends_game(self) -> None:
        state = GameState(inning=9, half="TOP", home_score=3, away_score=1)
        for _ in range(3):
            res = step_plate_appearance(state, PlateAppearance("OUT"))
        self.assertTrue(state.game_over)
        self.assertTrue(res.game_ended)
        self.assertEqual(home_win_expectancy(state), 1.0)

    def test_walk_off_in_bottom_9(self) -> None:
        state = GameState(inning=9, half="BOT", home_score=2, away_score=2)
        res = step_plate_appearance(state, PlateAppearance("HR"))
        self.assertTrue(state.game_over)
        self.assertTrue(res.game_ended)
        self.assertEqual(state.home_score, 3)
        self.assertEqual(home_win_expectancy(state), 1.0)

    def test_synthetic_nine_inning_game_and_wpa_conservation(self) -> None:
        initial_we = home_win_expectancy(GameState())
        state, results = run_game(verbose=False)

        self.assertTrue(state.game_over)
        self.assertEqual(state.inning, 9)
        self.assertEqual(state.half, "BOT")
        self.assertEqual(state.away_score, 5)
        self.assertEqual(state.home_score, 3)

        # Box-score totals match line-score sums
        self.assertEqual(state.away_box.runs, 5)
        self.assertEqual(state.home_box.runs, 3)

        # Sum of Home WPA across all PAs equals final_WE - initial_WE
        total_home_wpa = sum(r.home_we_after - r.home_we_before for r in results)
        final_we = home_win_expectancy(state)
        self.assertEqual(final_we, 0.0)
        self.assertAlmostEqual(total_home_wpa, final_we - initial_we, places=6)


if __name__ == "__main__":
    unittest.main()
