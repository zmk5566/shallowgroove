#include "Timeline.h"
#include "MidiCapture.h"
#include "SessionSchedule.h"
#include "InspectorJson.h"
#include "OutputDevice.h"
#include <juce_audio_devices/juce_audio_devices.h>
#include <juce_events/juce_events.h>
#include <iostream>
#include <thread>
#include <future>
#include <map>
#include <cstdio>
#if JUCE_WINDOWS
#include <io.h>
#else
#include <unistd.h>
#endif
#if JUCE_MAC
#include <CoreFoundation/CoreFoundation.h>
#endif

namespace {
using namespace sg;
using namespace sg::wire;
using namespace sg::standalone;
// Some libfaust parser diagnostics print directly to stdout. Reserve the
// original pipe for JSON; ordinary process output goes to diagnostics instead.
FILE* protocol=nullptr;
bool openProtocol(){
#if JUCE_WINDOWS
 const auto saved=_dup(_fileno(stdout));
 if(saved<0||_dup2(_fileno(stderr),_fileno(stdout))<0)return false;
 protocol=_fdopen(saved,"wb");
#else
 const auto saved=dup(STDOUT_FILENO);
 if(saved<0||dup2(STDERR_FILENO,STDOUT_FILENO)<0)return false;
 protocol=fdopen(saved,"w");
#endif
 return protocol!=nullptr;
}
void send(const var& data){
 static std::mutex output;const auto line=juce::JSON::toString(data,true).toStdString();
 std::lock_guard guard(output);std::fwrite(line.data(),1,line.size(),protocol);std::fputc('\n',protocol);std::fflush(protocol);
}
uint32_t automationId(const var& source){
 const auto device=text(source,"device");auto address=text(source,"address");
 if(device=="mixer"){
  if(address=="level")address="gain";
  if(address=="send:delay"||address=="send:reverb")address[4]='.';
 }
 return parameterId(device,address);
}
struct NativeHost final:juce::AudioIODeviceCallback,juce::MidiInputCallback,juce::Timer{
 bool headless;
 Timeline timeline;
 std::map<std::string,std::shared_ptr<const AudioAsset>> audioAssets;
 PerformanceAudio liveAudio;
 std::mutex lock;
 juce::AudioDeviceManager manager;
 std::vector<std::unique_ptr<juce::MidiInput>> inputs;
 size_t monitorTrack=0;
 bool monitoring=false;
 std::uint64_t nextSource=1;
 struct Held {
  std::uint64_t source=0;
  std::array<std::array<uint8_t,128>,16> notes{};
  std::array<bool,16> pedals{};
 };
 using Route=std::pair<String,size_t>;
 std::set<Route> performanceRoutes;
 std::set<String> enabledInputs;
 std::map<Route,Held> activeRoutes;
 std::atomic<float> outputPeak=0;
 std::atomic<bool> audioMonitorCapture=false;
 bool wantAudioCapture()const{return liveAudio.config.enabled||audioMonitorCapture.load();}
 void updateAudioCaptureFlag(){
  bool any=false;
  if(!timeline.performance)for(const auto& t:timeline.tracks)if(t.inputMonitor&&t.rack.instrument.empty()){any=true;break;}
  audioMonitorCapture.store(any);
 }
 void syncAudioCaptureDevice(){
  if(headless)return;
  auto* device=manager.getCurrentAudioDevice();
  const bool capturing=device&&!device->getActiveInputChannels().isZero();
  const bool want=wantAudioCapture();
  if(want!=capturing)configureOutput(preference,want,true);
 }
 struct Monitored {
  int track; Midi note;double time;
  String controllerDevice;
  double receivedAtMs=0;
  var event()const{
   auto o=object();put(o,"event","midi");
   if(track>=0)put(o,"track",track);
   if(controllerDevice.isNotEmpty())put(o,"deviceId",controllerDevice);
   put(o,"status",int(note.status));put(o,"data1",int(note.data1));put(o,"data2",int(note.data2));put(o,"position",time);put(o,"receivedAtMs",receivedAtMs);
   return o;
  }
 };
 std::array<Monitored,2048> received{};
 size_t receivedCount=0;
 std::atomic<size_t> pendingMidiCount{0};
 bool lastPlaying=false;
 struct TransportState {
  double position=0,sessionPosition=0,sessionTick=0;
  int countToken=0,countBeat=0;
  bool playing=false;
 };
 std::atomic<uint64_t> transportSeq{0};
 TransportState transportSnapshot{};
 std::mutex meterMutex;
 struct MeterTargets {
  double rate=48000;
  std::vector<std::shared_ptr<Core>> tracks;
  std::array<std::shared_ptr<Core>,3> buses;
 } meterTargets;
 void publishTransport() noexcept {
  const uint64_t s=transportSeq.load(std::memory_order_relaxed);
  transportSeq.store(s+1,std::memory_order_release);
  transportSnapshot={timeline.frame/timeline.rate,timeline.sessionFrame/timeline.rate,
   timeline.clipClock().tick(),timeline.metronome.countToken,timeline.metronome.displayedBeat(),timeline.playing};
  transportSeq.store(s+2,std::memory_order_release);
 }
 TransportState readTransport() const noexcept {
  for(;;){
   const uint64_t s1=transportSeq.load(std::memory_order_acquire);
   if(s1&1u){std::this_thread::yield();continue;}
   const TransportState copy=transportSnapshot;
   const uint64_t s2=transportSeq.load(std::memory_order_acquire);
   if(s1==s2)return copy;
  }
 }
 void publishMeterTargets() {
  std::lock_guard mguard(meterMutex);
  meterTargets.rate=timeline.rate;
  meterTargets.tracks.clear();
  meterTargets.tracks.reserve(timeline.tracks.size());
  for(const auto& t:timeline.tracks)meterTargets.tracks.push_back(t.core);
  for(size_t i=0;i<3;++i)meterTargets.buses[i]=timeline.buses[i].core;
 }
 std::atomic<bool> lost=false,callbackRunning=false;
 double unhealthySince=0,openedRate=0;
 int openedBuffer=0;
 std::atomic<double> deviceRate=0;
 String deviceError,lastDevices,openedOutput,announcedDefault;
 OutputRequest preference;
 bool triedOutput=false,outputProblem=false;
 explicit NativeHost(bool offline,double rate):headless(offline),timeline(rate){
  if(!headless){manager.addAudioCallback(this);startTimerHz(25);}
 }
 ~NativeHost()override{stopTimer();inputs.clear();if(!headless)manager.removeAudioCallback(this);}
 void configureOutput(const OutputRequest& selection,bool inputEnabled,bool keepFormat=false){
  if(headless){
   if(selection.name.isNotEmpty()||(selection.rate&&selection.rate!=timeline.rate)||(selection.buffer&&selection.buffer!=512))
    throw std::runtime_error("Output unavailable in offline renderer");
   return;
  }
  OutputCatalog catalog(manager);
  const auto options=catalog.options(keepFormat&&openedOutput.isNotEmpty()?openedOutput:selection.name,manager.getCurrentAudioDevice());
  if(options.name.isEmpty())throw std::runtime_error("No default audio output available");
  if(selection.rate&&!options.rates.contains(selection.rate))throw std::runtime_error("Sample rate unavailable on this output");
  if(selection.buffer&&!options.buffers.contains(selection.buffer))throw std::runtime_error("Buffer size unavailable on this output");
  auto previous=manager.getAudioDeviceSetup();
  const bool wasOpen=manager.getCurrentAudioDevice()!=nullptr;
  if(auto* current=manager.getCurrentAudioDevice()){
   previous.sampleRate=current->getCurrentSampleRate();previous.bufferSize=current->getCurrentBufferSizeSamples();
  }
  juce::AudioDeviceManager::AudioDeviceSetup setup;
  setup.outputDeviceName=options.name;setup.sampleRate=selection.rate;setup.bufferSize=selection.buffer;
  if(keepFormat&&wasOpen){setup.sampleRate=previous.sampleRate;setup.bufferSize=previous.bufferSize;setup.outputDeviceName=openedOutput;}
  if(inputEnabled){
   auto names=catalog.type.getDeviceNames(true);
   setup.inputDeviceName=catalog.type.hasSeparateInputsAndOutputs()?names[catalog.type.getDefaultDeviceIndex(true)]:setup.outputDeviceName;
   if(setup.inputDeviceName.isEmpty())throw std::runtime_error("No default audio input available");
  }
  auto error=manager.initialise(inputEnabled?2:0,2,nullptr,false,{},&setup);
  auto* device=manager.getCurrentAudioDevice();
  if(error.isEmpty()&&(!device||!device->isOpen()||device->getName()!=setup.outputDeviceName
      ||(inputEnabled&&device->getActiveInputChannels().isZero())
      ||(keepFormat&&wasOpen&&(previous.sampleRate!=device->getCurrentSampleRate()||previous.bufferSize!=device->getCurrentBufferSizeSamples()))
      ||(selection.rate&&selection.rate!=device->getCurrentSampleRate())
      ||(selection.buffer&&selection.buffer!=device->getCurrentBufferSizeSamples())))
   error="Audio driver did not apply the requested settings";
  if(error.isNotEmpty()){
   if(wasOpen){
    auto rollback=manager.initialise(previous.inputChannels.countNumberOfSetBits(),2,nullptr,false,{},&previous);
    if(rollback.isNotEmpty())error+="; restoring previous output failed: "+rollback;
    else lost=false;
   }else manager.closeAudioDevice();
   throw std::runtime_error(error.toStdString());
  }
  unhealthySince=0;openedRate=device->getCurrentSampleRate();openedBuffer=device->getCurrentBufferSizeSamples();
  preference=selection;openedOutput=setup.outputDeviceName;announcedDefault.clear();outputProblem=false;triedOutput=true;lost=false;deviceError.clear();
  std::lock_guard guard(lock);
  if(timeline.tracks.empty())timeline.rate=device->getCurrentSampleRate();
 }
 void ensureOutput(){
  if(headless||triedOutput)return;
  triedOutput=true;
  try{configureOutput({},wantAudioCapture());}catch(const std::exception& e){deviceError=String::fromUTF8(e.what());}
 }
 var devices(){
  auto o=object();juce::Array<var> list;
  if(!headless)for(auto d:juce::MidiInput::getAvailableDevices()){
   auto item=object();put(item,"id",d.identifier);put(item,"name",d.name);
   put(item,"enabled",std::any_of(inputs.begin(),inputs.end(),[&](auto& in){return in->getIdentifier()==d.identifier;}));list.add(item);
  }
  auto* d=manager.getCurrentAudioDevice();put(o,"midiInputs",list);put(o,"audioDevice",d?d->getName():String());
  put(o,"bufferSize",d?d->getCurrentBufferSizeSamples():(headless?512:0));put(o,"sampleRate",d?d->getCurrentSampleRate():(headless?timeline.rate:0));put(o,"audioError",deviceError);
  put(o,"dspBackend",String(dspBackendName(dspBackend())));
  juce::Array<var> backends;for(const auto& b:availableDspBackends())backends.add(String(b));
  put(o,"availableDspBackends",backends);
  return o;
 }
 void timerCallback()override{
  const bool stopped=lost.exchange(false);
  static unsigned ticks=0;
  const bool poll=++ticks%12==0;
  if((stopped||poll||unhealthySince!=0)&&openedOutput.isNotEmpty()){
   const auto catalog=OutputCatalog(manager);
   const auto systemDefault=preference.name.isEmpty()?catalog.defaultName():String();
   auto* current=manager.getCurrentAudioDevice();
   if(preference.name.isEmpty()&&systemDefault.isNotEmpty()&&systemDefault!=openedOutput){
    if(announcedDefault!=systemDefault){
     announcedDefault=systemDefault;auto event=object();put(event,"event","outputDefaultChanged");put(event,"audioDevice",systemDefault);send(event);
    }
   }else{
    announcedDefault.clear();
    const bool present=catalog.type.getDeviceNames(false).contains(openedOutput);
    const bool inputHealthy=!wantAudioCapture()||(current&&!current->getActiveInputChannels().isZero()
      &&catalog.type.getDeviceNames(true).contains(manager.getAudioDeviceSetup().inputDeviceName));
    const bool healthy=inputHealthy&&present&&current&&current->getName()==openedOutput&&current->isOpen()&&callbackRunning
      &&current->getCurrentSampleRate()==openedRate&&current->getCurrentBufferSizeSamples()==openedBuffer;
    // CoreAudio deliberately stops its callback and reopens it on a 100 ms
    // JUCE timer after rate or buffer changes. Match the resumed stream.
    const double now=juce::Time::getMillisecondCounterHiRes();
    if(healthy)unhealthySince=0;
    else if(!unhealthySince)unhealthySince=now;
    if(!outputProblem&&(!present||(!healthy&&now-unhealthySince>=750))){
     outputProblem=true;deviceError=inputHealthy?"Audio output changed or disconnected":"Audio input disconnected";
     {std::lock_guard guard(lock);timeline.stop();}
     auto event=object();put(event,"event","deviceLost");put(event,"error",deviceError);send(event);
    }
   }
  }
  var position;std::array<Monitored,2048> captured;size_t count=0;
  const auto snap=readTransport();
  if(snap.playing||lastPlaying){
   position=object();put(position,"event","position");put(position,"position",snap.position);put(position,"sessionPosition",snap.sessionPosition);put(position,"sessionTick",snap.sessionTick);put(position,"playing",snap.playing);
   put(position,"countToken",snap.countToken);put(position,"countBeat",snap.countBeat);
   lastPlaying=snap.playing;
  }
  if(pendingMidiCount.load(std::memory_order_acquire)>0){
   std::lock_guard guard(lock);
   count=receivedCount;std::copy_n(received.begin(),count,captured.begin());receivedCount=0;
   pendingMidiCount.store(0,std::memory_order_release);
  }
  if(!position.isVoid())send(position);
  for(size_t i=0;i<count;++i)send(captured[i].event());
  if(!headless&&poll){
   auto available=juce::MidiInput::getAvailableDevices();
   const auto removed=std::erase_if(inputs,[&](const auto& in){return std::none_of(available.begin(),available.end(),[&](const auto& d){return d.identifier==in->getIdentifier();});});
   if(removed){
    std::lock_guard guard(lock);
    enabledInputs.clear();for(auto& in:inputs)enabledInputs.insert(in->getIdentifier());
    refreshRoutes();
   }
   auto info=devices();auto key=juce::JSON::toString(info,true);
   if(lastDevices!=key){lastDevices=key;put(info,"event","devices");send(info);}
  }
 }
 void audioDeviceAboutToStart(juce::AudioIODevice* d) override{
  callbackRunning=true;const auto rate=d->getCurrentSampleRate(),was=deviceRate.exchange(rate);
  if(was>0&&rate!=was)lost=true;
  std::lock_guard guard(lock);liveAudio.resetCapture();
 }
 void audioDeviceStopped() override{callbackRunning=false;lost=true;std::lock_guard guard(lock);liveAudio.resetCapture();}
 void audioDeviceError(const String&) override{callbackRunning=false;lost=true;}
 void audioDeviceIOCallbackWithContext(const float* const* in,int inputChannels,float* const* out,int channels,int n,const juce::AudioIODeviceCallbackContext&)override{
  juce::ScopedNoDenormals safe;
  for(int i=0;i<channels;++i)if(out[i])std::fill_n(out[i],n,0.f);
  std::unique_lock guard(lock,std::try_to_lock);
  if(guard&&channels>=2&&out[0]&&out[1]&&deviceRate.load()==timeline.rate){
   const float *left=nullptr,*right=nullptr;
   for(int i=0;i<inputChannels;++i)if(in[i]){if(!left)left=in[i];else{right=in[i];break;}}
   renderInput(out[0],out[1],n,false,left,right?right:left);
   float peak=0;
   for(int i=0;i<n;++i)peak=std::max({peak,std::abs(out[0][i]),std::abs(out[1][i])});
   outputPeak.store(peak,std::memory_order_relaxed);
  }
 }
 void renderInput(float* outL,float* outR,int n,bool offline,const float* inL,const float* inR){
  if(inL&&inR&&timeline.performance&&timeline.dsp)liveAudio.capture(inL,inR,n);
  timeline.render(outL,outR,n,offline,&liveAudio,inL,inR);
  publishTransport();
 }
 static const Effect& liveEffect(const Rack& rack,const std::string& id){
  for(const auto& fx:rack.effects)if(fx.id==id)return fx;
  throw std::runtime_error("Unknown live audio effect: "+id);
 }
 void configureLiveAudio(const var& q){
  auto config=PerformanceAudioConfig::parse(q);
  PerformanceAudio::Effects effects;
  for(const auto& key:config.racks){
   if(!config.enabled)continue;
   const auto& fx=liveEffect(timeline.track(int(key.first)).rack,key.second);
   if(!config.monitor)continue;
   auto existing=liveAudio.effects.find(key);
   effects[key]=existing!=liveAudio.effects.end()?existing->second:PerformanceAudio::makeEffect(fx,timeline.rate);
  }
  auto* device=manager.getCurrentAudioDevice();
  const bool capturing=device&&!device->getActiveInputChannels().isZero();
  const bool wantCapture=config.enabled||audioMonitorCapture.load();
  if(!headless&&wantCapture!=capturing){
   configureOutput(preference,wantCapture,true);
  }
  PerformanceAudio::Effects old;
  std::lock_guard guard(lock);
  old.swap(liveAudio.effects);
  liveAudio.set(std::move(config),std::move(effects),timeline.rate);
 }
 var readLiveAudio(){
  int window=0;
  std::array<float,8192> mono;
  auto out=object();
  {
   std::lock_guard guard(lock);
   put(out,"position",juce::int64(liveAudio.position));put(out,"sampleRate",timeline.rate);
   const auto& c=liveAudio.config;
   if(c.enabled&&c.envelope)put(out,"envelope",std::sqrt(liveAudio.meanSquare));
   if(c.enabled&&c.centroid&&liveAudio.filled==c.windowSize){
    window=c.windowSize;
    auto mid=std::copy_n(liveAudio.ring.data()+liveAudio.write,window-liveAudio.write,mono.begin());
    std::copy_n(liveAudio.ring.data(),liveAudio.write,mid);
   }
  }
  if(window){
   juce::MemoryOutputStream stream;
   for(int i=0;i<window;++i)stream.writeFloat(mono[i]);
   put(out,"pcm",juce::Base64::toBase64(stream.getData(),stream.getDataSize()));
  }
  return out;
 }
 void refreshRoutes(){
  std::set<Route> wanted;
  auto acceptsMidi=[](const Track& t,const String& id){
   if(t.rack.instrument.empty()||t.midiDeviceId=="__none__")return false;
   return t.midiDeviceId.empty()||t.midiDeviceId==id.toStdString();
  };
  for(const auto& id:enabledInputs){
   if(monitoring&&monitorTrack<timeline.tracks.size()&&acceptsMidi(timeline.tracks[monitorTrack],id))
    wanted.emplace(id,monitorTrack);
   if(!timeline.performance){
    for(size_t i=0;i<timeline.tracks.size();++i)
     if(timeline.tracks[i].inputMonitor&&acceptsMidi(timeline.tracks[i],id))wanted.emplace(id,i);
   }
   for(const auto& route:performanceRoutes)
    if(route.first==id&&route.second<timeline.tracks.size())wanted.insert(route);
  }
  std::erase_if(activeRoutes,[&](const auto& entry){
   const auto& [route,held]=entry;
   if(wanted.contains(route))return false;
   auto& live=timeline.tracks[route.second].live;
   for(int ch=0;ch<16;++ch){
    if(held.pedals[ch])live.push_back({0,uint8_t(0xb0|ch),64,0,held.source});
    for(int n=0;n<128;++n)for(int voice=0;voice<held.notes[ch][n];++voice)
     live.push_back({0,uint8_t(0x80|ch),uint8_t(n),0,held.source});
   }
   return true;
  });
  for(const auto& route:wanted){
   auto [it,added]=activeRoutes.try_emplace(route);
   if(added)it->second.source=nextSource++;
  }
 }
 void handleIncomingMidiMessage(juce::MidiInput* input,const juce::MidiMessage& m)override{
  if(input)receiveMidi(input->getIdentifier(),m);
 }
 void receiveMidi(const String& id,const juce::MidiMessage& m){
  const double receivedAtMs=double(juce::Time::currentTimeMillis());
  const int sz=m.getRawDataSize();const auto* bytes=m.getRawData();
  if(sz<1||sz>3||bytes[0]<0x80||bytes[0]>=0xf0)return;
  std::lock_guard guard(lock);
  if(!enabledInputs.contains(id))return;
  Midi note{0,bytes[0],uint8_t(sz>1?bytes[1]:0),uint8_t(sz>2?bytes[2]:0)};
  const int ch=note.status&15,type=note.status>>4;
  for(auto it=activeRoutes.lower_bound({id,0});it!=activeRoutes.end()&&it->first.first==id;++it){
   auto& held=it->second;
   auto& track=timeline.tracks[it->first.second];
   if(track.midiChannel>0&&(ch+1)!=track.midiChannel)continue;
   auto routed=note;
   if((type==8||type==9)&&track.transpose!=0)routed.data1=uint8_t(std::clamp(int(note.data1)+track.transpose,0,127));
   auto& owned=held.notes[ch][routed.data1];
   if(type==9&&routed.data2)owned=std::min<int>(owned+1,255);
   else if(type==8||type==9){if(!owned)continue;--owned;}
   if(type==11&&(routed.data1==120||routed.data1==123)){held.notes[ch].fill(0);held.pedals[ch]=false;}
   if(type==11&&routed.data1==64)held.pedals[ch]=routed.data2>=64;
   routed.source=held.source;routed.sustain=held.pedals[ch];
   if(track.live.size()<4096)track.live.push_back(routed);else track.core->reset();
  }
  const int recordTrack=monitoring&&monitorTrack<timeline.tracks.size()?int(monitorTrack):-1;
  const auto capture=captureMidi(note.status,recordTrack);
  const bool performanceInput=timeline.performance&&timeline.dsp;
  if((capture.needed()||performanceInput)&&receivedCount<received.size()){
   auto capturedNote=note;
   bool accept=capture.track>=0;
   if(capture.track>=0&&size_t(capture.track)<timeline.tracks.size()){
    const auto& rt=timeline.tracks[size_t(capture.track)];
    if(rt.midiDeviceId=="__none__"||(!rt.midiDeviceId.empty()&&rt.midiDeviceId!=id.toStdString()))accept=false;
    if(rt.midiChannel>0&&(ch+1)!=rt.midiChannel)accept=false;
    if((type==8||type==9)&&rt.transpose!=0)capturedNote.data1=uint8_t(std::clamp(int(note.data1)+rt.transpose,0,127));
   }
   if(accept||capture.controller||performanceInput){
    received[receivedCount++]={accept?capture.track:-1,capturedNote,timeline.frame/timeline.rate,(performanceInput||capture.controller)?id:String(),receivedAtMs};
    pendingMidiCount.store(receivedCount,std::memory_order_release);
   }
  }
 }
 void selectInputs(const var& request){
  const auto* ids=request["ids"].getArray();if(!ids)throw std::runtime_error("Missing MIDI input IDs");
  const size_t target=field(request,"track",monitorTrack,0,63);
  std::set<String> wanted;for(auto& id:*ids)wanted.insert(id.toString());
  std::vector<std::unique_ptr<juce::MidiInput>> added;
  for(auto& id:wanted)if(std::none_of(inputs.begin(),inputs.end(),[&](auto& in){return in->getIdentifier()==id;})){
   auto in=juce::MidiInput::openDevice(id,this);if(!in)throw std::runtime_error("MIDI input unavailable");added.push_back(std::move(in));
  }
  std::erase_if(inputs,[&](const auto& in){return !wanted.count(in->getIdentifier());});
  {std::lock_guard guard(lock);enabledInputs=std::move(wanted);monitorTrack=target;refreshRoutes();}
  for(auto& in:added){in->start();inputs.push_back(std::move(in));}
 }
 void load(const var& q){
  juce::Array<var> single;const auto* racks=q["racks"].getArray();
  if(!racks){single.add(q["preset"]);racks=&single;}
  if(racks->size()>64||racks->isEmpty())throw std::runtime_error("Expected 1 to 64 native racks");
  double rate=headless?timeline.rate:deviceRate.load();
  if(rate<=0)throw std::runtime_error("No audio output available");
  decltype(audioAssets) newAssets;
  if(const auto* assets=q["audioAssets"].getDynamicObject()){
   for(const auto& prop:assets->getProperties())
    newAssets.emplace(prop.name.toString().toStdString(),std::make_shared<AudioAsset>(prop.value));
  }
  Timeline next(rate);
  for(const auto& r:*racks){
   auto spec=rack(r,bool(r["audioTrack"]));auto core=std::make_shared<Core>();core->load(spec,rate);next.tracks.push_back({std::move(spec),std::move(core)});
   auto& t=next.tracks.back();
   for(size_t i=0;i<2;++i)t.sends[i]=t.sendBase[i]=field(r["sends"],Timeline::busNames[i],0,0,1);
  }
  for(size_t i=0;i<next.buses.size();++i){
   const auto& value=q["buses"][Timeline::busNames[i]];if(value.isVoid())continue;
   auto& bus=next.buses[i];bus.rack=rack(value,true);bus.emptyReturn=i<2&&bus.rack.effects.empty();
   bus.core=std::make_shared<Core>();bus.core->load(bus.rack,rate);
  }
  next.setupScratch();
  auto config=liveAudio.config;
  PerformanceAudio::Effects effects,old;
  std::erase_if(config.racks,[&](const auto& key){
   if(key.first>=next.tracks.size())return true;
   for(const auto& fx:next.tracks[key.first].rack.effects)if(fx.id==key.second){
    if(config.enabled&&config.monitor)effects[key]=PerformanceAudio::makeEffect(fx,rate);
    return false;
   }
   return true;
  });
  {std::lock_guard guard(lock);std::swap(next,timeline);newAssets.swap(audioAssets);old.swap(liveAudio.effects);liveAudio.resetCapture();
   liveAudio.set(std::move(config),std::move(effects),rate);receivedCount=0;pendingMidiCount.store(0,std::memory_order_release);activeRoutes.clear();updateAudioCaptureFlag();refreshRoutes();publishTransport();}
  publishMeterTargets();
  syncAudioCaptureDevice();
 }
 void play(const var& q){
  const auto* rows=q["events"].getArray();
  if(!rows||rows->size()>1000000||timeline.tracks.empty())throw std::runtime_error("Missing racks or invalid event count");
  Timeline plan(timeline.rate);plan.metronome.configure(q,timeline.rate);plan.tracks.resize(timeline.tracks.size());
  if(const auto* clips=q["audioClips"].getArray())for(const auto& clip:*clips){
   const auto id=text(clip,"assetId");
   auto it=audioAssets.find(id);
   if(it==audioAssets.end())throw std::runtime_error("Missing arrangement audio asset");
   const int track=int(number(clip["track"],0,plan.tracks.size()-1));
   if(!timeline.tracks[track].rack.instrument.empty())throw std::runtime_error("Expected audio track");
   plan.tracks[track].audio.push_back({it->second,plan.frames(number(clip["time"],0,1e9)),plan.frames(number(clip["duration"],0,1e9)),number(clip["offset"],0,1e9)});
  }
  for(auto& row:*rows){
   Event e;e.at=plan.frames(number(row["time"],0,1e9));e.track=plan.targetIndex(row["track"]);
   if(has(row,"address")){e.parameter=true;e.change={0,automationId(row),float(number(row["value"],-1e12,1e12))};}
   else {if(e.track>=plan.tracks.size())throw std::runtime_error("MIDI requires an instrument track");e.midi=readMidi(row);}
   plan.events.push_back(e);
  }
  std::stable_sort(plan.events.begin(),plan.events.end(),[](const auto& a,const auto& b){return a.at<b.at;});
  plan.end=plan.frames(number(q["end"],0,1e9));plan.playing=true;plan.setLoop(q["loop"]);
  plan.frame=plan.frames(field(q,"position",0,0,1e9));if(plan.loop && (plan.frame<plan.loopA||plan.frame>=plan.loopB))plan.frame=plan.loopA;
  plan.cursor=plan.lower(plan.frame);plan.seekChase=plan.chase(plan.frame);plan.useSeekChase=true;plan.setupScratch();plan.sessionFrame=plan.frame;
  if(q.hasProperty("slots")){auto slots=prepareSlots(plan,q["slots"],plan.sessionFrame,plan.frame);publishSlots(plan,slots);}
  {std::lock_guard guard(lock);
   for(size_t i=0;i<plan.tracks.size()+plan.buses.size();++i){
    auto& dest=plan.target(i);auto& source=timeline.target(i);dest.core.swap(source.core);
    std::swap(dest.rack,source.rack);dest.emptyReturn=source.emptyReturn;dest.sendBase=dest.sends=source.sendBase;
    dest.inputMonitor=source.inputMonitor;dest.audioInputMode=source.audioInputMode;dest.audioInputGain=source.audioInputGain;
    dest.midiDeviceId=source.midiDeviceId;dest.midiChannel=source.midiChannel;dest.transpose=source.transpose;
   }
   std::swap(timeline,plan);timeline.resetVoices();lastPlaying=true;publishTransport();
  }
  publishMeterTargets();
 }
 var command(const var& q){
  const auto op=text(q,"op");auto out=object();
  if(op=="performanceAudio"){configureLiveAudio(q);return out;}
  if(op=="performanceAudioRead")return readLiveAudio();
  if(op=="outputOptions"){
   auto name=OutputRequest::deviceName(q["device"]);
   if(headless){if(name.isNotEmpty())throw std::runtime_error("Unknown offline output");OutputCatalog::Options o;o.rates.add(timeline.rate);o.buffers.add(512);return o.json();}
   return OutputCatalog(manager).options(name,manager.getCurrentAudioDevice()).json();
  }
  if(op=="releaseOutput"){
   openedOutput.clear();triedOutput=true;unhealthySince=0;outputProblem=false;deviceError.clear();
   if(!headless){manager.closeAudioDevice();deviceRate=0;lost=false;}
   return out;
  }
  if(op=="configureOutput"){configureOutput(OutputRequest::parse(q["output"]),wantAudioCapture());return devices();}
  if(op=="setDspBackend"){
   setDspBackend(parseDspBackend(text(q,"backend")));
   put(out,"dspBackend",String(dspBackendName(dspBackend())));
   juce::Array<var> backends;for(const auto& b:availableDspBackends())backends.add(String(b));
   put(out,"availableDspBackends",backends);
   return out;
  }
  if(op=="load"||op=="status")ensureOutput();
  if(op=="load"){load(q);juce::Array<var> params;for(const auto& t:timeline.tracks){juce::Array<var> set;for(const auto& p:t.core->parameters())set.add(json(p));params.add(set);}put(out,"parameters",params);return out;}
  if(op=="replaceRack"){
   auto index=timeline.targetIndex(q["track"]);auto& target=timeline.target(index);
   if(!target.core)throw std::runtime_error("Missing native rack");
   bool bus=index>=timeline.tracks.size();auto spec=rack(q["preset"],bus||bool(q["preset"]["audioTrack"]));
   PerformanceAudio::Effects replacements,retired;
   for(const auto& [key,core]:liveAudio.effects)if(key.first==index){
    for(const auto& fx:spec.effects)if(fx.id==key.second)replacements[key]=PerformanceAudio::makeEffect(fx,timeline.rate);
   }
   target.core->load(spec,timeline.rate);
   {std::lock_guard guard(lock);target.rack=std::move(spec);
    for(auto it=liveAudio.effects.begin();it!=liveAudio.effects.end();){
     if(it->first.first==index)retired.insert(liveAudio.effects.extract(it++));
     else ++it;
    }
    liveAudio.effects.merge(replacements);
    target.emptyReturn=bus&&index<timeline.tracks.size()+2&&target.rack.effects.empty();}
   juce::Array<var> params;
   for(const auto& p:target.core->parameters())params.add(json(p));
   put(out,"parameters",params);return out;
  }
  if(op=="inspectRead" || op=="inspectClose"){
   const auto token=text(q,"token"),device=text(q,"device");
   if(token.size()>128 || device.size()>300)throw std::runtime_error("Invalid inspector target");
   ProbeFrame frame;double rate;
   const bool wave=q["wave"],spectrum=q["spectrum"],performance=q["performance"];
   {
    std::lock_guard guard(lock);auto& probes=timeline.coreFor(q["track"]).probes();
    if(op=="inspectClose"){probes.remove(token);return out;}
    rate=timeline.rate;frame=probes.read(token,device,wave||spectrum,performance,rate);
   }
   return inspectFrame(frame,rate,device!="channel" && device!="instrument",wave,spectrum,performance);
  }
  if(op=="meters"){
   MeterTargets copy;
   {std::lock_guard mguard(meterMutex);copy=meterTargets;}
   juce::Array<var> levels,buses;
   auto read=[&](const std::shared_ptr<Core>& core){
    auto rms=core?core->probes().readMeter(copy.rate):std::array<double,2>{};
    juce::Array<var> pair;pair.add(rms[0]);pair.add(rms[1]);return pair;
   };
   for(const auto& core:copy.tracks)levels.add(read(core));
   for(const auto& core:copy.buses)buses.add(read(core));
   put(out,"tracks",levels);put(out,"buses",buses);return out;
  }
  if(op=="play"){play(q);return out;}
  if(op=="launch"){
   int64_t origin,arrange;{std::lock_guard guard(lock);origin=timeline.sessionFrame;arrange=timeline.frame;}
   auto at=std::max(origin,timeline.frames(field(q,"at",origin/timeline.rate,0,1e9)));
   auto changes=prepareSlots(timeline,q["slots"],at,arrange+(at-origin));
   std::lock_guard guard(lock);publishSlots(timeline,changes);return out;
  }
  if(op=="performanceDsp"){
   {
    std::lock_guard guard(lock);
    const bool active=q["active"],enabled=active&&bool(q["enabled"]);
    if(active&&timeline.playing)throw std::runtime_error("Stop transport before entering Performance");
    if(enabled&&!timeline.dsp)timeline.stop();
    if(enabled&&(!timeline.dsp||bool(q["reset"]))){timeline.performanceQuarter=0;timeline.nextPerformanceBeat=0;timeline.metronome.age=-1;}
    timeline.performance=active;timeline.dsp=enabled;
    if(!active){timeline.stop();timeline.outputGain=1;}
    timeline.performanceBpm=number(q["bpm"],1,6e7);
    timeline.performanceBeats=int(number(q["beats"],1,255));
    int unit=int(number(q["unit"],1,1024));
    if(unit!=timeline.performanceUnit)timeline.nextPerformanceBeat=int64_t(std::ceil(timeline.performanceQuarter*unit/4));
    timeline.performanceUnit=unit;
    timeline.metronome.enabled=q["click"];
    updateAudioCaptureFlag();
    refreshRoutes();
   }
   syncAudioCaptureDevice();
   return out;
  }
  if(op=="setTrackMonitors"){
   const auto* rows=q["tracks"].getArray();
   if(!rows)throw std::runtime_error("Missing track monitor list");
   struct Update{size_t track;bool monitor;int mode;float gain;std::string device;int channel;int transpose;};
   std::vector<Update> updates;
   updates.reserve(size_t(rows->size()));
   for(const auto& row:*rows){
    const auto track=size_t(number(row["track"],0,63));
    const bool mon=bool(row["monitor"]);
    int mode=0;
    if(row["audioInputMode"].isString()){
     const auto m=row["audioInputMode"].toString();
     if(m=="left")mode=1;else if(m=="right")mode=2;
    }
    const float gain=float(field(row,"audioInputGain",1,0,8));
    const std::string device=row["midiDeviceId"].isString()?row["midiDeviceId"].toString().toStdString():"";
    const int channel=int(field(row,"midiChannel",0,0,16));
    const int transpose=int(field(row,"transpose",0,-48,48));
    updates.push_back({track,mon,mode,gain,device,channel,transpose});
   }
   {
    std::lock_guard guard(lock);
    for(const auto& u:updates){
     if(u.track>=timeline.tracks.size())continue;
     auto& t=timeline.tracks[u.track];
     const bool wasMonitor=t.inputMonitor;
     const bool routeChanged=(t.midiDeviceId!=u.device||t.midiChannel!=u.channel||t.transpose!=u.transpose);
     t.inputMonitor=u.monitor;
     t.audioInputMode=u.mode;
     t.audioInputGain=u.gain;
     t.midiDeviceId=u.device;
     t.midiChannel=u.channel;
     t.transpose=u.transpose;
     if(!wasMonitor&&u.monitor&&!t.rack.instrument.empty()){
      for(int ch=0;ch<16;++ch){
       t.live.push_back({0,uint8_t(0xb0|ch),64,0,0});
       t.live.push_back({0,uint8_t(0xb0|ch),123,0,0});
      }
     }
     if(routeChanged){
      for(auto& [route,held]:activeRoutes){
       if(route.second!=u.track)continue;
       for(int ch=0;ch<16;++ch){
        if(held.pedals[ch]){t.live.push_back({0,uint8_t(0xb0|ch),64,0,held.source});held.pedals[ch]=false;}
        for(int n=0;n<128;++n){
         for(int voice=0;voice<held.notes[ch][n];++voice)t.live.push_back({0,uint8_t(0x80|ch),uint8_t(n),0,held.source});
         held.notes[ch][n]=0;
        }
       }
      }
     }
    }
    refreshRoutes();
    updateAudioCaptureFlag();
   }
   try{syncAudioCaptureDevice();}
   catch(...){
    std::lock_guard guard(lock);
    for(auto& t:timeline.tracks)if(t.rack.instrument.empty())t.inputMonitor=false;
    updateAudioCaptureFlag();
    throw;
   }
   return out;
  }
  if(op=="metronome"){std::lock_guard guard(lock);timeline.metronome.enabled=q["enabled"];if(!timeline.metronome.enabled&&!timeline.metronome.counting())timeline.metronome.age=-1;return out;}
  if(op=="setMonitor"){
   std::lock_guard guard(lock);bool enable=q["enabled"];
   auto target=size_t(field(q,"track",monitorTrack,0,63));
   if(enable&&target>=timeline.tracks.size())throw std::runtime_error("Unknown monitor track");
   monitorTrack=target;monitoring=enable;refreshRoutes();return out;
  }
  if(op=="setPerformanceMidiRoutes"){
   const auto* routes=q["routes"].getArray();
   if(!routes)throw std::runtime_error("Missing MIDI routes");
   std::set<Route> wanted;
   for(const auto& route:*routes){
    if(!route["deviceId"].isString()||route["deviceId"].toString().isEmpty())throw std::runtime_error("Missing MIDI device identifier");
    if(!route["track"].isInt()&&!route["track"].isInt64())throw std::runtime_error("Invalid MIDI track");
    wanted.emplace(route["deviceId"].toString(),number(route["track"],0,63));
   }
   std::lock_guard guard(lock);performanceRoutes=std::move(wanted);refreshRoutes();return out;
  }
  if(op=="setMidiInputs"){selectInputs(q);return devices();}
  if(op=="status"){out=devices();std::lock_guard guard(lock);put(out,"monitoring",monitoring);put(out,"outputPeak",outputPeak.load());put(out,"playing",timeline.playing);put(out,"position",timeline.frame/timeline.rate);put(out,"sessionPosition",timeline.sessionFrame/timeline.rate);put(out,"sessionTick",timeline.clipClock().tick());put(out,"monitorTrack",int(monitorTrack));put(out,"tracks",int(timeline.tracks.size()));return out;}
  if(op=="snapshot"){
   juce::Array<var> rows;auto buses=object();
   for(const auto& t:timeline.tracks){
    auto row=json(t.rack),sends=object();for(size_t i=0;i<2;++i)put(sends,Timeline::busNames[i],t.sendBase[i]);
    if(t.rack.instrument.empty())put(row,"audioTrack",true);put(row,"sends",sends);rows.add(row);
   }
   for(size_t b=0;b<timeline.buses.size();++b)if(timeline.buses[b].core)put(buses,Timeline::busNames[b],json(timeline.buses[b].rack));
   put(out,"racks",rows);put(out,"buses",buses);return out;
  }
  if(op=="quit")return out;
  if(op=="render"||op=="renderPcm24"){
   if(!headless)throw std::runtime_error("Render requires --headless");
   const int frames=number(q["frames"],1,65536);
   std::vector<float> l(frames),r(frames);
   const auto readChannel=[&](const char* key){
    std::vector<float> samples;
    if(!has(q,key))return samples;
    const auto* values=q[key].getArray();
    if(!values||values->size()!=frames)throw std::runtime_error("Input channel must match render length");
    samples.reserve(frames);
    for(const auto& value:*values)samples.push_back(float(number(value,-1,1)));
    return samples;
   };
   auto inL=readChannel("inputLeft"),inR=readChannel("inputRight");
   if(!inR.empty()&&inL.empty())throw std::runtime_error("Missing left input");
   const float* sourceLeft=inL.empty()?nullptr:inL.data();
   {std::lock_guard guard(lock);renderInput(l.data(),r.data(),frames,true,sourceLeft,inR.empty()?sourceLeft:inR.data());}
   if(op=="renderPcm24"){
    // Pack little-endian stereo once; an export block stays below 512 KiB on the wire.
    int kept=frames;
    if(bool(q["tail"])){
     while(kept>0&&std::abs(l[kept-1])<=1e-6f&&std::abs(r[kept-1])<=1e-6f)--kept;
    }
    std::vector<uint8_t> bytes(size_t(kept)*6);
    for(int i=0;i<kept;++i)for(int ch=0;ch<2;++ch){
     const float value=ch?r[i]:l[i];
     if(!std::isfinite(value))throw std::runtime_error("Cannot export non-finite audio samples");
     const auto pcm=uint32_t(std::clamp(std::lround(std::clamp(value,-1.f,1.f)*8388608.),-8388608L,8388607L));
     const auto offset=i*6+ch*3;
     bytes[offset]=uint8_t(pcm);bytes[offset+1]=uint8_t(pcm>>8);bytes[offset+2]=uint8_t(pcm>>16);
    }
    put(out,"frames",kept);put(out,"pcm",kept?juce::Base64::toBase64(bytes.data(),bytes.size()):String());
    return out;
   }
   juce::Array<var> left,right;for(int i=0;i<frames;++i){left.add(l[i]);right.add(r[i]);}
   put(out,"left",left);put(out,"right",right);return out;
  }
  std::lock_guard guard(lock);
  if(op=="stop"){timeline.stop();publishTransport();return out;}
  if(op=="seek"){timeline.seek(timeline.frames(number(q["position"],0,1e9)));publishTransport();return out;}
  if(op=="setLoop"){timeline.setLoop(q["loop"]);return out;}
  auto index=timeline.targetIndex(q["track"]);auto& t=timeline.target(index);if(!t.core)throw std::runtime_error("Missing native rack");
  if(op=="setParam"||op=="resumeParam"){
   auto device=text(q,"device"),path=text(q,"address");auto key=automationId(q);
   if(op=="resumeParam"){t.overrides.erase(key);return out;}
   const float value=number(q["value"],-1e12,1e12);
   if(!t.core->setParameter(device,path,value))throw std::runtime_error("Unknown parameter");
   if(auto it=liveAudio.effects.find({index,device});it!=liveAudio.effects.end())it->second->setParameter(device,path,value);
   if(device=="instrument")t.rack.values[path]=value;
   for(auto& fx:t.rack.effects)if(fx.id==device)fx.values[path]=value;
   t.overrides.insert(key);return out;
  }
  if(op=="setMix"){
   t.rack.gain=field(q,"gain",t.rack.gain,0,10);t.rack.pan=field(q,"pan",t.rack.pan,-1,1);
   if(q.hasProperty("sends"))for(size_t i=0;i<2;++i){
    const auto* bus=Timeline::busNames[i];if(!q["sends"].hasProperty(bus))continue;
    t.sends[i]=t.sendBase[i]=number(q["sends"][bus],0,1);t.overrides.insert(Timeline::sendId(i));
   }
   for(const char* p:{"gain","pan"})if(has(q,p))t.overrides.insert(parameterId("mixer",p));
   t.core->setMix(t.rack.gain,t.rack.pan);return out;
  }
  if(op=="bypass"){
   auto id=text(q,"device");bool value=q["bypassed"];
   if(!t.core->setBypass(id,value))throw std::runtime_error("Unknown effect");
   if(auto it=liveAudio.effects.find({index,id});it!=liveAudio.effects.end())it->second->setBypass(id,value);
   for(auto& fx:t.rack.effects)if(fx.id==id)fx.bypass=value;
   return out;
  }
  if(index>=timeline.tracks.size())throw std::runtime_error("MIDI requires an instrument track");
  Midi m{};
  if(op=="noteOn"||op=="noteOff"){
   m.status=(op=="noteOn"?0x90:0x80)+int(field(q,"channel",1,1,16))-1;
   m.data1=number(q["note"],0,127);m.data2=std::lround(127*field(q,"velocity",1,0,1));
  }else if(op=="midi"){
   m.status=number(q["status"],128,239);m.data1=field(q,"data1",0,0,127);m.data2=field(q,"data2",0,0,127);
  }else throw std::runtime_error("Unknown native operation");
  if(t.live.size()>=4096)throw std::runtime_error("Live MIDI queue full");
  t.live.push_back(m);return out;
 }
};
}
int main(int argc,char** argv){
 bool headless=false;double rate=48000;
 for(int i=1;i<argc;++i){
  const std::string a=argv[i];if(a=="--headless")headless=true;
  else if(a=="--sample-rate"&&i+1<argc){rate=std::atof(argv[++i]);if(!(rate>=8000&&rate<=384000))return 2;}
  else if(a=="--dsp-backend"&&i+1<argc){try{sg::setDspBackend(sg::parseDspBackend(argv[++i]));}catch(...){return 2;}}
  else if(a.starts_with("--dsp-backend=")){try{sg::setDspBackend(sg::parseDspBackend(a.substr(14)));}catch(...){return 2;}}
  else if(a=="--dsp-cache-dir"&&i+1<argc){sg::setDspCacheDirectory(argv[++i]);}
  else if(a.starts_with("--dsp-cache-dir=")){sg::setDspCacheDirectory(a.substr(16));}
  else {std::cerr<<"Usage: ShallowGrooveEngine [--headless] [--sample-rate Hz] [--dsp-backend auto|llvm|wasm|interpreter] [--dsp-cache-dir DIR]\n";return 2;}
 }
 if(!openProtocol())return 2;
 juce::ScopedJuceInitialiser_GUI initialiser;
 NativeHost host(headless,rate);
 auto reply=[&](const var& q){
  var result;
  try{result=host.command(q);put(result,"ok",true);}
  catch(const std::exception& e){result=object();put(result,"ok",false);put(result,"error",String::fromUTF8(e.what()));}
  put(result,"id",q["id"]);send(result);
 };
 auto parse=[](const std::string& line){return line.size()<=size_t(std::numeric_limits<int>::max())?juce::JSON::parse(String::fromUTF8(line.data(),int(line.size()))):var();};
 if(headless){
  for(std::string line;std::getline(std::cin,line);){
   auto q=parse(line);reply(q);if(q["op"].toString()=="quit")break;
  }
  return 0;
 }
 auto* messages=juce::MessageManager::getInstance();
 bool running=true;
 auto finish=[&]{
  running=false;
#if !JUCE_MAC
  messages->stopDispatchLoop();
#endif
 };
 std::thread reader([&]{
  for(std::string line;std::getline(std::cin,line);){
   const auto q=parse(line);
   const auto op=q["op"].toString();
   // DSP compilation can take seconds; keep the CoreAudio and UI clock running.
   if(op=="replaceRack"){reply(q);continue;}
   std::promise<void> completed;
   auto waiting=completed.get_future();
   juce::MessageManager::callAsync([&]{reply(q);completed.set_value();});
   waiting.get();if(op=="quit")break;
  }
  juce::MessageManager::callAsync(finish);
 });
#if JUCE_MAC
 // There is no NSApplication in this command-line audio service.
 while(running)CFRunLoopRunInMode(kCFRunLoopDefaultMode,0.2,true);
#else
 messages->runDispatchLoop();
#endif
 reader.join();return 0;
}
