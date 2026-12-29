// Watch Dogs' graphics settings: the "quality" preset, single settings by name (watchdogs_tune), presets that can change
// while the game runs, and a test that goes through several of them on its own and logs what each costs
// (watchdogs_bench).
//
// Included by device.cpp inside its anonymous namespace, after the config words' helpers and before the presets.
//
// Every word a preset writes is remembered with the value the game had there. So a preset is always computed from the
// game's own values: writing it twice, or another one after it, cannot scale a value that was scaled already.
#pragma once

struct WdSlot {
  u32 orig = 0;     // the game's own value
  u32 written = 0;  // what a preset put there
};
std::unordered_map<const u8 *, WdSlot> g_wd_slots;  // g_wd_preset_config_mutex

constexpr u32 kRenderConfigSize = 2604;

u32 WdRawWord(const u8 *p) { return u32(*reinterpret_cast<const be_u32 *>(p)); }

// The game's own value of a word, whether a preset wrote it or not. A word that holds something else than what was written
// was set anew by the game (a reload of the config): that is its own value then.
u32 WdOrigWord(const u8 *p) {
  const u32 now = WdRawWord(p);
  const auto it = g_wd_slots.find(p);
  return it != g_wd_slots.end() && it->second.written == now ? it->second.orig : now;
}

void WdWriteWord(u8 *p, u32 value) {
  const u32 now = WdRawWord(p);
  const auto [it, fresh] = g_wd_slots.try_emplace(p, WdSlot{now, value});
  if (!fresh) {
    if (it->second.written != now)
      it->second.orig = now;
    it->second.written = value;
  }
  *reinterpret_cast<be_u32 *>(p) = value;
}

// Whether the words a preset wrote at these offsets still hold that (words it did not write do not count).
bool WdIntact(const u8 *object, std::initializer_list<u32> offsets) {
  for (const u32 off : offsets) {
    const auto it = g_wd_slots.find(object + off);
    if (it != g_wd_slots.end() && it->second.written != WdRawWord(object + off))
      return false;
  }
  return true;
}
// Whether anything was written into an object at all.
bool WdHasSlots(const u8 *object, u32 size) {
  for (u32 off = 0; off < size; off += 4)
    if (g_wd_slots.contains(object + off))
      return true;
  return false;
}

// Sizes of textures the game makes once from these words, and the number of cascades their atlas is made for: written at
// the start only, never by a preset that comes later.
constexpr bool WdStartOnly(u32 off) {
  switch (off) {
  case 1088 + 40: case 1088 + 44:                                    // ReflectionTextureSizeX, Y
  case 1168 + 32:                                                    // ParaboloidReflectionTextureSize
  case 1744 + 52: case 1744 + 280: case 1744 + 284: case 1744 + 292: // CascadesNum, ShadowMapSize, CSM, god rays
  case 1744 + 372: case 1744 + 408:                                  // StaticShadowMapSize, FSMShadowMapSize
  case 2548: case 2552:                                              // WaterHeightfieldTextureSize, Length
    return true;
  }
  return false;
}

// The game's own values back into a render config, but for the words above.
void WdRestoreRenderConfig(u8 *cfg) {
  for (u32 off = 0; off < kRenderConfigSize; off += 4) {
    if (WdStartOnly(off))
      continue;
    const auto it = g_wd_slots.find(cfg + off);
    if (it == g_wd_slots.end())
      continue;
    if (it->second.written == WdRawWord(cfg + off))
      *reinterpret_cast<be_u32 *>(cfg + off) = it->second.orig;
    g_wd_slots.erase(it);
  }
}

// The renderer keeps a copy of the config it was started with. A copy of written words gets the original's slots, so the
// game's own values are known there too.
void WdAdoptCopy(const u8 *from, u8 *to) {
  for (u32 off = 0; off < kRenderConfigSize; off += 4) {
    const auto it = g_wd_slots.find(from + off);
    if (it != g_wd_slots.end() && it->second.written == WdRawWord(to + off))
      g_wd_slots.insert_or_assign(to + off, WdSlot(it->second));
  }
}

struct WdField {
  const char *name;
  u32 off;
  char type;  // 'i' a whole number or a switch, 'f' a float
};
constexpr WdField kWdFields[] = {
#include "wd_fields.inc"
};
const WdField *WdFieldNamed(std::string_view name) {
  for (const WdField &f : kWdFields)
    if (name == f.name)
      return &f;
  return nullptr;
}

// The "quality" preset: far closer to the Xbox 360's own picture than the port's two others. A rule is the game's value
// kept in bounds: times a (kMul), at most a (kMin), at least a (kMax), times a and at most / at least b, or a itself.
enum WdOp : u8 { kSet, kMul, kMin, kMax, kMulMin, kMulMax };
struct WdRule {
  const char *name;
  WdOp op;
  float a, b;
};
constexpr WdRule kWdQuality[] = {
    // Left out as in "balanced": passes that cost far more than they show on this GPU.
    {"DepthOfField", kSet, 0}, {"MotionBlur", kSet, 0}, {"VelocityMotionBlur", kSet, 0}, {"ProjectedClouds", kSet, 0},
    {"FogHalfRes", kSet, 1}, {"DepthPassEnableAlpha", kSet, 0}, {"DisableTerrainDecalDepth", kSet, 1},
    {"HighQualityParticles", kSet, 0}, {"HighQualityEnvironmentDOF", kSet, 0}, {"RainLighting", kSet, 0},
    {"RainDensityFactor", kMul, 0.8f}, {"FacadeBackfaceCullingMinDistance", kMin, 8},
    {"SkinSSSSamples", kSet, 0}, {"HairFilterSamples", kSet, 0}, {"AmbianceParticlesMaxStarted", kMin, 16},
    // The edges: the game's own FXAA, its cheapest level.
    {"FXAAQualityLevel", kSet, 1}, {"UseSSAO", kSet, 0},
    // Water.
    {"WaterReflectionSizeThreshold", kMax, 5}, {"WaterReflectionQuality", kSet, 0}, {"DisableSplinesInReflection", kSet, 1},
    {"ReflectionMaxDistanceScaleModifier", kMin, 0.65f}, {"ReflectionTextureSizeX", kMin, 384},
    {"ReflectionTextureSizeY", kMin, 384},
    // Reflections on cars and windows (when they are on: watchdogs_disable_paraboloid_reflections).
    {"ParaboloidReflectionGeometryLevel", kSet, 0}, {"ParaboloidReflectionSizeThreshold", kMulMax, 2, 6},
    {"ParaboloidReflectionMaxDistanceScaleModifier", kMin, 0.55f}, {"ParaboloidReflectionCullingSize", kMax, 96},
    {"ParaboloidReflectionRenderDownward", kSet, 0}, {"ParaboloidReflectionSampleShadow", kSet, 0},
    // Plants.
    {"RealTreeCsmExcludeMask", kSet, 0x8}, {"ClusterCsmExcludeMask", kSet, 0xC}, {"VegetationDisplacementEnabled", kSet, 0},
    {"VegetationCollisionSphereMaxCount", kSet, 0}, {"VegetationWindDistanceScale", kMin, 0.6f},
    {"LeavesRatio", kMul, 0.85f}, {"RealTreeCapsMaxDistance", kMin, 60}, {"RealTreesLodScale", kMul, 1.0f},
    {"ClustersLodScale", kMul, 1.0f}, {"ClusterZoomFactorScale", kMin, 0.75f}, {"VegetationLodScale", kMul, 1.0f},
    {"RealTreeLeafMinSize", kMax, 0.02f}, {"RealTreeNodeMinSize", kMax, 0.02f},
    {"RealtreeShadowMinLODLeaf", kMax, 1}, {"RealtreeShadowMinLODTrunk", kMax, 1},
    {"RealTreeMinSizeShadowScale", kMax, 1.5f}, {"ClusterObjectMinSizeShadowScale", kMax, 1.5f},
    {"ClusterObjectMinSize", kMulMax, 1.3f, 0.02f}, {"ClusterObjectMinSizeDetail", kMax, 0.03f},
    // Ground.
    {"TerrainLodScale", kMul, 1.0f}, {"TerrainDetailViewDistance", kMulMin, 0.85f, 420},
    {"TerrainDetailBlendViewDistance", kMulMin, 0.85f, 75},
    // Objects: how large one has to be on the screen, how near it turns into its simpler model (the larger LodScale, the
    // nearer), how near it is dropped (KillLodScale, the same way).
    {"LodScale", kMul, 1.0f}, {"KillLodScale", kMul, 1.0f}, {"DetailDistanceScaleModifier", kMul, 0.70f},
    {"SceneObjectMinSize", kMulMax, 1.3f, 0.015f}, {"SceneObjectDepthPassMinSize", kMulMax, 1.4f, 0.03f},
    {"SceneObjectMinSizeDetail", kMulMax, 1.4f, 0.03f}, {"SceneObjectMinSizeShadowScale", kMax, 1.5f},
    {"FSMObjectMinSize", kMulMax, 1.4f, 0.04f}, {"FSMRealTreeMinSize", kMulMax, 1.4f, 0.04f},
    {"MaxDecalCount", kMin, 80}, {"MaxDecalCountPerType", kMin, 24}, {"DisableClusterProjectedDecal", kSet, 1},
    {"DecalCullingNear", kMul, 0.8f}, {"DecalCullingFar", kMul, 0.8f}, {"SplineDecalCullingNear", kMul, 0.8f},
    {"SplineDecalCullingFar", kMul, 0.8f}, {"GenericDecalFadeRange", kMul, 0.8f},
    // Buildings: "performance" drops them at 155 m and shows the plain model from 38 m on.
    {"BuildingKillDistance", kMin, 900}, {"BuildingWorldKillDistance", kMin, 1500},
    {"BuildingSwitchDistance", kMin, 110}, {"BuildingRoofSwitchDistance", kMin, 480},
    {"DisableLODDithering", kSet, 1},
    // Shadows: three cascades of the game's own size that reach 95 m (two that reach 55 m in "performance").
    {"DisableShadowGenTerrain", kSet, 1}, {"CascadesNum", kMin, 3}, {"SunShadowRange0", kSet, 8},
    {"SunShadowRange1", kSet, 28}, {"SunShadowRange2", kSet, 95}, {"SunShadowRange3", kSet, 95},
    {"ShadowMapSize", kMin, 512}, {"FSMShadowMapSize", kMin, 768}, {"GodRaysShadowMapSize", kMin, 256},
    {"StaticShadowMapSize", kMin, 192}, {"SoftShadows", kSet, 0}, {"MinProjectedRatio", kMax, 0.06f},
    {"ForceLeafSingleSlice", kSet, 1}, {"AlwaysUpdateNewStaticShadowMaps", kSet, 0}, {"ShadowBilateralBlur", kSet, 0},
    {"ShadowBilateralBlurNumSamples", kMin, 3}, {"LeavesShadowRatio", kMul, 0.6f},
    {"MinObjectSizeCSM0", kMulMax, 1.3f, 0.2f}, {"MinObjectSizeCSM1", kMulMax, 1.3f, 0.6f},
    {"MinObjectSizeCSM2", kMulMax, 1.3f, 1.5f}, {"MinObjectSizeCSM3", kMulMax, 1.3f, 2.5f},
    {"MinRealTreeSizeCSM0", kMulMax, 1.3f, 0.3f}, {"MinRealTreeSizeCSM1", kMulMax, 1.3f, 0.9f},
    {"MinRealTreeSizeCSM2", kMulMax, 1.3f, 2.0f}, {"MinRealTreeSizeCSM3", kMulMax, 1.3f, 3.5f},
    {"MaxStaticShadowMaps", kMin, 4}, {"ShadowOmniSpotMinCoverage", kMulMax, 1.5f, 0.08f},
    {"FSMShadowRange", kMul, 0.75f}, {"LRShadowKillDistanceScale", kMul, 0.75f},
};

float WdRuleValue(const WdRule &r, float v) {
  switch (r.op) {
  case kSet: return r.a;
  case kMul: return v * r.a;
  case kMin: return std::min(v, r.a);
  case kMax: return std::max(v, r.a);
  case kMulMin: return std::min(v * r.a, r.b);
  case kMulMax: return std::max(v * r.a, r.b);
  }
  return v;
}

void WdStoreField(u8 *cfg, const WdField &f, float v) {
  WdWriteWord(cfg + f.off, f.type == 'f' ? std::bit_cast<u32>(v) : u32(i32(std::lround(v))));
}
float WdOrigField(const u8 *cfg, const WdField &f) {
  const u32 word = WdOrigWord(cfg + f.off);
  return f.type == 'f' ? std::bit_cast<float>(word) : float(i32(word));
}

struct WdOverride {
  const WdField *field;
  float value;
};
// A set of the test, or what the toml asks for: a preset and single settings on top of it.
struct WdSet {
  std::string name;
  int8_t mode = -1;  // WatchdogsPerfPresetMode's numbers; -1: the preset the game was started with
  int aniso = -1;    // "aniso=4": the renderer's texture filtering (banjo_renut_anisotropy_cap); -1: the key's
  float detail = -1.0f;  // "auto, detail=0.5": the automatic preset held there; -1: it finds its own
  std::vector<WdOverride> overrides;
};
std::vector<WdOverride> g_wd_overrides;  // g_wd_preset_config_mutex: on top of whichever preset is on

int8_t WdModeNamed(std::string_view p) {
  if (p == "performance") return 2;
  if (p == "balanced") return 1;
  if (p == "quality") return 3;
  if (p == "auto") return 4;
  if (p == "off" || p == "original") return 0;
  return -1;
}
const char *WdModeName(int8_t mode) {
  return mode == 4 ? "auto" : mode == 3 ? "quality" : mode == 2 ? "performance" : mode == 1 ? "balanced" : "original";
}

// "quality, BuildingKillDistance=1900, UseSSAO=1": presets by name, settings by the game's own names.
WdSet WdParseSet(std::string_view text) {
  WdSet set;
  size_t at = 0;
  while (at < text.size()) {
    const size_t end = std::min(text.find_first_of(",;\n", at), text.size());
    std::string_view part = text.substr(at, end - at);
    at = end + 1;
    while (!part.empty() && part.front() == ' ') part.remove_prefix(1);
    while (!part.empty() && part.back() == ' ') part.remove_suffix(1);
    if (part.empty())
      continue;
    if (!set.name.empty())
      set.name += ' ';
    set.name += part;
    const size_t eq = part.find('=');
    if (eq == std::string_view::npos) {
      const int8_t mode = WdModeNamed(part);
      if (mode >= 0)
        set.mode = mode;
      else
        RGPU_WARN("[wd] no preset is called '{}'", part);
      continue;
    }
    std::string_view key = part.substr(0, eq);
    while (!key.empty() && key.back() == ' ') key.remove_suffix(1);
    if (key == "aniso") {
      set.aniso = std::atoi(std::string(part.substr(eq + 1)).c_str());
      continue;
    }
    if (key == "detail") {
      set.detail = std::clamp(std::strtof(std::string(part.substr(eq + 1)).c_str(), nullptr), 0.0f, 1.0f);
      continue;
    }
    const WdField *field = WdFieldNamed(key);
    if (!field) {
      RGPU_WARN("[wd] the game has no graphics setting called '{}'", key);
      continue;
    }
    set.overrides.push_back({field, std::strtof(std::string(part.substr(eq + 1)).c_str(), nullptr)});
  }
  return set;
}

void WdWriteOverrides(u8 *cfg, bool start) {
  for (const WdOverride &o : g_wd_overrides)
    if (start || !WdStartOnly(o.field->off))
      WdStoreField(cfg, *o.field, o.value);
}

void WdWriteQuality(u8 *cfg, bool start, bool disable_paraboloid, bool disable_depth_prepass, bool spots_cast_shadows) {
  for (const WdRule &r : kWdQuality) {
    const WdField *f = WdFieldNamed(r.name);
    if (!f || (WdStartOnly(f->off) && !start))
      continue;
    WdStoreField(cfg, *f, WdRuleValue(r, WdOrigField(cfg, *f)));
  }
  WdWriteWord(cfg + 1168 + 12, disable_paraboloid ? 1 : 0);  // DisableParaboloidReflection
  if (disable_depth_prepass)
    WdWriteWord(cfg + 944 + 12, 0);  // DepthPassMode
  if (!spots_cast_shadows)
    WdWriteWord(cfg + 1744 + 332, 0);  // SpotsCastShadows
}

// Every setting with the game's value and the one written, once a preset is on: the test runs read it.
void WdLogConfig(const u8 *cfg, const char *tag) {
  std::string line;
  for (const WdField &f : kWdFields) {
    const u32 orig = WdOrigWord(cfg + f.off), now = WdRawWord(cfg + f.off);
    const auto text = [&](u32 word) {
      return f.type == 'f' ? fmt::format("{:.4g}", std::bit_cast<float>(word)) : fmt::format("{}", i32(word));
    };
    line += orig == now ? fmt::format(" {}={}", f.name, text(now)) : fmt::format(" {}={}->{}", f.name, text(orig), text(now));
    if (line.size() > 1500) {
      RGPU_INFO("[wd] {}:{}", tag, line);
      line.clear();
    }
  }
  if (!line.empty())
    RGPU_INFO("[wd] {}:{}", tag, line);
}
