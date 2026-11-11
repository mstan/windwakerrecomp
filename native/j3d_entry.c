/* SPDX-License-Identifier: MIT */
#if !defined(_WIN32) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE 1
#endif
#include "j3d_entry.h"
#include "j3d_packet.h"
#include <gcnllr/native_gx.h>
#include <gcnllr/native_render_boundary.h>
#include "gather_pipe_batch.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define WW_EXPORT __declspec(dllexport)
#else
#include <dlfcn.h>
#define WW_EXPORT __attribute__((visibility("default")))
#endif

/* First explicitly bounded native family. Identity is tied to verified
 * GZLE01r0 originals by the preparation receipt; no game bytes are embedded.
 * Other families remain visibly counted on the original comparison path. */
#define WW_J3D_SLICE_RESOURCE_SIZE 6368u
#define WW_J3D_SLICE_RESOURCE_FNV UINT64_C(0xE8DE91158E650A1A)
#define WW_J3D_SYS 0x803EDA58u
#define WW_J3D_DIFF_ENTRY 0x802DEC38u
#define WW_J3D_DRAW_ENTRY 0x802DB494u
#define WW_J3D_DATA_DTOR 0x802ED1A8u

typedef struct {
    CPUState* cpu;
    const WwNativeJ3DProviderApi* provider;
    const GcnllrNativeGxApi* gx;
    WwJ3DRenderer* renderer;
    u64 timebase, captures, draws, original_captures, original_draws, invalidations, resets;
    int initialized;
} WwBridge;
static WwBridge bridge;
static int report_registered;
static GcnNativeRenderBoundary owner_boundary;
static void* boundary_user;

WW_EXPORT void gcnllr_module_native_render_boundary_v1(GcnNativeRenderBoundary callback,void* user) {
    if(bridge.initialized) {
        bridge.provider->destroy(bridge.renderer);bridge.renderer=NULL;bridge.initialized=0;++bridge.resets;
    }
    owner_boundary=callback;boundary_user=user;
}

static void failure(const char* reason) {
    fprintf(stderr,"[ww-native-render-failed] %s\n",reason);fflush(stderr);abort();
}
static const u8* memory(void* user,u32 address,u32 size) {
    WwBridge* b=(WwBridge*)user;
    if(!b->cpu || !ppc_dispatch_poll_read_stable(b->cpu,address,size))return NULL;
    return get_ram_ptr(b->cpu,address,size,NULL);
}
static u32 word(u32 address) {
    const u8* p=memory(&bridge,address,4);if(!p)failure("Unreadable J3D boundary object");return read_be32(p);
}
static int selected_resource(u32 binary) {
    const u8* p=memory(&bridge,binary,32);
    if(!p || read_be32(p)!=0x4A334432u || read_be32(p+4)!=0x62646C34u || read_be32(p+8)!=WW_J3D_SLICE_RESOURCE_SIZE)return 0;
    p=memory(&bridge,binary,WW_J3D_SLICE_RESOURCE_SIZE);if(!p)return 0;
    /* MDL3's already-compiled original display lists contain loader-patched
     * physical addresses. They are not part of native resource identity and
     * are neither parsed nor replayed by this provider. */
    u64 hash=UINT64_C(14695981039346656037);
    for(u32 i=0;i<32;++i){hash^=p[i];hash*=UINT64_C(1099511628211);}
    u32 offset=32;const u32 blocks=read_be32(p+12);if(!blocks || blocks>32)return 0;
    for(u32 block=0;block<blocks;++block) {
        if(offset>WW_J3D_SLICE_RESOURCE_SIZE-8)return 0;
        const u32 tag=read_be32(p+offset),size=read_be32(p+offset+4);
        if(size<8 || size>WW_J3D_SLICE_RESOURCE_SIZE-offset)return 0;
        const u32 kept=tag==0x4D444C33u?8:size;
        for(u32 i=0;i<kept;++i){hash^=p[offset+i];hash*=UINT64_C(1099511628211);}
        offset+=size;
    }
    if(offset!=WW_J3D_SLICE_RESOURCE_SIZE)return 0;
    return hash==WW_J3D_SLICE_RESOURCE_FNV;
}
static u32 packet_binary(u32 packet) {return word(word(word(packet+0x40)+4)+4);}
static void report(void) {
    fprintf(stderr,"[ww-native-render] family=rupee-bdl captures=%llu draws=%llu original-captures=%llu original-draws=%llu invalidations=%llu resets=%llu\n",
        (unsigned long long)bridge.captures,(unsigned long long)bridge.draws,
        (unsigned long long)bridge.original_captures,(unsigned long long)bridge.original_draws,
        (unsigned long long)bridge.invalidations,(unsigned long long)bridge.resets);
}
static void* symbol(void* library,const char* name) {
#if defined(_WIN32)
    return (void*)GetProcAddress((HMODULE)library,name);
#else
    return dlsym(library,name);
#endif
}
static void initialize(void) {
    if(bridge.initialized)return;
    void* gpu=NULL;void* provider=NULL;
#if defined(_WIN32)
    HMODULE own=NULL;wchar_t path[32768];
    if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
        (LPCWSTR)(uintptr_t)&ww_native_j3d_entry,&own))failure("Cannot locate the native CPU module");
    DWORD length=GetModuleFileNameW(own,path,32768);if(!length || length>=32768)failure("Native CPU module path is unavailable");
    wchar_t* end=wcsrchr(path,L'\\');if(!end)failure("Invalid native CPU module path");
    const wchar_t name[]=L"ww-native-j3d.dll";if((size_t)(end-path)+1+sizeof(name)/sizeof(name[0])>32768)failure("Native provider path is too long");
    memcpy(end+1,name,sizeof(name));
    provider=(void*)LoadLibraryExW(path,NULL,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    gpu=(void*)GetModuleHandleW(L"gcnllr-native-gx.dll");
#else
    Dl_info own;if(!dladdr((void*)(uintptr_t)&ww_native_j3d_entry,&own) || !own.dli_fname)failure("Cannot locate the native CPU module");
    char* path=strdup(own.dli_fname);if(!path)failure("Native provider path allocation failed");
    char* end=strrchr(path,'/');if(!end){free(path);failure("Invalid native CPU module path");}
    *end=0;
#if defined(__APPLE__)
    const char* name="/libww-native-j3d.dylib";
    gpu=dlopen("libgcnllr-native-gx.dylib",RTLD_NOW|RTLD_NOLOAD);
#else
    const char* name="/libww-native-j3d.so";
    gpu=dlopen("libgcnllr-native-gx.so",RTLD_NOW|RTLD_NOLOAD);
#endif
    char* library=(char*)malloc(strlen(path)+strlen(name)+1);if(!library){free(path);failure("Native provider path allocation failed");}
    strcpy(library,path);strcat(library,name);provider=dlopen(library,RTLD_NOW|RTLD_LOCAL);free(path);free(library);
#endif
    if(!provider || !gpu)failure("The build-selected native J3D libraries are unavailable");
    typedef const WwNativeJ3DProviderApi* (*GetProvider)(u32);
    typedef const GcWiiNativeJ3DApi* (*GetRender)(u32);
    typedef const GcnllrNativeGxApi* (*GetGx)(u32);
    GetProvider get_provider=(GetProvider)symbol(provider,"ww_native_j3d_get_api");
    GetRender get_render=(GetRender)symbol(gpu,"gc_wii_native_j3d_get_api");
    GetGx get_gx=(GetGx)symbol(gpu,"gcnllr_native_gx_get_api");
    if(!get_provider || !get_render || !get_gx)failure("Native J3D library exports are incomplete");
    bridge.provider=get_provider(WW_NATIVE_J3D_PROVIDER_ABI);bridge.gx=get_gx(GCNLLR_NATIVE_GX_ABI);
    const GcWiiNativeJ3DApi* render=get_render(GC_WII_NATIVE_J3D_ABI);
    if(!bridge.provider || bridge.provider->size!=sizeof(WwNativeJ3DProviderApi) || !bridge.gx || !render)failure("Native J3D library ABI differs from this CPU module");
    WwJ3DMemory mem={&bridge,memory};bridge.renderer=bridge.provider->create(mem,render);
    if(!bridge.renderer)failure("Native J3D provider initialization failed");
    bridge.initialized=1;
    fprintf(stderr,"[ww-native-render] selected=rupee-bdl original-families=counted native-j3d-abi=%u\n",GC_WII_NATIVE_J3D_ABI);
}
static int completed(CPUState* cpu) {
    cpu->cycle_observation_suffix=0;cpu->downcount-=1;cpu->pc=cpu->lr&~3u;return 1;
}
static void publish_draw(u32 mat_packet) {
    mem_write32(bridge.cpu,WW_J3D_SYS+0x58,word(mat_packet+0x34));
    mem_write32(bridge.cpu,WW_J3D_SYS+0x3c,mat_packet);
    mem_write32(bridge.cpu,WW_J3D_SYS+0x54,word(word(mat_packet+0x2c)+0x10));
    u32 count=0;
    for(u32 packet=word(mat_packet+0x28);packet;packet=word(packet+4)) {
        if(++count>4096)failure("Cyclic J3D publication chain");
        if(word(packet+0x10)&0x10u)continue;
        const u32 shape=word(packet+0x24);if(!shape)continue;
        const u32 model=word(packet+0x40),vertex=model+0xcc;
        mem_write32(bridge.cpu,WW_J3D_SYS+0x38,model);mem_write32(bridge.cpu,WW_J3D_SYS+0x40,packet);
        mem_write32(bridge.cpu,WW_J3D_SYS+0x110,word(vertex+0x2c));mem_write32(bridge.cpu,WW_J3D_SYS+0x114,word(vertex+0x30));mem_write32(bridge.cpu,WW_J3D_SYS+0x118,word(vertex+0x34));
        mem_write32(bridge.cpu,shape+0x54,word(packet+0x3c));mem_write32(bridge.cpu,shape+0x58,word(packet+0x28));
        mem_write32(bridge.cpu,shape+0x5c,word(packet+0x2c));mem_write32(bridge.cpu,shape+0x60,word(packet+0x34));
        mem_write32(bridge.cpu,0x803F7948u,(word(shape+0xc)>>2)&7u);mem_write32(bridge.cpu,0x803F794Cu,word(packet+0x3c));
        mem_write8(bridge.cpu,0x803F7950u,*memory(&bridge,shape+0x34,1));mem_write8(bridge.cpu,0x803F7964u,*memory(&bridge,shape+0x48,1));
    }
    mem_write32(bridge.cpu,0x803F7960u,0); /* original resetVcdVatCache */
}
int ww_native_j3d_entry(CPUState* cpu,u32 entry) {
    bridge.cpu=cpu;
    if(!report_registered){atexit(report);report_registered=1;}
    if(entry!=WW_J3D_DATA_DTOR && (cpu->downcount<=-cpu->cycle_budget ||
        (cpu->cycle_deadline_budget>0 && cpu->cycle_deadline_budget+cpu->downcount<=0))) {
        cpu->pc=entry;return 1;
    }
    if(entry==WW_J3D_DATA_DTOR) {
        if(bridge.initialized && cpu->gpr[3]){const u32 binary=word(cpu->gpr[3]+4);bridge.provider->forget_resource(bridge.renderer,binary);++bridge.invalidations;}
        return 0;
    }
    if(entry==WW_J3D_DIFF_ENTRY) {
        const u32 mat_packet=word(WW_J3D_SYS+0x3c),packet=word(mat_packet+0x24);
        if(!packet || !selected_resource(packet_binary(packet))){++bridge.original_captures;return 0;}
        initialize();
        if(!bridge.provider->capture_diff(bridge.renderer,packet,cpu->gpr[3],cpu->gpr[4]))failure(bridge.provider->error(bridge.renderer));
        ++bridge.captures;return completed(cpu);
    }
    if(entry==WW_J3D_DRAW_ENTRY) {
        const u32 mat_packet=cpu->gpr[3];u32 selected=0,other=0,count=0;
        for(u32 packet=word(mat_packet+0x28);packet;packet=word(packet+4)) {
            if(++count>4096)failure("Cyclic J3D selection chain");
            if(word(packet+0x10)&0x10u || !word(packet+0x24))continue;
            if(selected_resource(packet_binary(packet)))++selected;else ++other;
        }
        if(!selected){++bridge.original_draws;return 0;}
        if(other)failure("Selected native and original families share one J3D batch");
        initialize();bw_gather_pipe_drain();
        if(!owner_boundary || !owner_boundary(boundary_user))failure("Machine-owned graphics boundary was not completed before native J3D");
        if(!bridge.provider->draw_packet(bridge.renderer,mat_packet))failure(bridge.provider->error(bridge.renderer));
        publish_draw(mat_packet);++bridge.draws;return completed(cpu);
    }
    return 0;
}
