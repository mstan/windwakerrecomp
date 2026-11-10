# SPDX-License-Identifier: MIT
"""Compare AOT-lowered system operations with gcnllr's LLE instruction executor.

The interpreter is an isolated test oracle, never a title execution fallback.
Requires the prepared native CPU headers and matching framework core archive.
"""
import argparse,hashlib,json,os,subprocess
from pathlib import Path
from native_aliases import emit


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--framework',type=Path,required=True)
    parser.add_argument('--work-root',type=Path,required=True)
    parser.add_argument('--catalog',type=Path)
    args=parser.parse_args()
    work=args.work_root.resolve();root=args.framework.resolve()
    catalog=args.catalog or work/'reference/windwaker/donor-adapted'
    out=work/'qa/native-aliases';out.mkdir(parents=True,exist_ok=True)
    core=work/'reference/build/reference/runtime/libgcn_runtime_core.a'
    if not core.is_file():raise FileNotFoundError('Build the matching framework core first: '+str(core))
    cases=[]
    for spr in (0,1,8,9,18,19,22,26,27,268,269,272,273,274,275,287,912,919,920,1008):
        for reg in (0,3,31):
            for xo,cost in ((339,1),(467,2)):
                raw=(31<<26)|(reg<<21)|((spr&31)<<16)|((spr&0x3e0)<<6)|(xo<<1)
                cases.append((raw,cost))
    for xo,cost in ((54,5),(86,5),(470,5),(982,4)):
        for ra,rb in ((0,0),(0,31),(3,4),(31,0)):
            cases.append(((31<<26)|(ra<<16)|(rb<<11)|(xo<<1),cost))
    code='#include "gcn_donor_cpu.h"\n#include "cpu/interpreter.h"\n#include "cpu/timing.h"\n#include <stdio.h>\n#include <string.h>\nGcnDonorTiming gcn_donor_timing;\n'
    for i,(raw,cost) in enumerate(cases):code+=f'static void native_{i}(CPUState*ctx) {{\n'+emit(raw,0x80001000)+'\n}\n'
    code+='typedef struct {u32 raw,cost;void(*run)(CPUState*);} Case;\nstatic const Case cases[]={'+','.join('{0x%xu,%d,native_%d}'%(raw,cost,i) for i,(raw,cost) in enumerate(cases))+'};\n'
    code+=r'''
int main(void) {
 CPUState base;if(!cpu_init(&base))return 2;unsigned checked=0;
 for(unsigned k=0;k<sizeof(cases)/sizeof(*cases);k++)for(unsigned user=0;user<2;user++) {
  CPUState a=base,b;a.pc=0x80001000;a.cycles=100;a.cycle_deadline=1000000;a.timebase=1234567;a.msr=user?0x4000u:0;
  a.cr=0x12345678;a.xer=0xabcdef01;a.lr=0x80401000;a.ctr=33;
  for(unsigned r=0;r<32;r++)a.gpr[r]=0x80001000+4*r;
  a.gpr[0]=0x1fe0;a.spr[1008]=0x1234;a.hid2=0xa0000000;
  write_be32(a.ram+0x1000,cases[k].raw);b=a;
  ppc_decrementer_reset(&a);ppc_decrementer_reset(&b);
  gcn_donor_timing=(GcnDonorTiming){.cycle_budget=1024,.cycle_deadline_budget=1024,.downcount=-7,.cycle_observation_suffix=7};
  cases[k].run(&a);a.cycles+=(u64)-gcn_donor_timing.downcount;
  ppc_decrementer_reset(&b);
  if(!gcn_interpreter_step(&b)){fprintf(stderr,"oracle did not execute\n");return 1;}
  if(memcmp(&a,&b,sizeof a)) {
   fprintf(stderr,"system alias mismatch raw=%08x user=%u pc=%08x/%08x cycles=%llu/%llu\n",cases[k].raw,user,a.pc,b.pc,(unsigned long long)a.cycles,(unsigned long long)b.cycles);
   const u8*x=(const u8*)&a,*y=(const u8*)&b;for(unsigned i=0;i<sizeof a;i++)if(x[i]!=y[i]){fprintf(stderr,"CPU byte%u %02x/%02x\n",i,x[i],y[i]);break;}
   return 1;
  }
  if(gcn_donor_timing.downcount!=-(s64)cases[k].cost){fprintf(stderr,"incorrect cycle charge\n");return 1;}
  checked++;
 }
 printf("AOT system aliases match LLE: %u cases, full CPU/cycles, supervisor/user modes\n",checked);
 gcn_interpreter_shutdown();cpu_free(&base);return 0;
}
'''
    source=out/'oracle.c';source.write_text(code)
    executable=out/'oracle.exe'
    env=dict(os.environ);env['PATH']='C:/msys64/mingw64/bin;'+env['PATH']
    command=['C:/msys64/mingw64/bin/gcc.exe','-O2','-g0','-flto=2','-I'+str(catalog),'-I'+str(root/'third_party/lle/runtime/include'),str(source),str(core),'-o',str(executable)]
    build=subprocess.run(command,env=env,capture_output=True,text=True);(out/'build.log').write_text(build.stdout+build.stderr)
    if build.returncode:print(build.stderr);raise SystemExit(build.returncode)
    result=subprocess.run([str(executable)],env=env,capture_output=True,text=True)
    (out/'result.log').write_text(result.stdout+result.stderr);print(result.stdout+result.stderr)
    (out/'identity.json').write_text(json.dumps({'oracle':'isolated LLE interpreter; not title fallback','cases':len(cases)*2,'passed':result.returncode==0,'adapter_sha256':hashlib.sha256(Path(__file__).with_name('native_aliases.py').read_bytes()).hexdigest(),'core_sha256':hashlib.sha256(core.read_bytes()).hexdigest()},indent=2)+'\n')
    raise SystemExit(result.returncode)


if __name__=='__main__':main()
