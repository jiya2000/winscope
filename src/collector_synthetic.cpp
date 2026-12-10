#include "winscope/collector.hpp"
#include <cmath>
namespace winscope {
namespace {
class Synthetic final:public Collector {
    bool processes_;
public:
    explicit Synthetic(bool processes):processes_(processes) {}
    Sample collect(std::int64_t sequence, std::int64_t elapsed) override {
        Sample s; s.sequence=sequence; s.utc_ms=utc_ms(); s.elapsed_ms=elapsed;
        const double phase=static_cast<double>(elapsed)/1000.0;
        if (sequence>0) s.cpu=45.0+35.0*std::sin(phase/8.0);
        s.memory_total=16ULL*1024*1024*1024;
        s.memory_available=static_cast<std::uint64_t>((7.0+std::sin(phase/15.0))*1024*1024*1024);
        s.disk_read_bps=2e6*(1+std::sin(phase/5)); s.disk_write_bps=8e5;
        s.disk_latency_ms=1.2;
        s.status=sequence ? "valid":"partial";
        s.error=sequence ? "":"CPU baseline initialization";
        if (processes_) {
            ProcessSample p; p.pid=4242; p.name="SIMULATED-workload"; p.created=1;
            if (s.cpu) p.cpu=*s.cpu*0.8;
            p.working_set=256ULL*1024*1024; p.private_bytes=200ULL*1024*1024;
            if (sequence) {p.read_delta=2048; p.write_delta=4096;}
            p.status=sequence ? "valid":"partial"; s.processes.push_back(std::move(p));
        }
        return s;
    }
};
}
std::unique_ptr<Collector> make_synthetic_collector(bool processes) {return std::make_unique<Synthetic>(processes);}
}
