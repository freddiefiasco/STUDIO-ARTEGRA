"""v6 speed port: F1, the threaded CPU finish (ClaudeV4Finish `threads`, v4finish_par.py revision 3),
and D1, DAT2's shifted-window masks built on the GPU (ClaudeUpscaleModelTiled `fast`, dat_fast.py). Both change no pixel.

- Graph identity: with every flag at its shipped value, every Redux, Bolt and mask graph is the Beta's byte for byte;
  with SPEED_PORT_PROVEN on, the only differences are `threads` on each ClaudeV4Finish and `fast` on each DAT2 node.
- The rule table: proven x planned memory x profile x topology x size range.
- F1 parity in the engine's own Python (set CU_ENGINE_PYTHON to it; skipped otherwise): digest equality with v4_finish
  at threads 1, 2, 3 and 8 on the synthetic MANY frame and on odd wide and tall frames with protect absent, all-ones and
  all-zeros, each in its own process with a 600 s timeout, and nothing held by the threaded finish at its end."""
import hashlib
import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from engine import controls, fast_recipe, graph_v5t, planner
from service import build_channel, engine_options, memory_policy, workers

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / 'node_pack' / 'claude_creative'


def canon(g):
    return json.dumps(g, sort_keys=False, separators=(',', ':'))


def graphs():
    """Every kind of stage graph the product builds (with names fixed)."""
    out = []
    for preset in ('Light', 'Default', 'Strong', 'Heavy', 'Extreme'):
        p, _ = controls.resolve({'preset': preset, 'protect': list(controls.PROTECT_ORDER)})
        pk = controls.stage_params(p, 0)
        for stack in (True, False):
            for live in graph_v5t.PRODUCT_LIVE_MODES:
                for cf in (True, False):
                    g, info = graph_v5t.build_product('in.png', 1024, 768, pk, 'x', speed_stack=stack, live_preview=live,
                                                      creative_first=cf)
                    out.append((f'redux {preset} stack={stack} {live} cf={cf}', g, info))
        if preset in fast_recipe.LOOKS:
            g, info = fast_recipe.build('in.png', 1024, 768, pk, 'x', live_preview='rough')
            out.append((f'bolt {preset}', g, info))
    p, _ = controls.resolve({'preset': 'Default'})
    g, info = graph_v5t.build_product('in.png', 1000, 504, controls.stage_params(p, 2), 'x', f=1.5, s=2)
    out.append(('redux 1.5x stage', g, info))
    return out


class GraphIdentity(unittest.TestCase):
    def test_off_is_the_same_graph_object_and_bytes(self):
        for name, g, _ in graphs():
            before = canon(g)
            self.assertIs(graph_v5t.apply_speed_port(g, 0, False), g, name)
            self.assertEqual(canon(g), before, name)

    def test_on_changes_only_threads_and_fast(self):
        for name, g, _ in graphs():
            on = graph_v5t.apply_speed_port(g, 8, True)
            self.assertEqual(sorted(on), sorted(g), name)
            for k, n in g.items():
                diff = {a for a in set(n['inputs']) | set(on[k]['inputs']) if n['inputs'].get(a, '<absent>') != on[k]['inputs'].get(a, '<absent>')}
                if n['class_type'] == 'ClaudeV4Finish':
                    self.assertEqual((diff, on[k]['inputs']['threads']), ({'threads'}, 8), name)
                elif n['class_type'] == 'ClaudeUpscaleModelTiled':
                    self.assertEqual((diff, on[k]['inputs']['fast']), ({'fast'}, True), name)
                else:
                    self.assertEqual(diff, set(), (name, k, n['class_type']))
                self.assertEqual(n['class_type'], on[k]['class_type'])
            self.assertNotIn('threads', json.dumps(g))       # the input graph was not touched
            self.assertEqual(sum(1 for n in on.values() if n['class_type'] == 'ClaudeV4Finish'), 1)

    def test_threads_only_and_fast_only(self):
        _, g, _ = graphs()[0]
        t = graph_v5t.apply_speed_port(g, 3, False)
        f = graph_v5t.apply_speed_port(g, 0, True)
        self.assertFalse(any('fast' in n['inputs'] for n in t.values()))
        self.assertFalse(any('threads' in n['inputs'] for n in f.values()))

    def test_bad_values_are_refused(self):
        _, g, _ = graphs()[0]
        for bad in (-1, 65, True, 2.0, '8'):
            with self.assertRaises(ValueError):
                graph_v5t.apply_speed_port(g, bad, False)
        with self.assertRaises(ValueError):
            graph_v5t.apply_speed_port(g, 0, 1)

    def test_shipped_flags_are_off(self):
        self.assertFalse(engine_options.SPEED_PORT_PROVEN)
        self.assertFalse(engine_options.SPEED_BALANCED_PROVEN)
        self.assertFalse(engine_options.SPEED_MULTI_PROVEN)
        self.assertFalse(engine_options.V1_BOLT or engine_options.V1_REDUX or engine_options.V1_BALANCED)
        with mock.patch.dict(os.environ, {'CU_SPEED_PORT': ''}):
            self.assertFalse(engine_options.speed_port_on())

    def test_the_start_check_asks_for_the_new_inputs_only_while_the_port_may_run(self):
        with mock.patch.dict(os.environ, {'CU_SPEED_PORT': ''}):
            off = workers.required_inputs()
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {'CU_SPEED_PORT': '1'}):
            on = workers.required_inputs()      # the proof switch is read in a developer build only
        self.assertNotIn('threads', off['ClaudeV4Finish'])
        self.assertNotIn('fast', off['ClaudeUpscaleModelTiled'])
        self.assertIn('threads', on['ClaudeV4Finish'])
        self.assertIn('fast', on['ClaudeUpscaleModelTiled'])


class TheRule(unittest.TestCase):
    STAGE = {'speed': True, 'output_size': [4096, 4096]}

    def rule(self, stage=None, profile='reference', procs=1, shared=False, cpus=24, on='1', bal='', multi=''):
        env = {'CU_SPEED_PORT': on, 'CU_SPEED_BALANCED': bal, 'CU_SPEED_MULTI': multi}
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, env):
            return engine_options.speed_port_for(stage or self.STAGE, profile, procs, shared, logical_cpus=cpus)

    def test_table(self):
        self.assertEqual(self.rule(on=''), (0, False, 'not_proven'))
        # a stage with Halo Reduction (beta) keeps 5.0.1's finish: F1 has no halo path (v6b:engine-fix)
        self.assertEqual(self.rule(stage=dict(self.STAGE, dehalo_f=2.0)), (0, False, 'halo'))
        self.assertEqual(self.rule(), (8, True, None))
        self.assertEqual(self.rule(stage={'output_size': [4096, 4096]}), (0, False, 'not_planned'))
        self.assertEqual(self.rule(stage={'speed': False, 'output_size': [4096, 4096]}), (0, False, 'memory'))
        self.assertEqual(self.rule(profile='balanced'), (0, False, 'balanced_not_proven'))
        self.assertEqual(self.rule(profile='balanced', bal='1'), (8, True, None))
        self.assertEqual(self.rule(procs=2), (0, False, 'multi_not_proven'))
        self.assertEqual(self.rule(shared=True), (0, False, 'multi_not_proven'))
        self.assertEqual(self.rule(procs=2, multi='1', cpus=48), (8, True, None))
        self.assertEqual(self.rule(shared=True, multi='1', cpus=48), (8, True, None))
        # F1's measured range: outputs up to 36.86 MP; larger stages keep D1 only
        self.assertEqual(self.rule(stage={'speed': True, 'output_size': [7000, 5265]}), (8, True, None))   # 36.855 MP
        self.assertEqual(self.rule(stage={'speed': True, 'output_size': [7000, 5600]}), (0, True, None))   # 39.2 MP
        self.assertEqual(self.rule(stage=planner.plan(2048, 2048, 2, ram_cap_gb=59, speed_port=True).stages[0]),
                         (8, True, None))

    def test_threads(self):
        self.assertEqual(engine_options.finish_threads(48, 2), 8)
        self.assertEqual(engine_options.finish_threads(48, 1), 8)
        self.assertEqual(engine_options.finish_threads(24, 1), 8)     # a render node
        self.assertEqual(engine_options.finish_threads(8, 1), 4)
        self.assertEqual(engine_options.finish_threads(4, 1), 2)
        self.assertEqual(engine_options.finish_threads(1, 1), 2)
        self.assertEqual(engine_options.finish_threads(None, 3), 2)


class NodePack(unittest.TestCase):
    def test_the_pack_declares_both_inputs_and_its_manifest_covers_the_new_modules(self):
        init = (PACK / '__init__.py').read_text(encoding='utf8')
        self.assertIn('"threads": ("INT", {"default": 0, "min": 0, "max": 64})', init)
        self.assertIn('"optional": {"fast": ("BOOLEAN", {"default": False})}', init)
        self.assertIn('if int(threads) > 0:', init)
        self.assertNotIn('margin_tiled_upscale_la', init)              # D2 (the look-ahead tiler) is not ported
        self.assertNotIn('precision', init)
        self.assertNotIn('fc_probe', init)
        man = json.loads((PACK.parent / 'MANIFEST.json').read_text(encoding='utf8'))
        for name in ('v4finish_par.py', 'dat_fast.py', '__init__.py'):
            self.assertEqual(man['files'][name]['sha256'], hashlib.sha256((PACK / name).read_bytes()).hexdigest(), name)

    def test_the_modules_are_revision_3_and_the_audited_d1(self):
        """The ported files equal the research pack's revision 3 (sha256 ccaf4dd9...) and D1 (b3cf6c76...) in code: only
        a machine name in two docstrings and a comment was replaced."""
        import ast
        par = (PACK / 'v4finish_par.py').read_text(encoding='utf8')
        dat = (PACK / 'dat_fast.py').read_text(encoding='utf8')
        self.assertIn("SCHED = dict(post_src_at='fin', sky_at='post', csrc_at='window', fin_src_at='lf', strip_window=2, "
                      "band_par=5, own_mixlf=True)", par)
        self.assertIn("DAT_SHA256 = {'9e7b8e8926fb905275a5d8a29fcc185210f85e38ba8e41f82d80f816d98bd121'}", dat)
        self.assertEqual(set(engine_options.DAT2_AUDITED_SHA256), {'9e7b8e8926fb905275a5d8a29fcc185210f85e38ba8e41f82d80f816d98bd121'})
        ast.parse(par)
        ast.parse(dat)


ENGINE_PYTHON = os.environ.get('CU_ENGINE_PYTHON', '').strip()
CASES = [('MANY', t, 'mask') for t in (1, 2, 3, 8)] + [('WIDE', t, p) for t in (1, 8) for p in ('none', 'ones', 'zeros')] \
    + [('TALL', t, 'mask') for t in (2, 3)]


@unittest.skipUnless(ENGINE_PYTHON and Path(ENGINE_PYTHON).is_file(),
                     "F1 parity runs in the engine's own Python: set CU_ENGINE_PYTHON to it (torch, numpy, scipy, PIL)")
class FinishParity(unittest.TestCase):
    def run_case(self, case):
        name, threads, protect = case
        r = subprocess.run([ENGINE_PYTHON, '-B', '-I', str(Path(__file__).with_name('finish_parity_worker.py')), str(PACK), name,
                            str(threads), protect], capture_output=True, text=True, timeout=600,
                           creationflags=0x00004000 if os.name == 'nt' else 0)
        self.assertEqual(r.returncode, 0, (case, r.stderr[-2000:]))
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_digest_equal_at_every_threads_value(self):
        with ThreadPoolExecutor(max_workers=3) as ex:
            rows = list(ex.map(self.run_case, CASES))
        for case, row in zip(CASES, rows):
            self.assertTrue(row['equal'], (case, row))
            self.assertEqual(row['held_at_end'], [], case)
            self.assertEqual(row['module_sha256'], hashlib.sha256((PACK / 'v4finish_par.py').read_bytes()).hexdigest())
        many = [r for r in rows if r['frame'] == 'MANY']
        for r in many:      # the synthetic frame exercises the component paths (more than 256 components, kept ones)
            c = r['cover'] or {}
            self.assertGreater(c.get('litter_components', 0), 256, c)
            self.assertGreater(c.get('hardware_components', 0), 256, c)


if __name__ == '__main__':
    unittest.main()
