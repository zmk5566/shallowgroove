#pragma once
#include "RackJson.h"

namespace sg::standalone {
struct AudioAsset {
 double rate;
 int channels,frames;
 juce::MemoryBlock pcm;
 explicit AudioAsset(const juce::var& row) {
  rate=wire::number(row["sampleRate"],1,768000);
  channels=int(wire::number(row["channels"],1,2));
  frames=int(wire::number(row["frames"],1,std::numeric_limits<int>::max()));
  const size_t bytes=size_t(channels)*frames*2;
  auto code=row["pcm"].toString();
  if(size_t(code.length())!=(bytes+2)/3*4)throw std::runtime_error("Invalid audio sample length");
  juce::MemoryOutputStream stream(pcm,false);
  if(!juce::Base64::convertFromBase64(stream,code)||stream.getDataSize()!=bytes)throw std::runtime_error("Invalid audio sample data");
 }
 float sample(int frame,int channel)const{
  auto* data=static_cast<const uint8_t*>(pcm.getData())+(size_t(frame)*channels+std::min(channel,channels-1))*2;
  return int16_t(unsigned(data[0])|(unsigned(data[1])<<8))/32768.f;
 }
};
struct AudioRegion {
 std::shared_ptr<const AudioAsset> asset;
 int64_t start,length;
 double source;
 void mix(float* l,float* r,int n,int64_t frame,double rate)const{
  const auto begin=std::max(start,frame),end=std::min(start+length,frame+n);
  for(auto at=begin;at<end;++at){
   double pos=(source+(at-start)/rate)*asset->rate;
   if(pos>=asset->frames)break;
   int i=int(pos),j=std::min(i+1,asset->frames-1);
   auto interpolate=[&](int ch){auto a=asset->sample(i,ch);return float(a+(asset->sample(j,ch)-a)*(pos-i));};
   l[at-frame]+=interpolate(0);r[at-frame]+=interpolate(1);
  }
 }
};
}
