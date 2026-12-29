// Experimental Vulkan renderer and bounded synthetic RSX shader execution.
// Game/RSX command replay is not connected.
#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#endif
#ifdef __ANDROID__
#define VK_USE_PLATFORM_ANDROID_KHR 1
#include <android/native_window.h>
#endif
#include "rsx_contract.h"
#include "triangle_spv.h"
#include "vulkan_renderer.h"
#include <algorithm>
#include <chrono>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <iterator>
#include <fstream>
#include <iostream>
#include <map>
#include <unordered_map>
#include <optional>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>
#include <vulkan/vulkan.h>
#ifdef __ANDROID__
std::atomic<void *(*)()> d2_vulkan_library_opener{nullptr};   // set by d2_core_set_vulkan_loader (rsx_vulkan_android.cpp)
#endif
namespace d2::vulkan {
void check(VkResult r, const char *call) {
  if (r != VK_SUCCESS)
    throw std::runtime_error(std::string(call) +
                             ": VkResult=" + std::to_string(r));
}
#define OK(x) check((x), #x)
#define INSTANCE_FUNCTIONS(X)                                                  \
  X(vkDestroyInstance)                                                         \
  X(vkEnumeratePhysicalDevices)                                                \
  X(vkGetPhysicalDeviceFeatures)                                               \
  X(vkGetPhysicalDeviceProperties)                                             \
  X(vkGetPhysicalDeviceFormatProperties)                                       \
      X(vkGetPhysicalDeviceQueueFamilyProperties)                              \
          X(vkGetPhysicalDeviceMemoryProperties)                               \
              X(vkEnumerateDeviceExtensionProperties) X(vkCreateDevice)        \
                  X(vkGetDeviceProcAddr)
#define DEVICE_FUNCTIONS(X)                                                     \
  X(vkDestroyDevice)                                                            \
  X(vkCreatePipelineCache) X(vkDestroyPipelineCache) X(vkGetPipelineCacheData)  \
  X(vkGetDeviceQueue)                                                           \
  X(vkDeviceWaitIdle)                                                           \
  X(vkCreateCommandPool)                                                        \
  X(vkDestroyCommandPool)                                                       \
  X(vkAllocateCommandBuffers) X(vkResetCommandBuffer) X(                        \
      vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkCreateFence)              \
      X(vkDestroyFence) X(vkWaitForFences) X(vkResetFences) X(                  \
          vkQueueSubmit) X(vkCreateSemaphore) X(vkDestroySemaphore)             \
          X(vkCreateImage) X(vkDestroyImage) X(vkGetImageMemoryRequirements) X( \
              vkAllocateMemory) X(vkFreeMemory) X(vkBindImageMemory)            \
              X(vkCreateImageView) X(vkDestroyImageView) X(                     \
                  vkCreateRenderPass) X(vkDestroyRenderPass)                    \
                  X(vkCreateFramebuffer) X(vkDestroyFramebuffer) X(             \
                      vkCreateShaderModule) X(vkDestroyShaderModule)            \
                      X(vkCreatePipelineLayout) X(vkDestroyPipelineLayout) X(   \
                          vkCreateGraphicsPipelines) X(vkDestroyPipeline)       \
                          X(vkCmdBeginRenderPass) X(vkCmdEndRenderPass) X(      \
                              vkCmdBindPipeline) X(vkCmdSetViewport)            \
                              X(vkCmdSetScissor) X(vkCmdDraw) X(                \
                                  vkCreateBuffer) X(vkDestroyBuffer)            \
                                  X(vkGetBufferMemoryRequirements) X(           \
                                      vkBindBufferMemory)                       \
                                      X(vkCmdCopyImageToBuffer) X(              \
                                          vkCmdPipelineBarrier) X(vkMapMemory)  \
                                          X(vkUnmapMemory) X(                   \
                                              vkInvalidateMappedMemoryRanges)   \
                                              X(vkFlushMappedMemoryRanges)      \
                                                  X(vkCmdBindVertexBuffers)     \
                                                      X(vkCmdBindIndexBuffer)   \
                                                          X(vkCmdDrawIndexed) X(vkCmdBlitImage) X(vkCmdClearColorImage)
#define TEXTURE_FUNCTIONS(X)                                                   \
  X(vkCreateDescriptorSetLayout)                                               \
  X(vkDestroyDescriptorSetLayout)                                              \
  X(vkCreateDescriptorPool) X(vkDestroyDescriptorPool)                         \
      X(vkAllocateDescriptorSets) X(vkUpdateDescriptorSets) X(vkCreateSampler) \
          X(vkDestroySampler) X(vkCmdCopyBufferToImage)                        \
              X(vkCmdBindDescriptorSets) X(vkCmdPushConstants) X(vkResetDescriptorPool)
#define SURFACE_FUNCTIONS(X)                                                   \
  X(vkGetPhysicalDeviceSurfaceSupportKHR)                                      \
  X(vkGetPhysicalDeviceSurfaceCapabilitiesKHR)                                 \
  X(vkGetPhysicalDeviceSurfaceFormatsKHR)                                      \
  X(vkGetPhysicalDeviceSurfacePresentModesKHR) X(vkDestroySurfaceKHR)
#define SWAP_FUNCTIONS(X)                                                      \
  X(vkCreateSwapchainKHR)                                                      \
  X(vkDestroySwapchainKHR)                                                     \
  X(vkGetSwapchainImagesKHR) X(vkAcquireNextImageKHR) X(vkQueuePresentKHR)
// Frames the CPU may prepare while the GPU still draws an earlier one. With a single one the renderer waited for the GPU
// before every frame, so on phones the two times added up instead of overlapping.
#if defined(__ANDROID__) || defined(D2_VULKAN_HEADLESS_TEST)
#define D2_TWO_FRAMES 1
#endif
class Renderer::Impl {
#ifdef _WIN32
  HMODULE library = nullptr;
#else
  void *library = nullptr;
#endif
  PFN_vkGetInstanceProcAddr gipa = nullptr;
  PFN_vkCreateInstance vkCreateInstance = nullptr;
#define DECLARE(name) PFN_##name name = nullptr;
  INSTANCE_FUNCTIONS(DECLARE)
  DEVICE_FUNCTIONS(DECLARE)
  TEXTURE_FUNCTIONS(DECLARE)
  SURFACE_FUNCTIONS(DECLARE)
  SWAP_FUNCTIONS(DECLARE)
  DECLARE(vkCreateDebugUtilsMessengerEXT)
  DECLARE(vkDestroyDebugUtilsMessengerEXT)
#ifdef _WIN32
  DECLARE(vkCreateWin32SurfaceKHR)
#endif
#ifdef __ANDROID__
  DECLARE(vkCreateAndroidSurfaceKHR)
  DECLARE(vkCreateQueryPool)
  DECLARE(vkDestroyQueryPool)
  DECLARE(vkCmdResetQueryPool)
  DECLARE(vkCmdWriteTimestamp)
  DECLARE(vkGetQueryPoolResults)
#endif
#undef DECLARE
  VkInstance instance = VK_NULL_HANDLE;
  VkPhysicalDevice physical = VK_NULL_HANDLE;
  VkDevice device = VK_NULL_HANDLE;
  VkPipelineCache pipeline_cache = VK_NULL_HANDLE; // Android: persisted so pipelines are not recompiled on every run
  VkSurfaceKHR surface = VK_NULL_HANDLE;
  VkDebugUtilsMessengerEXT debug = VK_NULL_HANDLE;
  VkQueue queue = VK_NULL_HANDLE;
  uint32_t family = 0;
  VkPhysicalDeviceMemoryProperties memory{};
  VkCommandPool pool = VK_NULL_HANDLE;
  VkCommandBuffer cmd = VK_NULL_HANDLE;
  VkFence fence = VK_NULL_HANDLE;
  VkSemaphore acquire = VK_NULL_HANDLE;
  std::vector<VkSemaphore> finished;
  VkSwapchainKHR swapchain = VK_NULL_HANDLE;
  VkExtent2D extent{}; // size of the render target (the scene); equals swap_extent unless render-scaled
  VkExtent2D swap_extent{};
  float render_scale = 1.f;
  bool pixel_perfect = false;
  uint32_t picture_fit = 0; // 0 = fit 16:9, 1 = stretch, 2 = fill (crop)
  bool scaled = false; // scene is rendered at extent and blitted to the (differently sized) swapchain
  // Screenshot support (see Renderer::requestScreenshot).
  std::atomic<bool> shot_requested{false};
  bool shot_recorded = false, shot_ready = false, shot_bgra = false, swap_can_copy = false, shot_coherent = true;
  VkBuffer shot_buf = VK_NULL_HANDLE;
  VkDeviceMemory shot_mem = VK_NULL_HANDLE;
  uint8_t *shot_map = nullptr;
  VkDeviceSize shot_size = 0;
  uint32_t shot_w = 0, shot_h = 0;
  std::vector<uint8_t> shot_pixels;
  VkFormat format = VK_FORMAT_R8G8B8A8_UNORM;
  std::vector<VkImage> images;
  std::vector<VkImageView> views;
  std::vector<VkFramebuffer> framebuffers;
  VkImage owned_image = VK_NULL_HANDLE;
  VkDeviceMemory image_memory = VK_NULL_HANDLE;
  // Offscreen MRT attachments 1..3. Attachment 0 remains owned_image.
  struct ColorTarget {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
  };
  std::vector<ColorTarget> extra_colors;
  std::vector<ColorTarget> scenes; // per swapchain image, only when scaled
  // Optional post-processing pass (scene image -> swapchain): sharpen, scanlines, CRT mask, vignette, colour.
  // The shaders are compiled by the caller; when absent the scene is just blitted.
  std::vector<uint32_t> post_vs, post_fs, easu_fs;
  // FSR upscale: scene -> easu_target (output size) -> post pass. Only exists when the scene is smaller than the output.
  ColorTarget easu_target;
  VkRenderPass easu_pass = VK_NULL_HANDLE;
  VkFramebuffer easu_fb = VK_NULL_HANDLE;
  VkPipeline easu_pipeline = VK_NULL_HANDLE;
  VkDescriptorSet easu_set = VK_NULL_HANDLE; // the post pass reading easu_target
  VkExtent2D easu_extent{};
  std::array<float, 8> post_params{};
  bool post_active = false;
  VkRenderPass post_pass = VK_NULL_HANDLE;
  VkPipeline post_pipeline = VK_NULL_HANDLE;
  VkDescriptorPool post_pool = VK_NULL_HANDLE;
  VkSampler post_sampler = VK_NULL_HANDLE;
  VkBuffer post_ubo = VK_NULL_HANDLE;
  VkDeviceMemory post_ubo_memory = VK_NULL_HANDLE;
  float *post_ubo_mapped = nullptr;
  std::vector<VkDescriptorSet> post_sets;
  std::vector<VkFramebuffer> post_fbs;
  std::vector<VkImageView> post_views;
  bool havePost() const { return !post_vs.empty() && !post_fs.empty(); }
  uint32_t color_count = 1;
  bool independent_blend = false, depth_clamp_supported = false,
       bc_supported = false;
  RasterState raster_state{};
  std::array<VkSampler, 16> unit_samplers{};
  VkRenderPass pass = VK_NULL_HANDLE, load_pass = VK_NULL_HANDLE;
  bool offscreen_frame_ready = false;
  VkPipelineLayout layout = VK_NULL_HANDLE;
  std::array<VkPipeline, 6> pipelines{};
  struct DepthTarget {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
  };
  std::vector<DepthTarget> depths;
  VkFormat depth_format = VK_FORMAT_UNDEFINED;
  bool depth_has_stencil = false;
  VkShaderModule vert = VK_NULL_HANDLE, frag = VK_NULL_HANDLE;
  VkBuffer readback = VK_NULL_HANDLE;
  VkDeviceMemory readback_memory = VK_NULL_HANDLE;
  VkBuffer geometry = VK_NULL_HANDLE;          // == geo_buf while a frame has geometry, null for clear-only frames
  VkDeviceMemory geometry_memory = VK_NULL_HANDLE;
  // Persistent upload buffer (re-created only when a frame needs more room) so no per-frame alloc/map/free.
  VkBuffer geo_buf = VK_NULL_HANDLE;
  VkDeviceMemory geo_mem = VK_NULL_HANDLE;
  void *geo_map = nullptr;
  VkDeviceSize geo_cap = 0;
  bool geo_coherent = false;
  VkDeviceSize index_offset = 0;
  uint32_t vertex_count = 0, index_count = 0;
  DrawParameters parameters{};
  VkDescriptorSetLayout texture_layout = VK_NULL_HANDLE;
  VkDescriptorPool descriptor_pool = VK_NULL_HANDLE;
  VkDescriptorSet texture_set = VK_NULL_HANDLE;
  VkSampler sampler = VK_NULL_HANDLE;
  struct Texture {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
  };
  // Slot 16 is an immutable white fallback, independent from unit 0.
  std::array<Texture, 17> textures{};
  struct Uniform {
    VkBuffer buffer = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
  };
  struct Constants {
    std::array<Uniform, 2> uniforms{};
    std::array<VkDescriptorSet, 2> sets{};
    bool ready = false;
    uint32_t fragment_bytes = 0;
  };
  struct Program {
    std::vector<uint32_t> vertex, fragment;
    RsxContract vs_contract, fp_contract;
    std::array<VkPipeline, 6> pipelines{};
    std::optional<RasterState> state;
  };
  std::vector<Program> programs;
  // Compact vertex layout (opt-in, setCompactVertices): a program's vertices hold only the attributes its vertex shader
  // reads, one float4 slot each in the order of vs_contract.inputs (stride = slots * 16 bytes, at least one slot). Indices
  // are in units of that stride from the start of the vertex array. Default off: the legacy 16-slot (256-byte) vertex.
  bool compact = false;
  std::vector<uint32_t> idx_copy;   // indices of the current compact geometry (draw() range-checks them per program)
  uint32_t compactSlots(const Program &p) const {
    return uint32_t(std::max<size_t>(1, p.vs_contract.inputs.size()));
  }
  uint64_t pipeline_cache_hits = 0, pipeline_cache_misses = 0;
  std::vector<Constants> constant_states;
  std::array<VkDescriptorSetLayout, 2> rsx_layouts{};
  VkDescriptorPool rsx_pool = VK_NULL_HANDLE;
  bool rsxMode() const { return !programs.empty(); }
  VkBuffer staging = VK_NULL_HANDLE;
  VkDeviceMemory staging_memory = VK_NULL_HANDLE;
  bool texture_ready = false;
  bool started = false;
  template <class T> void load(T &fn, const char *name) {
    fn = reinterpret_cast<T>(gipa(instance, name));
    if (!fn)
      throw std::runtime_error(std::string("Missing Vulkan entry: ") + name);
  }
  template <class T> void loadDevice(T &fn, const char *name) {
    fn = reinterpret_cast<T>(vkGetDeviceProcAddr(device, name));
    if (!fn)
      throw std::runtime_error(std::string("Missing device entry: ") + name);
  }
  static VKAPI_ATTR VkBool32 VKAPI_CALL
  validation(VkDebugUtilsMessageSeverityFlagBitsEXT severity,
             VkDebugUtilsMessageTypeFlagsEXT,
             const VkDebugUtilsMessengerCallbackDataEXT *data, void *user) {
    if (severity & VK_DEBUG_UTILS_MESSAGE_SEVERITY_ERROR_BIT_EXT)
      static_cast<Impl *>(user)->validation_errors++;
    std::cerr << "[Vulkan validation] "
              << (data && data->pMessage ? data->pMessage : "") << '\n';
    return VK_FALSE;
  }
  uint32_t memoryType(uint32_t allowed, VkMemoryPropertyFlags required) {
    for (uint32_t i = 0; i < memory.memoryTypeCount; i++)
      if ((allowed & (1u << i)) &&
          (memory.memoryTypes[i].propertyFlags & required) == required)
        return i;
    throw std::runtime_error("Required Vulkan memory type unavailable");
  }
  void makePipeline(Program *program = nullptr) {
    const auto &raster_state =
        program && program->state ? *program->state : this->raster_state;
    VkShaderModuleCreateInfo shader{
        VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    shader.codeSize =
        rsxMode() ? program->vertex.size() * 4 : sizeof(triangle_vert);
    shader.pCode = rsxMode() ? program->vertex.data() : triangle_vert;
    OK(vkCreateShaderModule(device, &shader, nullptr, &vert));
    shader.codeSize =
        rsxMode() ? program->fragment.size() * 4 : sizeof(triangle_frag);
    shader.pCode = rsxMode() ? program->fragment.data() : triangle_frag;
    OK(vkCreateShaderModule(device, &shader, nullptr, &frag));
    VkPipelineLayoutCreateInfo lc{
        VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    lc.setLayoutCount = rsxMode() ? 2 : 1;
    lc.pSetLayouts = rsxMode() ? rsx_layouts.data() : &texture_layout;
    VkPushConstantRange push{VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof(float)};
    lc.pushConstantRangeCount = rsxMode() ? 0 : 1;
    lc.pPushConstantRanges = &push;
    if (!layout)
      OK(vkCreatePipelineLayout(device, &lc, nullptr, &layout));
    VkPipelineShaderStageCreateInfo stages[2]{};
    for (auto &s : stages) {
      s.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
      s.pName = "main";
    }
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = vert;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = frag;
    VkPipelineVertexInputStateCreateInfo vertex{
        VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    const bool compact_layout = compact && program;
    VkVertexInputBindingDescription binding{
        0,
        compact_layout ? compactSlots(*program) * 16u
                       : uint32_t(rsxMode() ? sizeof(RsxVertex) : sizeof(Vertex)),
        VK_VERTEX_INPUT_RATE_VERTEX};
    VkVertexInputAttributeDescription attributes[] = {
        {0, 0, VK_FORMAT_R32G32B32A32_SFLOAT, offsetof(Vertex, position)},
        {1, 0, VK_FORMAT_R32G32B32A32_SFLOAT, offsetof(Vertex, color)},
        {2, 0, VK_FORMAT_R32G32_SFLOAT, offsetof(Vertex, uv)}};
    vertex.vertexBindingDescriptionCount = 1;
    vertex.pVertexBindingDescriptions = &binding;
    std::array<VkVertexInputAttributeDescription, 16> rsx_attributes{};
    if (program)
      for (uint32_t i = 0; i < program->vs_contract.inputs.size(); i++) {
        auto location = program->vs_contract.inputs[i];
        rsx_attributes[i] = {location, 0, VK_FORMAT_R32G32B32A32_SFLOAT,
                             (compact_layout ? i : location) * 16};
      }
    vertex.vertexAttributeDescriptionCount =
        program ? uint32_t(program->vs_contract.inputs.size()) : 3;
    vertex.pVertexAttributeDescriptions =
        rsxMode() ? rsx_attributes.data() : attributes;
    VkPipelineInputAssemblyStateCreateInfo assembly{
        VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    assembly.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkPipelineViewportStateCreateInfo vp{
        VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    vp.viewportCount = vp.scissorCount = 1;
    VkPipelineRasterizationStateCreateInfo raster{
        VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    raster.cullMode = raster_state.cull == 1   ? VK_CULL_MODE_FRONT_BIT
                      : raster_state.cull == 2 ? VK_CULL_MODE_BACK_BIT
                                               : VK_CULL_MODE_NONE;
    raster.frontFace = raster_state.front_ccw ? VK_FRONT_FACE_COUNTER_CLOCKWISE
                                              : VK_FRONT_FACE_CLOCKWISE;
    raster.depthClampEnable = raster_state.depth_clamp;
    raster.lineWidth = 1;
    VkPipelineMultisampleStateCreateInfo ms{
        VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    VkPipelineColorBlendAttachmentState attachment{};
    attachment.colorWriteMask = raster_state.color_mask;
    attachment.blendEnable = VK_TRUE;
    auto factor = [](BlendFactor f) {
      const VkBlendFactor table[] = {VK_BLEND_FACTOR_ZERO,
                                     VK_BLEND_FACTOR_ONE,
                                     VK_BLEND_FACTOR_SRC_COLOR,
                                     VK_BLEND_FACTOR_ONE_MINUS_SRC_COLOR,
                                     VK_BLEND_FACTOR_DST_COLOR,
                                     VK_BLEND_FACTOR_ONE_MINUS_DST_COLOR,
                                     VK_BLEND_FACTOR_SRC_ALPHA,
                                     VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
                                     VK_BLEND_FACTOR_DST_ALPHA,
                                     VK_BLEND_FACTOR_ONE_MINUS_DST_ALPHA,
                                     VK_BLEND_FACTOR_SRC_ALPHA_SATURATE};
      return table[uint32_t(f)];
    };
    attachment.srcColorBlendFactor = factor(raster_state.src_color);
    attachment.dstColorBlendFactor = factor(raster_state.dst_color);
    attachment.colorBlendOp = VkBlendOp(raster_state.color_op);
    attachment.srcAlphaBlendFactor = factor(raster_state.src_alpha);
    attachment.dstAlphaBlendFactor = factor(raster_state.dst_alpha);
    attachment.alphaBlendOp = VkBlendOp(raster_state.alpha_op);
    VkPipelineColorBlendStateCreateInfo blend{
        VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    std::vector<VkPipelineColorBlendAttachmentState> color_blends(color_count,
                                                                  attachment);
    // A shader may omit a bound target. Preserve its clear/previous contents,
    // instead of allowing undefined fragment outputs to overwrite them.
    for (uint32_t i = 0; i < color_count; i++)
      if ((program && std::find(program->fp_contract.outputs.begin(),
                                program->fp_contract.outputs.end(),
                                i) == program->fp_contract.outputs.end()) ||
          (!program && i != 0))
        color_blends[i].colorWriteMask = 0;
    blend.attachmentCount = color_count;
    blend.pAttachments = color_blends.data();
    VkDynamicState dynamics[] = {VK_DYNAMIC_STATE_VIEWPORT,
                                 VK_DYNAMIC_STATE_SCISSOR};
    VkPipelineDynamicStateCreateInfo dynamic{
        VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO};
    dynamic.dynamicStateCount = 2;
    dynamic.pDynamicStates = dynamics;
    VkGraphicsPipelineCreateInfo pc{
        VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
    pc.stageCount = 2;
    pc.pStages = stages;
    pc.pVertexInputState = &vertex;
    pc.pInputAssemblyState = &assembly;
    pc.pViewportState = &vp;
    pc.pRasterizationState = &raster;
    pc.pMultisampleState = &ms;
    pc.pColorBlendState = &blend;
    pc.pDynamicState = &dynamic;
    pc.layout = layout;
    pc.renderPass = pass;
    VkPipelineDepthStencilStateCreateInfo ds{
        VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
    ds.depthCompareOp = VkCompareOp(raster_state.depth_compare);
    if (depth_has_stencil && raster_state.stencil_enable) {
      auto face = [&](uint32_t f) {
        VkStencilOpState o{};
        o.compareOp = VkCompareOp(f & 7u);
        o.failOp = VkStencilOp((f >> 3) & 7u);
        o.depthFailOp = VkStencilOp((f >> 6) & 7u);
        o.passOp = VkStencilOp((f >> 9) & 7u);
        o.compareMask = raster_state.stencil_read_mask & 255u;
        o.writeMask = raster_state.stencil_write_mask & 255u;
        o.reference = raster_state.stencil_ref & 255u;
        return o;
      };
      ds.stencilTestEnable = VK_TRUE;
      ds.front = face(raster_state.stencil_front);
      ds.back = face(raster_state.stencil_back);
    }
    pc.pDepthStencilState = &ds;
    auto &destination = program ? program->pipelines : pipelines;
    for (unsigned mode = 0; mode < 3; mode++)
      for (unsigned alpha = 0; alpha < 2; alpha++) {
        ds.depthTestEnable = mode != 0;
        ds.depthWriteEnable = mode == 2;
        for (auto &a : color_blends)
          a.blendEnable = alpha;
        OK(vkCreateGraphicsPipelines(device, pipeline_cache, 1, &pc, nullptr,
                                     &destination[mode * 2 + alpha]));
      }
    vkDestroyShaderModule(device, vert, nullptr);
    vkDestroyShaderModule(device, frag, nullptr);
    vert = frag = VK_NULL_HANDLE;
  }
  void makeTargets() {
    VkAttachmentDescription color{};
    color.format = format;
    color.samples = VK_SAMPLE_COUNT_1_BIT;
    color.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    color.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    color.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    color.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    color.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    color.finalLayout = surface && !scaled ? VK_IMAGE_LAYOUT_PRESENT_SRC_KHR
                        : surface && havePost() ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL
                                                : VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
    std::vector<VkAttachmentDescription> attachments(color_count + 1, color);
    auto &depth = attachments.back();
    depth = {};
    depth.format = depth_format;
    depth.samples = VK_SAMPLE_COUNT_1_BIT;
    depth.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    // Nothing reads the depth of a frame that goes to the screen. Mobile GPUs keep it in tile memory: storing it would
    // copy a full depth image to RAM on every frame. The offscreen path (tests) appends to the same frame and needs it.
    const VkAttachmentStoreOp depth_store = surface ? VK_ATTACHMENT_STORE_OP_DONT_CARE : VK_ATTACHMENT_STORE_OP_STORE;
    depth.storeOp = depth_store;
    depth.stencilLoadOp = depth_has_stencil ? VK_ATTACHMENT_LOAD_OP_CLEAR : VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    depth.stencilStoreOp = depth_has_stencil ? depth_store : VK_ATTACHMENT_STORE_OP_DONT_CARE;
    depth.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    depth.finalLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
    VkAttachmentReference depth_ref{
        color_count, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL};
    std::vector<VkAttachmentReference> refs;
    for (uint32_t i = 0; i < color_count; i++)
      refs.push_back({i, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL});
    VkSubpassDescription sub{};
    sub.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    sub.colorAttachmentCount = color_count;
    sub.pColorAttachments = refs.data();
    sub.pDepthStencilAttachment = &depth_ref;
    VkSubpassDependency deps[2]{};
    deps[0].srcSubpass = VK_SUBPASS_EXTERNAL;
    deps[0].dstSubpass = 0;
    deps[0].srcStageMask = deps[0].dstStageMask =
        VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT |
        VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT |
        VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT;
    deps[0].srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT |
                            VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
    deps[0].srcStageMask |= VK_PIPELINE_STAGE_TRANSFER_BIT;
    deps[0].srcAccessMask |= VK_ACCESS_TRANSFER_READ_BIT;
    deps[0].dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_READ_BIT |
                            VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT |
                            VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT |
                            VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
    deps[1].srcSubpass = 0;
    deps[1].dstSubpass = VK_SUBPASS_EXTERNAL;
    deps[1].srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    deps[1].srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    deps[1].dstStageMask = surface && !scaled ? VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT
                           : surface && havePost() ? VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT
                                                   : VK_PIPELINE_STAGE_TRANSFER_BIT;
    deps[1].dstAccessMask = surface && !scaled ? 0
                            : surface && havePost() ? VK_ACCESS_SHADER_READ_BIT
                                                    : VK_ACCESS_TRANSFER_READ_BIT;
    deps[0].srcStageMask |= VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT; // the post pass sampled this image last frame
    deps[0].srcAccessMask |= VK_ACCESS_SHADER_READ_BIT;
    VkRenderPassCreateInfo rp{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
    rp.attachmentCount = uint32_t(attachments.size());
    rp.pAttachments = attachments.data();
    rp.subpassCount = 1;
    rp.pSubpasses = &sub;
    rp.dependencyCount = 2;
    rp.pDependencies = deps;
    OK(vkCreateRenderPass(device, &rp, nullptr, &pass));
    if (!surface) {
      for (uint32_t i = 0; i < color_count; ++i) {
        attachments[i].loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
        attachments[i].initialLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
      }
      depth.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
      if (depth_has_stencil) depth.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
      depth.initialLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
      OK(vkCreateRenderPass(device, &rp, nullptr, &load_pass));
    }
    if (rsxMode()) {
      for (auto &program : programs) {
        if (!program.state)
          program.state = raster_state;
        makePipeline(&program);
      }
    } else
      makePipeline();
    for (VkImage image : images) {
      depths.emplace_back();
      auto &target = depths.back();
      VkImageCreateInfo di{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
      di.imageType = VK_IMAGE_TYPE_2D;
      di.format = depth_format;
      di.extent = {extent.width, extent.height, 1};
      di.mipLevels = di.arrayLayers = 1;
      di.samples = VK_SAMPLE_COUNT_1_BIT;
      di.tiling = VK_IMAGE_TILING_OPTIMAL;
      di.usage = VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT;
      OK(vkCreateImage(device, &di, nullptr, &target.image));
      VkMemoryRequirements req{};
      vkGetImageMemoryRequirements(device, target.image, &req);
      VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
      ai.allocationSize = req.size;
      ai.memoryTypeIndex =
          memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
      OK(vkAllocateMemory(device, &ai, nullptr, &target.memory));
      OK(vkBindImageMemory(device, target.image, target.memory, 0));
      VkImageViewCreateInfo dvi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
      dvi.image = target.image;
      dvi.viewType = VK_IMAGE_VIEW_TYPE_2D;
      dvi.format = depth_format;
      dvi.subresourceRange = {VkImageAspectFlags(VK_IMAGE_ASPECT_DEPTH_BIT | (depth_has_stencil ? VK_IMAGE_ASPECT_STENCIL_BIT : 0)), 0, 1, 0, 1};
      OK(vkCreateImageView(device, &dvi, nullptr, &target.view));
      VkImage color_image = image;
      if (scaled) { // render into a private image; draw() blits it to the swapchain image
        scenes.emplace_back();
        auto &scene = scenes.back();
        VkImageCreateInfo sci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        sci.imageType = VK_IMAGE_TYPE_2D;
        sci.format = format;
        sci.extent = {extent.width, extent.height, 1};
        sci.mipLevels = sci.arrayLayers = 1;
        sci.samples = VK_SAMPLE_COUNT_1_BIT;
        sci.tiling = VK_IMAGE_TILING_OPTIMAL;
        sci.usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
        OK(vkCreateImage(device, &sci, nullptr, &scene.image));
        VkMemoryRequirements sreq{};
        vkGetImageMemoryRequirements(device, scene.image, &sreq);
        VkMemoryAllocateInfo sai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        sai.allocationSize = sreq.size;
        sai.memoryTypeIndex = memoryType(sreq.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        OK(vkAllocateMemory(device, &sai, nullptr, &scene.memory));
        OK(vkBindImageMemory(device, scene.image, scene.memory, 0));
        color_image = scene.image;
      }
      VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
      vi.image = color_image;
      vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
      vi.format = format;
      vi.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
      VkImageView view = VK_NULL_HANDLE;
      OK(vkCreateImageView(device, &vi, nullptr, &view));
      views.push_back(view);
      VkFramebufferCreateInfo fb{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
      fb.renderPass = pass;
      std::vector<VkImageView> fb_views{views.back()};
      for (auto &c : extra_colors)
        fb_views.push_back(c.view);
      fb_views.push_back(target.view);
      fb.attachmentCount = uint32_t(fb_views.size());
      fb.pAttachments = fb_views.data();
      fb.width = extent.width;
      fb.height = extent.height;
      fb.layers = 1;
      VkFramebuffer framebuffer = VK_NULL_HANDLE;
      OK(vkCreateFramebuffer(device, &fb, nullptr, &framebuffer));
      framebuffers.push_back(framebuffer);
      if (surface) {
        VkSemaphoreCreateInfo si{VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
        VkSemaphore semaphore = VK_NULL_HANDLE;
        OK(vkCreateSemaphore(device, &si, nullptr, &semaphore));
        finished.push_back(semaphore);
      }
    }
    makePost();
  }
  // Post pass: scene image -> swapchain with a fullscreen triangle. Reuses the RSX descriptor layouts, so a
  // post fragment shader reads its parameters from b1 (set 1, binding 1) and the scene from t0 / s0.
  void makePost() {
    if (!surface || !scaled || !havePost() || !layout || !rsx_layouts[1])
      return;
    VkAttachmentDescription color{};
    color.format = format;
    color.samples = VK_SAMPLE_COUNT_1_BIT;
    color.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR; // black bars: nothing else draws there
    color.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    color.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    color.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    color.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    color.finalLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
    VkAttachmentReference ref{0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub{};
    sub.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    sub.colorAttachmentCount = 1;
    sub.pColorAttachments = &ref;
    VkSubpassDependency deps[2]{};
    deps[0].srcSubpass = VK_SUBPASS_EXTERNAL;
    deps[0].dstSubpass = 0;
    deps[0].srcStageMask = deps[0].dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    deps[0].dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    deps[1].srcSubpass = 0;
    deps[1].dstSubpass = VK_SUBPASS_EXTERNAL;
    deps[1].srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    deps[1].srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    deps[1].dstStageMask = VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT;
    VkRenderPassCreateInfo rp{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
    rp.attachmentCount = 1;
    rp.pAttachments = &color;
    rp.subpassCount = 1;
    rp.pSubpasses = &sub;
    rp.dependencyCount = 2;
    rp.pDependencies = deps;
    OK(vkCreateRenderPass(device, &rp, nullptr, &post_pass));
    for (VkImage image : images) {
      VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
      vi.image = image;
      vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
      vi.format = format;
      vi.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
      VkImageView view = VK_NULL_HANDLE;
      OK(vkCreateImageView(device, &vi, nullptr, &view));
      post_views.push_back(view);
      VkFramebufferCreateInfo fb{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
      fb.renderPass = post_pass;
      fb.attachmentCount = 1;
      fb.pAttachments = &view;
      fb.width = swap_extent.width;
      fb.height = swap_extent.height;
      fb.layers = 1;
      VkFramebuffer framebuffer = VK_NULL_HANDLE;
      OK(vkCreateFramebuffer(device, &fb, nullptr, &framebuffer));
      post_fbs.push_back(framebuffer);
    }
    VkSamplerCreateInfo sc{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
    sc.magFilter = sc.minFilter = VK_FILTER_LINEAR;
    sc.addressModeU = sc.addressModeV = sc.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    sc.maxLod = 0.f;
    OK(vkCreateSampler(device, &sc, nullptr, &post_sampler));
    VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bc.size = 512; // [0] settings for passes reading the scene, [256] for the post pass reading easu_target
    bc.usage = VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT;
    OK(vkCreateBuffer(device, &bc, nullptr, &post_ubo));
    VkMemoryRequirements req{};
    vkGetBufferMemoryRequirements(device, post_ubo, &req);
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    ai.allocationSize = req.size;
    ai.memoryTypeIndex = memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    OK(vkAllocateMemory(device, &ai, nullptr, &post_ubo_memory));
    OK(vkBindBufferMemory(device, post_ubo, post_ubo_memory, 0));
    void *mapped = nullptr;
    OK(vkMapMemory(device, post_ubo_memory, 0, VK_WHOLE_SIZE, 0, &mapped));
    post_ubo_mapped = static_cast<float *>(mapped);
    std::memset(post_ubo_mapped, 0, 512);
    makeEasuTarget();
    const uint32_t scenes_n = uint32_t(images.size()), n = scenes_n + (easu_target.view ? 1 : 0);
    VkDescriptorPoolSize sizes[] = {{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, n},
                                    {VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 16 * n},
                                    {VK_DESCRIPTOR_TYPE_SAMPLER, 16 * n}};
    VkDescriptorPoolCreateInfo dp{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dp.maxSets = n;
    dp.poolSizeCount = 3;
    dp.pPoolSizes = sizes;
    OK(vkCreateDescriptorPool(device, &dp, nullptr, &post_pool));
    std::vector<VkDescriptorSetLayout> layouts(n, rsx_layouts[1]);
    VkDescriptorSetAllocateInfo da{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    da.descriptorPool = post_pool;
    da.descriptorSetCount = n;
    da.pSetLayouts = layouts.data();
    post_sets.resize(n);
    OK(vkAllocateDescriptorSets(device, &da, post_sets.data()));
    for (uint32_t i = 0; i < n; i++) {
      VkDescriptorBufferInfo bi{post_ubo, i < scenes_n ? 0u : 256u, 256};
      std::array<VkDescriptorImageInfo, 16> imgs{}, smps{};
      for (auto &x : imgs) x = {VK_NULL_HANDLE, i < scenes_n ? views.at(i) : easu_target.view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
      for (auto &x : smps) x = {post_sampler, VK_NULL_HANDLE, VK_IMAGE_LAYOUT_UNDEFINED};
      VkWriteDescriptorSet w[3]{};
      for (auto &x : w) {
        x.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        x.dstSet = post_sets[i];
      }
      w[0].dstBinding = 1;
      w[0].descriptorCount = 1;
      w[0].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
      w[0].pBufferInfo = &bi;
      w[1].dstBinding = 32;
      w[1].descriptorCount = 16;
      w[1].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
      w[1].pImageInfo = imgs.data();
      w[2].dstBinding = 64;
      w[2].descriptorCount = 16;
      w[2].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLER;
      w[2].pImageInfo = smps.data();
      vkUpdateDescriptorSets(device, 3, w, 0, nullptr);
    }
    if (easu_target.view) {
      easu_set = post_sets.back();
      post_sets.pop_back();
    }
    VkShaderModule pv = VK_NULL_HANDLE, pf = VK_NULL_HANDLE;
    VkShaderModuleCreateInfo sm{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    sm.codeSize = post_vs.size() * 4;
    sm.pCode = post_vs.data();
    OK(vkCreateShaderModule(device, &sm, nullptr, &pv));
    sm.codeSize = post_fs.size() * 4;
    sm.pCode = post_fs.data();
    OK(vkCreateShaderModule(device, &sm, nullptr, &pf));
    VkPipelineShaderStageCreateInfo stages[2]{};
    for (auto &st : stages) {
      st.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
      st.pName = "main";
    }
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = pv;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = pf;
    VkPipelineVertexInputStateCreateInfo vertex{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo assembly{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    assembly.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkPipelineViewportStateCreateInfo vp{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    vp.viewportCount = vp.scissorCount = 1;
    VkPipelineRasterizationStateCreateInfo raster{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    raster.cullMode = VK_CULL_MODE_NONE;
    raster.frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE;
    raster.lineWidth = 1.f;
    VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    VkPipelineColorBlendAttachmentState attachment{};
    attachment.colorWriteMask = 15;
    VkPipelineColorBlendStateCreateInfo blend{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    blend.attachmentCount = 1;
    blend.pAttachments = &attachment;
    const VkDynamicState dynamics[] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR};
    VkPipelineDynamicStateCreateInfo dynamic{VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO};
    dynamic.dynamicStateCount = 2;
    dynamic.pDynamicStates = dynamics;
    VkGraphicsPipelineCreateInfo pc{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
    pc.stageCount = 2;
    pc.pStages = stages;
    pc.pVertexInputState = &vertex;
    pc.pInputAssemblyState = &assembly;
    pc.pViewportState = &vp;
    pc.pRasterizationState = &raster;
    pc.pMultisampleState = &ms;
    pc.pColorBlendState = &blend;
    pc.pDynamicState = &dynamic;
    pc.layout = layout;
    pc.renderPass = post_pass;
    VkResult made = vkCreateGraphicsPipelines(device, pipeline_cache, 1, &pc, nullptr, &post_pipeline);
    if (made == VK_SUCCESS && easu_target.view) {
      VkShaderModule ef = VK_NULL_HANDLE;
      sm.codeSize = easu_fs.size() * 4;
      sm.pCode = easu_fs.data();
      made = vkCreateShaderModule(device, &sm, nullptr, &ef);
      if (made == VK_SUCCESS) {
        stages[1].module = ef;
        pc.renderPass = easu_pass;
        made = vkCreateGraphicsPipelines(device, pipeline_cache, 1, &pc, nullptr, &easu_pipeline);
        vkDestroyShaderModule(device, ef, nullptr);
      }
    }
    vkDestroyShaderModule(device, pv, nullptr);
    vkDestroyShaderModule(device, pf, nullptr);
    OK(made);
  }
  // The game's 16:9 picture inside the output: fit (0), stretch (1) or fill (2).
  void pictureRect(float &ox, float &oy, float &ow, float &oh) const {
    const float sw = float(swap_extent.width), sh = float(swap_extent.height);
    constexpr float kTargetAspect = 16.f / 9.f;
    const float da = sw / sh;
    ox = 0.f; oy = 0.f; ow = sw; oh = sh;
    if (picture_fit == 0) {
      if (da > kTargetAspect + 0.01f) { ow = sh * kTargetAspect; ox = (sw - ow) * 0.5f; }
      else if (da < kTargetAspect - 0.01f) { oh = sw / kTargetAspect; oy = (sh - oh) * 0.5f; }
    } else if (picture_fit == 2) {
      if (da > kTargetAspect + 0.01f) { oh = sw / kTargetAspect; oy = (sh - oh) * 0.5f; }
      else if (da < kTargetAspect - 0.01f) { ow = sh * kTargetAspect; ox = (sw - ow) * 0.5f; }
    }
  }
  void makeEasuTarget() {
    float x, y, w, h;
    pictureRect(x, y, w, h);
    easu_extent = {uint32_t(w + .5f), uint32_t(h + .5f)};
    if (easu_fs.empty() || (extent.width + 1 >= easu_extent.width && extent.height + 1 >= easu_extent.height))
      return; // nothing to enlarge
    VkAttachmentDescription color{};
    color.format = format;
    color.samples = VK_SAMPLE_COUNT_1_BIT;
    color.loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE; // every pixel is written
    color.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    color.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    color.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    color.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    color.finalLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
    VkAttachmentReference ref{0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub{};
    sub.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    sub.colorAttachmentCount = 1;
    sub.pColorAttachments = &ref;
    VkSubpassDependency deps[2]{};
    deps[0].srcSubpass = VK_SUBPASS_EXTERNAL; // the previous frame's post pass may still read this image
    deps[0].srcStageMask = VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT | VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    deps[0].srcAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    deps[0].dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    deps[0].dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    deps[1].dstSubpass = VK_SUBPASS_EXTERNAL;
    deps[1].srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    deps[1].srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    deps[1].dstStageMask = VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT;
    deps[1].dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
    VkRenderPassCreateInfo rp{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
    rp.attachmentCount = 1;
    rp.pAttachments = &color;
    rp.subpassCount = 1;
    rp.pSubpasses = &sub;
    rp.dependencyCount = 2;
    rp.pDependencies = deps;
    OK(vkCreateRenderPass(device, &rp, nullptr, &easu_pass));
    VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    ci.imageType = VK_IMAGE_TYPE_2D;
    ci.format = format;
    ci.extent = {easu_extent.width, easu_extent.height, 1};
    ci.mipLevels = ci.arrayLayers = 1;
    ci.samples = VK_SAMPLE_COUNT_1_BIT;
    ci.tiling = VK_IMAGE_TILING_OPTIMAL;
    ci.usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
    OK(vkCreateImage(device, &ci, nullptr, &easu_target.image));
    VkMemoryRequirements req{};
    vkGetImageMemoryRequirements(device, easu_target.image, &req);
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    ai.allocationSize = req.size;
    ai.memoryTypeIndex = memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    OK(vkAllocateMemory(device, &ai, nullptr, &easu_target.memory));
    OK(vkBindImageMemory(device, easu_target.image, easu_target.memory, 0));
    VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
    vi.image = easu_target.image;
    vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
    vi.format = format;
    vi.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    OK(vkCreateImageView(device, &vi, nullptr, &easu_target.view));
    VkFramebufferCreateInfo fb{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
    fb.renderPass = easu_pass;
    fb.attachmentCount = 1;
    fb.pAttachments = &easu_target.view;
    fb.width = easu_extent.width;
    fb.height = easu_extent.height;
    fb.layers = 1;
    OK(vkCreateFramebuffer(device, &fb, nullptr, &easu_fb));
  }
  void releasePost() {
    if (easu_pipeline)
      vkDestroyPipeline(device, easu_pipeline, nullptr);
    if (easu_fb)
      vkDestroyFramebuffer(device, easu_fb, nullptr);
    if (easu_target.view)
      vkDestroyImageView(device, easu_target.view, nullptr);
    if (easu_target.image)
      vkDestroyImage(device, easu_target.image, nullptr);
    if (easu_target.memory)
      vkFreeMemory(device, easu_target.memory, nullptr);
    if (easu_pass)
      vkDestroyRenderPass(device, easu_pass, nullptr);
    easu_pipeline = VK_NULL_HANDLE; easu_fb = VK_NULL_HANDLE; easu_target = {}; easu_pass = VK_NULL_HANDLE; easu_set = VK_NULL_HANDLE;
    if (post_pipeline)
      vkDestroyPipeline(device, post_pipeline, nullptr);
    post_pipeline = VK_NULL_HANDLE;
    for (auto f : post_fbs)
      vkDestroyFramebuffer(device, f, nullptr);
    post_fbs.clear();
    for (auto v : post_views)
      vkDestroyImageView(device, v, nullptr);
    post_views.clear();
    if (post_pool)
      vkDestroyDescriptorPool(device, post_pool, nullptr);
    post_pool = VK_NULL_HANDLE;
    post_sets.clear();
    if (post_sampler)
      vkDestroySampler(device, post_sampler, nullptr);
    post_sampler = VK_NULL_HANDLE;
    if (post_ubo_mapped)
      vkUnmapMemory(device, post_ubo_memory);
    post_ubo_mapped = nullptr;
    if (post_ubo)
      vkDestroyBuffer(device, post_ubo, nullptr);
    post_ubo = VK_NULL_HANDLE;
    if (post_ubo_memory)
      vkFreeMemory(device, post_ubo_memory, nullptr);
    post_ubo_memory = VK_NULL_HANDLE;
    if (post_pass)
      vkDestroyRenderPass(device, post_pass, nullptr);
    post_pass = VK_NULL_HANDLE;
  }
  void releaseTargets() {
    releasePost();
    for (auto f : framebuffers)
      vkDestroyFramebuffer(device, f, nullptr);
    framebuffers.clear();
    for (auto v : views)
      vkDestroyImageView(device, v, nullptr);
    views.clear();
    for (auto s : finished)
      vkDestroySemaphore(device, s, nullptr);
    finished.clear();
    auto destroyPipelines = [this](auto &list) {
      for (auto &pipeline : list) {
        if (pipeline)
          vkDestroyPipeline(device, pipeline, nullptr);
        pipeline = VK_NULL_HANDLE;
      }
    };
    destroyPipelines(pipelines);
    for (auto &program : programs)
      destroyPipelines(program.pipelines);
    for (auto &d : depths) {
      if (d.view)
        vkDestroyImageView(device, d.view, nullptr);
      if (d.image)
        vkDestroyImage(device, d.image, nullptr);
      if (d.memory)
        vkFreeMemory(device, d.memory, nullptr);
    }
    depths.clear();
    for (auto &sc : scenes) {
      if (sc.image)
        vkDestroyImage(device, sc.image, nullptr);
      if (sc.memory)
        vkFreeMemory(device, sc.memory, nullptr);
    }
    scenes.clear();
    if (layout)
      vkDestroyPipelineLayout(device, layout, nullptr);
    layout = VK_NULL_HANDLE;
    if (pass)
      vkDestroyRenderPass(device, pass, nullptr);
    pass = VK_NULL_HANDLE;
    if (load_pass)
      vkDestroyRenderPass(device, load_pass, nullptr);
    load_pass = VK_NULL_HANDLE;
    offscreen_frame_ready = false;
    images.clear();
    if (swapchain)
      vkDestroySwapchainKHR(device, swapchain, nullptr);
    swapchain = VK_NULL_HANDLE;
  }

public:
  Info info() const {
    return {adapter,
            api_version,
            device_type,
            present_mode,
            validation_errors.load(),
            uint32_t(programs.size()),
            pipeline_cache_hits,
            pipeline_cache_misses};
  }
  std::atomic<unsigned> validation_errors{0};
  std::string adapter;
  uint32_t api_version = 0, device_type = 0, present_mode = 0;
  bool dirty = false;
  void setUpscaleShader(std::span<const uint32_t> f) { easu_fs.assign(f.begin(), f.end()); }
  void setPostShaders(std::span<const uint32_t> v, std::span<const uint32_t> f) {
    post_vs.assign(v.begin(), v.end());
    post_fs.assign(f.begin(), f.end());
  }
  void requestShot() { shot_requested = true; }
  bool takeShot(std::vector<uint8_t> &pixels, uint32_t &width, uint32_t &height, bool &bgra) {
    if (!shot_ready) return false;
    pixels = std::move(shot_pixels);
    width = shot_w; height = shot_h; bgra = shot_bgra;
    shot_ready = false;
    return true;
  }
  void setPostValues(const std::array<float, 8> &params, bool active) {
    post_params = params;
    if (post_active != active) {
      post_active = active;
      dirty = true; // the scene target is created (or dropped) on the next resize
    }
  }
  void setRenderScaleValue(float scale) {
    if (render_scale != scale) {
      render_scale = scale;
      dirty = true;
    }
  }
  void setPresentModeValue(bool pp, uint32_t fit) {
    if (pixel_perfect != pp || picture_fit != fit) {
      pixel_perfect = pp;
      picture_fit = fit;
      dirty = true;
    }
  }
  void currentExtent(uint32_t &width, uint32_t &height) const {
    width = extent.width;
    height = extent.height;
  }
  ~Impl() { close(); }
  void close() noexcept {
    if (device && vkDeviceWaitIdle) {
      vkDeviceWaitIdle(device);
      releaseTargets();
      if (descriptor_pool)
        vkDestroyDescriptorPool(device, descriptor_pool, nullptr);
      if (rsx_pool)
        vkDestroyDescriptorPool(device, rsx_pool, nullptr);
      for (auto l : rsx_layouts)
        if (l)
          vkDestroyDescriptorSetLayout(device, l, nullptr);
      for (auto &state : constant_states)
        for (auto &u : state.uniforms) {
          if (u.buffer)
            vkDestroyBuffer(device, u.buffer, nullptr);
          if (u.memory)
            vkFreeMemory(device, u.memory, nullptr);
        }
      releaseFrameResources();
#ifdef D2_TWO_FRAMES
      nextFrame();
      releaseFrameResources();
      if (geo_buf)
        vkDestroyBuffer(device, geo_buf, nullptr);
      if (geo_mem)
        vkFreeMemory(device, geo_mem, nullptr);
      geo_buf = VK_NULL_HANDLE;
      geo_mem = VK_NULL_HANDLE;
      if (acquire)
        vkDestroySemaphore(device, acquire, nullptr);
      if (fence)
        vkDestroyFence(device, fence, nullptr);
      acquire = VK_NULL_HANDLE;
      fence = VK_NULL_HANDLE;
#ifdef __ANDROID__
      if (time_pool)
        vkDestroyQueryPool(device, time_pool, nullptr);
      time_pool = VK_NULL_HANDLE;
#endif
      nextFrame();
#endif
      for (auto &t : textures)
        releaseTexture(t);
      for (auto s : unit_samplers)
        if (s)
          vkDestroySampler(device, s, nullptr);
      if (sampler)
        vkDestroySampler(device, sampler, nullptr);
      if (texture_layout)
        vkDestroyDescriptorSetLayout(device, texture_layout, nullptr);
      if (geo_buf)
        vkDestroyBuffer(device, geo_buf, nullptr);
      if (geo_mem)
        vkFreeMemory(device, geo_mem, nullptr);
      geo_buf = VK_NULL_HANDLE;
      geo_mem = VK_NULL_HANDLE;
      geo_map = nullptr;
      geometry = VK_NULL_HANDLE;
      geometry_memory = VK_NULL_HANDLE;
      if (vert)
        vkDestroyShaderModule(device, vert, nullptr);
      if (frag)
        vkDestroyShaderModule(device, frag, nullptr);
      if (shot_buf)
        vkDestroyBuffer(device, shot_buf, nullptr);
      if (shot_mem)
        vkFreeMemory(device, shot_mem, nullptr);
      shot_buf = VK_NULL_HANDLE; shot_mem = VK_NULL_HANDLE; shot_map = nullptr; shot_size = 0;
      if (readback)
        vkDestroyBuffer(device, readback, nullptr);
      if (readback_memory)
        vkFreeMemory(device, readback_memory, nullptr);
      for (auto &c : extra_colors) {
        if (c.view)
          vkDestroyImageView(device, c.view, nullptr);
        if (c.image)
          vkDestroyImage(device, c.image, nullptr);
        if (c.memory)
          vkFreeMemory(device, c.memory, nullptr);
      }
      extra_colors.clear();
      if (owned_image)
        vkDestroyImage(device, owned_image, nullptr);
      if (image_memory)
        vkFreeMemory(device, image_memory, nullptr);
      if (acquire)
        vkDestroySemaphore(device, acquire, nullptr);
#ifdef __ANDROID__
      if (time_pool)
        vkDestroyQueryPool(device, time_pool, nullptr);
      time_pool = VK_NULL_HANDLE;
#endif
      if (fence)
        vkDestroyFence(device, fence, nullptr);
      if (pool)
        vkDestroyCommandPool(device, pool, nullptr);
      if (pipeline_cache) {
        savePipelineCache();
        vkDestroyPipelineCache(device, pipeline_cache, nullptr);
        pipeline_cache = VK_NULL_HANDLE;
      }
      vkDestroyDevice(device, nullptr);
      device = VK_NULL_HANDLE;
    }
    if (surface && vkDestroySurfaceKHR)
      vkDestroySurfaceKHR(instance, surface, nullptr);
    surface = VK_NULL_HANDLE;
    if (debug && vkDestroyDebugUtilsMessengerEXT)
      vkDestroyDebugUtilsMessengerEXT(instance, debug, nullptr);
    debug = VK_NULL_HANDLE;
    if (instance && vkDestroyInstance)
      vkDestroyInstance(instance, nullptr);
    instance = VK_NULL_HANDLE;
#ifdef _WIN32
    if (library)
      FreeLibrary(library);
#else
    if (library)
      dlclose(library);
#endif
    library = nullptr;
  }
  void start(void *window, bool useValidation) {
    if (started)
      throw std::runtime_error("Renderer instances support one initialization");
    started = true;
#ifdef _WIN32
    library =
        LoadLibraryExW(L"vulkan-1.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!library)
      throw Unavailable("Vulkan loader not found in Windows system directory");
    gipa = reinterpret_cast<PFN_vkGetInstanceProcAddr>(
        GetProcAddress(library, "vkGetInstanceProcAddr"));
#else
#ifdef __ANDROID__
    // Optional host hook (Android app): returns a libvulkan handle that uses a user-supplied driver (e.g. Turnip). Null = system driver.
    if (auto opener = d2_vulkan_library_opener.load())
      library = opener();
    if (!library)
      library = dlopen("libvulkan.so", RTLD_NOW | RTLD_LOCAL);
#else
    library = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_LOCAL);
#endif
    if (!library)
      throw Unavailable("Vulkan loader unavailable");
    gipa = reinterpret_cast<PFN_vkGetInstanceProcAddr>(
        dlsym(library, "vkGetInstanceProcAddr"));
#endif
    if (!gipa)
      throw Unavailable("vkGetInstanceProcAddr unavailable");
    auto version = reinterpret_cast<PFN_vkEnumerateInstanceVersion>(
        gipa(VK_NULL_HANDLE, "vkEnumerateInstanceVersion"));
    uint32_t supported = VK_API_VERSION_1_0;
    if (version)
      OK(version(&supported));
    if (supported < VK_API_VERSION_1_1)
      throw Unavailable("Vulkan 1.1 required");
    std::vector<const char *> extensions, layers;
#ifdef _WIN32
    if (window) {
      extensions.push_back(VK_KHR_SURFACE_EXTENSION_NAME);
      extensions.push_back(VK_KHR_WIN32_SURFACE_EXTENSION_NAME);
    }
#elif defined(__ANDROID__)
    if (window) {
      extensions.push_back(VK_KHR_SURFACE_EXTENSION_NAME);
      extensions.push_back(VK_KHR_ANDROID_SURFACE_EXTENSION_NAME);
    }
#elif defined(D2_VULKAN_HEADLESS_TEST)
    if (window) {
      extensions.push_back(VK_KHR_SURFACE_EXTENSION_NAME);
      extensions.push_back(VK_EXT_HEADLESS_SURFACE_EXTENSION_NAME);
    }
#else
    if (window)
      throw std::runtime_error(
          "Window presentation currently implemented only on Win32 and Android");
#endif
    if (useValidation) {
      extensions.push_back(VK_EXT_DEBUG_UTILS_EXTENSION_NAME);
      extensions.push_back(VK_EXT_VALIDATION_FEATURES_EXTENSION_NAME);
      layers.push_back("VK_LAYER_KHRONOS_validation");
    }
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.pApplicationName = "Disgaea D2 Vulkan foundation";
    app.applicationVersion = 1;
    app.apiVersion = VK_API_VERSION_1_1;
    VkDebugUtilsMessengerCreateInfoEXT dc{
        VK_STRUCTURE_TYPE_DEBUG_UTILS_MESSENGER_CREATE_INFO_EXT};
    dc.messageSeverity = VK_DEBUG_UTILS_MESSAGE_SEVERITY_ERROR_BIT_EXT |
                         VK_DEBUG_UTILS_MESSAGE_SEVERITY_WARNING_BIT_EXT;
    dc.messageType = VK_DEBUG_UTILS_MESSAGE_TYPE_GENERAL_BIT_EXT |
                     VK_DEBUG_UTILS_MESSAGE_TYPE_VALIDATION_BIT_EXT |
                     VK_DEBUG_UTILS_MESSAGE_TYPE_PERFORMANCE_BIT_EXT;
    dc.pfnUserCallback = validation;
    dc.pUserData = this;
    VkValidationFeatureEnableEXT sync =
        VK_VALIDATION_FEATURE_ENABLE_SYNCHRONIZATION_VALIDATION_EXT;
    VkValidationFeaturesEXT vf{VK_STRUCTURE_TYPE_VALIDATION_FEATURES_EXT};
    vf.enabledValidationFeatureCount = 1;
    vf.pEnabledValidationFeatures = &sync;
    vf.pNext = &dc;
    VkInstanceCreateInfo ic{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ic.pApplicationInfo = &app;
    ic.enabledExtensionCount = (uint32_t)extensions.size();
    ic.ppEnabledExtensionNames = extensions.data();
    ic.enabledLayerCount = (uint32_t)layers.size();
    ic.ppEnabledLayerNames = layers.data();
    if (useValidation)
      ic.pNext = &vf;
    load(vkCreateInstance, "vkCreateInstance");
    VkResult created = vkCreateInstance(&ic, nullptr, &instance);
    if (created == VK_ERROR_INCOMPATIBLE_DRIVER)
      throw Unavailable("No compatible Vulkan driver");
    check(created, "vkCreateInstance");
#define LOAD(name) load(name, #name);
    INSTANCE_FUNCTIONS(LOAD)
    if (useValidation) {
      LOAD(vkCreateDebugUtilsMessengerEXT)
      LOAD(vkDestroyDebugUtilsMessengerEXT)
      OK(vkCreateDebugUtilsMessengerEXT(instance, &dc, nullptr, &debug));
    }
    if (window) {
      SURFACE_FUNCTIONS(LOAD)
#ifdef _WIN32
      LOAD(vkCreateWin32SurfaceKHR)
      VkWin32SurfaceCreateInfoKHR si{
          VK_STRUCTURE_TYPE_WIN32_SURFACE_CREATE_INFO_KHR};
      si.hinstance = GetModuleHandleW(nullptr);
      si.hwnd = (HWND)window;
      OK(vkCreateWin32SurfaceKHR(instance, &si, nullptr, &surface));
#elif defined(__ANDROID__)
      LOAD(vkCreateAndroidSurfaceKHR)
      VkAndroidSurfaceCreateInfoKHR si{
          VK_STRUCTURE_TYPE_ANDROID_SURFACE_CREATE_INFO_KHR};
      si.window = static_cast<ANativeWindow *>(window);
      OK(vkCreateAndroidSurfaceKHR(instance, &si, nullptr, &surface));
#elif defined(D2_VULKAN_HEADLESS_TEST)
      PFN_vkCreateHeadlessSurfaceEXT vkCreateHeadlessSurfaceEXT = nullptr;
      LOAD(vkCreateHeadlessSurfaceEXT)
      VkHeadlessSurfaceCreateInfoEXT si{VK_STRUCTURE_TYPE_HEADLESS_SURFACE_CREATE_INFO_EXT};
      OK(vkCreateHeadlessSurfaceEXT(instance, &si, nullptr, &surface));
#endif
    }
#undef LOAD
    uint32_t count = 0;
    OK(vkEnumeratePhysicalDevices(instance, &count, nullptr));
    if (!count)
      throw Unavailable("No Vulkan physical device");
    std::vector<VkPhysicalDevice> devices(count);
    OK(vkEnumeratePhysicalDevices(instance, &count, devices.data()));
    int best = -1;
    for (auto candidate : devices) {
      VkPhysicalDeviceProperties properties{};
      vkGetPhysicalDeviceProperties(candidate, &properties);
      if (properties.apiVersion < VK_API_VERSION_1_1)
        continue;
      if (surface) {
        uint32_t n = 0;
        OK(vkEnumerateDeviceExtensionProperties(candidate, nullptr, &n,
                                                nullptr));
        std::vector<VkExtensionProperties> ex(n);
        OK(vkEnumerateDeviceExtensionProperties(candidate, nullptr, &n,
                                                ex.data()));
        if (std::none_of(ex.begin(), ex.end(), [](const auto &e) {
              return !std::strcmp(e.extensionName,
                                  VK_KHR_SWAPCHAIN_EXTENSION_NAME);
            }))
          continue;
      }
      uint32_t n = 0;
      vkGetPhysicalDeviceQueueFamilyProperties(candidate, &n, nullptr);
      std::vector<VkQueueFamilyProperties> families(n);
      vkGetPhysicalDeviceQueueFamilyProperties(candidate, &n, families.data());
      for (uint32_t i = 0; i < n; i++)
        if (families[i].queueCount &&
            (families[i].queueFlags & VK_QUEUE_GRAPHICS_BIT)) {
          VkBool32 present = VK_TRUE;
          if (surface)
            OK(vkGetPhysicalDeviceSurfaceSupportKHR(candidate, i, surface,
                                                    &present));
          if (!present)
            continue;
          int score =
              properties.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ? 3
              : properties.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
                  ? 2
                  : 1;
          if (score > best) {
            best = score;
            physical = candidate;
            family = i;
            adapter = properties.deviceName;
            api_version = properties.apiVersion;
            device_type = properties.deviceType;
          }
          break;
        }
    }
    if (!physical)
      throw Unavailable("No suitable Vulkan graphics/present queue");
    vkGetPhysicalDeviceMemoryProperties(physical, &memory);
    for (auto candidate : {VK_FORMAT_D32_SFLOAT_S8_UINT, VK_FORMAT_D24_UNORM_S8_UINT, VK_FORMAT_D32_SFLOAT, VK_FORMAT_D16_UNORM}) {
      VkFormatProperties features{};
      vkGetPhysicalDeviceFormatProperties(physical, candidate, &features);
      if (features.optimalTilingFeatures &
          VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT) {
        depth_format = candidate;
        depth_has_stencil = candidate == VK_FORMAT_D32_SFLOAT_S8_UINT || candidate == VK_FORMAT_D24_UNORM_S8_UINT;
        break;
      }
    }
    if (depth_format == VK_FORMAT_UNDEFINED)
      throw Unavailable("No supported Vulkan depth format");
    float priority = 1;
    VkDeviceQueueCreateInfo qc{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qc.queueFamilyIndex = family;
    qc.queueCount = 1;
    qc.pQueuePriorities = &priority;
    const char *swap = VK_KHR_SWAPCHAIN_EXTENSION_NAME;
    VkDeviceCreateInfo dev{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    dev.queueCreateInfoCount = 1;
    dev.pQueueCreateInfos = &qc;
    VkPhysicalDeviceFeatures supported_features{};
    vkGetPhysicalDeviceFeatures(physical, &supported_features);
    VkPhysicalDeviceFeatures enabled_features{};
    enabled_features.independentBlend = supported_features.independentBlend;
    independent_blend = enabled_features.independentBlend != 0;
    enabled_features.depthClamp = supported_features.depthClamp;
    depth_clamp_supported = enabled_features.depthClamp != 0;
    enabled_features.textureCompressionBC =
        supported_features.textureCompressionBC;
    bc_supported = enabled_features.textureCompressionBC != 0;
    if (!bc_supported)
      std::fprintf(stderr, "[vulkan] BC texture compression unavailable -- using software BC1/BC2/BC3 -> RGBA8 decode\n");
    dev.pEnabledFeatures = &enabled_features;
    if (surface) {
      dev.enabledExtensionCount = 1;
      dev.ppEnabledExtensionNames = &swap;
    }
    OK(vkCreateDevice(physical, &dev, nullptr, &device));
#define LOAD(name) loadDevice(name, #name);
    DEVICE_FUNCTIONS(LOAD)
    TEXTURE_FUNCTIONS(LOAD)
    if (surface) {
      SWAP_FUNCTIONS(LOAD)
    }
#ifdef __ANDROID__
    LOAD(vkCreateQueryPool) LOAD(vkDestroyQueryPool) LOAD(vkCmdResetQueryPool) LOAD(vkCmdWriteTimestamp) LOAD(vkGetQueryPoolResults)
#endif
#undef LOAD
    vkGetDeviceQueue(device, family, 0, &queue);
#ifdef __ANDROID__
    {
      std::vector<char> blob;
      std::ifstream in("vulkan-pipeline-cache.bin", std::ios::binary);
      if (in)
        blob.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
      VkPipelineCacheCreateInfo ci{VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};
      ci.initialDataSize = blob.size();
      ci.pInitialData = blob.empty() ? nullptr : blob.data();
      if (vkCreatePipelineCache(device, &ci, nullptr, &pipeline_cache) != VK_SUCCESS) {
        pipeline_cache = VK_NULL_HANDLE; // a stale / foreign blob: start empty
        ci.initialDataSize = 0;
        ci.pInitialData = nullptr;
        if (vkCreatePipelineCache(device, &ci, nullptr, &pipeline_cache) != VK_SUCCESS)
          pipeline_cache = VK_NULL_HANDLE;
      }
      fprintf(stderr, "[vulkan] pipeline cache: loaded %zu bytes from disk\n", blob.size());
    }
#endif
    VkCommandPoolCreateInfo pc{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    pc.queueFamilyIndex = family;
    pc.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    OK(vkCreateCommandPool(device, &pc, nullptr, &pool));
    VkCommandBufferAllocateInfo ac{
        VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    ac.commandPool = pool;
    ac.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    ac.commandBufferCount = 1;
    OK(vkAllocateCommandBuffers(device, &ac, &cmd));
    VkFenceCreateInfo fc{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    fc.flags = VK_FENCE_CREATE_SIGNALED_BIT;
    OK(vkCreateFence(device, &fc, nullptr, &fence));
    if (surface) {
      VkSemaphoreCreateInfo sc{VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
      OK(vkCreateSemaphore(device, &sc, nullptr, &acquire));
#ifdef D2_TWO_FRAMES
      OK(vkAllocateCommandBuffers(device, &ac, &other_frame.cmd));
      OK(vkCreateFence(device, &fc, nullptr, &other_frame.fence));
      OK(vkCreateSemaphore(device, &sc, nullptr, &other_frame.acquire));
#endif
    }
    VkDescriptorSetLayoutBinding binding{};
    binding.binding = 0;
    binding.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    binding.descriptorCount = 1;
    binding.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
    VkDescriptorSetLayoutCreateInfo dl{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    dl.bindingCount = 1;
    dl.pBindings = &binding;
    OK(vkCreateDescriptorSetLayout(device, &dl, nullptr, &texture_layout));
    VkDescriptorPoolSize size{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1};
    VkDescriptorPoolCreateInfo dp{
        VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dp.maxSets = 1;
    dp.poolSizeCount = 1;
    dp.pPoolSizes = &size;
    OK(vkCreateDescriptorPool(device, &dp, nullptr, &descriptor_pool));
    VkDescriptorSetAllocateInfo da{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    da.descriptorPool = descriptor_pool;
    da.descriptorSetCount = 1;
    da.pSetLayouts = &texture_layout;
    OK(vkAllocateDescriptorSets(device, &da, &texture_set));
    VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
    si.magFilter = si.minFilter = VK_FILTER_NEAREST;
    si.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
    si.addressModeU = si.addressModeV = si.addressModeW =
        VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    OK(vkCreateSampler(device, &si, nullptr, &sampler));
    const uint8_t white[] = {255, 255, 255, 255};
    uploadTexture(16, 1, 1, white);
    uploadTexture(0, 1, 1, white);
  }
  // Called only after the upload/draw fence or device idle has completed.
  void releaseTexture(Texture &t) {
    if (t.view)
      vkDestroyImageView(device, t.view, nullptr);
    if (t.image)
      vkDestroyImage(device, t.image, nullptr);
    if (t.memory)
      vkFreeMemory(device, t.memory, nullptr);
    if (staging)
      vkDestroyBuffer(device, staging, nullptr);
    if (staging_memory)
      vkFreeMemory(device, staging_memory, nullptr);
    t = {};
    staging = VK_NULL_HANDLE;
    staging_memory = VK_NULL_HANDLE;
  }
  void setTextureUnit(uint32_t unit, uint32_t w, uint32_t h,
                      std::span<const uint8_t> rgba) {
    if (unit >= 16)
      throw std::runtime_error("Invalid fragment texture unit");
    uploadTexture(unit, w, h, rgba);
  }
  static void decodeBcColor(const uint8_t *blk, bool force4, uint8_t pal[4][4]) {
    uint16_t c0 = uint16_t(blk[0] | (blk[1] << 8));
    uint16_t c1 = uint16_t(blk[2] | (blk[3] << 8));
    auto exp565 = [](uint16_t c, uint8_t out[4]) {
      uint8_t r = uint8_t((c >> 11) & 31u);
      uint8_t g = uint8_t((c >> 5) & 63u);
      uint8_t b = uint8_t(c & 31u);
      out[0] = uint8_t((r << 3) | (r >> 2));
      out[1] = uint8_t((g << 2) | (g >> 4));
      out[2] = uint8_t((b << 3) | (b >> 2));
      out[3] = 255;
    };
    exp565(c0, pal[0]);
    exp565(c1, pal[1]);
    if (force4 || c0 > c1) {
      for (int i = 0; i < 3; ++i) {
        pal[2][i] = uint8_t((2 * pal[0][i] + pal[1][i] + 1) / 3);
        pal[3][i] = uint8_t((pal[0][i] + 2 * pal[1][i] + 1) / 3);
      }
      pal[2][3] = pal[3][3] = 255;
    } else {
      for (int i = 0; i < 3; ++i)
        pal[2][i] = uint8_t((pal[0][i] + pal[1][i]) >> 1);
      pal[2][3] = 255;
      pal[3][0] = pal[3][1] = pal[3][2] = pal[3][3] = 0;
    }
  }
  static std::vector<uint8_t> decodeBcToRgba(uint32_t w, uint32_t h,
                                             uint32_t bc_format,
                                             std::span<const uint8_t> src) {
    std::vector<uint8_t> out(size_t(w) * h * 4, 0);
    const uint32_t bx_count = (w + 3u) / 4u;
    const uint32_t by_count = (h + 3u) / 4u;
    const size_t blk_sz = bc_format == 1 ? 8u : 16u;
    for (uint32_t by = 0; by < by_count; ++by) {
      for (uint32_t bx = 0; bx < bx_count; ++bx) {
        const uint8_t *blk = src.data() + (size_t(by) * bx_count + bx) * blk_sz;
        uint8_t pal[4][4];
        const uint8_t *cblk = bc_format == 1 ? blk : (blk + 8);
        decodeBcColor(cblk, bc_format != 1, pal);
        uint32_t cidx = uint32_t(cblk[4]) | (uint32_t(cblk[5]) << 8) |
                        (uint32_t(cblk[6]) << 16) | (uint32_t(cblk[7]) << 24);
        uint8_t alphas[8]{};
        uint64_t aidx = 0;
        if (bc_format == 3) {
          alphas[0] = blk[0];
          alphas[1] = blk[1];
          if (alphas[0] > alphas[1]) {
            for (int k = 1; k <= 6; ++k)
              alphas[k + 1] = uint8_t(((7 - k) * alphas[0] + k * alphas[1] + 3) / 7);
          } else {
            for (int k = 1; k <= 4; ++k)
              alphas[k + 1] = uint8_t(((5 - k) * alphas[0] + k * alphas[1] + 2) / 5);
            alphas[6] = 0;
            alphas[7] = 255;
          }
          for (int k = 0; k < 6; ++k) aidx |= uint64_t(blk[2 + k]) << (8 * k);
        }
        for (uint32_t py = 0; py < 4; ++py) {
          const uint32_t y = by * 4u + py;
          if (y >= h) continue;
          uint8_t *row = out.data() + size_t(y) * w * 4;
          for (uint32_t px = 0; px < 4; ++px) {
            const uint32_t x = bx * 4u + px;
            const uint32_t pi = py * 4u + px;
            const uint32_t ci = (cidx >> (2u * pi)) & 3u;
            if (x >= w) continue;
            uint8_t *dst = row + size_t(x) * 4;
            dst[0] = pal[ci][0];
            dst[1] = pal[ci][1];
            dst[2] = pal[ci][2];
            if (bc_format == 1) {
              dst[3] = pal[ci][3];
            } else if (bc_format == 2) {
              uint8_t nib = uint8_t((blk[pi >> 1] >> ((pi & 1u) * 4u)) & 0x0fu);
              dst[3] = uint8_t(nib * 17u);
            } else {
              dst[3] = alphas[(aidx >> (3u * pi)) & 7u];
            }
          }
        }
      }
    }
    return out;
  }
  void uploadTexture(uint32_t unit, uint32_t w, uint32_t h,
                     std::span<const uint8_t> rgba, uint32_t bc_format = 0,
                     uint32_t mapping = 0x688) {
    size_t expected = bc_format ? size_t((w + 3) / 4) * ((h + 3) / 4) *
                                      (bc_format == 1 ? 8 : 16)
                                : size_t(w) * h * 4;
    if (bc_format > 3)
      throw std::runtime_error("Unsupported BC texture format");
    if (!device || !texture_set || !w || !h || w > 4096 || h > 4096 ||
        rgba.size() != expected)
      throw std::runtime_error("Invalid or oversized texture payload");
    std::vector<uint8_t> decoded_bc;
    if (bc_format && !bc_supported) {
      decoded_bc = decodeBcToRgba(w, h, bc_format, rgba);
      rgba = decoded_bc;
      bc_format = 0;
    }
    for (unsigned c = 0; c < 4; ++c)
      if (((mapping >> (3 * c)) & 7) > 5)
        throw std::runtime_error("Invalid texture component mapping");
    if (mapping & ~0xfffu)
      throw std::runtime_error("Unknown texture mapping bits");
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    texture_ready = false;
    auto &t = textures.at(unit);
    releaseTexture(t);
    VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bc.size = rgba.size();
    bc.usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT;
    OK(vkCreateBuffer(device, &bc, nullptr, &staging));
    VkMemoryRequirements req{};
    vkGetBufferMemoryRequirements(device, staging, &req);
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    ai.allocationSize = req.size;
    ai.memoryTypeIndex =
        memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
    OK(vkAllocateMemory(device, &ai, nullptr, &staging_memory));
    OK(vkBindBufferMemory(device, staging, staging_memory, 0));
    void *mapped = nullptr;
    OK(vkMapMemory(device, staging_memory, 0, VK_WHOLE_SIZE, 0, &mapped));
    std::memcpy(mapped, rgba.data(), rgba.size());
    VkMappedMemoryRange range{VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE};
    range.memory = staging_memory;
    range.size = VK_WHOLE_SIZE;
    auto flush = vkFlushMappedMemoryRanges(device, 1, &range);
    vkUnmapMemory(device, staging_memory);
    check(flush, "Texture flush");
    VkImageCreateInfo ic{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    ic.imageType = VK_IMAGE_TYPE_2D;
    ic.format = bc_format == 1   ? VK_FORMAT_BC1_RGBA_UNORM_BLOCK
                : bc_format == 2 ? VK_FORMAT_BC2_UNORM_BLOCK
                : bc_format == 3 ? VK_FORMAT_BC3_UNORM_BLOCK
                                 : VK_FORMAT_R8G8B8A8_UNORM;
    ic.extent = {w, h, 1};
    ic.mipLevels = ic.arrayLayers = 1;
    ic.samples = VK_SAMPLE_COUNT_1_BIT;
    ic.tiling = VK_IMAGE_TILING_OPTIMAL;
    ic.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
    OK(vkCreateImage(device, &ic, nullptr, &t.image));
    vkGetImageMemoryRequirements(device, t.image, &req);
    ai.allocationSize = req.size;
    ai.memoryTypeIndex =
        memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    OK(vkAllocateMemory(device, &ai, nullptr, &t.memory));
    OK(vkBindImageMemory(device, t.image, t.memory, 0));
    VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
    vi.image = t.image;
    vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
    vi.format = ic.format;
    const VkComponentSwizzle selectors[] = {
        VK_COMPONENT_SWIZZLE_R,    VK_COMPONENT_SWIZZLE_G,
        VK_COMPONENT_SWIZZLE_B,    VK_COMPONENT_SWIZZLE_A,
        VK_COMPONENT_SWIZZLE_ZERO, VK_COMPONENT_SWIZZLE_ONE};
    vi.components = {selectors[mapping & 7], selectors[(mapping >> 3) & 7],
                     selectors[(mapping >> 6) & 7],
                     selectors[(mapping >> 9) & 7]};
    vi.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    OK(vkCreateImageView(device, &vi, nullptr, &t.view));
    OK(vkResetCommandBuffer(cmd, 0));
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    OK(vkBeginCommandBuffer(cmd, &begin));
    VkImageMemoryBarrier barrier{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
    barrier.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    barrier.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    barrier.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    barrier.srcQueueFamilyIndex = barrier.dstQueueFamilyIndex =
        VK_QUEUE_FAMILY_IGNORED;
    barrier.image = t.image;
    barrier.subresourceRange = vi.subresourceRange;
    vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                         VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0,
                         nullptr, 1, &barrier);
    VkBufferImageCopy copy{};
    copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
    copy.imageExtent = {w, h, 1};
    vkCmdCopyBufferToImage(cmd, staging, t.image,
                           VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &copy);
    barrier.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    barrier.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
    barrier.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
    vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT,
                         VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, 0, 0, nullptr,
                         0, nullptr, 1, &barrier);
    OK(vkEndCommandBuffer(cmd));
    OK(vkResetFences(device, 1, &fence));
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &cmd;
    OK(vkQueueSubmit(queue, 1, &submit, fence));
    // Retain upload resources on timeout; close() waits device idle before
    // release.
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    VkDescriptorImageInfo image{sampler, t.view,
                                VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet write{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
    write.dstSet = texture_set;
    write.dstBinding = 0;
    write.descriptorCount = 1;
    write.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    write.pImageInfo = &image;
    if (unit == 0)
      vkUpdateDescriptorSets(device, 1, &write, 0, nullptr);
    if (rsx_pool)
      updateRsxTextures();
    vkDestroyBuffer(device, staging, nullptr);
    vkFreeMemory(device, staging_memory, nullptr);
    staging = VK_NULL_HANDLE;
    staging_memory = VK_NULL_HANDLE;
    texture_ready = true;
  }
  void updateRsxTextures() {
    std::array<VkDescriptorImageInfo, 16> images{}, samplers{};
    for (size_t i = 0; i < 16; i++) {
      images[i].imageView =
          textures[i].view ? textures[i].view : textures[16].view;
      images[i].imageLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
      samplers[i].sampler = unit_samplers[i] ? unit_samplers[i] : sampler;
    }
    VkWriteDescriptorSet writes[2]{};
    for (auto &w : writes) {
      w.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
      w.descriptorCount = 16;
    }
    writes[0].dstBinding = 32;
    writes[0].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
    writes[0].pImageInfo = images.data();
    writes[1].dstBinding = 64;
    writes[1].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLER;
    writes[1].pImageInfo = samplers.data();
    for (auto &state : constant_states) {
      if (!state.sets[1])
        continue;
      for (auto &write : writes)
        write.dstSet = state.sets[1];
      vkUpdateDescriptorSets(device, 2, writes, 0, nullptr);
    }
  }

  // ---- Draw-list resources: persistent textures, per-frame constant blocks
  // and per-draw descriptor sets. Everything per-frame is reset after the
  // previous submission's fence has signalled (beginFrameResources). ----
  struct FrameTexture {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
    uint32_t width = 0, height = 0, bc_format = 0, sampler_index = 0;
    VkDeviceSize upload_offset = 0;
    bool alive = false, pending = false;
  };
  struct FrameBlock {
    VkDeviceSize offset = 0;
    uint32_t bytes = 0;
    bool fragment = false;
  };
  static constexpr VkDeviceSize kArenaSize = 16u << 20,
                                kUploadSize = 64u << 20, kVsSlot = 8448,
                                kFpSlot = 16384;
  std::vector<FrameTexture> frame_textures;
  std::vector<uint32_t> free_texture_slots, pending_uploads;
  // Destroyed textures and their slots, with the last submission that may use them.
  struct DeadTexture {
    FrameTexture texture;
    uint32_t slot = 0;
    uint64_t last_use = 0;
  };
  std::vector<DeadTexture> dead_textures;
  std::array<VkSampler, 4> frame_samplers{};
  VkDescriptorPool frame_pool = VK_NULL_HANDLE;
  VkBuffer arena = VK_NULL_HANDLE, upload = VK_NULL_HANDLE;
  VkDeviceMemory arena_memory = VK_NULL_HANDLE, upload_memory = VK_NULL_HANDLE;
  uint8_t *arena_mapped = nullptr, *upload_mapped = nullptr;
  std::vector<uint8_t> arena_shadow; // CPU copy: never read back from mapped GPU memory
  bool arena_coherent = true, upload_coherent = true;
  VkDeviceSize arena_used = 0, upload_used = 0;
  std::vector<FrameBlock> frame_blocks;
  std::unordered_map<uint64_t, std::vector<uint32_t>> frame_block_index;
  std::map<uint32_t, VkDescriptorSet> frame_vs_sets;
  std::map<std::array<uint32_t, 17>, VkDescriptorSet> frame_fp_sets;
  bool frame_open = false;
  // Time the host thread spent blocked (ms, since the last takeWaitStats): fence in uploadGeometry, fence at the start of
  // draw, vkAcquireNextImageKHR and vkQueuePresentKHR.
  double stat_fence_upload = 0, stat_fence_draw = 0, stat_acquire = 0, stat_present = 0;
  static double stat_now() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
  }
  // What one frame owns until its fence signals. The members of the same name are those of the frame being built; with two
  // frames in flight, nextFrame() exchanges them for the other set after each submission.
  uint64_t submitted = 0, finished_frames = 0; // frames sent to the queue / known to be complete
  uint64_t frame_serial = 0;                   // the submission `fence` belongs to
#ifdef D2_TWO_FRAMES
  struct FrameSlot {
    VkCommandBuffer cmd = VK_NULL_HANDLE;
    VkFence fence = VK_NULL_HANDLE;
    VkSemaphore acquire = VK_NULL_HANDLE;
    VkBuffer geo_buf = VK_NULL_HANDLE, arena = VK_NULL_HANDLE, upload = VK_NULL_HANDLE;
    VkDeviceMemory geo_mem = VK_NULL_HANDLE, arena_memory = VK_NULL_HANDLE, upload_memory = VK_NULL_HANDLE;
    void *geo_map = nullptr;
    VkDeviceSize geo_cap = 0;
    uint8_t *arena_mapped = nullptr, *upload_mapped = nullptr;
    bool geo_coherent = false, arena_coherent = true, upload_coherent = true;
    VkDescriptorPool frame_pool = VK_NULL_HANDLE;
    uint64_t serial = 0;
#ifdef __ANDROID__
    VkQueryPool time_pool = VK_NULL_HANDLE;
    bool time_written = false;
#endif
  } other_frame;
  void nextFrame() {
    auto &o = other_frame;
    std::swap(cmd, o.cmd); std::swap(fence, o.fence); std::swap(acquire, o.acquire);
    std::swap(geo_buf, o.geo_buf); std::swap(geo_mem, o.geo_mem); std::swap(geo_map, o.geo_map);
    std::swap(geo_cap, o.geo_cap); std::swap(geo_coherent, o.geo_coherent);
    std::swap(arena, o.arena); std::swap(arena_memory, o.arena_memory); std::swap(arena_mapped, o.arena_mapped);
    std::swap(arena_coherent, o.arena_coherent);
    std::swap(upload, o.upload); std::swap(upload_memory, o.upload_memory); std::swap(upload_mapped, o.upload_mapped);
    std::swap(upload_coherent, o.upload_coherent);
    std::swap(frame_pool, o.frame_pool); std::swap(frame_serial, o.serial);
#ifdef __ANDROID__
    std::swap(time_pool, o.time_pool); std::swap(time_written, o.time_written);
#endif
    geometry = VK_NULL_HANDLE; // the buffer of the frame just sent: uploadGeometry() sets the next one
    geometry_memory = VK_NULL_HANDLE;
    vertex_count = index_count = 0;
  }
#endif
  double stat_begin = 0;     // fence wait before the first draw of a frame can be recorded
  double gpu_ms = -1;        // last finished frame, measured with two timestamps (diagnostic mode only)
#ifdef __ANDROID__
  VkQueryPool time_pool = VK_NULL_HANDLE;
  bool time_wanted = false, time_written = false;
  double time_period = 0;    // ns per tick; 0 = this queue has no timestamps
  uint64_t time_mask = ~0ull, time_last_end = 0;
  void setGpuTimingValue(bool on) {
    time_wanted = on;
    if (!on) gpu_ms = -1;
  }
  void makeTimePool() {
    if (time_pool || !device) return;
    VkPhysicalDeviceProperties p{};
    vkGetPhysicalDeviceProperties(physical, &p);
    uint32_t n = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &n, nullptr);
    std::vector<VkQueueFamilyProperties> families(n);
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &n, families.data());
    const uint32_t bits = family < n ? families[family].timestampValidBits : 0;
    if (!bits || p.limits.timestampPeriod <= 0) return;
    time_mask = bits >= 64 ? ~0ull : (1ull << bits) - 1;
    VkQueryPoolCreateInfo qi{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
    qi.queryType = VK_QUERY_TYPE_TIMESTAMP;
    qi.queryCount = 2;
    if (vkCreateQueryPool(device, &qi, nullptr, &time_pool) != VK_SUCCESS) { time_pool = VK_NULL_HANDLE; return; }
    time_period = p.limits.timestampPeriod;
  }
  // The fence of the frame that wrote the timestamps has been waited for: read them without blocking.
  void readGpuTime() {
    if (!time_written || !time_pool) return;
    time_written = false;
    uint64_t t[2] = {};
    if (vkGetQueryPoolResults(device, time_pool, 0, 2, sizeof t, t, sizeof t[0], VK_QUERY_RESULT_64_BIT) == VK_SUCCESS)
    {
      // With two frames in flight this one may have been queued behind the previous: count from where that one ended.
      const uint64_t whole = (t[1] - t[0]) & time_mask, own = (t[1] - time_last_end) & time_mask;
      gpu_ms = double(time_last_end ? std::min(whole, own) : whole) * time_period / 1e6;
      time_last_end = t[1];
    }
  }
#endif
  void makeHostBuffer(VkDeviceSize size, VkBufferUsageFlags usage,
                      VkBuffer &buffer, VkDeviceMemory &mem, uint8_t *&mapped,
                      bool &coherent) {
    VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bc.size = size;
    bc.usage = usage;
    OK(vkCreateBuffer(device, &bc, nullptr, &buffer));
    VkMemoryRequirements req{};
    vkGetBufferMemoryRequirements(device, buffer, &req);
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    ai.allocationSize = req.size;
    coherent = true;
    try {
      ai.memoryTypeIndex =
          memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
                                             VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    } catch (const std::runtime_error &) {
      coherent = false;
      ai.memoryTypeIndex =
          memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
    }
    OK(vkAllocateMemory(device, &ai, nullptr, &mem));
    OK(vkBindBufferMemory(device, buffer, mem, 0));
    void *p = nullptr;
    OK(vkMapMemory(device, mem, 0, VK_WHOLE_SIZE, 0, &p));
    mapped = static_cast<uint8_t *>(p);
  }
  void flushHost(VkDeviceMemory m, bool coherent, VkDeviceSize used) {
    if (coherent || !used)
      return;
    VkMappedMemoryRange r{VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE};
    r.memory = m;
    r.size = VK_WHOLE_SIZE;
    check(vkFlushMappedMemoryRanges(device, 1, &r), "Frame resource flush");
  }
  void createFrameResources() {
    if (frame_pool)
      return;
    makeHostBuffer(kArenaSize, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, arena,
                   arena_memory, arena_mapped, arena_coherent);
    makeHostBuffer(kUploadSize, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, upload,
                   upload_memory, upload_mapped, upload_coherent);
    VkDescriptorPoolSize sizes[] = {{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 8192},
                                    {VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 16 * 4096},
                                    {VK_DESCRIPTOR_TYPE_SAMPLER, 16 * 4096}};
    VkDescriptorPoolCreateInfo dp{
        VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dp.maxSets = 8192;
    dp.poolSizeCount = 3;
    dp.pPoolSizes = sizes;
    OK(vkCreateDescriptorPool(device, &dp, nullptr, &frame_pool));
    for (unsigned i = 0; i < 4 && !frame_samplers[i]; i++) {   // shared by every frame
      VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
      si.magFilter = si.minFilter =
          (i & 1) ? VK_FILTER_LINEAR : VK_FILTER_NEAREST;
      si.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
      si.addressModeU = si.addressModeV = si.addressModeW =
          (i & 2) ? VK_SAMPLER_ADDRESS_MODE_REPEAT
                  : VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
      OK(vkCreateSampler(device, &si, nullptr, &frame_samplers[i]));
    }
  }
  void releaseFrameTexture(FrameTexture &t) {
    if (t.view)
      vkDestroyImageView(device, t.view, nullptr);
    if (t.image)
      vkDestroyImage(device, t.image, nullptr);
    if (t.memory)
      vkFreeMemory(device, t.memory, nullptr);
    t = {};
  }
  void releaseFrameResources() {
    for (auto &t : frame_textures)
      releaseFrameTexture(t);
    for (auto &d : dead_textures)
      releaseFrameTexture(d.texture);
    frame_textures.clear();
    dead_textures.clear();
    free_texture_slots.clear();
    for (auto s : frame_samplers)
      if (s)
        vkDestroySampler(device, s, nullptr);
    if (frame_pool)
      vkDestroyDescriptorPool(device, frame_pool, nullptr);
    if (arena)
      vkDestroyBuffer(device, arena, nullptr);
    if (arena_memory)
      vkFreeMemory(device, arena_memory, nullptr);
    if (upload)
      vkDestroyBuffer(device, upload, nullptr);
    if (upload_memory)
      vkFreeMemory(device, upload_memory, nullptr);
    frame_samplers = {};
    frame_pool = VK_NULL_HANDLE;
    arena = upload = VK_NULL_HANDLE;
    arena_memory = upload_memory = VK_NULL_HANDLE;
  }
  // Waits for the previous submission, then recycles all per-frame resources.
  void beginFrameResources() {
    if (!device || !rsxMode() || !pass)
      throw std::runtime_error("Draw-list resources require an RSX target");
    if (frame_open)
      return;
    {
      const double t0 = stat_now();
      OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
      stat_begin += stat_now() - t0;
    }
    createFrameResources();
    OK(vkResetDescriptorPool(device, frame_pool, 0));
    arena_used = upload_used = 0;
    frame_blocks.clear();
    frame_block_index.clear();
    frame_vs_sets.clear();
    frame_fp_sets.clear();
    finished_frames = std::max(finished_frames, frame_serial);
    std::erase_if(dead_textures, [&](DeadTexture &d) {
      if (d.last_use > finished_frames)
        return false;
      releaseFrameTexture(d.texture);
      free_texture_slots.push_back(d.slot);
      return true;
    });
    frame_open = true;
  }
  uint32_t frameBlock(std::span<const std::array<float, 4>> rows,
                      bool fragment) {
    if (fragment ? (rows.empty() || rows.size() > 1024) : rows.size() != 514)
      throw std::runtime_error("Invalid RSX constant buffer sizes");
    for (auto &row : rows)
      for (float v : row)
        if (!std::isfinite(v))
          throw std::runtime_error("Nonfinite RSX constant");
    beginFrameResources();
    uint64_t hash = 1469598103934665603ull ^ (fragment ? 0x9e3779b97f4a7c15ull : 0);
    auto bytes = std::as_bytes(rows);
    {
      // 8 bytes per step; block sizes are multiples of 16.
      const auto *w = reinterpret_cast<const unsigned char *>(bytes.data());
      size_t i = 0;
      for (; i + 8 <= bytes.size(); i += 8) {
        uint64_t x;
        std::memcpy(&x, w + i, 8);
        hash = (hash ^ x) * 1099511628211ull;
        hash ^= hash >> 29;
      }
      for (; i < bytes.size(); i++)
        hash = (hash ^ w[i]) * 1099511628211ull;
    }
    auto &bucket = frame_block_index[hash];
    for (auto id : bucket) {
      auto &b = frame_blocks[id];
      if (b.fragment == fragment && b.bytes == bytes.size() &&
          !std::memcmp(arena_shadow.data() + b.offset, bytes.data(), bytes.size()))
        return id;
    }
    VkDeviceSize slot = fragment ? kFpSlot : kVsSlot;
    if (arena_used + slot > kArenaSize)
      throw std::runtime_error("RSX frame constant arena exhausted");
    if (arena_shadow.size() < kArenaSize) arena_shadow.assign(size_t(kArenaSize), 0);
    std::memset(arena_mapped + arena_used, 0, slot);
    std::memset(arena_shadow.data() + arena_used, 0, slot);
    std::memcpy(arena_shadow.data() + arena_used, bytes.data(), bytes.size());
    std::memcpy(arena_mapped + arena_used, bytes.data(), bytes.size());
    frame_blocks.push_back({arena_used, uint32_t(bytes.size()), fragment});
    arena_used += slot;
    bucket.push_back(uint32_t(frame_blocks.size() - 1));
    return uint32_t(frame_blocks.size() - 1);
  }
  uint32_t createTexture(uint32_t w, uint32_t h, uint32_t bc_format,
                         uint32_t mapping, std::span<const uint8_t> data,
                         bool linear, bool wrap) {
    size_t expected = bc_format ? size_t((w + 3) / 4) * ((h + 3) / 4) *
                                      (bc_format == 1 ? 8 : 16)
                                : size_t(w) * h * 4;
    if (bc_format > 3)
      throw std::runtime_error("Unsupported BC texture format");
    if (!w || !h || w > 4096 || h > 4096 || data.size() != expected)
      throw std::runtime_error("Invalid or oversized texture payload");
    std::vector<uint8_t> decoded_bc;
    if (bc_format && !bc_supported) {
      decoded_bc = decodeBcToRgba(w, h, bc_format, data);
      data = decoded_bc;
      bc_format = 0;
    }
    for (unsigned k = 0; k < 4; ++k)
      if (((mapping >> (3 * k)) & 7) > 5)
        throw std::runtime_error("Invalid texture component mapping");
    if (mapping & ~0xfffu)
      throw std::runtime_error("Unknown texture mapping bits");
    beginFrameResources();
    VkDeviceSize offset = (upload_used + 15) & ~VkDeviceSize(15);
    if (offset + data.size() > kUploadSize)
      throw std::runtime_error("RSX texture upload arena exhausted");
    FrameTexture t;
    VkImageCreateInfo ic{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    ic.imageType = VK_IMAGE_TYPE_2D;
    ic.format = bc_format == 1   ? VK_FORMAT_BC1_RGBA_UNORM_BLOCK
                : bc_format == 2 ? VK_FORMAT_BC2_UNORM_BLOCK
                : bc_format == 3 ? VK_FORMAT_BC3_UNORM_BLOCK
                                 : VK_FORMAT_R8G8B8A8_UNORM;
    ic.extent = {w, h, 1};
    ic.mipLevels = ic.arrayLayers = 1;
    ic.samples = VK_SAMPLE_COUNT_1_BIT;
    ic.tiling = VK_IMAGE_TILING_OPTIMAL;
    ic.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
    OK(vkCreateImage(device, &ic, nullptr, &t.image));
    try {
      VkMemoryRequirements req{};
      vkGetImageMemoryRequirements(device, t.image, &req);
      VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
      ai.allocationSize = req.size;
      ai.memoryTypeIndex =
          memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
      OK(vkAllocateMemory(device, &ai, nullptr, &t.memory));
      OK(vkBindImageMemory(device, t.image, t.memory, 0));
      VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
      vi.image = t.image;
      vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
      vi.format = ic.format;
      const VkComponentSwizzle selectors[] = {
          VK_COMPONENT_SWIZZLE_R,    VK_COMPONENT_SWIZZLE_G,
          VK_COMPONENT_SWIZZLE_B,    VK_COMPONENT_SWIZZLE_A,
          VK_COMPONENT_SWIZZLE_ZERO, VK_COMPONENT_SWIZZLE_ONE};
      vi.components = {selectors[mapping & 7], selectors[(mapping >> 3) & 7],
                       selectors[(mapping >> 6) & 7],
                       selectors[(mapping >> 9) & 7]};
      vi.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
      OK(vkCreateImageView(device, &vi, nullptr, &t.view));
    } catch (...) {
      releaseFrameTexture(t);
      throw;
    }
    std::memcpy(upload_mapped + offset, data.data(), data.size());
    upload_used = offset + data.size();
    t.width = w;
    t.height = h;
    t.bc_format = bc_format;
    t.upload_offset = offset;
    t.sampler_index = (linear ? 1u : 0u) | (wrap ? 2u : 0u);
    t.alive = t.pending = true;
    uint32_t slot;
    if (!free_texture_slots.empty()) {
      slot = free_texture_slots.back();
      free_texture_slots.pop_back();
      frame_textures[slot] = t;
    } else {
      slot = uint32_t(frame_textures.size());
      frame_textures.push_back(t);
    }
    pending_uploads.push_back(slot + 1);
    return slot + 1;
  }
  void destroyTexture(uint32_t handle) {
    if (!handle || handle > frame_textures.size() ||
        !frame_textures[handle - 1].alive)
      throw std::runtime_error("Unknown RSX frame texture");
    auto &t = frame_textures[handle - 1];
    pending_uploads.erase(
        std::remove(pending_uploads.begin(), pending_uploads.end(), handle),
        pending_uploads.end());
    dead_textures.push_back({t, handle - 1, frame_open ? submitted + 1 : submitted});
    t = {};
  }
  void recordUploads() {
    for (auto handle : pending_uploads) {
      auto &t = frame_textures[handle - 1];
      VkImageMemoryBarrier barrier{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
      barrier.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
      barrier.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
      barrier.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
      barrier.srcQueueFamilyIndex = barrier.dstQueueFamilyIndex =
          VK_QUEUE_FAMILY_IGNORED;
      barrier.image = t.image;
      barrier.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
      vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                           VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0,
                           nullptr, 1, &barrier);
      VkBufferImageCopy copy{};
      copy.bufferOffset = t.upload_offset;
      copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
      copy.imageExtent = {t.width, t.height, 1};
      vkCmdCopyBufferToImage(cmd, upload, t.image,
                             VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &copy);
      barrier.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
      barrier.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
      barrier.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
      barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
      vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT,
                           VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, 0, 0, nullptr,
                           0, nullptr, 1, &barrier);
    }
  }
  VkDescriptorSet allocFrameSet(VkDescriptorSetLayout layout) {
    VkDescriptorSetAllocateInfo da{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    da.descriptorPool = frame_pool;
    da.descriptorSetCount = 1;
    da.pSetLayouts = &layout;
    VkDescriptorSet set = VK_NULL_HANDLE;
    OK(vkAllocateDescriptorSets(device, &da, &set));
    return set;
  }
  std::array<VkDescriptorSet, 2> acquireFrameSets(const DrawCommand &c) {
    VkDescriptorSet &vs = frame_vs_sets[c.vs_block];
    if (!vs) {
      vs = allocFrameSet(rsx_layouts[0]);
      VkDescriptorBufferInfo bi{arena, frame_blocks[c.vs_block].offset, 8224};
      VkWriteDescriptorSet w{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
      w.dstSet = vs;
      w.dstBinding = 0;
      w.descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
      w.descriptorCount = 1;
      w.pBufferInfo = &bi;
      vkUpdateDescriptorSets(device, 1, &w, 0, nullptr);
    }
    std::array<uint32_t, 17> key{};
    key[0] = c.fp_block;
    std::copy(c.textures.begin(), c.textures.end(), key.begin() + 1);
    VkDescriptorSet &fp = frame_fp_sets[key];
    if (!fp) {
      fp = allocFrameSet(rsx_layouts[1]);
      VkDescriptorBufferInfo bi{arena, frame_blocks[c.fp_block].offset, 16384};
      std::array<VkDescriptorImageInfo, 16> images{}, samplers{};
      for (size_t i = 0; i < 16; i++) {
        auto handle = c.textures[i];
        images[i].imageLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        // Same fixed per-unit samplers as the D3D12 backend's static
        // samplers: s0 point/clamp (font atlases), s1..s3 linear/wrap.
        samplers[i].sampler = i == 0   ? frame_samplers[0]
                              : i < 4  ? frame_samplers[3]
                                       : sampler;
        images[i].imageView =
            handle ? frame_textures[handle - 1].view : textures[16].view;
      }
      VkWriteDescriptorSet writes[3]{};
      for (auto &w : writes) {
        w.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        w.dstSet = fp;
      }
      writes[0].dstBinding = 1;
      writes[0].descriptorCount = 1;
      writes[0].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
      writes[0].pBufferInfo = &bi;
      writes[1].dstBinding = 32;
      writes[1].descriptorCount = 16;
      writes[1].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
      writes[1].pImageInfo = images.data();
      writes[2].dstBinding = 64;
      writes[2].descriptorCount = 16;
      writes[2].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLER;
      writes[2].pImageInfo = samplers.data();
      vkUpdateDescriptorSets(device, 3, writes, 0, nullptr);
    }
    return {vs, fp};
  }
  void setRsxProgram(std::span<const uint32_t> v, std::span<const uint32_t> f) {
    if (!device || pass || geometry || rsx_pool)
      throw std::runtime_error(
          "Install one RSX program before targets/geometry");
    auto program = checkedProgram(v, f);
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    VkDescriptorSetLayoutBinding vs{0, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 1,
                                    VK_SHADER_STAGE_VERTEX_BIT, nullptr};
    VkDescriptorSetLayoutBinding ps[] = {
        {1, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 1, VK_SHADER_STAGE_FRAGMENT_BIT,
         nullptr},
        {32, VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 16, VK_SHADER_STAGE_FRAGMENT_BIT,
         nullptr},
        {64, VK_DESCRIPTOR_TYPE_SAMPLER, 16, VK_SHADER_STAGE_FRAGMENT_BIT,
         nullptr}};
    VkDescriptorSetLayoutCreateInfo dl{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    dl.bindingCount = 1;
    dl.pBindings = &vs;
    OK(vkCreateDescriptorSetLayout(device, &dl, nullptr, &rsx_layouts[0]));
    dl.bindingCount = 3;
    dl.pBindings = ps;
    OK(vkCreateDescriptorSetLayout(device, &dl, nullptr, &rsx_layouts[1]));
    VkDescriptorPoolSize sizes[] = {{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 128},
                                    {VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 1024},
                                    {VK_DESCRIPTOR_TYPE_SAMPLER, 1024}};
    VkDescriptorPoolCreateInfo dp{
        VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dp.maxSets = 128;
    dp.poolSizeCount = 3;
    dp.pPoolSizes = sizes;
    OK(vkCreateDescriptorPool(device, &dp, nullptr, &rsx_pool));
    allocateConstants(); // Default state 0, intentionally not ready yet.
    programs.push_back(std::move(program));
  }
  Program checkedProgram(std::span<const uint32_t> v,
                         std::span<const uint32_t> f) {
    auto vs_contract = validateRsxModule(v, false);
    auto fp_contract = validateRsxModule(f, true);
    for (auto input : fp_contract.inputs)
      if (std::find(vs_contract.outputs.begin(), vs_contract.outputs.end(),
                    input) == vs_contract.outputs.end())
        throw std::runtime_error("RSX varying missing from vertex program");
    return {{v.begin(), v.end()},
            {f.begin(), f.end()},
            std::move(vs_contract),
            std::move(fp_contract),
            {},
            std::nullopt};
  }
  uint32_t addRsxProgram(std::span<const uint32_t> v,
                         std::span<const uint32_t> f) {
    if (!device || !rsxMode() || pass)
      throw std::runtime_error("Register RSX programs before target creation");
    auto program = checkedProgram(v, f);
    for (uint32_t i = 0; i < programs.size(); i++)
      if (programs[i].vertex == program.vertex &&
          programs[i].fragment == program.fragment)
        return i;
    if (programs.size() >= 32)
      throw std::runtime_error("RSX program limit reached");
    programs.push_back(std::move(program));
    return uint32_t(programs.size() - 1);
  }
  uint32_t acquireRsxPipeline(std::span<const uint32_t> v,
                              std::span<const uint32_t> f,
                              const RasterState &state) {
    if (!device || !rsxMode() || !pass)
      throw std::runtime_error(
          "Runtime RSX pipelines require an existing target");
    validateRasterState(state);
    // Exact words and explicit fields: no padding-dependent memcmp or hash-only
    // identity. Never destroy or modify a pipeline referenced by queued work.
    for (uint32_t i = 0; i < programs.size(); ++i) {
      const auto &p = programs[i];
      if (p.state && *p.state == state && p.vertex.size() == v.size() &&
          p.fragment.size() == f.size() &&
          std::equal(v.begin(), v.end(), p.vertex.begin()) &&
          std::equal(f.begin(), f.end(), p.fragment.begin())) {
        ++pipeline_cache_hits;
        return i;
      }
    }
    if (programs.size() >= 128)
      throw std::runtime_error("Runtime RSX pipeline cache limit reached");
    auto next = checkedProgram(v, f);
    for (auto output : next.fp_contract.outputs)
      if (output >= color_count && !state.discard_unbound_outputs)
        throw std::runtime_error("RSX shader output has no bound color target");
    next.state = state;
    // Reserve before creating Vulkan objects so a vector allocation failure
    // cannot orphan pipelines. Programs contain immutable value handles.
    programs.reserve(programs.size() + 1);
    try {
      makePipeline(&next);
    } catch (...) {
      for (auto p : next.pipelines)
        if (p)
          vkDestroyPipeline(device, p, nullptr);
      if (vert)
        vkDestroyShaderModule(device, vert, nullptr);
      if (frag)
        vkDestroyShaderModule(device, frag, nullptr);
      vert = frag = VK_NULL_HANDLE;
      throw;
    }
    programs.push_back(std::move(next));
    ++pipeline_cache_misses;
    savePipelineCache();
    return uint32_t(programs.size() - 1);
  }
  void savePipelineCache() {
#ifdef __ANDROID__
    if (!pipeline_cache)
      return;
    size_t size = 0;
    if (vkGetPipelineCacheData(device, pipeline_cache, &size, nullptr) != VK_SUCCESS || !size)
      return;
    std::vector<char> data(size);
    if (vkGetPipelineCacheData(device, pipeline_cache, &size, data.data()) != VK_SUCCESS)
      return;
    {
      std::ofstream out("vulkan-pipeline-cache.bin.tmp", std::ios::binary | std::ios::trunc);
      out.write(data.data(), std::streamsize(size));
      if (!out)
        return;
    }
    std::rename("vulkan-pipeline-cache.bin.tmp", "vulkan-pipeline-cache.bin");
#endif
  }
  uint32_t allocateConstants() {
    if (constant_states.size() >= 64)
      throw std::runtime_error("RSX constant snapshot limit reached");
    constant_states.emplace_back();
    auto &state = constant_states.back();
    VkDescriptorSetAllocateInfo da{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    da.descriptorPool = rsx_pool;
    da.descriptorSetCount = 2;
    da.pSetLayouts = rsx_layouts.data();
    OK(vkAllocateDescriptorSets(device, &da, state.sets.data()));
    for (unsigned i = 0; i < 2; i++) {
      VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
      bc.size = i ? 16384 : 8224;
      bc.usage = VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT;
      OK(vkCreateBuffer(device, &bc, nullptr, &state.uniforms[i].buffer));
      VkMemoryRequirements req{};
      vkGetBufferMemoryRequirements(device, state.uniforms[i].buffer, &req);
      VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
      ai.allocationSize = req.size;
      ai.memoryTypeIndex =
          memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
      OK(vkAllocateMemory(device, &ai, nullptr, &state.uniforms[i].memory));
      OK(vkBindBufferMemory(device, state.uniforms[i].buffer,
                            state.uniforms[i].memory, 0));
      VkDescriptorBufferInfo bi{state.uniforms[i].buffer, 0, bc.size};
      VkWriteDescriptorSet w{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
      w.dstSet = state.sets[i];
      w.dstBinding = i ? 1 : 0;
      w.descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
      w.descriptorCount = 1;
      w.pBufferInfo = &bi;
      vkUpdateDescriptorSets(device, 1, &w, 0, nullptr);
    }
    updateRsxTextures();
    return uint32_t(constant_states.size() - 1);
  }
  void validateConstants(std::span<const std::array<float, 4>> v,
                         std::span<const std::array<float, 4>> f) {
    if (!device || !rsxMode() || v.size() != 514 || f.empty() ||
        f.size() > 1024)
      throw std::runtime_error("Invalid RSX constant buffer sizes");
    for (auto rows : {v, f})
      for (auto &row : rows)
        for (float c : row)
          if (!std::isfinite(c))
            throw std::runtime_error("Nonfinite RSX constant");
  }
  void setRsxConstants(std::span<const std::array<float, 4>> v,
                       std::span<const std::array<float, 4>> f) {
    validateConstants(v, f);
    if (f.size_bytes() < programs[0].fp_contract.uniform_bytes)
      throw std::runtime_error(
          "FP constants shorter than default program layout");
    writeConstants(0, v, f);
  }
  uint32_t createRsxConstants(std::span<const std::array<float, 4>> v,
                              std::span<const std::array<float, 4>> f) {
    validateConstants(v, f);
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    auto handle = allocateConstants();
    writeConstants(handle, v, f);
    return handle;
  }
  void writeConstants(uint32_t handle, std::span<const std::array<float, 4>> v,
                      std::span<const std::array<float, 4>> f) {
    auto &state = constant_states.at(handle);
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    state.ready = false;
    for (unsigned i = 0; i < 2; i++) {
      auto rows = i ? f : v;
      void *mapped = nullptr;
      OK(vkMapMemory(device, state.uniforms[i].memory, 0, VK_WHOLE_SIZE, 0,
                     &mapped));
      std::memset(mapped, 0, i ? 16384 : 8224);
      std::memcpy(mapped, rows.data(), rows.size_bytes());
      VkMappedMemoryRange range{VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE};
      range.memory = state.uniforms[i].memory;
      range.size = VK_WHOLE_SIZE;
      auto result = vkFlushMappedMemoryRanges(device, 1, &range);
      vkUnmapMemory(device, state.uniforms[i].memory);
      check(result, "RSX constant buffer flush");
    }
    state.fragment_bytes = uint32_t(f.size_bytes());
    state.ready = true;
  }
  void validateRasterState(const RasterState &state) {
    if (!device || state.cull > 2 || state.color_mask > 15 ||
        state.depth_compare > 7 || (state.stencil_front >> 12) || (state.stencil_back >> 12) || uint32_t(state.src_color) > 10 ||
        uint32_t(state.dst_color) > 10 || uint32_t(state.src_alpha) > 10 ||
        uint32_t(state.dst_alpha) > 10 || uint32_t(state.color_op) > 4 ||
        uint32_t(state.alpha_op) > 4 ||
        (state.depth_clamp && !depth_clamp_supported))
      throw std::runtime_error(
          "Unsupported raster state or target already created");
  }
  void setRasterState(const RasterState &state) {
    if (pass)
      throw std::runtime_error("Target already created");
    validateRasterState(state);
    raster_state = state;
  }
  void replaceReplayPipeline(std::span<const uint32_t> v,
                             std::span<const uint32_t> f,
                             const RasterState &state) {
    if (!device || surface || !pass || programs.size() != 1 || color_count != 1)
      throw std::runtime_error(
          "Pipeline replacement requires sole-program offscreen replay");
    validateRasterState(state);
    auto next = checkedProgram(v, f);
    next.state = state;
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    auto previous = raster_state;
    raster_state = state;
    try {
      makePipeline(&next);
    } catch (...) {
      for (auto p : next.pipelines)
        if (p)
          vkDestroyPipeline(device, p, nullptr);
      if (vert)
        vkDestroyShaderModule(device, vert, nullptr);
      if (frag)
        vkDestroyShaderModule(device, frag, nullptr);
      vert = frag = VK_NULL_HANDLE;
      raster_state = previous;
      throw;
    }
    for (auto p : programs[0].pipelines)
      if (p)
        vkDestroyPipeline(device, p, nullptr);
    programs[0] = std::move(next);
  }
  void setSamplerUnit(uint32_t unit, bool linear, bool wrap) {
    if (!device || !rsxMode() || unit >= 16)
      throw std::runtime_error("Invalid RSX sampler unit");
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
    si.magFilter = si.minFilter = linear ? VK_FILTER_LINEAR : VK_FILTER_NEAREST;
    si.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
    si.addressModeU = si.addressModeV = si.addressModeW =
        wrap ? VK_SAMPLER_ADDRESS_MODE_REPEAT
             : VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    VkSampler next = VK_NULL_HANDLE;
    OK(vkCreateSampler(device, &si, nullptr, &next));
    auto previous = unit_samplers[unit];
    unit_samplers[unit] = next;
    updateRsxTextures();
    if (previous)
      vkDestroySampler(device, previous, nullptr);
  }
  void validateColorTargets(uint32_t count) {
    if (!count || count > 4)
      throw std::runtime_error("Color attachment count must be 1..4");
    if (count > 1 && !independent_blend)
      throw std::runtime_error("MRT requires independentBlend on this device");
    for (const auto &program : programs)
      for (auto output : program.fp_contract.outputs)
        if (output >= count &&
            !(program.state ? program.state->discard_unbound_outputs
                            : raster_state.discard_unbound_outputs))
          throw std::runtime_error(
              "RSX shader output has no bound color target");
  }
  void offscreen(uint32_t w, uint32_t h, uint32_t targets) {
    if (!device || owned_image || surface || !w || !h || w > 4096 || h > 4096)
      throw std::runtime_error("Invalid offscreen target request");
    validateColorTargets(
        targets); // Fail before allocating or mutating a target.
    color_count = targets;
    extent = {w, h};
    format = VK_FORMAT_R8G8B8A8_UNORM;
    VkImageCreateInfo ic{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    ic.imageType = VK_IMAGE_TYPE_2D;
    ic.format = format;
    ic.extent = {w, h, 1};
    ic.mipLevels = ic.arrayLayers = 1;
    ic.samples = VK_SAMPLE_COUNT_1_BIT;
    ic.tiling = VK_IMAGE_TILING_OPTIMAL;
    ic.usage =
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT;
    OK(vkCreateImage(device, &ic, nullptr, &owned_image));
    VkMemoryRequirements req{};
    vkGetImageMemoryRequirements(device, owned_image, &req);
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    ai.allocationSize = req.size;
    ai.memoryTypeIndex =
        memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    OK(vkAllocateMemory(device, &ai, nullptr, &image_memory));
    OK(vkBindImageMemory(device, owned_image, image_memory, 0));
    images.push_back(owned_image);
    for (uint32_t i = 1; i < color_count; i++) {
      extra_colors.emplace_back();
      auto &c = extra_colors.back();
      OK(vkCreateImage(device, &ic, nullptr, &c.image));
      vkGetImageMemoryRequirements(device, c.image, &req);
      ai.allocationSize = req.size;
      ai.memoryTypeIndex =
          memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
      OK(vkAllocateMemory(device, &ai, nullptr, &c.memory));
      OK(vkBindImageMemory(device, c.image, c.memory, 0));
      VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
      vi.image = c.image;
      vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
      vi.format = format;
      vi.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
      OK(vkCreateImageView(device, &vi, nullptr, &c.view));
    }
    VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bc.size = (VkDeviceSize)w * h * 4 * color_count;
    bc.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    OK(vkCreateBuffer(device, &bc, nullptr, &readback));
    vkGetBufferMemoryRequirements(device, readback, &req);
    ai.allocationSize = req.size;
    ai.memoryTypeIndex =
        memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
    OK(vkAllocateMemory(device, &ai, nullptr, &readback_memory));
    OK(vkBindBufferMemory(device, readback, readback_memory, 0));
    makeTargets();
  }
  bool resize(uint32_t w, uint32_t h, bool vsync) {
    if (!device || !surface)
      throw std::runtime_error("Resize requires a window surface");
    validateColorTargets(1); // Presentation currently binds only target 0.
    if (!w || !h)
      return false;
    OK(vkDeviceWaitIdle(device));
    releaseTargets();
    VkSurfaceCapabilitiesKHR caps{};
    OK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(physical, surface, &caps));
    if (!(caps.supportedUsageFlags & VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT))
      throw std::runtime_error("Surface cannot render color attachments");
    VkExtent2D current_extent = caps.currentExtent;
#ifdef D2_TWO_FRAMES
    // The app fixes the SurfaceView buffer to the Activity's (landscape) size, which is what the window reports: use that
    // size and an IDENTITY pre-transform instead of guessing from the panel rotation.
    fprintf(stderr, "[vulkan] surface caps: currentExtent=%ux%u transform=0x%x supported=0x%x window=%ux%u\n", caps.currentExtent.width,
          caps.currentExtent.height, (unsigned)caps.currentTransform, (unsigned)caps.supportedTransforms, w, h);
    current_extent = VkExtent2D{std::clamp(w, caps.minImageExtent.width, caps.maxImageExtent.width),
                                std::clamp(h, caps.minImageExtent.height, caps.maxImageExtent.height)};
#endif
    swap_extent = current_extent.width != UINT32_MAX
                      ? current_extent
                      : VkExtent2D{std::clamp(w, caps.minImageExtent.width,
                                              caps.maxImageExtent.width),
                                   std::clamp(h, caps.minImageExtent.height,
                                              caps.maxImageExtent.height)};
    if (!swap_extent.width || !swap_extent.height)
      return false;
    uint32_t count = 0;
    OK(vkGetPhysicalDeviceSurfaceFormatsKHR(physical, surface, &count,
                                            nullptr));
    if (!count)
      throw std::runtime_error("Surface formats unavailable");
    std::vector<VkSurfaceFormatKHR> formats(count);
    OK(vkGetPhysicalDeviceSurfaceFormatsKHR(physical, surface, &count,
                                            formats.data()));
    auto selected = formats[0];
    for (auto f : formats)
      if (f.format == VK_FORMAT_B8G8R8A8_UNORM &&
          f.colorSpace == VK_COLOR_SPACE_SRGB_NONLINEAR_KHR)
        selected = f;
    if (selected.format == VK_FORMAT_UNDEFINED)
      selected.format = VK_FORMAT_B8G8R8A8_UNORM;
    format = selected.format;
    // Internal resolution / post-processing: render the scene into a private image, then either run the post
    // pass (when its shaders were provided) or blit (linear) to the swapchain.
    scaled = false;
    extent = swap_extent;
    {
      float k = render_scale;
      const float longest = float(std::max(swap_extent.width, swap_extent.height)) * k;
      if (longest > 7680.f) k *= 7680.f / longest; // keep GPU memory reasonable
      const float display_aspect = float(swap_extent.width) / float(swap_extent.height);
      const bool aspect_mismatch = display_aspect < 1.75f || display_aspect > 1.80f;
      // The game's picture is 16:9. On any other shape the scene is rendered as 16:9 and draw() places it (fit, stretch or
      // fill). Rendering it at the screen's shape put the black bars inside the scene, and placing that added them again:
      // the picture came out squeezed on phones wider than 16:9 and on 4:3 handhelds.
      float base_w = float(swap_extent.width), base_h = float(swap_extent.height);
      if (aspect_mismatch) {
        const bool wide = display_aspect > 16.f / 9.f, cover = picture_fit == 2;
        if (wide != cover) base_w = base_h * 16.f / 9.f;
        else base_h = base_w * 9.f / 16.f;
      }
      const uint32_t sw = std::max(64u, uint32_t(base_w * k + 0.5f));
      const uint32_t sh = std::max(64u, uint32_t(base_h * k + 0.5f));
      const bool resized_scene = sw != swap_extent.width || sh != swap_extent.height;
      if (havePost()) {
        if (resized_scene || post_active || pixel_perfect || aspect_mismatch) {
          extent = {sw, sh};
          scaled = true;
        }
      } else if ((resized_scene || pixel_perfect || aspect_mismatch) && (caps.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_DST_BIT)) {
        VkFormatProperties fp{};
        vkGetPhysicalDeviceFormatProperties(physical, format, &fp);
        const VkFormatFeatureFlags need = VK_FORMAT_FEATURE_BLIT_SRC_BIT | VK_FORMAT_FEATURE_BLIT_DST_BIT |
                                          VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT;
        if ((fp.optimalTilingFeatures & need) == need) {
          extent = {sw, sh};
          scaled = true;
        }
      }
    }
    OK(vkGetPhysicalDeviceSurfacePresentModesKHR(physical, surface, &count,
                                                 nullptr));
    std::vector<VkPresentModeKHR> modes(count);
    OK(vkGetPhysicalDeviceSurfacePresentModesKHR(physical, surface, &count,
                                                 modes.data()));
    VkPresentModeKHR mode = VK_PRESENT_MODE_FIFO_KHR;
    if (!vsync) {
      if (std::find(modes.begin(), modes.end(), VK_PRESENT_MODE_MAILBOX_KHR) !=
          modes.end())
        mode = VK_PRESENT_MODE_MAILBOX_KHR;
      else if (std::find(modes.begin(), modes.end(),
                         VK_PRESENT_MODE_IMMEDIATE_KHR) != modes.end())
        mode = VK_PRESENT_MODE_IMMEDIATE_KHR;
    }
    present_mode = (uint32_t)mode;
    uint32_t images_count = caps.minImageCount + 1;
    if (caps.maxImageCount)
      images_count = std::min(images_count, caps.maxImageCount);
    VkCompositeAlphaFlagBitsKHR alpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR;
    if (!(caps.supportedCompositeAlpha & alpha)) {
      for (unsigned bit = 0; bit < 4; bit++)
        if (caps.supportedCompositeAlpha & (1u << bit)) {
          alpha = (VkCompositeAlphaFlagBitsKHR)(1u << bit);
          break;
        }
    }
    VkSwapchainCreateInfoKHR sc{VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR};
    sc.surface = surface;
    sc.minImageCount = images_count;
    sc.imageFormat = format;
    sc.imageColorSpace = selected.colorSpace;
    sc.imageExtent = swap_extent;
    sc.imageArrayLayers = 1;
    swap_can_copy = (caps.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_SRC_BIT) != 0;
    sc.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | (scaled && !havePost() ? VK_IMAGE_USAGE_TRANSFER_DST_BIT : 0) |
                    (swap_can_copy ? VK_IMAGE_USAGE_TRANSFER_SRC_BIT : 0);
    sc.imageSharingMode = VK_SHARING_MODE_EXCLUSIVE;
    sc.preTransform = caps.currentTransform;
#ifdef __ANDROID__
    if (caps.supportedTransforms & VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR)
      sc.preTransform = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR;
#endif
    sc.compositeAlpha = alpha;
    sc.presentMode = mode;
    sc.clipped = VK_TRUE;
    OK(vkCreateSwapchainKHR(device, &sc, nullptr, &swapchain));
    OK(vkGetSwapchainImagesKHR(device, swapchain, &count, nullptr));
    images.resize(count);
    OK(vkGetSwapchainImagesKHR(device, swapchain, &count, images.data()));
    makeTargets();
    dirty = false;
    return true;
  }
  void setParameters(const DrawParameters &value) {
    if (!std::isfinite(value.clear_depth) || value.clear_depth < 0 ||
        value.clear_depth > 1)
      throw std::runtime_error("Invalid clear depth");
    if (!std::isfinite(value.alpha_cutoff) || value.alpha_cutoff < -1 ||
        value.alpha_cutoff > 1)
      throw std::runtime_error("Invalid alpha cutoff");
    for (float c : value.clear_color)
      if (!std::isfinite(c))
        throw std::runtime_error("Nonfinite clear color");
    parameters = value;
  }
  template <class V>
  void uploadGeometry(std::span<const V> vertices,
                      std::span<const uint32_t> indices) {
    constexpr bool is_slot = std::is_same_v<V, std::array<float, 4>>;
    if (!device || vertices.size() > (is_slot ? 4194304u : 1048576u) || indices.size() > 3145728 ||
        (indices.empty() ? vertices.size() % 3 : indices.size() % 3))
      throw std::runtime_error("Invalid or oversized triangle-list geometry");
    // RSX vertices are sanitised when they are fetched (and the constant template is too), so the scan over every word is
    // only done on request (D2_VULKAN_CHECK_VERTS=1) or for the legacy vertex layout.
    static const bool check_rsx = std::getenv("D2_VULKAN_CHECK_VERTS") != nullptr;
    if ((!std::is_same_v<V, RsxVertex> && !is_slot) || check_rsx) {
      // Branch-free scan over the raw float words (NaN/Inf have an all-ones exponent); vectorises on NEON/SSE.
      static_assert(sizeof(RsxVertex) % sizeof(uint32_t) == 0);
      const auto *words = reinterpret_cast<const uint32_t *>(vertices.data());
      const size_t count = vertices.size_bytes() / sizeof(uint32_t);
      uint32_t bad = 0;
      for (size_t k = 0; k < count; k++)
        bad |= uint32_t((words[k] & 0x7f800000u) == 0x7f800000u);
      if (bad)
        throw std::runtime_error(std::is_same_v<V, RsxVertex> ? "Nonfinite RSX attribute" : "Nonfinite vertex data");
    }
    for (auto i : indices)
      if (i >= vertices.size())
        throw std::runtime_error("Vertex index out of range");
    {
      const double t0 = stat_now();
      OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
      stat_fence_upload += stat_now() - t0;
    }
    geometry = VK_NULL_HANDLE;
    geometry_memory = VK_NULL_HANDLE;
    vertex_count = index_count = 0;
    if constexpr (is_slot) idx_copy.assign(indices.begin(), indices.end());
    if (vertices.empty())
      return; // An explicit clear-only frame.
    index_offset = vertices.size_bytes();
    const VkDeviceSize needed = index_offset + indices.size_bytes();
    if (needed > geo_cap || !geo_buf) {
      if (geo_buf)
        vkDestroyBuffer(device, geo_buf, nullptr);
      if (geo_mem)
        vkFreeMemory(device, geo_mem, nullptr); // also unmaps
      geo_buf = VK_NULL_HANDLE;
      geo_mem = VK_NULL_HANDLE;
      geo_map = nullptr;
      const VkDeviceSize capacity = std::max<VkDeviceSize>(needed + needed / 4, 1u << 20);
      VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
      bc.size = capacity;
      bc.usage = VK_BUFFER_USAGE_VERTEX_BUFFER_BIT | VK_BUFFER_USAGE_INDEX_BUFFER_BIT;
      OK(vkCreateBuffer(device, &bc, nullptr, &geo_buf));
      VkMemoryRequirements req{};
      vkGetBufferMemoryRequirements(device, geo_buf, &req);
      VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
      ai.allocationSize = req.size;
      try {
        ai.memoryTypeIndex = memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        geo_coherent = true;
      } catch (const std::exception &) {
        ai.memoryTypeIndex = memoryType(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
        geo_coherent = false;
      }
      OK(vkAllocateMemory(device, &ai, nullptr, &geo_mem));
      OK(vkBindBufferMemory(device, geo_buf, geo_mem, 0));
      OK(vkMapMemory(device, geo_mem, 0, VK_WHOLE_SIZE, 0, &geo_map));
      geo_cap = capacity;
    }
    std::memcpy(geo_map, vertices.data(), vertices.size_bytes());
    if (!indices.empty())
      std::memcpy(static_cast<uint8_t *>(geo_map) + index_offset, indices.data(), indices.size_bytes());
    if (!geo_coherent) {
      VkMappedMemoryRange range{VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE};
      range.memory = geo_mem;
      range.offset = 0;
      range.size = VK_WHOLE_SIZE;
      check(vkFlushMappedMemoryRanges(device, 1, &range), "vkFlushMappedMemoryRanges");
    }
    geometry = geo_buf;
    geometry_memory = geo_mem;
    vertex_count = static_cast<uint32_t>(vertices.size());
    index_count = static_cast<uint32_t>(indices.size());
  }
  void setGeometry(std::span<const Vertex> v, std::span<const uint32_t> i) {
    if (rsxMode())
      throw std::runtime_error("RSX program requires RSX geometry");
    uploadGeometry(v, i);
  }
  void setRsxGeometry(std::span<const RsxVertex> v,
                      std::span<const uint32_t> i) {
    if (!rsxMode())
      throw std::runtime_error("Install RSX program first");
    if (compact)
      throw std::runtime_error("Compact vertex layout requires setRsxGeometryCompact");
    uploadGeometry(v, i);
  }
  void setCompactVertices(bool on) {
    if (!programs.empty())
      throw std::runtime_error("setCompactVertices must be called before the first RSX program");
    compact = on;
  }
  void setRsxGeometryCompact(std::span<const std::array<float, 4>> v,
                             std::span<const uint32_t> i) {
    if (!rsxMode() || !compact)
      throw std::runtime_error("Compact geometry needs setCompactVertices and an RSX program");
    uploadGeometry(v, i);
  }
  bool draw() {
    DrawCommand command;
    command.count = index_count ? index_count : vertex_count;
    command.indexed = index_count != 0;
    command.viewport = parameters.viewport;
    command.scissor = parameters.scissor;
    command.alpha_cutoff = parameters.alpha_cutoff;
    return draw(std::span<const DrawCommand>(&command, 1));
  }
  bool draw(std::span<const DrawCommand> commands, bool append = false) {
    if (append && (surface || !load_pass || !offscreen_frame_ready))
      throw std::runtime_error("Append requires an existing offscreen frame");
    if (commands.size() > 4096)
      throw std::runtime_error("Too many draw commands");
    if (!device || framebuffers.empty() || !texture_ready)
      throw std::runtime_error("Render target unavailable");
    auto rect = [this](Rect r) {
      if (!r.width && !r.height && !r.x && !r.y)
        return VkRect2D{{0, 0}, extent};
      if (!r.width || !r.height || r.x > extent.width || r.y > extent.height ||
          r.width > extent.width - r.x || r.height > extent.height - r.y)
        throw std::runtime_error("Viewport/scissor outside target");
      return VkRect2D{{static_cast<int32_t>(r.x), static_cast<int32_t>(r.y)},
                      {r.width, r.height}};
    };
    for (const auto &c : commands) {
      auto bound = c.indexed ? index_count : vertex_count;
      if (c.first > bound || c.count > bound - c.first || c.count % 3 ||
          uint32_t(c.depth) > 2 || !std::isfinite(c.alpha_cutoff) ||
          c.alpha_cutoff < -1 || c.alpha_cutoff > 1 ||
          (rsxMode() && c.alpha_cutoff != -1))
        throw std::runtime_error("Invalid draw command range/state");
      if (rsxMode()) {
        if (c.vs_block != UINT32_MAX || c.fp_block != UINT32_MAX) {
          if (c.rsx_program >= programs.size() || c.rsx_constants ||
              !frame_open || c.vs_block >= frame_blocks.size() ||
              c.fp_block >= frame_blocks.size() ||
              frame_blocks[c.vs_block].fragment ||
              !frame_blocks[c.fp_block].fragment ||
              frame_blocks[c.fp_block].bytes <
                  programs[c.rsx_program].fp_contract.uniform_bytes)
            throw std::runtime_error("Invalid RSX frame draw blocks");
          for (auto handle : c.textures)
            if (handle && (handle > frame_textures.size() ||
                           !frame_textures[handle - 1].alive))
              throw std::runtime_error("Unknown RSX frame texture");
        } else {
          if (c.rsx_program >= programs.size() ||
              c.rsx_constants >= constant_states.size())
            throw std::runtime_error("Unknown RSX draw handle");
          auto &state = constant_states[c.rsx_constants];
          if (!state.ready ||
              state.fragment_bytes <
                  programs[c.rsx_program].fp_contract.uniform_bytes)
            throw std::runtime_error(
                "RSX draw constants unavailable or too short");
        }
        if (compact) {
          // Indices count vertices of this program's stride; each must stay inside the uploaded vertex array.
          if (!c.indexed)
            throw std::runtime_error("Compact geometry needs indexed draws");
          const uint64_t slots = compactSlots(programs[c.rsx_program]);
          uint32_t top = 0;
          for (uint32_t k = c.first; k < c.first + c.count; k++)
            top = std::max(top, idx_copy[k]);
          if ((uint64_t(top) + 1) * slots > vertex_count)
            throw std::runtime_error("Vertex index out of range for the program's vertex layout");
        }
      } else if (c.rsx_program || c.rsx_constants)
        throw std::runtime_error("RSX handles in legacy draw");
      rect(c.viewport);
      rect(c.scissor);
    }
    {
      const double t0 = stat_now();
      OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
      stat_fence_draw += stat_now() - t0;
    }
#ifdef __ANDROID__
    readGpuTime();
#endif
    // Descriptor sets for the draw-list path are allocated before acquiring a
    // swapchain image so a failure cannot leave the acquire semaphore pending.
    std::vector<std::array<VkDescriptorSet, 2>> frame_sets(commands.size());
    bool frame_used = !pending_uploads.empty();
    for (size_t i = 0; i < commands.size(); ++i)
      if (rsxMode() && commands[i].vs_block != UINT32_MAX) {
        frame_sets[i] = acquireFrameSets(commands[i]);
        frame_used = true;
      }
    uint32_t index = 0;
    if (surface) {
      const double t_acq = stat_now();
      VkResult r = vkAcquireNextImageKHR(device, swapchain, 1000000000ull,
                                         acquire, VK_NULL_HANDLE, &index);
      stat_acquire += stat_now() - t_acq;
      if (r == VK_ERROR_OUT_OF_DATE_KHR) {
        dirty = true;
        return false;
      }
      if (r == VK_TIMEOUT || r == VK_NOT_READY)
        return false;
      if (r == VK_SUBOPTIMAL_KHR) {
#ifndef __ANDROID__
        dirty = true; // Android reports SUBOPTIMAL permanently when the compositor rotates: not a reason to rebuild
#endif
      } else
        check(r, "vkAcquireNextImageKHR");
    }
    OK(vkResetCommandBuffer(cmd, 0));
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    OK(vkBeginCommandBuffer(cmd, &begin));
#ifdef __ANDROID__
    if (time_wanted) makeTimePool();
    const bool timed_frame = time_wanted && time_pool;
    if (timed_frame) {
      vkCmdResetQueryPool(cmd, time_pool, 0, 2);
      vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, time_pool, 0);
    }
#endif
    if (!pending_uploads.empty())
      recordUploads();
    if (frame_used && frame_pool) {
      flushHost(arena_memory, arena_coherent, arena_used);
      flushHost(upload_memory, upload_coherent, upload_used);
    }
    std::vector<VkClearValue> clear(color_count + 1);
    for (uint32_t i = 0; i < color_count; i++)
      std::copy(parameters.clear_color.begin(), parameters.clear_color.end(),
                clear[i].color.float32);
    clear.back().depthStencil.depth = parameters.clear_depth;
    VkRenderPassBeginInfo rp{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
    rp.renderPass = append ? load_pass : pass;
    rp.framebuffer = framebuffers.at(index);
    rp.renderArea.extent = extent;
    rp.clearValueCount = uint32_t(clear.size());
    rp.pClearValues = clear.data();
    vkCmdBeginRenderPass(cmd, &rp, VK_SUBPASS_CONTENTS_INLINE);
    if (!rsxMode())
      vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout, 0,
                              1, &texture_set, 0, nullptr);
    VkPipeline last_pipe = VK_NULL_HANDLE;
    VkDescriptorSet last_set0 = VK_NULL_HANDLE, last_set1 = VK_NULL_HANDLE;
    VkRect2D last_vp_r{}, last_sc_r{};
    bool have_vp = false, have_sc = false, vb_bound = false, ib_bound = false;
    for (const auto &c : commands) {
      if (!c.count)
        continue;
      auto &draw_pipelines =
          rsxMode() ? programs[c.rsx_program].pipelines : pipelines;
      const VkPipeline pipe =
          draw_pipelines[uint32_t(c.depth) * 2 + unsigned(c.blend)];
      if (pipe != last_pipe) {
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipe);
        last_pipe = pipe;
      }
      if (rsxMode()) {
        const VkDescriptorSet *sets =
            c.vs_block != UINT32_MAX
                ? frame_sets[size_t(&c - commands.data())].data()
                : constant_states[c.rsx_constants].sets.data();
        if (sets[0] != last_set0 || sets[1] != last_set1) {
          vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout,
                                  sets[0] != last_set0 ? 0 : 1,
                                  sets[0] != last_set0 ? (sets[1] != last_set1 ? 2 : 1) : 1,
                                  sets[0] != last_set0 ? sets : &sets[1],
                                  0, nullptr);
          last_set0 = sets[0];
          last_set1 = sets[1];
        }
      }
      if (!rsxMode())
        vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0,
                           sizeof(float), &c.alpha_cutoff);
      auto viewport = rect(c.viewport);
      if (!have_vp || viewport.offset.x != last_vp_r.offset.x ||
          viewport.offset.y != last_vp_r.offset.y ||
          viewport.extent.width != last_vp_r.extent.width ||
          viewport.extent.height != last_vp_r.extent.height) {
        VkViewport vp{float(viewport.offset.x),
                      float(viewport.offset.y),
                      float(viewport.extent.width),
                      float(viewport.extent.height),
                      0,
                      1};
        vkCmdSetViewport(cmd, 0, 1, &vp);
        last_vp_r = viewport;
        have_vp = true;
      }
      auto scissor = rect(c.scissor);
      if (!have_sc || scissor.offset.x != last_sc_r.offset.x ||
          scissor.offset.y != last_sc_r.offset.y ||
          scissor.extent.width != last_sc_r.extent.width ||
          scissor.extent.height != last_sc_r.extent.height) {
        vkCmdSetScissor(cmd, 0, 1, &scissor);
        last_sc_r = scissor;
        have_sc = true;
      }
      if (!vb_bound) {
        VkDeviceSize offset = 0;
        vkCmdBindVertexBuffers(cmd, 0, 1, &geometry, &offset);
        vb_bound = true;
      }
      if (c.indexed) {
        if (!ib_bound) {
          vkCmdBindIndexBuffer(cmd, geometry, index_offset, VK_INDEX_TYPE_UINT32);
          ib_bound = true;
        }
        vkCmdDrawIndexed(cmd, c.count, 1, c.first, 0, 0);
      } else
        vkCmdDraw(cmd, c.count, 1, c.first, 0);
    }
    vkCmdEndRenderPass(cmd);
    if (surface && scaled && post_pipeline && post_ubo_mapped && !pixel_perfect) {
      float fx = 0.f, fy = 0.f, fw = float(swap_extent.width), fh = float(swap_extent.height);
      pictureRect(fx, fy, fw, fh);
      post_ubo_mapped[0] = float(extent.width);
      post_ubo_mapped[1] = float(extent.height);
      post_ubo_mapped[2] = fw;
      post_ubo_mapped[3] = fh;
      for (size_t k = 0; k < post_params.size(); k++)
        post_ubo_mapped[4 + k] = post_params[k];
      const bool enlarge = easu_pipeline && post_params[7] > 0.f;
      if (enlarge) {
        float *last = post_ubo_mapped + 64;
        std::copy(post_ubo_mapped, post_ubo_mapped + 16, last);
        last[0] = float(easu_extent.width);
        last[1] = float(easu_extent.height);
        post_ubo_mapped[2] = last[0];
        post_ubo_mapped[3] = last[1];
        VkRenderPassBeginInfo eb{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
        eb.renderPass = easu_pass;
        eb.framebuffer = easu_fb;
        eb.renderArea.extent = easu_extent;
        vkCmdBeginRenderPass(cmd, &eb, VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, easu_pipeline);
        VkViewport ev{0.f, 0.f, last[0], last[1], 0.f, 1.f};
        VkRect2D es{{0, 0}, easu_extent};
        vkCmdSetViewport(cmd, 0, 1, &ev);
        vkCmdSetScissor(cmd, 0, 1, &es);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout, 1, 1, &post_sets.at(index), 0, nullptr);
        vkCmdDraw(cmd, 3, 1, 0, 0);
        vkCmdEndRenderPass(cmd);
      }
      VkRenderPassBeginInfo pb{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
      pb.renderPass = post_pass;
      pb.framebuffer = post_fbs.at(index);
      pb.renderArea.extent = swap_extent;
      const VkClearValue bars{};
      pb.clearValueCount = 1;
      pb.pClearValues = &bars;
      vkCmdBeginRenderPass(cmd, &pb, VK_SUBPASS_CONTENTS_INLINE);
      vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, post_pipeline);
      VkViewport pv{fx, fy, fw, fh, 0.f, 1.f};
      VkRect2D ps{{0, 0}, swap_extent};
      vkCmdSetViewport(cmd, 0, 1, &pv);
      vkCmdSetScissor(cmd, 0, 1, &ps);
      vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout, 1, 1, enlarge ? &easu_set : &post_sets.at(index), 0, nullptr);
      vkCmdDraw(cmd, 3, 1, 0, 0);
      vkCmdEndRenderPass(cmd);
    } else if (surface && scaled) {
      auto barrier = [&](VkImageLayout from, VkImageLayout to, VkAccessFlags src, VkAccessFlags dst,
                         VkPipelineStageFlags src_stage, VkPipelineStageFlags dst_stage) {
        VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        b.srcAccessMask = src;
        b.dstAccessMask = dst;
        b.oldLayout = from;
        b.newLayout = to;
        b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        b.image = images.at(index);
        b.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        vkCmdPipelineBarrier(cmd, src_stage, dst_stage, 0, 0, nullptr, 0, nullptr, 1, &b);
      };
      barrier(VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0, VK_ACCESS_TRANSFER_WRITE_BIT,
              VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT);
      float fx = 0.f, fy = 0.f, fw = float(swap_extent.width), fh = float(swap_extent.height);
      pictureRect(fx, fy, fw, fh);
      const bool has_bars = (fx > 0.5f || fy > 0.5f);
      if (has_bars && vkCmdClearColorImage) {
        VkClearColorValue black{};
        VkImageSubresourceRange range{VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        vkCmdClearColorImage(cmd, images.at(index), VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &black, 1, &range);
      }
      int32_t sx0 = 0, sy0 = 0, sx1 = int32_t(extent.width), sy1 = int32_t(extent.height);
      int32_t dx0 = int32_t(fx + 0.5f), dy0 = int32_t(fy + 0.5f);
      int32_t dx1 = int32_t(fx + fw + 0.5f), dy1 = int32_t(fy + fh + 0.5f);
      if (picture_fit == 2) {
        const float sw = float(swap_extent.width), sh = float(swap_extent.height);
        if (dx0 < 0) {
          const float crop = float(-dx0) / fw;
          sx0 = int32_t(crop * extent.width + 0.5f);
          sx1 = int32_t(extent.width) - sx0;
          dx0 = 0; dx1 = int32_t(sw);
        }
        if (dy0 < 0) {
          const float crop = float(-dy0) / fh;
          sy0 = int32_t(crop * extent.height + 0.5f);
          sy1 = int32_t(extent.height) - sy0;
          dy0 = 0; dy1 = int32_t(sh);
        }
      }
      VkImageBlit blit{};
      blit.srcSubresource = blit.dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
      blit.srcOffsets[0] = {sx0, sy0, 0};
      blit.srcOffsets[1] = {sx1, sy1, 1};
      blit.dstOffsets[0] = {dx0, dy0, 0};
      blit.dstOffsets[1] = {dx1, dy1, 1};
      vkCmdBlitImage(cmd, scenes.at(index).image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, images.at(index),
                     VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit,
                     pixel_perfect ? VK_FILTER_NEAREST : VK_FILTER_LINEAR);
      barrier(VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_ACCESS_TRANSFER_WRITE_BIT, 0,
              VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT);
    }
    if (!surface) {
      VkBufferImageCopy copy{};
      copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
      copy.imageExtent = {extent.width, extent.height, 1};
      for (uint32_t i = 0; i < color_count; i++) {
        copy.bufferOffset = VkDeviceSize(i) * extent.width * extent.height * 4;
        auto image = i ? extra_colors[i - 1].image : owned_image;
        vkCmdCopyImageToBuffer(cmd, image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                               readback, 1, &copy);
      }
      VkBufferMemoryBarrier b{VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER};
      b.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
      b.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
      b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
      b.buffer = readback;
      b.size = VK_WHOLE_SIZE;
      vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT,
                           VK_PIPELINE_STAGE_HOST_BIT, 0, 0, nullptr, 1, &b, 0,
                           nullptr);
    }
    if (surface && swap_can_copy && shot_requested.exchange(false)) {
      const VkDeviceSize need = VkDeviceSize(swap_extent.width) * swap_extent.height * 4;
      if (need > shot_size) {
        OK(vkDeviceWaitIdle(device));
        if (shot_buf) vkDestroyBuffer(device, shot_buf, nullptr);
        if (shot_mem) { vkUnmapMemory(device, shot_mem); vkFreeMemory(device, shot_mem, nullptr); }
        shot_buf = VK_NULL_HANDLE; shot_mem = VK_NULL_HANDLE; shot_map = nullptr;
        makeHostBuffer(need, VK_BUFFER_USAGE_TRANSFER_DST_BIT, shot_buf, shot_mem, shot_map, shot_coherent);
        shot_size = need;
      }
      auto shot_barrier = [&](VkImageLayout from, VkImageLayout to, VkAccessFlags src, VkAccessFlags dst, VkPipelineStageFlags src_stage,
                              VkPipelineStageFlags dst_stage) {
        VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        b.srcAccessMask = src; b.dstAccessMask = dst; b.oldLayout = from; b.newLayout = to;
        b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        b.image = images.at(index);
        b.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        vkCmdPipelineBarrier(cmd, src_stage, dst_stage, 0, 0, nullptr, 0, nullptr, 1, &b);
      };
      shot_barrier(VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                   VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT,
                   VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT);
      VkBufferImageCopy copy{};
      copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
      copy.imageExtent = {swap_extent.width, swap_extent.height, 1};
      vkCmdCopyImageToBuffer(cmd, images.at(index), VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, shot_buf, 1, &copy);
      shot_barrier(VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_ACCESS_TRANSFER_READ_BIT, 0,
                   VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT);
      VkBufferMemoryBarrier hb{VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER};
      hb.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; hb.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
      hb.srcQueueFamilyIndex = hb.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
      hb.buffer = shot_buf; hb.size = VK_WHOLE_SIZE;
      vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 0, nullptr, 1, &hb, 0, nullptr);
      shot_recorded = true;
      shot_w = swap_extent.width; shot_h = swap_extent.height;
      shot_bgra = format == VK_FORMAT_B8G8R8A8_UNORM || format == VK_FORMAT_B8G8R8A8_SRGB;
    }
#ifdef __ANDROID__
    if (timed_frame) {
      vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, time_pool, 1);
      time_written = true;
    }
#endif
    OK(vkEndCommandBuffer(cmd));
    OK(vkResetFences(device, 1, &fence));
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | (scaled ? VK_PIPELINE_STAGE_TRANSFER_BIT : 0);
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &cmd;
    if (surface) {
      submit.waitSemaphoreCount = 1;
      submit.pWaitSemaphores = &acquire;
      submit.pWaitDstStageMask = &stage;
      submit.signalSemaphoreCount = 1;
      submit.pSignalSemaphores = &finished[index];
    }
    OK(vkQueueSubmit(queue, 1, &submit, fence));
    frame_serial = ++submitted;
    if (shot_recorded) {
      shot_recorded = false;
      if (vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull) == VK_SUCCESS) {
        if (!shot_coherent) {
          VkMappedMemoryRange range{VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE};
          range.memory = shot_mem; range.size = VK_WHOLE_SIZE;
          vkInvalidateMappedMemoryRanges(device, 1, &range);
        }
        shot_pixels.assign(shot_map, shot_map + size_t(shot_w) * shot_h * 4);
        shot_ready = true;
      }
    }
    for (auto handle : pending_uploads)
      frame_textures[handle - 1].pending = false;
    pending_uploads.clear();
    frame_open = false;
    if (surface) {
      VkPresentInfoKHR present{VK_STRUCTURE_TYPE_PRESENT_INFO_KHR};
      present.waitSemaphoreCount = 1;
      present.pWaitSemaphores = &finished[index];
      present.swapchainCount = 1;
      present.pSwapchains = &swapchain;
      present.pImageIndices = &index;
      const double t_pre = stat_now();
      VkResult r = vkQueuePresentKHR(queue, &present);
      stat_present += stat_now() - t_pre;
      if (r == VK_ERROR_OUT_OF_DATE_KHR)
        dirty = true;
      else if (r == VK_SUBOPTIMAL_KHR) {
#ifndef __ANDROID__
        dirty = true;
#endif
      } else
        check(r, "vkQueuePresentKHR");
    }
    if (!surface)
      offscreen_frame_ready = true;
#ifdef D2_TWO_FRAMES
    if (surface && other_frame.fence)
      nextFrame();
#endif
    return true;
  }
  // Android: the Activity's surface was destroyed and a new one created (app minimised and restored). Drops the
  // swapchain and the dead VkSurfaceKHR and builds a new surface on the new window; the caller then calls resize().
  bool replaceWindow(void *window) {
#ifdef __ANDROID__
    if (!device || !instance || !window)
      return false;
    OK(vkDeviceWaitIdle(device));
    releaseTargets();
    if (surface && vkDestroySurfaceKHR)
      vkDestroySurfaceKHR(instance, surface, nullptr);
    surface = VK_NULL_HANDLE;
    VkAndroidSurfaceCreateInfoKHR si{
        VK_STRUCTURE_TYPE_ANDROID_SURFACE_CREATE_INFO_KHR};
    si.window = static_cast<ANativeWindow *>(window);
    OK(vkCreateAndroidSurfaceKHR(instance, &si, nullptr, &surface));
    dirty = true;
    return true;
#else
    (void)window;
    return false;
#endif
  }
  std::vector<uint8_t> readPixels(uint32_t attachment) {
    if (!device || surface || !readback || attachment >= color_count)
      throw std::runtime_error("Readback requires an offscreen target");
    OK(vkWaitForFences(device, 1, &fence, VK_TRUE, 5000000000ull));
    void *pixels = nullptr;
    OK(vkMapMemory(device, readback_memory, 0, VK_WHOLE_SIZE, 0, &pixels));
    VkMappedMemoryRange range{VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE};
    range.memory = readback_memory;
    range.size = VK_WHOLE_SIZE;
    VkResult r = vkInvalidateMappedMemoryRanges(device, 1, &range);
    if (r != VK_SUCCESS) {
      vkUnmapMemory(device, readback_memory);
      check(r, "vkInvalidateMappedMemoryRanges");
    }
    auto data = static_cast<const uint8_t *>(pixels) +
                size_t(attachment) * extent.width * extent.height * 4;
    std::vector<uint8_t> result(data, data + size_t(extent.width) *
                                                 extent.height * 4);
    vkUnmapMemory(device, readback_memory);
    return result;
  }
};

Renderer::Renderer() : impl_(std::make_unique<Impl>()) {}
Renderer::~Renderer() = default;
void Renderer::start(void *window, bool validation) {
  impl_->start(window, validation);
}
void Renderer::close() noexcept { impl_->close(); }
void Renderer::setRasterState(const RasterState &state) {
  impl_->setRasterState(state);
}
void Renderer::setSamplerUnit(uint32_t unit, bool linear, bool wrap) {
  impl_->setSamplerUnit(unit, linear, wrap);
}
void Renderer::offscreen(uint32_t width, uint32_t height, uint32_t targets) {
  impl_->offscreen(width, height, targets);
}
bool Renderer::replaceWindow(void *native_window) {
  return impl_->replaceWindow(native_window);
}
bool Renderer::resize(uint32_t width, uint32_t height, bool vsync) {
  return impl_->resize(width, height, vsync);
}
void Renderer::setTextureUnitBlocks(uint32_t unit, uint32_t w, uint32_t h,
                                    uint32_t format, uint32_t mapping,
                                    std::span<const uint8_t> blocks) {
  if (unit >= 16 || format < 1 || format > 3)
    throw std::runtime_error("Invalid compressed texture unit/format");
  impl_->uploadTexture(unit, w, h, blocks, format, mapping);
}
uint32_t Renderer::acquireRsxPipeline(std::span<const uint32_t> v,
                                      std::span<const uint32_t> f,
                                      const RasterState &state) {
  return impl_->acquireRsxPipeline(v, f, state);
}
void Renderer::replaceReplayPipeline(std::span<const uint32_t> v,
                                     std::span<const uint32_t> f,
                                     const RasterState &state) {
  impl_->replaceReplayPipeline(v, f, state);
}
bool Renderer::draw() { return impl_->draw(); }
bool Renderer::drawAppend(std::span<const DrawCommand> commands) {
  return impl_->draw(commands, true);
}
bool Renderer::draw(std::span<const DrawCommand> commands) {
  return impl_->draw(commands);
}
bool Renderer::needsResize() const { return impl_->dirty; }
void Renderer::takeWaitStats(double (&out)[4]) {
  out[0] = impl_->stat_fence_upload; out[1] = impl_->stat_fence_draw; out[2] = impl_->stat_acquire; out[3] = impl_->stat_present;
  impl_->stat_fence_upload = impl_->stat_fence_draw = impl_->stat_acquire = impl_->stat_present = 0;
}
void Renderer::setGpuTiming(bool on) {
#ifdef __ANDROID__
  impl_->setGpuTimingValue(on);
#else
  (void)on;
#endif
}
double Renderer::gpuFrameMs() const { return impl_->gpu_ms; }
double Renderer::takeBeginWait() { const double v = impl_->stat_begin; impl_->stat_begin = 0; return v; }
void Renderer::setRenderScale(float scale) {
  if (!(scale >= 0.25f && scale <= 4.f))
    scale = 1.f;
  impl_->setRenderScaleValue(scale);
}
void Renderer::setPresentationMode(bool pixel_perfect, uint32_t picture_fit) {
  impl_->setPresentModeValue(pixel_perfect, picture_fit <= 2 ? picture_fit : 0);
}
void Renderer::setPostProgram(std::span<const uint32_t> vertex, std::span<const uint32_t> fragment) {
  impl_->setPostShaders(vertex, fragment);
}
void Renderer::setUpscaleProgram(std::span<const uint32_t> fragment) {
  impl_->setUpscaleShader(fragment);
}
void Renderer::setPostParams(const std::array<float, 8> &params, bool active) {
  impl_->setPostValues(params, active);
}
void Renderer::requestScreenshot() { impl_->requestShot(); }
bool Renderer::takeScreenshot(std::vector<uint8_t> &pixels, uint32_t &width, uint32_t &height, bool &bgra) {
  return impl_->takeShot(pixels, width, height, bgra);
}
void Renderer::renderExtent(uint32_t &width, uint32_t &height) const {
  impl_->currentExtent(width, height);
}
std::vector<uint8_t> Renderer::readPixels(uint32_t attachment) {
  return impl_->readPixels(attachment);
}
Info Renderer::info() const { return impl_->info(); }
void Renderer::setGeometry(std::span<const Vertex> vertices,
                           std::span<const uint32_t> indices) {
  impl_->setGeometry(vertices, indices);
}
void Renderer::setParameters(const DrawParameters &parameters) {
  impl_->setParameters(parameters);
}
void Renderer::setTexture(uint32_t width, uint32_t height,
                          std::span<const uint8_t> rgba) {
  impl_->setTextureUnit(0, width, height, rgba);
}
void Renderer::setTextureUnit(uint32_t unit, uint32_t w, uint32_t h,
                              std::span<const uint8_t> rgba) {
  impl_->setTextureUnit(unit, w, h, rgba);
}
void Renderer::setRsxProgram(std::span<const uint32_t> v,
                             std::span<const uint32_t> f) {
  impl_->setRsxProgram(v, f);
}
void Renderer::setRsxGeometry(std::span<const RsxVertex> v,
                              std::span<const uint32_t> i) {
  impl_->setRsxGeometry(v, i);
}
void Renderer::setRsxGeometryCompact(std::span<const std::array<float, 4>> v,
                                     std::span<const uint32_t> i) {
  impl_->setRsxGeometryCompact(v, i);
}
void Renderer::setCompactVertices(bool on) { impl_->setCompactVertices(on); }
void Renderer::setRsxConstants(std::span<const std::array<float, 4>> v,
                               std::span<const std::array<float, 4>> f) {
  impl_->setRsxConstants(v, f);
}
uint32_t Renderer::createTexture(uint32_t w, uint32_t h, uint32_t bc,
                                 uint32_t mapping,
                                 std::span<const uint8_t> data, bool linear,
                                 bool wrap) {
  return impl_->createTexture(w, h, bc, mapping, data, linear, wrap);
}
void Renderer::destroyTexture(uint32_t handle) {
  impl_->destroyTexture(handle);
}
uint32_t
Renderer::frameVsConstants(std::span<const std::array<float, 4>> rows) {
  return impl_->frameBlock(rows, false);
}
uint32_t
Renderer::frameFpConstants(std::span<const std::array<float, 4>> rows) {
  return impl_->frameBlock(rows, true);
}
uint32_t Renderer::addRsxProgram(std::span<const uint32_t> v,
                                 std::span<const uint32_t> f) {
  return impl_->addRsxProgram(v, f);
}
uint32_t Renderer::createRsxConstants(std::span<const std::array<float, 4>> v,
                                      std::span<const std::array<float, 4>> f) {
  return impl_->createRsxConstants(v, f);
}
} // namespace d2::vulkan
