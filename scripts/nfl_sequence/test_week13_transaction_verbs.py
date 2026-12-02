import unittest

from scripts.nfl_sequence import transaction_replay as ticker


class Week13TransactionVerbs(unittest.TestCase):
    def test_reinstatement(self):
        self.assertEqual(ticker.parse("Reinstated WR Example Player from IR."),
                         ("activation", "Example Player"))

    def test_waiver_claim(self):
        self.assertEqual(ticker.parse("Claimed CB Example Player off waivers."),
                         ("signing_active", "Example Player"))

    def test_return_to_practice_is_not_activation(self):
        self.assertEqual(ticker.parse("Designated Example Player to return to practice."),
                         ("return_to_practice", "Example Player"))

    def test_ambiguous_reinstatement_is_not_activation(self):
        self.assertIsNone(ticker.parse("Reinstated Example Player."))


if __name__ == "__main__":
    unittest.main()
