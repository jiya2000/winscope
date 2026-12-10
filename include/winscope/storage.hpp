#pragma once
#include "model.hpp"
#include <sqlite3.h>
namespace winscope {
class Storage {
    sqlite3* db_{};
public:
    explicit Storage(const std::string& path);
    ~Storage();
    Storage(const Storage&)=delete;
    Storage& operator=(const Storage&)=delete;
    void begin_session(const std::string& id, bool simulated, int interval, bool processes);
    void write_batch(const std::string& id, const std::vector<Sample>& samples);
    void finish(const std::string& id, std::int64_t expected, std::int64_t dropped,
                std::int64_t missed, std::size_t queue_high_water, const std::string& status);
};
}
