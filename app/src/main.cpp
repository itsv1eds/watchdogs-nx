// watchdogs - ReXGlue Recompiled Project

#include "generated/game/watchdogs_init.h"

#include <rex/cvar.h>
#include <rex/hook.h>
#include <rex/ppc.h>

#include "watchdogs_app.h"
#include "watchdogs_perf_preset.h"

REXCVAR_DEFINE_BOOL(watchdogs_unlock_fps, true, "WatchDogs/Performance",
                    "Bypass Watch Dogs' 30 FPS guest busy-yield frame limiter so menus and light scenes run up to 60 FPS");

// sub_824219F8 (TU4 0.0.4.2; base 0.0.0.2 was sub_824019F0) spins in NtYieldExecution until
// (now - *(u64*)(r3 + 208)) >= 1/30 s when *(u8*)(r3 + 8) == 0,
// then immediately overwrites *(u64*)(r3 + 208) = now before running variable-dt frame logic.
// Zeroing *(u64*)(r3 + 208) on entry skips the 33.3 ms busy-yield cap without altering multi-threaded dispatch or simulation dt.
REX_EXTERN(__imp__sub_824219F8);
REX_HOOK_RAW(sub_824219F8) {
  watchdogs::perf::TryApplyRenderConfigPreset(base);
  if (REXCVAR_GET(watchdogs_unlock_fps) && ctx.r3.u32 != 0 && REX_LOAD_U8(ctx.r3.u32 + 8) == 0) {
    REX_STORE_U64(ctx.r3.u32 + 208, 0);
  }
  __imp__sub_824219F8(ctx, base);
}

REX_DEFINE_APP(watchdogs, WatchdogsApp::Create)
