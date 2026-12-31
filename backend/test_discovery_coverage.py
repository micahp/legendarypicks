"""Contract checks for discovery_coverage, with no production data or network."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import discovery_coverage as dc


class Coverage(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE players(id INTEGER PRIMARY KEY,name,league,team,hometown,high_school);
            INSERT INTO players VALUES(1,'Kevin Durant','nba','HOU',NULL,NULL),
                                      (2,'Tony Hills','nfl',NULL,'Alief, TX','Elsik High School'),
                                      (3,'Kevin Durant','nfl','DAL',NULL,NULL),
                                      (4,'Sample Guard','ncaaf','TEX',NULL,NULL);
            CREATE TABLE news_items(id INTEGER PRIMARY KEY,league,headline,source,url,published,first_seen);
            CREATE TABLE roster_snapshots(id,league,season,published_at,status);
            CREATE TABLE roster_memberships(snapshot_id,player_id,display_name,team,roster_status);
            INSERT INTO roster_snapshots VALUES(1,'ncaaf',2015,'2015-09-01','superseded');
            INSERT INTO roster_memberships VALUES(1,4,'Sample Guard','TEX','active');
        """)
        self.article("Rockets' Durant to sit")

    def article(self, title, pub='2026-12-30', seen='2026-12-30', lg='nba'):
        self.db.execute("INSERT INTO news_items VALUES(NULL,?,?,'Source','https://example.org/a',?,?)",
                        (lg, title, pub, seen))

    def report(self):
        return dc.audit(self.db, dc.date('2026-12-31T02:21:00Z'), 7)

    def test_joins_and_history(self):
        self.article('Kevin Durant returns')
        self.article('Kevin Durant returns!')
        self.article('Kevin Durant archived', '2020-01-01')
        self.article('Kevin Durant future', seen='2027-01-01')
        self.article('Kevin Durant draft', pub='bad')
        r = self.report()
        self.assertEqual(r['news']['recent_full'], 1)
        self.assertEqual(r['news']['recent_either'], 2)
        self.assertEqual(r['news']['archive_either'], 1)
        self.assertEqual(r['news']['duplicates'], 1)
        self.assertEqual(r['news']['after_cutoff'], 1)
        self.assertEqual(r['news']['invalid_date_or_link'], 1)
        self.assertEqual(r['recent_players'], 1)
        self.assertEqual(r['directory_id_context_schools'], 0)
        self.assertEqual(r['news_leads'][0]['directory_basis'], 'candidate_only')
        self.assertEqual(r['same_school_team'][0]['selection'], ['228778','nba','Houston Rockets'])
        self.assertEqual(r['ut_2013_17'][0]['selection'][2], '2015')
        self.assertEqual(len(r['bio_probes']), 2)
        self.assertIsNone(r['player_fields']['birthplace'])

    def test_duplicate_and_wrong_team(self):
        self.db.execute("INSERT INTO players VALUES(5,'Other Durant','nba','HOU',NULL,NULL)")
        self.assertEqual(self.report()['recent_players'], 0)
        self.db.execute("INSERT INTO players VALUES(6,'Kevin Durant','nba','DAL',NULL,NULL)")
        self.article('Kevin Durant scores')
        self.assertEqual(self.report()['recent_players'], 0)

    def test_roster_overrides_and_city_mentions(self):
        self.db.execute("INSERT INTO roster_snapshots VALUES(2,'nba',2026,'2026-12-20','published')")
        self.db.execute("INSERT INTO roster_memberships VALUES(2,1,'Kevin Durant','DAL','active')")
        self.article('Tyler Austin signs', lg='mlb')
        r = self.report()
        self.assertEqual(r['recent_players'], 0)
        self.assertFalse(r['same_school_team'])
        self.assertIn(['mention','Austin','mlb'], [list(x['selection']) for x in r['markets_and_mentions']])
        self.assertNotIn(['market','Austin FC','mlb'], [list(x['selection']) for x in r['markets_and_mentions']])

    def test_missing_schema(self):
        self.db.execute('DROP TABLE news_items')
        with self.assertRaisesRegex(ValueError, 'news_items'):
            self.report()

    def test_real_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'input #1.db'
            out = Path(tmp) / 'report.json'
            self.db.commit()
            disk = sqlite3.connect(path)
            self.db.backup(disk)
            disk.close()
            digest = hashlib.sha256(path.read_bytes()).digest()
            cmd = [sys.executable, dc.__file__, '--db', str(path), '--as-of', '2026-12-31', '--out', str(out)]
            subprocess.run(cmd, check=True, capture_output=True)
            self.assertEqual(json.loads(out.read_text())['recent_players'], 1)
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), digest)
            self.assertEqual(set(Path(tmp).iterdir()), {path,out})


if __name__ == '__main__':
    unittest.main()
