// SPDX-License-Identifier: MIT
#include "j3d_packet.h"
#include <array>
#include <bit>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
namespace {
std::vector<uint8_t> ram(24u*1024u*1024u);
std::vector<GcWiiJ3DDraw> draws;
void need(bool b,const char* reason){if(!b)throw std::runtime_error(reason);}
void put32(uint32_t a,uint32_t v){a&=0x1fffffffu;for(unsigned i=0;i<4;++i)ram.at(a+i)=uint8_t(v>>(24-i*8));}
void put16(uint32_t a,uint16_t v){a&=0x1fffffffu;ram.at(a)=v>>8;ram.at(a+1)=uint8_t(v);}
void putf(uint32_t a,float f){put32(a,std::bit_cast<uint32_t>(f));}
const uint8_t* read(void*,uint32_t a,uint32_t n){a&=0x1fffffffu;return a<=ram.size() && n<=ram.size()-a?ram.data()+a:nullptr;}
uint64_t create(uint32_t){return 1;}
int destroy(uint64_t){return 1;}
int draw(const GcWiiJ3DDraw* job){draws.push_back(*job);return 1;}
void status(GcWiiJ3DStatus* output){*output={};}
void identity(uint32_t a){for(unsigned i=0;i<12;++i)putf(a+i*4,i==0 || i==5 || i==10?1.f:0.f);}
}
int main() {
    try {
        constexpr uint32_t packet=0x80010000,shape_packet=0x80010100,model=0x80010200,data=0x80010400,
            material=0x80010600,color=0x80010700,tev=0x80010800,texgen=0x80010900,pe=0x80010a00,
            shape=0x80010b00,matrices=0x80010c00,matrix=0x80010d00,table=0x80010e00,pose=0x80010f00,
            view=0x80011000,scales=0x80011100,shapes=0x80011200;
        put32(packet+0x28,shape_packet);put32(packet+0x2c,material);
        put32(shape_packet+0x20,0x80012000);put32(shape_packet+0x24,shape);put32(shape_packet+0x28,table);
        put32(shape_packet+0x34,view);put32(shape_packet+0x38,0x11020223);put32(shape_packet+0x3c,scales);put32(shape_packet+0x40,model);
        put32(model+4,data);put32(data+4,0x80013000);put16(data+0x7c,1);put32(data+0x80,shapes);put32(shapes,shape);
        put32(material+0x24,color);put32(material+0x2c,tev);put32(material+0x28,texgen);put32(material+0x34,pe);
        put32(color,0x8039e4fc);put32(tev,0x8039e300);put32(texgen,0x8039e49c);put32(pe,0x8039dea0);
        put32(color+4,0x11223344);put32(color+8,0x55667788);put32(color+0xc,0xaabbccdd);
        ram[(color+0x14)&0x1fffffff]=1;
        for(unsigned i=0;i<4;++i)put16(color+0x16+i*2,0x0001);
        for(unsigned i=0;i<8;++i)put16(tev+8+i*2,65535);
        for(unsigned i=0;i<4;++i)for(unsigned ch=0;ch<4;++ch){put16(tev+0x98+i*8+ch*2,uint16_t(20+i));ram[(tev+0xb8+i*4+ch)&0x1fffffff]=uint8_t(40+i);}
        put16(shape+0xa,1);put32(shape+0x38,matrices);put32(matrices,matrix);put32(matrix,0x8039dbc0);
        put32(table,pose);identity(pose);ram[scales&0x1fffffff]=1;
        constexpr uint32_t gx=0x803f1540;
        put32(gx+0x420,1);putf(gx+0x424,1);putf(gx+0x42c,1);putf(gx+0x434,-1);
        putf(gx+0x444,640);putf(gx+0x448,480);putf(gx+0x450,1);
        put32(gx+0xf8,(342u<<12)|342u);put32(gx+0xfc,(981u<<12)|821u);
        const GcWiiNativeJ3DApi gpu={GC_WII_NATIVE_J3D_ABI,create,destroy,draw,status};
        WwJ3DRenderer* renderer=ww_native_j3d_create({nullptr,read},&gpu);need(renderer,"Provider create");
        need(ww_native_j3d_capture_diff(renderer,shape_packet,material,0x11020223),ww_native_j3d_error(renderer));
        // A later model instance changes the shared object before this one
        // draws. Its already-captured typed values must remain unchanged.
        put32(color+4,0x99887766);put16(tev+0x98,999);
        need(ww_native_j3d_draw_packet(renderer,packet),ww_native_j3d_error(renderer));
        need(draws.size()==1,"Whole packet did not submit exactly one mesh");
        need(draws[0].material_color_mask==12,"Instance diff overwrote ambient rows");
        need(draws[0].material_colors[2][0]==0x11 && draws[0].register_colors[0][0]==20,"Shared-object reuse replaced the captured instance");
        need(draws[0].position_mask==1 && draws[0].positions[0][0]==1 && draws[0].positions[0][5]==1,"Instance pose was not bound");
        ww_native_j3d_forget_resource(renderer,0x80013000);
        need(!ww_native_j3d_draw_packet(renderer,packet),"Freed resource retained a typed snapshot");
        need(!ww_native_j3d_capture_diff(renderer,shape_packet,material,0x20000000),"Structural pixel diff silently accepted");
        ww_native_j3d_destroy(renderer);
        const auto* api=ww_native_j3d_get_api(WW_NATIVE_J3D_PROVIDER_ABI);
        need(api && api->size==sizeof(*api) && !ww_native_j3d_get_api(0),"Provider ABI validation");
        std::cout<<"Typed instance capture, partial colors, pose, invalidation and explicit gaps passed\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
