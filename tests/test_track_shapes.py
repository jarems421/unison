"""Drawn paths follow the ways they are given, and an implausible one is left out."""

import math
import unittest

from unison.ingestion.track_shapes import Network, _oneway, encode, length, simplify


class TrackShapeTests(unittest.TestCase):
    def test_encoding_matches_the_app(self) -> None:
        # The same text is read back in frontend/tests/path.test.ts.
        self.assertEqual(encode([(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]), "_p~iF~ps|U_ulLnnqC_mqNvxq`@")

    def test_a_path_follows_the_bend(self) -> None:
        net = Network(50.0)
        net.add([(1, (0.0, 0.0)), (2, (1000.0, 0.0)), (3, (1000.0, 1000.0))])
        found = net.path((10.0, 20.0), (1020.0, 990.0), 100.0, 3000.0)
        self.assertAlmostEqual(length(found), 2000, delta=80)
        self.assertEqual(len(simplify(found, 4.0)), 3)
        self.assertIsNone(net.path((10.0, 20.0), (1020.0, 990.0), 100.0, 1500.0))  # too long to be believed
        self.assertIsNone(net.path((10.0, 20.0), (5000.0, 0.0), 100.0, 9000.0))  # nothing near the far stop

    def test_a_bus_does_not_go_the_wrong_way(self) -> None:
        net = Network(50.0)
        net.add([(1, (0.0, 0.0)), (2, (500.0, 0.0))], 1.0, *_oneway({"oneway": "yes"}))
        net.add([(2, (500.0, 0.0)), (3, (500.0, 300.0)), (4, (0.0, 300.0)), (1, (0.0, 0.0))], 1.0, *_oneway({"oneway": "yes"}))
        self.assertLess(length(net.path((0.0, 0.0), (500.0, 0.0), 30.0, 5000.0)), 501)
        self.assertGreater(length(net.path((500.0, 0.0), (0.0, 0.0), 30.0, 5000.0)), 1000)
        self.assertEqual(_oneway({"oneway": "yes", "oneway:bus": "no"}), (True, True))
        self.assertEqual(_oneway({"oneway": "-1"}), (False, True))
        self.assertEqual(_oneway({}), (True, True))

    def test_the_shortest_way_is_found(self) -> None:
        net = Network(25.0)
        net.add([(1, (0.0, 0.0)), (2, (0.0, 400.0)), (3, (800.0, 400.0)), (4, (800.0, 0.0))])
        net.add([(1, (0.0, 0.0)), (5, (400.0, -100.0)), (4, (800.0, 0.0))])
        self.assertAlmostEqual(length(net.path((0.0, 0.0), (800.0, 0.0), 10.0, 5000.0)), 2 * math.hypot(400, 100), delta=1)


if __name__ == "__main__":
    unittest.main()
