# SPDX-License-Identifier: MIT
"""Measure the integrated native machine after a real-boot controller route.

Runs muted in a hidden normal window on a disposable copy of a native card.
This bounded comparison is not an endurance, audio-fidelity or full-game pass.
"""
from __future__ import annotations
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from annotations import ROOT, Index
from shared_workflow import workflow
from game_state import counter_addresses, counters, layout, observe
from measure import finalized_frames


def host_times(child):
    if sys.platform != 'win32':
        return None
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetSystemTimes.argtypes = [ctypes.POINTER(wintypes.FILETIME)] * 3
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    system = [wintypes.FILETIME() for _ in range(3)]
    process = [wintypes.FILETIME() for _ in range(4)]
    if not kernel.GetSystemTimes(*(ctypes.byref(v) for v in system)) or not kernel.GetProcessTimes(
            int(child._handle), *(ctypes.byref(v) for v in process)):
        raise ctypes.WinError(ctypes.get_last_error())
    def ticks(v):
        return (v.dwHighDateTime << 32) | v.dwLowDateTime
    return {'idle': ticks(system[0]), 'total': ticks(system[1]) + ticks(system[2]),
            'process': ticks(process[2]) + ticks(process[3])}


def strict(execution, audio=None):
    for name in ('cpu_interpreter_instructions', 'native_misses',
                 'unsupported_instructions', 'unsupported_io'):
        if execution[name] != 0:
            raise RuntimeError(f'Native route rejected: {name}={execution[name]}')
    if execution['failed'] or (audio is not None and (
            audio['failed'] or audio['dsp_interpreter_instructions'] != 0)):
        raise RuntimeError('Native machine/audio failed')
    if audio is not None:
        provider = audio['dsp_provider']
        if provider == 'interpreter-development':
            raise RuntimeError('Development DSP provider cannot qualify a native route')
        if provider not in ('native-hle', 'native-aot'):
            raise RuntimeError('Unknown DSP provider: ' + str(provider))
        if provider == 'native-aot':
            # Require actual counters; an absent counter cannot establish zero
            # fallback or misses. Older HLE hosts have no DSP instruction stream.
            for name in ('dsp_native_instructions', 'dsp_native_misses', 'dsp_native_bindings'):
                if type(audio.get(name)) is not int or audio[name] < 0:
                    raise RuntimeError('Incomplete AOT DSP evidence: ' + name)
        if audio.get('dsp_native_misses', 0) != 0:
            raise RuntimeError('Native DSP dispatch missed')


def completed_audio(audio):
    """A native DSP claim needs positive retirement, not just zero fallback."""
    if audio['dsp_provider'] == 'native-aot' and (
            audio['dsp_native_instructions'] == 0 or audio['dsp_native_bindings'] == 0):
        raise RuntimeError('AOT DSP did not execute a bound native image')


def discovery(execution, audio, *, completed=False):
    """Explicit interpreted DSP coverage, never native-route acceptance."""
    strict(execution)
    if audio['failed'] or audio['dsp_provider'] != 'interpreter-development':
        raise RuntimeError('DSP discovery requires a functioning development interpreter')
    for name in ('dsp_native_instructions', 'dsp_interpreter_instructions', 'dsp_native_misses'):
        if type(audio.get(name)) is not int or audio[name] < 0:
            raise RuntimeError('Incomplete DSP discovery counters: ' + name)
    if completed and not audio['dsp_interpreter_instructions']:
        raise RuntimeError('Development DSP did not execute')


def run(args):
    sys.path.insert(0, str(args.framework.resolve() / 'tools'))
    from common import digest, environment, write_json
    work = args.work_root.resolve()
    host = json.loads(args.host_receipt.read_text(encoding='utf-8'))
    module = json.loads(args.module_receipt.read_text(encoding='utf-8'))
    closure = workflow.artifact_closure(args.host_receipt, args.module_receipt)
    executable = Path(closure['executable']['path'])
    guest_module = Path(closure['module']['path'])
    annotation = args.annotations or work / 'annotations/GZLE01.json'
    index = Index(json.loads(annotation.read_text(encoding='utf-8')))
    offsets = layout()
    addresses = counter_addresses(index, offsets)
    route = json.loads(args.inputs.read_text(encoding='utf-8'))
    if not route or any(not isinstance(e, dict) or type(e.get('field')) is not int or
                        e['field'] <= 0 or set(e) - {'field', 'input', 'observe'} for e in route):
        raise ValueError('Expected ordered field/input/observe objects')
    if any(a['field'] >= b['field'] for a, b in zip(route, route[1:])):
        raise ValueError('Input fields must increase')
    if any(set(e.get('input', {})) - {'buttons', 'stick_x', 'stick_y', 'substick_x',
                                   'substick_y', 'trigger_l', 'trigger_r'} for e in route):
        raise ValueError('Controller route contains an unsupported field')
    prepared = workflow.prepare_session(work, args.session, card_fixture=args.card_fixture.resolve(), fresh=True)
    session = prepared['session']
    tool_hash = digest(Path(__file__))
    shutil.copyfile(Path(__file__), session / 'qa_native_system.py')
    if digest(session / 'qa_native_system.py') != tool_hash:
        raise RuntimeError('QA tool changed while preserving its source')
    card = args.card_fixture.resolve()
    card_hash = digest(card)
    with socket.socket() as reserved:
        reserved.bind(('127.0.0.1', 0))
        port = reserved.getsockname()[1]
    command = [str(executable), str(args.ipl.resolve()), '--boot', '--module', str(guest_module),
               '--disc', str(args.disc.resolve()), '--card-a', str(session / 'MemoryCardA.raw'),
               '--graphics', str(session / 'data'), str(session / 'cache'), '--hidden', '--mute',
               '--debug-port', str(port), '--start-paused', '--guest-seconds', str(args.guest_seconds),
               '--dispatch-limit', '2000000000']
    if not args.paced:
        command.append('--unpaced')
    env = environment(work)
    env['SDL_VIDEO_WINDOW_ACTIVATE_WHEN_SHOWN'] = '0'
    env['GCNLLR_FRAME_TIMES'] = str(session / 'frame-times.csv')
    env['GCN_DSP_AOT_CAPTURE'] = str(session / 'dsp-code')
    env['GCN_DSP_AOT_JOURNAL'] = str(session / 'dsp-native.jsonl')
    if args.gx_profile:
        env['GCNLLR_GX_PROFILE'] = '1'
    result = {'host': host, 'module': module, 'arguments': command, 'paced': args.paced,
              'card_source': str(card), 'card_source_sha256': card_hash,
              'inputs': route, 'route': [], 'samples': [],
              'annotation_sha256': digest(annotation), 'layout': offsets,
              'tool_sha256': tool_hash,
              'helper_sources': {name: digest(ROOT / 'tools' / name)
                                 for name in ('annotations.py', 'game_state.py', 'measure.py')},
              'qualification': 'Bounded real-boot comparison; full acceptance remains separate'}
    result['native_acceptance_eligible'] = not args.dsp_discovery
    if args.dsp_discovery:
        result['qualification'] = 'Interpreted DSP coverage discovery; cannot qualify native execution or performance'
    if args.profile or args.native_map:
        result['qualification'] = 'Suspension-sampled CPU diagnostic; cannot qualify throughput or frame pacing'
        result['native_acceptance_eligible'] = False
    def verify(execution, audio):
        if args.dsp_discovery:
            discovery(execution, audio)
        else:
            strict(execution, audio)
    child = None
    failure = None
    started = time.monotonic()
    try:
        with (session / 'host.log').open('xb') as log:
            child = subprocess.Popen(command, cwd=executable.parent, env=env, stdout=log,
                stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            write_json(session / 'launch.json', {'pid': child.pid, 'arguments': command,
                       'qualification': result['qualification'], 'tool_sha256': tool_hash})
            client = None
            while child.poll() is None:
                try:
                    client = workflow.DebugClient(port, connect_timeout=.2, read_timeout=15)
                    break
                except OSError:
                    time.sleep(.05)
            if client is None:
                raise RuntimeError('Native host exited before its debug listener started')
            with client:
                call = client.command
                def read(address, size):
                    data = bytes.fromhex(call('read_ram', addr=address, len=size)['data'])
                    if len(data) != size:
                        raise ValueError('Truncated RAM observation')
                    return data
                def state():
                    return observe(index, offsets, read)
                for event in route:
                    call('checkpoint_field', field=event['field'])
                    while not call('execution_state')['paused']:
                        if child.poll() is not None:
                            raise TimeoutError('Real boot/controller route')
                        time.sleep(.1)
                    execution = call('execution_state')
                    audio = call('audio_state')
                    verify(execution, audio)
                    point = {'field': event['field'], 'execution': execution, 'audio': audio}
                    if event.get('observe'):
                        point['game'] = state()
                        point['counter'] = counters(addresses, read)
                        call('screenshot', path=str(session / f"field-{event['field']}.ppm"))
                    result['route'].append(point)
                    policy = 'zero CPU interpreter/misses; DSP discovery' if args.dsp_discovery else 'zero interpreter/misses'
                    print(f'{args.session}: field {event["field"]}, {policy}', flush=True)
                    # Each supplied controller state is complete; omitted axes are neutral.
                    if 'input' in event:
                        call('set_input', **event['input'])
                result['before_game'] = state()
                if result['before_game']['player'] is None:
                    raise AssertionError('No actual player after the input route')
                if args.profile or args.native_map:
                    call('resume')
                    time.sleep(1)
                    profile = [sys.executable, '-B', str(args.framework / 'tools/profile_native.py'),
                        '--pid', str(child.pid), '--seconds', str(args.profile_seconds),
                        '--out', str(session / 'native-profile.json'),
                        '--host-receipt', str(args.host_receipt.resolve()),
                        '--symbol-dir', str(args.host_receipt.resolve().parent)]
                    if args.native_map:
                        profile.extend(['--module-receipt', str(args.module_receipt.resolve()),
                                        '--native-map', str(args.native_map.resolve())])
                    with (session / 'native-profile.log').open('w') as profile_log:
                        subprocess.run(profile, stdout=profile_log, stderr=subprocess.STDOUT,
                                       check=True)
                def sample():
                    begin = time.perf_counter_ns()
                    value = {'execution': call('execution_state'), 'audio': call('audio_state'),
                             'counter': counters(addresses, read), 'cpu': host_times(child)}
                    end = time.perf_counter_ns()
                    value['host_time_ns'] = (begin + end) // 2
                    value['host'] = value['host_time_ns'] / 1e9
                    value['query_span_ms'] = (end - begin) / 1e6
                    verify(value['execution'], value['audio'])
                    return value
                if not args.route_only:
                    call('resume')
                    time.sleep(1)
                    rows = result['samples']
                    rows.append(sample())
                    for _ in range(args.seconds):
                        time.sleep(1)
                        rows.append(sample())
                    first, last = rows[0], rows[-1]
                    dt = last['host'] - first['host']
                    updates = (last['counter']['main_loops'] - first['counter']['main_loops']) & 0xffffffff
                    framework = (last['counter']['framework_frames'] - first['counter']['framework_frames']) & 0xffffffff
                    if not updates or not framework:
                        raise AssertionError('Game simulation did not advance')
                    metrics = {'seconds': dt, 'updates': updates, 'updates_per_second': updates / dt,
                        'framework_updates': framework, 'framework_updates_per_second': framework / dt,
                        'vi_per_second': (last['execution']['fields'] - first['execution']['fields']) / dt,
                        'guest_cycles_per_update': (last['execution']['cycles'] - first['execution']['cycles']) / updates,
                        'pcm_frames_per_update': (last['audio']['pcm_frames'] - first['audio']['pcm_frames']) / updates}
                    metrics['max_query_span_ms'] = max(row['query_span_ms'] for row in rows)
                    for key in ('underrun_requests', 'missing_bytes', 'dropped_frames', 'stretched_pushes'):
                        metrics[key] = last['audio'][key] - first['audio'][key]
                    if first['cpu'] is not None:
                        total = last['cpu']['total'] - first['cpu']['total']
                        metrics['host_cpu_busy_fraction'] = 1 - (last['cpu']['idle'] - first['cpu']['idle']) / total
                        metrics['process_cpu_ms_per_update'] = (last['cpu']['process'] - first['cpu']['process']) / 10000 / updates
                    result['metrics'] = metrics
                result['after_game'] = state()
                final_audio = call('audio_state')
                verify(call('execution_state'), final_audio)
                if args.dsp_discovery:
                    discovery(call('execution_state'), final_audio, completed=True)
                else:
                    completed_audio(final_audio)
                result['final_audio'] = final_audio
                call('screenshot', path=str(session / 'after.ppm'))
                call('quit')
            child.wait()
            if child.returncode:
                raise RuntimeError(f'Native host exited with code {child.returncode}')
            result['dsp_code_images'] = {p.name: digest(p) for p in sorted((session / 'dsp-code').glob('*.bin'))}
            if args.dsp_discovery and not any(name.startswith('iram-') for name in result['dsp_code_images']):
                raise RuntimeError('DSP discovery produced no actual uploaded code images')
            if final_audio['dsp_provider'] == 'native-aot':
                from dsp_coverage import summarize_journal
                result['dsp_journal'] = summarize_journal(session / 'dsp-native.jsonl')
                result['dsp_journal_tool_sha256'] = digest(args.framework / 'tools/dsp_coverage.py')
                if not result['dsp_journal']['zero_fallback']:
                    raise RuntimeError('Incomplete or failed native DSP execution journal')
            if result['samples']:
                # The renderer flushes this buffered log at normal shutdown.
                # These are presentation gaps, separate from guest cadence.
                if (session / 'frame-times.csv').is_file():
                    result['host_frame_intervals'] = finalized_frames(session,
                        result['samples'][0]['host_time_ns'],
                        result['samples'][-1]['host_time_ns'])
                else:
                    result['host_frame_intervals'] = {'unavailable': 'Selected provider has no presentation CSV'}
    except Exception as error:
        failure = repr(error)
    finally:
        if child is not None and child.poll() is None:
            # Preserve healthy execution after a transport failure. The finite
            # guest workload remains responsible for its ordinary completion.
            child.wait()
        result['failure'] = failure
        result['elapsed_seconds'] = time.monotonic() - started
        result['exit_code'] = child.returncode if child else None
        result['card_source_unchanged'] = digest(card) == card_hash
        result['copied_card_sha256'] = digest(session / 'MemoryCardA.raw')
        if not result['card_source_unchanged']:
            result['failure'] = 'Original card changed during QA'
        write_json(session / 'result.json', result)
    print(json.dumps({'failure': result['failure'], 'metrics': result.get('metrics'),
                      'evidence': str(session)}, indent=2), flush=True)
    return 1 if result['failure'] else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--framework', type=Path, default=ROOT / 'gcnllr')
    p.add_argument('--work-root', type=Path, required=True)
    p.add_argument('--host-receipt', type=Path, required=True)
    p.add_argument('--module-receipt', type=Path, required=True)
    p.add_argument('--ipl', type=Path, required=True)
    p.add_argument('--disc', type=Path, required=True)
    p.add_argument('--card-fixture', type=Path, required=True)
    p.add_argument('--session', required=True)
    p.add_argument('--annotations', type=Path)
    p.add_argument('--inputs', type=Path, default=ROOT / 'qa/outset-native.json')
    p.add_argument('--seconds', type=int, default=25)
    p.add_argument('--guest-seconds', type=int, default=2000)
    p.add_argument('--route-timeout', type=int, default=360, help=argparse.SUPPRESS)
    p.add_argument('--paced', action='store_true')
    p.add_argument('--route-only', action='store_true', help='Functional boot/input/capture check without a timed interval')
    p.add_argument('--dsp-discovery', action='store_true',
                   help='Allow and capture interpreted DSP coverage; requires --route-only and cannot qualify native acceptance')
    p.add_argument('--profile', action='store_true',
                   help='Diagnostic suspension profile using local host/GPU symbols; requires --route-only')
    p.add_argument('--native-map', type=Path, help='Also resolve CPU functions using this verified linker map; implies --profile')
    p.add_argument('--profile-seconds', type=int, default=20)
    p.add_argument('--gx-profile', action='store_true')
    a = p.parse_args()
    if Path(a.session).name != a.session or a.session in ('.', '..') or a.seconds < 10:
        p.error('Use a simple new session name and measure at least ten seconds')
    if a.dsp_discovery and not a.route_only:
        p.error('--dsp-discovery requires --route-only; interpreted DSP cannot qualify a benchmark')
    if (a.profile or a.native_map) and (not a.route_only or a.dsp_discovery or not 1 <= a.profile_seconds <= 60):
        p.error('CPU sampling requires --route-only, native DSP and a bounded 1–60 second diagnostic')
    raise SystemExit(run(a))


if __name__ == '__main__':
    main()
