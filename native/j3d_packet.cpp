// SPDX-License-Identifier: MIT
#include "j3d_packet.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstring>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#define WW_EXPORT __declspec(dllexport)
#else
#define WW_EXPORT __attribute__((visibility("default")))
#endif

namespace {
constexpr uint32_t gx_data=0x803f1540;
void need(bool b,const char* reason){if(!b)throw std::runtime_error(reason);}
using Mtx=std::array<float,12>;
Mtx concat(const Mtx& a,const Mtx& b) {
    Mtx out{};
    for(unsigned row=0;row<3;++row)for(unsigned col=0;col<4;++col) {
        out[row*4+col]=a[row*4]*b[col]+a[row*4+1]*b[4+col]+a[row*4+2]*b[8+col];
        if(col==3)out[row*4+col]+=a[row*4+3];
    }
    return out;
}
void normal(const Mtx& m,bool orthonormal,float* out) {
    if(orthonormal){for(unsigned r=0;r<3;++r)std::copy_n(m.data()+r*4,3,out+r*3);return;}
    const float a=m[0],b=m[1],c=m[2],d=m[4],e=m[5],f=m[6],g=m[8],h=m[9],i=m[10];
    const float det=a*(e*i-f*h)+b*(f*g-d*i)+c*(d*h-e*g);
    need(std::isfinite(det) && det!=0,"Singular J3D normal transform");
    const float cofactors[]{e*i-f*h,f*g-d*i,d*h-e*g,c*h-b*i,a*i-c*g,b*g-a*h,b*f-c*e,c*d-a*f,a*e-b*d};
    for(unsigned n=0;n<9;++n)out[n]=cofactors[n]/det;
}
}
struct WwJ3DRenderer {
    WwJ3DMemory memory{};
    const GcWiiNativeJ3DApi* backend{};
    std::map<uint32_t,uint64_t> resources;
    struct MaterialInputs{uint32_t binary{},flags{};GcWiiJ3DDraw values{};};
    std::map<uint32_t,MaterialInputs> material_inputs;
    std::string error;
    const uint8_t* bytes(uint32_t address,uint32_t size)const {
        const auto* p=memory.read(memory.user,address,size);need(p!=nullptr,"Unreadable J3D object range");return p;
    }
    uint8_t u8(uint32_t a)const{return *bytes(a,1);}
    uint16_t u16(uint32_t a)const{const auto* p=bytes(a,2);return uint16_t(uint16_t(p[0])<<8|p[1]);}
    uint32_t u32(uint32_t a)const{const auto* p=bytes(a,4);return uint32_t(p[0])<<24|uint32_t(p[1])<<16|uint32_t(p[2])<<8|p[3];}
    float f32(uint32_t a)const{const float f=std::bit_cast<float>(u32(a));need(std::isfinite(f),"Nonfinite J3D object transform");return f;}
    Mtx matrix(uint32_t a)const{Mtx m;for(unsigned i=0;i<12;++i)m[i]=f32(a+i*4);return m;}
    uint64_t resource(uint32_t binary) {
        auto it=resources.find(binary);if(it!=resources.end())return it->second;
        const auto handle=backend->create_resource(binary);
        if(!handle){GcWiiJ3DStatus status{};backend->status(&status);throw std::runtime_error(status.error);}
        resources.emplace(binary,handle);return handle;
    }
    void view(GcWiiJ3DDraw& job)const {
        const auto type=u32(gx_data+0x420);need(type<=1,"Unsupported J3D projection");
        job.projection[0]=f32(gx_data+0x424);job.projection[5]=f32(gx_data+0x42c);
        job.projection[10]=f32(gx_data+0x434);job.projection[11]=f32(gx_data+0x438);
        job.projection[type?3:2]=f32(gx_data+0x428);job.projection[type?7:6]=f32(gx_data+0x430);
        if(type)job.projection[15]=1;else job.projection[14]=-1;
        job.x=f32(gx_data+0x43c);job.y=f32(gx_data+0x440);job.width=f32(gx_data+0x444);job.height=f32(gx_data+0x448);
        job.near_depth=f32(gx_data+0x44c);job.far_depth=f32(gx_data+0x450);
        const auto top=u32(gx_data+0xf8),bottom=u32(gx_data+0xfc);
        job.clip_x=int32_t((top>>12)&2047)-342;job.clip_y=int32_t(top&2047)-342;
        job.clip_width=int32_t((bottom>>12)&2047)-342-job.clip_x+1;job.clip_height=int32_t(bottom&2047)-342-job.clip_y+1;
    }
    void material(GcWiiJ3DDraw& job,uint32_t mat)const {
        const auto color=u32(mat+0x24),tev=u32(mat+0x2c),texgen=u32(mat+0x28);
        need(u32(color)==0x8039e4fc,"Native J3D color block class is not bound");
        need(u32(tev)==0x8039e300,"Native J3D combiner block class is not bound");
        const auto tgv=u32(texgen);need(tgv==0x8039e49c || tgv==0x8039e3dc || tgv==0x8039e43c,"Native J3D texture block class is not bound");
        job.cull_mode=u8(color+0x40);job.material_inputs=15;
        job.material_inputs|=GC_WII_J3D_LIGHTING;job.channel_count=u8(color+0x14);
        constexpr unsigned channel_order[]{0,2,1,3};
        for(unsigned i=0;i<4;++i) {
            const auto bits=u16(color+0x16+channel_order[i]*2);auto& channel=job.channels[i];
            channel.enabled=(bits>>1)&1;channel.material_source=bits&1;channel.ambient_source=(bits>>6)&1;
            channel.diffuse=(bits>>7)&3;channel.attenuation=(bits>>9)&3;channel.light_mask=((bits>>2)&15)|((bits>>7)&240);
        }
        const auto pe=u32(mat+0x34);need(u32(pe)==0x8039dea0,"Native J3D pixel block class is not bound");
        const auto fog=u32(pe+4);
        if(fog){std::copy_n(bytes(fog,44),44,job.fog_recipe);job.material_inputs|=GC_WII_J3D_FOG;}
        for(unsigned c=0;c<2;++c)for(unsigned ch=0;ch<4;++ch){job.material_colors[c][ch]=u8(color+0xc+c*4+ch);job.material_colors[c+2][ch]=u8(color+4+c*4+ch);}
        // J3DTevBlockPatched::diffTevReg loads three TEV colors; its fourth
        // storage slot is not initialized by every producer and is unused.
        for(unsigned c=0;c<3;++c)for(unsigned ch=0;ch<4;++ch)job.register_colors[c][ch]=static_cast<int16_t>(u16(tev+0x98+c*8+ch*2));
        for(unsigned c=0;c<4;++c)for(unsigned ch=0;ch<4;++ch)job.constant_colors[c][ch]=u8(tev+0xb8+c*4+ch);
        for(unsigned i=0;i<8;++i) {
            job.texture_indices[i]=u16(tev+8+i*2);
            const auto tm=u32(texgen+0x28+i*4);
            if(tm){auto m=matrix(tm+0x64);std::copy(m.begin(),m.end(),job.texture_matrices[i]);job.texture_matrix_mask|=1u<<i;}
            const auto light=u32(color+0x20+i*4);
            if(light) {
                // Read J3DLightInfo, not the separate cached GXLightObj.
                auto& l=job.lights[i];for(unsigned ch=0;ch<4;++ch)l.color[ch]=u8(light+24+ch);
                for(unsigned n=0;n<3;++n){l.cosatt[n]=f32(light+28+n*4);l.distatt[n]=f32(light+40+n*4);l.position[n]=f32(light+n*4);l.direction[n]=f32(light+12+n*4);}
                job.light_mask|=1u<<i;
            }
        }
    }
    void pose(GcWiiJ3DDraw& job,uint32_t packet,uint32_t shape,uint32_t model,uint16_t group)const {
        need(((u32(shape+0xc)>>2)&7)==0,"CPU-deformed J3D geometry needs a native binding");
        need((u32(shape+0xc)&0x200)==0,"J3D inherited shape matrices need a native binding");
        const auto object=u32(u32(shape+0x38)+group*4),kind=u32(object);
        const bool multi=kind==0x8039db2c || kind==0x8039db54 || kind==0x8039db78;
        const bool concat_view=kind==0x8039db98 || kind==0x8039db2c;
        need(multi || kind==0x8039db98 || kind==0x8039dbc0 || kind==0x8039dbe4,"Native J3D matrix class is not bound");
        const auto count=multi?u16(object+8):1;need(count<=10,"J3D matrix palette is too large");
        const auto current_view=u32(packet+0x34);const auto view_no=u32(current_view);
        need(view_no<16,"Unbounded J3D view number");
        const auto scale_flags=u32(packet+0x3c),data=u32(model+4);
        const auto flags=u32(data+0x48),indices=u32(data+0x4c);
        for(unsigned slot=0;slot<count;++slot) {
            auto index=multi?u16(u32(object+0xc)+slot*2):u16(object+4);
            // FFFF preserves the preceding group's palette slot. The caller
            // carries those matrices in job across this shape's groups.
            if(index==65535)continue;
            Mtx position;
            if(concat_view) {
                need(index<u16(data+0x44),"Invalid J3D draw-matrix reference");
                const auto weighted=u8(flags+index);need(weighted<=1,"Invalid J3D matrix weight kind");index=u16(indices+index*2);
                const auto matrices=u32(model+(weighted?0x90:0x8c));
                position=concat(matrix(u32(packet+0x30)),matrix(matrices+index*48));
            }else{
                const auto matrices=u32(u32(packet+0x28)+view_no*4);position=matrix(matrices+index*48);
            }
            std::copy(position.begin(),position.end(),job.positions[slot]);job.position_mask|=1u<<slot;
            if(concat_view || kind==0x8039dbc0 || kind==0x8039db54)normal(position,u8(scale_flags+index)==1,job.normals[slot]);
            else {
                const auto normals=u32(u32(packet+0x2c)+view_no*4);
                for(unsigned n=0;n<9;++n)job.normals[slot][n]=f32(normals+index*36+n*4);
            }
            job.normal_mask|=1u<<slot;
        }
        need(u8(shape+0x34)==0,"J3D NBT scaling needs a native binding");
    }
    void draw(uint32_t mat_packet) {
        const auto mat=u32(mat_packet+0x2c);const auto material_id=u16(mat+0x14);
        std::vector<GcWiiJ3DDraw> jobs;
        size_t count=0;
        for(auto packet=u32(mat_packet+0x28);packet;packet=u32(packet+4)) {
            need(++count<=4096,"Cyclic or unbounded J3D shape packet chain");
            if(u32(packet+0x10)&0x10)continue;
            const auto shape=u32(packet+0x24);if(!shape)continue;
            const auto model=u32(packet+0x40),data=u32(model+4),binary=u32(data+4);
            GcWiiJ3DDraw job{};
            if(u32(packet+0x20)) {
                need((u32(packet+0x38)&~0x110f0ff3u)==0,"Native J3D structural material diff is not bound");
                auto captured=material_inputs.find(packet);need(captured!=material_inputs.end() && captured->second.binary==binary,"J3D material diff has no typed instance snapshot");job=captured->second.values;
            }else material(job,mat);
            job.resource=resource(binary);job.material=material_id;view(job);
            const auto shape_id=u16(shape+8),shape_count=u16(data+0x7c);need(shape_id<shape_count,"Invalid J3D shape index");
            const auto shapes=u32(data+0x80);uint32_t first=0;
            for(unsigned s=0;s<shape_id;++s)first+=u16(u32(shapes+s*4)+0xa);
            const auto groups=u16(shape+0xa);need(groups<=4096,"Unbounded J3D shape groups");
            for(uint16_t group=0;group<groups;++group){pose(job,packet,shape,model,group);job.mesh=first+group;jobs.push_back(job);}
        }
        for(const auto& job:jobs)if(!backend->draw(&job)){GcWiiJ3DStatus status{};backend->status(&status);throw std::runtime_error(status.error);}
    }
};
extern "C" WW_EXPORT WwJ3DRenderer* ww_native_j3d_create(WwJ3DMemory memory,const GcWiiNativeJ3DApi* api) {
    if(!memory.read || !api || api->abi!=GC_WII_NATIVE_J3D_ABI || !api->create_resource || !api->destroy_resource || !api->draw || !api->status)return nullptr;
    auto* r=new WwJ3DRenderer;r->memory=memory;r->backend=api;return r;
}
extern "C" WW_EXPORT void ww_native_j3d_destroy(WwJ3DRenderer* r) {
    if(!r)return;for(const auto& [binary,handle]:r->resources)r->backend->destroy_resource(handle);delete r;
}
extern "C" WW_EXPORT int ww_native_j3d_draw_packet(WwJ3DRenderer* r,uint32_t packet) {
    if(!r)return 0;try{r->draw(packet);r->error.clear();return 1;}catch(const std::exception& e){r->error=e.what();return 0;}
}
extern "C" WW_EXPORT int ww_native_j3d_capture_material(WwJ3DRenderer* r,uint32_t packet,uint32_t material) {
    if(!r)return 0;try{GcWiiJ3DDraw values{};r->material(values,material);const auto model=r->u32(packet+0x40),data=r->u32(model+4);r->material_inputs[packet]={r->u32(data+4),0x110f0ff3u,values};r->error.clear();return 1;}catch(const std::exception& e){r->error=e.what();return 0;}
}
extern "C" WW_EXPORT int ww_native_j3d_capture_diff(WwJ3DRenderer* r,uint32_t packet,uint32_t material,uint32_t flags) {
    if(!r)return 0;
    try {
        need((flags&~0x110f0ff3u)==0,"Native J3D structural material diff is not bound");
        GcWiiJ3DDraw values{};r->material(values,material);values.material_inputs=0;
        // J3D's diffMatColor writes material registers, not ambient registers.
        // Ambient values remain the imported static recipe until a distinct
        // ambient-update boundary explicitly replaces them.
        if(flags&1u){values.material_inputs|=GC_WII_J3D_MATERIAL_COLORS;values.material_color_mask=12;}
        if((flags&2u) || (flags&0xf0u))values.material_inputs|=GC_WII_J3D_LIGHTING;
        else values.light_mask=0;
        if(flags&0x000f0000u)values.material_inputs|=GC_WII_J3D_TEXTURE_INDICES;
        if(flags&0x01000000u)values.material_inputs|=GC_WII_J3D_REGISTER_COLORS|GC_WII_J3D_CONSTANT_COLORS;
        if(flags&0x10000000u)values.material_inputs|=GC_WII_J3D_FOG;
        if(!(flags&0xf00u))values.texture_matrix_mask=0;
        const auto model=r->u32(packet+0x40),data=r->u32(model+4);
        r->material_inputs[packet]={r->u32(data+4),flags,values};r->error.clear();return 1;
    }catch(const std::exception& e){r->error=e.what();return 0;}
}
extern "C" WW_EXPORT void ww_native_j3d_forget_resource(WwJ3DRenderer* r,uint32_t binary) {
    if(!r)return;auto found=r->resources.find(binary);if(found!=r->resources.end()){r->backend->destroy_resource(found->second);r->resources.erase(found);}
    for(auto it=r->material_inputs.begin();it!=r->material_inputs.end();)if(it->second.binary==binary)it=r->material_inputs.erase(it);else ++it;
}
extern "C" WW_EXPORT const char* ww_native_j3d_error(const WwJ3DRenderer* r){return r?r->error.c_str():"Native J3D renderer is null";}
extern "C" WW_EXPORT const WwNativeJ3DProviderApi* ww_native_j3d_get_api(uint32_t abi) {
    static const WwNativeJ3DProviderApi api={WW_NATIVE_J3D_PROVIDER_ABI,sizeof(WwNativeJ3DProviderApi),ww_native_j3d_create,
        ww_native_j3d_destroy,ww_native_j3d_capture_diff,ww_native_j3d_draw_packet,ww_native_j3d_forget_resource,ww_native_j3d_error};
    return abi==WW_NATIVE_J3D_PROVIDER_ABI?&api:nullptr;
}
