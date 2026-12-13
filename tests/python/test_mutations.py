import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'python' / 'mutate'))

import compare  # noqa: E402
import mutate  # noqa: E402
from renewal.engine import run  # noqa: E402

PILOT = ROOT / 'challenge' / 'data' / '1000' / 'renewal'


def answers_of(folder: Path) -> dict:
    rows, _ = run(folder)
    return {row['q']: json.loads(json.dumps(row)) for row in rows}


class MutationTests(unittest.TestCase):
    def test_every_kind_keeps_every_answer_on_the_1000_folder(self) -> None:
        source = answers_of(PILOT)
        for kind in mutate.KINDS:
            with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests' / 'python')) as out:
                mapping = mutate.run(str(PILOT), out, kind, 5)
                failed, missing, unexpected = compare.compare(source, answers_of(Path(out)), mapping)
            self.assertEqual({q: g for q, g in failed.items() if g}, {}, kind)
            self.assertEqual((missing, unexpected), ([], []), kind)


if __name__ == '__main__':
    unittest.main()
