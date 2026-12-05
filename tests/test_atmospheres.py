from pathlib import Path
import math
import sys
import unittest

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from universe.atmospheres import CIRCULATIONS, angular_wind_profile, mars_season_longitude


class AtmosphereTests(unittest.TestCase):
    def test_neptune_equatorial_jet_and_midlatitude_winds_go_opposite_ways(self) -> None:
        profile = angular_wind_profile("neptune", 24764, width=180)
        self.assertLess(profile[90], -0.2)
        self.assertGreater(profile[150], 0.2)
        self.assertLess(abs(profile[-1]), 0.001)
        np.testing.assert_allclose(profile, profile[::-1], atol=1e-7)

    def test_venus_clouds_complete_a_turn_in_4_point_5_days_relative_to_space(self) -> None:
        venus = CIRCULATIONS["venus"]
        self.assertAlmostEqual((venus.mean_turns_per_day - 1 / 243.018) * 4.5, -1)

    def test_crossfade_returns_to_the_same_snapshot_at_the_loop_boundary(self) -> None:
        jupiter = CIRCULATIONS["jupiter"]
        _, _, outgoing_age, _ = jupiter.clock(math.nextafter(jupiter.persistence_days, 0))
        _, incoming_age, _, phase = jupiter.clock(jupiter.persistence_days)
        self.assertAlmostEqual(outgoing_age, incoming_age)
        self.assertEqual(phase, 0)

    def test_mars_seasons_match_the_published_mars24_worked_example(self) -> None:
        # NASA gives Ls = 327.184° for JD 2453008.07472 TT.
        self.assertAlmostEqual(mars_season_longitude(2453008.07472 - 2451545.0), 327.184, delta=0.2)
