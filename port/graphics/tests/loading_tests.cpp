// Shaders, pipelines and textures of earlier sessions are ready before the game asks. The test runs itself again to be "the next session".
#include "graphics.h"
#include <windows.h>
#include <d3d12.h>
#include <d3dcompiler.h>
#include <dxgi1_6.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <stdexcept>
#include <string>
#include <vector>
namespace fs=std::filesystem;
static void ok(HRESULT h,const char* what){if(FAILED(h))throw std::runtime_error(std::string(what)+" HRESULT="+std::to_string(static_cast<unsigned long>(h)));}
static void require(bool value,const char* what){if(!value)throw std::runtime_error(what);}
static bool wait_for(const std::function<bool()>& done){for(int i=0;i<1000;++i){if(done())return true;Sleep(10);}return false;}
static size_t files(const fs::path& folder,const std::string& start,const std::string& end){
    size_t n=0;std::error_code e;
    for(const auto& f:fs::directory_iterator(folder,e)){const auto name=f.path().filename().string();if(name.rfind(start,0)==0&&name.size()>=end.size()&&name.compare(name.size()-end.size(),end.size(),end)==0)++n;}
    return n;}
static const char* VS="float4 main(float4 p:ATTR0):SV_Position{return p;}";
static const char* PS="float4 main():SV_Target{return float4(0.25,0.5,1,1);}";
struct Gpu{
    ID3D12Device* device=nullptr;ID3D12RootSignature* root=nullptr;ID3DBlob *vs=nullptr,*ps=nullptr;
    Gpu(){
        IDXGIFactory4* factory=nullptr;ok(CreateDXGIFactory1(IID_IDXGIFactory4,reinterpret_cast<void**>(&factory)),"factory");
        IDXGIAdapter* warp=nullptr;factory->EnumWarpAdapter(IID_IDXGIAdapter,reinterpret_cast<void**>(&warp));   // none under Wine: its default adapter
        ok(D3D12CreateDevice(warp,D3D_FEATURE_LEVEL_11_0,IID_ID3D12Device,reinterpret_cast<void**>(&device)),"device");
        D3D12_ROOT_SIGNATURE_DESC d{};d.Flags=D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT;ID3DBlob *blob=nullptr,*error=nullptr;
        ok(D3D12SerializeRootSignature(&d,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&error),"root signature");
        ok(device->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_ID3D12RootSignature,reinterpret_cast<void**>(&root)),"root signature object");
        ID3DBlob* messages=nullptr;
        ok(d2_cached_compile(VS,std::strlen(VS),"vs","vs_5_0",reinterpret_cast<void**>(&vs),reinterpret_cast<void**>(&messages)),"vertex shader");
        ok(d2_cached_compile(PS,std::strlen(PS),"ps","ps_5_0",reinterpret_cast<void**>(&ps),reinterpret_cast<void**>(&messages)),"pixel shader");
    }
    ID3D12PipelineState* pipeline(int number){   // each number is another write mask / cull mode
        D3D12_INPUT_ELEMENT_DESC layout{"ATTR",0,DXGI_FORMAT_R32G32B32A32_FLOAT,0,0,D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA,0};
        D3D12_GRAPHICS_PIPELINE_STATE_DESC d{};d.pRootSignature=root;d.VS={vs->GetBufferPointer(),vs->GetBufferSize()};d.PS={ps->GetBufferPointer(),ps->GetBufferSize()};
        d.InputLayout={&layout,1};d.RasterizerState.FillMode=D3D12_FILL_MODE_SOLID;d.RasterizerState.CullMode=number&1?D3D12_CULL_MODE_BACK:D3D12_CULL_MODE_NONE;
        d.BlendState.RenderTarget[0].RenderTargetWriteMask=static_cast<UINT8>(1+(number>>1));d.SampleMask=UINT_MAX;d.PrimitiveTopologyType=D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        d.NumRenderTargets=1;d.RTVFormats[0]=DXGI_FORMAT_R8G8B8A8_UNORM;d.SampleDesc.Count=1;
        ID3D12PipelineState* pso=nullptr;ok(d2_create_pso_cached(device,&d,reinterpret_cast<void**>(&pso)),"pipeline");require(pso!=nullptr,"pipeline returned");return pso;}
};
static int session(const std::string& name,const fs::path& self){
    const std::string command="\""+self.string()+"\" "+name;STARTUPINFOA s{};s.cb=sizeof s;PROCESS_INFORMATION p{};std::vector<char> line(command.begin(),command.end());line.push_back(0);
    require(CreateProcessA(nullptr,line.data(),nullptr,nullptr,TRUE,0,nullptr,nullptr,&s,&p),"start the next session");
    require(WaitForSingleObject(p.hProcess,60000)==WAIT_OBJECT_0,"next session timed out");DWORD code=1;GetExitCodeProcess(p.hProcess,&code);return static_cast<int>(code);}
static void textures(const fs::path& pack){
    std::vector<uint8_t> image(64*64*4);for(size_t i=0;i<image.size();++i)image[i]=static_cast<uint8_t>(i*7);
    _putenv_s("D2_TEXTURE_PACK_DIR",pack.string().c_str());_putenv_s("D2_TEXTURE_DUMP","1");
    d2_texture_dump(image.data(),static_cast<uint32_t>(image.size()),64,64,0xA5,2,image.data(),256);
    d2_texture_dump(image.data(),static_cast<uint32_t>(image.size()),64,64,0xA5,2,image.data(),256);
    require(wait_for([&]{return files(pack/"dump","",".png")==1;}),"texture saved in the background, once");
    std::vector<uint8_t> film(32*32*4);   // the same place with another picture each time
    for(int frame=0;frame<100;++frame){std::memset(film.data(),frame,film.size());d2_texture_dump(film.data(),static_cast<uint32_t>(film.size()),32,32,0xA5,2,film.data(),128);}
    Sleep(300);const size_t saved=files(pack/"dump","",".png");require(saved>1&&saved<20,"a film is not saved frame by frame");
    for(const auto& f:fs::directory_iterator(pack/"dump"))if(f.path().string().find("_64x64_")!=std::string::npos)fs::copy_file(f.path(),pack/f.path().filename());
    uint64_t key=0;uint32_t w=0,h=0;int pending=0,calls=0;uint8_t* px=nullptr;
    require(d2_texture_pack_enabled()!=0,"pack found");
    require(wait_for([&]{px=d2_texture_replacement_async(image.data(),static_cast<uint32_t>(image.size()),64,64,0xA5,&key,&w,&h,&pending);++calls;return px||!pending;}),"replacement arrives");
    require(px&&calls>1&&key&&w==64&&h==64&&!std::memcmp(px,image.data(),image.size()),"replacement read by another thread, same pixels");d2_texture_free(px);
    image[0]^=1;key=0;px=d2_texture_replacement_async(image.data(),static_cast<uint32_t>(image.size()),64,64,0xA5,&key,&w,&h,&pending);
    require(!px&&!pending,"unknown texture: nothing to wait for");
}
int main(int argc,char** argv){try{
    std::setvbuf(stdout,nullptr,_IONBF,0);
    const std::string mode=argc>1?argv[1]:"";constexpr int COUNT=12;
    if(mode.empty()){
        const fs::path root=fs::temp_directory_path()/("d2-loading-"+std::to_string(GetCurrentProcessId()));const fs::path cache=root/"cache",self=argv[0];
        fs::create_directories(root);_putenv_s("D2_SHADER_CACHE_DIR",cache.string().c_str());
        require(session("first",self)==0,"first session");
        require(files(cache,"lib-",".bin")==COUNT&&files(cache,"vs-",".bin")==1&&files(cache,"ps-",".bin")==1,"first session saved everything");
        require(session("next",self)==0,"next session");
        int n=0;for(const auto& f:fs::directory_iterator(cache))if(f.path().filename().string().rfind("lib-",0)==0&&n++<3)std::ofstream(f.path(),std::ios::binary|std::ios::trunc)<<"damaged";
        require(session("damaged",self)==0,"session with damaged files");
        textures(root/"pack");
        std::error_code e;fs::remove_all(root,e);std::puts("loading tests OK");return 0;
    }
    const fs::path cache=std::getenv("D2_SHADER_CACHE_DIR");
    _putenv_s("D2_RENDER_WIDTH","1280");require(d2_graphics_configure(1280,720)==0,"configure");
    Gpu gpu;
    if(mode=="first"){
        for(int i=0;i<COUNT;++i){auto* a=gpu.pipeline(i);auto* b=gpu.pipeline(i);require(a==b,"asked twice, created once");}
        require(wait_for([&]{return files(cache,"lib-",".bin")==COUNT&&files(cache,"ps-",".bin")==1&&files(cache,"vs-",".bin")==1;}),"files written in the background");
    }else{
        const int good=mode=="next"?COUNT:COUNT-3;
        gpu.pipeline(0);   // brings the root signature; it may be created here or by the thread
        require(wait_for([&]{return d2_pipelines_warmed()>=good-1;}),"pipelines created ahead");
        LARGE_INTEGER f,a,b;QueryPerformanceFrequency(&f);QueryPerformanceCounter(&a);
        for(int i=0;i<COUNT;++i)gpu.pipeline(i);
        QueryPerformanceCounter(&b);std::printf("%s session: %d ahead, %d asked in %.2f ms\n",mode.c_str(),d2_pipelines_warmed(),COUNT,1000.0*static_cast<double>(b.QuadPart-a.QuadPart)/static_cast<double>(f.QuadPart));
        if(mode=="damaged")require(wait_for([&]{for(const auto& p:fs::directory_iterator(cache))if(fs::file_size(p)<100)return false;return files(cache,"lib-",".bin")==COUNT;}),"damaged files replaced");
    }
    return 0;
}catch(const std::exception& e){std::fprintf(stderr,"loading tests FAILED: %s\n",e.what());return 1;}}
