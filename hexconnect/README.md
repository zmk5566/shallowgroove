# Hexblocks Connect

精简本地连接程序：BLE → WebSocket **客户端**。独立于 Hexblocks 完整前端，不包含 Blockly、LLM 或 ECA 规则编辑；不会上传、停止或清除 Hub 的规则。

## 运行

```sh
cd HexblocksConnect
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python connect.py
```

打开 http://127.0.0.1:8766 。本机启动 ShallowGroove（5198）后 Connect 会自动连接，无需 token 或配对。使用其他端口时修改 WS 地址即可。扫描并选择 BLE Hub。macOS 第一次使用可能要求给启动 Python 的终端授权蓝牙。

开发期直接复用兄弟仓库 `../Hexblocks/frontend/bridge/transport.py`、`serial_io.py`、`wb_protocol.py` 和 `../Hexblocks/frontend/channel_catalog.json`，没有复制一套蓝牙实现。`serial_io.py` 仅作为共享 transport 模块的内部加载依赖保留，Connect 不枚举或连接 USB 串口，也不依赖 pyserial。若目录不同，通过 `--hexblocks-source /path/to/Hexblocks/frontend/bridge` 指定。此文件夹目前需要该源码依赖，不是单文件可分发程序。

```sh
# 无硬件测试，两只反向变化的模拟旋钮（通道 40）
.venv/bin/python connect.py --sim
# 第二台 Connect / 自定义服务器
.venv/bin/python connect.py --id studio-b --server ws://192.168.1.10:5198/hexblocks/ws
```

每个进程的 `--id` 应稳定且唯一，它与模块 UID、传感器通道共同确定映射源。跨电脑的局域网连接才需要配对 token；从 ShallowGroove 的局域网模式面板获取。token 在界面输入后仅保存在内存；也可通过环境变量 `SHALLOWGROOVE_HEXBLOCKS_TOKEN` 注入。不要把 token 写在 URL、提交到仓库或放进工程文件。Connect 的设置界面只监听本机；关闭浏览器不会中断后台桥接。

## 行为

- Connect 主动连接 ShallowGroove；WS 断线自动重试，恢复后重放当前模块描述和拓扑。
- Hub 断开后清除实时模块状态；用户在 Connect 中重新连接硬件。模块映射由 ShallowGroove 保存。
- 连续传感器值合并后最高 30 Hz 发送；已识别的触控模块按顺序立即转发按下与松开事件，避免短按被合并吞掉。
- 硬件连接时只发送 `$Q,TOPO`、`$Q,STATUS`；ShallowGroove 订阅参数映射对应通道时发送 `$TE UID channel`。当前版本不发送执行器控制或 ECA 指令。
- 连接失败不会伪报成功，错误显示在本地日志中。原始 API key 不涉及该程序。

## 多蓝牙、自描述设备与统一入口/出口

- **多蓝牙并发**：支持同时连接多个 `HEX-*` Hub 以及广播标准 NUS UUID（`6E400001-...`）的免 CAN DIY BLE 设备（默认上限 6 台）；单台设备断开仅清理该设备名下的 UID，不影响其他在线设备。
- **自描述 `$D` 通道**：支持固件或外部设备在 `$D` 中直接声明 `channels: [{id, label, min, max, kind, unit, context}]`（推荐自定义通道段 `128..239`，无需修改 `channel_catalog.json`）。`kind` 为 `button` / `touch` / `event` 的通道自动跳过 30 Hz 合并并即时转发。
- **本机统一入口（`/api/ingress`）**：仅监听本机回环地址（默认 `ws://127.0.0.1:8766/api/ingress`），第三方 PC 脚本（如 `../hexblocks/tools/external_joystick_bridge.py`）连入即可像蓝牙硬件一样注册并实时推送。
- **本机统一出口（`/api/events`）**：仅监听本机回环地址（默认 `ws://127.0.0.1:8766/api/events`），`../hexblocks/frontend/bridge/serial_bridge.py --connect-events ws://127.0.0.1:8766/api/events` 可直接订阅同一组在线设备，避免 HexBlocks 与 ShallowGroove 抢占蓝牙连接。

## 测试

HEX25（`touch_raw36`）额外提供两个本地派生通道：240「外圈位置旋钮」、241「外圈触摸」。按实体外圈从顶部 E1 顺时针到 E12，位置为 `(E编号 - 1) / 11`，共 12 档：E1=0、E12=1，回到 E1 直接跳回 0。松手保持位置，首次触摸前不输出位置；触摸通道按住为 1、松开为 0。多点触摸使用最后新按下的外圈触点，松开后回到仍按住的最近触点。内圈和 MODE 不参与，也不代表压力或无限旋转增量。

两个通道的 descriptor 携带 `derived` 与 `context`，Connect 数据视图、ShallowGroove 映射界面及 AI 的硬件上下文均可读取解析规则。订阅派生通道时，Connect 订阅相应原始电极与 ready 通道，不向固件发送 240/241。这里只解释当前 HEX25 布局，不修改固件。

```sh
.venv/bin/python -m unittest discover -s tests -v
```

完整模拟器 → WS → Firefox 回归在 ShallowGroove 的 `scripts/check-hexblocks-e2e.mjs`，使用隔离的 5202 / 8767 端口。BLE 实机仍需在目标硬件上验收。

## 拓扑与数据视图

保留原前端六边形拓扑和按通道绘图的交互方式，独立实现于 `web/visuals.js`，不加载 Blockly/ECA。Hub 六面、父子连接及未确定位置的模块均可查看；点击模块选择数据视图，支持滚轮／按钮缩放、拖动平移与适应视图。图是连接关系示意，不代表精确物理摆放。

实时曲线按 descriptor 的通道名称和范围显示，后端每通道保留最多 600 个实际采样点，查看最近 20 秒。旋钮按变化上报，静止保持末值。暂停只冻结图表，不影响 WS 转发和音频参数控制；断开硬件清空数据。前端使用 HTTP 状态轮询展示曲线，控制数据仍走独立的 WS 路径。

## 应用布局与主题

固定窗口：左侧模块列表、中央拓扑画布、右侧实时数据，主界面不纵向滚动；模块与通道过多时仅相应面板内部滚动。连接设置和日志通过弹窗打开，底部保留连接状态。直接使用兄弟仓库 `frontend/css/theme.css` 的主题、字体和模块分类颜色，支持明暗切换；不依赖 ShallowGroove 的界面样式。支持本地 Python 服务运行，也提供内置运行环境的 Mac 和 Windows 桌面包，见下方“桌面版”。

## 桌面版

- Mac（Apple Silicon）：解压 `release/HexblocksConnect-macOS-arm64.zip`，双击 `Hexblocks Connect.app`。
- Windows x64：完整解压 `release/HexblocksConnect-Windows-x64.zip`，双击文件夹内的 `Hexblocks Connect.exe`，无需另装 Python。建议解压到较短目录，勿只移动 exe。
- 默认连接 `ws://127.0.0.1:5198/hexblocks/ws`。若 ShallowGroove 显示了备用端口，将其地址复制到 Connect 的“连接设备 → WebSocket 地址”。
- BLE 需要在窗口中选择连接；Mac 首次扫描时允许蓝牙权限。
- 关闭桌面窗口会断开硬件并退出桌面后台。现有终端版服务独立运行，不会被桌面版接管或停止。
- 本机页面优先使用 8766；占用或访问被拒绝（如 Windows 10013）时，桌面版自动请求系统分配空闲端口；仍只监听本机。

构建步骤见 [desktop/README.md](desktop/README.md)。桌面成品包含共享协议、通道表和主题文件，不依赖兄弟源码仓库。


## 界面语言

右上角支持简体中文 / English，切换后立即生效并保存在当前页面来源的本地存储中。首次打开按浏览器语言选择，不支持的语言回退为英文。禁用本地存储时仍可切换，但不会记住选择。

从 ShallowGroove 桌面版打开时继承其当前语言；主界面切换语言也会同步到已打开或隐藏的 Connect 窗口，无需重新连接硬件。Connect 中仍可手动切换，下次从 ShallowGroove 打开时再次以主应用语言为准。浏览器版 ShallowGroove 目前只提供连接地址，不会启动或同步独立的 Connect。

也可通过 `http://127.0.0.1:8766/?locale=en` 或 `?locale=zh-CN` 指定启动语言。启动参数优先于已保存偏好，读取后从 URL 移除，刷新会保留手动选择。设备名称、通道标识和原始诊断详情保持原文。

语言测试：`node --test tests/i18n.test.mjs`。浏览器回归脚本位于兄弟仓库 `ShallowGroove/scripts/check-connect-i18n.mjs`。
