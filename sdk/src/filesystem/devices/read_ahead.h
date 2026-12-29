/**
 * Reading a game file by what the game wants of it (lego-movie-nx, 2026-12-25), in place of host_path_file.cpp's window: as
 * much as an archive's index says, the rest of a long object by a thread while the game works, small files whole. The design is
 * in read_ahead.cpp.
 */
#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>

#include <rex/filesystem.h>

namespace rex::filesystem::read_ahead {

// rex_io_ahead_kb > 0 (read once).
bool On();
// The longest request it takes; a longer one is left to the direct read, as before.
size_t LongestRequest();

// kNo: nothing was read, the caller reads as it would without this. The others: all of `out` was filled, from a piece or
// from a file held whole (a copy of it kept elsewhere would only cost memory).
enum Result : uint8_t { kNo, kHeld, kWhole };

/*
 * A read of a file nobody writes (the game's data on a read-only device). `file`: its id (IdOfPath), `path` and `size`: the
 * host file, `handle`: the caller's, used on this thread only. held_only: only from what is in memory or on its way.
 */
Result Read(uint32_t file, const std::filesystem::path& path, uint64_t size, FileHandle* handle, uint64_t offset,
            std::span<uint8_t> out, bool held_only);

// What it did since the call before, as a line of the 15 s report; empty: nothing.
std::string Report();

}  // namespace rex::filesystem::read_ahead
