#pragma once
#include "RackJson.h"
#include <algorithm>
#include <array>
#include <set>

namespace sg::standalone {
using AudioEffectKey=std::pair<size_t,std::string>;
struct PerformanceAudioConfig {
 bool enabled=false,monitor=false,dry=false,envelope=false,centroid=false;
 int windowSize=2048;
 double attackMs=10,releaseMs=100;
 std::set<AudioEffectKey> racks;
 static PerformanceAudioConfig parse(const juce::var& q){
  PerformanceAudioConfig c;
  auto flag=[&](const char* name){
   if(!q[name].isBool())throw std::runtime_error(std::string("Expected boolean ")+name);
   return bool(q[name]);
  };
  c.enabled=flag("enabled");c.monitor=flag("monitor");c.dry=flag("dry");
  c.envelope=flag("envelope");c.centroid=flag("centroid");
  const auto window=wire::number(q["windowSize"],512,8192);
  c.windowSize=int(window);
  if(window!=c.windowSize||(c.windowSize&(c.windowSize-1)))throw std::runtime_error("Invalid FFT window size");
  auto time=[&](const char* name){
   if(q[name].isBool())throw std::runtime_error("Invalid envelope time");
   return wire::number(q[name],1,2000);
  };
  c.attackMs=time("attackMs");c.releaseMs=time("releaseMs");
  const auto* rows=q["racks"].getArray();
  if(!rows||rows->size()>64)throw std::runtime_error("Invalid live effect routes");
  for(const auto& row:*rows){
   if(!row["track"].isInt()&&!row["track"].isInt64())throw std::runtime_error("Invalid live effect track");
   c.racks.emplace(size_t(wire::number(row["track"],0,63)),wire::text(row,"device"));
  }
  return c;
 }
};
struct PerformanceAudio {
 PerformanceAudioConfig config;
 using Effects=std::map<AudioEffectKey,std::shared_ptr<Core>>;
 Effects effects;
 std::array<float,8192> ring{};
 int filled=0,write=0;
 int64_t position=0;
 double meanSquare=0,attack=0,release=0;
 static std::shared_ptr<Core> makeEffect(const Effect& fx,double rate){
  Rack rack;rack.effects.push_back(fx);
  auto core=std::make_shared<Core>();core->load(rack,rate);return core;
 }
 void resetCapture(){position=0;meanSquare=0;filled=write=0;}
 void set(PerformanceAudioConfig next,Effects routes,double rate){
  if(config.enabled!=next.enabled)resetCapture();
  if(config.centroid!=next.centroid||config.windowSize!=next.windowSize)filled=write=0;
  if(config.envelope!=next.envelope)meanSquare=0;
  attack=-std::expm1(-1000/(rate*next.attackMs));
  release=-std::expm1(-1000/(rate*next.releaseMs));
  config=std::move(next);effects.swap(routes);
 }
 void capture(const float* l,const float* r,int n){
  if(!config.enabled||(!config.envelope&&!config.centroid))return;
  for(int i=0;i<n;++i){
   if(config.envelope){
    const auto power=(double(l[i])*l[i]+double(r[i])*r[i])*.5;
    meanSquare+=(power-meanSquare)*(power>meanSquare?attack:release);
   }
   if(config.centroid){
    ring[write]=(l[i]+r[i])*.5f;
    write=(write+1)%config.windowSize;
   }
  }
  if(config.centroid)filled=std::min(config.windowSize,filled+n);
  position+=n;
 }
 void mix(float* sumL,float* sumR,float* scratchL,float* scratchR,const float* l,const float* r,int n,bool offline){
  if(!config.enabled||!config.monitor)return;
  if(config.dry)for(int i=0;i<n;++i){sumL[i]+=l[i];sumR[i]+=r[i];}
  for(auto& [key,core]:effects){
   if(offline)core->prepareOfflineBlock();
   core->render(scratchL,scratchR,n,{},{},l,r);
   for(int i=0;i<n;++i){sumL[i]+=scratchL[i];sumR[i]+=scratchR[i];}
  }
 }
};
}
