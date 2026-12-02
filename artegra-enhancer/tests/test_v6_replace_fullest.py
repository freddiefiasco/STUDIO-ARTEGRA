"""v6: with REPLACE on, a computer with more memory never gets a lighter supersample than one with less, for the same
image and scale. A plan 5.0.1 lightened for this computer's memory runs unlightened on the Large-image engine when it fits
(the plan 5.0.1 makes with memory to spare, forced: 5.0.1's own pixels for that plan); where 5.0.1's plan is held lighter by
its side limit, the Large-image engine's own fuller plan runs only with its own switch (FULLER_PLAN_PROVEN, judged blind
Bolt does. With the switch off every plan is 5.0.2's (tests/test_v6_executor.py)."""
import contextlib
import unittest
from unittest import mock

from engine import banded_plan as B, executor, planner
from service import engine_options, settings

RAMS = (31.7, 40.0, 47.1, 52.0, 56.0, 61.56, 80.0, 127.37, 191.0)
ASPECTS = (1.6, 0.8, 1.0, 21 / 9, 9 / 16)
FACTORS = (2, 4, 6, 8)


def widths():
    w, out = 240.0, []
    while w <= 9000:
        out.append(int(w))
        w *= 1.09
    return out


def ss(p):
    return tuple(float(s.supersample) for s in p.stages)


@contextlib.contextmanager
def tier(name, fuller):
    with mock.patch.object(B, 'BXF_AVAILABLE', name == 'bxf'), mock.patch.object(executor, 'FULLER_PLAN_PROVEN', fuller), \
            mock.patch.object(executor, 'fuller_plan_on', lambda: fuller):
        yield


def sweep(replace, halo=False):
    res = {}
    for ram in RAMS:
        cap = settings.default_ram_cap_gb(ram)
        for a in ASPECTS:
            for wd in widths():
                h = max(64, int(round(wd / a)))
                if wd * h > planner.MAX_INPUT_MP * 1e6:
                    continue
                for f in FACTORS:
                    kw = {'replace': True} if replace else {}
                    p = planner.plan(wd, h, f, ram_cap_gb=cap, halo_reduction=halo, **kw)
                    ok = bool(p.ok and p.peak_ram_gb <= cap)
                    res[(ram, a, wd, h, f)] = (ok, ss(p) if ok else None, p)
    return res


def held_back(res):
    out, rule = [], []
    for a in ASPECTS:
        for wd in widths():
            h = max(64, int(round(wd / a)))
            for f in FACTORS:
                seq = [(r, res.get((r, a, wd, h, f))) for r in RAMS]
                seq = [(r, x) for r, x in seq if x is not None]
                for i, (ra, x) in enumerate(seq):
                    for rb, y in seq[i + 1:]:
                        if x[0] and not y[0]:
                            rule.append((a, wd, h, f, ra, rb))
                        if x[0] and y[0] and len(x[1]) == len(y[1]) and any(v < u for u, v in zip(x[1], y[1])):
                            out.append((a, wd, h, f, ra, x[1], rb, y[1], y[2]))
    return out, rule


class TheInvariant(unittest.TestCase):
    def check(self, tier_name, halo=False):
        with tier(tier_name, True):
            on = sweep(True, halo)
        with tier(tier_name, False):
            off = sweep(False, halo)
            mid = sweep(True, halo)
        held, rule = held_back(on)
        self.assertEqual(held, [], (tier_name, halo, held[:5]))
        self.assertEqual(rule, [], (tier_name, halo, rule[:5]))
        for k in off:                                        # admission with REPLACE equals admission without it
            self.assertEqual(off[k][0], on[k][0], (k, tier_name, halo))
            self.assertEqual(off[k][0], mid[k][0], (k, tier_name, halo))
        # without the fuller plan's switch, the only lighter plans left on a larger machine are 5.0.1's own unlightened
        # plans, held lighter by its side limit (not by memory)
        held_mid, rule_mid = held_back(mid)
        self.assertEqual(rule_mid, [])
        for a, wd, h, f, ra, xs, rb, ys, p in held_mid:
            full = planner.plan_501(wd, h, f)
            self.assertEqual(ys, ss(full), (a, wd, h, f, ra, rb))
            self.assertFalse(getattr(p, 'ram_limited', False))
        return held_back(off)[0], held_mid

    def test_with_the_banded_finish(self):
        held_off, held_mid = self.check('bxf')
        self.assertGreater(len(held_off), len(held_mid))   # 5.0.2's arrangement has more held-back pairs than REPLACE

    def test_at_tier_3(self):
        self.check('tier3')

    def test_with_halo_reduction_on(self):
        self.check('bxf', halo=True)


class TheUnlightenedPlan(unittest.TestCase):
    def test_a_lightened_plan_runs_as_5_0_1_plans_it_with_memory_to_spare(self):
        n = 0
        with tier('bxf', False):
            for ram in (47.1, 52.0, 56.0, 61.56):
                cap = settings.default_ram_cap_gb(ram)
                for w, h, f in ((3500, 2188, 2), (2560, 1440, 4), (1200, 1500, 4), (1280, 1600, 4), (1152, 720, 8)):
                    classic = planner.plan_502(w, h, f, ram_cap_gb=cap)
                    p = planner.plan(w, h, f, ram_cap_gb=cap, replace=True)
                    if not (classic.ok and classic.engine == 'classic' and classic.ram_limited and classic.peak_ram_gb <= cap):
                        continue
                    if p.engine != 'banded' or p.banded.get('replace_plan') != 'unlightened':
                        continue
                    n += 1
                    full = planner.with_times(planner.plan_501(w, h, f))
                    self.assertEqual([(s.factor, s.supersample, tuple(s.input_size), tuple(s.padded_size), tuple(s.render_size),
                                       tuple(s.output_size)) for s in p.stages],
                                     [(s.factor, s.supersample, tuple(s.input_size), tuple(s.padded_size), tuple(s.render_size),
                                       tuple(s.output_size)) for s in full.stages])
                    forced = B.plan_forced(full, cap)
                    self.assertEqual({k: v for k, v in p.banded.items() if k not in ('forced', 'replace', 'replace_plan')},
                                     {k: v for k, v in forced.banded.items() if k != 'forced'})
                    self.assertIs(p.ram_limited, False)
                    self.assertLessEqual(p.peak_ram_gb, cap)
                    self.assertEqual(p.classic_plan.to_dict(), classic.to_dict())       # the service's fallback
                    for s, c in zip(p.stages, full.stages):
                        self.assertGreaterEqual(s.minutes, round(c.minutes * executor.BES_STAGE_TIME_RATIO, 1) - 0.05)
        self.assertGreater(n, 3)

    def test_the_fuller_plan_runs_only_with_its_switch(self):
        cap = settings.default_ram_cap_gb(127.37)
        with tier('bxf', False):
            p = planner.plan(1401, 600, 8, ram_cap_gb=cap, replace=True)
        self.assertEqual(ss(p), (2.0, 2.0, 1.0))
        with tier('bxf', True):
            q = planner.plan(1401, 600, 8, ram_cap_gb=cap, replace=True)
        self.assertEqual((ss(q), q.banded['replace_plan']), ((2.0, 2.0, 1.5), 'fuller'))
        self.assertFalse(executor.FULLER_PLAN_PROVEN)
        self.assertFalse(executor.fuller_plan_on())


class SmallPCsAndBolt(unittest.TestCase):
    def test_a_32_gb_pc_keeps_its_classic_plans(self):
        cap = settings.default_ram_cap_gb(31.7)
        with tier('bxf', True):
            for w in widths()[::2]:
                for a in ASPECTS:
                    h = max(64, int(round(w / a)))
                    for f in FACTORS:
                        p = planner.plan(w, h, f, ram_cap_gb=cap, replace=True).to_dict()
                        p.pop('fallback', None), p.pop('fallback_detail', None)
                        self.assertEqual(p, planner.plan_502(w, h, f, ram_cap_gb=cap).to_dict(), (w, h, f))

    def test_a_redux_card_under_replace_says_what_bolt_does(self):
        with tier('bxf', False):
            for ram, want in ((61.56, None), (47.1, 'memory')):
                cap = settings.default_ram_cap_gb(ram)
                p = planner.plan(3500, 2188, 2, ram_cap_gb=cap, replace=True)
                self.assertEqual(p.engine, 'banded', ram)
                self.assertEqual(engine_options.fast_plan_reason(p), want, ram)
                self.assertEqual(engine_options.fast_plan_reason(p), engine_options.fast_plan_reason(p.classic_plan), ram)


if __name__ == '__main__':
    unittest.main()
