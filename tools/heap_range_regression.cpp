#include <cstdint>
#include <cstdio>

#include <rex/system/xmemory.h>

namespace {

class TestHeap : public rex::memory::BaseHeap {
 public:
  using BaseHeap::Initialize;

 protected:
  std::unique_lock<std::recursive_mutex> AcquireHostPageReconcileLock() const override {
    return {};
  }
};

}  // namespace

int main() {
  using namespace rex::memory;

  Memory memory;
  constexpr uint32_t kPageSize = 0x10000;
  constexpr uint32_t kReserve = kMemoryAllocationReserve;
  constexpr uint32_t kNoAccess = kMemoryProtectNoAccess;
  uint32_t address = 0;

  // The final 4 KB of this requested range cannot hold a complete 64 KB page.
  // Top-down allocation must therefore stay at 0x19000000.
  TestHeap physical_window;
  physical_window.Initialize(&memory, nullptr, HeapType::kGuestPhysical, 0x19000000,
                             0x30000, kPageSize);
  if (!physical_window.AllocRange(0x19000000, 0x19010FFF, kPageSize, kPageSize,
                                  kReserve, kNoAccess, true, &address) ||
      address != 0x19000000) {
    std::fprintf(stderr, "unexpected allocation for max 0x19010FFF: 0x%08X\n", address);
    return 1;
  }

  // Exercise a heap whose inclusive end is UINT32_MAX. The range arithmetic
  // must retain the final page without wrapping the end to zero.
  TestHeap top_of_address_space;
  top_of_address_space.Initialize(&memory, nullptr, HeapType::kGuestPhysical, 0xFFFF0000,
                                  0x10000, kPageSize);
  address = 0;
  if (!top_of_address_space.AllocRange(0xFFFF0000, 0xFFFFFFFF, kPageSize, kPageSize,
                                      kReserve, kNoAccess, true, &address) ||
      address != 0xFFFF0000) {
    std::fprintf(stderr, "unexpected allocation for max 0xFFFFFFFF: 0x%08X\n", address);
    return 1;
  }

  std::puts("inclusive heap range boundaries verified through BaseHeap::AllocRange");
}
