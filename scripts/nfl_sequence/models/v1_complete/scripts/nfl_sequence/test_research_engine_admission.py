import subprocess
import tempfile
import unittest
from pathlib import Path

import gridiron_bridge


def _repo(tmp, name):
    root = Path(tmp) / name
    (root / 'engine').mkdir(parents=True)
    (root / 'engine' / 'x.js').write_text(name)
    subprocess.check_call(['git', 'init', '-q', str(root)])
    subprocess.check_call(['git', '-C', str(root), 'add', 'engine'])
    subprocess.check_call(['git', '-C', str(root), '-c', 'user.name=t', '-c', 'user.email=t@t',
                           'commit', '-q', '-m', name])
    return root, subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()


class ResearchEngineAdmission(unittest.TestCase):
    def test_listed_commit_is_admitted_only_when_passed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, sha = _repo(tmp, 'candidate')
            self.assertEqual(gridiron_bridge._check_engine(root, research_commits=(sha,)), sha)
            with self.assertRaisesRegex(ValueError, 'gridiron_engine_commit_mismatch'):
                gridiron_bridge._check_engine(root)

    def test_unlisted_commit_is_still_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = _repo(tmp, 'other')
            with self.assertRaisesRegex(ValueError, 'gridiron_engine_commit_mismatch'):
                gridiron_bridge._check_engine(root, research_commits=('0' * 40,))

    def test_research_commits_refused_with_exact_placement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, sha = _repo(tmp, 'exact')
            with self.assertRaisesRegex(ValueError, 'research_commits_require_ordinary_placement'):
                gridiron_bridge._check_engine(root, exact_legal_placement=True, research_commits=(sha,))

    def test_research_commits_must_be_full_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = _repo(tmp, 'short')
            with self.assertRaisesRegex(ValueError, 'research_commits_must_be_exact_40_hex'):
                gridiron_bridge._check_engine(root, research_commits=('79af483',))


if __name__ == '__main__':
    unittest.main()
