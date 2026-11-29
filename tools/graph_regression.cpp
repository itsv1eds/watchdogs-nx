#include <rex/codegen/function_graph.h>

#include <cassert>
#include <chrono>
#include <cstdio>
#include <algorithm>
#include <random>
#include "gapfill_index.h"

int main() {
  using namespace rex::codegen;
  FunctionGraph graph;
  const auto start = std::chrono::steady_clock::now();
  for (uint32_t i = 0; i < 100000; ++i)
    graph.addFunction(0x82000000u + i * 0x20u, 0x20u, FunctionAuthority::PDATA);
  auto* caller = graph.getFunction(0x82000000u);
  assert(caller && !caller->hasUnresolvedJumps());

  graph.addUnresolvedJumpToFunction(0x82000000u, 0x82000004u, 0x83000000u, false, false);
  assert(caller->hasUnresolvedJumps());
  graph.addUnresolvedJumpToFunction(0x82000020u, 0x82000024u, 0x83000000u, false, false);
  for (uint32_t i = 0; i < 10000; ++i)
    graph.addFunction(0x85000000u + i * 0x20u, 0x20u, FunctionAuthority::PDATA);
  assert(caller->hasUnresolvedJumps());
  graph.addFunction(0x83000000u, 0x20u, FunctionAuthority::PDATA);
  assert(!caller->hasUnresolvedJumps());
  assert(!graph.getFunction(0x82000020u)->hasUnresolvedJumps());

  graph.addUnresolvedJumpToFunction(0x82000040u, 0x82000044u, 0x86000000u, false, false);
  assert(graph.removeFunction(0x82000040u));
  graph.addFunction(0x86000000u, 0x20u, FunctionAuthority::PDATA);

  graph.addUnresolvedJumpToFunction(0x82000000u, 0x82000008u, 0x84000000u, true, false);
  assert(caller->hasUnresolvedJumps());
  graph.addImportFunction(0x84000000u, "__imp__test");
  assert(!caller->hasUnresolvedJumps());
  graph.addUnresolvedJumpToFunction(0x82000000u, 0x8200000Cu, 0x83000000u, true, false);
  assert(!caller->hasUnresolvedJumps());

  const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
      std::chrono::steady_clock::now() - start).count();
  std::printf("110000 registrations, multiple waiters, removed callers, branches and imports verified in %lld ms\n",
              static_cast<long long>(ms));

  std::mt19937 random(5721);
  for (int round = 0; round < 100; ++round) {
    FunctionGraph sample;
    for (uint32_t i = 0; i < 200; ++i) {
      const uint32_t base = 0x82000000u + i * 16;
      const auto authority = i % 3 == 0 ? FunctionAuthority::GAP_FILL
                           : i % 3 == 1 ? FunctionAuthority::PDATA
                                        : FunctionAuthority::HELPER;
      const uint32_t size = 4 + (random() % 40) * 4;
      sample.addFunction(base, size, authority);
      if (i % 2)
        sample.addBlockToFunction(base, {base + 4, 4});
    }
    std::vector<uint32_t> reference;
    for (const auto& [base, node] : sample.functions()) {
      if (node->authority() != FunctionAuthority::GAP_FILL)
        continue;
      for (const auto& [otherBase, other] : sample.functions()) {
        if (otherBase == base || !other->containsAddress(base))
          continue;
        if (other->authority() != FunctionAuthority::GAP_FILL || otherBase < base) {
          reference.push_back(base);
          break;
        }
      }
    }
    auto indexed = detail::FindAbsorbedGapFills(sample);
    std::sort(reference.begin(), reference.end());
    std::sort(indexed.begin(), indexed.end());
    assert(reference == indexed);
  }
  std::puts("100 randomized gap-fill graphs match the original exhaustive cleanup");

  FunctionGraph overlap;
  auto* owner = overlap.addFunction(0x82000000, 0x200, FunctionAuthority::PDATA);
  overlap.addFunction(0x82000040, 0x10, FunctionAuthority::PDATA);
  assert(overlap.classifyTarget(0x82000100, 0x82000060, false) == TargetKind::Unknown);
  assert(overlap.classifyTarget(0x82000100, 0x82000060, false, owner) == TargetKind::InternalLabel);
  assert(overlap.classifyTarget(0x82000000, 0x82000060, false, owner) == TargetKind::InternalLabel);
  assert(overlap.classifyTarget(0x82000000, 0x82000060, true, owner) == TargetKind::Function);
  assert(overlap.classifyTarget(0x82000040, 0x82000060, false, owner) == TargetKind::Function);
  overlap.addImportFunction(0x84000000, "__imp__other");
  assert(overlap.classifyTarget(0x84000000, 0x82000060, false, owner) == TargetKind::Import);
  std::puts("Overlapping functions preserve local branches, recursion, tail calls and imports");
}
