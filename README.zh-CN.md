<h1 align="center">ShallowGroove</h1>

<p align="center"><strong>低保真具身智能 · 数字音频工作站</strong><br>
<sub>Lo-Fi Embodied AI Digital Audio Workstation</sub></p>

<p align="center"><em>一切皆插件……数字音频工作站也不例外。</em><br>
将可实时编辑的 Faust DSP、模块化硬件 HexBlocks 与原生插件式大语言模型融为一体的数字音频工作站。<br>
灵感来自 <a href="https://github.com/deepseek-ai/deepseek-harness">DeepSeek Harness</a> 的「一切皆插件」架构。〔<a href="https://arxiv.org/abs/2608.25512">论文</a>〕</p>

<p align="center"><a href="README.md">English</a> · <a href="https://github.com/zmk5566/shallowgroove/releases">下载 macOS 或 Windows 版</a> · <a href="headless/README.md">无界面模式与 MCP</a></p>

![《Korobeiniki》的编曲界面，时间线下方依次是调音台、设备链和钢琴卷帘](media/arrangement.png)

### 为什么叫「低保真具身智能 数字音频工作站」？

- **低保真（Lo-Fi），拒绝黑盒**：不做只吐一段不可修改音频的端到端黑盒生成。这里的每一台合成器和效果器都是透明、可拆解、可现场改写的 **Faust DSP** 源码，配合实时波形、频谱与声谱图观测——你可以随时拧开任意设备，改一行滤波或延迟代码，立刻在混音里听见它的颗粒感与物理变化。
- **具身智能（Embodied AI）**：内置 **HexBlocks Connect** 与原生 DeepSeek Harness 硬件插件，让人与 AI 共享同一条物理感知—演奏—反馈闭环。AI 不仅能读写乐谱与音色，还能读取六边形硬件的旋钮、触控、IMU 传感器、麦克风与 OSC 信号，将物理世界映射到音色与混音参数，甚至驱动硬件执行器与 Hub 自动化规则。
- **插件化数字音频工作站**：提供编曲（Arrangement）、现场触发（Session）与演奏路由（Performance）三视图；底层搭载原生 C++/JUCE + Faust 引擎（支持 LLVM 与 Wasmtime Cranelift JIT 编译，并附带 **ShallowGroove Rack / FX** VST3 插件）与浏览器 WebAssembly 引擎，同时开放本地 **MCP** 与无界面 CLI，可由 Codex 或 DeepSeek Harness 直接驱动。[无界面模式与接入示例](headless/README.md)

### 编曲与现场演奏

跟着节拍器和预备拍录 MIDI、导入音轨音频，或直接在钢琴卷帘里画音符、调力度。在现场视图里，可以触发单个 clip，也可以整行触发场景。编曲里重复出现的乐句可以引用同一个 clip，改一次即可同步；需要不同变体时再一键分叉。在演奏视图里，可以把 MIDI、OSC、实时音频包络与 HexBlocks 传感器自由连成调制图。

<img src="media/session.png" width="560" alt="现场视图中的贝斯、主音、琶音与踩镲 clip">

### 用 Faust 与 AI 塑造声音

[Faust](https://faust.grame.fr/) 是一门用于音频信号处理的函数式编程语言。ShallowGroove 支持在原生引擎（LLVM / Wasmtime JIT / 解释器）和浏览器（WebAssembly）中实时编译运行 Faust 乐器与效果器。打开设备的 DSP 面板即可编辑源码、在当前混音里试听，并用波形、频谱或声谱图观察声学变化。

<img src="media/inspect.png" width="316" alt="电子琴伴奏的波形、频谱和声谱图">

填入自己的 DeepSeek API Key 后，内置助手可以查看工程上下文、编辑 MIDI 音符、编排 clip、查询本地 `stdfaust.lib` 文档并在无头声学沙盒里先编译验证再写入 Faust patch，还能协同编排 HexBlocks 硬件。

<img src="media/assistant.png" width="317" alt="助手中围绕所选音色的提问与附件输入框">

### 用 HexBlocks 连接物理世界

[HexBlocks](https://github.com/zmk5566/Hexblocks) 是一套可以磁吸拼接的六边形硬件模块。把旋钮、按钮、触控、IMU 或执行器接到 Hub，就能在 ShallowGroove 里用手感与物理世界直接控制声音。

<img src="media/hexblocks-hardware.jpg" width="500" alt="拼接在一起的三个 HexBlocks 实物模块，可见按钮与旋钮">

在内置的 **HexBlocks Connect** 里查看实时连接拓扑，把任意硬件或自描述通道映射到合成器、效果器或调音台参数；演奏时可以录下旋钮与传感器动作生成自动化包络，随后在轨道上精修。下图是用两个模拟旋钮试用映射时的拓扑。

<img src="media/hexblocks-knob-topology.png" width="400" alt="模拟 Hub 的 F1 和 F2 分别连接 Demo Knob 和 Inverse Knob">

### 本地开发与版本发布

本仓库已自包含全部运行时依赖（包括 `hexconnect/` 与 `server/hexblocks-plugins/` 下的 `@hexblocks/dsh-*` 插件），无需外部兄弟仓库即可独立构建与打包：

```sh
npm ci
npm run check:release   # 检查版本同步、依赖自包含与内置运行时完整性
npm test
npm run build
npm run dev             # 浏览器版工作站
npm run dev:desktop     # Electron 桌面端（带原生音频预览）
```

发布新版本（自动构建 macOS arm64 与 Windows x64 安装包 + 便携 ZIP）：

```sh
npm run release:bump -- 0.6.0-pre.5
npm run check:release && npm test && npm run build
git add package.json package-lock.json native/CMakeLists.txt
git commit -m "chore(release): v0.6.0-pre.5"
git tag v0.6.0-pre.5
git push origin HEAD v0.6.0-pre.5
```

推送 `v*` 标签会自动触发 [`.github/workflows/public-preview.yml`](.github/workflows/public-preview.yml)：先在 20 秒内执行版本与依赖预检，再并行构建并测试 Windows/macOS 原生音频引擎与安装包，最后幂等发布到 GitHub Release。

### 致谢

《Daisy Bell》示例向 Max Mathews 致敬。1961 年贝尔实验室录制这首歌时，由他编程实现伴奏。《Korobeiniki》示例参考了 Spino2006 在 2018 年制作的 SID 编曲。[贝尔实验室录音](https://blogs.loc.gov/now-see-hear/2014/05/singing-circuits/)

感谢 GRAME 的 Faust 团队及其 WebAssembly 工具的贡献者。[Faust WebAssembly 工具](https://github.com/grame-cncm/faustwasm) · [署名与许可](NOTICE.md)

由 [Zhengyang Kenny Ma](https://zmk5566.github.io/)（[@zmk5566](https://github.com/zmk5566)）创建。
