import datetime as dt
import unittest

from build_nfl_opportunity_slate import availability, compatible_name


class OpportunitySlateInputTest(unittest.TestCase):
    def test_espen_injury_designations_are_distinct_from_roster_membership(self):
        captured = dt.datetime(2026, 12, 2, tzinfo=dt.timezone.utc)
        self.assertEqual(("questionable", "questionable"), availability(
            "offense", {"id": "1", "injuries": [{"date": "2026-12-01T12:00Z", "status": "Questionable"}]}, captured))
        self.assertEqual(("out", "injured reserve"), availability(
            "injuredReserveOrOut", {"id": "2", "injuries": [{"date": "2026-12-01T12:00Z", "status": "Injured Reserve"}]}, captured))
        self.assertEqual(("out", "suspended"), availability("suspended", {"id": "3", "injuries": []}, captured))
        self.assertEqual(("available", None), availability("offense", {"id": "4", "injuries": []}, captured))

    def test_reserve_group_overrides_questionable_designation(self):
        captured = dt.datetime(2026, 12, 2, tzinfo=dt.timezone.utc)
        self.assertEqual(("out", "questionable"), availability(
            "injuredReserveOrOut", {"id": "7", "injuries": [
                {"date": "2026-12-01T12:00Z", "status": "Questionable"}]}, captured))

    def test_rejects_injury_fact_after_roster_capture(self):
        captured = dt.datetime(2026, 12, 2, tzinfo=dt.timezone.utc)
        with self.assertRaisesRegex(ValueError, "after ESPN capture"):
            availability("offense", {"id": "5", "injuries": [
                {"date": "2026-12-03T12:00Z", "status": "Questionable"}]}, captured)

    def test_exact_espn_identity_allows_source_name_variants_but_not_different_players(self):
        self.assertTrue(compatible_name("Jalen Cropper", "Jalen Moreno-Cropper"))
        self.assertTrue(compatible_name("Irv Charles", "Irvin Charles"))
        self.assertFalse(compatible_name("John Smith", "John Jones"))
        self.assertTrue(compatible_name("Andrew Ogletree", "Drew Ogletree"))
        self.assertFalse(compatible_name("Andrew Smith", "Drew Jones"))
        self.assertFalse(compatible_name("Andrew Smith", "Matthew Smith"))
        self.assertFalse(compatible_name("Brian Smith", "Ian Smith"))


if __name__ == "__main__":
    unittest.main()
