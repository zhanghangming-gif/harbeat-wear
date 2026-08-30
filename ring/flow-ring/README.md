# Flow Ring V0.1

Flow Ring 使用 Seeed Studio XIAO nRF54L15 Sense 验证舞蹈手势音效触发。

## 当前阶段

- 主控：nRF54L15；
- IMU：板载 LSM6DS3TR-C；
- 固件：nRF Connect SDK 3.4.0 / Zephyr；
- 构建目标：`xiao_nrf54l15/nrf54l15/cpuapp`；
- 触摸：当前用 USER 按键模拟，预留外置电容触摸；
- 反馈：当前用 LED 模拟，预留 DRV2605L 和 LRA；
- 主开发系统：Windows 11 x64。

完整功能、协议、引脚、测试和开发流程见 [V0.1 设计文档](docs/2026-08-28-flow-ring-xiao-nrf54l15-v0.1-design.md)。

## 已实现

- Zephyr 固件骨架、IMU 采样、四动作启发式识别和 LED 反馈；
- USB 手势事件、带 `boot_id` 的事件去重字段和结构化业务 ACK；
- CBOR BLE 协议、配置与状态消息；
- ztest 板级测试，以及可由仓库 CI 直接执行的 USB ACK host test；
- 固件启发式配置与离线候选配置保存在 [`profiles/`](profiles/)。

主机门禁：

```bash
ring/flow-ring/tests/host/run.sh
```

板级构建目标、烧录方式和验证记录见设计文档与 `docs/hardware-bringup.md`。
