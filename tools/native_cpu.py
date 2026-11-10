# SPDX-License-Identifier: MIT
"""Prepare a native DOL module and optional SDK services on gcnllr's machine ABI.

The output is private generated guest code. It never initializes guest state;
the real IPL/apploader must load matching bytes before the module can execute.
"""
from __future__ import annotations
import argparse,collections,hashlib,json,re,struct,subprocess,sys,shutil
from pathlib import Path
from annotations import PROFILE,checked_checkout
from native_aliases import lower as lower_aliases

def template(value: str) -> str:
    """Undo Python function indentation in multiline C templates only."""
    lines=value.splitlines(keepends=True)
    return lines[0]+''.join(line[4:] if line.startswith('    ') else line for line in lines[1:])

def put(path: Path, content: str) -> None:
    if not path.is_file() or path.read_text(encoding='utf-8')!=content:
        path.write_text(content,encoding='utf-8')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--framework',type=Path,required=True)
    parser.add_argument('--work-root',type=Path,required=True)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--services',choices=('hle','lle'),default='hle')
    parser.add_argument('--window',type=int,choices=range(1,6145),default=1024,metavar='CYCLES')
    parser.add_argument('--jobs',type=int,choices=range(1,9),default=2)
    parser.add_argument('--no-inline-memory',action='store_true')
    parser.add_argument('--regenerate',action='store_true')
    args=parser.parse_args()
    root=args.framework.resolve();w=args.work_root.resolve()
    checked_checkout(root,PROFILE['framework_commit'])
    lock=json.loads((root/'donors.lock.json').read_text())
    donor=root/'third_party/bluewake'
    checked_checkout(donor,lock['bluewake']['commit'])
    pins=json.loads((donor/'config/dependencies.lock.json').read_text())['dependencies']
    dependency=w/'dependencies/recompcore'
    for name,path in [('recompcore',dependency),('dolrecomp',dependency/'DolRecomp')]:
        pin=next(d for d in pins if d['id']==name)
        checked_checkout(path,pin.get('local_checkout',{}).get('sha',pin['sha']))
    dep=dependency/'GXRuntime'
    sys.path.insert(0,str(root/'tools'))
    from native_memory import prepare as prepare_memory
    from native_direct import header as direct_header
    from aurora_build import compiler_environment
    from common import run,digest,write_json
    env=compiler_environment(w)
    cmake=shutil.which('cmake',path=env['PATH'])
    build=w/'native/dolrecomp';compiler=build/('dolrecomp.exe' if sys.platform=='win32' else 'dolrecomp')
    if not (build/'CMakeCache.txt').is_file():
        run([cmake,'-S',dependency/'DolRecomp','-B',build,'-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_C_COMPILER=clang','-DCMAKE_CXX_COMPILER=clang++','-DCMAKE_DISABLE_FIND_PACKAGE_ZLIB=ON','-DBUILD_TESTING=OFF'],env=env,log=w/'native-cpu/logs/configure-compiler.log')
    run([cmake,'--build',build,'--target','dolrecomp','--parallel',args.jobs],env=env,log=w/'native-cpu/logs/refresh-compiler.log')
    dol=w/'reference/windwaker/extracted/sys/main.dol'
    if digest(dol)!=PROFILE['dol_sha256']:raise ValueError('Original DOL identity differs from title.json')
    raw=w/'reference/windwaker/donor-native';src=raw/'generated'
    generation={'dol_sha256':PROFILE['dol_sha256'],'compiler_sha256':digest(compiler),'arguments':['--gamecube','--backend','c','--semantics','exact','--partition-instructions','4096']}
    stamp=raw/'gcnllr-generation.json'
    prior=json.loads(stamp.read_text()) if stamp.is_file() else {}
    valid=prior.get('identity')==generation and all((src/p).is_file() and digest(src/p)==h for p,h in prior.get('outputs',{}).items()) and bool(prior.get('outputs'))
    if args.regenerate or not valid:
        run([compiler,*generation['arguments'],'-j',args.jobs,dol,raw],env=env,log=w/'native-cpu/logs/generate.log')
        files=[src/'generated.h',src/'generated.c',*sorted((src/'chunks').glob('*.c'))]
        write_json(stamp,{'identity':generation,'outputs':{p.relative_to(src).as_posix():digest(p) for p in files}})
    out=(args.out or w/'reference/windwaker/donor-adapted').resolve()
    out.mkdir(parents=True,exist_ok=True);(out/'chunks').mkdir(exist_ok=True);(out/'core').mkdir(exist_ok=True)
    sys.path.insert(0,str(donor/'scripts/windows'))
    import chunk_headers,fast_blocks,direct_calls,return_ranges,behaviour_timing,inline_save_restore_gpr,lean_memory,lean_deadlines
    starts={int(p.stem.rsplit('_',1)[1],16) for p in (src/'chunks').glob('*.c')}
    declared={int(m,16) for m in re.findall(r'^void func_([0-9A-F]{8})\(CPUState\* ctx\);',(src/'generated.h').read_text(),re.M)}
    if starts!=declared:raise ValueError('Unexpected/stale generated chunk set; use a clean content-identified generation directory')
    selected=set(starts);ordered_starts=sorted(starts);index_of={v:i for i,v in enumerate(ordered_starts)}
    enable_services=args.services=='hle';inline_memory=not args.no_inline_memory
    # These entry bindings remain in the title package. JudgeFilter had no
    # accepted native cases in the measured route; leave its native CPU body
    # without a service hook that would always decline.
    natives={0x8030D0C8,0x8030D0FC,0x8030DA44,0x8030DA98,0x8030DCE0,0x8030DD04,0x8030DD28,0x8030DE50,0x8030DEAC,0x8030DECC,0x8030E0B4,0x8030DE0C,0x8030DE68,0x802DA64C,0x802DA724,0x8032DB44,0x80041544,0x8004156C,0x80041578,0x80041588} if enable_services else set()
    transform_counts=collections.Counter();inline_save_restore_gpr.validate_helpers(src)
    if inline_memory:prepare_memory(out)
    dol=(w/'reference/windwaker/extracted/sys/main.dol').read_bytes()
    assert hashlib.sha256(dol).hexdigest()==PROFILE["dol_sha256"]
    float_source=(dep/'src/core/cpu_interpreter_float.c').read_text(encoding="utf-8")
    private=(dep/'src/core/cpu_interpreter_private.h').read_text(encoding="utf-8")
    exports=set(re.findall(r'^\w+\s+(\w+)\([^;]*?\)\s*\{',float_source,re.M))
    prefix=''.join(f'#define {name} gcn_donor_{name}\n' for name in sorted(exports))
    put(out/'donor_float.c','/* GPL-3.0-or-later; adapted from pinned GXRuntime cpu_interpreter_float.c. */\n'+prefix+float_source)
    put(out/'cpu_interpreter_private.h',private)
    put(out/'donor_tables.c',(dep/'src/core/cpu_interpreter_table.c').read_text(encoding="utf-8"))
    api='#ifndef GCN_DONOR_FLOAT_API_H\n#define GCN_DONOR_FLOAT_API_H\n#include "cpu/cpu.h"\n'+''.join(m[1]+'gcn_donor_'+m[2]+m[3]+';\n' for m in re.finditer(r'^(\w+\s+)(ppc_\w+)(\([^;]*?\))\s*\{',float_source,re.M))+'#endif\n'
    put(out/'donor_float_api.h',api)
    # Float-only donor code sees our canonical CPU ABI. Prefix public names so
    # the reference numeric implementation and the borrowed one remain separate.
    types=(dep/'include/core/types.h').read_text(encoding="utf-8")
    bits=types[types.index('static inline f32 f32_value'):types.rindex('#endif')]
    core=template('''#ifndef GCN_DONOR_CORE_CPU_H
    #define GCN_DONOR_CORE_CPU_H
    #include "gcn_donor_cpu.h"
    #include "memory/memory.h"
    #include "debug/rings.h"
    #include <string.h>
    #include <stdio.h>
    #define PPC_MSR_FP 0x2000u
    #define PPC_MSR_EE 0x8000u
    /* This bus has no registered aliases over MEM1. Debug write observers remain
     * on the maintained store path. Range approval excludes physical/mirror RAM
     * because these donor kernels subtract GC_RAM_BASE themselves. */
    #define g_ppc_guest_aliases_overlap_mem1 false
    #define g_mem_write_journal (gcn_watch_len ? (void*)1 : NULL)
    static inline bool ppc_dispatch_poll_read_stable(CPUState*c,u32 a,u32 n) {
     return c->ram && n && n<=c->ram_size && (u32)(a-GC_RAM_BASE)<=c->ram_size-n;
    }
    static inline u8* get_ram_ptr(CPUState*c,u32 a,u32 n,u32* offset) {
     u32 available;u8*p=gcn_mem_resolve(c,a,&available);
     if(!p || n>available)return NULL;if(offset)*offset=(u32)(p-c->ram);return p;
    }
    static inline void clear_matching_reservation(CPUState*c,u32 a) {
     if(c->reserve_valid && gcn_reservation_hit(c->reserve_addr,a))c->reserve_valid=false;
    }
    ''')+bits+'\n#endif\n'
    put(out/'core/cpu.h',core)
    compat=template('''/* Experimental native-code ABI adapter; canonical machine state/bus. */
    #ifndef GCN_DONOR_CPU_H
    #define GCN_DONOR_CPU_H
    #include "cpu/cpu.h"
    #include "cpu/fast_title.h"
    #include "donor_float_api.h"
    typedef struct {s64 cycle_budget,cycle_deadline_budget,downcount;u32 cycle_observation_suffix;u64 accounted;} GcnDonorTiming;
    extern GcnDonorTiming gcn_donor_timing;
    void gcn_donor_commit_prefix(CPUState*,bool);
    static inline bool gcn_donor_poll_stable(CPUState*c,u32 a,u32 n) {
     if(!c->ram || !n || n>c->ram_size || (u32)(a-GC_RAM_BASE)>c->ram_size-n ||
        c->exception || !gcn_debug_native_can_skip())return false;
     return !(c->msr&0x8000u) || (!gcn_pi_external_pending() && !ppc_decrementer_pending());
    }
    #define DOLRECOMP_POLL_READ_STABLE(c,a,n) gcn_donor_poll_stable(c,a,n)
    static inline void gcn_donor_refund(void) {
     gcn_donor_timing.downcount+=gcn_donor_timing.cycle_observation_suffix;
     gcn_donor_timing.cycle_observation_suffix=0;
    }
    static inline bool ppc_fp_available_inline(CPUState* c,u32 cia) {
     if(c->msr&0x2000u)return true;gcn_donor_refund();ppc_fp_unavailable(c,cia);return false;
    }
    static inline bool ppc_psq_load_inline(CPUState*c,u8 d,u32 ea,bool w,u8 qr,bool indexed,u32 cia) {
     ppc_psq_load(c,d,ea,w,qr,indexed,cia);if(c->exception)gcn_donor_refund();return !c->exception;
    }
    static inline bool ppc_psq_store_inline(CPUState*c,u8 d,u32 ea,bool w,u8 qr,bool indexed,u32 cia) {
     ppc_psq_store(c,d,ea,w,qr,indexed,cia);if(c->exception)gcn_donor_refund();return !c->exception;
    }
    #endif
    ''')
    put(out/'gcn_donor_cpu.h',compat)
    missing=sorted(n for n in exports if n.startswith('ppc_'))
    def adapt(s):
     for f in ('cycle_budget','cycle_deadline_budget','cycle_observation_suffix','downcount'):
      s=re.sub(r'\b(?:ctx|cpu|c)->'+f+r'\b','gcn_donor_timing.'+f,s)
     s=re.sub(r'\bfunc_([0-9A-Fa-f]+)\b',r'gcn_donor_func_\1',s)
     s=re.sub(r'\bdolrecomp_call_depth\b','gcn_donor_call_depth',s)
     s=re.sub(r'\b(?:'+'|'.join(missing)+r')\b',lambda m:'gcn_donor_'+m[0],s)
     s=re.sub(r'^(\s*)gcn_donor_func_([0-9A-Fa-f]+),$',lambda m:m[0] if int(m[2],16) in selected else m[1]+'NULL,',s,flags=re.M)
     s=re.sub(r'return gcn_donor_func_([0-9A-Fa-f]+);',lambda m:m[0] if int(m[1],16) in selected else 'return NULL;',s)
     return s.replace('#define DOLRECOMP_CPU_HEADER "cpu/cpu.h"','#define DOLRECOMP_CPU_HEADER "gcn_donor_cpu.h"')
    put(out/'inline_fp.h',adapt((root/'third_party/bluewake/cmake/composite/inline_fp.h').read_text(encoding="utf-8")))
    put(out/'inline_gpr.h',adapt((root/'third_party/bluewake/cmake/composite/inline_gpr.h').read_text(encoding="utf-8")))
    service_sources=[]
    if enable_services:
     for name in ('native_math','native_vec','native_j3d','native_search','native_work_pool'):
      for suffix in ('.c','.h'):
       p=root/'third_party/bluewake/cmake/composite'/(name+suffix)
       content=p.read_text(encoding="utf-8")
       if name=='native_math' and suffix=='.c':
        content=content.replace('#include <math.h>','#include <math.h>\n#include "inline_fp.h"\n/* The MinGW float FMA path differed from the instruction floor. Reuse\n * its fused-double plus single-rounding rule for finite single operands. */\nstatic float gcn_service_fmaf(float a,float b,float c) { return (float)bw_fp_fma_single(a,b,c); }')
        content=content.replace('fmaf(', 'gcn_service_fmaf(').replace('gcn_service_gcn_service_fmaf(', 'gcn_service_fmaf(')
       # The donor's internal silent-boundary query is supplied by this runtime.
       if name=='native_search' and suffix=='.c':
        content=content.replace('bw_edge_filter_enabled && bw_edge_watch_ready && bw_host_quiet(cpu) && bw_edge_unwatched(address)','bw_direct_call_ready(cpu,address)')
       put(out/p.name,adapt(content))
      service_sources.append(out/(name+'.c'))
    put(out/'direct_calls.h',template('''/* SPDX-License-Identifier: GPL-3.0-or-later
     * BlueWake direct-call interface on gcnllr's canonical machine boundary. */
    #ifndef GCN_DONOR_DIRECT_H
    #define GCN_DONOR_DIRECT_H
    #include "core/cpu.h"
    typedef void (*BwChunkFn)(CPUState*);
    extern BwChunkFn const bw_chunk_fns[];
    extern unsigned bw_direct_depth;
    bool bw_direct_call_ready(const CPUState*,u32);
    bool bw_call_translated(CPUState*,u32);
    int bw_native_call(CPUState*,u32);
    int gcn_donor_service_try(CPUState*,u32);
    #endif
    '''))
    for p in [src/'generated.h',src/'generated.c']+list((src/'chunks').glob('*.c')):
     if p.parent.name=='chunks' and int(p.stem.rsplit('_',1)[1],16) not in selected:continue
     text=p.read_text(encoding="utf-8")
     if p.parent.name=='chunks':
      own=int(p.stem.rsplit('_',1)[1],16)
      text=chunk_headers.transform(text,p,inline_fp=True,gather_pipe=False)
      if inline_memory:text=text.replace('#include "../generated.h"','#include "gcn_donor_memory.h"\n#include "../generated.h"',1)
      text,n=inline_save_restore_gpr.transform(text,set());transform_counts['gpr']+=n
      text,n=fast_blocks.transform(text,lean=True);transform_counts['prepaid']+=n
      if inline_memory:
       text,n=lean_memory.transform(text);transform_counts['lean_memory_accesses']+=n
       text,n=lean_deadlines.transform(text);transform_counts['lean_deadline_checks']+=n
      text,n=direct_calls.transform(text,own,ordered_starts,index_of,set(),natives=natives);transform_counts['direct']+=n
      text,n=direct_calls.transform_indirect(text,set());transform_counts['indirect']+=n
      text,n=return_ranges.transform(text);transform_counts['returns']+=n
      text,n=behaviour_timing.transform(text,loop_checks=True);transform_counts['timing']+=n
      if enable_services:
       begin=text.index('void func_%08X(CPUState* ctx)'%own)
       body=text[begin:]
       for pc in sorted(natives):
        anchor='label_%08X:\n'%pc
        if anchor in body:
         body=body.replace(anchor,anchor+'    ctx->pc = 0x%08Xu;\n    if (gcn_donor_service_try(ctx, 0x%08Xu)) goto return_dispatch_%08X;\n'%(pc,pc,own))
         transform_counts['service_hooks']+=1
       text=text[:begin]+body
     if p.parent.name=='chunks':text=text.replace('#include "direct_calls.h"','#include "direct_fast.h"')
     target=out/p.relative_to(src);content=adapt(text)
     content,n=lower_aliases(content);transform_counts['native_system_aliases']+=n
     if not target.exists() or target.read_text(encoding="utf-8")!=content:put(target,content)
    sections=[]
    for i in range(7):
     off,addr,size=(struct.unpack_from('>I',dol,b+i*4)[0] for b in (0,0x48,0x90))
     if size:sections.append((off,addr,size))
    def fnv(data):
     h=0xcbf29ce484222325
     for byte in data:h=((h^byte)*0x100000001b3)&0xffffffffffffffff
     return h
    ranges=[]
    for p in sorted((src/'chunks').glob('*.c')):
     start=int(p.stem.rsplit('_',1)[1],16)
     if start not in selected:continue
     off,addr,size=next(s for s in sections if s[1]<=start<s[1]+s[2])
     end=min(start+16384,addr+size);blob=dol[off+start-addr:off+end-addr]
     ranges.append((start,end,fnv(blob)))
    assert len(ranges)==len(selected) and all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:]))
    boundary=direct_header((a,b) for a,b,h in ranges)
    fp_gate=template('''
    GCN_NATIVE_INLINE bool gcn_native_fp_available(CPUState*c,u32 cia) {
     if(c->msr&0x2000u)return true;
     return ppc_fp_available_inline(c,cia);
    }
    #define ppc_fp_available_inline gcn_native_fp_available
    ''')
    boundary=boundary.replace('#define bw_direct_call_ready',fp_gate+'\n#define bw_direct_call_ready')
    put(out/'direct_fast.h',boundary)
    table='static const GcnAotRange ranges[]={'+','.join('{0x%x,0x%x}'%(a,b) for a,b,h in ranges)+'};\n'
    table+='static const u64 hashes[]={'+','.join('0x%xULL'%h for a,b,h in ranges)+'};\n'
    module=template('''/* Private translated code descriptors; no original media in Git. */
    #include "generated.h"
    #include "cpu/aot_module.h"
    #include "cpu/fast_title.h"
    #include <stdio.h>
    #include <stdlib.h>
    #define GCN_TITLE_WINDOW ''')+str(args.window)+template('''
    GcnDonorTiming gcn_donor_timing;
    unsigned gcn_donor_call_depth;
    unsigned bw_direct_depth;
    typedef void (*BwChunkFn)(CPUState*);
    BwChunkFn const bw_chunk_fns[]={''')+','.join('gcn_donor_func_%08X'%a if a in selected else 'NULL' for a in ordered_starts)+template('''};
    ''')+table+template('''
    static u8 states[sizeof(ranges)/sizeof(*ranges)];
    static GcnAotModule module={ranges,hashes,states,sizeof(ranges)/sizeof(*ranges)};
    static PPCHostCall previous_call;
    static bool active,reported;
    static u64 calls,cycles;
    static u64 direct_calls;
    static int service(CPUState*,u32);
    static void report_services(void);
    static void report(void) {fprintf(stderr,"[native-donor-cpu] calls=%llu cycles=%llu verified=%u failed=%u\\n",(unsigned long long)calls,(unsigned long long)cycles,module.verified,module.failed);report_services();}
    void gcn_donor_commit_prefix(CPUState*c,bool suffix) {
     s64 total=-gcn_donor_timing.downcount-(suffix?gcn_donor_timing.cycle_observation_suffix:0);
     if(total>(s64)gcn_donor_timing.accounted) {u64 delta=(u64)total-gcn_donor_timing.accounted;c->cycles+=delta;gcn_donor_timing.accounted+=delta;}
    }
    static bool validate(CPUState*c,u32 pc) {
     if(pc>=ranges[0].start && pc<ranges[sizeof(ranges)/sizeof(*ranges)-1].end && dolrecomp_find_original(pc)) {
      if(!gcn_aot_module_dispatchable(&module,c,pc,NULL)) {c->pc=pc;return true;}
     }
     return previous_call?previous_call(c,pc):false;
    }
    bool bw_direct_call_ready(const CPUState*c,u32 pc) {
     if(!c || c->exception || c->halted || bw_direct_depth>=32 || previous_call ||
        gcn_donor_timing.downcount<=-gcn_donor_timing.cycle_budget ||
        !gcn_debug_native_can_skip())return false;
     if((c->msr&0x8000u) && (gcn_pi_external_pending() || ppc_decrementer_pending()))return false;
     return dolrecomp_find_original(pc) && gcn_aot_module_dispatchable(&module,(CPUState*)c,pc,NULL);
    }
    bool bw_call_translated(CPUState*c,u32 pc) {
     if(!bw_direct_call_ready(c,pc))return false;
     DolRecompFunction fn=dolrecomp_find_original(pc);
     c->pc=pc;bw_direct_depth++;direct_calls++;if(!service(c,pc))fn(c);bw_direct_depth--;return true;
    }
    int bw_native_call(CPUState*c,u32 pc) {return service(c,pc);}
    bool gcn_fast_title_call(CPUState*c,u32 pc) {
     if(pc<ranges[0].start || pc>=ranges[sizeof(ranges)/sizeof(*ranges)-1].end)return false;
     if(active || !gcn_aot_module_dispatchable(&module,c,pc,NULL))return false;
     if(!reported) {reported=true;atexit(report);fprintf(stderr,"[native-donor-cpu] experimental static native DOL on canonical machine ABI\\n");}
     gcn_donor_timing=(GcnDonorTiming){.cycle_budget=GCN_TITLE_WINDOW,.cycle_deadline_budget=GCN_TITLE_WINDOW};
     previous_call=c->host_call;c->host_call=validate;active=true;
     int called=service(c,pc) || dolrecomp_call(c,pc);
     gcn_donor_commit_prefix(c,false);cycles+=gcn_donor_timing.accounted;
     active=false;c->host_call=previous_call;previous_call=NULL;
     if(called){calls++;module.native_dispatches++;}return called!=0;
    }
    void gcn_fast_title_invalidate(u32 address,u32 size) {gcn_aot_module_invalidate(&module,address,size);}
    ''')
    if enable_services:
     module+=template('''
    #include "native_math.h"
    #include "native_vec.h"
    #include "native_j3d.h"
    #include "native_search.h"
    static void report_services(void) {
     bluewake_native_math_report();bluewake_native_vec_report();bluewake_native_j3d_report();bluewake_native_search_report();
    }
    static int service(CPUState*c,u32 pc) {
     if(!gcn_debug_native_can_skip() || c->exception || previous_call ||
        !gcn_aot_module_dispatchable(&module,c,pc,NULL))return 0;
     if((c->msr&0x8000u) && (gcn_pi_external_pending() || ppc_decrementer_pending()))return 0;
     bluewake_native_search_enabled=1;
     return bluewake_native_math(c,pc) || bluewake_native_vec(c,pc) ||
            bluewake_native_j3d_transform(c,pc) || bluewake_native_search(c,pc);
    }
    ''')
    else:module+='\nstatic void report_services(void) {}\nstatic int service(CPUState*c,u32 pc) {(void)c;(void)pc;return 0;}\n'
    module=module.replace('static int service(', 'int gcn_donor_service_try(').replace('service(', 'gcn_donor_service_try(')
    module=module.replace('#include "cpu/fast_title.h"','#include "cpu/fast_title.h"\n#include "cpu/native_boundary.h"')
    module=re.sub(r'\bstates\b','gcn_native_chunk_states',module).replace('static u8 gcn_native_chunk_states','u8 gcn_native_chunk_states')
    module=re.sub(r'\bprevious_call\b','gcn_native_previous_call',module).replace('static PPCHostCall gcn_native_previous_call','PPCHostCall gcn_native_previous_call')
    module=module.replace('static bool active,reported;',template('''
    GcnNativeBoundary gcn_native_boundary;
    bool gcn_native_code_cold(CPUState*c,u32 pc) {
     return dolrecomp_find_original(pc) && gcn_aot_module_dispatchable(&module,c,pc,NULL);
    }
    static bool active,reported;
    '''))
    module=module.replace('bool gcn_fast_title_call(CPUState*c,u32 pc) {','bool gcn_fast_title_call(CPUState*c,u32 pc) {\n if(!gcn_native_boundary.bound)gcn_native_boundary_bind(&gcn_native_boundary);')
    if enable_services:
     cases=''.join('case 0x%08Xu:'%pc for pc in sorted(natives))
     module=module.replace('int gcn_donor_service_try(CPUState*c,u32 pc) {','int gcn_donor_service_try(CPUState*c,u32 pc) {\n switch(pc){'+cases+'break;default:return 0;}\n')
    put(out/'module.c',module)
    sources=[out/'module.c',out/'generated.c',out/'donor_float.c',out/'donor_tables.c']+service_sources+[p for p in sorted((out/'chunks').glob('*.c')) if int(p.stem.rsplit('_',1)[1],16) in selected]
    put(out/'sources.cmake','set(GCNLLR_FAST_TITLE_SOURCES\n'+''.join(' "'+p.as_posix()+'"\n' for p in sources)+')\n')

    files=sources+[out/'generated.h',out/'cpu_interpreter_private.h',out/'donor_float_api.h',out/'gcn_donor_cpu.h',out/'core/cpu.h',out/'inline_fp.h',out/'inline_gpr.h',out/'direct_calls.h',out/'direct_fast.h',out/'sources.cmake']
    if inline_memory:files.append(out/'gcn_donor_memory.h')
    if enable_services:files.extend(out/(name+'.h') for name in ('native_math','native_vec','native_j3d','native_search','native_work_pool'))
    for label,path in [('GXRuntime',dep/'LICENSE'),('BlueWake',donor/'LICENSE')]:
        if not path.is_file():raise FileNotFoundError(path)
        target=out/(label+'-LICENSE');shutil.copyfile(path,target);files.append(target)
    identity={'qualification':'EXPERIMENTAL; full-route correctness/performance require validation',
        'dol_sha256':PROFILE['dol_sha256'],'compiler':generation,'chunks':len(ranges),
        'providers':{'cpu':'native-dol','sdk':args.services,'window_cycles':args.window,'inline_memory':inline_memory},
        'donors':{name:next(d for d in pins if d['id']==name) for name in ('recompcore','dolrecomp')},
        'bluewake':lock['bluewake'],'preparation_sha256':digest(Path(__file__)),
        'memory_adapter_sha256':digest(root/'tools/native_memory.py'),
        'direct_adapter_sha256':digest(root/'tools/native_direct.py'),
        'system_alias_adapter_sha256':digest(Path(__file__).with_name('native_aliases.py')),
        'numeric_source_sha256':digest(dep/'src/core/cpu_interpreter_float.c'),
        'canonical_cpu_abi_sha256':digest(root/'third_party/lle/runtime/include/cpu/cpu.h'),
        'transforms':dict(transform_counts),'outputs':{p.relative_to(out).as_posix():digest(p) for p in files}}
    write_json(out/'identity.json',identity)
    print(json.dumps({'output':str(out),'chunks':len(ranges),'providers':identity['providers'],'transforms':dict(transform_counts)},indent=2))

if __name__=='__main__':main()
