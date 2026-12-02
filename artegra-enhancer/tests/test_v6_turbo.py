"""
(engine/turbo_recipe.py), on the classic executor, behind engine_options.TURBO_PROVEN and its
gate's rows PT1-PT6 (engine/proof_gates.py); CU_TURBO turns it on in a developer build only, for its proof runs. Tests
written before the code (turbo:impl), red against v6 at 13fd7050. No GPU; sizes and synthetic pictures only.

  off answers are read with the ruling taken out (tests/proof_grant.no_rulings);
- on: Redux's and Bolt's answers are still those, outside Turbo's own keys; Turbo's row, limits, times, admission and
  refusals are its own, in plain words;
- admission is Turbo's own plan: one 2x
  (2,436 MiB: 2.37 GiB), never a lighter supersample: every image Bolt takes at 2x Default and more (1920 x 1080 on a
  32 GB PC; 2800 x 3500 on a 64 GB PC, the full setting, proven), never lost as RAM grows, and above
  the tested 2800 x 3500 (9.8 MP) refused in plain words on every computer;
- a Large-image plan is never Turbo's: Turbo has no Large-image graph, so such a plan is refused in Turbo's words or, under
  REPLACE, Turbo runs the classic plan it stands in for;
- the time is Turbo's own plan's minutes times Bolt's measured factor times 0.66 (paper until PT1), said
  as not measured.
"""
import json
import os
import unittest
from unittest import mock

from engine import controls, fast_recipe, planner, proof_gates, turbo_recipe as T
from service import build_channel, engine_options as E
from tests.fixtures import turbo_off_answers as A
from tests.proof_grant import no_rulings


def dev(turbo=None):
    """A developer build, with CU_TURBO set to '1' or '0' (None: unset)."""
    env = {} if turbo is None else {'CU_TURBO': '1' if turbo else '0'}
    ps = [mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, env)]
    if turbo is None:
        ps.append(mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != 'CU_TURBO'}, clear=True))
    return ps


def start(test, patches):
    for p in patches:
        p.start()
        test.addCleanup(p.stop)


FIXTURE = json.loads(A.FIXTURE.read_text(encoding='utf8'))
TURBO_FACTOR = round(0.37 * 0.66, 3)        # Bolt's measured factor x the paper's 0.66 (until PT1)


def off_view(ans):
    """The answers without the one answer the port changes for Turbo whatever its switch: split_allowed('turbo'), True before
    the port for a mode the service never ran, False now (a Turbo image is never shared: its recipe's split_ok False)."""
    a = json.loads(json.dumps(ans))
    a['engine']['split_allowed'].pop('turbo', None)
    return a


def strip_turbo(ans):
    """The answers without Turbo's own keys (what Turbo's switch may change)."""
    a = off_view(ans)
    eng = a['engine']
    for k in ('turbo_info', 'turbo_refusal', 'turbo_max_mp'):
        eng.pop(k, None)
    eng['speed_info'].get('factors', {}).pop('turbo', None)
    for p in eng['plans'].values():
        for k in A.TURBO_KEYS:
            p['finish'].pop(k, None)
        p['finish'].get('single', {}).pop('turbo', None)
    for s in a['service'].values():
        s['health'].pop('turbo', None)
        s['health']['features'].pop('turbo', None)
        s['health']['speed'].get('factors', {}).pop('turbo', None)
        for c in s['cards'].values():
            for k in A.TURBO_KEYS:
                c.pop(k, None)
            c.get('single', {}).pop('turbo', None)
        for k in list(s['estimate']):
            s['estimate'][k]['modes'].pop('turbo', None)
        s['refusals'] = {k: v for k, v in s['refusals'].items() if '"turbo"' not in k}
        s['controls']['modes'] = [m for m in s['controls']['modes'] if m['key'] != 'turbo']
    return a


class Off(unittest.TestCase):
    def test_a_release_build_without_the_ruling_answers_as_v6_did_before_the_port(self):
        # the in-process service makes its jobs in a developer build (dev_force_engine is read there), so the release
        # build is is_dev() False throughout, with the switch set in the environment
        with mock.patch.dict(os.environ, {'CU_TURBO': '1'}), mock.patch.object(build_channel, 'is_dev', return_value=False), \
                no_rulings():
            self.assertFalse(E.turbo_proven())
            self.assertEqual(off_view(A.answers()), off_view(FIXTURE))

    def test_a_developer_build_without_the_switch_answers_as_v6_did(self):
        for env in (None, False):
            with self.subTest(env=env):
                ps = dev(env) + ([no_rulings()] if env is None else [])      # CU_TURBO=0 turns even the ruled switch off
                for p in ps:
                    p.start()
                try:
                    self.assertFalse(E.turbo_proven())
                    self.assertEqual(off_view(A.answers()), off_view(FIXTURE))
                finally:
                    for p in reversed(ps):
                        p.stop()

    def test_the_constant_alone_moves_nothing_and_the_gate_names_pt1_to_pt6(self):
        self.assertTrue(E.TURBO_PROVEN)
        self.assertTrue(proof_gates.ruled('TURBO_PROVEN'))
        with no_rulings():
            self.assertFalse(E.turbo_proven())                     # no row of its gate has passed
            from tests.proof_grant import grant, registered
            with registered('TURBO_PROVEN'), mock.patch.dict(proof_gates.PASSED, grant('TURBO_PROVEN')):
                self.assertTrue(E.turbo_proven())
        self.assertEqual(proof_gates.rows('TURBO_PROVEN'), ('PT1', 'PT2', 'PT3', 'PT4', 'PT5', 'PT6'))
        self.assertIn('CU_TURBO', E.PROOF_SWITCHES)
        self.assertEqual(proof_gates.PASSED, {})

    def test_off_turbo_is_never_split_and_a_request_is_refused_in_its_own_words(self):
        self.assertFalse(E.split_allowed('turbo'))
        with no_rulings():
            self.assertFalse(E.split_allowed('turbo'))
            self.assertEqual(E.turbo_refusal({'mode': 'turbo'}), ('not_proven', 'Turbo is not available in this build.'))
            self.assertIsNone(E.turbo_refusal({'mode': 'fast'}))


class On(unittest.TestCase):
    def setUp(self):
        start(self, dev(True))


class TheSwitchOn(On):
    def test_redux_and_bolt_answer_as_they_did_before_the_port(self):
        self.assertTrue(E.turbo_proven())
        self.assertEqual(strip_turbo(A.answers()), strip_turbo(FIXTURE))

    def test_turbos_row_facts(self):
        info = E.turbo_info()
        self.assertEqual({k: info[k] for k in ('available', 'reason', 'message', 'looks', 'max_factor', 'split', 'factor',
                                               'measured')},
                         {'available': True, 'reason': None, 'message': None, 'looks': ['Default'], 'max_factor': 2,
                          'split': False, 'factor': TURBO_FACTOR, 'measured': False})
        self.assertEqual((info['recipe'], info['version']), ('H8C1-e4-s100-c1', '1'))
        self.assertEqual(E.turbo_max_mp(), 9.8)                    # the tested 2800 x 3500 (proof PT4)
        self.assertEqual(E.turbo_info(files_ok=None)['reason'], 'checking')
        self.assertFalse(E.turbo_info(files_ok=None)['available'])
        bad = E.turbo_info(files_ok=False)
        self.assertEqual((bad['available'], bad['reason'], bad['message']),
                         (False, 'files_missing', 'Turbo cannot be used: a file it needs cannot be read.'))

    def test_turbo_needs_bolts_own_recipe(self):
        with mock.patch.object(fast_recipe, 'RECIPE', dict(fast_recipe.RECIPE, name='another')):
            info = E.turbo_info()
            self.assertEqual((info['available'], info['reason']), (False, 'no_recipe'))
            self.assertEqual(E.turbo_refusal({'mode': 'turbo', 'scale': 2}, info)[0], 'no_recipe')

    def test_the_plan_limits(self):
        """Turbo is judged on its own plan, whatever plan Redux or Bolt gets: up to the tested 2800 x 3500 (a padded 9.8 MP
        input, its 156.8 MP render) at supersample 2 on a 64 GB PC, and above it refused with the tested size on every
        computer (7.66 to 9.37 MP, 3840 x 2160 and 2800 x 3500 were refused)."""
        cap = 59.0
        for w, h in ((3500, 2188), (2188, 3500), (640, 480), (2048, 2048), (3840, 2160), (3872, 2420), (4096, 2304),
                     (2800, 3500), (3500, 2800), (4096, 2392), (3130, 3130)):
            own = E.turbo_plan(w, h, 2, cap)
            self.assertEqual([(s.supersample, s.factor) for s in own.stages], [(2.0, 2.0)], (w, h))
            self.assertIsNone(E.turbo_plan_refusal(own), (w, h))
            for p in (own, planner.plan(w, h, 2, ram_cap_gb=cap)):     # whichever plan the caller has
                self.assertIsNone(E.turbo_plan_reason(p, cap), (w, h))
        for w, h in ((3502, 2800), (2802, 3500), (3132, 3132), (4096, 2400), (4096, 2560), (4096, 4096), (5000, 2188)):
            own = E.turbo_plan(w, h, 2, cap)
            self.assertEqual(E.turbo_plan_refusal(own), 'size', (w, h))      # above the render cap: not supersample 2
            for c in (cap, 122.2, None):
                self.assertEqual(E.turbo_plan_reason(own, c), 'proven_size', (w, h, c))
                self.assertEqual(E.turbo_plan_reason(planner.plan(w, h, 2, ram_cap_gb=c), c), 'proven_size', (w, h, c))
        # a stored plan (the run-time check): Redux's lighter stage is never Turbo's
        self.assertEqual(E.turbo_plan_refusal(planner.plan(2800, 3500, 2, ram_cap_gb=cap)), 'size')
        self.assertEqual(E.turbo_plan_refusal(planner.plan(640, 480, 4, ram_cap_gb=cap)), 'scale')
        self.assertEqual(E.turbo_plan_reason(planner.plan(640, 480, 4, ram_cap_gb=cap), cap), 'scale')
        self.assertIsNone(E.turbo_plan_refusal(None))
        self.assertIsNone(E.turbo_plan_reason(None, cap))

    def test_turbos_own_size_and_memory(self):
        """The constants TURBO_PROVEN's flip relies on are in the tree: the render cap from the
        tested area, the memory term from the MiB figures, rounded down; Redux and Bolt keep the planner's."""
        self.assertEqual(T.TESTED_SIZE, (2800, 3500))
        self.assertEqual(T.PROVEN_MAX_PADDED_PX, 9_800_000)
        self.assertEqual(T.RENDER_CAP_MP, 156.8)
        self.assertEqual(T.RENDER_CAP_MP, T.PROVEN_MAX_PADDED_PX * 16 / 1e6)
        self.assertEqual(T.MEMORY_MEASURED_MIB, {'S4': (44478, 42042), 'S1': (51754, 47442)})
        self.assertEqual(T.MEMORY_TERM_GB, 2.37)                       # 2,436 MiB = 2.379 GiB, rounded down
        self.assertLessEqual(T.MEMORY_TERM_GB, (44478 - 42042) / 1024)
        self.assertEqual(T.MEMORY_TERM_FROM_RENDER_MP, 0.0)            # At every render
        self.assertEqual((planner.RENDER_CAP_MP, planner.STAGE_OUTPUT_CAP_MP), (150.0, 150.0))
        for render, out, inp in ((15.4, 3.8, 1.0), (67.1, 16.8, 4.2), (156.8, 39.2, 9.8)):
            self.assertAlmostEqual(T.stage_peak_gb(render, out, inp), planner.stage_peak_gb(render, out, inp) - 2.37)
        for w, h in ((2800, 3500), (1920, 1080), (1200, 800), (3500, 2188)):
            own, bolt = E.turbo_plan(w, h, 2), planner.plan(w, h, 2, render_cap=T.RENDER_CAP_MP)
            self.assertEqual(own.stages[0].render_size, bolt.stages[0].render_size, (w, h))
            self.assertEqual(own.peak_ram_gb, round(planner.stage_peak(bolt.stages[0]) - 2.37, 1), (w, h))
            self.assertEqual(own.minutes, planner.with_times(planner.plan_501(w, h, 2, render_cap=156.8)).minutes)
            self.assertFalse(own.ram_limited)

    def test_the_full_setting_on_the_render_nodes(self):
        """EP1 (the full setting, proven): Turbo 2x of 2800 x 3500 and of 3500 x 2800 on a
        11200 x 14000 (156.8 MP), planned peak at most 59.0 GiB, no refusal. Redux keeps its supersample 1.5 plan."""
        for (w, h), render in (((2800, 3500), (11200, 14000)), ((3500, 2800), (14000, 11200))):
            for cap in (59.0, 122.2):
                own = E.turbo_plan(w, h, 2, cap)
                st, = own.stages
                self.assertEqual((getattr(own, 'engine', 'classic'), st.supersample, tuple(st.padded_size),
                                  tuple(st.render_size), st.render_mp), ('classic', 2.0, (w, h), render, 156.8))
                self.assertLessEqual(own.peak_ram_gb, 59.0)
                self.assertIsNone(E.turbo_plan_reason(own, cap))
                self.assertIsNone(E.turbo_refusal({'mode': 'turbo', 'scale': 2, 'preset': 'Default'}, E.turbo_info(),
                                                  planner.plan(w, h, 2, ram_cap_gb=cap), cap))
            self.assertEqual([s.supersample for s in planner.plan(w, h, 2, ram_cap_gb=59.0).stages], [1.5])

    def test_a_32_gb_pc_is_not_refused_1920_x_1080_on_bolts_figure(self):
        """Turbo's own term, so a 32 GB PC (29.2 and 29.5) takes 1920 x 1080 at 2x
        in Turbo, which Bolt refuses there ("needs about 31 GB"); 1280 x 1600 too. 2048 x 2048 needs more (about 37 GB)."""
        for cap in (29.2, 29.5):
            for w, h in ((1920, 1080), (1080, 1920), (1280, 1600)):
                self.assertIsNotNone(E.fast_plan_reason(planner.plan(w, h, 2, ram_cap_gb=cap)), (w, h, cap))
                self.assertIsNone(E.turbo_plan_reason(planner.plan(w, h, 2, ram_cap_gb=cap), cap), (w, h, cap))
                self.assertLessEqual(E.turbo_plan(w, h, 2, cap).peak_ram_gb, cap)
            p = planner.plan(2048, 2048, 2, ram_cap_gb=cap)
            reason = E.turbo_plan_reason(p, cap)
            self.assertIn(reason, ('memory', 'memory_all'))
            self.assertEqual(E.turbo_said(reason, p)[1].split(' of memory')[0], 'Turbo needs about 37 GB')

    def test_the_refusals_in_plain_words(self):
        info = E.turbo_info()
        eff = {'mode': 'turbo', 'scale': 2, 'preset': 'Default'}
        self.assertIsNone(E.turbo_refusal(eff, info, planner.plan(1200, 800, 2, ram_cap_gb=59.0)))
        self.assertEqual(E.turbo_refusal(dict(eff, scale=4), info),
                         ('scale', 'Turbo upscales 2× only. Use Redux for larger sizes.'))
        for look in ('Light', 'Strong', 'Custom'):
            self.assertEqual(E.turbo_refusal(dict(eff, preset=look), info),
                             ('look', 'Turbo works at Default only. Choose Default, or use Bolt or Redux for this Look.'))
        tested = 'Turbo has been tested on images up to 2800 × 3500 px (about 9.8 MP). Use Redux for larger images.'
        for w, h in ((4096, 2560), (3502, 2800)):
            for cap in (59.0, 122.8):
                self.assertEqual(E.turbo_refusal(eff, info, planner.plan(w, h, 2, ram_cap_gb=cap), cap), ('size', tested))
        self.assertEqual((E.TURBO_REFUSALS['size'], E.TURBO_REFUSALS['proven_size']), (tested, tested))
        for w, h in ((4096, 2304), (3872, 2420), (2800, 3500)):
            self.assertIsNone(E.turbo_refusal(eff, info, planner.plan(w, h, 2, ram_cap_gb=59.0), 59.0), (w, h))
        for (w, h), gb in (((3500, 2188), 50), ((2800, 3500), 59)):
            need = E.turbo_plan(w, h, 2).peak_ram_gb
            self.assertEqual(round(need), gb)
            for cap in (29.2, 44.6):
                reason, text = E.turbo_refusal(eff, info, planner.plan(w, h, 2, ram_cap_gb=cap), cap)
                self.assertIn(reason, ('memory', 'memory_all'), (w, h, cap))
                self.assertEqual(text, (E.TURBO_MEMORY if reason == 'memory' else E.TURBO_MEMORY_ALL).format(gb=need))
        self.assertEqual(E.turbo_refusal(eff, info, planner.plan(3500, 2188, 2, ram_cap_gb=29.2), 29.2)[0], 'memory_all')
        self.assertEqual(E.turbo_refusal(eff, info, planner.plan(3500, 2188, 2, ram_cap_gb=43.0), 43.0)[0], 'memory')
        self.assertIn('about 50 GB of memory', E.TURBO_MEMORY.format(gb=E.turbo_plan(3500, 2188, 2).peak_ram_gb))
        for text in E.TURBO_REFUSALS.values():
            self.assertTrue(text.endswith('.'))
            for word in ('Fast', 'Standard', 'Turbo mode'):
                self.assertNotIn(word, text)

    def test_the_run_is_one_card_with_bolts_stack_and_no_faster(self):
        p = planner.plan(1200, 800, 2, ram_cap_gb=59.0)
        want = {'mode': 'turbo', 'match_earlier': False, 'speed_stack': True, 'frozen': False, 'split': False,
                'factor': TURBO_FACTOR, 'faster': False}
        self.assertEqual(E.run_info('turbo', plan=p), want)
        self.assertEqual(E.run_info('turbo', match_earlier=True, split=True, cards=2, faster=True, plan=p), want)
        self.assertFalse(E.split_allowed('turbo'))
        self.assertEqual(E.eta_factor(mode='turbo'), TURBO_FACTOR)
        self.assertEqual(E.eta_factor(mode='turbo', cards=2), TURBO_FACTOR)

    def test_the_plan_cards_time_is_bolts_times_its_factor(self):
        p = planner.plan(1200, 800, 2, ram_cap_gb=59.0)
        fi = E.finish_info(p.minutes, fast_available=True, plan=p, cards={'standard': 1, 'fast': 1}, ram_cap_gb=59.0,
                           turbo=E.turbo_info())
        self.assertEqual(fi['turbo'], {'minutes': round(p.minutes * TURBO_FACTOR, 1), 'factor': TURBO_FACTOR,
                                       'plan_minutes': p.minutes})
        self.assertIsNone(fi['turbo_refusal'])
        self.assertEqual(fi['single']['turbo'], {'minutes': round(p.minutes * TURBO_FACTOR, 1), 'factor': TURBO_FACTOR,
                                                 'plan_minutes': p.minutes, 'cards': 1})
        # timed on Turbo's own plan, not on the lighter plan Redux gets for 2800 x 3500
        redux = planner.plan(2800, 3500, 2, ram_cap_gb=59.0)
        own = E.turbo_plan(2800, 3500, 2, 59.0)
        self.assertNotEqual(redux.minutes, own.minutes)
        fi = E.finish_info(redux.minutes, fast_available=True, plan=redux, ram_cap_gb=59.0, turbo=E.turbo_info())
        self.assertEqual(fi['turbo']['minutes'], round(own.minutes * TURBO_FACTOR, 1))
        self.assertIsNone(fi['turbo_refusal'])
        p4 = planner.plan(1200, 800, 4, ram_cap_gb=59.0)
        fi4 = E.finish_info(p4.minutes, fast_available=True, plan=p4, turbo=E.turbo_info())
        self.assertIsNone(fi4['turbo'])
        self.assertEqual(fi4['turbo_refusal'], {'reason': 'scale', 'message': E.TURBO_REFUSALS['scale']})
        self.assertIsNone(fi4['single']['turbo'])
        off = E.finish_info(p.minutes, fast_available=True, plan=p)           # no Turbo info given: no Turbo keys
        self.assertNotIn('turbo', off)

    def test_a_large_image_plan_is_never_turbos(self):
        """Turbo has no Large-image graph (engine/executor.py 'mode'): a plan the Large-image engine would run is refused in
        Turbo's words, and under REPLACE Turbo is judged and timed on the classic plan it stands in for."""
        from engine import banded_plan, executor
        forced = banded_plan.plan_forced(planner.plan(1200, 800, 2, ram_cap_gb=59.0), 59.0)
        self.assertEqual(getattr(forced, 'engine', 'classic'), 'banded')
        self.assertEqual(E.turbo_plan_refusal(forced), 'size')
        self.assertEqual(E.turbo_plan_refusal(forced.to_dict()), 'size')
        for w, h in ((3500, 2188), (1200, 800)):
            classic = planner.plan(w, h, 2, ram_cap_gb=59.0)
            with mock.patch.object(executor, 'every_plan_proven', return_value=True):
                rep = planner.plan(w, h, 2, ram_cap_gb=59.0, replace=True, mode='standard')
                mine = planner.plan(w, h, 2, ram_cap_gb=59.0, replace=True, mode='turbo')
            self.assertEqual(getattr(mine, 'engine', 'classic'), 'classic')
            self.assertEqual(getattr(mine, 'fallback', None), 'mode')
            if getattr(rep, 'engine', 'classic') == 'banded':
                self.assertIsNone(E.turbo_plan_refusal(rep), (w, h))
                fi = E.finish_info(rep.minutes, fast_available=True, plan=rep, turbo=E.turbo_info())
                self.assertEqual(fi['turbo']['minutes'], round(classic.minutes * TURBO_FACTOR, 1), (w, h))


class AdmissionIsTurbosOwn(On):
    """
    Default is admitted wherever Bolt 2x Default is, on every RAM class, and more (its own plan: its render cap and memory
    computer with more memory (EP4). Every Turbo plan is one classic supersample-2 stage, or a refusal in plain words naming
    the scale, the tested size or memory with its figure; never a lighter render, a second stage or the Large-image engine
    (EP3)."""
    SIZES = [(w, h) for w in (512, 1024, 1600, 2048, 2560, 2800, 3000, 3200, 3500, 3600, 3872, 4096, 5000)
             for h in (512, 1024, 1500, 2188, 2420, 2800, 3500)]
    CAPS = (13.5, 20.0, 29.2, 29.5, 36.0, 43.0, 44.6, 51.0, 59.0, 90.0, 122.2, 122.8)
    # EP3's grid: 16:10, 4:5, 1:1 and 2:1 from 256 px to 8192 px on the long side, on the 32, 48, 64 and 128 GB classes
    GRID = sorted({(L, max(64, round(L * a / b))) if a <= b else (max(64, round(L * b / a)), L)
                   for L in list(range(256, 8193, 128)) + [2800, 3500, 3872, 3958]
                   for a, b in ((10, 16), (5, 4), (1, 1), (1, 2))})
    CLASSES = (29.2, 44.6, 59.0, 122.2)

    def test_turbo_is_admitted_wherever_bolt_is(self):
        for w, h in self.SIZES:
            for cap in self.CAPS:
                p = planner.plan(w, h, 2, ram_cap_gb=cap)
                if E.fast_plan_reason(p) is None:
                    self.assertIsNone(E.turbo_plan_reason(p, cap), (w, h, cap))

    def test_turbo_is_never_stricter_than_bolt_on_any_card_or_ram_class(self):
        """
        own classic plan with the small-PC note Redux and Bolt carry, so Turbo is never refused where Bolt runs. The same 2x
        Default job, on every card (8 to 32 GB, Auto and Balanced) and every RAM class (the 32, 48, 64 and 128 GB classes and
        the caps between): where Bolt admits it (its plan, its memory, its graphics memory), Turbo admits it too, with no
        graphics-memory refusal, no lighter setting and the same small-PC note."""
        from service import media, ui_facts
        from tests.test_admission_vram import card, runner
        eff = {'mode': 'turbo', 'scale': 2, 'preset': 'Default'}
        info = E.turbo_info()
        compared = 0
        for cap in sorted(set(self.CAPS + self.CLASSES)):
            for w, h in self.SIZES + self.GRID[::5]:
                p = planner.plan(w, h, 2, ram_cap_gb=cap)
                if not p.ok or media.ram_refusal(p, cap) or E.fast_plan_reason(p) is not None:
                    continue
                own = E.turbo_plan(w, h, 2, cap)
                self.assertIsNone(E.turbo_plan_reason(p, cap), (w, h, cap))
                self.assertIsNone(E.turbo_refusal(eff, info, p, cap), (w, h, cap))
                self.assertFalse(own.ram_limited, (w, h, cap))
                codes = lambda q: sorted(x['code'] for x in ui_facts.plan_warnings(q, cap))   # noqa: E731
                self.assertEqual('small_pc' in codes(own), 'small_pc' in codes(p), (w, h, cap))
                self.assertNotIn('ram_limited', codes(own), (w, h, cap))
                for gb in (8, 12, 16, 24, 32):
                    for profile in ('auto', 'balanced'):
                        r = runner([card(gb)], profile, cap)
                        if r._vram_refusal(p.to_dict(), protect=False, cards=[0], mode='fast') is not None:
                            continue
                        self.assertIsNone(r._vram_refusal(own.to_dict(), protect=False, cards=[0], mode='turbo'),
                                          (w, h, cap, gb, profile))
                        compared += 1
        self.assertGreater(compared, 1000)

    def test_more_memory_never_loses_turbo(self):
        for w, h in self.SIZES + self.GRID:
            was = False
            for cap in sorted(set(self.CAPS + self.CLASSES)):
                now = E.turbo_plan_reason(planner.plan(w, h, 2, ram_cap_gb=cap), cap) is None
                self.assertTrue(now or not was, (w, h, cap))
                was = was or now

    def test_every_turbo_plan_is_one_supersample_2_stage_or_a_plain_refusal(self):
        eff = {'mode': 'turbo', 'scale': 2, 'preset': 'Default'}
        info = E.turbo_info()
        for w, h in self.GRID:
            for cap in self.CLASSES:
                own = E.turbo_plan(w, h, 2, cap)
                reason = E.turbo_plan_reason(own, cap)
                if not own.ok:          # the planner refuses Turbo's plan (a 2x output over 150 MP): above the tested size
                    self.assertEqual(reason, 'proven_size' if w * h > T.PROVEN_MAX_PADDED_PX else None, (w, h, cap))
                elif reason is None:
                    st, = own.stages
                    self.assertEqual((getattr(own, 'engine', 'classic'), st.supersample, st.factor), ('classic', 2.0, 2.0))
                    self.assertLessEqual(st.render_mp, T.RENDER_CAP_MP)
                    self.assertLessEqual(own.peak_ram_gb, cap)
                    self.assertFalse(own.ram_limited)
                else:
                    self.assertIn(reason, ('proven_size', 'memory', 'memory_all'), (w, h, cap))
                    code, text = E.turbo_refusal(eff, info, own, cap)
                    if reason == 'proven_size':
                        self.assertEqual((code, text), ('size', E.TURBO_REFUSALS['proven_size']))
                    else:
                        self.assertIn(f'about {own.peak_ram_gb:.0f} GB of memory', text, (w, h, cap))

    def test_no_card_rule_of_its_own(self):
        """No Reference-only or card-size rule: Turbo's admission reads the plan alone (the classic executor refuses no plan
        for graphics memory, 5.0.2's rule; a small card gets the spill note as Bolt's images do)."""
        import inspect
        src = inspect.getsource(E.turbo_plan_refusal) + inspect.getsource(E.turbo_refusal)
        for word in ('vram', 'mem_total', 'profile', 'balanced', 'reference'):
            self.assertNotIn(word, src.lower())


class TurbosTimeIsAnUpperBound(On):
    """
    fixed from measured timings by the other modes' upper-bound rule, before Turbo's rows are frozen. Turbo's factor is
    Bolt's factor (at least Bolt's largest measured share of the planner's minutes) x OF_BOLT; a Turbo image whose engine
    holds no classic image's models says its first-item cost, the next 10 s above the largest measured (ENGINE_START_S's
    rule). The service side is tests/test_integ_turbo.py."""

    def test_turbos_factor_rests_on_bolts_largest_measured_share(self):
        shares = E.BOLT_SHARES_MEASURED
        bolt = float(fast_recipe.describe()['factor'])
        self.assertEqual(bolt, 0.37)
        self.assertGreaterEqual(bolt, max(shares.values()))
        self.assertEqual(E.turbo_factor(), round(bolt * T.OF_BOLT, 3))
        self.assertGreaterEqual(E.turbo_factor(), round(max(shares.values()) * T.OF_BOLT, 3))
        # the planner's minutes the shares are read against are this tree's
        self.assertEqual(T.plan(2800, 3500, 2).minutes, 52.0)
        self.assertEqual(planner.plan(3500, 2188, 2, ram_cap_gb=59.0, mode='fast').minutes, 41.8)

    def test_the_first_item_cost_is_the_next_10_s_above_the_largest_measured(self):
        measured_s = {'Q-3: a fresh service against a warm engine': (17.38 - 14.0) * 60.0,
                      'RAM-MEASURE B4: the engine start and queue': 144.0, 'eng:sam-501: the slowest cold start': 183.0}
        top = max(measured_s.values())
        self.assertGreaterEqual(E.TURBO_FIRST_ITEM_S, top)
        self.assertEqual(E.TURBO_FIRST_ITEM_S, float(-(-int(top) // 10) * 10))
        self.assertGreaterEqual(E.ENGINE_START_S, 183.0)               # the rule as ENGINE_START_S follows it
        self.assertEqual(E.start_eta_s(10.0, TURBO_FACTOR, start_s=E.TURBO_FIRST_ITEM_S), round(210 + 600 * TURBO_FACTOR))
        self.assertEqual(E.start_eta_s(10.0, 0.7), round(190 + 600 * 0.7))     # every other start says what it said


class Names(unittest.TestCase):
    def test_the_words_a_person_reads(self):
        from service import naming, ui_facts
        self.assertEqual(naming.mode_label('turbo'), 'Turbo')
        self.assertEqual(ui_facts.NAME_RULE['mode_suffix']['turbo'], '_turbo')
        from service.runner import mode_suffix
        self.assertEqual([mode_suffix(m) for m in ('standard', 'fast', 'turbo', None)], ['', '_bolt', '_turbo', ''])
        self.assertNotIn('turbo', controls.MODES)            # engine/controls.py is 5.0.1's, frozen (G0c)


if __name__ == '__main__':
    unittest.main()


class TheLorasOwnCheck(On):
    """Turbo's LoRA is read in the background probe, as Bolt's is (FCK3), in its own cache: the two files have the same size,
    so only the sha256 tells them apart, and one must never evict the other's hash (a 787 MB file read again each round)."""
    def stub(self, td):
        from types import SimpleNamespace
        from service import runner as R
        logs = []
        s = SimpleNamespace(mode='comfy', cfg=SimpleNamespace(models_dir=td / 'models', claude_models_dir=td / 'claude'),
                            log=SimpleNamespace(log=lambda *a, **k: logs.append((a, k))), _turbo_files_ok=None,
                            _turbo_hashes={}, _fast_hashes={('bolt', 1, 1): 'kept'})
        for name in ('_turbo_check_due', '_turbo_files_check', '_turbo_file_mismatch', '_turbo_files_pending'):
            setattr(s, name, getattr(R.Runner, name).__get__(s))
        return s, logs

    def test_the_file_is_checked_by_size_and_sha256(self):
        import hashlib
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            good = b'turbo-lora-bytes'
            lora = dict(T.LORA, bytes=len(good), sha256=hashlib.sha256(good).hexdigest())
            with mock.patch.dict(T.LORA, lora):
                s, logs = self.stub(td)
                self.assertTrue(s._turbo_files_pending())
                self.assertFalse(s._turbo_files_check())                    # missing
                (td / 'claude' / 'loras').mkdir(parents=True)
                f = td / 'claude' / 'loras' / T.LORA['file']
                f.write_bytes(b'x' * len(good))                              # the right size, the wrong file
                self.assertIn('sha256', s._turbo_file_mismatch(f, T.LORA))
                f.write_bytes(good)
                os.utime(f, ns=(1, 2))
                self.assertIsNone(s._turbo_file_mismatch(f, T.LORA))
                s._turbo_files_ok = None
                self.assertTrue(s._turbo_files_check())
                self.assertEqual(s._fast_hashes, {('bolt', 1, 1): 'kept'})  # Bolt's cache is its own
                self.assertEqual(len(s._turbo_hashes), 1)
                self.assertTrue(any(a[1] == 'turbo_files' for a, _ in logs))

    def test_the_check_is_due_only_on_the_real_engine_while_turbo_is_on(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            s, _ = self.stub(Path(d))
            self.assertTrue(s._turbo_check_due())
            s.mode = 'fake'
            self.assertFalse(s._turbo_check_due())
            self.assertTrue(s._turbo_files_check())                         # nothing read
        with mock.patch.dict(os.environ, {'CU_TURBO': '0'}):
            s.mode = 'comfy'
            self.assertFalse(s._turbo_check_due())


class TheEnginesNodeCheck(unittest.TestCase):
    def test_turbos_nodes_are_asked_for_only_while_it_is_on(self):
        from service import workers
        for p in dev(False):
            p.start()
            self.addCleanup(p.stop)
        off = set(workers.required_classes())
        self.assertFalse({'SamplerCustom', 'KSamplerSelect', 'BasicScheduler'} & off)
        with mock.patch.dict(os.environ, {'CU_TURBO': '1'}):
            on = set(workers.required_classes())
        self.assertEqual(on - off, {'SamplerCustom', 'KSamplerSelect', 'BasicScheduler'})
