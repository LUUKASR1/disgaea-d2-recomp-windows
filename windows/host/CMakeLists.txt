cmake_minimum_required(VERSION 3.20)
project(DisgaeaD2LauncherHost C RC)
configure_file(host.rc.in host.rc @ONLY)
add_executable(DisgaeaD2Launcher WIN32 host.c ${CMAKE_CURRENT_BINARY_DIR}/host.rc host.manifest)
target_link_directories(DisgaeaD2Launcher PRIVATE ${PYTHON_LIBS})
# /Brepro: the same source gives the same file, so its reputation with Windows carries over from release to release.
target_compile_options(DisgaeaD2Launcher PRIVATE $<$<COMPILE_LANGUAGE:C>:/W4 /WX /Brepro>)
target_link_options(DisgaeaD2Launcher PRIVATE /Brepro)
