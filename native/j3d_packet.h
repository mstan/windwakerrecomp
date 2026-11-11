/* SPDX-License-Identifier: MIT */
#ifndef WW_NATIVE_J3D_PACKET_H
#define WW_NATIVE_J3D_PACKET_H
#include <gcnllr/native_j3d.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct WwJ3DMemory {
    void* user;
    const uint8_t* (*read)(void*,uint32_t address,uint32_t size);
} WwJ3DMemory;
typedef struct WwJ3DRenderer WwJ3DRenderer;
/* GZLE01 revision 0 only, after the consumer verifies title.json identities.
 * The memory callback runs on the machine owner thread. This provider owns
 * no guest execution and emits no graphics commands. */
WwJ3DRenderer* ww_native_j3d_create(WwJ3DMemory,const GcWiiNativeJ3DApi*);
void ww_native_j3d_destroy(WwJ3DRenderer*);
int ww_native_j3d_draw_packet(WwJ3DRenderer*,uint32_t packet);
/* Call at the original material-diff boundary, before another model instance
 * can overwrite the shared material object. This replaces list construction
 * with a typed snapshot for that shape packet. */
int ww_native_j3d_capture_material(WwJ3DRenderer*,uint32_t shape_packet,uint32_t material);
int ww_native_j3d_capture_diff(WwJ3DRenderer*,uint32_t shape_packet,uint32_t material,uint32_t flags);
/* Asset lifetime is explicit: the consumer calls this before a resource is
 * freed or its address reused. State restore rebuilds this native cache. */
void ww_native_j3d_forget_resource(WwJ3DRenderer*,uint32_t binary);
const char* ww_native_j3d_error(const WwJ3DRenderer*);
#define WW_NATIVE_J3D_PROVIDER_ABI 1u
typedef struct WwNativeJ3DProviderApi {
    uint32_t abi, size;
    WwJ3DRenderer* (*create)(WwJ3DMemory,const GcWiiNativeJ3DApi*);
    void (*destroy)(WwJ3DRenderer*);
    int (*capture_diff)(WwJ3DRenderer*,uint32_t,uint32_t,uint32_t);
    int (*draw_packet)(WwJ3DRenderer*,uint32_t);
    void (*forget_resource)(WwJ3DRenderer*,uint32_t);
    const char* (*error)(const WwJ3DRenderer*);
} WwNativeJ3DProviderApi;
const WwNativeJ3DProviderApi* ww_native_j3d_get_api(uint32_t);
#ifdef __cplusplus
}
#endif
#endif
