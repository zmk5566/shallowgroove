# Cross-Ecosystem Agent Orchestration with HexBlocks

Because HexBlocks exposes both a Cordis Host Service (`ctx.hexblocks`) and native DSH tools (`hex_*`), agents can combine physical hardware with every other tool in the workspace.

## Division of Responsibilities (Realtime vs Semantic Loops)
- **Sub-10 ms / Offline / Audio-rate loops**: Deploy ECA v4 rules to the Hub (`hex_deploy_eca`) or bind continuous mappings in ShallowGroove (`set_hardware_mapping`) / OSC (`hex_configure_osc`). Never poll `hex_read_sensors` in a tight LLM loop to emulate continuous DSP modulation.
- **Semantic / Authoring / Cross-app workflows**: Use DSH Agent tools to inspect hardware, validate & deploy rules, trigger physical notifications, write firmware or `/api/ingress` adapters, and coordinate across apps.

## Common Multi-Plugin Recipes
1. **ShallowGroove + HexBlocks (Music + Physical I/O)**:
   - Use `hex_inspect_topology` to discover attached controllers (e.g. HEX25, Knob, IMU) and output blocks (LED, Vibration, Motor).
   - Use ShallowGroove's `set_hardware_mapping` to bind sensor channels to Faust/mixer parameters.
   - Use `hex_trigger_actuator` or `hex_deploy_eca` to give the performer synchronized visual/haptic feedback on the same physical Hub.
2. **Coding / Bash + HexBlocks (Hardware + Software Co-Design)**:
   - Write a Python script pushing external data (webcam brightness, system CPU load, CyHulu OSC, weather API) into `ingressUrl` (`/api/ingress`) with self-describing `$D` channels, then verify it via `hex_inspect_topology` and `hex_read_sensors`.
3. **Simulator-First Verification**:
   - When `hex_sim_control` is available, load a demo preset (`d1`..`d4`), deploy an ECA rule (`hex_deploy_eca`), inject a sensor spike (`spike light light 0.1 1000`), and verify the resulting actuator state with `hex_inspect_topology` before handing off to real hardware.
