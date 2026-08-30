# Flow Ring 项目交付文档

更新时间：2026-08-30

项目目录：`D:\work\harbeat`

正式仓库：`https://github.com/jihaobi123/harbeat-wear.git`

## 1. 当前结论

Flow Ring 的固件骨架、IMU 采集、四动作本地分类、RK USB 临时通信、音频引擎
调用、业务 ACK 和 LED 反馈已经跑通。当前固件使用 profile v4，四动作均在 RK
现场完成过 `分类 -> USB_EVENT -> accepted ACK -> 成功 LED`。

正式产品通信仍应使用 BLE。项目所需的 RK 蓝牙适配器尚未到货，因此 BLE
发现、连接、GATT indication、ACK 和重连不能验收，也不能写成通过。

## 2. 硬件和运行环境

- 戒指：Seeed Studio XIAO nRF54L15 Sense，CMSIS-DAP `33F15593`
- IMU：LSM6DS3TR-C/LSM6DSL 兼容驱动，约 208 Hz
- 固件：0.1.0，手势 profile v4
- Windows：Windows 11 x64，NCS 3.4.0 LTS
- RK：鲁班猫 RK3588，USB 戒指设备通常为 `/dev/ttyACM0`
- Windows 只做构建、烧录、串口观察和离线分析；USB 音频闭环只在 RK 运行

## 3. Gate 总览

| Gate | 状态 | 当前结论 | 详细报告 |
| --- | --- | --- | --- |
| Gate 0 | PARTIAL | 环境可构建、烧录；原始 `hello_world` 证据未保留 | `docs/test-results/ring-gate-0-windows.md` |
| Gate 1 | PASS | 固件骨架及 15/15 实板测试通过 | `docs/test-results/ring-gate-1-firmware.md` |
| Gate 2 | PARTIAL | 93.4% 总准确率，四动作 recall 达标；unknown 89.6% 未达 98% | `docs/test-results/ring-gate-2-gestures.md` |
| Gate 3 | PARTIAL | RK USB 临时闭环可用；BLE 因适配器未到而阻塞 | `docs/test-results/ring-gate-3-rk.md` |
| Gate 4 | PARTIAL | RK bank API/持久化已完成；用户 App 未实现 | `docs/test-results/ring-gate-4-app.md` |
| Gate 5 | PARTIAL | 四动作 USB 现场闭环已通；时延、稳定性和故障测试未完成 | `docs/test-results/ring-gate-5-field.md` |
| Gate 6 | NOT STARTED | 真实触觉、电池和定制硬件尚未进入验收 | `docs/test-results/ring-power-template.md` |

## 4. 固件和分类器

USER 按下后进入采集，松开后本地分类。当前四类为：

- `punch_forward`：向前出拳
- `flick_up`：向上弹
- `swipe_side`：侧滑
- `wrist_roll`：转腕

Profile v4 使用 Q10 directional multi-prototype。198 条独立验证结果：

| 指标 | 结果 | 设计阈值 |
| --- | ---: | ---: |
| 总准确率 | 93.4% | >=92% |
| punch recall | 91.4% | >=88% |
| flick recall | 97.4% | >=88% |
| swipe recall | 95.1% | >=88% |
| roll recall | 94.3% | >=88% |
| unknown 拒绝率 | 89.6% | >=98% |

向上弹在新增自然动作验证子集上从 v3 的 40% 提升到 v4 的 100%。数据仍只
来自 P01，需要增加不同用户、佩戴方向、强度、舞蹈和不完整动作负样本。

## 5. 已修复的关键问题

### IMU 电源和触发停滞

Gate 5 最初遗漏共享 IMU 电源初始化，已把 `gate2_imu_power.c` 纳入构建。
之后重复动作暴露 data-ready 触发停滞，表现为按钮正常而 `samples=0`。修复为：

- LSM6DSL 独立 trigger thread；
- 每次 USER 按下重新挂接 data-ready；
- 500 ms 无采样 watchdog 自动恢复；
- 增加 rearm/recovery 诊断计数。

现场出现过一次真实自动恢复，`stall_recoveries=1`、`rearm_failures=0`，恢复后
采样继续增长。

### USB ACK 时序

USB CDC 的 ACK 比 BLE 慢，旧 500 ms 窗口会先闪三次失败。USB staging 超时
调整为 1500 ms，正式 BLE 仍保持 500 ms。随后四动作均收到 matching ACK 和
一闪成功反馈。网关发送多份相同 ACK 用于串口可靠性，戒指会忽略晚到副本，
音频不会重复播放。

## 6. RK 和音频

RK 运行三项服务：

- `flow-ring-usb-gateway.service`
- `cypher-audio-engine.service`
- `cypher-edge-agent.service`

USB 网关支持串口自动重连、128 事件去重、accepted/rejected 业务 ACK、bank
持久化和本地控制 socket。Edge Agent 提供鉴权的状态和 bank API。

外接扬声器无声的根因是 ES8388 headphone 路由/音量未正确启用。已修正
Headphone、OUT1/OUT2 和 Pulse sink 音量，并通过 `alsactl store 2` 保存。
当前不播放 DJ 音效，而是播放四个中文动作名：前冲拳、向上弹、侧滑、转腕。
四个 WAV 已被 Audio Engine 加载，直接 one-shot 调用成功。最新映射后仍建议
做一次物理动作到语音的最终听感确认。

## 7. 代码目录

```text
firmware/flow-ring       Zephyr/NCS 固件
tools/ring-data          连续采集、回放、训练和验证工具
data/ring-gestures       P01 手势与负样本数据
profiles                 v1–v4 profile
gateway                  RK BLE/USB 网关、服务、测试和中文 WAV
docs/test-results        Gate 报告和原始 JSON 结果
```

仓库上传时必须遵守组件边界：Ring 内容放 `ring/flow-ring/**`，RK 网关放
`hub-gateway/flow-ring/**`，不要与 Wrist 代码混在同一个分支。

## 8. 下一步优先级

1. 继续补采多人、多方向、不完整动作和舞蹈负样本，将 unknown 拒绝率提高到
   98%，并重新保留独立验证集。
2. 在 RK 上做一次物理动作到中文动作名的最终确认。
3. 记录 release-to-speaker P50/P95，完成拔插、音频故障、30 分钟误触和 8
   小时稳定性测试。
4. 蓝牙适配器到货后，先验证通用 BLE 设备和稳定 `hci0`，再做戒指 BLE
   indication/ACK/reconnect，不要用 USB 结果替代 BLE 验收。
5. 实现 Gate 4 的用户 App/UI 和两个真正不同的音色 bank。
6. Gate 6 接入真实 LRA、驱动、电池和定制 PCB，并填写功耗报告。

## 9. 安全说明

- 文档和仓库不保存 SSH 或账号密码。
- RK 地址可能随热点变化，应现场确认。
- `.before-relabel` 是历史标签修正备份，不应再次导入当前数据集。
