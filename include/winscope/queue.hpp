#pragma once
#include <condition_variable>
#include <deque>
#include <mutex>
#include <optional>
#include <stdexcept>
namespace winscope {
template<class T> class BoundedQueue {
    std::mutex mutex_;
    std::condition_variable ready_, space_;
    std::deque<T> queue_;
    std::size_t capacity_, high_water_{};
    bool closed_{};
public:
    explicit BoundedQueue(std::size_t capacity):capacity_(capacity) {
        if (!capacity) throw std::invalid_argument("queue capacity must be positive");
    }
    bool try_push(T value) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (closed_ || queue_.size()==capacity_) return false;
        queue_.push_back(std::move(value));
        if (queue_.size()>high_water_) high_water_=queue_.size();
        ready_.notify_one(); return true;
    }
    bool push(T value) {
        std::unique_lock<std::mutex> lock(mutex_);
        space_.wait(lock,[&]{return closed_ || queue_.size()<capacity_;});
        if (closed_) return false;
        queue_.push_back(std::move(value));
        if (queue_.size()>high_water_) high_water_=queue_.size();
        ready_.notify_one(); return true;
    }
    std::optional<T> pop() {
        std::unique_lock<std::mutex> lock(mutex_);
        ready_.wait(lock,[&]{return closed_ || !queue_.empty();});
        if (queue_.empty()) return {};
        T value=std::move(queue_.front()); queue_.pop_front(); space_.notify_one(); return value;
    }
    std::optional<T> try_pop() {
        std::lock_guard<std::mutex> lock(mutex_);
        if (queue_.empty()) return {};
        T value=std::move(queue_.front()); queue_.pop_front(); space_.notify_one(); return value;
    }
    void close() { std::lock_guard<std::mutex> lock(mutex_); closed_=true; ready_.notify_all(); space_.notify_all(); }
    std::size_t high_water() { std::lock_guard<std::mutex> lock(mutex_); return high_water_; }
};
}
