#include <switch.h>

#include <cstdio>
#include <cstdarg>
#include <cstdint>
#include <cstring>
#include <sys/stat.h>
#include <cerrno>

#include "guest_memory_switch.h"

namespace {
constexpr size_t kWindowSize = 0x100000000ULL;
constexpr size_t kPageSize = 0x1000;
constexpr size_t kAliasAOffset = 0x10000000;
constexpr size_t kAliasBOffset = 0x20000000;
constexpr size_t kMappingOffset = 0x1000;
constexpr size_t kPages = 4;

FILE* g_log = nullptr;
bool g_ok = true;

void Log(const char* format, ...) {
  va_list args;
  va_start(args, format);
  if (g_log) {
    va_list copy;
    va_copy(copy, args);
    std::vfprintf(g_log, format, copy);
    std::fflush(g_log);
    va_end(copy);
  }
  std::vprintf(format, args);
  va_end(args);
}

bool Fail(const char* stage) {
  g_ok = false;
  Log("FAIL stage=%s last_result=0x%08X\n", stage, RexGmLastResult());
  return false;
}
}  // namespace

int main(int argc, char* argv[]) {
  (void)argc;
  (void)argv;
  consoleInit(nullptr);
  Result mount_rc = fsdevMountSdmc();
  if (mkdir("sdmc:/switch", 0777) != 0 && errno != EEXIST) Log("mkdir switch errno=%d\n", errno);
  if (mkdir("sdmc:/switch/watchdogs-nx", 0777) != 0 && errno != EEXIST) Log("mkdir watchdogs-nx errno=%d\n", errno);
  g_log = std::fopen("sdmc:/switch/watchdogs-nx/memory_probe.log", "w");
  Log("watchdogs-nx guest memory probe\n");
  Log("sdmc_mount=0x%08X log=%s\n", mount_rc,
      g_log ? "sdmc:/switch/watchdogs-nx/memory_probe.log" : "unavailable");
  if (!g_log) {
    Log("FAIL stage=log_open\n");
    consoleUpdate(nullptr);
    consoleExit(nullptr);
    return 2;
  }

  uint8_t* window = RexGmInit(kWindowSize);
  Log("RexGmInit size=0x%zX base=%p\n", kWindowSize, window);
  if (!window) {
    Fail("init");
    goto cleanup;
  }
  if (!RexGmAddView(window + kAliasAOffset, 0, kMappingOffset + kPages * kPageSize) ||
      !RexGmAddView(window + kAliasBOffset, 0, kMappingOffset + kPages * kPageSize)) {
    Fail("add_views");
    goto cleanup;
  }
  Log("views=A:%p B:%p mapping_offset=0x%zX\n", window + kAliasAOffset,
      window + kAliasBOffset, kMappingOffset);

  if (!RexGmCommit(kMappingOffset, kPages * kPageSize, REX_GM_WRITE)) {
    Fail("commit");
    goto cleanup;
  }
  Log("commit bytes=0x%zX committed=0x%zX chunks=%zu\n",
      kPages * kPageSize, RexGmCommittedBytes(), RexGmChunkCount());

  for (size_t page = 0; page < kPages; ++page) {
    const size_t delta = kMappingOffset + page * kPageSize;
    uint8_t* a = window + kAliasAOffset + delta;
    uint8_t* b = window + kAliasBOffset + delta;
    RexGmFaultIn(reinterpret_cast<uint64_t>(a));
    RexGmFaultIn(reinterpret_cast<uint64_t>(b));
    uint8_t* aliases[] = {a, b};
    for (uint8_t* alias : aliases) {
      MemoryInfo info{};
      u32 page_info = 0;
      const Result query = svcQueryMemory(&info, &page_info, reinterpret_cast<uint64_t>(alias));
      if (R_FAILED(query) || (info.perm & Perm_Rw) != Perm_Rw) {
        Log("alias_query address=%p result=0x%08X permission=%u\n", alias, query, info.perm);
        Fail("map_aliases");
        goto cleanup;
      }
    }
    const uint32_t first = 0xA5000000u | static_cast<uint32_t>(page);
    const uint32_t second = 0x5A000000u | static_cast<uint32_t>(page);
    std::memcpy(a, &first, sizeof(first));
    uint32_t observed = 0;
    std::memcpy(&observed, b, sizeof(observed));
    if (observed != first) {
      Log("alias_mismatch direction=A_to_B page=%zu expected=0x%08X actual=0x%08X\n",
          page, first, observed);
      Fail("alias_read_a_to_b");
      goto cleanup;
    }
    std::memcpy(b, &second, sizeof(second));
    std::memcpy(&observed, a, sizeof(observed));
    if (observed != second) {
      Log("alias_mismatch direction=B_to_A page=%zu expected=0x%08X actual=0x%08X\n",
          page, second, observed);
      Fail("alias_read_b_to_a");
      goto cleanup;
    }
    Log("page=%zu alias_rw=PASS\n", page);
  }
  Log("PASS RexGmInit+commit+view_alias+read_write\n");

cleanup:
  if (window) RexGmShutdown();
  Log("shutdown complete\n");
  std::fclose(g_log);
  g_log = nullptr;
  consoleUpdate(nullptr);
  consoleExit(nullptr);
  fsdevUnmountAll();
  return g_ok ? 0 : 1;
}
