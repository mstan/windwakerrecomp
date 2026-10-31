# SPDX-License-Identifier: MIT
"""Native-route evidence must reject missing, fake or failed DSP coverage."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from qa_native_system import strict, completed_audio, discovery, measure_interval


class NativeEvidence(unittest.TestCase):
    def setUp(self):
        self.cpu = dict(cpu_interpreter_instructions=0, native_misses=0,
                        unsupported_instructions=0, unsupported_io=0, failed=False)
        self.audio = dict(dsp_provider='native-aot', dsp_interpreter_instructions=0,
                          dsp_native_instructions=34, dsp_native_misses=0,
                          dsp_native_bindings=1, failed=False)

    def test_real_native_and_service_providers(self):
        strict(self.cpu, self.audio)
        completed_audio(self.audio)
        service = dict(dsp_provider='native-hle', dsp_interpreter_instructions=0, failed=False)
        strict(self.cpu, service)
        completed_audio(service)

    def test_miss_or_interpreter_is_never_native_acceptance(self):
        for key in ('dsp_interpreter_instructions', 'dsp_native_misses', 'failed'):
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


class NativeMeasurement(unittest.TestCase):
    def test_endpoint_mode_retains_two_strict_guest_samples_and_external_load(self):
        rows,host_rows=[],[]
        sample=Mock(side_effect=[{'guest':10},{'guest':90}])
        external=Mock(side_effect=[{'cpu':1},{'cpu':2},{'cpu':3}])
        with patch('qa_native_system.time.sleep') as sleep:
            measure_interval(rows,host_rows,sample,external,3,endpoints=True)
        self.assertEqual(rows,[{'guest':10},{'guest':90}])
        self.assertEqual(host_rows,[{'cpu':1},{'cpu':2},{'cpu':3}])
        self.assertEqual(sample.call_count,2)
        self.assertEqual(sleep.call_count,3)

    def test_default_retains_existing_guest_sampling(self):
        rows,host_rows=[],[];sample=Mock(side_effect=range(4));external=Mock()
        with patch('qa_native_system.time.sleep'):
            measure_interval(rows,host_rows,sample,external,3)
        self.assertEqual(rows,[0,1,2,3]);self.assertEqual(host_rows,[])
        external.assert_not_called()

    def test_final_guest_failure_is_not_hidden_and_keeps_prior_observations(self):
        rows,host_rows=[],[];sample=Mock(side_effect=[{'guest':1},RuntimeError('native miss')])
        with patch('qa_native_system.time.sleep'),self.assertRaisesRegex(RuntimeError,'native miss'):
            measure_interval(rows,host_rows,sample,lambda:{'cpu':2},2,endpoints=True)
        self.assertEqual(rows,[{'guest':1}]);self.assertEqual(len(host_rows),2)


if __name__ == '__main__':
    unittest.main()
