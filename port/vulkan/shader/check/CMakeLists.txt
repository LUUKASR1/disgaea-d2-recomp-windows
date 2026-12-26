# Compiles, on the PC, the shaders the Android renderer builds with the pinned SDK (see main.cpp).
cmake_minimum_required(VERSION 3.20)
project(d2_android_shader_check C CXX)
set(CMAKE_CXX_STANDARD 20)
foreach(opt ENABLE_OPT ENABLE_GLSLANG_BINARIES ENABLE_SPVREMAPPER ENABLE_CTEST GLSLANG_TESTS BUILD_TESTING
            BUILD_EXTERNAL ALLOW_EXTERNAL_SPIRV_TOOLS GLSLANG_ENABLE_INSTALL ENABLE_GLSLANG_JS)
    set(${opt} OFF CACHE BOOL "" FORCE)
endforeach()
set(ENABLE_HLSL ON CACHE BOOL "" FORCE)
add_subdirectory("${GLSLANG_DIR}" glslang EXCLUDE_FROM_ALL)
get_filename_component(VULKAN_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)
add_executable(shader_check main.cpp "${VULKAN_DIR}/shader/compiler.cpp" "${VULKAN_DIR}/shader/fixtures.cpp"
    "${PS3RECOMP_DIR}/libs/video/rsx_vp_decompiler.c" "${PS3RECOMP_DIR}/libs/video/rsx_fp_decompiler.c")
target_compile_definitions(shader_check PRIVATE D2_SHADER_GLSLANG)
target_include_directories(shader_check PRIVATE "${VULKAN_DIR}" "${VULKAN_DIR}/shader" "${PS3RECOMP_DIR}/libs/video" "${PS3RECOMP_DIR}/include")
target_link_libraries(shader_check PRIVATE glslang SPIRV glslang-default-resource-limits)
