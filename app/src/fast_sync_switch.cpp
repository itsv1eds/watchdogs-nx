// Switch fast kernel sync + guest thread priority boost
// (ported from Vasin228/jc2nx p029).

#if defined(__SWITCH__)

#include "../include/fast_sync.h"

#include <rex/cvar.h>
#include <rex/ppc.h>
#include <rex/system/kernel_state.h>
#include <rex/system/xobject.h>
#include <rex/system/xthread.h>

#include <atomic>
#include <cstdint>
#include <cstring>

REXCVAR_DEFINE_BOOL(watchdogs_fast_sync, true, "WatchDogs/Performance",
                    "Service unnamed Xbox 360 Event/Semaphore handles directly via libnx Mutex/CondVar");

REXCVAR_DEFINE_BOOL(watchdogs_boost_guest_prio, true, "WatchDogs/Performance",
                    "Boost Switch guest XThread priority from 0x3B to 0x2D (just below present 0x2C / audio 0x2B)");

namespace {

inline void MaybeBoostGuestPriority() noexcept {
  static thread_local bool t_checked = false;
  if (t_checked) return;
  t_checked = true;
  if (!REXCVAR_GET(watchdogs_boost_guest_prio)) return;
  if (!rex::system::XThread::IsInThread()) return;
  s32 prio = 0;
  if (R_SUCCEEDED(svcGetThreadPriority(&prio, CUR_THREAD_HANDLE)) && prio == 0x3B) {
    // 0x2D sits directly below REX_SWITCH_PRIO_PRESENT (0x2C) and REX_SWITCH_PRIO_AUDIO (0x2B),
    // giving guest threads fast wakeup latency without starving audio or presentation.
    (void)svcSetThreadPriority(CUR_THREAD_HANDLE, 0x2D);
  }
}

}  // namespace

extern "C" {

void __real___imp__NtCreateEvent(PPCContext& ctx, uint8_t* base);
void __real___imp__NtCreateSemaphore(PPCContext& ctx, uint8_t* base);
void __real___imp__NtSetEvent(PPCContext& ctx, uint8_t* base);
void __real___imp__NtClearEvent(PPCContext& ctx, uint8_t* base);
void __real___imp__NtReleaseSemaphore(PPCContext& ctx, uint8_t* base);
void __real___imp__NtWaitForSingleObjectEx(PPCContext& ctx, uint8_t* base);
void __real___imp__NtWaitForMultipleObjectsEx(PPCContext& ctx, uint8_t* base);
void __real___imp__NtClose(PPCContext& ctx, uint8_t* base);

void __wrap___imp__NtCreateEvent(PPCContext& ctx, uint8_t* base) {
  MaybeBoostGuestPriority();
  if (REXCVAR_GET(watchdogs_fast_sync)) {
    const uint32_t obj_attr = ctx.r4.u32;
    uint32_t name_ptr = 0u;
    if (obj_attr != 0u) {
      uint32_t be_name = 0u;
      std::memcpy(&be_name, base + obj_attr + 4u, sizeof(be_name));
      name_ptr = __builtin_bswap32(be_name);
    }
    if (name_ptr == 0u) {
      const uint32_t h =
          watchdogs::fast_sync::CreateEventFast(base, ctx.r3.u32, ctx.r5.u32, ctx.r6.u32);
      if (h != 0u) {
        ctx.r3.u64 = watchdogs::fast_sync::kStatusSuccess;
        return;
      }
    }
  }
  __real___imp__NtCreateEvent(ctx, base);
}

void __wrap___imp__NtCreateSemaphore(PPCContext& ctx, uint8_t* base) {
  MaybeBoostGuestPriority();
  if (REXCVAR_GET(watchdogs_fast_sync)) {
    const uint32_t obj_attr = ctx.r4.u32;
    uint32_t name_ptr = 0u;
    if (obj_attr != 0u) {
      uint32_t be_name = 0u;
      std::memcpy(&be_name, base + obj_attr + 4u, sizeof(be_name));
      name_ptr = __builtin_bswap32(be_name);
    }
    if (name_ptr == 0u) {
      uint32_t status = 0u;
      const uint32_t h = watchdogs::fast_sync::CreateSemaphoreFast(
          base, ctx.r3.u32, ctx.r5.s32, ctx.r6.s32, status);
      if (h != 0u || status != 0u) {
        ctx.r3.u64 = status;
        return;
      }
    }
  }
  __real___imp__NtCreateSemaphore(ctx, base);
}

void __wrap___imp__NtSetEvent(PPCContext& ctx, uint8_t* base) {
  MaybeBoostGuestPriority();
  const uint32_t h = ctx.r3.u32;
  if (watchdogs::fast_sync::IsFastHandle(h)) {
    ctx.r3.u64 = watchdogs::fast_sync::SetEventFast(base, h, ctx.r4.u32);
    return;
  }
  __real___imp__NtSetEvent(ctx, base);
}

void __wrap___imp__NtClearEvent(PPCContext& ctx, uint8_t* base) {
  const uint32_t h = ctx.r3.u32;
  if (watchdogs::fast_sync::IsFastHandle(h)) {
    ctx.r3.u64 = watchdogs::fast_sync::ClearEventFast(h);
    return;
  }
  __real___imp__NtClearEvent(ctx, base);
}

void __wrap___imp__NtReleaseSemaphore(PPCContext& ctx, uint8_t* base) {
  MaybeBoostGuestPriority();
  const uint32_t h = ctx.r3.u32;
  if (watchdogs::fast_sync::IsFastHandle(h)) {
    ctx.r3.u64 = watchdogs::fast_sync::ReleaseSemaphoreFast(base, h, ctx.r4.s32, ctx.r5.u32);
    return;
  }
  __real___imp__NtReleaseSemaphore(ctx, base);
}

void __wrap___imp__NtWaitForSingleObjectEx(PPCContext& ctx, uint8_t* base) {
  MaybeBoostGuestPriority();
  const uint32_t h = ctx.r3.u32;
  if (watchdogs::fast_sync::IsFastHandle(h)) {
    ctx.r3.u64 = watchdogs::fast_sync::WaitSingleFast(base, h, ctx.r6.u32);
    return;
  }
  __real___imp__NtWaitForSingleObjectEx(ctx, base);
}

void __wrap___imp__NtWaitForMultipleObjectsEx(PPCContext& ctx, uint8_t* base) {
  MaybeBoostGuestPriority();
  const uint32_t count = ctx.r3.u32;
  const uint32_t handles_ptr = ctx.r4.u32;
  const uint32_t wait_type = ctx.r5.u32;
  const uint32_t timeout_ptr = ctx.r8.u32;
  if (count == 0u || count > 64u || handles_ptr == 0u) {
    ctx.r3.u64 = watchdogs::fast_sync::kStatusInvalidParameter;
    return;
  }
  uint32_t handles[64]{};
  uint32_t fast_cnt = 0u;
  for (uint32_t i = 0u; i < count; ++i) {
    uint32_t be_h = 0u;
    std::memcpy(&be_h, base + handles_ptr + i * 4u, sizeof(be_h));
    handles[i] = __builtin_bswap32(be_h);
    if (watchdogs::fast_sync::IsFastHandle(handles[i])) {
      ++fast_cnt;
    }
  }
  if (fast_cnt == count) {
    ctx.r3.u64 =
        watchdogs::fast_sync::WaitMultipleAllFast(base, count, handles, wait_type, timeout_ptr);
    return;
  }
  if (fast_cnt == 0u) {
    __real___imp__NtWaitForMultipleObjectsEx(ctx, base);
    return;
  }
  // Mixed fast + kernel handles fallback: poll both fast and real objects with 250us slice.
  bool has_timeout = false;
  uint64_t rel_ns = UINT64_MAX;
  watchdogs::fast_sync::ReadTimeoutNs(base, timeout_ptr, has_timeout, rel_ns);
  const uint64_t deadline =
      has_timeout ? (armGetSystemTick() + watchdogs::fast_sync::NsToSysTicks(rel_ns)) : UINT64_MAX;
  auto* ks = rex::system::kernel_state();
  auto* obj_table = ks ? ks->object_table() : nullptr;
  for (;;) {
    if (wait_type != 0u) {
      for (uint32_t i = 0u; i < count; ++i) {
        if (watchdogs::fast_sync::IsFastHandle(handles[i])) {
          if (watchdogs::fast_sync::TryAcquireFastZero(handles[i]) ==
              watchdogs::fast_sync::kStatusSuccess) {
            ctx.r3.u64 = i;
            return;
          }
        } else if (obj_table) {
          auto obj = obj_table->LookupObject<rex::system::XObject>(handles[i]);
          uint64_t zero = 0ull;
          if (obj && obj->Wait(3, 1, 0, &zero) == 0u) {
            ctx.r3.u64 = i;
            return;
          }
        }
      }
    }
    if (has_timeout && (rel_ns == 0ull || armGetSystemTick() >= deadline)) {
      ctx.r3.u64 = watchdogs::fast_sync::kStatusTimeout;
      return;
    }
    svcSleepThread(250000ULL);
  }
}

void __wrap___imp__NtClose(PPCContext& ctx, uint8_t* base) {
  const uint32_t h = ctx.r3.u32;
  if (watchdogs::fast_sync::IsFastHandle(h)) {
    ctx.r3.u64 = watchdogs::fast_sync::CloseSlot(h) ? watchdogs::fast_sync::kStatusSuccess
                                                    : watchdogs::fast_sync::kStatusInvalidHandle;
    return;
  }
  __real___imp__NtClose(ctx, base);
}

}  // extern "C"

#endif  // defined(__SWITCH__)
