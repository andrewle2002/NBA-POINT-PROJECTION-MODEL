import unittest

from fanduel_props import normalize_player_name, parse_fanduel_points_props


class FanDuelPropsTests(unittest.TestCase):
    def test_parses_points_line_and_american_odds(self):
        html = """
        <script>
        document.addEventListener('rwjs:ready', function(){
            const dayNBA = "2026-12-02";
            const prop = "pts";
            const settings = {
                container: "props-pts",
                data: [{
                    "name": "Nikola Jokic",
                    "team": "DEN",
                    "opp": "@PHI",
                    "fanduel_pts": "28.5",
                    "fanduel_ptsOver": "-112",
                    "fanduel_ptsUnder": "-118"
                }],
                columns: []
            };
        });
        </script>
        """

        props = parse_fanduel_points_props(
            html,
            expected_date="2026-12-02",
            captured_at="2026-12-02T18:00:00-05:00",
        )

        self.assertEqual(len(props), 1)
        self.assertEqual(props.iloc[0]["points_line"], 28.5)
        self.assertEqual(props.iloc[0]["over_odds"], -112)
        self.assertEqual(props.iloc[0]["under_odds"], -118)
        self.assertEqual(props.iloc[0]["opponent"], "PHI")
        self.assertEqual(normalize_player_name("Nikola Jokić"), "nikolajokic")

    def test_rejects_props_for_a_different_date(self):
        html = """
        <script>
            const dayNBA = "2026-12-02";
            const prop = "pts";
            const settings = { data: [] };
        </script>
        """
        with self.assertRaisesRegex(ValueError, "lineups are for 2026-12-03"):
            parse_fanduel_points_props(html, expected_date="2026-12-03")


if __name__ == "__main__":
    unittest.main()
