"""Guards around the Large-image engine (engine design section 3): the developer-only force switch and build channel (G0g),
the registered hunk of Runner._run_stage, the second node pack and its manifest (D9), its declared node classes against the
graph builder, import side effects (G0d), the streamed reflect pad, and plan matching for resumes. Sizes and synthetic
arrays only."""
import difflib
import importlib.util
import inspect
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from engine import banded_plan, graph_banded, planes, planner
from service import banded_runner, build_channel, config, images
from service.util import same_plan

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / 'fixtures'


PACK_NAME = 'claude_banded_for_tests'


def load_banded_pack():
    """A fresh copy of node_pack/claude_banded, registered in sys.modules under PACK_NAME before its __init__.py runs, as
    ComfyUI's custom-node loader registers a pack: the node modules it imports at its end are relative imports of the package.
    Every earlier copy's modules are dropped first, so each call's node modules are bound to this copy's helpers."""
    for name in [m for m in sys.modules if m == PACK_NAME or m.startswith(PACK_NAME + '.')]:
        del sys.modules[name]
    spec = importlib.util.spec_from_file_location(PACK_NAME, ROOT / 'node_pack' / 'claude_banded' / '__init__.py',
                                                  submodule_search_locations=[str(ROOT / 'node_pack' / 'claude_banded')])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[PACK_NAME] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        del sys.modules[PACK_NAME]
        raise
    return mod


class G0gTheForceSwitchIsDeveloperOnly(unittest.TestCase):
    def test_the_source_tree_is_the_release_channel(self):
        self.assertEqual(build_channel.CHANNEL, 'release')
        self.assertIsNone(build_channel.DEV_PROVEN_MP)
        self.assertFalse(build_channel.is_dev())
        self.assertFalse(build_channel.apply_dev_proven())

    def test_the_release_build_refuses_a_developer_tree(self):
        from tools import build_release
        build_release.check_release_channel(ROOT)
        from tools import make_dev_build
        with tempfile.TemporaryDirectory() as td:
            dest = make_dev_build.make(Path(td) / 'dev', proven={'ws128': 640.0})
            text = (dest / 'service' / 'build_channel.py').read_text(encoding='utf8')
            self.assertIn("CHANNEL = 'dev'", text)
            self.assertIn("'ws128': 640.0", text)
            with self.assertRaises(RuntimeError):
                build_release.check_release_channel(dest)

    def test_the_default_configuration_never_sets_it(self):
        from service import settings
        self.assertNotIn('dev_force_engine', json.dumps(settings.Settings.__init__.__defaults__ or ()))
        for p in (ROOT / 'service').glob('*.py'):
            if p.name in ('runner.py', 'build_channel.py'):
                continue
            self.assertNotIn('dev_force_engine', p.read_text(encoding='utf8'), p.name)

    def test_developer_sizes_apply_only_in_a_developer_build(self):
        before = dict(banded_plan.BANDED_PROVEN_MP)
        with mock.patch.object(build_channel, 'DEV_PROVEN_MP', {'ws128': 640.0}):
            self.assertFalse(build_channel.apply_dev_proven())               # release channel: ignored
            self.assertEqual(banded_plan.BANDED_PROVEN_MP, before)
            with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(banded_plan.BANDED_PROVEN_MP, {}):
                self.assertTrue(build_channel.apply_dev_proven())
                self.assertEqual(banded_plan.BANDED_PROVEN_MP['ws128'], 640.0)
        self.assertEqual(banded_plan.BANDED_PROVEN_MP, before)


class TheRegisteredHunkOfRunStage(unittest.TestCase):
    def test_run_stage_differs_from_501_only_by_the_registered_patch(self):
        """5.0.2's registered patch (run_stage_5_0_2.diff, 5.0.1's text to 5.0.2's, kept in run_stage_5_0_2.txt), then v6's
        (run_stage_v6.diff: the speed port's post-pass and record, after the Large-image branch has returned; v6b:memory-port,
        28 Nov 2026; and Halo Reduction (beta)'s classic post-pass and record after it, 29 Nov 2026; and v6 Turbo's branch,
        engine/turbo_recipe.build in place of Bolt's for a Turbo image, and its recipe record, 30 Nov 2026)."""
        from service.runner import Runner
        old = (FIX / 'run_stage_5_0_1.txt').read_text(encoding='utf8')
        mid = (FIX / 'run_stage_5_0_2.txt').read_text(encoding='utf8')
        new = inspect.getsource(Runner._run_stage).replace('\r\n', '\n')
        diff = ''.join(difflib.unified_diff(old.splitlines(True), mid.splitlines(True), 'run_stage_5_0_1', 'run_stage_5_0_2', n=1))
        self.assertEqual(diff, (FIX / 'run_stage_5_0_2.diff').read_text(encoding='utf8'))
        diff = ''.join(difflib.unified_diff(mid.splitlines(True), new.splitlines(True), 'run_stage_5_0_2', 'run_stage_v6', n=1))
        self.assertEqual(diff, (FIX / 'run_stage_v6.diff').read_text(encoding='utf8'))
        self.assertLess(new.index("return banded_runner.run_stage("), new.index('apply_speed_port'))
        self.assertLess(new.index('apply_speed_port'), new.index('apply_halo_reduction'))

    def test_the_fixture_is_501s_run_stage(self):
        text = (FIX / 'run_stage_5_0_1.txt').read_text(encoding='utf8')
        self.assertTrue(text.startswith('    def _run_stage(self, w, ctx, job, params, k, n):\n'))
        self.assertIn("graph_v5t.build_product(name, pw, ph, pk, prefix, f=f, s=s,", text)
        self.assertNotIn('banded', text)


class TheSecondNodePack(unittest.TestCase):
    def test_both_packs_verify_and_the_classic_tree_hash_is_501s_but_the_sam_exception(self):
        classic = config.verify_node_pack(ROOT / 'node_pack' / 'claude_creative')
        banded = config.verify_banded_pack(ROOT / 'node_pack' / 'claude_creative')
        self.assertTrue(classic['ok'], classic)
        self.assertTrue(banded['ok'], banded)
        # 5.0.1's tree was 3d8e1feb...; 5.0.2's differs by the registered lean-SAM exception alone (test_engine_identity G0c)
        exc = json.loads((FIX / 'sam_lean_5_0_2.json').read_text(encoding='utf8'))
        v6 = json.loads((FIX / 'classic_v6.json').read_text(encoding='utf8'))
        self.assertNotEqual(classic['tree_sha256'], exc['classic_tree_sha256'])        # v6 adds the speed port's registered change
        self.assertEqual(classic['tree_sha256'], v6['classic_tree_sha256'])
        self.assertNotEqual(classic['tree_sha256'], '3d8e1feb3359a0d1020ffd1fe4468005c7bfc784b1f3545996589eb769674935')
        self.assertNotEqual(banded['tree_sha256'], classic['tree_sha256'])

    def test_the_manifest_is_current(self):
        from tools import make_banded_manifest
        self.assertEqual(make_banded_manifest.manifest(),
                         json.loads((ROOT / 'node_pack' / 'MANIFEST-banded.json').read_text(encoding='utf8')))

    def test_a_changed_or_extra_file_fails_verification(self):
        import shutil
        with tempfile.TemporaryDirectory() as td:
            np_dir = Path(td) / 'node_pack'
            shutil.copytree(ROOT / 'node_pack', np_dir, ignore=shutil.ignore_patterns('__pycache__'))
            (np_dir / 'claude_banded' / 'extra.py').write_text('x = 1\n', encoding='utf8')
            self.assertFalse(config.verify_banded_pack(np_dir / 'claude_creative')['ok'])
            (np_dir / 'claude_banded' / 'extra.py').unlink()
            self.assertTrue(config.verify_banded_pack(np_dir / 'claude_creative')['ok'])
            with open(np_dir / 'claude_banded' / '__init__.py', 'a', encoding='utf8') as f:
                f.write('\n')
            self.assertFalse(config.verify_banded_pack(np_dir / 'claude_creative')['ok'])
            self.assertTrue(config.verify_node_pack(np_dir / 'claude_creative')['ok'])   # the classic pack is unaffected

    def test_declared_classes_match_the_graph_builder(self):
        pack = load_banded_pack()
        self.assertEqual(sorted(pack.NODE_CLASS_MAPPINGS), graph_banded.classes())
        for name, cls in pack.NODE_CLASS_MAPPINGS.items():
            req, outs = graph_banded.NODE_SPECS[name]
            it = cls.INPUT_TYPES()
            self.assertEqual(sorted(it['required']), sorted(req), name)
            self.assertEqual(sorted(it.get('optional', {})), sorted(graph_banded.NODE_OPTIONAL.get(name, ())), name)
            # build wave 2 merge: and in the same order (contract finish_inputs appends its three inputs in order)
            self.assertEqual(tuple(it.get('optional', {})), tuple(graph_banded.NODE_OPTIONAL.get(name, ())), name)
            self.assertEqual(tuple(cls.RETURN_TYPES), tuple(outs), name)
        self.assertEqual(set(pack.BUILT) | set(pack.NOT_BUILT), set(pack.NODE_CLASS_MAPPINGS))
        self.assertIn('CUFinishBanded', pack.BUILT)

    def test_the_finish_inputs_hold_on_both_sides(self):
        """Contract finish_inputs (build wave 2): NODE_OPTIONAL['CUFinishBanded'] ends with band_gb, processes and finish_tier
        in that order, the graph passes them from the plan constants in that order, and the node accepts exactly the
        registered values with today's defaults (2 GiB, 1 process, the ladder)."""
        from engine import bands
        pack = load_banded_pack()
        names = ('band_gb', 'processes', 'finish_tier')
        halo = ('dehalo', 'anchor', 'anchor_factor')          # Halo Reduction (beta)'s inputs, appended after them (13a)
        self.assertEqual(graph_banded.NODE_OPTIONAL['CUFinishBanded'][-6:], names + halo)
        self.assertEqual(tuple(n for _, n in graph_banded.FINISH_INPUTS), names)
        self.assertEqual(tuple(c for c, _ in graph_banded.FINISH_INPUTS), ('bxf_band_gb', 'bxf_processes', 'finish_tier'))
        cls = pack.NODE_CLASS_MAPPINGS['CUFinishBanded']
        opt = cls.INPUT_TYPES()['optional']
        self.assertEqual(tuple(opt)[-6:], names + halo)
        self.assertEqual(opt['band_gb'][1]['default'], 2.0)
        self.assertEqual(opt['processes'][1]['default'], 1)
        self.assertEqual(tuple(opt['finish_tier'][0]), ('ladder', 'bxf', 'tier3'))
        self.assertEqual(opt['finish_tier'][1]['default'], 'ladder')
        for gb in bands.BAND_BUDGETS_GB:
            for n in bands.PROCESS_COUNTS:
                for tier in ('ladder', 'bxf', 'tier3'):
                    cls.finish_inputs(band_gb=gb, processes=n, finish_tier=tier)
        for bad in ({'band_gb': 4.0}, {'processes': 3}, {'processes': True}, {'finish_tier': 'tier0'}):
            with self.assertRaises(ValueError) as e:
                cls.finish_inputs(**bad)
            self.assertTrue(str(e.exception).startswith('CUFinishBanded: '), bad)
        self.assertTrue(set(graph_banded.FINISH_TIERS) <= set(opt['finish_tier'][0]))

    def test_every_declared_node_is_built_after_wave_1(self):
        pack = load_banded_pack()
        self.assertEqual(pack.NOT_BUILT, [])
        self.assertEqual(pack.BUILT, graph_banded.classes())
        self.assertEqual(pack._SPECS, {})
        for name, cls in pack.NODE_CLASS_MAPPINGS.items():
            self.assertFalse(getattr(cls, 'NOT_BUILT', False), name)
            self.assertTrue(callable(getattr(cls, cls.FUNCTION)), name)

    def test_a_node_not_built_stops_with_a_plain_error(self):
        """The declared-but-not-built machinery the pack keeps for a later node (no node uses it since wave 1)."""
        pack = load_banded_pack()
        cls = pack._not_built('CUExampleNotBuilt', ('canvas', 'run_id'), ('PLANE',), ('extra',))
        self.assertTrue(cls.NOT_BUILT)
        self.assertEqual(cls.INPUT_TYPES(), {'required': {'canvas': ('*',), 'run_id': ('*',)}, 'optional': {'extra': ('*',)}})
        self.assertEqual(cls.RETURN_TYPES, ('PLANE',))
        with self.assertRaises(pack.NotBuilt) as e:
            getattr(cls(), cls.FUNCTION)(canvas=None, run_id='r')
        self.assertIn('not built', str(e.exception))

    def test_the_node_modules_are_bound_to_the_pack_that_imported_them(self):
        """Each load is a fresh copy whose node modules take this copy's helpers (no module of an earlier copy is reused)."""
        a = load_banded_pack()
        canny_a, finish_a = a.NODE_CLASS_MAPPINGS['CUCannyPlane'], a.NODE_CLASS_MAPPINGS['CUFinishBanded']
        b = load_banded_pack()
        self.assertIsNot(a, b)
        self.assertIsNot(b.NODE_CLASS_MAPPINGS['CUCannyPlane'], canny_a)
        self.assertIsNot(b.NODE_CLASS_MAPPINGS['CUFinishBanded'], finish_a)
        self.assertIs(sys.modules[PACK_NAME], b)
        for mod in ('canny_plane', 'vae_planes', 'spot_banded', 'cn_plane', 'sam_plane', 'noise_banded', 'bxf', 'dev_vram'):
            if f'{PACK_NAME}.{mod}' in sys.modules:
                m = sys.modules[f'{PACK_NAME}.{mod}']
                self.assertIs(getattr(m, 'NotBuilt', b.NotBuilt), b.NotBuilt, mod)
                self.assertIs(getattr(m, 'PlaneRef', b.PlaneRef), b.PlaneRef, mod)

    def test_a_plane_handle_is_not_a_tensor(self):
        pack = load_banded_pack()
        with tempfile.TemporaryDirectory() as td:
            p = planes.from_array(Path(td) / 'h.plane', np.zeros((8, 8, 3), np.uint8))
            ref = pack.PlaneRef(p.path, 'r')
            for name in ('to', 'cpu', 'cuda', 'numpy', 'float', 'movedim', 'permute'):
                with self.assertRaises(TypeError):
                    getattr(ref, name)

    def test_g0d_importing_the_pack_changes_no_global_state(self):
        from PIL import Image
        mods = set(sys.modules)
        state = (Image.MAX_IMAGE_PIXELS, np.get_printoptions(), sys.getrecursionlimit(), list(sys.path))
        load_banded_pack()
        self.assertEqual((Image.MAX_IMAGE_PIXELS, np.get_printoptions(), sys.getrecursionlimit(), list(sys.path)), state)
        self.assertEqual({m for m in set(sys.modules) - mods if not m.startswith('claude_banded_for_tests')}, set())


class StreamedReflectPad(unittest.TestCase):
    def test_equals_the_classic_pad(self):
        rng = np.random.default_rng(5)
        for (h, w, ph, pw) in ((64, 3500, 64, 3500), (100, 333, 104, 336), (1301, 777, 1304, 784), (65, 65, 72, 72)):
            a = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
            want = images.pad_reflect(a, (pw, ph))
            with tempfile.TemporaryDirectory() as td:
                src = planes.from_array(Path(td) / 's.plane', a)
                dst = planes.Plane.create(Path(td) / 'd.plane', (ph, pw, 3))
                banded_runner.pad_plane(src, dst, (pw, ph), band=288)
                np.testing.assert_array_equal(dst.read_rows(0, ph), want)
                dst2 = planes.Plane.create(Path(td) / 'e.plane', (ph, pw, 3))
                banded_runner.pad_plane(a, dst2, (pw, ph), band=1152)
                np.testing.assert_array_equal(dst2.read_rows(0, ph), want)


class PlanMatching(unittest.TestCase):
    def test_a_501_record_matches_the_classic_plan_and_never_a_banded_one(self):
        old = planner.plan(2048, 2048, 2, ram_cap_gb=59.0).to_dict()
        self.assertTrue(same_plan(old, planner.plan(2048, 2048, 2, ram_cap_gb=59.0)))
        forced = banded_plan.plan_forced(planner.plan(2048, 2048, 2, ram_cap_gb=59.0), 59.0)
        self.assertFalse(same_plan(old, forced))
        self.assertTrue(same_plan(forced.to_dict(), banded_plan.plan_forced(planner.plan(2048, 2048, 2, ram_cap_gb=122.2), 122.2)))
        other = forced.to_dict()
        other['banded'] = dict(other['banded'], finish='bxf-1h')
        self.assertFalse(same_plan(forced.to_dict(), other))


if __name__ == '__main__':
    unittest.main()
