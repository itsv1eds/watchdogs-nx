// Watch Dogs TU4 (0.0.4.2) Disrupt Engine Performance Preset
// Ported from BanhMi93P/watchdogs-nx Wave 42 and remapped to TU4 0.0.4.2 VAs.

#include "watchdogs_perf_preset.h"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdint>
#include <mutex>
#include <string>

#include <rex/cvar.h>
#include <rex/hook.h>
#include <rex/logging.h>
#include <rex/ppc.h>
#include <rex/types.h>

REXCVAR_DEFINE_STRING(watchdogs_perf_preset, "off", "WatchDogs/Performance",
                      "Disrupt Engine CRenderConfig preset: off, balanced, performance.")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(watchdogs_disable_paraboloid_reflections, false, "WatchDogs/Performance",
                    "Set CRenderConfig DisableParaboloidReflection=1 when watchdogs_perf_preset != off.")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(watchdogs_disable_depth_prepass, false, "WatchDogs/Performance",
                    "Set CRenderDepthPassConfig::DepthPassMode (+956) = 0 (none) so opaque/G-buffer passes write depth "
                    "directly without cloning solid draws into a Z-prepass.")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(watchdogs_spots_cast_shadows, true, "WatchDogs/Performance",
                    "Keep CRenderShadowConfig::SpotsCastShadows (+2076) enabled. false: skip dynamic spotlight shadow "
                    "map passes while preserving 100% of deferred spotlight lighting.")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(watchdogs_trim_far_traffic, true, "WatchDogs/Performance",
                    "Trim distant ambient CTrafficConfig vehicle/pedestrian spawn/despawn radii and "
                    "CCivilianOptimizationSettings slicing when watchdogs_perf_preset != off (preserves mission overrides).")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);

namespace {

using u8 = uint8_t;
using u16 = uint16_t;
using u32 = uint32_t;
using i32 = int32_t;
using be_u16 = rex::be<uint16_t>;
using be_u32 = rex::be<uint32_t>;

std::atomic<uint8_t *> g_guest_base{nullptr};

template <typename T>
T *GuestPtr(u32 va) {
  uint8_t *base = g_guest_base.load(std::memory_order_relaxed);
  if (!base || va < 0x00100000u || va >= 0xF0000000u)
    return nullptr;
  return reinterpret_cast<T *>(base + va);
}

u32 LoadGuestU32(u32 va) {
  const auto *p = GuestPtr<const be_u32>(va);
  return p ? u32(*p) : 0;
}

bool IsValidGuestPtrVa(u32 va) {
  return va >= 0x00100000u && va < 0xF0000000u && (va & 3u) == 0;
}

i32 LoadCfgI32(const u8 *p, u32 off) {
  return i32(u32(*reinterpret_cast<const be_u32 *>(p + off)));
}

void StoreCfgI32(u8 *p, u32 off, i32 v) {
  *reinterpret_cast<be_u32 *>(p + off) = u32(v);
}

float LoadCfgF32(const u8 *p, u32 off) {
  return std::bit_cast<float>(u32(*reinterpret_cast<const be_u32 *>(p + off)));
}

void StoreCfgF32(u8 *p, u32 off, float v) {
  *reinterpret_cast<be_u32 *>(p + off) = std::bit_cast<u32>(v);
}

u32 LoadCfgU32(const u8 *p, u32 off) {
  return u32(*reinterpret_cast<const be_u32 *>(p + off));
}

u16 LoadCfgU16(const u8 *p, u32 off) {
  return u16(*reinterpret_cast<const be_u16 *>(p + off));
}

constexpr u32 kGuestRenderConfigGlobalVa = 0x8413FA30u;
constexpr u32 kGuestRendererGlobalVa = 0x8413F390u;
constexpr u32 kGuestEngineConfigGlobalVa = 0x84128968u;
constexpr u32 kGuestRealtreeConfigGlobalVa = 0x8412AFD4u;
constexpr u32 kGuestTrafficConfigGlobalVa = 0x84121ED8u;
constexpr u32 kVtEngineConfig = 0x82165E64u;
constexpr u32 kVtEngineServicesConfig = 0x8218794Cu;
constexpr u32 kVtHiResResourceLoaderConfig = 0x821876ECu;
constexpr u32 kVtPhysicConfig = 0x82165E20u;
constexpr u32 kVtPhysicQuality = 0x82164DD4u;
constexpr u32 kVtRealtreeConfig = 0x82170490u;
constexpr u32 kVtRealtreeSub = 0x8216FB38u;
constexpr u32 kVtRenderConfig = 0x82204518u;
constexpr u32 kVtRenderer = 0x821CDE50u;
constexpr u32 kVtRainSplashes = 0x822042A0u;
constexpr u32 kVtQuality = 0x822042F0u;
constexpr u32 kVtPostFx = 0x82204094u;
constexpr u32 kVtDepthPass = 0x82203D00u;
constexpr u32 kVtTextureConfig = 0x822040E0u;
constexpr u32 kVtWater = 0x82204130u;
constexpr u32 kVtParaboloid = 0x82203E3Cu;
constexpr u32 kVtVegetation = 0x8220417Cu;
constexpr u32 kVtTerrain = 0x82204344u;
constexpr u32 kVtGeometryLod = 0x8220447Cu;
constexpr u32 kVtLodDithering = 0x82203E98u;
constexpr u32 kVtShadow = 0x82204394u;
constexpr u32 kVtRoad = 0x822044CCu;
constexpr u32 kVtParticles = 0x82203F30u;
constexpr u32 kVtDeferredFX = 0x82203F7Cu;
constexpr u32 kVtTrafficConfig = 0x82108E20u;
constexpr u32 kVtLaneBrowser = 0x821039A8u;
constexpr u32 kVtSpawnBlob = 0x82103A48u;
constexpr u32 kVtCivilianOptSettings = 0x8219C1C4u;

std::mutex g_wd_preset_mutex;
std::atomic<int8_t> g_wd_preset_mode{-1};  // -1 uninit, 0 off, 1 balanced, 2 performance
std::atomic<int8_t> g_wd_disable_para{-1};
std::atomic<int8_t> g_wd_disable_depth_prepass{-1};
std::atomic<int8_t> g_wd_spots_cast_shadows{-1};
std::atomic<int8_t> g_wd_trim_far_traffic{-1};
u32 g_wd_patched_cfg = 0;
u32 g_wd_patched_copy = 0;
u32 g_wd_patched_engine_cfg = 0;
u32 g_wd_patched_realtree_cfg = 0;
u32 g_wd_patched_services_cfg = 0;
u32 g_wd_patched_traffic_cfg = 0;
u32 g_wd_patched_civ_opt = 0;
float g_wd_expected_lod_scale = -1.0f;
bool g_wd_sizes_locked = false;

int8_t WatchdogsPerfPresetMode() {
  int8_t m = g_wd_preset_mode.load(std::memory_order_acquire);
  if (m < 0) {
    std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
    m = g_wd_preset_mode.load(std::memory_order_relaxed);
    if (m < 0) {
      const std::string p = REXCVAR_GET(watchdogs_perf_preset);
      m = (p == "performance") ? 2 : (p == "balanced" ? 1 : 0);
      g_wd_preset_mode.store(m, std::memory_order_release);
    }
  }
  return m;
}

bool WatchdogsDisableParaboloid() {
  int8_t v = g_wd_disable_para.load(std::memory_order_relaxed);
  if (v < 0) {
    v = REXCVAR_GET(watchdogs_disable_paraboloid_reflections) ? 1 : 0;
    g_wd_disable_para.store(v, std::memory_order_relaxed);
  }
  return v != 0;
}

bool WatchdogsDisableDepthPrepass() {
  int8_t v = g_wd_disable_depth_prepass.load(std::memory_order_relaxed);
  if (v < 0) {
    v = REXCVAR_GET(watchdogs_disable_depth_prepass) ? 1 : 0;
    g_wd_disable_depth_prepass.store(v, std::memory_order_relaxed);
  }
  return v != 0;
}

bool WatchdogsSpotsCastShadows() {
  int8_t v = g_wd_spots_cast_shadows.load(std::memory_order_relaxed);
  if (v < 0) {
    v = REXCVAR_GET(watchdogs_spots_cast_shadows) ? 1 : 0;
    g_wd_spots_cast_shadows.store(v, std::memory_order_relaxed);
  }
  return v != 0;
}

bool WatchdogsTrimFarTraffic() {
  int8_t v = g_wd_trim_far_traffic.load(std::memory_order_relaxed);
  if (v < 0) {
    v = REXCVAR_GET(watchdogs_trim_far_traffic) ? 1 : 0;
    g_wd_trim_far_traffic.store(v, std::memory_order_relaxed);
  }
  return v != 0;
}

bool IsWatchdogsRenderConfigPatched(const u8 *ptr, bool perf, bool disable_paraboloid, bool disable_depth_prepass,
                                    bool spots_cast_shadows, float expected_lod) {
  if (!ptr || expected_lod <= 0.0f || u32(LoadCfgI32(ptr, 0)) != kVtRenderConfig)
    return false;
  if (LoadCfgI32(ptr, 820 + 96) != 1 || LoadCfgI32(ptr, 1744 + 296) != 0 ||
      LoadCfgI32(ptr, 1168 + 12) != (disable_paraboloid ? 1 : 0))
    return false;
  if (u32(LoadCfgI32(ptr, 1680)) == kVtLodDithering && LoadCfgI32(ptr, 1680 + 12) != 1)
    return false;
  if (u32(LoadCfgI32(ptr, 1256)) == kVtVegetation && LoadCfgI32(ptr, 1256 + 28) != 0)
    return false;
  if (disable_depth_prepass && u32(LoadCfgI32(ptr, 944)) == kVtDepthPass && LoadCfgI32(ptr, 944 + 12) != 0)
    return false;
  if (perf && !spots_cast_shadows && LoadCfgI32(ptr, 1744 + 332) != 0)
    return false;
  return std::abs(LoadCfgF32(ptr, 1408 + 60) - expected_lod) < 1e-3f;
}

bool PatchWatchdogsEngineConfig(u8 *cfg, u32 va, const char *tag, bool perf) {
  if (!cfg || u32(LoadCfgI32(cfg, 0)) != kVtEngineConfig)
    return false;
  if (u32(LoadCfgI32(cfg, 8)) != kVtPhysicConfig || u32(LoadCfgI32(cfg, 44)) != kVtPhysicQuality)
    return false;
  const u32 o_sn = u32(LoadCfgI32(cfg, 52)), o_sh = u32(LoadCfgI32(cfg, 56));
  const u32 o_rn = u32(LoadCfgI32(cfg, 60)), o_rh = u32(LoadCfgI32(cfg, 64));
  const u32 o_pn = u32(LoadCfgI32(cfg, 68)), o_ph = u32(LoadCfgI32(cfg, 72));
  const u32 o_bdn = u32(LoadCfgI32(cfg, 76)), o_bdh = u32(LoadCfgI32(cfg, 80));
  const u32 o_bsn = u32(LoadCfgI32(cfg, 84)), o_bsh = u32(LoadCfgI32(cfg, 88));
  const float o_tn = LoadCfgF32(cfg, 92), o_th = LoadCfgF32(cfg, 96);

  const u32 n_sn = std::min<u32>(o_sn, perf ? 20u : 30u), n_sh = std::min<u32>(o_sh, perf ? 10u : 15u);
  const u32 n_rn = std::min<u32>(o_rn, perf ? 6u : 8u), n_rh = std::min<u32>(o_rh, perf ? 3u : 4u);
  const u32 n_pn = std::min<u32>(o_pn, perf ? 20u : 25u), n_ph = std::min<u32>(o_ph, perf ? 12u : 16u);
  const u32 n_bdn = std::min<u32>(o_bdn, perf ? 48u : 70u), n_bdh = std::min<u32>(o_bdh, perf ? 24u : 36u);
  const u32 n_bsn = std::min<u32>(o_bsn, perf ? 16u : 24u), n_bsh = std::min<u32>(o_bsh, perf ? 12u : 20u);
  const float n_tn = (o_tn > 0.1f) ? std::min(o_tn, perf ? 3.5f : 4.5f) : o_tn;
  const float n_th = (o_th > 0.1f) ? std::min(o_th, perf ? 5.0f : 6.0f) : o_th;

  const bool changed = (n_sn != o_sn || n_sh != o_sh || n_rn != o_rn || n_rh != o_rh ||
                        n_pn != o_pn || n_ph != o_ph || n_bdn != o_bdn || n_bdh != o_bdh ||
                        n_bsn != o_bsn || n_bsh != o_bsh || n_tn != o_tn || n_th != o_th);
  StoreCfgI32(cfg, 52, i32(n_sn));
  StoreCfgI32(cfg, 56, i32(n_sh));
  StoreCfgI32(cfg, 60, i32(n_rn));
  StoreCfgI32(cfg, 64, i32(n_rh));
  StoreCfgI32(cfg, 68, i32(n_pn));
  StoreCfgI32(cfg, 72, i32(n_ph));
  StoreCfgI32(cfg, 76, i32(n_bdn));
  StoreCfgI32(cfg, 80, i32(n_bdh));
  StoreCfgI32(cfg, 84, i32(n_bsn));
  StoreCfgI32(cfg, 88, i32(n_bsh));
  StoreCfgF32(cfg, 92, n_tn);
  StoreCfgF32(cfg, 96, n_th);
  if (changed || g_wd_patched_engine_cfg != va) {
    REXLOG_INFO("[renut] WatchDogs CEngineConfig::CPhysicConfig {} ({:#010x}): "
              "Simple {}/{}->{}/{} Ragdoll {}/{}->{}/{} Pickup {}/{}->{}/{} "
              "BrkDyn {}/{}->{}/{} BrkStat {}/{}->{}/{} PhysMs {:.1f}/{:.1f}->{:.1f}/{:.1f}",
              tag, va, o_sn, o_sh, n_sn, n_sh, o_rn, o_rh, n_rn, n_rh, o_pn, o_ph, n_pn, n_ph,
              o_bdn, o_bdh, n_bdn, n_bdh, o_bsn, o_bsh, n_bsn, n_bsh, o_tn, o_th, n_tn, n_th);
  }
  return true;
}

bool PatchWatchdogsRealtreeConfig(u8 *cfg, u32 va, const char *tag, bool perf) {
  if (!cfg || u32(LoadCfgI32(cfg, 0)) != kVtRealtreeConfig)
    return false;
  constexpr u32 kSlots[6] = {12u, 96u, 180u, 264u, 348u, 432u};  // Custom, Ultra, High, Med, Low, Active
  const bool low_ok = u32(LoadCfgI32(cfg, 348u)) == kVtRealtreeSub;
  const bool act_ok = u32(LoadCfgI32(cfg, 432u)) == kVtRealtreeSub;
  if (!low_ok || !act_ok)
    return false;
  const float low_leaves = LoadCfgF32(cfg, 348u + 72u);
  const float act_leaves = LoadCfgF32(cfg, 432u + 72u);
  const float act_sh_leaves = LoadCfgF32(cfg, 432u + 76u);
  const u32 low_budget = u32(LoadCfgI32(cfg, 348u + 24u));
  const u32 act_budget = u32(LoadCfgI32(cfg, 432u + 24u));
  const bool copy_low = (low_leaves >= 0.05f && low_leaves <= 2.0f &&
                         std::isfinite(LoadCfgF32(cfg, 348u + 12u)) &&
                         std::isfinite(LoadCfgF32(cfg, 348u + 16u)));
  u32 patched_slots = 0;
  for (u32 off : kSlots) {
    if (u32(LoadCfgI32(cfg, off)) != kVtRealtreeSub)
      continue;
    if (copy_low && off != 348u)
      std::memcpy(cfg + off + 8u, cfg + 348u + 8u, 76u);
    if (perf) {
      const i32 budget = LoadCfgI32(cfg, off + 24u);
      if (budget > 125000)
        StoreCfgI32(cfg, off + 24u, 125000);  // BudgetSimulation
    }
    const float r_s = LoadCfgF32(cfg, off + 28u);
    const float r_m = LoadCfgF32(cfg, off + 32u);
    const float r_l = LoadCfgF32(cfg, off + 36u);
    if (r_s > (perf ? 1.5f : 2.0f)) StoreCfgF32(cfg, off + 28u, perf ? 1.5f : 2.0f);
    if (r_m > (perf ? 1.0f : 1.5f)) StoreCfgF32(cfg, off + 32u, perf ? 1.0f : 1.5f);
    if (r_l > (perf ? 0.5f : 0.75f)) StoreCfgF32(cfg, off + 36u, perf ? 0.5f : 0.75f);
    const float lv = LoadCfgF32(cfg, off + 72u);
    const float slv = LoadCfgF32(cfg, off + 76u);
    if (lv > (perf ? 0.65f : 0.80f)) StoreCfgF32(cfg, off + 72u, perf ? 0.65f : 0.80f);
    if (slv > (perf ? 0.30f : 0.50f)) StoreCfgF32(cfg, off + 76u, perf ? 0.30f : 0.50f);
    ++patched_slots;
  }
  REXLOG_INFO("[renut] WatchDogs CRealtreeConfig {} ({:#010x}) slots={} copyLow={}: "
            "TreeLOD={:.2f}/{:.2f} PlantLOD={:.2f}/{:.2f} Budget={}/{} "
            "Leaves {:.2f}->{:.2f} ShLeaves {:.2f}->{:.2f}",
            tag, va, patched_slots, copy_low ? 1 : 0,
            LoadCfgF32(cfg, 348u + 12u), LoadCfgF32(cfg, 432u + 12u),
            LoadCfgF32(cfg, 348u + 16u), LoadCfgF32(cfg, 432u + 16u),
            low_budget, LoadCfgI32(cfg, 432u + 24u), act_leaves, LoadCfgF32(cfg, 432u + 72u),
            act_sh_leaves, LoadCfgF32(cfg, 432u + 76u));
  return patched_slots > 0;
}

bool PatchWatchdogsEngineServicesConfig(u8 *cfg, u32 va, const char *tag, bool perf) {
  if (!cfg || u32(LoadCfgI32(cfg, 0)) != kVtEngineServicesConfig ||
      u32(LoadCfgI32(cfg, 96)) != kVtHiResResourceLoaderConfig)
    return false;
  const float o_rad = LoadCfgF32(cfg, 104);
  const float o_int = LoadCfgF32(cfg, 108);
  const float n_rad = perf && o_rad > 10.0f && std::isfinite(o_rad) ? std::min(o_rad, 40.0f) : o_rad;
  const float n_int = perf && o_int > 0.05f && std::isfinite(o_int) ? std::max(o_int, 1.5f) : o_int;
  StoreCfgF32(cfg, 104, n_rad);  // CHiResResourceLoaderConfig::DefaultRadius
  StoreCfgF32(cfg, 108, n_int);  // CHiResResourceLoaderConfig::UpdateInterval
  if (n_rad != o_rad || n_int != o_int || g_wd_patched_services_cfg != va) {
    REXLOG_INFO("[renut] WatchDogs CEngineServicesConfig::HiResLoader {} ({:#010x}): "
              "DefaultRadius {:.1f}->{:.1f} UpdateInterval {:.2f}->{:.2f}",
              tag, va, o_rad, n_rad, o_int, n_int);
  }
  return true;
}

bool PatchOneWatchdogsRenderConfig(u8 *cfg, u32 va, const char *tag, bool perf, bool disable_paraboloid,
                                   bool allow_tex_size, float &out_lod_scale) {
  if (!cfg)
    return false;
  const u32 vt_root = u32(LoadCfgI32(cfg, 0));
  const u32 vt_spl = u32(LoadCfgI32(cfg, 468));
  const u32 vt_qual = u32(LoadCfgI32(cfg, 620));
  const u32 vt_post = u32(LoadCfgI32(cfg, 820));
  const u32 vt_depth = u32(LoadCfgI32(cfg, 944));
  const u32 vt_water = u32(LoadCfgI32(cfg, 1088));
  const u32 vt_para = u32(LoadCfgI32(cfg, 1168));
  const u32 vt_veg = u32(LoadCfgI32(cfg, 1256));
  const u32 vt_terr = u32(LoadCfgI32(cfg, 1348));
  const u32 vt_geom = u32(LoadCfgI32(cfg, 1408));
  const u32 vt_dith = u32(LoadCfgI32(cfg, 1680));
  const u32 vt_shad = u32(LoadCfgI32(cfg, 1744));
  const u32 vt_road = u32(LoadCfgI32(cfg, 2272));
  const u32 vt_part = u32(LoadCfgI32(cfg, 2388));
  const u32 vt_dfx = u32(LoadCfgI32(cfg, 2448));
  if (vt_root != kVtRenderConfig || vt_qual != kVtQuality || vt_post != kVtPostFx ||
      vt_para != kVtParaboloid || vt_terr != kVtTerrain || vt_geom != kVtGeometryLod ||
      vt_shad != kVtShadow) {
    static std::atomic<uint8_t> warned{0};
    if (warned.exchange(1, std::memory_order_relaxed) == 0) {
      REXLOG_WARN("[renut] WatchDogs CRenderConfig {} ({:#010x}) vtable mismatch: root={:#x} qual={:#x} post={:#x} "
                "para={:#x} terr={:#x} geom={:#x} shad={:#x}",
                tag, va, vt_root, vt_qual, vt_post, vt_para, vt_terr, vt_geom, vt_shad);
    }
    return false;
  }

  // Snapshot original values for diagnostics
  const i32 o_ssao = LoadCfgI32(cfg, 820 + 84);
  const i32 o_fog_hr = LoadCfgI32(cfg, 820 + 96);
  const i32 o_dof = LoadCfgI32(cfg, 820 + 32);
  const i32 o_mb = LoadCfgI32(cfg, 820 + 36);
  const i32 o_fxaa = LoadCfgI32(cfg, 820 + 80);
  const i32 o_depth_mode = (vt_depth == kVtDepthPass) ? LoadCfgI32(cfg, 944 + 12) : -1;
  const i32 o_depth_pass = (vt_depth == kVtDepthPass) ? LoadCfgI32(cfg, 944 + 16) : -1;
  const i32 o_depth_alpha = (vt_depth == kVtDepthPass) ? LoadCfgI32(cfg, 944 + 20) : -1;
  const i32 o_spots_sh = LoadCfgI32(cfg, 1744 + 332);
  const bool disable_depth_prepass = WatchdogsDisableDepthPrepass();
  const bool spots_cast_shadows = WatchdogsSpotsCastShadows();
  const float o_lod = LoadCfgF32(cfg, 1408 + 60);
  const float o_kill = LoadCfgF32(cfg, 1408 + 68);
  const float o_trees = LoadCfgF32(cfg, 1408 + 52);
  const float o_leaves = LoadCfgF32(cfg, 1408 + 44);
  const float o_scene_min = LoadCfgF32(cfg, 1408 + 132);
  const float o_bld_kill = LoadCfgF32(cfg, 1408 + 172);
  const float o_bld_world_kill = LoadCfgF32(cfg, 1408 + 176);
  const float o_bld_sw = LoadCfgF32(cfg, 1408 + 180);
  const i32 o_casc = LoadCfgI32(cfg, 1744 + 52);
  const i32 o_sh_sz = LoadCfgI32(cfg, 1744 + 280);
  const i32 o_csm_sz = LoadCfgI32(cfg, 1744 + 284);
  const i32 o_fsm_sz = LoadCfgI32(cfg, 1744 + 408);
  const i32 o_soft = LoadCfgI32(cfg, 1744 + 296);
  const i32 o_sh_blur = LoadCfgI32(cfg, 1744 + 380);
  const i32 o_lr_dis = LoadCfgI32(cfg, 1744 + 440);
  const float o_sun0 = LoadCfgF32(cfg, 1744 + 56);
  const float o_sun1 = LoadCfgF32(cfg, 1744 + 60);
  const float o_sun2 = LoadCfgF32(cfg, 1744 + 64);
  const float o_sun3 = LoadCfgF32(cfg, 1744 + 68);

  // Root (+0): preserves DisableDynamicLigths (+76), DisableLightEffects (+88), LightProbesMinAmbient (+368..404),
  // UsePreBlendHistogram (+416) untouched for full night brightness & lighting.
  StoreCfgF32(cfg, 128, std::min(LoadCfgF32(cfg, 128), perf ? 4.0f : 8.0f));  // FacadeBackfaceCullingMinDistance
  if (perf)
    StoreCfgI32(cfg, 260, 0);  // ClustersZPassMaxLOD (LOD0 only in Z-prepass)
  StoreCfgI32(cfg, 316, 1);    // DisableTerrainDecalDepth
  if (perf)
    StoreCfgI32(cfg, 320, 1);  // DisableWaterDepth
  if (allow_tex_size && perf) {
    const i32 whf = LoadCfgI32(cfg, 2548);
    if (whf > 256)
      StoreCfgI32(cfg, 2548, 256);  // WaterHeightfieldTextureSize
  }

  // RainSplashes (+468) — preserves HDR (+572) untouched
  if (vt_spl == kVtRainSplashes && perf) {
    StoreCfgI32(cfg, 468 + 120, 0);  // RenderSplashes
  }

  // Environment/Quality (+620) — preserves DisableSky (+640) untouched
  StoreCfgI32(cfg, 620 + 40, 0);  // HighQualityParticles
  StoreCfgI32(cfg, 620 + 44, 0);  // HighQualityEnvironmentDOF
  StoreCfgI32(cfg, 620 + 48, 0);  // RainLighting
  if (perf) {
    StoreCfgI32(cfg, 620 + 28, 0);  // RainNumSplashesPerSecond
    StoreCfgI32(cfg, 620 + 36, 1);  // DisableGodRayCloudMasking
    StoreCfgI32(cfg, 620 + 56, std::min(LoadCfgI32(cfg, 620 + 56), 1));  // HairMaxNumLights
    StoreCfgF32(cfg, 620 + 60, std::min(LoadCfgF32(cfg, 620 + 60), 10.0f));  // HairSpecularFadeDistance
    StoreCfgI32(cfg, 620 + 68, std::min(LoadCfgI32(cfg, 620 + 68), 1));  // SkinMaxNumLights
    StoreCfgF32(cfg, 620 + 72, std::min(LoadCfgF32(cfg, 620 + 72), 6.0f));   // SkinSpecularFadeDistance
    StoreCfgI32(cfg, 620 + 80, std::min(LoadCfgI32(cfg, 620 + 80), 2));  // ParticlesMaxNumLights
    StoreCfgF32(cfg, 620 + 84, std::min(LoadCfgF32(cfg, 620 + 84), 40.0f));  // ParticlesLightsFadeDistance
  }
  StoreCfgF32(cfg, 620 + 88, LoadCfgF32(cfg, 620 + 88) * (perf ? 0.6f : 0.8f));  // RainDensityFactor

  // PostFX/SSAO (+820) — preserves Post/ArtisticPost/StandardPost/UseCompactFPRenderTarget/UseColorGrading/PostFxHDR
  StoreCfgI32(cfg, 820 + 32, 0);            // DepthOfField
  StoreCfgI32(cfg, 820 + 36, 0);            // MotionBlur
  StoreCfgI32(cfg, 820 + 40, 0);            // VelocityMotionBlur
  StoreCfgI32(cfg, 820 + 76, 0);            // ProjectedClouds
  StoreCfgI32(cfg, 820 + 80, perf ? 0 : 1); // FXAAQualityLevel
  StoreCfgI32(cfg, 820 + 84, 0);            // UseSSAO
  StoreCfgI32(cfg, 820 + 96, 1);            // FogHalfRes

  // CRenderDepthPassConfig (+944, vt 0x821F4EE4): DepthPassMode (+12) is the real runtime Z-prepass gate
  // (0=none, 1=partial, 2=full); DepthPass (+16) is dead/unread. Skip alpha-test discard draws unconditionally.
  i32 new_depth_mode = o_depth_mode;
  if (vt_depth == kVtDepthPass) {
    if (disable_depth_prepass && o_depth_mode != 0) {
      StoreCfgI32(cfg, 944 + 12, 0);  // DepthPassMode = none (sub_835C84B0 enables G-buffer depth write)
      new_depth_mode = 0;
    }
    StoreCfgI32(cfg, 944 + 20, 0);  // DepthPassEnableAlpha
  }

  // Texture (+992)
  if (perf && u32(LoadCfgI32(cfg, 992)) == kVtTextureConfig) {
    StoreCfgI32(cfg, 992 + 20, 0);  // TextureFilteringQuality
  }

  // Water (+1088)
  if (vt_water == kVtWater) {
    StoreCfgF32(cfg, 1088 + 24, std::max(LoadCfgF32(cfg, 1088 + 24), perf ? 8.0f : 5.0f));  // WaterReflectionSizeThreshold
    StoreCfgI32(cfg, 1088 + 28, 0);  // WaterReflectionQuality
    StoreCfgI32(cfg, 1088 + 32, 1);  // DisableSplinesInReflection
    StoreCfgF32(cfg, 1088 + 36, std::min(LoadCfgF32(cfg, 1088 + 36), perf ? 0.45f : 0.65f));  // ReflectionMaxDistanceScaleModifier
    if (allow_tex_size) {
      const i32 target_wref = perf ? 256 : 384;
      if (LoadCfgI32(cfg, 1088 + 40) > target_wref)
        StoreCfgI32(cfg, 1088 + 40, target_wref);  // ReflectionTextureSizeX
      if (LoadCfgI32(cfg, 1088 + 44) > target_wref)
        StoreCfgI32(cfg, 1088 + 44, target_wref);  // ReflectionTextureSizeY
    }
    if (perf)
      StoreCfgI32(cfg, 1088 + 48, 0);  // WaterRefraction
  }

  // ParaboloidReflection (+1168)
  StoreCfgI32(cfg, 1168 + 12, disable_paraboloid ? 1 : 0);
  StoreCfgI32(cfg, 1168 + 16, 0);  // ParaboloidReflectionGeometryLevel
  StoreCfgF32(cfg, 1168 + 20, std::max(LoadCfgF32(cfg, 1168 + 20) * 2.0f, 6.0f));
  StoreCfgF32(cfg, 1168 + 24, std::min(LoadCfgF32(cfg, 1168 + 24), perf ? 0.35f : 0.55f));
  if (allow_tex_size) {
    const i32 para_sz = LoadCfgI32(cfg, 1168 + 32);
    if (para_sz > 128)
      StoreCfgI32(cfg, 1168 + 32, std::max(para_sz / 2, 128));
  }
  StoreCfgF32(cfg, 1168 + 36, std::max(LoadCfgF32(cfg, 1168 + 36), 96.0f));
  StoreCfgI32(cfg, 1168 + 56, 0);  // ParaboloidReflectionRenderDownward
  StoreCfgI32(cfg, 1168 + 60, 0);  // ParaboloidReflectionSampleShadow

  // Vegetation (+1256): exclude trees/clusters from far CSM cascades & disable displacement/collision spheres
  if (vt_veg == kVtVegetation) {
    StoreCfgI32(cfg, 1256 + 20, perf ? 0xE : 0x8);  // RealTreeCsmExcludeMask (cascade 0 only in perf)
    StoreCfgI32(cfg, 1256 + 24, perf ? 0xF : 0x8);  // ClusterCsmExcludeMask (exclude clutter from all cascades in perf)
    StoreCfgI32(cfg, 1256 + 28, 0);                 // VegetationDisplacementEnabled
    StoreCfgI32(cfg, 1256 + 44, 0);                 // VegetationCollisionSphereMaxCount
    StoreCfgF32(cfg, 1256 + 52, std::min(LoadCfgF32(cfg, 1256 + 52), perf ? 0.25f : 0.60f));  // VegetationWindDistanceScale
  }

  // Terrain (+1348)
  StoreCfgF32(cfg, 1348 + 20, LoadCfgF32(cfg, 1348 + 20) * (perf ? 0.50f : 0.78f));
  StoreCfgF32(cfg, 1348 + 24, std::min(LoadCfgF32(cfg, 1348 + 24) * (perf ? 0.42f : 0.75f), perf ? 220.0f : 420.0f));
  StoreCfgF32(cfg, 1348 + 28, std::min(LoadCfgF32(cfg, 1348 + 28) * (perf ? 0.45f : 0.75f), perf ? 45.0f : 75.0f));

  // Geometry/LOD (+1408)
  const float new_leaves = o_leaves * (perf ? 0.40f : 0.70f);
  const float new_trees = o_trees * (perf ? 0.40f : 0.72f);
  const float new_lod = o_lod * (perf ? 0.44f : 0.78f);
  const float new_kill = o_kill * (perf ? 0.36f : 0.74f);
  const float new_scene_min = std::max(o_scene_min * (perf ? 2.6f : 1.3f), perf ? 0.042f : 0.015f);
  const float new_bld_kill = std::min(o_bld_kill * (perf ? 0.35f : 0.80f), perf ? 240.0f : 600.0f);
  const float new_bld_world_kill = std::min(o_bld_world_kill, perf ? 220.0f : 550.0f);
  const float new_bld_sw = std::min(o_bld_sw * (perf ? 0.36f : 0.75f), perf ? 52.0f : 110.0f);
  StoreCfgF32(cfg, 1408 + 44, new_leaves);
  StoreCfgF32(cfg, 1408 + 48, std::min(LoadCfgF32(cfg, 1408 + 48), perf ? 28.0f : 60.0f));
  StoreCfgF32(cfg, 1408 + 52, new_trees);
  StoreCfgF32(cfg, 1408 + 56, LoadCfgF32(cfg, 1408 + 56) * (perf ? 0.44f : 0.78f));
  StoreCfgF32(cfg, 1408 + 60, new_lod);
  StoreCfgF32(cfg, 1408 + 68, new_kill);
  StoreCfgF32(cfg, 1408 + 72, std::min(LoadCfgF32(cfg, 1408 + 72), perf ? 0.45f : 0.75f));  // ClusterZoomFactorScale
  StoreCfgF32(cfg, 1408 + 76, LoadCfgF32(cfg, 1408 + 76) * (perf ? 0.28f : 0.65f));
  StoreCfgI32(cfg, 1408 + 80, std::min(LoadCfgI32(cfg, 1408 + 80), perf ? 24 : 80));
  StoreCfgI32(cfg, 1408 + 84, std::min(LoadCfgI32(cfg, 1408 + 84), perf ? 8 : 24));
  StoreCfgI32(cfg, 1408 + 96, std::max(LoadCfgI32(cfg, 1408 + 96), perf ? 2 : 1));   // RealtreeShadowMinLODLeaf
  StoreCfgI32(cfg, 1408 + 100, std::max(LoadCfgI32(cfg, 1408 + 100), perf ? 2 : 1)); // RealtreeShadowMinLODTrunk
  StoreCfgF32(cfg, 1408 + 104, std::max(LoadCfgF32(cfg, 1408 + 104), perf ? 0.045f : 0.02f));  // RealTreeLeafMinSize
  StoreCfgF32(cfg, 1408 + 108, std::max(LoadCfgF32(cfg, 1408 + 108), perf ? 0.045f : 0.02f));  // RealTreeHLeafMinSize
  StoreCfgF32(cfg, 1408 + 112, std::max(LoadCfgF32(cfg, 1408 + 112), perf ? 0.045f : 0.02f));  // RealTreeNodeMinSize
  if (perf) {
    StoreCfgF32(cfg, 1408 + 128, std::max(LoadCfgF32(cfg, 1408 + 128), 0.075f));  // ClusterObjectMinSizeDetail
  } else {
    StoreCfgF32(cfg, 1408 + 128, std::max(LoadCfgF32(cfg, 1408 + 128), 0.03f));
  }
  const float sh_min_scale = perf ? 2.0f : 1.5f;
  StoreCfgF32(cfg, 1408 + 116, std::max(LoadCfgF32(cfg, 1408 + 116), sh_min_scale));  // RealTreeMinSizeShadowScale
  StoreCfgF32(cfg, 1408 + 124, std::max(LoadCfgF32(cfg, 1408 + 124), sh_min_scale));  // ClusterMinSizeShadowScale
  StoreCfgF32(cfg, 1408 + 144, std::max(LoadCfgF32(cfg, 1408 + 144), sh_min_scale));  // SceneObjectMinSizeShadowScale
  StoreCfgF32(cfg, 1408 + 120, std::max(LoadCfgF32(cfg, 1408 + 120) * (perf ? 2.4f : 1.3f), perf ? 0.050f : 0.02f));
  StoreCfgF32(cfg, 1408 + 132, new_scene_min);
  StoreCfgF32(cfg, 1408 + 136, std::max(LoadCfgF32(cfg, 1408 + 136) * (perf ? 2.0f : 1.4f), perf ? 0.045f : 0.03f));
  StoreCfgF32(cfg, 1408 + 148, std::max(LoadCfgF32(cfg, 1408 + 148) * (perf ? 2.6f : 1.4f), perf ? 0.068f : 0.03f));
  StoreCfgF32(cfg, 1408 + 160, std::max(LoadCfgF32(cfg, 1408 + 160) * (perf ? 2.0f : 1.4f), perf ? 0.05f : 0.04f));
  StoreCfgF32(cfg, 1408 + 164, std::max(LoadCfgF32(cfg, 1408 + 164) * (perf ? 2.0f : 1.4f), perf ? 0.05f : 0.04f));
  StoreCfgF32(cfg, 1408 + 172, new_bld_kill);        // BuildingKillDistance
  StoreCfgF32(cfg, 1408 + 176, new_bld_world_kill);  // BuildingWorldKillDistance
  StoreCfgF32(cfg, 1408 + 180, new_bld_sw);          // BuildingSwitchDistance
  StoreCfgF32(cfg, 1408 + 184, std::min(LoadCfgF32(cfg, 1408 + 184) * (perf ? 0.25f : 0.70f), perf ? 160.0f : 480.0f));  // BuildingRoofSwitchDistance
  StoreCfgI32(cfg, 1408 + 196, 1);  // DisableClusterProjectedDecal
  const float decal_mul = perf ? 0.55f : 0.75f;
  for (u32 off = 200; off <= 216; off += 4) {
    const float v = LoadCfgF32(cfg, 1408 + off);
    if (v > 0.0f)
      StoreCfgF32(cfg, 1408 + off, v * decal_mul);
  }
  StoreCfgF32(cfg, 1408 + 220, LoadCfgF32(cfg, 1408 + 220) * (perf ? 0.45f : 0.70f));
  if (perf) {
    const float rm_start = LoadCfgF32(cfg, 1408 + 224);
    if (rm_start > 6.0f)
      StoreCfgF32(cfg, 1408 + 224, 6.0f);   // RoadMarkingsFadeStartDistance
    const float rm_end = LoadCfgF32(cfg, 1408 + 228);
    if (rm_end > 12.0f)
      StoreCfgF32(cfg, 1408 + 228, 12.0f);  // RoadMarkingsFadeEndDistance
  }

  // LodDithering (+1680): disable dual-LOD alpha-discard transitions
  if (vt_dith == kVtLodDithering) {
    StoreCfgI32(cfg, 1680 + 12, 1);  // DisableLODDithering
  }

  // Shadows (+1744)
  StoreCfgI32(cfg, 1744 + 20, 1);  // DisableShadowGenTerrain
  const i32 target_casc = perf ? 2 : 3;
  const i32 new_casc = (o_casc > target_casc) ? target_casc : o_casc;
  if (new_casc != o_casc)
    StoreCfgI32(cfg, 1744 + 52, new_casc);  // CascadesNum (2 => 2x1 atlas, cuts 2 cascade passes)
  i32 new_sh_sz = o_sh_sz, new_csm_sz = o_csm_sz, new_fsm_sz = o_fsm_sz;
  if (allow_tex_size) {
    const i32 target_sh = perf ? 384 : 512;
    const i32 target_csm = perf ? 448 : 512;
    const i32 target_fsm = perf ? 512 : 768;
    const i32 target_gr = 256;
    const i32 target_stat = perf ? 128 : 192;
    if (o_sh_sz > target_sh) {
      new_sh_sz = target_sh;
      StoreCfgI32(cfg, 1744 + 280, new_sh_sz);  // ShadowMapSize
    }
    if (o_csm_sz > target_csm) {
      new_csm_sz = target_csm;
      StoreCfgI32(cfg, 1744 + 284, new_csm_sz);  // CSMShadowMapSize
    }
    if (o_fsm_sz > target_fsm) {
      new_fsm_sz = target_fsm;
      StoreCfgI32(cfg, 1744 + 408, new_fsm_sz);  // FSMShadowMapSize
    }
    if (LoadCfgI32(cfg, 1744 + 292) > target_gr)
      StoreCfgI32(cfg, 1744 + 292, target_gr);   // GodRaysShadowMapSize
    if (LoadCfgI32(cfg, 1744 + 372) > target_stat)
      StoreCfgI32(cfg, 1744 + 372, target_stat); // StaticShadowMapSize
  }
  StoreCfgI32(cfg, 1744 + 296, 0);  // SoftShadows
  StoreCfgF32(cfg, 1744 + 320, std::max(LoadCfgF32(cfg, 1744 + 320), perf ? 0.08f : 0.06f));  // MinProjectedRatio
  StoreCfgI32(cfg, 1744 + 324, 1);  // ForceLeafSingleSlice
  StoreCfgI32(cfg, 1744 + 376, 0);  // AlwaysUpdateNewStaticShadowMaps
  StoreCfgI32(cfg, 1744 + 380, 0);  // ShadowBilateralBlur
  StoreCfgI32(cfg, 1744 + 384, std::min(LoadCfgI32(cfg, 1744 + 384), 3));  // ShadowBilateralBlurNumSamples
  StoreCfgF32(cfg, 1744 + 304, LoadCfgF32(cfg, 1744 + 304) * (perf ? 0.35f : 0.60f));
  float n_sun[4];
  if (new_casc == 2) {
    n_sun[0] = 10.0f;
    n_sun[1] = 55.0f;
    n_sun[2] = 55.0f;
    n_sun[3] = 55.0f;
  } else {
    const float sun_mul = perf ? 0.70f : 0.82f;
    n_sun[0] = o_sun0 * sun_mul;
    n_sun[1] = o_sun1 * sun_mul;
    n_sun[2] = o_sun2 * sun_mul;
    n_sun[3] = o_sun3 * sun_mul;
  }
  const float obj_csm_floor[4] = {perf ? 0.35f : 0.20f, perf ? 1.0f : 0.60f, perf ? 2.5f : 1.5f, perf ? 4.0f : 2.5f};
  const float tree_csm_floor[4] = {perf ? 0.50f : 0.30f, perf ? 1.5f : 0.90f, perf ? 3.0f : 2.0f, perf ? 5.0f : 3.5f};
  const float csm_min_mul = perf ? 1.6f : 1.3f;
  for (u32 i = 0; i < 4; ++i) {
    StoreCfgF32(cfg, 1744 + 56 + i * 4, n_sun[i]);
    StoreCfgF32(cfg, 1744 + 104 + i * 4, std::max(LoadCfgF32(cfg, 1744 + 104 + i * 4) * csm_min_mul, obj_csm_floor[i]));
    StoreCfgF32(cfg, 1744 + 120 + i * 4, std::max(LoadCfgF32(cfg, 1744 + 120 + i * 4) * csm_min_mul, tree_csm_floor[i]));
  }
  if (perf && !spots_cast_shadows)
    StoreCfgI32(cfg, 1744 + 332, 0);  // SpotsCastShadows (preserves 100% of deferred spotlight lighting)
  StoreCfgI32(cfg, 1744 + 368, std::min(LoadCfgI32(cfg, 1744 + 368), perf ? 1 : 4));  // MaxStaticShadowMaps
  StoreCfgF32(cfg, 1744 + 400, std::max(LoadCfgF32(cfg, 1744 + 400) * (perf ? 3.5f : 1.5f), perf ? 0.40f : 0.08f));
  StoreCfgF32(cfg, 1744 + 420, LoadCfgF32(cfg, 1744 + 420) * (perf ? 0.50f : 0.75f));
  StoreCfgI32(cfg, 1744 + 440, perf ? 1 : 0);  // LRShadowDisable
  StoreCfgF32(cfg, 1744 + 492, LoadCfgF32(cfg, 1744 + 492) * (perf ? 0.55f : 0.75f));

  // Road (+2272)
  if (vt_road == kVtRoad && perf) {
    StoreCfgF32(cfg, 2272 + 36, std::min(LoadCfgF32(cfg, 2272 + 36), 72.0f));  // RoadLowResDistance
    StoreCfgI32(cfg, 2272 + 40, std::min(LoadCfgI32(cfg, 2272 + 40), 12));     // RoadMaxNbrBuildJobsPerFrame
  }

  // Particles (+2388)
  if (vt_part == kVtParticles) {
    StoreCfgI32(cfg, 2388 + 12, std::min(LoadCfgI32(cfg, 2388 + 12), perf ? 8 : 16));  // AmbianceParticlesMaxStarted
  }

  // DeferredFX (+2448): disable expensive multi-tap NPC skin SSS & hair filter passes
  if (vt_dfx == kVtDeferredFX) {
    StoreCfgI32(cfg, 2448 + 24, 0);  // SkinSSSSamples
    StoreCfgI32(cfg, 2448 + 72, 0);  // HairFilterSamples
  }

  out_lod_scale = new_lod;
  REXLOG_INFO("[renut] WatchDogs CRenderConfig {} ({:#010x}) preset={} texSz={}: "
            "UseSSAO {}->0 FogHalfRes {}->1 DOF {}->0 MB {}->0 FXAA {}->{} ParaDis={} | "
            "LodScale {:.2f}->{:.2f} KillLodScale {:.2f}->{:.2f} RealTreesLodScale {:.2f}->{:.2f} "
            "LeavesRatio {:.2f}->{:.2f} SceneObjMin {:.3f}->{:.3f} BldgSwitch {:.1f}->{:.1f} "
            "BldgKill {:.1f}->{:.1f} BldgWorldKill {:.1f}->{:.1f} | "
            "Cascades {}->{} ShMap {}->{} CSM {}->{} FSM {}->{} SoftShadows {}->0 ShBlur {}->0 LRShadowDisable {}->{} "
            "SunRange ({:.1f},{:.1f},{:.1f},{:.1f})->({:.1f},{:.1f},{:.1f},{:.1f}) | "
            "DepthMode {}->{} DepthPass={} DepthAlpha {}->0 SpotsSh {}->{} NoLodDither={} NoVegDisp={} NoSSS/Hair={}",
            tag, va, perf ? "performance" : "balanced", allow_tex_size ? 1 : 0,
            o_ssao, o_fog_hr, o_dof, o_mb, o_fxaa, perf ? 0 : 1, disable_paraboloid ? 1 : 0,
            o_lod, new_lod, o_kill, new_kill, o_trees, new_trees, o_leaves, new_leaves,
            o_scene_min, new_scene_min, o_bld_sw, new_bld_sw,
            o_bld_kill, new_bld_kill, o_bld_world_kill, new_bld_world_kill,
            o_casc, new_casc, o_sh_sz, new_sh_sz, o_csm_sz, new_csm_sz, o_fsm_sz, new_fsm_sz,
            o_soft, o_sh_blur, o_lr_dis, perf ? 1 : 0,
            o_sun0, o_sun1, o_sun2, o_sun3,
            n_sun[0], n_sun[1], n_sun[2], n_sun[3],
            o_depth_mode, new_depth_mode, o_depth_pass, o_depth_alpha,
            o_spots_sh, (perf && !spots_cast_shadows) ? 0 : o_spots_sh,
            vt_dith == kVtLodDithering ? 1 : 0,
            vt_veg == kVtVegetation ? 1 : 0, vt_dfx == kVtDeferredFX ? 1 : 0);
  return true;
}

void PatchWatchdogsTrafficConfig(uint8_t *base, u32 cfg_va, const char *tag) {
  const int8_t mode = WatchdogsPerfPresetMode();
  if (mode == 0 || !WatchdogsTrimFarTraffic() || !IsValidGuestPtrVa(cfg_va))
    return;
  std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
  if (g_wd_patched_traffic_cfg == cfg_va)
    return;
  u8 *cfg = base + cfg_va;
  if (u32(LoadCfgI32(cfg, 0)) != kVtTrafficConfig)
    return;
  const bool perf = (mode == 2);

  // Base pools only (+388 Vehicles, +444 Civilians); mission/script override pools (+724) stay untouched.
  u8 *veh_pool = cfg + 388u;
  u8 *civ_pool = cfg + 444u;
  const i32 o_veh_max = LoadCfgI32(veh_pool, 0);
  const i32 o_veh_var = LoadCfgI32(veh_pool, 8);
  const i32 o_civ_max = LoadCfgI32(civ_pool, 0);
  const i32 o_civ_var = LoadCfgI32(civ_pool, 8);
  const float o_veh_mod_out = LoadCfgF32(veh_pool, 32);
  const float o_civ_mod_out = LoadCfgF32(civ_pool, 32);

  auto scale_pool = [&](u8 *pool, i32 min_res) {
    const i32 max_r = LoadCfgI32(pool, 0);
    if (max_r > min_res)
      StoreCfgI32(pool, 0, std::max(min_res, i32(max_r * (perf ? 0.65f : 0.80f))));
    const i32 max_v = LoadCfgI32(pool, 8);
    if (max_v > 5)
      StoreCfgI32(pool, 8, std::max(5, i32(max_v * (perf ? 0.70f : 0.85f))));
    const float mod_out = LoadCfgF32(pool, 32);
    if (mod_out > 0.0f && std::isfinite(mod_out))
      StoreCfgF32(pool, 32, mod_out * (perf ? 0.50f : 0.75f));
    const float rad_out = LoadCfgF32(pool, 40);
    if (rad_out > 0.0f && std::isfinite(rad_out))
      StoreCfgF32(pool, 40, rad_out * (perf ? 0.65f : 0.82f));
  };
  scale_pool(veh_pool, 8);
  scale_pool(civ_pool, 10);

  // Base sources only (*(cfg+1072)); mission/script override sources (*(cfg+9888)) stay untouched.
  const u32 src_buf_va = LoadCfgU32(cfg, 1072u);
  const u16 src_cnt = LoadCfgU16(cfg, 1076u);
  i32 o_tr_f = 0, o_tr_b = 0, o_tr_un = 0, o_tr_fu = 0;
  i32 n_tr_f = 0, n_tr_b = 0, n_tr_un = 0, n_tr_fu = 0;
  float o_ped_blob = 0.0f, n_ped_blob = 0.0f;
  if (IsValidGuestPtrVa(src_buf_va) && src_cnt > 0 && src_cnt <= 16u) {
    for (u16 idx = 0; idx < 4u && idx < src_cnt; ++idx) {
      u8 *src = base + src_buf_va + u32(idx) * 628u;
      const float safe_r = LoadCfgF32(src, 12u);  // SafeSphere.Radius (never modified)
      const float safe_floor = (safe_r > 0.0f && std::isfinite(safe_r)) ? (safe_r + 10.0f) : 10.0f;
      auto scale_sphere = [&](u32 base_off, float mul) {
        const float r = LoadCfgF32(src, base_off + 4u);
        if (r > safe_floor && std::isfinite(r))
          StoreCfgF32(src, base_off + 4u, std::max(safe_floor, r * mul));
        const float ex = LoadCfgF32(src, base_off + 12u);
        if (ex > 0.0f && std::isfinite(ex))
          StoreCfgF32(src, base_off + 12u, ex * mul);
        const float rmax = LoadCfgF32(src, base_off + 28u);
        if (rmax > safe_floor && std::isfinite(rmax))
          StoreCfgF32(src, base_off + 28u, std::max(safe_floor, rmax * mul));
      };
      scale_sphere(20u, perf ? 0.72f : 0.85f);   // FirstSphere
      scale_sphere(104u, perf ? 0.68f : 0.82f);  // SecondSphere
      scale_sphere(164u, perf ? 0.65f : 0.80f);  // ThirdSphere

      if (u32(LoadCfgI32(src, 236u)) == kVtLaneBrowser) {
        if (idx == 0) {
          o_tr_f = LoadCfgI32(src, 240u);
          o_tr_b = LoadCfgI32(src, 248u);
          o_tr_un = LoadCfgI32(src, 456u);
          o_tr_fu = LoadCfgI32(src, 464u);
        }
        auto scale_i32 = [&](u32 off, float mul, i32 floor_v) {
          const i32 cur = LoadCfgI32(src, off);
          if (cur > floor_v)
            StoreCfgI32(src, off, std::max(floor_v, i32(cur * mul)));
        };
        scale_i32(240u, perf ? 0.72f : 0.85f, 45);  // DistanceFront
        scale_i32(248u, perf ? 0.55f : 0.75f, 30);  // DistanceBack
        scale_i32(256u, perf ? 0.75f : 0.85f, 65);  // distFront_at_max_speed
        scale_i32(272u, perf ? 0.55f : 0.75f, 35);  // distBack_at_max_speed
        scale_i32(456u, perf ? 0.65f : 0.82f, 55);  // UnspawnRadius
        scale_i32(464u, perf ? 0.60f : 0.80f, 90);  // ForcedUnspawnDistance
        if (idx == 0) {
          n_tr_f = LoadCfgI32(src, 240u);
          n_tr_b = LoadCfgI32(src, 248u);
          n_tr_un = LoadCfgI32(src, 456u);
          n_tr_fu = LoadCfgI32(src, 464u);
        }
      }
      if (u32(LoadCfgI32(src, 472u)) == kVtSpawnBlob) {
        const float blob_r = LoadCfgF32(src, 476u);
        if (idx == 1) o_ped_blob = blob_r;
        const float blob_floor = (safe_r > 0.0f && std::isfinite(safe_r)) ? (safe_r + 8.0f) : 8.0f;
        if (blob_r > blob_floor && std::isfinite(blob_r))
          StoreCfgF32(src, 476u, std::max(blob_floor, blob_r * (perf ? 0.70f : 0.85f)));
        if (idx == 1) n_ped_blob = LoadCfgF32(src, 476u);
        const float side_r = LoadCfgF32(src, 532u);
        if (side_r > 0.0f && std::isfinite(side_r))
          StoreCfgF32(src, 532u, side_r * (perf ? 0.60f : 0.80f));  // SideSectorWantedRatio
        const float back_r = LoadCfgF32(src, 540u);
        if (back_r > 0.0f && std::isfinite(back_r))
          StoreCfgF32(src, 540u, back_r * (perf ? 0.35f : 0.65f));  // BackSectorWantedRatio
      }
      const float fov_un = LoadCfgF32(src, 620u);
      if (fov_un > safe_floor && std::isfinite(fov_un))
        StoreCfgF32(src, 620u, std::max(safe_floor, fov_un * (perf ? 0.70f : 0.85f)));  // MinUnspawnRadiusFOV
    }
  }
  g_wd_patched_traffic_cfg = cfg_va;
  REXLOG_INFO("[renut] WatchDogs CTrafficConfig {} ({:#010x}) preset={}: "
            "VehPool max {}->{} var {}->{} outerMod {:.2f}->{:.2f} | "
            "CivPool max {}->{} var {}->{} outerMod {:.2f}->{:.2f} | "
            "Traffic front/back/unspawn/forced {}/{}/{}/{}->{}/{}/{}/{} | PedBlob {:.1f}->{:.1f}",
            tag, cfg_va, perf ? "performance" : "balanced",
            o_veh_max, LoadCfgI32(veh_pool, 0), o_veh_var, LoadCfgI32(veh_pool, 8), o_veh_mod_out, LoadCfgF32(veh_pool, 32),
            o_civ_max, LoadCfgI32(civ_pool, 0), o_civ_var, LoadCfgI32(civ_pool, 8), o_civ_mod_out, LoadCfgF32(civ_pool, 32),
            o_tr_f, o_tr_b, o_tr_un, o_tr_fu, n_tr_f, n_tr_b, n_tr_un, n_tr_fu, o_ped_blob, n_ped_blob);
}

void PatchWatchdogsCivilianOpt(uint8_t *base, u32 opt_va, const char *tag) {
  const int8_t mode = WatchdogsPerfPresetMode();
  if (mode == 0 || !WatchdogsTrimFarTraffic() || !IsValidGuestPtrVa(opt_va))
    return;
  std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
  if (g_wd_patched_civ_opt == opt_va)
    return;
  u8 *opt = base + opt_va;
  if (u32(LoadCfgI32(opt, 0)) != kVtCivilianOptSettings)
    return;
  const bool perf = (mode == 2);
  const float o_smin = LoadCfgF32(opt, 24u);
  const float o_smax = LoadCfgF32(opt, 32u);
  const float o_cloth = LoadCfgF32(opt, 40u);
  const i32 o_cmod = LoadCfgI32(opt, 48u);

  if (o_smin > 0.5f && std::isfinite(o_smin))
    StoreCfgF32(opt, 24u, std::min(o_smin, perf ? 10.0f : 14.0f));  // fSlicingMinDistance
  if (o_smax > 5.0f && std::isfinite(o_smax))
    StoreCfgF32(opt, 32u, std::min(o_smax, perf ? 26.0f : 36.0f));  // fSlicingMaxDistance
  if (o_cloth >= 0.0f && std::isfinite(o_cloth))
    StoreCfgF32(opt, 40u, std::max(o_cloth, perf ? 0.45f : 0.30f));  // ClothSizeLimitOnScreen
  if (o_cmod > 0)
    StoreCfgI32(opt, 48u, std::max(o_cmod, perf ? 8 : 6));  // ClothMaxModulo

  for (u32 idx : {1u, 2u, 6u, 7u}) {  // RaycastNavmesh, ComputeAvoidanceCone, Animation, FakeCrowd
    u8 *e = opt + 56u + idx * 40u;
    const float dmin = LoadCfgF32(e, 0u);
    const float dmax = LoadCfgF32(e, 8u);
    if (dmin > 1.0f && std::isfinite(dmin))
      StoreCfgF32(e, 0u, dmin * (perf ? 0.65f : 0.80f));
    if (dmax > 1.0f && std::isfinite(dmax))
      StoreCfgF32(e, 8u, dmax * (perf ? 0.65f : 0.80f));
    const i32 mmod = LoadCfgI32(e, 32u);
    if (mmod > 0)
      StoreCfgI32(e, 32u, std::min(16, mmod + (perf ? 2 : 1)));
  }
  g_wd_patched_civ_opt = opt_va;
  REXLOG_INFO("[renut] WatchDogs CCivilianOptimizationSettings {} ({:#010x}): "
            "SliceDist ({:.1f},{:.1f})->({:.1f},{:.1f}) ClothSize {:.2f}->{:.2f} ClothMod {}->{}",
            tag, opt_va, o_smin, o_smax, LoadCfgF32(opt, 24u), LoadCfgF32(opt, 32u),
            o_cloth, LoadCfgF32(opt, 40u), o_cmod, LoadCfgI32(opt, 48u));
}

void OnWatchdogsConfigLoaded(uint8_t *base, u32 cfg_va, const char *reason) {
  const int8_t mode = WatchdogsPerfPresetMode();
  if (mode == 0 || !IsValidGuestPtrVa(cfg_va))
    return;
  u8 *cfg = base + cfg_va;
  const u32 vt = u32(LoadCfgI32(cfg, 0));
  const bool perf = (mode == 2);
  if (vt == kVtEngineConfig) {
    std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
    if (PatchWatchdogsEngineConfig(cfg, cfg_va, reason, perf))
      g_wd_patched_engine_cfg = cfg_va;
    return;
  }
  if (vt == kVtRealtreeConfig) {
    std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
    if (PatchWatchdogsRealtreeConfig(cfg, cfg_va, reason, perf))
      g_wd_patched_realtree_cfg = cfg_va;
    return;
  }
  if (vt == kVtEngineServicesConfig) {
    std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
    if (PatchWatchdogsEngineServicesConfig(cfg, cfg_va, reason, perf))
      g_wd_patched_services_cfg = cfg_va;
    return;
  }
  if (vt != kVtRenderConfig)
    return;
  std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
  const bool disable_paraboloid = WatchdogsDisableParaboloid();
  const bool disable_depth_prepass = WatchdogsDisableDepthPrepass();
  const bool spots_cast_shadows = WatchdogsSpotsCastShadows();
  // Lock target shadow/reflection sizes synchronously on CConfig::Load and re-stamp identical sizes on CConfig::Reload.
  if (IsWatchdogsRenderConfigPatched(cfg, perf, disable_paraboloid, disable_depth_prepass, spots_cast_shadows,
                                     g_wd_expected_lod_scale)) {
    g_wd_patched_cfg = cfg_va;
  } else if (PatchOneWatchdogsRenderConfig(cfg, cfg_va, reason, perf, disable_paraboloid, true, g_wd_expected_lod_scale)) {
    g_wd_patched_cfg = cfg_va;
    g_wd_sizes_locked = true;
  }
  const u32 rend_va = LoadGuestU32(kGuestRendererGlobalVa);
  if (IsValidGuestPtrVa(rend_va)) {
    u8 *rend_ptr = base + rend_va;
    if (u32(LoadCfgI32(rend_ptr, 0)) == kVtRenderer) {
      const u32 copy_va = u32(LoadCfgI32(rend_ptr, 20));
      if (IsValidGuestPtrVa(copy_va) && copy_va != cfg_va) {
        u8 *copy_ptr = base + copy_va;
        // Wave 31: guard against double-scaling CRenderer::config when CConfig::Reload only reset global.
        if (IsWatchdogsRenderConfigPatched(copy_ptr, perf, disable_paraboloid, disable_depth_prepass,
                                           spots_cast_shadows, g_wd_expected_lod_scale)) {
          g_wd_patched_copy = copy_va;
        } else {
          float ignored = 0.0f;
          if (PatchOneWatchdogsRenderConfig(copy_ptr, copy_va, "CRenderer::config(sync)", perf,
                                            disable_paraboloid, true, ignored)) {
            g_wd_patched_copy = copy_va;
          }
        }
      }
    }
  }
}

void TryApplyWatchdogsRenderConfigPreset(uint8_t *base) {
  if (!base) return;
  g_guest_base.store(base, std::memory_order_relaxed);
  const int8_t mode = WatchdogsPerfPresetMode();
  if (mode == 0)
    return;
  std::lock_guard<std::mutex> lock(g_wd_preset_mutex);
  const bool perf = (mode == 2);
  const bool disable_paraboloid = WatchdogsDisableParaboloid();
  const bool disable_depth_prepass = WatchdogsDisableDepthPrepass();
  const bool spots_cast_shadows = WatchdogsSpotsCastShadows();

  static u32 verify_tick = 0;

  const u32 cfg_va = LoadGuestU32(kGuestRenderConfigGlobalVa);
  const u32 rend_va = LoadGuestU32(kGuestRendererGlobalVa);
  u32 copy_va = 0;
  if (IsValidGuestPtrVa(rend_va)) {
    if (u8 *rend_ptr = GuestPtr<u8>(rend_va); rend_ptr && u32(LoadCfgI32(rend_ptr, 0)) == kVtRenderer) {
      const u32 cand = u32(LoadCfgI32(rend_ptr, 20));
      if (IsValidGuestPtrVa(cand))
        copy_va = cand;
    }
  }

  // Periodically verify CRenderConfig / CEngineConfig / CRealtreeConfig weren't reset by UpdateCurrentQuality/reload.
  bool force_recheck = false;
  if ((++verify_tick % 60u) == 0u) {
    if (g_wd_patched_copy != 0 && copy_va == g_wd_patched_copy && g_wd_expected_lod_scale > 0.0f) {
      if (u8 *copy_ptr = GuestPtr<u8>(copy_va)) {
        if (u32(LoadCfgI32(copy_ptr, 0)) == kVtRenderConfig &&
            !IsWatchdogsRenderConfigPatched(copy_ptr, perf, disable_paraboloid, disable_depth_prepass,
                                            spots_cast_shadows, g_wd_expected_lod_scale)) {
          g_wd_patched_cfg = 0;
          g_wd_patched_copy = 0;
          force_recheck = true;
        }
      }
    }
    const u32 eng_va = LoadGuestU32(kGuestEngineConfigGlobalVa);
    if (IsValidGuestPtrVa(eng_va)) {
      if (u8 *eng_ptr = GuestPtr<u8>(eng_va); PatchWatchdogsEngineConfig(eng_ptr, eng_va, "global(check)", perf))
        g_wd_patched_engine_cfg = eng_va;
    }
    const u32 rt_va = LoadGuestU32(kGuestRealtreeConfigGlobalVa);
    if (rt_va != g_wd_patched_realtree_cfg && IsValidGuestPtrVa(rt_va)) {
      if (u8 *rt_ptr = GuestPtr<u8>(rt_va); PatchWatchdogsRealtreeConfig(rt_ptr, rt_va, "global", perf))
        g_wd_patched_realtree_cfg = rt_va;
    }
  }

  if (!force_recheck && (!cfg_va || cfg_va == g_wd_patched_cfg) && (!copy_va || copy_va == g_wd_patched_copy)) [[likely]]
    return;

  const bool allow_sz = g_wd_sizes_locked || (g_wd_patched_copy == 0 && copy_va == 0);
  if (cfg_va != g_wd_patched_cfg && IsValidGuestPtrVa(cfg_va)) {
    u8 *cfg_ptr = GuestPtr<u8>(cfg_va);
    if (IsWatchdogsRenderConfigPatched(cfg_ptr, perf, disable_paraboloid, disable_depth_prepass,
                                       spots_cast_shadows, g_wd_expected_lod_scale)) {
      g_wd_patched_cfg = cfg_va;
    } else if (PatchOneWatchdogsRenderConfig(cfg_ptr, cfg_va, "global", perf, disable_paraboloid, allow_sz,
                                             g_wd_expected_lod_scale)) {
      g_wd_patched_cfg = cfg_va;
      if (allow_sz)
        g_wd_sizes_locked = true;
    }
  }
  if (copy_va != g_wd_patched_copy && copy_va) {
    if (copy_va == cfg_va) {
      g_wd_patched_copy = copy_va;
    } else if (u8 *copy_ptr = GuestPtr<u8>(copy_va)) {
      const bool already_scaled =
          g_wd_patched_cfg != 0 &&
          IsWatchdogsRenderConfigPatched(copy_ptr, perf, disable_paraboloid, disable_depth_prepass,
                                         spots_cast_shadows, g_wd_expected_lod_scale);
      if (already_scaled) {
        g_wd_patched_copy = copy_va;
        REXLOG_INFO("[renut] WatchDogs CRenderConfig CRenderer::config ({:#010x}) already carries preset (LodScale={:.2f})",
                  copy_va, g_wd_expected_lod_scale);
      } else {
        float ignored = 0.0f;
        if (PatchOneWatchdogsRenderConfig(copy_ptr, copy_va, "CRenderer::config", perf, disable_paraboloid,
                                          g_wd_sizes_locked, ignored)) {
          g_wd_patched_copy = copy_va;
        }
      }
    }
  }
}

}  // namespace

namespace watchdogs::perf {

void TryApplyRenderConfigPreset(uint8_t *base) {
  TryApplyWatchdogsRenderConfigPreset(base);
}

}  // namespace watchdogs::perf

// TU4 (0.0.4.2) Disrupt config hooks (remapped from TU1 BanhMi93P/watchdogs-nx Wave 42)
REX_EXTERN(__imp__sub_8337D298);  // CConfig::Load (TU1: 0x832FBD08)
REX_HOOK_RAW(sub_8337D298) {
  g_guest_base.store(base, std::memory_order_relaxed);
  const u32 cfg_va = ctx.r3.u32;
  __imp__sub_8337D298(ctx, base);
  OnWatchdogsConfigLoaded(base, cfg_va, "CConfig::Load");
}

REX_EXTERN(__imp__sub_8337BD58);  // CConfig::Reload (TU1: 0x832FAF90)
REX_HOOK_RAW(sub_8337BD58) {
  g_guest_base.store(base, std::memory_order_relaxed);
  const u32 cfg_va = ctx.r3.u32;
  __imp__sub_8337BD58(ctx, base);
  OnWatchdogsConfigLoaded(base, cfg_va, "CConfig::Reload");
}

REX_EXTERN(__imp__sub_82ECD760);  // CTrafficConfig::OnPostLoad (TU1: 0x8266B068)
REX_HOOK_RAW(sub_82ECD760) {
  g_guest_base.store(base, std::memory_order_relaxed);
  PatchWatchdogsTrafficConfig(base, ctx.r3.u32, "CTrafficConfig::OnPostLoad");
  __imp__sub_82ECD760(ctx, base);
}

REX_EXTERN(__imp__sub_835263D8);  // GetCivilianOptimizationSettings (TU1: 0x8349E058)
REX_HOOK_RAW(sub_835263D8) {
  g_guest_base.store(base, std::memory_order_relaxed);
  __imp__sub_835263D8(ctx, base);
  if (ctx.r3.u32)
    PatchWatchdogsCivilianOpt(base, ctx.r3.u32, "GetCivilianOpt");
}
