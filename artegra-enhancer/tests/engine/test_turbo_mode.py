"""v6 Turbo, ported dormant. TURBO_PROVEN is False: no row, no
download, every request refused in plain words. These tests prove the recipe the proofs will run.

1. Graph identity: the product's Turbo graph (names replaced by INPUT and PREFIX, the speed port at 8 threads as the trial
   ran it) has the canonical sha256 of the trial's frozen round-4 graphs (S4 2x and S1 2x at seeds 20261102 and 20261111, and
   a 768 px Default and Light crop). The 14 frozen P2 graphs were compared whole, byte for byte, on 19 Nov (v6b:engine-port).
2. Isolation: Redux and Bolt graphs do not change with Turbo installed.
3. Schedule, 4. shape, 5. refusals and the size edge from the planner, 6. the service's state, 7. names."""
import hashlib
import json
import os
import unittest
from unittest import mock

from engine import controls, fast_recipe, graph_v5t, planner, turbo_recipe as T
from service import engine_options, naming

PINNED = {   # (w, h, seed, look) -> canonical sha256 of the graph (json.dumps(sort_keys=True)) of the trial's frozen P2 graph
    (2048, 2048, 20261102, 'Default'): '38e64f7ac0f3dd2b5df693a329fc16e68dbc91f0bc9aa361f744f26bab329f90',
    (2048, 2048, 20261111, 'Default'): '636fdbd9362eadb6033994a2fb5667edc8d37aed0d9410e3bf61762b765825a2',
    (3500, 2188, 20261102, 'Default'): 'd3139a6e9d2ac343f81e96fb78e48bd46d79107ee2503f0b887b7af6fc9e4130',
    (3500, 2188, 20261111, 'Default'): '3c8859189944f9339adeccf127545564be8963ba56d2f826c808de3231e13da9',
    (768, 768, 20261111, 'Default'): '05c35fe984db7231bd0361ba3fa0483d5d17a613b63c0fd9834268f0f59fa49a',
    (768, 768, 20261111, 'Light'): 'ddf836a6756efa843bb553b79a7c3061bd56c90b37b0a117e7ffbb8c07df39d6',
}


def turbo_graph(w, h, seed, look):
    params, _ = controls.resolve({'preset': look, 'seed': seed})
    pk = controls.stage_params(params, 0)
    bolt, info = fast_recipe.build('INPUT', w, h, pk, 'PREFIX', f=2, s=2, live_preview='rough')
    g, side = T.transform(bolt, info, look)
    return g, side, bolt, info


class Identity(unittest.TestCase):
    def test_the_product_graph_is_the_trials(self):
        for (w, h, seed, look), want in PINNED.items():
            g, _, _, _ = turbo_graph(w, h, seed, look)
            g = graph_v5t.apply_speed_port(g, 8, True)
            got = hashlib.sha256(json.dumps(g, sort_keys=True).encode()).hexdigest()
            self.assertEqual(got, want, (w, h, seed, look))

    def test_build_is_bolts_build_then_the_transform(self):
        params, _ = controls.resolve({'preset': 'Default'})
        pk = controls.stage_params(params, 0)
        g, info = T.build('INPUT', 2048, 2048, pk, 'PREFIX', live_preview='rough')
        g2, side, _, _ = turbo_graph(2048, 2048, int(pk['seed']), 'Default')
        self.assertEqual(json.dumps(g), json.dumps(g2))
        self.assertEqual(info['turbo'], side)
        self.assertNotIn('fast', info)


class Isolation(unittest.TestCase):
    def test_redux_and_bolt_do_not_change(self):
        params, _ = controls.resolve({'preset': 'Default'})
        pk = controls.stage_params(params, 0)
        before = (json.dumps(graph_v5t.build_product('a.png', 1024, 1024, pk, 'x')[0]),
                  json.dumps(fast_recipe.build('a.png', 1024, 1024, pk, 'x')[0]))
        turbo_graph(1024, 1024, int(pk['seed']), 'Default')
        after = (json.dumps(graph_v5t.build_product('a.png', 1024, 1024, pk, 'x')[0]),
                 json.dumps(fast_recipe.build('a.png', 1024, 1024, pk, 'x')[0]))
        self.assertEqual(before, after)
        self.assertNotIn('turbo_recipe', open(graph_v5t.__file__, encoding='utf8').read())
        self.assertNotIn('turbo_recipe', open(fast_recipe.__file__, encoding='utf8').read())


class Schedule(unittest.TestCase):
    TABLE = {('Default', 'creative'): (0.57, 7, [570.857, 428.143, 285.429, 142.714], [2.06064, 1.27683, 0.79126, 0.43967, 0], 0.6442),
             ('Default', 'structure'): (0.50, 8, [499.5, 374.625, 249.75, 124.875], [1.61558, 1.07116, 0.69515, 0.3997, 0], 0.8188),
             ('Light', 'creative'): (0.30, 13, [307.385, 230.538, 153.692, 76.846], [0.85433, 0.64619, 0.46442, 0.29092, 0], 0.8099),
             ('Light', 'structure'): (0.44, 9, [444.0, 333.0, 222.0, 111.0], [1.34493, 0.93236, 0.62498, 0.36866, 0], 0.8393)}

    def test_each_look_and_pass(self):
        for (look, role), (d, total, ts, sig, end) in self.TABLE.items():
            e = T.executed(look, role)
            self.assertEqual((e['denoise'], e['total'], e['timesteps']), (d, total, ts), (look, role))
            for a, b in zip(e['sigmas'], sig):
                self.assertAlmostEqual(a, b, places=5)
            k = T.CN_ACTIVE['creative_tile' if role == 'creative' else 'structure_line']
            self.assertEqual(T.end_for_k(e['evals'], k), end, (look, role))
            self.assertEqual(T.active(e['evals'], end), k)
            self.assertEqual(T.active(e['evals'], 1.0), 4)


class Shape(unittest.TestCase):
    def test_nodes(self):
        g, side, bolt, info = turbo_graph(2048, 2048, 20261102, 'Default')
        cls = [n['class_type'] for n in g.values()]
        self.assertNotIn('KSampler', cls)
        self.assertNotIn('PerturbedAttentionGuidance', cls)
        self.assertEqual(cls.count('KSamplerSelect'), 1)
        self.assertEqual([n['inputs']['sampler_name'] for n in g.values() if n['class_type'] == 'KSamplerSelect'], ['euler'])
        sc = [n for n in g.values() if n['class_type'] == 'SamplerCustom']
        self.assertEqual(len(sc), 2)
        self.assertTrue(all(n['inputs']['cfg'] == 1.0 and n['inputs']['noise_seed'] == 20261102 for n in sc))
        bs = [n for n in g.values() if n['class_type'] == 'BasicScheduler']
        self.assertEqual(sorted((n['inputs']['scheduler'], n['inputs']['steps'], n['inputs']['denoise']) for n in bs),
                         [('sgm_uniform', 4, 0.5), ('sgm_uniform', 4, 0.57)])
        lo = [n['inputs'] for n in g.values() if n['class_type'] == 'LoraLoaderModelOnly']
        self.assertEqual([(x['lora_name'], x['strength_model']) for x in lo], [('Hyper-SDXL-8steps-lora.safetensors', 1.0)])
        same = [k for k in bolt if k in g and bolt[k] == g[k]]
        for k in same:
            self.assertEqual(bolt[k], g[k])
        for c in ('ClaudeV4Finish', 'VAEDecodeTiled', 'SAM3_Detect', 'SaveImage', 'ClaudeUpscaleModelTiled'):
            self.assertEqual([n for n in bolt.values() if n['class_type'] == c], [n for n in g.values() if n['class_type'] == c], c)
        self.assertEqual(side['lora']['sha256'], 'ca689190e8c46038550384b5675488526cfe5a40d35f82b27acb75c100f417c1')
        self.assertEqual(set(side['passes']), {'creative', 'structure'})


class Refusals(unittest.TestCase):
    def test_look_scale_and_supersample(self):
        self.assertEqual(T.refusal('Light', 2), 'look')
        self.assertEqual(T.refusal('Strong', 2), 'look')
        self.assertEqual(T.refusal('Default', 4), 'scale')
        self.assertIsNone(T.refusal('Default', 2))
        params, _ = controls.resolve({'preset': 'Default'})
        pk = controls.stage_params(params, 0)
        for kw, reason in (({'look': 'Light'}, 'look'), ({'f': 4}, 'scale'), ({'s': 1.5}, 'size')):
            with self.assertRaises(T.TurboRefused) as cm:
                T.build('INPUT', 1024, 1024, pk, 'P', **kw)
            self.assertEqual(cm.exception.reason, reason)
            self.assertEqual(str(cm.exception), T.REFUSALS[reason])

    def test_the_size_edge_is_turbos_own_render_cap(self):
        """Turbo's own plan (T.plan; turbo:impl-fix): supersample 2 up to the tested 2800 x 3500 (a padded
        9.8 MP input, a 156.8 MP render), and the planner's lighter stage above it, which refusal() refuses; Redux's and
        Bolt's planner keeps its 150 MP render cap, so their plans are unchanged."""
        for w, h in ((3500, 2188), (3872, 2420), (2420, 3872), (4096, 2288), (3060, 3060), (8192, 1144), (2800, 3500),
                     (3500, 2800), (4096, 2392), (3130, 3130), (8192, 1196)):
            p = T.plan(w, h, 2)
            self.assertEqual([s.supersample for s in p.stages], [2.0], (w, h))
            self.assertIsNone(T.refusal('Default', 2, p.to_dict()), (w, h))
            self.assertIsNone(T.refusal('Default', 2, p), (w, h))
        for w, h in ((3502, 2800), (2802, 3500), (3132, 3132), (4096, 2400), (4096, 2560), (4096, 4096), (8192, 1198)):
            p = T.plan(w, h, 2)
            self.assertLess(min(s.supersample for s in p.stages), 2.0, (w, h))
            self.assertEqual(T.refusal('Default', 2, p.to_dict()), 'size', (w, h))
        self.assertEqual([s.supersample for s in planner.plan(2800, 3500, 2).stages], [1.5])   # Redux's plan is its own
        self.assertEqual(T.refusal('Default', 2, planner.plan(2800, 3500, 2)), 'size')
        self.assertIsNone(T.refusal('Default', 2, planner.plan(3500, 2188, 2)))
        self.assertEqual(T.refusal('Default', 4, planner.plan(1024, 1024, 4)), 'scale')
        self.assertFalse(T.RECIPE['split_ok'])
        self.assertEqual(T.REFUSALS['proven_size'], 'Turbo has been tested on images up to 2800 × 3500 px (about 9.8 MP). '
                                                    'Use Redux for larger images.')
        self.assertEqual(T.REFUSALS['size'], T.REFUSALS['proven_size'])

    def test_the_sentences(self):
        self.assertEqual(T.REFUSALS['not_proven'], 'Turbo is not available in this build.')
        for text in T.REFUSALS.values():
            self.assertTrue(text.endswith('.'))
            self.assertNotIn('Fast', text)
            self.assertNotIn('Standard', text)


class ServiceState(unittest.TestCase):
    def test_not_proven_means_unavailable_and_refused(self):
        """v6 (turbo:impl): Turbo is a mode of the service, off until its gate's rows PT1-PT6 pass; CU_TURBO turns it on in a
        developer build only, for its proof runs (as CU_BOLT_4X does). engine/controls.py stays 5.0.1's (frozen, G0c).
        """
        from service import build_channel
        from tests.proof_grant import no_rulings
        self.assertTrue(engine_options.TURBO_PROVEN)
        with mock.patch.dict(os.environ, {'CU_TURBO': '0'}), mock.patch.object(build_channel, 'CHANNEL', 'release'):
            self.assertTrue(engine_options.turbo_info()['available'])      # a release build never reads the switch
        with no_rulings():
            info = engine_options.turbo_info()
            self.assertEqual((info['available'], info['reason'], info['message']),
                             (False, 'not_proven', 'Turbo is not available in this build.'))
            with mock.patch.dict(os.environ, {'CU_TURBO': '1'}), mock.patch.object(build_channel, 'CHANNEL', 'release'):
                self.assertFalse(engine_options.turbo_info()['available'])     # a release build never reads the switch
            with mock.patch.dict(os.environ, {'CU_TURBO': '1'}), mock.patch.object(build_channel, 'CHANNEL', 'dev'):
                self.assertTrue(engine_options.turbo_info()['available'])      # the proof runs' developer build
            self.assertEqual(engine_options.turbo_refusal({'mode': 'turbo'}),
                             ('not_proven', 'Turbo is not available in this build.'))
            self.assertIsNone(engine_options.turbo_refusal({'mode': 'fast'}))
        self.assertNotIn('turbo', controls.MODES)
        self.assertEqual(naming.MODE_LABELS['turbo'], 'Turbo')

    def test_setup_downloads_the_model_file(self):
        """Turbo's LoRA is in Setup's catalogue, so every installed
        PC has it before TURBO_PROVEN's flip (which changes only constants); its entry is the recipe's own file, pinned URL,
        size and sha256, and its saved terms are the ones the catalogue names. Setup downloads it with Redux's and Bolt's
        files, into the models folder the engine reads first (service/runner._turbo_files_check)."""
        import hashlib
        import json
        import tempfile
        from pathlib import Path
        from host.installation import Installation
        root = Path(__file__).resolve().parents[2]
        manifest = json.loads((root / 'models.manifest.json').read_text(encoding='utf8'))
        entry, = [m for m in manifest['models'] if m['filename'] == T.LORA['file']]
        self.assertEqual((entry['folder'], entry['download_url'], entry['size_bytes'], entry['sha256'], entry['license_file']),
                         ('loras', T.LORA['url'], T.LORA['bytes'], T.LORA['sha256'], T.LORA['license_file']))
        self.assertTrue(entry['required_for_turbo'] and entry['download_enabled'] and not entry['required_for_standard'])
        self.assertIn(T.LORA['source'].split(' revision ')[1], entry['download_url'])
        terms = root / entry['license_file']
        self.assertEqual(hashlib.sha256(terms.read_bytes()).hexdigest(), entry['license_snapshot_sha256'])
        bolt, = [m for m in manifest['models'] if m['id'] == 'hyper-sdxl-8steps-cfg']
        self.assertNotEqual(bolt['sha256'], entry['sha256'])                 # Bolt's CFG file is a different file
        self.assertEqual(manifest['standard_fast_turbo_total_bytes'],
                         manifest['standard_plus_fast_total_bytes'] + T.LORA['bytes'])
        with tempfile.TemporaryDirectory() as d:
            inst = Installation(root, Path(d) / 'state', data_directory=Path(d) / 'data')
        self.assertIn(entry['id'], inst.required)
        self.assertIn(entry['id'], [t['id'] for t in inst.terms])
        self.assertIn('Hyper-SDXL eight-step LoRA (Turbo', (root / 'MODEL-LICENSES.md').read_text(encoding='utf8'))
        self.assertIn(entry['display_name'], (root / 'installer' / 'TERMS.txt').read_text(encoding='utf-8-sig'))


if __name__ == '__main__':
    unittest.main()
