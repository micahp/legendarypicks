"""Transaction feed coverage: every fetched ticker item must be stored, and the fetch must reach the baseline day."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import transaction_replay as tr  # noqa: E402


def item(date, team, description):
    return {'date': date, 'team': {'abbreviation': team}, 'description': description}


class FakeFetch:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def json(self, url, ttl=0):
        self.calls.append(url)
        page = int(url.rsplit('page=', 1)[1])
        return {'transactions': self.pages[page - 1] if page <= len(self.pages) else []}


def store(folder, rows):
    path = Path(folder) / 'picks.sqlite'
    with sqlite3.connect(str(path)) as con:
        con.execute('CREATE TABLE nfl_transactions (txn_date TEXT, team_abbr TEXT, description TEXT)')
        con.executemany('INSERT INTO nfl_transactions VALUES (?, ?, ?)', rows)
    return path


class Coverage(unittest.TestCase):
    def test_every_fetched_item_stored_means_no_gap(self):
        items = [item('2026-11-30T08:00Z', 'ATL', 'Placed DB X on injured reserve.')]
        with tempfile.TemporaryDirectory() as folder:
            db = store(folder, [('2026-11-30T08:00Z', 'ATL', 'Placed DB X on injured reserve.')])
            self.assertEqual([], tr.coverage_gap(db, items))

    def test_an_item_not_stored_is_a_gap(self):
        items = [item('2026-11-30T08:00Z', 'ATL', 'Placed DB X on injured reserve.'),
                 item('2026-11-30T08:00Z', 'BUF', 'Signed QB Y to the practice squad.')]
        with tempfile.TemporaryDirectory() as folder:
            db = store(folder, [('2026-11-30T08:00Z', 'ATL', 'Placed DB X on injured reserve.')])
            gap = tr.coverage_gap(db, items)
        self.assertEqual([('2026-11-30T08:00', 'BUF', 'Signed QB Y to the practice squad.')], gap)

    def test_whitespace_differences_do_not_create_a_gap(self):
        items = [item('2026-11-30T08:00Z', 'ATL', 'Placed  DB X on injured reserve.')]
        with tempfile.TemporaryDirectory() as folder:
            db = store(folder, [('2026-11-30T08:00Z', 'ATL', 'Placed DB X on injured reserve.')])
            self.assertEqual([], tr.coverage_gap(db, items))

    def test_pages_are_read_until_one_reaches_the_baseline_day(self):
        pages = [[item('2026-11-30T08:00Z', 'ATL', 'a')], [item('2026-11-28T08:00Z', 'BUF', 'b')],
                 [item('2026-11-20T08:00Z', 'CAR', 'c')]]
        fetch = FakeFetch(pages)
        items, used = tr.feed_items_through(fetch, '2026-11-30')
        self.assertEqual(2, used)
        self.assertEqual(['a', 'b'], [i['description'] for i in items])

    def test_a_feed_that_never_reaches_the_baseline_day_is_refused(self):
        fetch = FakeFetch([[item('2026-11-30T08:00Z', 'ATL', 'a')]] * 6)
        with self.assertRaisesRegex(ValueError, 'TRANSACTION_FEED_DOES_NOT_REACH_BASELINE'):
            tr.feed_items_through(fetch, '2026-11-20', max_pages=6)


if __name__ == '__main__':
    unittest.main()
