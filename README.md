# HarBeat Wear

HarBeat Wear 保存 Flow Wrist、Flow Ring、RK3588 Hub Gateway 和 NFC 身份网关的设备侧代码。

## 当前状态

- Wrist：Waveshare ESP32-S3-Touch-AMOLED-2.06，V0.1 Alpha 开发中；
- Hub Gateway：RK3588 / BlueZ，分别承载 Wrist 音乐控制和 Ring 手势音效；
- Ring：XIAO nRF54L15 Sense，V0.1 手势音效戒指设计已批准；
- NFC：NFC-102 USB 读卡器，使用标签 UID 在 RK 上绑定业务 Ring ID。

## 目录

- `wrist/flow-wrist`：ESP-IDF Wrist 固件；
- `hub-gateway/flow-wrist`：Wrist BLE、状态同步与音乐方向控制网关；
- `hub-gateway/flow-ring`：Ring BLE 手势、音效触发与 ACK 网关；
- `ring-nfc-gateway`：Ring NFC UID 注册、识别和本机查询服务；
- `contracts`：BLE 和 Engine IPC 的唯一协议来源；
- `docs/superpowers`：批准的设计和执行计划；
- `ring/flow-ring`：nRF Connect SDK / Zephyr Ring 固件与开发文档。

先阅读 `docs/superpowers/specs/2026-08-27-flow-wrist-field-ready-v0.1-design.md`。

## 提交边界

- Wrist 开发分支使用 `codex/wrist-<任务>`，只修改 `wrist/**`。
- Ring 开发分支使用 `codex/ring-<任务>`，只修改 `ring/**`。
- 两类 PR 都会先检查目录边界和组件测试；全部通过后自动 squash merge。
- 协议、CI 和根文档使用 `codex/shared-<任务>`，由人工审阅后合并。

详细规则见 [`docs/REPOSITORY-WORKFLOW.md`](docs/REPOSITORY-WORKFLOW.md)。

## 开发环境

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

Wrist host tests 与 ESP-IDF build 分开运行，避免 ESP-IDF 的交叉编译工具覆盖 macOS host compiler。
