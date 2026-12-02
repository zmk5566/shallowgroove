import {useEffect,useMemo,useState,useSyncExternalStore} from 'react';
import type {Locale} from '../model/descriptions';
import type {Track} from '../model/project';
import {
 BUILTIN_OSC_INPUT_PRESETS,
 defaultTrackInput,
 deleteCustomOscPreset,
 loadCustomOscPresets,
 presetOscInput,
 saveCustomOscPreset,
 type AudioInputMode,
 type OscExpressionMode,
 type OscInputPreset,
 type TrackAudioInput,
 type TrackInput,
 type TrackMidiInput,
 type TrackOscInput,
} from '../model/track-input';
import type {PerformanceSignals} from '../hardware/performance-signals';
import type {TrackOscActivity} from '../audio/track-osc-input';

export interface TrackParamOption {
 key: string;
 device: string;
 address: string;
 label: string;
}

export interface TrackMidiDeviceOption {
 id: string;
 name: string;
 enabled: boolean;
}

const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
function midiNoteName(n: number | null | undefined) {
 if (n === null || n === undefined || !Number.isFinite(n) || n <= 0) return '—';
 const p = Math.max(0, Math.min(127, Math.round(n)));
 return `${NOTE_NAMES[p % 12]}${Math.floor(p / 12) - 1} (${p})`;
}

const CYHULU_HOLE_ORDER: readonly {idx: number; label: string}[] = [
 {idx: 5, label: 'S5'},
 {idx: 4, label: 'S4'},
 {idx: 3, label: 'S3'},
 {idx: 2, label: 'S2'},
 {idx: 1, label: 'S1'},
 {idx: 0, label: 'S0'},
 {idx: 6, label: 'B'},
];

export function TrackInputPanel({
 track,
 trackIndex,
 selected,
 onSelect,
 onChangeTrack,
 locale,
 midiInputs,
 signals,
 paramOptions,
 activity,
 onEnsureCyHulu,
 onError,
}: {
 track: Track;
 trackIndex: number;
 selected?: boolean;
 onSelect?: () => void;
 onChangeTrack: (index: number, patch: Partial<Track>) => void;
 locale: Locale;
 midiInputs: TrackMidiDeviceOption[];
 signals: PerformanceSignals;
 paramOptions: TrackParamOption[];
 activity: TrackOscActivity | null;
 onEnsureCyHulu: () => Promise<void>;
 onError: (msg: string) => void;
}) {
 const zh = locale === 'zh-CN';
 const input = defaultTrackInput(track);
 const signalSnap = useSyncExternalStore(signals.subscribe, signals.snapshot);
 const [customPresets, setCustomPresets] = useState<OscInputPreset[]>(() => loadCustomOscPresets());
 const [presetDraft, setPresetDraft] = useState('');
 const [showSavePreset, setShowSavePreset] = useState(false);
 const [showNewEndpoint, setShowNewEndpoint] = useState(false);
 const [epName, setEpName] = useState('');
 const [epPort, setEpPort] = useState('9000');
 const [epBusy, setEpBusy] = useState(false);

 useEffect(() => {
  setShowSavePreset(false);
  setShowNewEndpoint(false);
 }, [track.id]);

 const allPresets = useMemo(() => [...BUILTIN_OSC_INPUT_PRESETS, ...customPresets], [customPresets]);

 function updateInput(next: TrackInput) {
  onChangeTrack(trackIndex, {input: next});
 }

 function toggleMonitor() {
  onChangeTrack(trackIndex, {monitor: !track.monitor});
 }

 const isAudio = track.kind === 'audio';
 const headerKind = isAudio ? (zh ? '音频输入' : 'AUDIO IN') : input.kind === 'osc' ? (zh ? 'OSC 乐器输入' : 'OSC IN') : (zh ? 'MIDI 输入' : 'MIDI IN');

 // OSC endpoint lookup when in OSC mode
 const oscInput = input.kind === 'osc' ? input : null;
 const oscEndpointId = oscInput?.endpointId ?? 'default';
 const oscEndpoint = oscInput ? signalSnap.osc.endpoints.find(e => e.id === oscEndpointId) : undefined;
 const oscReady = Boolean(oscEndpoint?.enabled);

 async function enableOscEndpoint() {
  if (!oscInput) return;
  setEpBusy(true);
  try {
   if (oscEndpointId === 'cyhulu' && !oscEndpoint) {
    await onEnsureCyHulu();
   } else if (oscEndpoint) {
    await signals.configure({op: 'put', endpoint: {...oscEndpoint, enabled: true}});
   } else {
    const port = oscEndpointId === 'cyhulu' ? 12000 : 9000;
    await signals.configure({
     op: 'put',
     endpoint: {id: oscEndpointId, name: oscEndpointId === 'cyhulu' ? 'CyHulu' : 'OSC', host: '0.0.0.0', port, enabled: true},
    });
   }
  } catch (e) {
   onError(String(e));
  } finally {
   setEpBusy(false);
  }
 }

 async function addCustomEndpoint() {
  const port = Number(epPort);
  if (!Number.isInteger(port) || port < 1024 || port > 65535) {
   onError(zh ? 'UDP 端口须为 1024–65535 整数' : 'UDP port must be an integer between 1024 and 65535');
   return;
  }
  const name = epName.trim() || `OSC ${port}`;
  const id = 'osc-' + name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') + '-' + port;
  setEpBusy(true);
  try {
   await signals.configure({op: 'put', endpoint: {id, name, host: '0.0.0.0', port, enabled: true}});
   if (oscInput) updateInput({...oscInput, endpointId: id});
   setEpName('');
   setShowNewEndpoint(false);
  } catch (e) {
   onError(String(e));
  } finally {
   setEpBusy(false);
  }
 }

 const selectedParamKey = oscInput?.expressionDevice && oscInput?.expressionAddress
  ? JSON.stringify([oscInput.expressionDevice, oscInput.expressionAddress])
  : '';

 return (
  <section
   className={`device-panel track-input-panel ${selected ? 'device-selected' : ''} ${track.monitor ? 'monitoring' : ''}`}
   onPointerDownCapture={onSelect}
   onFocusCapture={onSelect}
  >
   <header>
    <h2>
     <button className="device-select" aria-label="Select track input" aria-pressed={selected} onClick={onSelect}>
      <span className="device-dot" />
      {headerKind}
     </button>
    </h2>
    <button
     className="input-monitor-btn"
     aria-label={`Toggle monitor for ${track.name}`}
     aria-pressed={Boolean(track.monitor)}
     title={zh ? '实时监听：忽略本轨预录数据，未开 Record 不覆盖' : 'Live monitor: ignore pre-recorded track data without overwriting'}
     onClick={toggleMonitor}
    >
     {track.monitor ? (zh ? 'IN 监听中' : 'IN LIVE') : (zh ? 'IN 监听' : 'IN OFF')}
    </button>
   </header>

   <div className="device-content track-input-body">
    {isAudio ? (
     <div className="track-input-section">
      <p className="track-input-hint">
       {track.monitor
        ? (zh ? '已开启监听：屏蔽本轨预录音频，麦克风直通效果链（不覆盖原轨）。' : 'Monitor ON: pre-recorded clips muted, live mic routed through FX chain.')
        : (zh ? '开启 IN 后屏蔽本轨预录音频，用真实麦克风经本轨效果器实时监听。' : 'Enable IN to bypass pre-recorded clips and monitor live mic through this rack.')}
      </p>
      <div className="track-input-grid">
       <label>
        <span>{zh ? '声道模式' : 'Channel'}</span>
        <select
         aria-label="Audio input channel"
         value={(input as TrackAudioInput).channelMode ?? 'stereo'}
         onChange={e => updateInput({kind: 'audio', channelMode: e.target.value as AudioInputMode, inputGain: (input as TrackAudioInput).inputGain ?? 1})}
        >
         <option value="stereo">{zh ? '立体声 (L+R)' : 'Stereo (L+R)'}</option>
         <option value="left">{zh ? '单声道左 (Ch 1 → L/R)' : 'Mono Left (Ch 1)'}</option>
         <option value="right">{zh ? '单声道右 (Ch 2 → L/R)' : 'Mono Right (Ch 2)'}</option>
        </select>
       </label>
       <label className="track-input-range">
        <span>{zh ? '输入增益' : 'Input gain'}</span>
        <div className="track-input-slider-row">
         <input
          aria-label="Audio input gain"
          type="range"
          min={0}
          max={3}
          step={0.05}
          value={(input as TrackAudioInput).inputGain ?? 1}
          onChange={e => updateInput({kind: 'audio', channelMode: (input as TrackAudioInput).channelMode ?? 'stereo', inputGain: Number(e.target.value)})}
         />
         <output>{Math.round(((input as TrackAudioInput).inputGain ?? 1) * 100)}%</output>
        </div>
       </label>
      </div>
     </div>
    ) : (
     <div className="track-input-section">
      <div className="track-input-kind-switch" role="group" aria-label={zh ? '轨道输入源类型' : 'Track input source'}>
       <button
        type="button"
        aria-pressed={input.kind === 'midi'}
        onClick={() => updateInput({kind: 'midi'})}
       >
        MIDI
       </button>
       <button
        type="button"
        aria-pressed={input.kind === 'osc'}
        onClick={() => {
         if (input.kind === 'osc') return;
         const next = presetOscInput('cyhulu', customPresets);
         updateInput(next);
         void onEnsureCyHulu();
        }}
       >
        {zh ? 'OSC 乐器' : 'OSC Instrument'}
       </button>
      </div>

      {input.kind === 'midi' ? (
       <div className="track-input-grid">
        <label>
         <span>{zh ? 'MIDI 设备' : 'MIDI device'}</span>
         <select
          aria-label="Track MIDI device"
          value={(input as TrackMidiInput).deviceId ?? ''}
          onChange={e => updateInput({...(input as TrackMidiInput), kind: 'midi', deviceId: e.target.value || undefined})}
         >
          <option value="">{zh ? '全部已启用设备' : 'All enabled MIDI'}</option>
          {midiInputs.map(d => (
           <option key={d.id} value={d.id}>
            {d.name}{d.enabled ? '' : (zh ? ' (未启用)' : ' (off)')}
           </option>
          ))}
         </select>
        </label>
        <label>
         <span>{zh ? 'MIDI 通道' : 'Channel'}</span>
         <select
          aria-label="Track MIDI channel"
          value={(input as TrackMidiInput).channel ?? 0}
          onChange={e => {
           const ch = Number(e.target.value);
           updateInput({...(input as TrackMidiInput), kind: 'midi', channel: ch || undefined});
          }}
         >
          <option value={0}>{zh ? '全部 (1–16)' : 'All (1–16)'}</option>
          {Array.from({length: 16}, (_, idx) => (
           <option key={idx + 1} value={idx + 1}>Ch {idx + 1}</option>
          ))}
         </select>
        </label>
        <label className="track-input-range full">
         <span>{zh ? '移调 (半音)' : 'Transpose (st)'}</span>
         <div className="track-input-slider-row">
          <input
           aria-label="MIDI transpose"
           type="range"
           min={-24}
           max={24}
           step={1}
           value={(input as TrackMidiInput).transpose ?? 0}
           onChange={e => updateInput({...(input as TrackMidiInput), kind: 'midi', transpose: Number(e.target.value)})}
          />
          <output>{((input as TrackMidiInput).transpose ?? 0) > 0 ? `+${(input as TrackMidiInput).transpose}` : ((input as TrackMidiInput).transpose ?? 0)}</output>
          {((input as TrackMidiInput).transpose ?? 0) !== 0 && (
           <button type="button" className="mini-reset" onClick={() => updateInput({...(input as TrackMidiInput), kind: 'midi', transpose: 0})}>0</button>
          )}
         </div>
        </label>
       </div>
      ) : oscInput && (
       <>
        <div className="track-input-preset-row">
         <select
          aria-label="OSC instrument preset"
          value={allPresets.some(p => p.id === oscInput.preset) ? oscInput.preset! : '__custom__'}
          onChange={e => {
           if (e.target.value === '__custom__') return;
           const next = presetOscInput(e.target.value, customPresets);
           updateInput(next);
           if ((next.endpointId ?? 'default') === 'cyhulu') void onEnsureCyHulu();
          }}
         >
          {allPresets.map(p => (
           <option key={p.id} value={p.id}>{zh && p.nameZh ? p.nameZh : p.name}</option>
          ))}
          {!allPresets.some(p => p.id === oscInput.preset) && (
           <option value="__custom__">{zh ? '自定义配置' : 'Custom'}</option>
          )}
         </select>
         <button
          type="button"
          title={zh ? '保存当前 OSC 映射为可复用预设' : 'Save current OSC mapping as reusable preset'}
          onClick={() => { setPresetDraft(oscInput.name ?? ''); setShowSavePreset(v => !v); }}
         >
          {zh ? '存预设' : 'Save'}
         </button>
         {oscInput.preset && customPresets.some(p => p.id === oscInput.preset) && (
          <button
           type="button"
           title={zh ? '删除该自定义预设' : 'Delete custom preset'}
           onClick={() => setCustomPresets(deleteCustomOscPreset(oscInput.preset!))}
          >
           ×
          </button>
         )}
        </div>

        {showSavePreset && (
         <div className="track-input-inline-form">
          <input
           aria-label="Preset name"
           placeholder={zh ? '预设名称（如 CyHulu B调）' : 'Preset name'}
           value={presetDraft}
           onChange={e => setPresetDraft(e.target.value)}
          />
          <button
           type="button"
           disabled={!presetDraft.trim()}
           onClick={() => {
            const nextList = saveCustomOscPreset(presetDraft, oscInput);
            setCustomPresets(nextList);
            const saved = nextList.at(-1);
            if (saved) updateInput({...saved.input});
            setShowSavePreset(false);
           }}
          >
           {zh ? '保存' : 'OK'}
          </button>
         </div>
        )}

        <div className={`track-osc-status ${oscReady ? 'ready' : 'idle'}`}>
         <span className="osc-dot" />
         <span className="osc-status-text">
          {!signalSnap.available
           ? (zh ? '需桌面端监听 UDP OSC' : 'Desktop OSC needed')
           : oscReady
            ? `${oscEndpoint!.name} · UDP ${oscEndpoint!.port}`
            : (zh ? `OSC 未监听 (${oscEndpointId})` : `OSC off (${oscEndpointId})`)}
         </span>
         {signalSnap.available && !oscReady && (
          <button type="button" disabled={epBusy} onClick={() => void enableOscEndpoint()}>
           {zh ? '开启监听' : 'Start'}
          </button>
         )}
         <span className="osc-live-note" title={zh ? '当前收到音高' : 'Live incoming note'}>
          {activity ? `${midiNoteName(activity.pitch)} · ${Math.round(activity.breath * 100)}%` : '—'}
         </span>
        </div>

        {oscInput.stageTouchesStartArg !== undefined && oscInput.stageTouchesStartArg >= 0 && (
         <div className="osc-holes-bar" aria-label="Live CyHulu fingering">
          {CYHULU_HOLE_ORDER.map(h => {
           const active = Boolean(activity?.touches?.[h.idx]);
           return <span key={h.idx} className={`osc-hole ${active ? 'closed' : ''}`} title={h.label}>{h.label}</span>;
          })}
          <span className="osc-breath-meter" title={zh ? '气息强度' : 'Breath'}>
           <i style={{width: `${Math.round((activity?.breath ?? 0) * 100)}%`}} />
          </span>
         </div>
        )}

        <div className="track-input-grid">
         <label>
          <span>{zh ? 'OSC 端点' : 'Endpoint'}</span>
          <div className="track-input-inline-select">
           <select
            aria-label="OSC endpoint"
            value={oscEndpointId}
            onChange={e => {
             const id = e.target.value;
             if (id === '__new__') { setShowNewEndpoint(true); return; }
             updateInput({...oscInput, endpointId: id});
             if (id === 'cyhulu') void onEnsureCyHulu();
            }}
           >
            {!signalSnap.osc.endpoints.some(e => e.id === 'cyhulu') && (
             <option value="cyhulu">CyHulu (UDP 12000)</option>
            )}
            {signalSnap.osc.endpoints.map(ep => (
             <option key={ep.id} value={ep.id}>
              {ep.name} (:{ep.port}){ep.enabled ? '' : (zh ? ' · 停' : ' · off')}
             </option>
            ))}
            {oscEndpointId !== 'cyhulu' && !signalSnap.osc.endpoints.some(e => e.id === oscEndpointId) && (
             <option value={oscEndpointId}>{oscEndpointId}</option>
            )}
            {signalSnap.available && <option value="__new__">{zh ? '＋ 新建 UDP 端口…' : '+ New UDP port…'}</option>}
           </select>
          </div>
         </label>

         <label>
          <span>{zh ? 'OSC 地址' : 'Address'}</span>
          <input
           aria-label="OSC address"
           value={oscInput.address}
           placeholder="/cyhulu/flute"
           onChange={e => updateInput({...oscInput, address: e.target.value})}
          />
         </label>

         {showNewEndpoint && (
          <div className="track-input-inline-form full">
           <input
            aria-label="Endpoint name"
            placeholder={zh ? '名称 (如 TouchOSC)' : 'Name'}
            value={epName}
            onChange={e => setEpName(e.target.value)}
           />
           <input
            aria-label="UDP port"
            type="number"
            min={1024}
            max={65535}
            style={{width: '66px', flex: 'none'}}
            value={epPort}
            onChange={e => setEpPort(e.target.value)}
           />
           <button type="button" disabled={epBusy} onClick={() => void addCustomEndpoint()}>{zh ? '添加' : 'Add'}</button>
           <button type="button" onClick={() => setShowNewEndpoint(false)}>×</button>
          </div>
         )}

         <label>
          <span>{zh ? '移调 (半音)' : 'Transpose'}</span>
          <div className="track-input-slider-row">
           <input
            aria-label="OSC transpose"
            type="number"
            min={-48}
            max={48}
            value={oscInput.transpose ?? 0}
            onChange={e => updateInput({...oscInput, transpose: Math.max(-48, Math.min(48, Math.round(Number(e.target.value) || 0)))})}
           />
           <button type="button" className="mini-reset" title="B key (-3)" onClick={() => updateInput({...oscInput, transpose: -3})}>B(−3)</button>
           <button type="button" className="mini-reset" title="D key (0)" onClick={() => updateInput({...oscInput, transpose: 0})}>D(0)</button>
          </div>
         </label>

         <label className="track-input-check">
          <span>{zh ? '连音切音' : 'Legato'}</span>
          <input
           aria-label="Legato pitch switch"
           type="checkbox"
           checked={oscInput.legato !== false}
           onChange={e => updateInput({...oscInput, legato: e.target.checked})}
          />
         </label>

         <label className="full">
          <span>{zh ? '气息 / 表达映射' : 'Breath / Expression'}</span>
          <select
           aria-label="OSC expression mode"
           value={oscInput.expressionMode ?? 'auto'}
           onChange={e => updateInput({...oscInput, expressionMode: e.target.value as OscExpressionMode})}
          >
           <option value="auto">{zh ? '自动（匹配 Breath 参数，否则 CC2）' : 'Auto (Breath param or CC2)'}</option>
           <option value="param">{zh ? '指定本轨 Faust 参数…' : 'Track Faust parameter…'}</option>
           <option value="cc">{zh ? 'MIDI CC 控制器' : 'MIDI CC'}</option>
           <option value="velocity">{zh ? '映射到音符力度' : 'Note Velocity'}</option>
           <option value="none">{zh ? '关闭表达映射' : 'Off'}</option>
          </select>
         </label>

         {oscInput.expressionMode === 'param' && (
          <label className="full">
           <span>{zh ? '目标参数' : 'Target parameter'}</span>
           <select
            aria-label="OSC expression parameter"
            value={selectedParamKey}
            onChange={e => {
             const opt = paramOptions.find(o => o.key === e.target.value);
             updateInput({
              ...oscInput,
              expressionDevice: opt?.device,
              expressionAddress: opt?.address,
             });
            }}
           >
            <option value="">{zh ? '选择乐器或效果器参数…' : 'Choose instrument or FX parameter…'}</option>
            {paramOptions.map(opt => (
             <option key={opt.key} value={opt.key}>{opt.label}</option>
            ))}
           </select>
          </label>
         )}

         {oscInput.expressionMode === 'cc' && (
          <label className="full">
           <span>CC #</span>
           <input
            aria-label="OSC expression CC"
            type="number"
            min={0}
            max={127}
            value={oscInput.expressionCc ?? 2}
            onChange={e => updateInput({...oscInput, expressionCc: Math.max(0, Math.min(127, Math.round(Number(e.target.value) || 0)))})}
           />
          </label>
         )}
        </div>

        <details className="track-input-advanced">
         <summary>{zh ? '高级字段映射（适配任意 OSC 乐器）' : 'Advanced OSC arg mapping'}</summary>
         <div className="track-input-grid">
          <label>
           <span>Pitch arg #</span>
           <input type="number" min={0} max={31} value={oscInput.pitchArg} onChange={e => updateInput({...oscInput, pitchArg: Math.max(0, Math.min(31, Math.round(Number(e.target.value) || 0)))})} />
          </label>
          <label>
           <span>Gate arg # (−1=auto)</span>
           <input type="number" min={-1} max={31} value={oscInput.gateArg} onChange={e => updateInput({...oscInput, gateArg: Math.max(-1, Math.min(31, Math.round(Number(e.target.value) || 0)))})} />
          </label>
          <label>
           <span>Breath arg # (−1=off)</span>
           <input type="number" min={-1} max={31} value={oscInput.breathArg ?? -1} onChange={e => updateInput({...oscInput, breathArg: Math.max(-1, Math.min(31, Math.round(Number(e.target.value) || 0)))})} />
          </label>
          <label>
           <span>{zh ? '默认力度' : 'Velocity'}</span>
           <input type="number" min={1} max={127} value={oscInput.velocity ?? 100} onChange={e => updateInput({...oscInput, velocity: Math.max(1, Math.min(127, Math.round(Number(e.target.value) || 100)))})} />
          </label>
          <label>
           <span>Gate 阈值</span>
           <input type="number" step={0.05} value={oscInput.gateThreshold ?? 0.5} onChange={e => updateInput({...oscInput, gateThreshold: Number(e.target.value) || 0})} />
          </label>
          <label>
           <span>{zh ? '7孔起始 arg' : '7-hole arg'}</span>
           <input type="number" min={-1} max={31} value={oscInput.stageTouchesStartArg ?? -1} onChange={e => updateInput({...oscInput, stageTouchesStartArg: Math.max(-1, Math.min(31, Math.round(Number(e.target.value) || -1)))})} />
          </label>
         </div>
        </details>
       </>
      )}
     </div>
    )}
   </div>
  </section>
 );
}
