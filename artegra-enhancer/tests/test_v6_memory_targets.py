"""v6's memory targets as the planner answers them , with the machine's
RAM injected as each class's cap and never read from this computer. Each row is the shipped planner's answer (5.0.1's
model, 5.0.2's Large-image engine for what the classic refuses, the REPLACE switch off), on a computer whose processor a
committed finish table covers. A change that moves a row moves the memory targets' record with it. Sizes only."""
import unittest
from unittest import mock

from engine import banded_plan as B, planner
from service import settings

RAM = {'pc32': 31.7, 'pc48': 47.1, 'pc64': 61.56, 'ws128': 127.37}
CAP = {k: settings.default_ram_cap_gb(v) for k, v in RAM.items()}

# (width, height, factor): {class: (engine or None for a refusal, supersamples)}
ROWS = {
    (3500, 2188, 2): {'pc32': None, 'pc48': ('classic', [1.0]), 'pc64': ('classic', [2.0]), 'ws128': ('classic', [2.0])},
    (2800, 3500, 2): {'pc32': None, 'pc48': ('classic', [1.0]), 'pc64': ('classic', [1.5]), 'ws128': ('classic', [1.5])},
    (1200, 750, 4): {'pc32': None, 'pc48': ('classic', [2.0, 2.0]), 'pc64': ('classic', [2.0, 2.0]),
                     'ws128': ('classic', [2.0, 2.0])},
    (1200, 800, 4): {'pc32': None, 'pc48': ('classic', [2.0, 2.0]), 'pc64': ('classic', [2.0, 2.0]),
                     'ws128': ('classic', [2.0, 2.0])},
    (1200, 1500, 4): {'pc32': None, 'pc48': ('classic', [2.0, 1.5]), 'pc64': ('classic', [2.0, 2.0]),
                      'ws128': ('classic', [2.0, 2.0])},
    (1280, 1600, 4): {'pc32': None, 'pc48': ('classic', [2.0, 1.0]), 'pc64': ('classic', [2.0, 2.0]),
                      'ws128': ('classic', [2.0, 2.0])},
    (3500, 2188, 4): {'pc32': None, 'pc48': ('banded', [2.0, 1.0]), 'pc64': ('banded', [2.0, 1.0]),
                      'ws128': ('classic', [2.0, 1.0])},
    (2800, 3500, 4): {'pc32': None, 'pc48': None, 'pc64': ('banded', [1.5, 1.0]), 'ws128': ('banded', [1.5, 1.0])},
    (3500, 2188, 6): {'pc32': None, 'pc48': None, 'pc64': None, 'ws128': None},
    (3500, 2188, 8): {'pc32': None, 'pc48': None, 'pc64': None, 'ws128': None},
    (2800, 3500, 6): {'pc32': None, 'pc48': None, 'pc64': None, 'ws128': None},
    (2800, 3500, 8): {'pc32': None, 'pc48': None, 'pc64': None, 'ws128': None},
    (1200, 800, 2): {'pc32': ('classic', [2.0]), 'pc48': ('classic', [2.0]), 'pc64': ('classic', [2.0]),
                     'ws128': ('classic', [2.0])},
    (960, 540, 4): {'pc32': ('classic', [2.0, 1.5]), 'pc48': ('classic', [2.0, 2.0]), 'pc64': ('classic', [2.0, 2.0]),
                    'ws128': ('classic', [2.0, 2.0])},
}


def answer(w, h, f, mclass):
    cap = CAP[mclass]
    p = planner.plan(w, h, f, ram_cap_gb=cap)
    if not (p.ok and p.peak_ram_gb <= cap):
        return None
    return getattr(p, 'engine', 'classic'), [s.supersample for s in p.stages]


class TheTargetsPerMachineClass(unittest.TestCase):
    def test_the_caps(self):
        self.assertEqual(CAP, {'pc32': 29.2, 'pc48': 44.6, 'pc64': 59.0, 'ws128': 122.2})
        self.assertIsNone(B.machine_class(CAP['pc32']))           # a 32 GB PC has no Large-image class

    def test_every_row(self):
        with mock.patch.object(B, 'BXF_AVAILABLE', True):
            for (w, h, f), want in ROWS.items():
                for mclass, row in want.items():
                    self.assertEqual(answer(w, h, f, mclass), row, (w, h, f, mclass))

    def test_a_refusal_names_the_memory_it_needs(self):
        """The 32 GB PC's 4x of a 1.2k image (target (c), not met) is refused with its real figure."""
        p = planner.plan(1200, 800, 4, ram_cap_gb=CAP['pc32'])
        from service.media import ram_refusal
        self.assertIn('about 31 GB', ram_refusal(p, CAP['pc32']))

    def test_a_larger_machine_admits_every_row_a_smaller_one_admits(self):
        order = ['pc32', 'pc48', 'pc64', 'ws128']
        with mock.patch.object(B, 'BXF_AVAILABLE', True):
            for (w, h, f) in ROWS:
                got = [answer(w, h, f, m) is not None for m in order]
                self.assertEqual(got, sorted(got), (w, h, f, got))


if __name__ == '__main__':
    unittest.main()
