#pragma once

// Switch-only guest codegen overrides (included right after watchdogs_pch.h in watchdogs_recomp).
// Every mfmsr/mtmsrd pair in Watch Dogs wraps lwarx/ldarx + stwcx./stdcx., which ReXGlue already
// lowers to atomic compare-and-swap on AArch64. Replacing the process-wide global_critical_region
// mutex with lockless no-ops eliminates cross-thread serialization across 2,455 CAS sites
// (ported from Vasin228/jc2nx p029).
#if defined(REX_PLATFORM_SWITCH) || defined(__SWITCH__)
#undef REX_CHECK_GLOBAL_LOCK
#undef REX_ENTER_GLOBAL_LOCK
#undef REX_LEAVE_GLOBAL_LOCK
#define REX_CHECK_GLOBAL_LOCK() (0x8000ull)
#define REX_ENTER_GLOBAL_LOCK() \
  do {                          \
  } while (0)
#define REX_LEAVE_GLOBAL_LOCK() \
  do {                          \
  } while (0)
#endif
