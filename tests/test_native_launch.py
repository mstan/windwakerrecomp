# SPDX-License-Identifier: MIT
"""Launcher contracts with synthetic artifacts and no native process launch."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import native_workflow as workflow


class NativeLaunch(unittest.TestCase):
    def setUp(self):
        parent = os.environ.get('GCNLLR_TEST_TEMP')
        if parent:
            Path(parent).mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='ww launch ', dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.work = self.base / 'work'
        self.work.mkdir()
        self.framework = ROOT / 'gcnllr'
        old_path = sys.path[:]
        sys.path.insert(0, str(self.framework / 'tools'))
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), old_path))
        self.exe = self.put('host/native.exe', b'synthetic executable')
        module = self.put('cpu/native.dll', b'synthetic module')
        self.library = self.put('host/SDL3.dll', b'synthetic runtime')
        self.disc = self.put('media/disc.iso', b'synthetic disc')
        self.ipl = self.put('bios/ipl.bin', b'synthetic firmware')
        self.card = self.put('source-card.raw', b'synthetic source progress')
        host = self.doc('host.json', dict(executable=str(self.exe), sha256=self.sha(self.exe),
                                        runtime_libraries={'SDL3.dll': self.sha(self.library)}))
        cpu = self.doc('cpu.json', dict(module=str(module), sha256=self.sha(module)))
        candidate = self.doc('candidate.json', dict(status='candidate', accepted=False,
            inputs={'bios': {'ipl.bin': {'sha256': self.sha(self.ipl)}}},
            host_receipt={'path': str(host), 'sha256': self.sha(host)},
            module_receipt={'path': str(cpu), 'sha256': self.sha(cpu)}))
        self.profile = dict(workflow.PROFILE, disc_sha256=self.sha(self.disc))
        self.doc('work/windwaker-integrated-build.json', dict(title=self.profile,
            candidate={'path': str(candidate), 'sha256': self.sha(candidate)}))
        self.args = SimpleNamespace(framework=self.framework, bios=self.ipl.parent,
            disc=self.disc, session='test', card_fixture=self.card, port=12345,
            duration=5, playtest=False, paced=False)

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def put(self, name, value):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        return path

    def doc(self, name, value):
        return self.put(name, json.dumps(value).encode())

    def launch(self):
        with patch.object(workflow, 'framework', return_value=self.framework), \
                patch.object(workflow, 'PROFILE', self.profile), \
                patch.object(workflow.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as child:
            workflow.launch(self.args, self.work)
        return child.call_args

    def test_actual_machine_renderer_argument_contract(self):
        command = self.launch().args[0]
        # machine.c accepts one --graphics option followed by both directories.
        self.assertIn('--graphics', command)
        position = command.index('--graphics')
        session = self.work / 'sessions/test'
        self.assertEqual(command[position + 1:position + 3],
                         [str(session / 'data'), str(session / 'cache')])
        self.assertNotIn('--data', command)
        self.assertNotIn('--cache', command)
        self.assertIn('--hidden', command)
        self.assertIn('--mute', command)

    def test_existing_progress_is_preserved(self):
        card = self.put('work/sessions/test/MemoryCardA.raw', b'existing owner progress')
        source = self.card.read_bytes()
        self.launch()
        self.assertEqual(card.read_bytes(), b'existing owner progress')
        self.assertEqual(self.card.read_bytes(), source)

    def test_owner_audio_restores_normal_output(self):
        self.args.playtest = True
        with patch.dict(os.environ, SDL_AUDIODRIVER='dummy'):
            call = self.launch()
        self.assertNotIn('--hidden', call.args[0])
        self.assertNotIn('--mute', call.args[0])
        self.assertNotIn('--unpaced', call.args[0])
        self.assertEqual(call.kwargs['env']['GCN_AUDIO'], '1')
        self.assertNotIn('SDL_AUDIODRIVER', call.kwargs['env'])

    def test_changed_runtime_cannot_launch(self):
        self.library.write_bytes(b'changed runtime')
        with self.assertRaisesRegex(ValueError, 'runtime library changed'):
            self.launch()

    def test_debug_request_uses_the_native_machines_flat_wire_protocol(self):
        received=[]
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(5)
            def server():
                with listener.accept()[0] as connection, connection.makefile('rwb') as stream:
                    received.append(json.loads(stream.readline()))
                    stream.write(b'{"id":1,"ok":true,"data":"0102"}\n');stream.flush()
            worker=threading.Thread(target=server,daemon=True);worker.start()
            result=workflow.request(listener.getsockname()[1],'read_ram',addr=0x80003140,len=2)
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(received,[dict(id=1,cmd='read_ram',addr=0x80003140,len=2)])
        self.assertEqual(result['data'],'0102')

    def test_prepared_owner_launch_is_paused_with_real_audio_and_copied_save(self):
        self.args.playtest=True
        with patch.object(workflow,'framework',return_value=self.framework), \
                patch.object(workflow,'PROFILE',self.profile):
            prepared=workflow.prepare_launch(self.args,self.work,start_paused=True)
        self.assertIn('--start-paused',prepared['command'])
        self.assertNotIn('--hidden',prepared['command'])
        self.assertNotIn('--mute',prepared['command'])
        self.assertNotIn('SDL_AUDIODRIVER',prepared['env'])
        self.assertEqual((prepared['session']/'MemoryCardA.raw').read_bytes(),self.card.read_bytes())


if __name__ == '__main__':
    unittest.main()
