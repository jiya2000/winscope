#pragma once
#include <chrono>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>
namespace winscope {
using Clock = std::chrono::steady_clock;
struct ProcessSample {
    std::uint32_t pid{};
    std::string name;
    std::optional<std::uint64_t> created;
    std::optional<double> cpu;
    std::optional<std::uint64_t> working_set, private_bytes, read_delta, write_delta;
    std::string status="valid", error;
};
struct Sample {
    std::int64_t sequence{}, utc_ms{}, elapsed_ms{};
    double collection_ms{};
    std::optional<double> cpu, disk_read_bps, disk_write_bps, disk_latency_ms;
    std::optional<std::uint64_t> memory_total, memory_available;
    std::vector<ProcessSample> processes;
    std::string status="valid", error;
};
inline std::int64_t utc_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}
}
