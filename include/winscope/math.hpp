#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <optional>
namespace winscope {
struct CpuTimes { std::uint64_t idle{}, kernel{}, user{}; };
inline std::optional<double> cpu_percent(CpuTimes a, CpuTimes b) {
    if (b.idle<a.idle || b.kernel<a.kernel || b.user<a.user) return {};
    const auto total=(b.kernel-a.kernel)+(b.user-a.user), idle=b.idle-a.idle;
    if (!total || idle>total) return {};
    return 100.0*static_cast<double>(total-idle)/static_cast<double>(total);
}
inline std::optional<double> process_cpu(std::uint64_t before, std::uint64_t after,
                                        double elapsed_seconds, unsigned processors) {
    if (after<before || elapsed_seconds<=0 || processors==0) return {};
    return std::clamp(100.0*static_cast<double>(after-before)/1e7/elapsed_seconds/processors,0.0,100.0);
}
}
