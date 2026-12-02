"""5.0.2's identity rule (engine design, section 3): every plan 5.0.1 makes keeps its plan, its graphs byte for byte and so its
pixels. The Large-image engine takes only plans 5.0.1 refuses.

- G0a: planner.plan's dict equals the published planner's (tests/fixtures/planner_5_0_1.py, engine/planner.py of 5.0.1
  verbatim) on a grid of sizes x factors x caps wherever 5.0.1 accepts, and wherever it refuses while the Large-image engine
  is unproven; plan_501's source is 5.0.1's plan() text; the 5.0.0-beta.1 plans the Beta ran still plan the same stages.
- G0b: the sha256 of every pass graph of those plans, across the product's option sets, equals the record made from the 5.0.1
  tree (tests/fixtures/g0_identity_5_0_1.json, written by tests/fixtures/g0_identity.py from the 5.0.1 tree, read-only).
- G0c: the classic engine's files (graph builders, Bolt recipe, node pack and its manifest) keep 5.0.1's code, comments aside.

v6 (v6b:memory-port, 28 Nov 2026): G0a and G0b stay against 5.0.1's record, with every v6
flag off. G0c cannot hold byte for byte, because v6 edits the classic engine by design (the speed port), so v6 registers its
own diff on top of 5.0.2's: tests/fixtures/classic_v6.diff and classic_v6.json (tests/fixtures/classic_v6_record.py). Undoing
v6's diff and then 5.0.2's gives 5.0.1's code, comments aside; the definitions v6 changes are named, and none is one
the Large-image engine takes from the classic pack.

5.0.2's two registered exceptions (tests/test_sam_lean_and_times.py):
- times: a plan's and its stages' `minutes` are 5.0.2's honest minutes (engine/planner.py stage_minutes_502), never below
  5.0.1's; every other key of every plan is 5.0.1's;
- SAM: a protect-on stage whose padded input is above planner.SAM_STOCK_MAX_MP takes ClaudeSAM3DetectLean in place of
  SAM3_Detect (same inputs, same node ids). Those graphs are listed in tests/fixtures/sam_lean_5_0_2.json; with that class
  read back as SAM3_Detect every graph is 5.0.1's byte for byte. graph_v5t.py, the classic pack's __init__.py and its
  MANIFEST.json differ from 5.0.1's by exactly the registered diff (tests/fixtures/sam_lean_5_0_2.diff), and the pack gains
  one file, sam_lean.py.

Sizes only; no image is read."""
import importlib.util
import inspect
import json
import unittest
from pathlib import Path
from unittest import mock

from engine import banded_plan, controls, planner
from service import settings

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / 'fixtures'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P501 = _load('planner_5_0_1_fixture', FIX / 'planner_5_0_1.py')
BETA = _load('beta_planner_for_identity', FIX / 'beta_planner_5_0_0b1.py')
G0 = _load('g0_identity_for_tests', FIX / 'g0_identity.py')
RECORD = json.loads((FIX / 'g0_identity_5_0_1.json').read_text(encoding='utf8'))
EXCEPTION = json.loads((FIX / 'sam_lean_5_0_2.json').read_text(encoding='utf8'))
V6 = json.loads((FIX / 'classic_v6.json').read_text(encoding='utf8'))

SIZES = [(w, h) for w in (64, 512, 777, 1000, 1280, 1600, 2048, 2188, 2800, 3000, 3500, 3840, 4096, 5000, 6000, 8000)
         for h in (64, 512, 777, 1600, 2188, 2400, 2800, 3500, 4000, 5000)]
CAPS = (None, 45.2, 59.0, 61.2, 100.0, 122.2)


def mp(s):
    return s[0] * s[1] / 1e6


def assert_501_but_the_minutes(case, new, old, where):
    """new's dict is old's but for the minutes (the registered time exception), which are 5.0.2's and never below 5.0.1's."""
    a, b = new.to_dict(), old.to_dict()
    strip = lambda d: dict({k: v for k, v in d.items() if k != 'minutes'},
                           stages=[{k: v for k, v in s.items() if k != 'minutes'} for s in d['stages']])
    case.assertEqual(strip(a), strip(b), where)
    if not old.ok:
        case.assertEqual(a, b, where)
        return
    for s in new.stages:
        case.assertEqual(s.minutes, round(planner.stage_minutes_502(mp(s.render_size), mp(s.padded_size), mp(s.output_size)), 1))
    case.assertEqual(new.minutes, round(sum(s.minutes for s in new.stages), 1))
    case.assertGreaterEqual(new.minutes, old.minutes, where)


class G0aThePlannerIs501(unittest.TestCase):
    def test_every_plan_501_accepts_is_501s_dict(self):
        n = 0
        for w, h in SIZES:
            for f in controls.SCALES:
                for cap in CAPS:
                    old = P501.plan(w, h, f, ram_cap_gb=cap)
                    if not (old.ok and (cap is None or old.peak_ram_gb <= cap)):
                        continue
                    n += 1
                    new = planner.plan(w, h, f, ram_cap_gb=cap)
                    assert_501_but_the_minutes(self, new, old, (w, h, f, cap))
                    self.assertEqual(new.engine, 'classic', (w, h, f, cap))
                    self.assertNotIn('engine', new.to_dict())
                    self.assertNotIn('banded', new.to_dict())
        self.assertGreater(n, 800)

    def test_every_plan_501_refuses_is_501s_refusal_while_the_new_engine_is_unproven(self):
        unproven = {k: 0.0 for k in banded_plan.BANDED_PROVEN_MP}               # the figures before the release step
        n = 0
        with mock.patch.dict(banded_plan.BANDED_PROVEN_MP, unproven):
            for w, h in SIZES:
                for f in controls.SCALES:
                    for cap in CAPS:
                        old = P501.plan(w, h, f, ram_cap_gb=cap)
                        if old.ok and (cap is None or old.peak_ram_gb <= cap):
                            continue
                        n += 1
                        assert_501_but_the_minutes(self, planner.plan(w, h, f, ram_cap_gb=cap), old, (w, h, f, cap))
        self.assertGreater(n, 100)

    def test_with_the_release_sizes_a_plan_501_refuses_is_501s_refusal_or_a_large_image_plan_within_them(self):
        """The shipped figures (tests/test_release_proven_sizes.py): where 5.0.1 refuses, the answer is 5.0.1's refusal or a
        Large-image plan whose output is within its machine class's limit (the RAM rule: banded_plan.class_limit_mp) and
        within the proven size of the class whose constants it runs with, never a changed classic plan."""
        n = banded = 0
        for w, h in SIZES:
            for f in controls.SCALES:
                for cap in CAPS:
                    old = P501.plan(w, h, f, ram_cap_gb=cap)
                    if old.ok and (cap is None or old.peak_ram_gb <= cap):
                        continue
                    n += 1
                    new = planner.plan(w, h, f, ram_cap_gb=cap)
                    if new.engine == 'banded':
                        banded += 1
                        mc = banded_plan.machine_class(cap)
                        mp = new.output_size[0] * new.output_size[1] / 1e6
                        self.assertLessEqual(mp, banded_plan.class_limit_mp(mc), (w, h, f, cap))
                        self.assertLessEqual(mp, banded_plan.BANDED_PROVEN_MP[new.banded['machine_class']], (w, h, f, cap))
                        self.assertIn(new.banded['machine_class'], [mc] + banded_plan._classes_below(mc))
                    else:
                        assert_501_but_the_minutes(self, new, old, (w, h, f, cap))
        self.assertGreater(n, 100)
        with mock.patch.object(banded_plan, 'BXF_AVAILABLE', True):            # a table in place, as on a measured processor
            some = [planner.plan(w, h, 4, ram_cap_gb=59.0).engine for w, h in ((3500, 2188), (2800, 3500))]
        self.assertEqual(some, ['banded', 'banded'])

    def test_plan_501_is_the_published_plan_text(self):
        new = inspect.getsource(planner.plan_501).replace('def plan_501(', 'def plan(', 1)
        self.assertEqual(new, inspect.getsource(P501.plan))
        for name in ('stage_peak_gb', 'stage_peak', '_pad_unit', '_pad_to', 'stage_minutes', '_lists'):
            self.assertEqual(inspect.getsource(getattr(planner, name)), inspect.getsource(getattr(P501, name)), name)
        for name in ('STAGE_FACTORS', 'SUPERSAMPLES', 'RENDER_CAP_MP', 'STAGE_OUTPUT_CAP_MP', 'MIN_SIDE', 'MAX_INPUT_MP',
                     'MAX_SIDE', 'PEAK_BASE_GB', 'PEAK_PER_RENDER_MP', 'PEAK_PER_OUTPUT_MP', 'PEAK_PER_INPUT_MP', 'PEAK_MARGIN'):
            self.assertEqual(getattr(planner, name), getattr(P501, name), name)

    def test_the_fixture_is_501s_planner(self):
        self.assertEqual(G0._file_sha(FIX / 'planner_5_0_1.py'), RECORD['planner_sha256'])

    def test_a_classic_record_reads_back_as_classic(self):
        d = planner.plan(2048, 2048, 2, ram_cap_gb=59.0).to_dict()
        self.assertFalse(banded_plan.is_banded(d))
        self.assertFalse(banded_plan.is_banded(json.loads(json.dumps(d))))

    def test_the_betas_plans_keep_their_stages(self):
        for total in (47.7, 61.56, 127.37):
            cap = settings.default_ram_cap_gb(total)
            for w, h in SIZES:
                for f in controls.SCALES:
                    old = BETA.plan(w, h, f)
                    if not old.ok or old.peak_ram_gb > settings.beta_default_ram_cap_gb(total):
                        continue
                    new = planner.plan(w, h, f, ram_cap_gb=cap)
                    self.assertEqual([(s.factor, s.supersample, s.padded_size, s.render_size, s.output_size) for s in new.stages],
                                     [(s.factor, s.supersample, s.padded_size, s.render_size, s.output_size) for s in old.stages])
                    self.assertEqual(new.engine, 'classic')

    def test_with_the_new_engine_proven_501s_plans_are_still_501s(self):
        """Even with the Large-image engine admitted at every size, no plan 5.0.1 accepts moves to it (section 3.1)."""
        big = {k: 10_000.0 for k in banded_plan.BANDED_PROVEN_MP}
        with mock.patch.dict(banded_plan.BANDED_PROVEN_MP, big):
            for w, h in SIZES:
                for f in controls.SCALES:
                    for cap in CAPS:
                        old = P501.plan(w, h, f, ram_cap_gb=cap)
                        if old.ok and (cap is None or old.peak_ram_gb <= cap):
                            assert_501_but_the_minutes(self, planner.plan(w, h, f, ram_cap_gb=cap), old, (w, h, f, cap))


class G0bGraphsAre501s(unittest.TestCase):
    """The graphs of the 5.0.1 tree's plans, recomputed with this tree's builders, equal the 5.0.1 record byte for byte."""

    @classmethod
    def setUpClass(cls):
        cls.now = G0.compute(ROOT)

    def test_counts(self):
        self.assertEqual(self.now['counts'], RECORD['counts'])
        self.assertGreater(RECORD['counts']['graphs'], 1500)

    def test_every_pass_graph_is_501s_with_the_lean_class_read_back(self):
        for name, rec in RECORD['graphs'].items():
            got = self.now['graphs_stock_view'][name]
            diff = sorted(k for k in rec if got.get(k) != rec[k])
            self.assertEqual(diff, [], name)
            self.assertEqual(sorted(got), sorted(rec), name)

    def test_the_graphs_that_differ_are_the_recorded_exception(self):
        n = 0
        for name, rec in RECORD['graphs'].items():
            got = self.now['graphs'][name]
            changed = sorted(k for k in rec if got.get(k) != rec[k])
            self.assertEqual(changed, EXCEPTION['graphs'].get(name, []), name)
            for key in changed:
                pw, ph = (int(v) for v in key.split('/')[0].split('x'))
                self.assertGreater(pw * ph / 1e6, planner.SAM_STOCK_MAX_MP, key)
                n += 1
        self.assertEqual(n, EXCEPTION['counts']['graphs'])
        self.assertGreater(n, 0)
        for name in ('protect_off', 'bolt', 'bolt_live_detailed_balanced'):
            self.assertNotIn(name, EXCEPTION['graphs'])

    def test_every_stage_above_the_ceiling_with_protect_on_is_in_the_exception(self):
        above = sorted(k for k in RECORD['graphs']['base']
                       if mp([int(v) for v in k.split('/')[0].split('x')]) > planner.SAM_STOCK_MAX_MP)
        self.assertEqual(EXCEPTION['graphs']['base'], above)
        self.assertEqual(EXCEPTION['counts']['stages_above'], len(above))

    def test_the_exception_record_is_this_trees(self):
        now = G0.sam_exception(ROOT)
        self.assertEqual(now.pop('classic_tree_sha256'), V6['classic_tree_sha256'])     # v6's pack (classic_v6.json)
        self.assertEqual(now, {k: v for k, v in EXCEPTION.items() if k != 'classic_tree_sha256'})
        self.assertEqual(EXCEPTION['sam_stock_max_mp'], planner.SAM_STOCK_MAX_MP)

    def test_chains_and_previews(self):
        self.assertEqual(self.now['other_graphs_stock_view'], RECORD['other_graphs'])
        changed = sorted(k for k in RECORD['other_graphs'] if self.now['other_graphs'][k] != RECORD['other_graphs'][k])
        self.assertEqual(changed, EXCEPTION['other_graphs'])
        # At the measured ceiling (33 MP, eng:prove P1) no chain or preview of the record changes: the third stage of
        # chain/1280x1600 has a 5120 x 6400 (32.8 MP) input, at or below 33 MP, so it keeps SAM3_Detect as in 5.0.1.
        self.assertEqual(changed, [])

    def test_the_plans_of_the_record(self):
        self.assertEqual(self.now['plans'], RECORD['plans'])


def parse_diff(path):
    """{relative file: [(new start line, old lines, new lines)]} of a unified diff written by difflib."""
    import re
    out, cur = {}, None
    for line in Path(path).read_text(encoding='utf8').splitlines(True):
        if line.startswith('--- '):
            continue
        if line.startswith('+++ '):
            cur = out.setdefault(line[4:].strip().split('\t')[0], [])
            continue
        m = re.match(r'@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@', line)
        if m:
            cur.append((int(m.group(1)), [], []))
            continue
        tag, body = line[:1], line[1:]
        if tag in (' ', '-'):
            cur[-1][1].append(body)
        if tag in (' ', '+'):
            cur[-1][2].append(body)
    return out


def reverse_patch(data, hunks):
    """Undo a unified diff's hunks on a file's bytes (its own line ends kept); raises if a hunk's new side is not in the file
    where the diff says."""
    lines = data.decode('utf8').splitlines(True)
    eol = '\r\n' if lines and lines[0].endswith('\r\n') else '\n'
    for new_start, old_lines, new_lines in sorted(hunks, key=lambda h: -h[0]):
        i = new_start - 1
        if [x.rstrip('\r\n') for x in lines[i:i + len(new_lines)]] != [x.rstrip('\r\n') for x in new_lines]:
            raise AssertionError(f'the hunk at line {new_start} is not in the file as registered')
        lines[i:i + len(new_lines)] = [x.rstrip('\r\n') + eol for x in old_lines]
    return ''.join(lines).encode('utf8')


class G0cClassicFilesAreFrozen(unittest.TestCase):
    DIFF = FIX / 'sam_lean_5_0_2.diff'
    DIFF_V6 = FIX / 'classic_v6.diff'          # v6's registered diff, applied after 5.0.2's

    def test_frozen_files(self):
        changed = parse_diff(self.DIFF)
        self.assertEqual(sorted(changed), ['engine/graph_v5t.py', 'node_pack/MANIFEST.json',
                                           'node_pack/claude_creative/__init__.py'])
        self.assertEqual(sorted(parse_diff(self.DIFF_V6)), sorted(changed))
        for rel, sha in RECORD['frozen'].items():
            if rel not in changed:
                self.assertEqual(G0._file_sha(ROOT / rel), sha, rel)
                if rel in RECORD['frozen_code_tokens']:          # its code is 5.0.1's, token for token
                    self.assertEqual(G0.code_tokens_sha256((ROOT / rel).read_bytes()), RECORD['frozen_code_tokens'][rel], rel)

    def test_the_changed_classic_files_are_501s_plus_the_registered_diff(self):
        import hashlib
        v6 = parse_diff(self.DIFF_V6)
        for rel, hunks in parse_diff(self.DIFF).items():
            old = reverse_patch(reverse_patch((ROOT / rel).read_bytes(), v6.get(rel, [])), hunks)
            self.assertEqual(hashlib.sha256(old).hexdigest(), RECORD['frozen'][rel], rel)
            if rel in RECORD['frozen_code_tokens']:
                self.assertEqual(G0.code_tokens_sha256(old), RECORD['frozen_code_tokens'][rel], rel)

    def test_v6_changes_only_its_registered_definitions_and_none_the_large_image_engine_takes(self):
        rec_v6 = _load('classic_v6_record', FIX / 'classic_v6_record.py')
        v6 = parse_diff(self.DIFF_V6)
        for rel, names in V6['changed_definitions'].items():
            base = reverse_patch((ROOT / rel).read_bytes(), v6[rel]).decode('utf8')
            self.assertEqual(rec_v6.changed_defs(base, (ROOT / rel).read_bytes().decode('utf8')), names, rel)
        self.assertEqual(V6['changed_definitions'], {'engine/graph_v5t.py': ['HALO_MODES', 'apply_halo_reduction',
                                                                             'apply_speed_port'],
                                                     'node_pack/claude_creative/__init__.py':
                                                         ['ClaudeUpscaleModelTiled', 'ClaudeV4Finish', '_dat2_masks']})
        # what node_pack/claude_banded takes from the classic pack: shadow_toe_u8, the lean SAM class, and the modules
        # v4finish, noise, live and spot_timing (whose files are frozen above)
        used = {'shadow_toe_u8', 'ClaudeSAM3DetectLean', 'NODE_CLASS_MAPPINGS'}
        self.assertFalse(used & set(V6['changed_definitions']['node_pack/claude_creative/__init__.py']))

    def test_the_pack_gains_only_the_lean_sam_file(self):
        """5.0.2 adds sam_lean.py; v6 adds the speed port's two files and Halo Reduction (beta)'s (classic_v6.json)."""
        import hashlib
        pack = ROOT / 'node_pack' / 'claude_creative'
        files = sorted(p.relative_to(pack).as_posix() for p in pack.rglob('*.py') if '__pycache__' not in p.parts)
        self.assertEqual(files, sorted(['__init__.py', 'imageops.py', 'live.py', 'noise.py', 'spot.py', 'spot_timing.py',
                                        'v4finish.py', 'sam_lean.py', 'dat_fast.py', 'v4finish_par.py',
                                        'v4finish_halo.py']))
        for rel, sha in list(EXCEPTION['new_files'].items()) + list(V6['new_files'].items()):
            self.assertEqual(hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), sha, rel)

    def test_the_classic_node_pack_is_its_manifest(self):
        from service import config
        res = config.verify_node_pack(ROOT / 'node_pack' / 'claude_creative')
        self.assertTrue(res['ok'], res)
        self.assertEqual(res['tree_sha256'], json.loads((ROOT / 'node_pack' / 'MANIFEST.json').read_text())['tree_sha256'])
        self.assertEqual(res['tree_sha256'], V6['classic_tree_sha256'])


if __name__ == '__main__':
    unittest.main()
