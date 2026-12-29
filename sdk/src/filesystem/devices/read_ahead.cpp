/**
 * Reading a game file by what the game wants of it (lego-movie-nx, 2026-12-25).
 *
 * Watch Dogs streams its city from one archive, windy_city.dat (3 GB), on its loading thread, 32 KB a request. What it reads was
 * recorded (masseffect_io_trace_record) and replayed (tools/io_trace.py):
 *  - an object is read from the 2 KB sector it begins in, 64 KB at a time, as far as it goes: three quarters of the 1,216
 *    places in one loading were left again after 64 or 128 KB;
 *  - the window of host_path_file.cpp fetched 256 KB at every one of them. In the player's sessions on the console (2026-12-24)
 *    63 % of what came from the SD was never given to the game, a fetch took 7-12 ms, and while driving the loading thread
 *    stood in read() for 57-75 % of the time. What the street needs arrives that much later: a city that "does not load";
 *  - shadersobj.dat (23 MB) is read 2,600 times in one loading, 16 KB here and there.
 *
 * So:
 *  - an archive's index (NAME.fat: where each object lies and how long it is) says how far a read goes on. A read at a new
 *    place brings that much, 64 KB at least: the first piece at once, the rest of a long object by a thread of its own while
 *    the game unpacks what it has;
 *  - a file without an index begins with rex_io_ahead_first_kb and, once it is read on in order (a movie), gets longer pieces,
 *    the next one always under way;
 *  - a small file read here and there again and again (rex_io_ahead_whole_mb) is kept whole, read by the thread between its
 *    other work.
 *
 * Exact: only files opened without write access on a read-only device come here (HostPathFile's constructor), a request is
 * served whole from bytes the card returned or not at all, and one that goes past the end of the file is left to the caller.
 * An index only decides how much is fetched: a wrong one costs time, never a byte. The thread has file handles of its own
 * (newlib's pread moves a descriptor's shared position). No memory, no thread or an error from the card: the caller's own read
 * answers, as before.
 */

#include "read_ahead.h"

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <deque>
#include <memory>
#include <mutex>
#include <new>
#include <thread>
#include <unordered_map>
#include <vector>

#include <fmt/format.h>

#include <rex/cvar.h>
#include <rex/filesystem/devices/host_path_file.h>
#include <rex/logging.h>
#include <rex/platform.h>

REXCVAR_DEFINE_INT32(rex_io_ahead_kb, 0, "Filesystem",
                     "Read ahead of the game in the background: the longest piece fetched at once, in KB (0: off, the window "
                     "of masseffect_io_window_kb instead). Read-only game files only");
REXCVAR_DEFINE_INT32(rex_io_ahead_first_kb, 64, "Filesystem",
                     "rex_io_ahead_kb: what the first read at a new place of a file brings, in KB");
REXCVAR_DEFINE_BOOL(rex_io_ahead_index, true, "Filesystem",
                    "rex_io_ahead_kb: an archive's index (NAME.fat beside NAME.dat, Dunia's version 8) says how much a read at a "
                    "new place brings");
REXCVAR_DEFINE_INT32(rex_io_ahead_whole_mb, 24, "Filesystem",
                     "rex_io_ahead_kb: a file up to this many MB that is read here and there again and again is kept whole in "
                     "memory (0: none)");
REXCVAR_DEFINE_INT32(rex_io_ahead_streams, 8, "Filesystem",
                     "rex_io_ahead_kb: how many places are read on at once, all files together (each holds up to two pieces)");
REXCVAR_DEFINE_INT32(rex_io_ahead_priority, 44, "Filesystem",
                     "rex_io_ahead_kb: the reading thread's Horizon priority (it works for microseconds a piece and sleeps "
                     "while the card does)");

#if REX_PLATFORM_SWITCH
extern "C" void RexSwitchSetCurrentThreadPriority(int priority);
extern "C" bool RexSwitchSetCurrentThreadCores(int preferred, unsigned mask);
#endif

namespace rex::filesystem::read_ahead {
namespace {

using Clock = std::chrono::steady_clock;

struct Block {
  std::unique_ptr<uint8_t[]> bytes;
  uint64_t start = 0;
  uint32_t size = 0;  // what the card is asked for
  enum State : uint8_t { kAsked, kLoading, kReady, kFailed } state = kAsked;
  bool used = false;  // the game took something out of it
  uint64_t end() const { return start + size; }
};
using BlockPtr = std::shared_ptr<Block>;

struct Stream {
  uint32_t file = 0;  // 0: free
  BlockPtr now, next;
  uint32_t step = 0;      // the newest piece's size
  uint64_t until = 0;     // how far the index says it goes
  bool in_order = false;  // no index: read on in order
  uint64_t last_use = 0;
};

struct Counters {
  uint64_t held = 0, waited = 0, missed = 0, ahead = 0, unused = 0, whole = 0, by_index = 0;
  uint64_t bytes_card = 0, bytes_game = 0, us_waited = 0, us_missed = 0;
};

// What is known of a file.
struct FileState {
  std::filesystem::path path;
  uint64_t size = 0;
  // Its index: the objects by where they begin. Written by the thread before `indexed` is set, never after.
  enum : uint8_t { kNotLooked, kLooking, kNone, kIndexed } index = kNotLooked;
  std::vector<uint64_t> starts;
  std::vector<uint32_t> sizes;
  // The whole of it: bytes [0, whole_have) are there. Never given back.
  std::unique_ptr<uint8_t[]> whole;
  uint64_t whole_have = 0;
  uint32_t misses = 0;
  bool whole_asked = false;
};

struct Job {
  enum Kind : uint8_t { kPiece, kIndex, kWhole } kind;
  uint32_t file;
  BlockPtr block;  // kPiece
};

struct All {
  std::mutex mutex;
  std::condition_variable asked, done;
  std::vector<Stream> streams;
  std::unordered_map<uint32_t, FileState> files;  // its values stay where they are
  std::deque<Job> jobs;
  std::vector<std::unique_ptr<uint8_t[]>> spare;
  uint64_t clock = 0;
  bool thread_tried = false, thread_runs = false;
  Counters count;
};
// Never destroyed: the thread lives until the process ends.
All& G() {
  static All& all = *new All;
  return all;
}

uint32_t Longest() {
  static const uint32_t bytes = uint32_t(std::clamp(REXCVAR_GET(rex_io_ahead_kb), 0, 4096)) << 10;
  return bytes;
}
uint32_t First() {
  static const uint32_t bytes = std::clamp(uint32_t(std::max(1, REXCVAR_GET(rex_io_ahead_first_kb))) << 10, 4096u,
                                           std::max(Longest(), 4096u));
  return bytes;
}

// A piece whose memory goes back to the spare list with its last holder (the lock is not held where one is let go of).
BlockPtr NewBlock(All& g, uint64_t start, uint32_t size) {
  std::unique_ptr<uint8_t[]> bytes;
  if (!g.spare.empty()) {
    bytes = std::move(g.spare.back());
    g.spare.pop_back();
  } else {
    bytes.reset(new (std::nothrow) uint8_t[Longest()]);
    if (!bytes)
      return nullptr;
  }
  try {
    auto block = std::make_shared<Block>();
    block->bytes = std::move(bytes);
    block->start = start;
    block->size = size;
    return block;
  } catch (const std::bad_alloc&) {
    return nullptr;
  }
}

// Takes a piece out of use: its memory is kept for the next one when nobody else reads from it (called with the lock).
void Drop(All& g, BlockPtr& block) {
  if (!block)
    return;
  if (block.use_count() == 1) {
    if (!block->used && block->state == Block::kReady)
      ++g.count.unused;
    if (block->bytes && g.spare.size() < g.streams.size())
      g.spare.push_back(std::move(block->bytes));
  }
  block.reset();
}

bool LoadBytes(FileHandle* handle, uint64_t at, uint8_t* to, size_t size) {
  size_t total = 0;
  while (total < size) {
    size_t got = 0;
    if (!handle->Read(size_t(at) + total, to + total, size - total, &got) || !got)
      return false;
    total += got;
  }
  return true;
}
bool Load(FileHandle* handle, Block& block) { return LoadBytes(handle, block.start, block.bytes.get(), block.size); }

uint32_t Le32(const uint8_t* p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; }

/*
 * NAME.fat beside NAME.dat: "3TAF", version 8, flags, the number of objects, then 16 bytes for each: a hash of its name, its
 * size unpacked (30 bits) and how it is packed (2), and in the last two words its offset (35 bits, the low 3 at the top of the
 * third word) and its size in the archive (29 bits). Checked against the archive's length; anything else is no index.
 */
bool LoadIndex(const std::filesystem::path& archive, uint64_t archive_size, std::vector<uint64_t>& starts,
               std::vector<uint32_t>& sizes) {
  if (archive.extension() != ".dat")
    return false;
  std::filesystem::path path = archive;
  path.replace_extension(".fat");
  const auto handle = FileHandle::OpenExisting(path, FileAccess::kGenericRead);
  uint8_t head[16];
  if (!handle || !LoadBytes(handle.get(), 0, head, sizeof(head)) || std::memcmp(head, "3TAF", 4) != 0 || Le32(head + 4) != 8)
    return false;
  const uint32_t count = Le32(head + 12);
  if (!count || count > (1u << 21))
    return false;
  std::vector<uint8_t> bytes(size_t(count) * 16);
  if (!LoadBytes(handle.get(), sizeof(head), bytes.data(), bytes.size()))
    return false;
  std::vector<std::pair<uint64_t, uint32_t>> objects(count);
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t c = Le32(&bytes[size_t(i) * 16 + 8]), d = Le32(&bytes[size_t(i) * 16 + 12]);
    objects[i] = {uint64_t(d) << 3 | c >> 29, c & 0x1FFFFFFFu};
    if (objects[i].first + objects[i].second > archive_size)
      return false;
  }
  std::sort(objects.begin(), objects.end());
  starts.resize(count);
  sizes.resize(count);
  for (uint32_t i = 0; i < count; ++i) {
    starts[i] = objects[i].first;
    sizes[i] = objects[i].second;
  }
  return true;
}

// How much the game is about to read from here (0: not known): as far as the objects go that begin in this sector, or the one
// this place lies in. It reads 64 KB at a time.
uint64_t WantedFrom(const FileState& f, uint64_t offset) {
  constexpr uint64_t kSector = 2048, kUnit = 64 << 10;
  if (f.index != FileState::kIndexed)
    return 0;
  size_t i = size_t(std::lower_bound(f.starts.begin(), f.starts.end(), offset) - f.starts.begin());
  uint64_t end = offset;
  if (i > 0)
    end = std::max(end, f.starts[i - 1] + f.sizes[i - 1]);
  if (i < f.starts.size() && f.starts[i] < offset + kSector)
    end = offset;  // the ones that begin here are what it came for
  for (; i < f.starts.size() && f.starts[i] < offset + kSector; ++i)
    end = std::max(end, f.starts[i] + f.sizes[i]);
  return std::max(kUnit, (end - offset + kUnit - 1) / kUnit * kUnit);
}

void ThreadMain() {
#if REX_PLATFORM_SWITCH
  RexSwitchSetCurrentThreadPriority(REXCVAR_GET(rex_io_ahead_priority));
  if (!RexSwitchSetCurrentThreadCores(3, 0xC))
    RexSwitchSetCurrentThreadCores(2, 0x4);
#endif
  All& g = G();
  std::unordered_map<uint32_t, std::unique_ptr<FileHandle>> handles;
  std::unique_lock lock(g.mutex);
  for (;;) {
    g.asked.wait(lock, [&] { return !g.jobs.empty(); });
    Job job = std::move(g.jobs.front());
    g.jobs.pop_front();
    FileState& f = g.files[job.file];
    if (job.kind == Job::kPiece) {
      if (job.block->state != Block::kAsked)
        continue;  // the game came first and reads it itself
      if (job.block.use_count() == 1) {
        Drop(g, job.block);  // its stream has gone elsewhere
        continue;
      }
      job.block->state = Block::kLoading;
    }
    lock.unlock();
    if (job.kind == Job::kIndex) {
      std::vector<uint64_t> starts;
      std::vector<uint32_t> sizes;
      bool ok = false;
      try {
        ok = LoadIndex(f.path, f.size, starts, sizes);
      } catch (const std::bad_alloc&) {
      }
      const size_t count = starts.size();
      lock.lock();
      if (ok) {
        f.starts = std::move(starts);
        f.sizes = std::move(sizes);
      }
      f.index = ok ? FileState::kIndexed : FileState::kNone;
      if (ok)
        REXFS_INFO("[io] read-ahead: {}'s index has {} objects", f.path.filename().string(), count);
      continue;
    }
    if (!handles[job.file]) {
      if (handles.size() > 8)
        handles.clear();
      handles[job.file] = FileHandle::OpenExisting(f.path, FileAccess::kGenericRead);
    }
    FileHandle* const file = handles[job.file].get();
    if (job.kind == Job::kWhole) {
      // A piece at a time, behind whatever else is asked for meanwhile.
      constexpr uint64_t kPart = 256 << 10;
      const uint64_t at = f.whole_have, n = std::min(kPart, f.size - at);  // whole_have: this thread's alone to write
      const bool ok = file && LoadBytes(file, at, f.whole.get() + at, size_t(n));
      lock.lock();
      if (ok) {
        f.whole_have = at + n;
        g.count.bytes_card += n;
        if (f.whole_have < f.size)
          g.jobs.push_back(std::move(job));
        else
          REXFS_INFO("[io] read-ahead: {} is in memory whole ({:.1f} MB)", f.path.filename().string(),
                     double(f.size) / 1048576);
      }
      continue;
    }
    const bool ok = file && Load(file, *job.block);
    lock.lock();
    job.block->state = ok ? Block::kReady : Block::kFailed;
    ++g.count.ahead;
    g.count.bytes_card += ok ? job.block->size : 0;
    g.done.notify_all();
    Drop(g, job.block);
  }
}

bool ThreadRuns(All& g) {
  if (!g.thread_tried) {
    g.thread_tried = true;
    try {
      new std::thread(ThreadMain);  // never joined or detached (startup_trace.cpp's StartWorker)
      g.thread_runs = true;
    } catch (const std::exception& e) {
      REXFS_WARN("[io] read-ahead: no thread ({}): only what a read brings with it", e.what());
    }
  }
  return g.thread_runs;
}

// The piece behind the one the game is in (with the lock): the rest of its object, or of a file read on in order.
void AskForNext(All& g, Stream& s, uint64_t file_size) {
  const uint64_t at = s.now->end();
  if (s.next || at >= file_size || (at >= s.until && !s.in_order) || !ThreadRuns(g))
    return;
  uint64_t want = s.until > at ? s.until - at : 0;
  if (!want)
    want = s.step = std::min(Longest(), s.step * 2);
  s.next = NewBlock(g, at, uint32_t(std::min({want, uint64_t(Longest()), file_size - at})));
  if (!s.next)
    return;
  g.jobs.push_front({Job::kPiece, s.file, s.next});
  g.asked.notify_one();
}

uint64_t Micros(Clock::time_point from) {
  return uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - from).count());
}

}  // namespace

bool On() {
  static const bool on = Longest() != 0;
  return on;
}

size_t LongestRequest() {
  static const size_t bytes = Longest() / 2;
  return bytes;
}

Result Read(uint32_t file, const std::filesystem::path& path, uint64_t size, FileHandle* handle, uint64_t offset,
            std::span<uint8_t> out, bool held_only) {
  const uint64_t end = offset + out.size();
  if (!file || out.empty() || end > size || end < offset)
    return kNo;
  All& g = G();
  std::unique_lock lock(g.mutex);
  if (g.streams.empty())
    g.streams.resize(size_t(std::clamp(REXCVAR_GET(rex_io_ahead_streams), 1, 64)));

  FileState& f = g.files[file];
  if (!f.size) {
    f.path = path;
    f.size = size;
  }
  if (end <= f.whole_have) {
    ++g.count.whole;
    g.count.bytes_game += out.size();
    const uint8_t* const from = f.whole.get() + offset;
    lock.unlock();
    std::memcpy(out.data(), from, out.size());
    return kWhole;
  }

  Stream* s = nullptr;
  for (Stream& t : g.streams)
    if (t.file == file && t.now->start <= offset && end <= (t.next ? t.next->end() : t.now->end())) {
      s = &t;
      break;
    }
  if (s) {
    s->last_use = ++g.clock;
    BlockPtr a = s->now, b;
    if (end > a->end()) {  // it reaches the next piece
      b = s->next;
      if (b->state == Block::kAsked) {  // nobody has begun it: read here
        b->state = Block::kLoading;
        const auto from = Clock::now();
        lock.unlock();
        const bool ok = Load(handle, *b);
        lock.lock();
        b->state = ok ? Block::kReady : Block::kFailed;
        g.count.bytes_card += ok ? b->size : 0;
        ++g.count.waited;
        g.count.us_waited += Micros(from);
        g.done.notify_all();
      } else if (b->state == Block::kLoading) {
        const auto from = Clock::now();
        g.done.wait(lock, [&] { return b->state >= Block::kReady; });
        ++g.count.waited;
        g.count.us_waited += Micros(from);
      } else {
        ++g.count.held;
      }
      const bool ok = b->state == Block::kReady;
      // Another reader may have moved the stream on while this one waited.
      if (s->file == file && s->next == b) {
        if (ok) {
          Drop(g, s->now);
          s->now = std::move(s->next);
          s->next = nullptr;
          AskForNext(g, *s, size);
        } else {
          Drop(g, s->next);
          s->file = 0;
          Drop(g, s->now);
        }
      }
      if (!ok)
        return kNo;
      b->used = true;
      if (offset >= a->end())
        a = nullptr;
    } else {
      ++g.count.held;
      AskForNext(g, *s, size);
    }
    if (a)
      a->used = true;
    g.count.bytes_game += out.size();
    lock.unlock();
    size_t done = 0;
    if (a) {
      done = size_t(std::min(end, a->end()) - offset);
      std::memcpy(out.data(), a->bytes.get() + (offset - a->start), done);
    }
    if (done < out.size())
      std::memcpy(out.data() + done, b->bytes.get() + (offset + done - b->start), out.size() - done);
    lock.lock();
    Drop(g, a);
    Drop(g, b);
    return kHeld;
  }
  if (held_only)
    return kNo;

  // Not in memory.
  if (f.index == FileState::kNotLooked) {
    f.index = FileState::kNone;
    if (REXCVAR_GET(rex_io_ahead_index) && path.extension() == ".dat" && ThreadRuns(g)) {
      f.index = FileState::kLooking;
      g.jobs.push_back({Job::kIndex, file, nullptr});
      g.asked.notify_one();
    }
  }
  constexpr uint32_t kMissesForWhole = 24;
  if (!f.whole_asked && ++f.misses >= kMissesForWhole && size <= uint64_t(std::max(0, REXCVAR_GET(rex_io_ahead_whole_mb))) << 20) {
    f.whole_asked = true;
    if (ThreadRuns(g)) {
      f.whole.reset(new (std::nothrow) uint8_t[size_t(size)]);
      if (f.whole) {
        g.jobs.push_back({Job::kWhole, file, nullptr});
        g.asked.notify_one();
      }
    }
  }
  // Behind where a stream ended (or a little past it: the ranges between came from the range cache) the file is read on;
  // anywhere else a new stream begins, in place of the one unused for longest.
  constexpr uint64_t kNear = 64 << 10;
  uint32_t step = First();
  bool goes_on = false;
  for (Stream& t : g.streams) {
    if (t.file != file)
      continue;
    const uint64_t tail = t.next ? t.next->end() : t.now->end();
    if (offset >= tail && offset - tail <= kNear) {
      step = std::min(Longest(), t.step * 2);
      goes_on = true;
      t.file = 0;
      Drop(g, t.now);
      Drop(g, t.next);
      break;
    }
  }
  uint64_t want = WantedFrom(f, offset);
  const bool known = want != 0;
  uint64_t until = 0;
  if (known) {
    ++g.count.by_index;
    if (goes_on)
      want = std::max<uint64_t>(want, 128 << 10);  // the game gathers neighbours
    until = std::min(offset + want, size);
    want = std::min<uint64_t>(want, 128 << 10);  // the rest behind it, while the game works
  } else if (f.whole) {
    want = out.size();  // it comes whole soon
  } else {
    want = step;
  }
  want = std::min({std::max<uint64_t>(want, out.size()), uint64_t(Longest()), size - offset});
  BlockPtr block = NewBlock(g, offset, uint32_t(want));
  if (!block)
    return kNo;
  block->state = Block::kLoading;
  const auto from = Clock::now();
  lock.unlock();
  const bool ok = Load(handle, *block);
  if (ok)
    std::memcpy(out.data(), block->bytes.get(), out.size());
  lock.lock();
  ++g.count.missed;
  g.count.us_missed += Micros(from);
  if (!ok) {
    Drop(g, block);
    return kNo;
  }
  g.count.bytes_card += want;
  g.count.bytes_game += out.size();
  block->state = Block::kReady;
  block->used = true;
  Stream* place = &g.streams.front();
  for (Stream& t : g.streams) {
    if (!t.file) {
      place = &t;
      break;
    }
    if (t.last_use < place->last_use)
      place = &t;
  }
  Drop(g, place->now);
  Drop(g, place->next);
  *place = Stream{file, std::move(block), nullptr, step, until, goes_on && !known, ++g.clock};
  AskForNext(g, *place, size);
  return kHeld;
}

std::string Report() {
  if (!On())
    return {};
  All& g = G();
  Counters c;
  {
    std::lock_guard lock(g.mutex);
    c = g.count;
    g.count = {};
  }
  if (!c.held && !c.waited && !c.missed && !c.whole)
    return {};
  return fmt::format("read-ahead: {} reads held, {} of a file held whole, {} waited for ({:.0f} ms), {} missed ({:.0f} ms, {} by "
                     "an index); {} pieces fetched ahead, {} of them unused; {:.1f} MB from the SD for {:.1f} MB to the game",
                     c.held, c.whole, c.waited, double(c.us_waited) / 1000, c.missed, double(c.us_missed) / 1000, c.by_index,
                     c.ahead, c.unused,
                     double(c.bytes_card) / 1048576, double(c.bytes_game) / 1048576);
}

}  // namespace rex::filesystem::read_ahead

namespace rex::filesystem {
std::string ReadAheadReport() { return read_ahead::Report(); }
}  // namespace rex::filesystem
