#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <map>
#include <stdexcept>
#include <string>

namespace sg {
struct ProbeFrame {
    static constexpr size_t length=4096;
    std::array<float,length> input{},output{};
    uint64_t samples=0;
    double measuredSeconds=0,peak=0;
    uint64_t measuredSamples=0;
};
struct Probe : ProbeFrame {
    std::string device;
    bool audio=false,timing=false;
    int lease=0;
    void capture(const float* l,const float* r,const float* inL,const float* inR,int n){
        if(audio)for(int i=0;i<n;++i){
            auto j=(samples+i)%length;
            output[j]=(l[i]+r[i])*.5f;
            if(inL)input[j]=(inL[i]+inR[i])*.5f;
        }
        samples+=n;
        lease=std::max(0,lease-n);
    }
};
// Wait-free atomic RMS meters let UI polling read track levels without ever acquiring the
// audio callback mutex. Inspector taps serialize via the standalone host lock only when open.
class Probes {
    static constexpr double kMeterScale = 1e9;
    std::map<std::string,Probe> sinks;
    std::atomic<bool> hasSinks{false};
    std::atomic<int> meterLease{0};
    std::atomic<uint64_t> meterFrames{0};
    std::array<std::atomic<uint64_t>,2> sums{};
public:
    using Clock=std::chrono::steady_clock;
    bool active()const noexcept{return hasSinks.load(std::memory_order_relaxed);}
    bool measuring(const std::string_view device)const{
        for(auto& [_,p]:sinks)if(p.lease && p.timing && p.device==device)return true;
        return false;
    }
    void observe(std::string_view device,const float* l,const float* r,int n,double rate,
                 const float* inL=nullptr,const float* inR=nullptr,double elapsed=0){
        for(auto& [_,p]:sinks)if(p.lease && p.device==device){
            if(p.timing){p.measuredSeconds+=elapsed;p.measuredSamples+=n;p.peak=std::max(p.peak,100*elapsed*rate/n);}
            p.capture(l,r,inL,inR,n);
        }
    }
    void meter(const float* l,const float* r,int n) noexcept {
        const int lease=meterLease.load(std::memory_order_relaxed);
        if(lease<=0)return;
        double accL=0.0,accR=0.0;
        for(int i=0;i<n;++i){
            const double xl=std::clamp(double(l[i]),-16.0,16.0);
            const double xr=std::clamp(double(r[i]),-16.0,16.0);
            accL+=xl*xl;
            accR+=xr*xr;
        }
        sums[0].fetch_add(static_cast<uint64_t>(accL*kMeterScale),std::memory_order_relaxed);
        sums[1].fetch_add(static_cast<uint64_t>(accR*kMeterScale),std::memory_order_relaxed);
        meterFrames.fetch_add(static_cast<uint64_t>(n),std::memory_order_relaxed);
        meterLease.store(std::max(0,lease-n),std::memory_order_relaxed);
    }
    std::array<double,2> readMeter(double rate) noexcept {
        std::array<double,2> result{};
        const uint64_t frames=meterFrames.exchange(0,std::memory_order_acq_rel);
        const uint64_t s0=sums[0].exchange(0,std::memory_order_relaxed);
        const uint64_t s1=sums[1].exchange(0,std::memory_order_relaxed);
        if(frames>0){
            result[0]=std::sqrt((double(s0)/kMeterScale)/double(frames));
            result[1]=std::sqrt((double(s1)/kMeterScale)/double(frames));
        }
        meterLease.store(std::max(1,int(rate/2)),std::memory_order_relaxed);
        return result;
    }
    ProbeFrame read(const std::string& token,const std::string& device,bool audio,bool timing,double rate){
        if(!sinks.contains(token))std::erase_if(sinks,[](const auto& entry){return entry.second.lease==0;});
        if(!sinks.contains(token) && sinks.size()>=64)throw std::runtime_error("Too many native inspector taps");
        auto& p=sinks[token];p.device=device;p.audio=audio;p.timing=timing;p.lease=std::max(1,int(rate));
        hasSinks.store(!sinks.empty(),std::memory_order_release);
        auto frame=static_cast<const ProbeFrame&>(p);
        p.measuredSamples=0;p.measuredSeconds=0;p.peak=0;
        return frame;
    }
    void remove(const std::string& token){
        sinks.erase(token);
        hasSinks.store(!sinks.empty(),std::memory_order_release);
    }
};
}
