function(watchdogs_setup_gpu)
    set(WATCHDOGS_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/..")
    get_filename_component(WATCHDOGS_ROOT "${WATCHDOGS_ROOT}" ABSOLUTE)
    set(WATCHDOGS_BASE "${WATCHDOGS_ROOT}/vendor/rehatched-base")
    set(CMAKE_SOURCE_DIR "${WATCHDOGS_BASE}/app")
    set(WATCHDOGS_RUNTIME "${WATCHDOGS_ROOT}/out/runtime/src")
    find_package(Python3 REQUIRED COMPONENTS Interpreter)
    set(PYTHON_EXECUTABLE "${Python3_EXECUTABLE}")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${WATCHDOGS_ROOT}/tools/prepare_renderer.py"
        "${WATCHDOGS_ROOT}/tools/renderer_scanout.py"
        "${WATCHDOGS_ROOT}/app/watchdogs_d3d_map.json"
        "${WATCHDOGS_ROOT}/app/watchdogs_gpu_layout.json"
        "${WATCHDOGS_ROOT}/app/watchdogs_runtime_keys.json")
    execute_process(COMMAND "${Python3_EXECUTABLE}" "${WATCHDOGS_ROOT}/tools/prepare_renderer.py"
                    COMMAND_ERROR_IS_FATAL ANY)
    set(RENUT_SHADER_DUMP_DIR "${WATCHDOGS_ROOT}/out/assets/shader_containers")
    set(PLUME_PLATFORM_SWITCH ON CACHE BOOL "" FORCE)
    set(PLUME_SWITCH_DEVKITPRO "${DEVKITPRO}" CACHE PATH "" FORCE)
    set(PLUME_SWITCH_NVK_LINK OFF CACHE BOOL "" FORCE)
    set(PLUME_SWITCH_UAM_DIR "${WATCHDOGS_BASE}/app/thirdparty/uam" CACHE PATH "" FORCE)
    set(PLUME_DEKO3D ON CACHE BOOL "" FORCE)
    set(BANJO_DEKO3D_HOST_SHADERS ON)
    set(BANJO_DEKO3D_SPIRV_CROSS "${WATCHDOGS_BASE}/out/deko3d_tools/spirv-cross-build/spirv-cross")
    set(BANJO_DEKO3D_UAM "${WATCHDOGS_BASE}/out/deko3d_tools/uam-build/uam")
    if(TARGET o1heap AND NOT TARGET rex::o1heap)
        add_library(rex::o1heap ALIAS o1heap)
    endif()
    function(banjo_renut_shader_cache_override TARGET)
        target_sources(${TARGET} PRIVATE "${WATCHDOGS_ROOT}/out/shader-full/reflection.cpp")
    endfunction()
    include("${WATCHDOGS_RUNTIME}/renut_engine/gpu/gpu.cmake")
    set(RENUT_DXC "${WATCHDOGS_ROOT}/out/host-tools/bin/dxc")
    set(WATCHDOGS_GPU_DIR "${WATCHDOGS_RUNTIME}/renut_engine/gpu")
    add_library(watchdogs_gpu OBJECT
        "${WATCHDOGS_GPU_DIR}/banjo_renut_select.cpp"
        "${WATCHDOGS_GPU_DIR}/banjo_renut_tuning.cpp"
        "${WATCHDOGS_GPU_DIR}/ultimate.cpp"
        "${WATCHDOGS_GPU_DIR}/sasrt_gpu_round.cpp"
        "${WATCHDOGS_GPU_DIR}/ssasr_host50.cpp"
        "${WATCHDOGS_GPU_DIR}/banjo_renut_checks.cpp"
        "${WATCHDOGS_GPU_DIR}/banjo_renut_record.cpp"
        "${WATCHDOGS_GPU_DIR}/banjo_renut_deko3d.cpp"
        "${WATCHDOGS_BASE}/app/src/blur_small_alloc.cpp"
        "${WATCHDOGS_BASE}/app/src/renut_engine/dlc_install.cpp"
        "${WATCHDOGS_BASE}/app/src/renut_engine/display_sync.cpp"
        "${WATCHDOGS_BASE}/app/src/renut_engine/perf/frame_stats.cpp"
        "${WATCHDOGS_BASE}/app/src/rehatched_keys.cpp"
        "${WATCHDOGS_BASE}/app/src/cpu/banjo_enhancements.cpp"
        "${WATCHDOGS_BASE}/app/src/cpu/banjo_codegen_checks.cpp"
        "${WATCHDOGS_BASE}/app/src/cpu/banjo_forms_selfcheck.cpp"
        "${WATCHDOGS_BASE}/app/src/cpu/blur_microbench.cpp"
        "${WATCHDOGS_ROOT}/out/runtime/watchdogs_runtime_keys.cpp"
        "${WATCHDOGS_BASE}/app/src/profiler/profiler.cpp"
        "${WATCHDOGS_BASE}/app/src/profiler/cpu_profiler_switch.cpp"
        "${WATCHDOGS_BASE}/app/src/profiler/stall_watch_switch.cpp"
        "${REXSDK_DIR}/src/graphics/register_file.cpp"
        "${REXSDK_DIR}/src/graphics/format/ucode.cpp"
        "${REXSDK_DIR}/src/graphics/pipeline/shader/interpreter.cpp")
    target_link_libraries(watchdogs_gpu PRIVATE rex::runtime)
    rexglue_apply_target_settings(watchdogs_gpu)
    renut_gpu_setup(watchdogs_gpu)
    target_include_directories(watchdogs_gpu BEFORE PRIVATE
        "${WATCHDOGS_RUNTIME}" "${WATCHDOGS_BASE}/app/src"
        "${REXSDK_DIR}/src/core" "${REXGLUE_ENTRYPOINT_INCLUDE_DIR}")
    target_compile_definitions(watchdogs_gpu PRIVATE BANJO_SWITCH_NO_VULKAN=1
        WATCHDOGS_RENUT_HOOKS=1 KATAMARI_RENUT_HOOKS=0 REHATCHED_RENUT_HOOKS=0 KATAMARI_BANJO_ADDRESS_HOOKS=0 BANJO_RENUT_RENDERER=1)
    target_link_libraries(watchdogs PRIVATE watchdogs_gpu)
    target_sources(watchdogs PRIVATE "${WATCHDOGS_BASE}/app/src/native/nfsmw_nativo_captura.cpp")
    target_include_directories(watchdogs PRIVATE "${WATCHDOGS_RUNTIME}" "${WATCHDOGS_BASE}/app/src")
    target_compile_definitions(watchdogs PRIVATE BANJO_RENUT_RENDERER=1)
endfunction()

watchdogs_setup_gpu()
