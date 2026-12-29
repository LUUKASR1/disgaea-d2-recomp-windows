cmake_minimum_required(VERSION 3.20)
project(DisgaeaD2LauncherHost C RC)
set(CMAKE_MSVC_RUNTIME_LIBRARY MultiThreaded)   # no Visual C++ runtime needed on the player's PC
configure_file(host.rc.in host.rc @ONLY)
add_executable(DisgaeaD2Launcher WIN32 host.c ${CMAKE_CURRENT_BINARY_DIR}/host.rc host.manifest)
target_compile_definitions(DisgaeaD2Launcher PRIVATE UNICODE _UNICODE PYTHON_DLL=L"${PYTHON_DLL}")
target_link_options(DisgaeaD2Launcher PRIVATE /DYNAMICBASE /NXCOMPAT /GUARD:CF)
target_compile_options(DisgaeaD2Launcher PRIVATE $<$<COMPILE_LANGUAGE:C>:/W4 /WX /O1 /guard:cf>)
