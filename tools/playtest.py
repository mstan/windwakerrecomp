# SPDX-License-Identifier: MIT
"""Prepare an owner playtest through the normal verified native title launcher."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import time
from types import SimpleNamespace

from annotations import ROOT, Index
from game_state import layout, observe, counter_addresses, counters
from native_workflow import prepare_launch, framework
from qa_native_system import strict


def launch(args, work):
    framework(args)
    from common import digest, write_json
    # Reusing a session could silently substitute its old card for this fixture.
    session=work/'sessions'/args.session
    if session.exists():raise ValueError('Use a fresh owner session; existing progress is preserved')
    with socket.socket() as reserve:
        reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1]
    selected=SimpleNamespace(**vars(args))
    selected.port=port;selected.playtest=True;selected.paced=True;selected.duration=3600
    source_hash=digest(args.card_fixture)
    prepared=prepare_launch(selected,work,start_paused=True)
    command,env=prepared['command'],prepared['env']
    index=Index(json.loads((work/'annotations/GZLE01.json').read_text()))
    offsets=layout()
    events=json.loads(args.inputs.read_text())
    if not events or any(type(e.get('field')) is not int or e['field']<=0 for e in events) or any(
            a['field']>=b['field'] for a,b in zip(events,events[1:])):
        raise ValueError('Expected an increasing controller checkpoint route')
    record=dict(status='preparing',arguments=command,port=port,
                host_sha256=prepared['host']['sha256'],module_sha256=prepared['module']['sha256'],
                card_source_sha256=source_hash,route=[],tool_sha256=digest(Path(__file__)))
    with (session/'owner-host.log').open('xb') as log:
        child=subprocess.Popen(command,cwd=prepared['executable'].parent,env=env,stdout=log,
            stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    record['pid']=child.pid
    stream=None;connection=None;serial=0
    try:
        began=time.monotonic()
        while child.poll() is None and time.monotonic()-began<60:
            try:connection=socket.create_connection(('127.0.0.1',port),timeout=.5);break
            except OSError:time.sleep(.1)
        if connection is None:raise RuntimeError('Native owner debug listener did not start')
        connection.settimeout(30);stream=connection.makefile('rwb')
        def call(cmd,**fields):
            nonlocal serial
            serial+=1;stream.write((json.dumps(dict(id=serial,cmd=cmd,**fields))+'\n').encode());stream.flush()
            response=stream.readline()
            if not response:raise EOFError('Native machine closed the debug connection')
            response=json.loads(response)
            if response.get('id')!=serial or not response.get('ok'):raise RuntimeError(response)
            return response
        def memory(address,size):
            value=bytes.fromhex(call('read_ram',addr=address,len=size)['data'])
            if len(value)!=size:raise ValueError('Short native memory observation')
            return value
        for event in events:
            call('checkpoint_field',field=event['field'])
            while not call('execution_state')['paused']:
                if child.poll() is not None or time.monotonic()-began>args.timeout:
                    raise TimeoutError('Owner boot/controller preparation')
                time.sleep(.1)
            execution,audio=call('execution_state'),call('audio_state');strict(execution,audio)
            observation=dict(field=event['field'],execution=execution)
            if event.get('observe'):observation['game']=observe(index,offsets,memory)
            record['route'].append(observation)
            if 'input' in event:call('set_input',**event['input'])
            print('Owner preparation: field',event['field'],flush=True)
        game=observe(index,offsets,memory)
        if game['player'] is None:raise RuntimeError('Route did not reach an actual player')
        call('screenshot',path=str(session/'ready.ppm'))
        # Physical SDL input must own the controller after preparation.
        first=dict(time=time.monotonic(),execution=call('execution_state'),audio=call('audio_state'),
                   game=counters(counter_addresses(index,offsets),memory))
        call('set_input',enabled=False);call('resume');time.sleep(3)
        execution,audio=call('execution_state'),call('audio_state');strict(execution,audio)
        if audio['muted'] or audio['driver']=='dummy':raise RuntimeError('Owner audio is not enabled')
        if execution['fields']<=events[-1]['field']:raise RuntimeError('Guest did not advance after handoff')
        if audio['pcm_frames']<=first['audio']['pcm_frames']:raise RuntimeError('PCM production did not advance')
        last=dict(time=time.monotonic(),execution=execution,audio=audio,
                  game=counters(counter_addresses(index,offsets),memory))
        if any(last['game'][key] == value for key,value in first['game'].items()):
            raise RuntimeError('Actual game-loop counters did not advance after handoff')
        call('screenshot',path=str(session/'running.ppm'))
        if digest(args.card_fixture)!=source_hash:raise RuntimeError('Source card changed')
        record.update(status='ready-pending-owner',game=game,execution=execution,audio=audio,
                      liveness=dict(first=first,last=last),
                      injected_input_released=True,normal_window=True)
        write_json(session/'owner-validation.json',dict(status='pending',checks=[
            dict(id=name,status='pending',notes='') for name in
            ('controls-camera','rendering-audio','area-transition','native-save-reload')]))
    except BaseException as error:
        record.update(status='failed',failure=repr(error))
        if child.poll() is None:child.terminate();child.wait(timeout=20)
        raise
    finally:
        if stream:stream.close()
        if connection:connection.close()
        write_json(session/'handoff.json',record)
    print(json.dumps(dict(status=record['status'],pid=child.pid,port=port,session=str(session))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('framework','work-root','bios','disc','card-fixture'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--session',required=True)
    p.add_argument('--inputs',type=Path,default=ROOT/'qa/outset-native.json')
    p.add_argument('--timeout',type=float,default=600)
    a=p.parse_args();launch(a,a.work_root.resolve())
