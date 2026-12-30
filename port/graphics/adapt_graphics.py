"""Adapt the audited Windows SDK renderer in a build copy; preserve the SDK lock."""
from pathlib import Path
import hashlib
import re
import sys

EXPECTED = 'd0bfb342cbd6f7e6d15ab5f7a10c6729620908d83818f83ca2bd9c28792f6531'


def replace(text, old, new):
    if text.count(old) != 1: raise RuntimeError('Renderer anchor changed: ' + old[:70])
    return text.replace(old, new)


def generate(source, output):
    source = Path(source).resolve(); data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != EXPECTED: raise RuntimeError('Pinned renderer differs; SDK preserved')
    text = data.decode()
    # D2_PALETTE_INDEX_V1. The palette program turns the 8-bit index into an entry with floor((v - v/256) * 256): for
    # every index the exact result is a whole number, so a GPU whose texture conversion or arithmetic lands one bit
    # below it reads the previous entry (seen on a GTX 1660: contour lines and noise on every 256-colour picture; an
    # RTX 5070 rounds the other way). The index is snapped back to its integer plus a quarter, away from the edge.
    text = replace(text, '    unsigned count=0; const char* at=hlsl;\n    while((at=strstr(at,sample))!=NULL) { count++; at+=strlen(sample); }\n',
        '    const char* index="rsx_tex[0].Sample(rsx_samp[0], ";\n'
        '    const char* index_function=\n'
        '        "float4 d2_palette_index(float2 uv) {\\n"\n'
        '        "    return (floor(rsx_tex[0].Sample(rsx_samp[0], uv) * 255.0 + 0.5) + 0.25) / 255.0;\\n"\n'
        '        "}\\n";\n'
        '    unsigned count=0; const char* at=hlsl;\n    while((at=strstr(at,sample))!=NULL) { count++; at+=strlen(sample); }\n'
        '    unsigned indices=0; at=hlsl;\n    while((at=strstr(at,index))!=NULL) { indices++; at+=strlen(index); }\n')
    text = replace(text, 'if(count!=4 || !strstr(hlsl,anchor) || strlen(hlsl)+strlen(function)+1>cap) return -1;',
        'if(count!=4 || indices!=4 || !strstr(hlsl,anchor) ||\n       strlen(hlsl)+strlen(function)+strlen(index_function)+1>cap) return -1;')
    text = replace(text, '    hlsl_replace_all(hlsl,cap,sample,"d2_palette_lookup(");\n    char replacement[512];\n    snprintf(replacement,sizeof(replacement),"%s%s",function,anchor);',
        '    hlsl_replace_all(hlsl,cap,sample,"d2_palette_lookup(");\n    hlsl_replace_all(hlsl,cap,index,"d2_palette_index(");\n'
        '    char replacement[1024];\n    snprintf(replacement,sizeof(replacement),"%s%s%s",index_function,function,anchor);')
    text = replace(text, 'floor(uv * float2(w, h))', 'floor(uv * float2(w, h) + 0.001953125)')
    # Persistent shader/pipeline cache: the guest pixel/vertex shaders and PSOs are built on the render thread the first time a
    # scene needs them, which is what the user saw as 100-700 ms hitches. Later runs read them back from D2_SHADER_CACHE_DIR.
    text = replace(text, '    HRESULT hr = D3DCompile(hlsl, strlen(hlsl), "guest_fp", NULL, NULL,\n                            "main", "ps_5_0", 0, 0, &pb, &e);',
        '    HRESULT hr = d2_cached_compile(hlsl, strlen(hlsl), "guest_fp", "ps_5_0", (void**)&pb, (void**)&e);')
    text = replace(text, '    HRESULT hr = D3DCompile(hlsl, strlen(hlsl), "guest_vp2", NULL, NULL,\n                            "main", "vs_5_0", 0, 0, &vb, &e);',
        '    HRESULT hr = d2_cached_compile(hlsl, strlen(hlsl), "guest_vp2", "vs_5_0", (void**)&vb, (void**)&e);')
    text = replace(text, '    ID3D12PipelineState* pso = NULL;\n    hr = s_d3d.device->lpVtbl->CreateGraphicsPipelineState(\n        s_d3d.device, &pd, &IID_ID3D12PipelineState, (void**)&pso);\n    pb->lpVtbl->Release(pb);',
        '    ID3D12PipelineState* pso = NULL;\n    hr = d2_create_pso_cached(s_d3d.device, &pd, (void**)&pso);\n    pb->lpVtbl->Release(pb);')
    text = replace(text, '    s_d3d.width = width;\n    s_d3d.height = height;',
        '    if (d2_graphics_configure(width, height) != 0) return -1;\n'
        '    width = d2_graphics_render_width(); height = d2_graphics_render_height();\n'
        '    s_d3d.width = width;\n    s_d3d.height = height;')
    text = replace(text, 's_d3d.hwnd = create_window(width, height, title);',
        's_d3d.hwnd = create_window(d2_graphics_output_width(), d2_graphics_output_height(), title);')
    text = replace(text, '    sc_desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;',
        '    sc_desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;\n'
        '    sc_desc.Flags |= d2_display_swap_flags(factory);')
    text = replace(text, 's_d3d.hwnd = create_window(d2_graphics_output_width(), d2_graphics_output_height(), title);',
        's_d3d.hwnd = create_window(d2_graphics_output_width(), d2_graphics_output_height(), title);\n'
        '    d2_display_start(s_d3d.hwnd);')
    text = replace(text, '    sc_desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;',
        '    sc_desc.Format = d2_graphics_hdr_enabled() ? DXGI_FORMAT_R16G16B16A16_FLOAT : DXGI_FORMAT_R8G8B8A8_UNORM;')
    text = replace(text, '    if (FAILED(hr)) {\n        printf("[D3D12] ERROR: CreateSwapChainForHwnd failed',
        '    if (FAILED(hr) && d2_graphics_hdr_enabled()) {\n'
        '        printf("[D3D12] HDR swap chain failed (0x%08lX); retrying as SDR\\n", hr);\n'
        '        d2_graphics_hdr_disable();\n'
        '        sc_desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;\n'
        '        hr = factory->lpVtbl->CreateSwapChainForHwnd(\n'
        '            factory, (IUnknown*)s_d3d.cmd_queue, s_d3d.hwnd, &sc_desc, NULL, NULL, &swap_chain1);\n'
        '    }\n'
        '    if (FAILED(hr)) {\n        printf("[D3D12] ERROR: CreateSwapChainForHwnd failed')
    text = replace(text, '    sc_desc.Width = width;', '    sc_desc.Width = d2_graphics_output_width();')
    text = replace(text, '    sc_desc.Height = height;', '    sc_desc.Height = d2_graphics_output_height();')
    text = replace(text, '    /* Create RTV descriptor heap */',
        '    if (d2_graphics_start(s_d3d.device, s_d3d.cmd_queue, s_d3d.swap_chain) != 0) return -1;\n'
        '    /* Create RTV descriptor heap */')
    old = '''        hr = s_d3d.swap_chain->lpVtbl->GetBuffer(
            s_d3d.swap_chain, i, &IID_ID3D12Resource, (void**)&s_d3d.render_targets[i]);'''
    text = replace(text, old, '''        int graphics_scene = d2_graphics_scene(i, (void**)&s_d3d.render_targets[i]);
        if (graphics_scene < 0) return -1;
        hr = S_OK;
        if (!graphics_scene) hr = s_d3d.swap_chain->lpVtbl->GetBuffer(
            s_d3d.swap_chain, i, &IID_ID3D12Resource, (void**)&s_d3d.render_targets[i]);''')
    text = replace(text, 'depth_desc.Width              = 2048;',
        'depth_desc.Width              = width > 2048 ? width : 2048;')
    text = replace(text, 'depth_desc.Height             = 2048;',
        'depth_desc.Height             = height > 2048 ? height : 2048;')
    text = replace(text, 'depth_desc.Format             = DXGI_FORMAT_D24_UNORM_S8_UINT;',
        'depth_desc.Format             = d2_posthud_enabled()?DXGI_FORMAT_R24G8_TYPELESS:DXGI_FORMAT_D24_UNORM_S8_UINT;')
    # Classify original guest surfaces using guest dimensions, not host raster sizes.
    for old,new in [
        ('st->surface_clip_w == s_d3d.width && st->surface_clip_h == s_d3d.height',
         'st->surface_clip_w == d2_graphics_guest_width() && st->surface_clip_h == d2_graphics_guest_height()'),
        ('dr->tex[_u].w == s_d3d.width','dr->tex[_u].w == d2_graphics_guest_width()'),
        ('dr->tex[_u].h == s_d3d.height','dr->tex[_u].h == d2_graphics_guest_height()'),
        ('dr->vp_w < s_d3d.width','dr->vp_w < d2_graphics_guest_width()'),
        ('dr->vp_w == s_d3d.width','dr->vp_w == d2_graphics_guest_width()')]:
        if old not in text: raise RuntimeError('Guest surface classification changed')
        text = text.replace(old,new)
    text = replace(text, '''                    if (dr->vp_w >= 2 && dr->vp_h >= 2 &&
                        (float)(dr->vp_x + dr->vp_w) <= tw + 0.5f &&
                        (float)(dr->vp_y + dr->vp_h) <= th + 0.5f) {
                        dvp.TopLeftX = (float)dr->vp_x;
                        dvp.TopLeftY = (float)dr->vp_y;
                        dvp.Width    = (float)dr->vp_w;
                        dvp.Height   = (float)dr->vp_h;
                    }''', '''                    float gw = cur_rt >= 0 ? tw : (float)d2_graphics_guest_width();
                    float gh = cur_rt >= 0 ? th : (float)d2_graphics_guest_height();
                    if (dr->vp_w >= 2 && dr->vp_h >= 2 &&
                        (float)(dr->vp_x + dr->vp_w) <= gw + 0.5f &&
                        (float)(dr->vp_y + dr->vp_h) <= gh + 0.5f) {
                        dvp.TopLeftX = (float)dr->vp_x * tw / gw;
                        dvp.TopLeftY = (float)dr->vp_y * th / gh;
                        dvp.Width    = (float)dr->vp_w * tw / gw;
                        dvp.Height   = (float)dr->vp_h * th / gh;
                    }''')
    text = replace(text, '        s_d3d.swap_chain->lpVtbl->Present(s_d3d.swap_chain, (UINT)d2_interval, 0);',
        '        if (d2_graphics_present(fi, d2_post_snapshotted?d2_posthud_scene(fi):s_d3d.render_targets[fi]) != 0 ||\n'
        '            (d2_post_snapshotted && d2_posthud_present(fi,d2_hud_start,s_dbg_last_draws)!=0)) {\n'
        '            s_d3d.window_closed = 1; return;\n        }\n'
        '        if(d2_capture_requested)d2_capture_output(fi,s_dbg_last_draws,d2_capture_index,d2_post_snapshotted,d2_post_reason);\n'
        '        if(d2_posthud_enabled()){static const char* previous=NULL;\n'
        '            const char* reason=d2_post_snapshotted?"separate":d2_post_reason;\n'
        '            if(!previous || strcmp(previous,reason)!=0){previous=reason;\n'
        '                fprintf(stderr,"[D2POSTHUD] presentation=%s reason=%s\\n",d2_post_snapshotted?"HUD-after-upscale":"fallback",reason);}}\n'
        '        if(d2_display_present(s_d3d.swap_chain,(UINT)d2_interval)!=0){s_d3d.window_closed=1;return;}')
    text = replace(text, '    /* Release D3D12 resources */',
        '    d2_posthud_shutdown();\n    d2_hud_shutdown();\n    d2_draw_release();\n    d2_draw_capture_close();\n    d2_capture_shutdown();\n    d2_graphics_shutdown();\n    /* Release D3D12 resources */')
    text = replace(text, '    u32 d2_diag_valid;',
        '    ID3D12PipelineState* d2_hud_pso;\n    u32 d2_capture_vs_hash;\n    u32 d2_diag_valid;')
    text = replace(text, '        r->d2_diag_valid = enabled ? 1u : 0u;',
        '        r->d2_capture_vs_hash = (enabled || d2_posthud_enabled() || d2_camera_wanted()) && vs_idx >= 0 && vs_idx < s_d3d.vp_vs_n\n'
        '            ? s_d3d.vp_vs[vs_idx].hash : 0;\n'
        '        r->d2_diag_valid = enabled ? 1u : 0u;')
    text = replace(text, '    s_d3d.draw_count = 0;\n    s_d3d.vp_parity ^= 1;',
        '    d2_camera_observe(s_d3d.draw_count);\n    s_d3d.draw_count = 0;\n    s_d3d.vp_parity ^= 1;')
    # Existing readbacks execute only upon request and restore each resource state.
    # Convert capture-only paths to UTF-8-aware Win32 IO; preserve ordinary SDK IO.
    start = text.index('static void cap_write_bmp(')
    end = text.index('/* Decompile the captured RSX vertex program', start)
    capture = text[start:end].replace('fopen(', 'd2_capture_fopen(')
    capture = replace(capture, 'const char* base = getenv("RSX_CAP_DIR");',
        'const char* base = d2_capture_directory();')
    capture = capture.replace('CreateDirectoryA(base, NULL);', 'd2_capture_mkdir(base);')
    capture = capture.replace('CreateDirectoryA(dir, NULL);', 'd2_capture_mkdir(dir);')
    capture = replace(capture, '                if(r->is_vp) {',
        '                if(r->is_vp) {\n'
        '                    fprintf(mf,"      SHADER vs-record-hash=%08X fp-address=%08X\\n",\n'
        '                        r->d2_capture_vs_hash,r->fp_addr);')
    capture = capture.replace('+ d) * VP_CB_STRIDE', '+ r->cb_slot) * VP_CB_STRIDE')
    text = text[:start] + capture + text[end:]
    text = replace(text, 'static void render_frame(void)\n{',
        '#include "hud_adapter.inc"\n#include "camera_adapter.inc"\n#include "outline_adapter.inc"\n#include "temporal_adapter.inc"\n\nstatic void render_frame(void)\n{')
    text = replace(text, '                s_d3d.cmd_list->lpVtbl->SetPipelineState(s_d3d.cmd_list,\n                                                         dpso ? dpso : vpso);',
        '                s_d3d.cmd_list->lpVtbl->SetPipelineState(s_d3d.cmd_list,\n                                                         dpso ? dpso : vpso);\n                d2_alpha_record_pso(d,dpso);')
    text = replace(text, '    off = _off0; mapped = _map0;\n    t->up->lpVtbl->Unmap(t->up, 0, NULL);',
        '    if (!cube) d2_texture_dump(vm_base + off, tl.face_bytes, w, h, fmt & 0xFFu, (int)tl.fmt, mapped, pitch);\n'
        '    off = _off0; mapped = _map0;\n    t->up->lpVtbl->Unmap(t->up, 0, NULL);')
    # Texture slots, vertex shaders and pipelines as in SDK v0.20. The pinned renderer gave a new texture the first slot the frame
    # had not used yet, throwing away one the next frame needed again: it was created and decoded once more in the middle of play.
    text = replace(text, '#define VP_TEX_SLOTS 96', '#define VP_TEX_SLOTS 256')
    text = replace(text, '#define VP_VS_CACHE 128', '#define VP_VS_CACHE 512')
    text = replace(text, '#define VP_FP_CACHE 256', '#define VP_FP_CACHE 2048')
    text = replace(text, '            if (c->used) return i;                /* already bound this frame */',
        '            c->d2_last = s_d3d.frame_count;\n'
        '            if (c->used) return i;                /* already bound this frame */')
    text = replace(text, '        if (!c->used && freeslot < 0) freeslot = i;\n',
        '        if (!c->used && (freeslot < 0 || (s_d3d.vp_tex[freeslot].res &&   /* an empty slot, else the least recently used */\n'
        '                         (!c->res || c->d2_last < s_d3d.vp_tex[freeslot].d2_last)))) freeslot = i;\n')
    text = replace(text, '    t->cube = cube; t->used = 1;\n', '    t->cube = cube; t->used = 1; t->d2_last = s_d3d.frame_count;\n')
    # Slot 31 onwards wrote its view over the textures of the frame's first draws (descriptors 32...): a range of its own.
    text = replace(text, '#define DRAW_SRV_BASE 32\n', '#define VP_SRV_BASE 32\n#define DRAW_SRV_BASE (VP_SRV_BASE + 256)   /* VP_TEX_SLOTS */\n')
    text = replace(text, '    sh.ptr += (u64)(1 + slot) * s_d3d.srv_inc;', '    sh.ptr += (u64)(VP_SRV_BASE + slot) * s_d3d.srv_inc;')
    text = replace(text, 'static int vp_upload_tex_slot(u32 off, u32 w, u32 h, u32 fmt, int cube, u32 mips, u32 src_pitch)\n{',
        'static int vp_upload_tex_slot_orig(u32 off, u32 w, u32 h, u32 fmt, int cube, u32 mips, u32 src_pitch)\n{')
    text = replace(text, '    int used;           /* referenced this frame */\n} VPTexSlot;',
        '    int used;           /* referenced this frame */\n'
        '    ID3D12Resource *d2_rep, *d2_rep_up, *d2_orig; /* texture pack replacement (see texture_replace_adapter.inc) */\n'
        '    u32 d2_key, d2_w, d2_h, d2_fmt, d2_csum, d2_buttons; int d2_valid, d2_swapped, d2_rgba, d2_pending;\n'
        '    u64 d2_last, d2_hash; /* frame that last used the slot; texture pack key */\n'
        '} VPTexSlot;')
    text = replace(text, '/* ---------------------------------------------------------------------------\n * Render-to-texture: offscreen RT pool.',
        '#include "texture_replace_adapter.inc"\n/* ---------------------------------------------------------------------------\n * Render-to-texture: offscreen RT pool.')
    text = replace(text, '                        DXGI_FORMAT sf =\n                            (_bf == 0x85',
        '                        DXGI_FORMAT sf = s_d3d.vp_tex[ts].d2_swapped ? DXGI_FORMAT_R8G8B8A8_UNORM :\n                            (_bf == 0x85')
    text = replace(text, '                s_d3d.cmd_list->lpVtbl->DrawInstanced(s_d3d.cmd_list,\n                    dr->vertex_count, 1, dr->vb_byte_offset / 256, 0);\n                /* VP_SUBMIT',
        '                if (d2_graphics_outline_level() > 0 && dpso && d2_outline_is_character(dr, d)) {\n'
        '                    ID3D12PipelineState* opso = d2_outline_pso(dr);\n'
        '                    if (opso) {\n'
        '                        static const int ooff[8][2] = {{-1,0},{1,0},{0,-1},{0,1},{-1,-1},{1,-1},{-1,1},{1,1}};\n'
        '                        int opx = d2_graphics_outline_level() * (dvp_h >= 1000.0f ? (int)(dvp_h / 720.0f + 0.5f) : 1);\n'
        '                        if (opx < 1) opx = 1;\n'
        '                        s_d3d.cmd_list->lpVtbl->SetPipelineState(s_d3d.cmd_list, opso);\n'
        '                        for (int _o = 0; _o < 8; _o++) {\n'
        '                            D3D12_VIEWPORT ovp = {dvp_x + (float)(ooff[_o][0] * opx), dvp_y + (float)(ooff[_o][1] * opx), dvp_w, dvp_h, 0.0f, 1.0f};\n'
        '                            s_d3d.cmd_list->lpVtbl->RSSetViewports(s_d3d.cmd_list, 1, &ovp);\n'
        '                            s_d3d.cmd_list->lpVtbl->DrawInstanced(s_d3d.cmd_list, dr->vertex_count, 1, dr->vb_byte_offset / 256, 0);\n'
        '                        }\n'
        '                        D3D12_VIEWPORT rvp = {dvp_x, dvp_y, dvp_w, dvp_h, 0.0f, 1.0f};\n'
        '                        s_d3d.cmd_list->lpVtbl->RSSetViewports(s_d3d.cmd_list, 1, &rvp);\n'
        '                        s_d3d.cmd_list->lpVtbl->SetPipelineState(s_d3d.cmd_list, dpso);\n'
        '                    }\n'
        '                }\n'
        '                s_d3d.cmd_list->lpVtbl->DrawInstanced(s_d3d.cmd_list,\n                    dr->vertex_count, 1, dr->vb_byte_offset / 256, 0);\n                /* VP_SUBMIT')
    text = replace(text, '    wait_for_gpu();\n\n    /* Compile the real vertex program once',
        '    wait_for_gpu();\n    d2_posthud_frame(fi);\n\n    /* Compile the real vertex program once')
    text = replace(text, '    /* Transition render target to RENDER_TARGET state */',
        '    u32 d2_capture_index=0,d2_hud_start=s_d3d.draw_count;\n'
        '    int d2_hud_snapshotted=0;\n'
        '    int d2_post_ready=0,d2_post_snapshotted=0;\n'
        '    const char* d2_post_reason=d2_posthud_enabled()?"not-evaluated":"option-disabled";\n'
        '    int d2_capture_requested=s_present_this_frame && s_d3d.draw_count>0 &&\n'
        '        d2_temporal_request(&d2_capture_index,s_d3d.hwnd);\n'
        '    if(d2_capture_requested || (d2_posthud_enabled() && s_present_this_frame)) {\n'
        '        for(u32 d=0;d<s_d3d.draw_count && d<MAX_DRAWS;d++) s_d3d.draws[d].d2_hud_pso=NULL;\n'
        '        d2_hud_start=d2_hud_find_boundary(s_d3d.draw_count);\n'
        '        if(d2_capture_requested && d2_hud_start<s_d3d.draw_count &&\n'
        '           d2_hud_prepare(s_d3d.device,s_d3d.cmd_queue,s_d3d.render_targets[fi],s_d3d.depth_buffer)!=0)\n'
        '            {d2_hud_start=s_d3d.draw_count;d2_hud_boundary_reason="capture-prepare-failed";}\n'
        '        if(d2_posthud_enabled() && d2_posthud_supported(d2_hud_start,s_d3d.draw_count,&d2_post_reason)){\n'
        '            if(d2_posthud_prepare(s_d3d.device,s_d3d.cmd_queue,s_d3d.render_targets[fi],s_d3d.depth_buffer,d2_graphics_output(fi))==0){\n'
        '                d2_post_ready=1;d2_post_reason="snapshot-not-reached";\n'
        '            }else d2_post_reason="resource-prepare-failed";\n'
        '        }\n'
        '    }\n    d2_scenery_prepare();\n    d2_depth_timeline_prepare();\n\n    /* Transition render target to RENDER_TARGET state */')
    text = replace(text, '''            for (u32 d = 0; d < s_d3d.draw_count && d < MAX_DRAWS; d++) {
                const D3D12DrawRecord* dr = &s_d3d.draws[d];
                if (!dr->is_vp) continue;''', '''            for (u32 d = 0; d < s_d3d.draw_count && d < MAX_DRAWS; d++) {
                const D3D12DrawRecord* dr = &s_d3d.draws[d];
                d2_depth_timeline_before_draw(d);
                if(d2_capture_requested && d==d2_hud_start)
                    d2_hud_snapshotted=d2_hud_snapshot(s_d3d.cmd_list,s_d3d.render_targets[fi],s_d3d.depth_buffer)==0;
                if(d2_post_ready && d==d2_hud_start){
                    d2_post_snapshotted=d2_posthud_snapshot(fi,s_d3d.cmd_list,s_d3d.render_targets[fi],s_d3d.depth_buffer)==0;
                    d2_post_reason=d2_post_snapshotted?"separate":"snapshot-failed";
                }
                if (!dr->is_vp) continue;''')
    text = replace(text, '''                s_d3d.cmd_list->lpVtbl->DrawInstanced(s_d3d.cmd_list,
                    dr->vertex_count, 1, dr->vb_byte_offset / 256, 0);''',
        '''                if(d2_capture_requested && d>=d2_hud_start) {
                    s_d3d.draws[d].d2_hud_pso=dpso?dpso:vpso;
                    s_d3d.draws[d].d2_hud_pso->lpVtbl->AddRef(s_d3d.draws[d].d2_hud_pso);
                }
                if(d2_post_ready && d>=d2_hud_start)d2_posthud_keep(fi,d-d2_hud_start,dpso?dpso:vpso);
                s_d3d.cmd_list->lpVtbl->DrawInstanced(s_d3d.cmd_list,
                    dr->vertex_count, 1, dr->vb_byte_offset / 256, 0);
                d2_depth_timeline_after_draw(d);''')
    text = replace(text, '    /* Close and execute */',
        '    d2_depth_timeline_end_commands();\n    /* Close and execute */')
    text = replace(text, '''        u32 index;
        if(s_present_this_frame && s_dbg_last_draws>0 && d2_capture_f8_next(&index))
            rsx_capture_frame(fi,s_dbg_last_draws,index);''',
        '''        if(s_present_this_frame) {
            d2_temporal_observe(s_dbg_last_draws,d2_hud_start);
            d2_temporal_reference(fi);
        }
        if(d2_capture_requested) {
            rsx_capture_frame(fi,s_dbg_last_draws,d2_capture_index);
            d2_temporal_dump(d2_capture_index);
            d2_hud_dump(fi,s_dbg_last_draws,d2_hud_start,d2_capture_index,d2_hud_snapshotted);
        }''')
    text = replace(text, '    s_d3d.device->lpVtbl->CreateShaderResourceView(s_d3d.device, res, &sv, h);',
        '    s_d3d.device->lpVtbl->CreateShaderResourceView(s_d3d.device, res, &sv, h);\n    d2_draw_srv(heap_slot,res,&sv);')
    text = replace(text, '    pb->lpVtbl->Release(pb);\n    if (FAILED(hr)) {',
        '    if(SUCCEEDED(hr) && pso)d2_draw_pipeline(pso,&pd,hlsl);\n    pb->lpVtbl->Release(pb);\n    if (FAILED(hr)) {')
    text = replace(text, '    int slot;\n    if (s_d3d.vp_vs_n < VP_VS_CACHE)',
        '    d2_draw_vertex_source(vb->lpVtbl->GetBufferPointer(vb),vb->lpVtbl->GetBufferSize(vb),hlsl);\n    int slot;\n    if (s_d3d.vp_vs_n < VP_VS_CACHE)')
    text = text.replace('    d2_posthud_frame(fi);', '    d2_posthud_frame(fi);\n    d2_draw_frame_begin();\n    d2_draw_release();')
    text = text.replace('#include "temporal_adapter.inc"', '#include "temporal_adapter.inc"\n#include "draw_capture_adapter.inc"')
    text = text.replace('                d2_alpha_record_pso(d,dpso);',
        '                d2_alpha_record_pso(d,dpso);\n                if(d2_capture_requested)d2_draw_keep(d,dpso);')
    text = text.replace('            rsx_capture_frame(fi,s_dbg_last_draws,d2_capture_index);',
        '            if(d2_draw_capture_enabled()){d2_draw_dump(d2_capture_index,s_dbg_last_draws);}else{\n            rsx_capture_frame(fi,s_dbg_last_draws,d2_capture_index);')
    text = text.replace('            d2_hud_dump(fi,s_dbg_last_draws,d2_hud_start,d2_capture_index,d2_hud_snapshotted);',
        '            d2_hud_dump(fi,s_dbg_last_draws,d2_hud_start,d2_capture_index,d2_hud_snapshotted);}')
    text = text.replace('d2_capture_requested && d2_hud_start<', 'd2_capture_requested && !d2_draw_capture_enabled() && d2_hud_start<')
    # Export only the final, successfully compiled HLSL, on cache misses.
    # Prefix capture.h already declares this opt-in observer for the C backend.
    text = replace(text, '    int slot;\n    if (s_d3d.vp_vs_n < VP_VS_CACHE)',
        '    if(d2_capture_shader_enabled()) d2_capture_shader_program("vp",hlsl,strlen(hlsl),vuc,16u*rsx_vp_program_size_instrs(vuc,vlen),vstart/16u,0,0);\n    int slot;\n    if (s_d3d.vp_vs_n < VP_VS_CACHE)')
    text = replace(text, '    if (e) e->lpVtbl->Release(e);\n\n    D3D12_INPUT_ELEMENT_DESC il[16];',
        '    if (e) e->lpVtbl->Release(e);\n    if(d2_capture_shader_enabled()) d2_capture_shader_program("fp",hlsl,strlen(hlsl),vm_base+off,rsx_fp_program_size(vm_base+off,4096),0,RSX_FP_CTRL_AUTO,cube_mask);\n\n    D3D12_INPUT_ELEMENT_DESC il[16];')
    text = '#include "rsx_vp_decompiler.h"\n' + text
    def includes(match):
        path = source.parent / match[1]
        return '#include "'+path.resolve().as_posix()+'"' if path.is_file() else match[0]
    text = re.sub(r'#\s*include\s*"([^"\n]+)"', includes, text)
    output = Path(output); output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('#include "draw_capture.h"\n#include "graphics.h"\n#include "capture.h"\n#include "hud_capture.h"\n#include "hud_present.h"\n'+text, encoding='utf-8', newline='\n')


if __name__ == '__main__': generate(sys.argv[1], sys.argv[2])
