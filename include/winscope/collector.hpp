#pragma once
#include "model.hpp"
#include <memory>
namespace winscope {
class Collector {
public:
    virtual ~Collector()=default;
    virtual Sample collect(std::int64_t sequence, std::int64_t elapsed_ms)=0;
};
std::unique_ptr<Collector> make_synthetic_collector(bool processes);
#ifdef _WIN32
std::unique_ptr<Collector> make_windows_collector(bool processes);
#endif
}
