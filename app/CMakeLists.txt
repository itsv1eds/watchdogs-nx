# watchdogs - ReXGlue Recompiled Project
#
# SDK boilerplate lives in generated/rexglue.cmake.

cmake_minimum_required(VERSION 3.25)
project(watchdogs LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(REXGLUE_PLATFORM_SWITCH)
    option(WATCHDOGS_SWITCH_LTO "Enable whole-program LTO on Switch" ON)
    set(WATCHDOGS_SWITCH_LTO_JOBS 8 CACHE STRING "Parallel LTO link jobs")
    # Match the proven devkitA64 settings + BanhMi93P Waves 37-44 CPU optimizations.
    add_compile_options(-mearly-ra=none -mno-outline-atomics -fno-math-errno -fomit-frame-pointer)
    # Keep AArch64 FPCR flush mode on across all guest code (set once at thread start),
    # enable fast VMX estimates/FMA, inline cntpct_el0 clock, and compile out renderer A/B branches.
    add_compile_definitions(
        REX_FPCR_ONE_MODE
        REX_FPCR_SET_AT_START
        REX_CARD_VIEWS_ONLY
        REX_VMX_FAST_ESTIMATES
        REX_VMX_FUSED_MADD
        BLUR_FMADDS_SINGLE
        RENUT_CLOCK_INLINE
        SSASR_NO_AB
        XXH_FORCE_MEMORY_ACCESS=0
    )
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
    src/watchdogs_perf_preset.cpp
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
    target_include_directories(watchdogs PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/include")
    target_precompile_headers(watchdogs_recomp PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/include/watchdogs_recomp_overrides.h")
    if(WATCHDOGS_SWITCH_LTO)
        foreach(_lto_t watchdogs watchdogs_recomp watchdogs_gpu plume o1heap mspack renut_xxhash renut_zstd renut_smolv rexblockcodecs
                       rexruntime libavcodec libavutil rexaudio rexcore rexfilesystem rexinput rexui)
            if(TARGET ${_lto_t})
                target_compile_options(${_lto_t} PRIVATE -flto -fno-fat-lto-objects)
            endif()
        endforeach()
        # Files with --wrap symbols, inline asm, or exception-unwind frames must stay non-LTO with frame pointers.
        foreach(_no_lto_src
            "${REXSDK_DIR}/src/core/threading_switch.cpp"
            "${REXSDK_DIR}/src/core/exception_handler_switch.cpp"
            "${REXSDK_DIR}/src/core/fiber_switch.cpp"
            "${REXSDK_DIR}/src/core/switch_perf.cpp")
            if(EXISTS "${_no_lto_src}")
                set_source_files_properties("${_no_lto_src}" DIRECTORY "${REXSDK_DIR}/src/core"
                    PROPERTIES COMPILE_OPTIONS "-fno-lto;-fno-omit-frame-pointer")
            endif()
        endforeach()
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/fast_sync_switch.cpp")
            set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/src/fast_sync_switch.cpp"
                PROPERTIES COMPILE_OPTIONS "-fno-lto;-fno-omit-frame-pointer")
        endif()
        target_link_options(watchdogs PRIVATE
            -flto=${WATCHDOGS_SWITCH_LTO_JOBS}
            -flto-partition=balanced
            -ffp-contract=off
            -fno-strict-aliasing
        )
    endif()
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
    rexglue_switch_add_nro(watchdogs NAME "Watch Dogs" AUTHOR "itsv1eds" VERSION "0.0.2" ICON "${CMAKE_CURRENT_SOURCE_DIR}/icon.jpg")
endif()
