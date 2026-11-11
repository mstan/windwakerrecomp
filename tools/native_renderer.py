# SPDX-License-Identifier: MIT
"""Build the bounded J3D entry replacement over an attested native CPU build.

Only three private generated chunks are overlaid. Original source, firmware,
comparison module and its receipt remain unchanged. This is an experimental
title candidate; no route/performance acceptance follows from linking it.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
PROFILE=json.loads((ROOT/'title.json').read_text(encoding='utf-8'))
ENTRIES={0x802DB494:('draw__12J3DMatPacketFv',0x90),
         0x802DEC38:('diff__11J3DMaterialFUl',0x204),
         0x802ED1A8:('__dt__12J3DModelDataFv',0x90)}

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
def cache(path):
    result={}
    for line in path.read_text(encoding='utf-8').splitlines():
        if line and not line.startswith(('#','//')) and '=' in line:
            name,value=line.split('=',1);result[name.split(':',1)[0]]=value
    return result
def hook(text,entries):
    header='#include "../generated.h"\n'
    if text.count(header)!=1:raise ValueError('Expected one prepared chunk header')
    text=text.replace(header,header+'#include "j3d_entry.h"\n',1)
    start=int(re.search(r'void func_([0-9A-F]{8})\(CPUState\*',text)[1],16)
    for address in entries:
        marker=f'\nlabel_{address:08X}:\n'
        if text.count(marker)!=1:raise ValueError('Native entry label missing or duplicated')
        insertion=(marker+'    /* Wind Waker: build-selected whole J3D boundary. */\n'
            +f'    if (ww_native_j3d_entry(ctx,0x{address:08X}u)) goto return_dispatch_{start:08X};\n')
        text=text.replace(marker,insertion,1)
    return text

def prepare(args):
    framework=args.framework.resolve();out=args.out.resolve();build=args.build_directory.resolve()
    if out.exists():raise ValueError('Use a fresh native renderer output directory')
    if out==ROOT or out.is_relative_to(ROOT):raise ValueError('Generated chunks must stay outside the title repository')
    baseline=json.loads(args.module_receipt.read_text(encoding='utf-8'))
    original=Path(baseline['module']).resolve()
    if sha(original)!=baseline['sha256']:raise ValueError('Comparison CPU module changed')
    if sha(args.dol)!=PROFILE['dol_sha256']:raise ValueError('Native entry plan requires the verified GZLE01r0 DOL')
    annotation=ROOT/'third_party/tww';symbols=annotation/PROFILE['annotation_config'].replace('config.yml','symbols.txt')
    if subprocess.check_output(['git','-C',str(annotation),'rev-parse','HEAD'],text=True).strip()!=PROFILE['annotation_commit']:
        raise ValueError('Annotation revision differs from the title profile')
    text=symbols.read_text(encoding='utf-8')
    for address,(name,size) in ENTRIES.items():
        if not re.search(r'^'+re.escape(name)+r' = \.text:0x'+f'{address:08X}'+r'; // type:function size:0x'+f'{size:X}'+r'\b',text,re.M):
            raise ValueError('Original entry extent changed: '+name)
    config=cache(build/'CMakeCache.txt');composite=Path(config['COMPOSITE_DIR']).resolve()
    # Preserve the normal producer's source and memory-policy validation. This
    # prevents reusing objects against a changed CPU ABI or dirty prototype.
    sys.path.insert(0,str(framework/'tools'))
    from native_rels import verify_prepared
    rels=[Path(p) for p in baseline['source_inputs'] if Path(p).name=='native-rels.json']
    if len(rels)!=1:raise ValueError('Missing original anchored title preparation')
    work=build.parents[1]
    verify_prepared(composite,rels[0].parent,work,json.loads(rels[0].read_text(encoding='utf-8')))
    checked={}
    for group in (baseline.get('source_inputs',{}),baseline['firmware'].get('inputs',{}),baseline['firmware'].get('outputs',{})):
        for name,expected in group.items():
            if sha(name)!=expected:raise ValueError('Comparison source changed: '+name)
            checked[str(Path(name).resolve())]=expected
    out.mkdir(parents=True)
    selected=[]
    chunks=sorted((composite/'chunks_dol').glob('*.c'))
    for source in chunks:
        match=re.search(r'_([0-9A-F]{8})\.c$',source.name)
        if not match:continue
        start=int(match[1],16);entries=[a for a in ENTRIES if start<=a<start+0x4000]
        if not entries:continue
        body=source.read_text(encoding='utf-8');patched=hook(body,entries)
        # The surrounding producer's generated header remains immutable and
        # retains its original physical memory/compiler contract.
        patched=patched.replace('#include "../generated.h"','#include "'+(composite/'generated.h').as_posix()+'"',1)
        output=out/'chunks'/source.name;output.parent.mkdir(exist_ok=True);output.write_text(patched,encoding='utf-8',newline='\n')
        selected.append({'source':str(source),'original':sha(source),'overlay':str(output),'sha256':sha(output),'entries':entries})
    if sorted(a for row in selected for a in row['entries'])!=sorted(ENTRIES):raise ValueError('Prepared source does not cover every selected boundary')
    quote=lambda p:'"'+str(p).replace('\\','/').replace('"','\\"')+'"'
    attachment='function(ww_attach_native_renderer)\n  set(_target "g${GAME_ID}_recomp")\n  get_target_property(_sources ${_target} SOURCES)\n'
    for row in selected:
        attachment+='  list(REMOVE_ITEM _sources '+quote(row['source'])+')\n'
    attachment+='  set_property(TARGET ${_target} PROPERTY SOURCES "${_sources}")\n'
    for row in selected:
        attachment+='  target_sources(${_target} PRIVATE '+quote(row['overlay'])+')\n'
        for prop in ('COMPILE_OPTIONS','COMPILE_DEFINITIONS','INCLUDE_DIRECTORIES'):
            attachment+='  get_source_file_property(_value '+quote(row['source'])+' '+prop+')\n'
            attachment+='  if(NOT "${_value}" STREQUAL "NOTFOUND")\n    set_source_files_properties('+quote(row['overlay'])+' PROPERTIES '+prop+' "${_value}")\n  endif()\n'
        attachment+='  set_property(SOURCE '+quote(row['overlay'])+' APPEND PROPERTY INCLUDE_DIRECTORIES '+quote(ROOT/'native')+' '+quote(args.core.resolve()/'include')+')\n'
    attachment+='  target_sources(${_target} PRIVATE '+quote(ROOT/'native/j3d_entry.c')+')\n'
    attachment+='  set_source_files_properties('+quote(ROOT/'native/j3d_entry.c')+' PROPERTIES INCLUDE_DIRECTORIES '+quote(str(ROOT/'native')+';'+str(args.core.resolve()/'include'))+')\n'
    attachment+='  if(UNIX AND NOT APPLE)\n    target_link_libraries(${_target} PRIVATE dl)\n  endif()\n'
    attachment+='  set_target_properties(${_target} PROPERTIES RUNTIME_OUTPUT_DIRECTORY '+quote(out/'bin')+' LIBRARY_OUTPUT_DIRECTORY '+quote(out/'bin')+' ARCHIVE_OUTPUT_DIRECTORY '+quote(out/'bin')+')\n'
    attachment+='endfunction()\ncmake_language(DEFER CALL ww_attach_native_renderer)\n'
    attach=out/'attach.cmake';attach.write_text(attachment,encoding='utf-8')
    inputs={str(p.resolve()):sha(p) for p in (Path(__file__),ROOT/'title.json',symbols,args.module_receipt,args.dol,attach,
        ROOT/'native/j3d_entry.c',ROOT/'native/j3d_entry.h',ROOT/'native/j3d_packet.cpp',ROOT/'native/CMakeLists.txt',
        ROOT/'native/test_j3d_packet.cpp',ROOT/'native/j3d_packet.h',args.core/'include/gcnllr/native_j3d.h',
        framework/'include/gcnllr/native_render_boundary.h')}
    result={'schema':1,'original_module':{'path':str(original),'sha256':baseline['sha256']},'build_directory':str(build),
        'original_top_level_includes':config['CMAKE_PROJECT_TOP_LEVEL_INCLUDES'],
        'source_directory':config.get('CMAKE_HOME_DIRECTORY',str(framework/'third_party/bluewake/cmake/composite')),
        'inputs':inputs,'original_sources':checked,'chunks':selected,'native_j3d_abi':2,
        'family':{'kind':'explicit-rupee-bdl-slice','resource_size':6368,'semantic_fnv64':'e8de91158e650a1a',
                  'identity_excludes':'Loader-patched MDL3 command payload; includes every other resource byte'},
        'accepted_game':False,'accepted_performance':False}
    write(out/'preparation.json',result);return result

def build(args,proof,*,owned_rebuilds=()):
    out=args.out.resolve();directory=args.build_directory.resolve();sys.path.insert(0,str(args.framework.resolve()/'tools'))
    from aurora_build import compiler_environment
    from common import run
    env=compiler_environment(out);cmake=shutil.which('cmake',path=env['PATH'])
    target='g'+PROFILE['disc_id']+'_recomp'
    run([cmake,'--build',directory,'--target',target,'--','-n'],env=env,log=out/'baseline-dry-run.log')
    objects=lambda log:set(re.findall(r'Building (?:C|RC) object ([^\r\n]+)',log.read_text(encoding='utf-8')))
    pending=objects(out/'baseline-dry-run.log')
    if pending-set(owned_rebuilds):
        raise ValueError('Comparison cache has unrelated pending work; do not mix changed headers/objects')
    include=proof['original_top_level_includes']+';'+str(out/'attach.cmake')
    configured=False
    try:
        configured=True
        run([cmake,'-S',proof['source_directory'],'-B',directory,'-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES='+include],env=env,log=out/'configure.log')
        run([cmake,'--build',directory,'--target',target,'--','-n'],env=env,log=out/'candidate-dry-run.log')
        for obj in objects(out/'candidate-dry-run.log')-pending:
            if not any(obj.replace('\\','/').endswith('/'+Path(row['overlay']).name+'.obj') for row in proof['chunks']) and not obj.replace('\\','/').endswith('/native/j3d_entry.c.obj'):
                raise ValueError('Overlay unexpectedly rebuilds an unrelated source: '+obj)
        run([cmake,'--build',directory,'--target',target,'--parallel',str(args.jobs)],env=env,log=out/'build.log')
        provider=out/'provider'
        run([cmake,'-S',ROOT/'native','-B',provider,'-G','Ninja','-DCMAKE_CXX_COMPILER=clang++',
             '-DCMAKE_BUILD_TYPE=Release','-DCMAKE_CXX_FLAGS=-march=x86-64','-DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=lld',
             '-DCMAKE_SHARED_LINKER_FLAGS=-fuse-ld=lld','-DBUILD_TESTING=ON','-DGC_WII_CORE_DIR='+str(args.core.resolve())],env=env,log=out/'provider-configure.log')
        run([cmake,'--build',provider,'--parallel',str(args.jobs)],env=env,log=out/'provider-build.log')
        run([shutil.which('ctest',path=env['PATH']),'--test-dir',provider,'--output-on-failure'],env=env,log=out/'provider-test.log')
        library=provider/('ww-native-j3d.dll' if sys.platform=='win32' else 'libww-native-j3d.dylib' if sys.platform=='darwin' else 'libww-native-j3d.so')
        if not library.is_file():raise ValueError('Native J3D provider library missing')
        shutil.copyfile(library,out/'bin'/library.name)
        module=out/'bin'/('g'+PROFILE['disc_id']+'_recomp'+('.dll' if sys.platform=='win32' else '.dylib' if sys.platform=='darwin' else '.so'))
        if not module.is_file():raise ValueError('Native renderer CPU module missing')
        for path,expected in proof['inputs'].items():
            if sha(path)!=expected:raise ValueError('Native renderer source changed during build: '+path)
        write(out/'built.json',{'module':str(module),'sha256':sha(module),'provider':{'path':str(out/'bin'/library.name),'sha256':sha(library)},
            'preparation':{'path':str(out/'preparation.json'),'sha256':sha(out/'preparation.json')},'native_j3d_abi':2,
            'accepted_game':False,'accepted_performance':False,'qualification':'Built explicit slice; live reset/route, side effects, save-load and matched images required'})
    finally:
        if configured:run([cmake,'-S',proof['source_directory'],'-B',directory,'-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES='+proof['original_top_level_includes']],env=env,log=out/'restore-cache.log')
        if sha(proof['original_module']['path'])!=proof['original_module']['sha256']:raise ValueError('Comparison module changed during native renderer build')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('framework','core','module-receipt','build-directory','dol','out'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--jobs',type=int,choices=(1,2),default=1);p.add_argument('--prepare-only',action='store_true')
    args=p.parse_args();proof=prepare(args)
    if not args.prepare_only:build(args,proof)
    print(json.dumps({'output':str(args.out.resolve()),'entries':len(ENTRIES),'built':not args.prepare_only,'accepted_game':False}))
if __name__=='__main__':main()
