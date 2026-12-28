"""The participation field is built in the Oracle. The pinned week-12 field must come back byte for byte from its inputs.

Set LP_PARTICIPATION_INPUTS to a folder holding scrimmage_participation.csv.gz and players.csv (the recorded inputs:
scrimmage 324c4e1a..., players c5239e14...). Without it the reproduction test is skipped, and the refusal test still runs.
"""
import os
import tempfile
import unittest
from pathlib import Path

import oracle

PINNED_WEEK12_FIELD = '9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41'
SEASONS = (2020, 2021, 2022, 2023, 2024, 2025)


class ParticipationField(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('LP_PARTICIPATION_INPUTS'), 'set LP_PARTICIPATION_INPUTS to the recorded inputs')
    def test_the_pinned_week12_field_reproduces_from_its_inputs(self):
        folder = Path(os.environ['LP_PARTICIPATION_INPUTS'])
        with tempfile.TemporaryDirectory() as out:
            summary = oracle.build_participation_field(folder / 'scrimmage_participation.csv.gz', folder,
                                                       Path(out) / 'field.json', SEASONS, decay=0.75, leave_power=1.5)
        self.assertEqual(PINNED_WEEK12_FIELD, summary['sha256'])

    def test_a_missing_scrimmage_table_is_refused_not_substituted(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(OSError):
                oracle.build_participation_field(Path(folder) / 'absent.csv.gz', folder,
                                                 Path(folder) / 'field.json', SEASONS, decay=0.75, leave_power=1.5)
            self.assertFalse((Path(folder) / 'field.json').exists())


if __name__ == '__main__':
    unittest.main()
