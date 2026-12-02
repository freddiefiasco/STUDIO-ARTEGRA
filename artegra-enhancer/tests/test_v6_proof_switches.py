"""v6's proof switches (CU_SPEED_PORT, CU_SPEED_BALANCED, CU_SPEED_MULTI, CU_TURBO, CU_BES_EVERY_PLAN) are read in a
developer build only. A release build runs its shipped constants, whatever its environment says, so no environment variable
can put an unproven pixel path into a customer's job (as gate G0g holds for the Large-image engine's developer settings)."""
import os
import unittest
from unittest import mock

from engine import planner
from service import build_channel, engine_options

SWITCHES = {
    'CU_SPEED_PORT': engine_options.speed_port_on,
    'CU_SPEED_BALANCED': engine_options.speed_balanced_on,
    'CU_SPEED_MULTI': engine_options.speed_multi_on,
    'CU_TURBO': engine_options.turbo_proven,
    'CU_BES_EVERY_PLAN': engine_options.bes_every_plan_on,
    'CU_HALO_REDUCTION': engine_options.halo_ported,
    'CU_FULLER_PLAN': engine_options.fuller_plan_on,
    'CU_BOLT_4X': engine_options.bolt_4x_on,
}


class ProofSwitches(unittest.TestCase):
    def test_every_proof_switch_is_listed(self):
        self.assertEqual(set(engine_options.PROOF_SWITCHES), set(SWITCHES))

    def test_a_release_build_ignores_each_switch(self):
        # release build gives the same answer whatever each variable says
        on = {'CU_TURBO', 'CU_HALO_REDUCTION'}
        for env, fn in SWITCHES.items():
            for value in ('1', '0', ''):
                with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.dict(os.environ, {env: value}):
                    self.assertIs(fn(), env in on, (env, value))

    def test_a_developer_build_reads_each_switch(self):
        for env, fn in SWITCHES.items():
            with mock.patch.object(build_channel, 'CHANNEL', 'dev'):
                with mock.patch.dict(os.environ, {env: '1'}):
                    self.assertTrue(fn(), env)
                with mock.patch.dict(os.environ, {env: '0'}):
                    self.assertFalse(fn(), env)

    def test_the_source_tree_is_a_release_build(self):
        self.assertEqual(build_channel.CHANNEL, 'release')

    def test_a_release_build_with_the_switch_set_plans_and_runs_without_the_port(self):
        stage = {'speed': True, 'output_size': [4096, 4096]}
        env = {'CU_SPEED_PORT': '1', 'CU_SPEED_BALANCED': '1', 'CU_SPEED_MULTI': '1'}
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.dict(os.environ, env):
            self.assertEqual(engine_options.speed_port_for(stage, 'reference', 1, False, logical_cpus=24),
                             (0, False, 'not_proven'))
            from service.media import make_plan
            self.assertTrue(all('speed' not in st for st in make_plan(2048, 2048, 2, 59.0).to_dict()['stages']))
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, env):
            self.assertEqual(engine_options.speed_port_for(stage, 'reference', 1, False, logical_cpus=24), (8, True, None))
        self.assertEqual(planner.plan(2048, 2048, 2, ram_cap_gb=59.0).to_dict(),
                         planner.plan(2048, 2048, 2, ram_cap_gb=59.0, speed_port=False).to_dict())


if __name__ == '__main__':
    unittest.main()
