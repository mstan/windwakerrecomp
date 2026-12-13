# SPDX-License-Identifier: MIT
"""Native-route evidence must reject missing, fake or failed DSP coverage."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from qa_route import strict, completed_audio, discovery, route, exit_report


class NativeEvidence(unittest.TestCase):
    def setUp(self):
        self.cpu = dict(cpu_interpreter_instructions=0, native_misses=0,
                        unsupported_instructions=0, unsupported_io=0, failed=False)
        self.audio = dict(dsp_provider='native-aot', dsp_interpreter_instructions=0,
                          dsp_native_instructions=34, dsp_native_misses=0,
                          dsp_native_bindings=1, dsp_failed=False)

    def test_real_native_and_service_providers(self):
        strict(self.cpu, self.audio)
        completed_audio(self.audio)
        service = dict(dsp_provider='native-hle', dsp_interpreter_instructions=0, dsp_failed=False)
        strict(self.cpu, service)
        completed_audio(service)

    def test_miss_or_interpreter_is_never_native_acceptance(self):
        for key in ('dsp_interpreter_instructions', 'dsp_native_misses', 'dsp_failed'):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                strict(self.cpu, dict(self.audio, **{key: 1}))
        with self.assertRaises(RuntimeError):
            strict(self.cpu, dict(self.audio, dsp_provider='interpreter-development'))
        with self.assertRaises(RuntimeError):
            strict(self.cpu, dict(self.audio, dsp_provider='unreported'))

    def test_aot_evidence_is_required_and_not_boolean(self):
        for key in ('dsp_native_instructions', 'dsp_native_misses', 'dsp_native_bindings'):
            for value in (None, -1, False):
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                    strict(self.cpu, dict(self.audio, **{key: value}))

    def test_initial_zero_retirement_does_not_pass_completed_route(self):
        for key in ('dsp_native_instructions', 'dsp_native_bindings'):
            audio = dict(self.audio, **{key: 0})
            strict(self.cpu, audio)
            with self.assertRaises(RuntimeError):
                completed_audio(audio)

    def test_discovery_is_explicit_and_still_requires_native_cpu(self):
        interpreted = dict(self.audio, dsp_provider='interpreter-development',
                           dsp_native_instructions=0, dsp_interpreter_instructions=300)
        with self.assertRaises(RuntimeError):
            strict(self.cpu, interpreted)
        discovery(self.cpu, interpreted, completed=True)
        for name in ('cpu_interpreter_instructions', 'native_misses', 'unsupported_io', 'failed'):
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                discovery(dict(self.cpu, **{name: 1}), interpreted)
        with self.assertRaises(RuntimeError):
            discovery(self.cpu, dict(interpreted, dsp_provider='native-hle'))
        with self.assertRaises(RuntimeError):
            discovery(self.cpu, dict(interpreted, dsp_interpreter_instructions=0), completed=True)


class RouteRecipe(unittest.TestCase):
    def test_shipped_route_is_valid_and_neutral_by_default(self):
        steps = route(json.loads((ROOT / 'qa/outset-native.json').read_text(encoding='utf-8')))
        self.assertTrue(any(step['observe'] for step in steps))
        released = next(step for step in steps if step['field'] == 2410)
        self.assertEqual(released['input'], dict(buttons=0, stick_x=128, stick_y=128, substick_x=128,
                                                 substick_y=128, trigger_l=0, trigger_r=0))

    def test_rejects_unordered_unknown_or_out_of_range_steps(self):
        for value in ([], [{'field': 2}, {'field': 2}], [{'field': 3}, {'field': 1}], [{'field': 0}],
                      [{'field': 1, 'input': {'stick_y': 256}}], [{'field': 1, 'input': {'turbo': 1}}],
                      [{'field': 1, 'observe': 1}], [{'field': 1, 'wait': 2}], [{'field': True}]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                route(value)

    def test_exit_report_keeps_copy_evidence_and_counts_interpreter_entries(self):
        text = '\n'.join(['[native-gpu-readback] reads=3 allocations=1 fallback-polls=0 capacity=4',
                          '[native-gpu-texture-views] reinterpreted=2',
                          '[system-interpreter] first interpreted entry pc=0x80001234',
                          '[native-owned-incompatible] request=1/2x2/0 copy=1/2x2 rows=1/1/1 texture=0',
                          'ordinary line'])
        report = exit_report(text)
        self.assertEqual(report['total'], 3)
        self.assertEqual(report['first_interpreted_entries'], 1)
        self.assertFalse(report['truncated'])


if __name__ == '__main__':
    unittest.main()
