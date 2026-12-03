# watchdogs - ReXGlue Recompiled Project
#
# SDK boilerplate lives in generated/rexglue.cmake.

cmake_minimum_required(VERSION 3.25)
project(watchdogs LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(REXGLUE_PLATFORM_SWITCH)
    # Match the proven devkitA64 settings of the base runtime.
    add_compile_options(-mearly-ra=none -mno-outline-atomics)
    # Keep AArch64 FPCR flush mode on across all guest code (CG-13 / jc2nx no-fpcr):
    # eliminates pipeline-serializing `msr fpcr` transitions (~41 cycles each on Cortex-A57).
    # REX_CARD_VIEWS_ONLY keeps store-card marks scoped to GPU physical views (0xA0000000+ / 0x7F000000+).
    add_compile_definitions(REX_FPCR_ONE_MODE REX_CARD_VIEWS_ONLY)
    set(REXGLUE_OUTPUT_IN_BUILD ON CACHE BOOL "Keep SDK outputs in the build directory")
    set(ZSTD_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_SHARED OFF CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_STATIC ON CACHE BOOL "" FORCE)
    add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/../vendor/rehatched-base/app/thirdparty/reblue-XenosRecomp/thirdparty/zstd/build/cmake"
                     zstd)
    add_library(zstd ALIAS libzstd_static)
endif()

include(generated/rexglue.cmake)

# Sources
set(WATCHDOGS_SOURCES
    src/main.cpp
    src/cpu_status.cpp
)
if(REXGLUE_PLATFORM_SWITCH)
    list(APPEND WATCHDOGS_SOURCES src/fast_sync_switch.cpp)
endif()

if(WIN32)
    add_executable(watchdogs WIN32 ${WATCHDOGS_SOURCES})
else()
    add_executable(watchdogs ${WATCHDOGS_SOURCES})
endif()

rexglue_setup_target(watchdogs GPU_PLUGINS xenos)

foreach(target watchdogs watchdogs_recomp)
    target_compile_options(${target} PRIVATE -ffp-contract=off -fno-strict-aliasing)
endforeach()

set_source_files_properties(
    "${CMAKE_CURRENT_SOURCE_DIR}/generated/game/watchdogs_register.cpp"
    PROPERTIES COMPILE_OPTIONS "-O0")

if(REXGLUE_PLATFORM_SWITCH)
    include(cmake/watchdogs_gpu.cmake)
endif()

if(REXGLUE_PLATFORM_SWITCH)
    target_precompile_headers(watchdogs_recomp PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/include/watchdogs_recomp_overrides.h")
    target_link_options(watchdogs PRIVATE
        -Wl,--wrap=__imp__NtCreateEvent
        -Wl,--wrap=__imp__NtCreateSemaphore
        -Wl,--wrap=__imp__NtSetEvent
        -Wl,--wrap=__imp__NtClearEvent
        -Wl,--wrap=__imp__NtReleaseSemaphore
        -Wl,--wrap=__imp__NtWaitForSingleObjectEx
        -Wl,--wrap=__imp__NtWaitForMultipleObjectsEx
        -Wl,--wrap=__imp__NtClose
    )
    target_compile_definitions(rexcore PRIVATE REX_SWITCH_FALLBACK_EXE="/switch/watchdogs-nx/watchdogs.nro")
    target_compile_definitions(rexglue_switch_startup PRIVATE REX_SWITCH_CONFIG_BASENAME="watchdogs.toml")
    rexglue_switch_add_nro(watchdogs NAME "Watch Dogs" AUTHOR "itsv1eds" VERSION "0.0.1" ICON "${CMAKE_CURRENT_SOURCE_DIR}/icon.jpg")
endif()
