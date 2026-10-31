# SPDX-License-Identifier: MIT
"""Thin title adapter for native_title.py and actual-route QA.

The normal ww.py build/qa delegates. This file deliberately owns no compiler,
firmware, renderer or coverage implementation and changes no framework pin.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from annotations import PROFILE, ROOT, checked_checkout


def framework(args):
    path = args.framework.resolve()
    checked_checkout(path, PROFILE['framework_commit'])
    sys.path.insert(0, str(path / 'tools'))
    return path


def build(args, work):
    path = framework(args)
    from common import digest, write_json
    from ww import write_annotations
    cmd = [sys.executable, str(path / 'tools/native_title.py'), '--framework', str(path),
           '--profile', str(ROOT / 'title.json'), '--work-root', str(work),
           '--disc', str(args.disc.resolve()), '--bios', str(args.bios.resolve()),
           '--jobs', str(args.jobs), '--graphics', args.graphics, '--dsp', args.dsp,
           '--memory-mode', args.memory_mode, '--gx-copies', args.gx_copies, '--scheduler', args.scheduler,
           '--memory-cache', args.memory_cache, '--sdk', args.sdk,
           '--native-rel', getattr(args,'native_rel','checked')]
    cmd += ['--service-stack',getattr(args,'service_stack','coupled')]
    cmd += ['--gx-worker',getattr(args,'gx_worker','threaded')]
    cmd += ['--firmware-blocks',getattr(args,'firmware_blocks','reference')]
    for name,default in (('render_pipeline','auto'),('vertex_preparation','planned'),
                         ('copy_owner','auto'),('gx_submission','segmented'),('gx_completion','physical'),
                         ('firmware_cpu','reference'),('firmware_services','original'),
                         ('firmware_access','checked'),('firmware_timing','strict')):
        cmd += ['--'+name.replace('_','-'),getattr(args,name,default)]
    if args.title_math:
        cmd += ['--title-math']
    if getattr(args,'graphics_operations',None):
        cmd += ['--graphics-operations',str(args.graphics_operations.resolve())]
    if args.dsp_aot_dir:
        cmd += ['--dsp-aot-dir', str(args.dsp_aot_dir.resolve())]
    if getattr(args, 'resume_built_from', None):
        cmd += ['--resume-built-from', str(args.resume_built_from.resolve())]
    subprocess.run(cmd, check=True)
    candidate_path = work / 'integrated-title/build.json'
    candidate = json.loads(candidate_path.read_text(encoding='utf-8'))
    if candidate['status'] != 'candidate' or candidate.get('accepted') is not False or \
            candidate['inputs']['profile']['sha256'] != digest(ROOT / 'title.json'):
        raise ValueError('No current native candidate; title acceptance was not established')
    annotation = write_annotations(work, work / 'integrated-title/extracted')
    write_json(work / 'windwaker-integrated-build.json', {
        'title': PROFILE, 'candidate': {'path': str(candidate_path), 'sha256': digest(candidate_path)},
        'annotations': {'path': str(annotation), 'sha256': digest(annotation)},
        'accepted': False, 'qualification': 'native candidate; existing controller/title QA still required'})


def qa(args, work):
    path = framework(args)
    from common import digest
    receipt = json.loads((work / 'windwaker-integrated-build.json').read_text(encoding='utf-8'))
    candidate_path = Path(receipt['candidate']['path'])
    if receipt['title'] != PROFILE or digest(candidate_path) != receipt['candidate']['sha256'] or \
            digest(args.disc) != PROFILE['disc_sha256']:
        raise ValueError('Integrated candidate/title/disc changed')
    candidate = json.loads(candidate_path.read_text(encoding='utf-8'))
    if candidate['status'] != 'candidate' or candidate['inputs']['bios']['ipl.bin']['sha256'] != digest(args.bios / 'ipl.bin'):
        raise ValueError('Integrated candidate/IPL changed')
    for row in (candidate['host_receipt'], candidate['module_receipt'], receipt['annotations']):
        if digest(Path(row['path'])) != row['sha256']:
            raise ValueError('Title QA input receipt changed')
    # qa_native_system verifies binary + complete runtime closure, copies the
    # caller's card fixture, checks strict CPU/DSP counters and actual input /
    # game state checkpoints. Do not turn bounded boot coverage into acceptance.
    cmd = [sys.executable, str(ROOT / 'tools/qa_native_system.py'), '--framework', str(path),
           '--work-root', str(work), '--host-receipt', candidate['host_receipt']['path'],
           '--module-receipt', candidate['module_receipt']['path'], '--ipl', str(args.bios / 'ipl.bin'),
           '--disc', str(args.disc.resolve()), '--card-fixture', str(args.card_fixture.resolve()),
           '--annotations', receipt['annotations']['path'], '--inputs', str(args.inputs.resolve()),
           '--session', args.session, '--route-only']
    subprocess.run(cmd, check=True)


def request(port, method, **params):
    """Actual native-machine wire protocol, including fail-closed errors."""
    with socket.create_connection(('127.0.0.1', port), timeout=5) as sock:
        stream = sock.makefile('rwb')
        stream.write((json.dumps(dict(id=1, cmd=method, **params)) + '\n').encode())
        stream.flush()
        reply = stream.readline()
        if not reply:
            raise EOFError('Native machine closed the debug connection')
        value = json.loads(reply)
        if value.get('id') != 1 or not value.get('ok'):
            raise RuntimeError(value)
        return value


def prepare_launch(args, work, *, start_paused=False):
    path = framework(args)
    from common import digest, environment, write_json
    stamp = json.loads((work / 'windwaker-integrated-build.json').read_text(encoding='utf-8'))
    candidate_path = Path(stamp['candidate']['path'])
    if stamp['title'] != PROFILE or digest(candidate_path) != stamp['candidate']['sha256'] or \
            digest(args.disc) != PROFILE['disc_sha256']:
        raise ValueError('Integrated candidate/title/disc changed')
    candidate = json.loads(candidate_path.read_text(encoding='utf-8'))
    if candidate['status'] != 'candidate' or candidate['inputs']['bios']['ipl.bin']['sha256'] != digest(args.bios / 'ipl.bin'):
        raise ValueError('Integrated candidate/IPL changed')
    for row in (candidate['host_receipt'], candidate['module_receipt']):
        if digest(Path(row['path'])) != row['sha256']:
            raise ValueError('Native build receipt changed')
    host = json.loads(Path(candidate['host_receipt']['path']).read_text(encoding='utf-8'))
    module = json.loads(Path(candidate['module_receipt']['path']).read_text(encoding='utf-8'))
    executable, cpu_module = Path(host['executable']), Path(module['module'])
    if digest(executable) != host['sha256'] or digest(cpu_module) != module['sha256']:
        raise ValueError('Native executable/module changed')
    for name, expected in host['runtime_libraries'].items():
        if Path(name).name != name or digest(executable.parent / name) != expected:
            raise ValueError('Native runtime library changed: ' + name)
    if Path(args.session).name != args.session or args.session in ('.', '..'):
        raise ValueError('Use one simple session name')
    session = work / 'sessions' / args.session
    session.mkdir(parents=True, exist_ok=True)
    data, cache = session / 'data', session / 'cache'
    data.mkdir(exist_ok=True); cache.mkdir(exist_ok=True)
    card = session / 'MemoryCardA.raw'
    if args.card_fixture and not card.exists():
        source_hash = digest(args.card_fixture)
        # Exclusive creation never overwrites persistent progress, even if a
        # second launcher starts the same session concurrently.
        with args.card_fixture.open('rb') as source, card.open('xb') as target:
            shutil.copyfileobj(source, target)
        if digest(card) != source_hash or digest(args.card_fixture) != source_hash:
            raise ValueError('Memory-card fixture changed while copying')
    command = [str(executable), str(args.bios / 'ipl.bin'), '--boot', '--module', str(cpu_module),
               '--disc', str(args.disc.resolve()), '--graphics', str(data), str(cache),
               '--card-a', str(card), '--debug-port', str(args.port),
               '--guest-seconds', str(args.duration or 3600), '--dispatch-limit', '1000000000000']
    if not args.playtest:
        command += ['--hidden', '--mute']
    if not (args.paced or args.playtest):
        command += ['--unpaced']
    if start_paused:
        command += ['--start-paused']
    env = environment(session, playback=args.playtest)
    # Both maintained presenters explicitly start windowed; do not load donor
    # fullscreen settings. playback=True restores the real audio device.
    env.update(GCN_WINDOW_TITLE='The Legend of Zelda: The Wind Waker')
    env['GCNLLR_FRAME_TIMES'] = str(session / ('frame-times-' + str(time.time_ns()) + '.csv'))
    tag = time.strftime('%Y%m%d-%H%M%S') + '-' + str(time.time_ns())
    evidence = session / ('launch-' + tag + '.json')
    write_json(evidence, {'arguments': command, 'candidate': stamp['candidate'],
        'host': host['sha256'], 'module': module['sha256'], 'playtest': args.playtest,
        'card': str(card), 'qualification': 'Launch only; gameplay and performance acceptance remain separate'})
    return dict(command=command, env=env, session=session, tag=tag,
                executable=executable, host=host, module=module)


def launch(args, work):
    from common import write_json
    prepared=prepare_launch(args,work)
    command,env,session,tag,executable=(prepared[k] for k in ('command','env','session','tag','executable'))
    with (session / ('host-' + tag + '.log')).open('xb') as log:
        result = subprocess.run(command, cwd=executable.parent, env=env, stdout=log,
            stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    write_json(session / ('exit-' + tag + '.json'), {'exit_code': result.returncode})
    if result.returncode:
        raise RuntimeError('Native machine exited with code ' + str(result.returncode))
