# SPDX-License-Identifier: MIT
"""GZLE01 presentation hooks; all drawing and clipping mechanisms are shared."""
from native_hook_codegen import wrap_bodies


def scope(function, argument=''):
    extra=', u32' if argument else ''
    return (f'    extern u32 {function}(DrNativeCpu*{extra});\n'
            '    extern void ww_wide_end(DrNativeCpu*,u32);\n'
            f'    const u32 ww_scope={function}(cpu{", "+argument if argument else ""});',
            'ww_wide_end(cpu,ww_scope);')


def after_dol(output, profile, options):
    hooks={
        # Preparation resets these bounds each frame; widen visibility along
        # with the camera's existing HIO-driven perspective projection.
        '0x8017BE20':('    extern void ww_wide_camera(DrNativeCpu*,u32);\n'
                      '    const u32 ww_camera=cpu->gpr[3];',
                      'if(!cpu->resume)ww_wide_camera(cpu,ww_camera);'),
        '0x80203464':('    extern void ww_wide_hud_clear(DrNativeCpu*);\n'
                      '    extern void ww_wide_hud_capture(DrNativeCpu*);\n'
                      '    ww_wide_hud_clear(cpu);',
                      'if(!cpu->resume)ww_wide_hud_capture(cpu);'),
        '0x80204C28':('    extern void ww_wide_hud_clear(DrNativeCpu*);\n'
                      '    ww_wide_hud_clear(cpu);',''),
    }
    for address in ('0x802D0078','0x802D3CEC','0x802D5C4C'):
        hooks[address]=scope('ww_wide_pane_begin')
    # Menus include proportional text and models outside the pane tree.
    for address in ('0x802D0F2C','0x801A5B9C','0x801D0524'):
        hooks[address]=scope('ww_wide_center_begin')
    hooks['0x802D1180']=scope('ww_wide_full_begin')
    # J3D title models are queued before the ordinary pane pass. Correct the
    # actual 2D model buffer draw, leaving world/sky draw buffers untouched.
    hooks['0x802ECCE4']=scope('ww_wide_model_begin')
    for address,kind in (('0x80048660',0),('0x8004EE88',1),
                         ('0x8004F0BC',2),('0x8004F214',2),
                         ('0x8004F3C0',3),('0x8004DC1C',4),('0x8004E698',5)):
        hooks[address]=scope('ww_wide_map_begin',str(kind)+'u')
    wrap_bodies(output,hooks)


def after_rel(output, original, profile):
    pass
