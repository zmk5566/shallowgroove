#pragma once
#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <cstdlib>
#include <functional>
#include <mutex>
#include <thread>
#include <vector>

#if defined(__APPLE__)
#include <pthread/qos.h>
#endif

namespace sg::standalone {

// Fixed-size real-time worker pool for parallel per-track DSP rendering.
// Zero heap allocations per block; calling audio thread participates in work stealing.
class TrackPool {
public:
    TrackPool() {
        const char* single = std::getenv("SG_SINGLE_THREAD_AUDIO");
        if (single && single[0] == '1') return;
        const unsigned hw = std::thread::hardware_concurrency();
        const unsigned workers = hw > 1 ? std::min<unsigned>(4u, hw - 1u) : 0u;
        threads_.reserve(workers);
        for (unsigned i = 0; i < workers; ++i) {
            threads_.emplace_back([this] { workerLoop(); });
        }
    }

    ~TrackPool() {
        {
            std::lock_guard lock(wakeMutex_);
            stop_.store(true, std::memory_order_release);
            generation_.fetch_add(1, std::memory_order_acq_rel);
        }
        wakeCv_.notify_all();
        for (auto& t : threads_) {
            if (t.joinable()) t.join();
        }
    }

    TrackPool(const TrackPool&) = delete;
    TrackPool& operator=(const TrackPool&) = delete;

    template <typename Fn>
    void run(size_t count, Fn&& fn) noexcept {
        if (count == 0) return;
        if (count == 1 || threads_.empty()) {
            for (size_t i = 0; i < count; ++i) fn(i);
            return;
        }
        // Publish job without heap allocation using raw function pointer + opaque context.
        using FnType = std::remove_reference_t<Fn>;
        auto trampoline = [](void* ctx, size_t idx) noexcept {
            (*static_cast<FnType*>(ctx))(idx);
        };
        jobCtx_.store(static_cast<void*>(&fn), std::memory_order_relaxed);
        jobFn_.store(trampoline, std::memory_order_relaxed);
        total_.store(count, std::memory_order_relaxed);
        next_.store(0, std::memory_order_relaxed);
        remaining_.store(count, std::memory_order_release);

        generation_.fetch_add(1, std::memory_order_acq_rel);
        if (sleeping_.load(std::memory_order_acquire) > 0) {
            std::lock_guard lock(wakeMutex_);
            wakeCv_.notify_all();
        }

        // Calling audio thread steals tasks too so latency is never worse than single-threaded.
        executeAvailable();

        // Short spin wait while worker threads finish remaining tracks.
        while (remaining_.load(std::memory_order_acquire) > 0) {
            std::this_thread::yield();
        }
        jobFn_.store(nullptr, std::memory_order_release);
    }

    size_t workerCount() const noexcept { return threads_.size(); }

private:
    using Trampoline = void (*)(void*, size_t) noexcept;

    void executeAvailable() noexcept {
        const size_t n = total_.load(std::memory_order_relaxed);
        auto fn = jobFn_.load(std::memory_order_acquire);
        void* ctx = jobCtx_.load(std::memory_order_relaxed);
        if (!fn) return;
        for (;;) {
            const size_t idx = next_.fetch_add(1, std::memory_order_relaxed);
            if (idx >= n) break;
            fn(ctx, idx);
            remaining_.fetch_sub(1, std::memory_order_release);
        }
    }

    void workerLoop() {
#if defined(__APPLE__)
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
#endif
        uint64_t seen = 0;
        for (;;) {
            // Brief spin to catch back-to-back audio blocks with sub-10us wakeup latency.
            bool gotWork = false;
            for (int spin = 0; spin < 400; ++spin) {
                const uint64_t cur = generation_.load(std::memory_order_acquire);
                if (cur != seen) {
                    seen = cur;
                    gotWork = true;
                    break;
                }
                std::this_thread::yield();
            }
            if (!gotWork) {
                std::unique_lock lock(wakeMutex_);
                sleeping_.fetch_add(1, std::memory_order_release);
                wakeCv_.wait(lock, [&] {
                    return stop_.load(std::memory_order_acquire) ||
                           generation_.load(std::memory_order_acquire) != seen;
                });
                sleeping_.fetch_sub(1, std::memory_order_release);
                seen = generation_.load(std::memory_order_acquire);
            }
            if (stop_.load(std::memory_order_acquire)) break;
            executeAvailable();
        }
    }

    std::vector<std::thread> threads_;
    std::mutex wakeMutex_;
    std::condition_variable wakeCv_;
    std::atomic<bool> stop_{false};
    std::atomic<uint64_t> generation_{0};
    std::atomic<int> sleeping_{0};
    std::atomic<void*> jobCtx_{nullptr};
    std::atomic<Trampoline> jobFn_{nullptr};
    std::atomic<size_t> total_{0};
    std::atomic<size_t> next_{0};
    std::atomic<size_t> remaining_{0};
};

} // namespace sg::standalone
