/* SPDX-License-Identifier: MIT */
/* GZLE01 revision 0. Layouts are from the pinned zeldaret/tww annotations.
 * Drawing scopes never change the guest's pane bounds, animation or matrices. */
#include "backend/native_function_abi.h"
#include "gcnllr/native_ui_view.h"
#include <math.h>

#define ASPECT_ADDRESS 0x803B9A08u
typedef struct { u32 pane,tag,root; float anchor; } HudPane;
static HudPane hud[512];
static unsigned hud_count;

static u8* ram(DrNativeCpu* cpu,u32 address,u32 bytes) {
    const u32 offset=address&0x3fffffffu;
    return offset<=cpu->mem1_size && bytes<=cpu->mem1_size-offset ? cpu->mem1+offset : NULL;
}
static u32 word(DrNativeCpu* cpu,u32 address) {
    const u8* p=ram(cpu,address,4);return p?dr_native_read_be(p,4):0;
}
static float number(DrNativeCpu* cpu,u32 address) {
    const u32 bits=word(cpu,address);float value;memcpy(&value,&bits,4);return value;
}
static float aspect(DrNativeCpu* cpu) {
    const float value=number(cpu,ASPECT_ADDRESS);
    return isfinite(value) && value>0.f ? value : 1.f;
}
static u32 parent(DrNativeCpu* cpu,u32 pane) {
    const u32 tree=word(cpu,pane+0xc0u);
    return tree?word(cpu,tree+0xcu):0;
}
static bool is_hud_root(DrNativeCpu* cpu,u32 pane) {
    return pane && (pane==word(cpu,0x803F7078u) ||
        pane==word(cpu,0x803F707Cu) || pane==word(cpu,0x803F7080u));
}
static float position_anchor(float center) {
    return center<240.f ? -1.f : center>400.f ? 1.f : 0.f;
}
static void capture(DrNativeCpu* cpu,u32 pane,u32 root,float origin,unsigned depth) {
    if(depth>32 || !ram(cpu,pane,0xcc) || hud_count==512)return;
    const float left=number(cpu,pane+0xcu),right=number(cpu,pane+0x14u);
    const float x=origin+left;
    float anchor=position_anchor(x+(right-left)*.5f);
    const u32 tag=word(cpu,pane+8);
    /* Hearts and the connected energy/magic pieces share one anchor even
     * when a longer meter reaches into the middle of the authored layout. */
    if((tag>>16)==0x6874u || (tag>>16)==0x686bu ||
       (tag>>8)==0x6d6272u || (tag>>8)==0x6d6262u ||
       (tag>>8)==0x6d626bu || (tag>>8)==0x656e65u ||
       (tag>>8)==0x656e6du || (tag>>8)==0x656e6bu)anchor=-1.f;
    hud[hud_count++]=(HudPane){pane,tag,root,anchor};
    /* JSUTree = JSUList (12 bytes), JSULink (16 bytes). A child link's
     * object is +0, next is +12; the list head is the pane's tree +0. */
    u32 link=word(cpu,pane+0xb0u);
    for(unsigned n=0;link && n<512;++n) {
        const u32 child=word(cpu,link);
        if(child==pane)break;
        capture(cpu,child,root,x,depth+1);
        link=word(cpu,link+0xcu);
    }
}
void ww_wide_hud_clear(DrNativeCpu* cpu) {(void)cpu;hud_count=0;}
void ww_wide_hud_capture(DrNativeCpu* cpu) {
    hud_count=0;
    for(u32 p=0x803F7078u;p<=0x803F7080u;p+=4) {
        const u32 root=word(cpu,p);if(root)capture(cpu,root,root,0.f,0);
    }
}
u32 ww_wide_pane_begin(DrNativeCpu* cpu) {
    const u32 original=cpu->gpr[3];u32 pane=original,root=0;
    for(unsigned n=0;pane && n<40;++n) {
        if(is_hud_root(cpu,pane)){root=pane;break;}
        pane=parent(cpu,pane);
    }
    float anchor=0.f;
    if(root) {
        pane=original;
        for(unsigned n=0;pane && n<40;++n) {
            bool found=false;
            for(unsigned i=0;i<hud_count;++i)if(hud[i].pane==pane &&
                hud[i].tag==word(cpu,pane+8) && hud[i].root==root) {
                anchor=hud[i].anchor;found=true;break;
            }
            if(found)break;
            pane=parent(cpu,pane);
        }
    }
    return dr_native_ui_view_begin(cpu,aspect(cpu),anchor);
}
u32 ww_wide_center_begin(DrNativeCpu* cpu) {
    return dr_native_ui_view_begin(cpu,aspect(cpu),0.f);
}
u32 ww_wide_full_begin(DrNativeCpu* cpu) {
    /* Full-screen colors remain full-screen, including fade transitions. */
    return dr_native_ui_view_begin(cpu,1.f,0.f);
}
u32 ww_wide_model_begin(DrNativeCpu* cpu) {
    /* g_dComIfG_gameInfo + drawlist (0x5D1C) + mpOpaList2D (0x38).
     * model_draw queues the title boat and logo here; its own return occurs
     * before any geometry is emitted. The buffer's draw is the scope boundary. */
    const u32 buffer=word(cpu,0x803CA95Cu);
    return buffer && cpu->gpr[3]==buffer ?
        dr_native_ui_view_begin(cpu,aspect(cpu),0.f) : UINT32_MAX;
}
void ww_wide_end(DrNativeCpu* cpu,u32 token) {dr_native_ui_view_end(cpu,token);}
void ww_wide_camera(DrNativeCpu* cpu,u32 camera) {
    u8* p=ram(cpu,camera+0x848u,4);
    if(p) {
        const float value=number(cpu,camera+0x848u)*aspect(cpu);
        u32 bits;memcpy(&bits,&value,4);dr_native_write_be(p,4,bits);
    }
}
static int signed_half(DrNativeCpu* cpu,u32 address) {
    const u8* p=ram(cpu,address,2);return p?(s16)dr_native_read_be(p,2):0;
}
u32 ww_wide_map_begin(DrNativeCpu* cpu,u32 kind) {
    const u32 object=cpu->gpr[3];float x=320.f,width=640.f;
    switch(kind) {
    case 0:x=(s32)word(cpu,object+4);width=(s32)word(cpu,object+8)-x;break;
    case 1:x=(s32)word(cpu,object+0x18);width=(s32)word(cpu,object+0x20);break;
    case 2:x=(s32)word(cpu,object+4);width=(s32)word(cpu,object+0xc);break;
    case 3:x=(s32)word(cpu,object+0x44);width=(s32)word(cpu,object+0x4c);break;
    case 4:x=signed_half(cpu,object+0xc);width=signed_half(cpu,object+0x10)-x;break;
    case 5:x=signed_half(cpu,object+0x3c);width=signed_half(cpu,object+0x40)-x;break;
    }
    /* The minimap keeps its original corner; full map screens stay centered. */
    const float anchor=width>0.f && width<320.f ? position_anchor(x+width*.5f) : 0.f;
    return dr_native_ui_view_begin(cpu,aspect(cpu),anchor);
}
