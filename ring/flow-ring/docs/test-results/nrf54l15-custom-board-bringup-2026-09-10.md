# nRF54L15 主控板异机测试阶段报告

日期：2026-09-10  
执行状态：安全固件已完成低速 SWD 烧录和约 153 秒实机运行测试；MCU 与 IMU 通过，AE1 触摸按用户要求暂不测试。

## 安全边界

- 仅对当前应用映像执行扇区级烧录，共处理 9 个扇区；未执行 recover、chip erase、unlock、UICR/FICR 写入。
- 未驱动 BLE、射频、ADC、充电或背面电路。
- 全程使用 50 kHz SWD；没有出现 `No ACK`、保护或校验/运行错误。
- 本机软件无法读取实验电源表头，因此实际 TP9 电压、限流值、运行电流和器件温升仍需人工记录。

## 源码审查结果

- 构建目标：`nrf54l15dk/nrf54l15/cpuapp`。
- GPIO I2C：SDA=P2.00、SCL=P2.01、100 kHz。
- IMU INT1=P0.02，触摸输入=P0.03。
- LSM6DS3TR-C 首选地址为 `0x6A`，并检查 `WHO_AM_I=0x6A`；若仅在 `0x6B` 应答会记录地址异常。
- 晶振内部负载：HFXO 15 pF，LFXO 17 pF。
- RTT、GPIO、GPIO-I2C、HWINFO 已启用。
- BLE 与 ADC 已显式禁用；最终 `.config` 中为 `# CONFIG_BT is not set`、`# CONFIG_ADC is not set`。
- 程序覆盖 CPU/RAM、Device ID、内核计时、GPIO 初始化、IMU 应答/身份/配置/采样、触摸电平和持续状态输出。
- 全局 `flowring_status` 可供调试器在 RAM 中查看 PASS/FAIL 位、错误码、IMU 数据、触摸状态和循环次数。

## 工具环境

- nRF Connect SDK：v3.4.0
- Zephyr：4.4.0 / ncs-v3.4.0
- west：1.5.0
- CMake：4.2.1
- Ninja：1.13.2
- Zephyr SDK：1.0.1
- 编译器：GNU Arm 14.3.0
- pyOCD：NCS Python 环境内置 0.42.0（通过 `python -m pyocd` 调用），目标库包含 `nrf54l`。
- 探针：`Horco CMSIS-DAP v2`，序列号 `2c657032`，Windows 设备状态为 OK。

## 首次编译结果

结果：成功（退出码 0）。

- FLASH：33,344 B / 1,524 KB（2.14%）
- RAM：9,392 B / 256 KB（3.58%）
- 唯一配置警告：`NRF_PLATFORM_LUMOS` 已弃用；来自当前 NCS/平台配置，不影响本次链接成功。

构建产物位于：

`D:\work\flowring_safe_build_20260910\flowring_safe_bringup\zephyr`

- `zephyr.elf`：1,200,376 B  
  SHA-256：`B147012BD4F4D8A9CD59CFB2CC0300FE7601AB66338FA6E4203540DF56DD4342`
- `zephyr.hex`：93,839 B  
  SHA-256：`457E1B093E8ED995BD39808DFB048264805466466ACD3334ED54969630D68A67`
- `zephyr.bin`：33,344 B

说明：直接在中文目录内生成构建缓存时，NCS 的 Kconfig 路径列表出现乱码。源码经临时目录联接从纯英文路径访问，并把全新构建目录放到联接外后，完整编译成功；没有修改源码。辅助联接 `D:\work\flowring_safe_task` 当前仍指向 `D:\work\测试`，不包含额外数据。

## 只读 SWD 结果

结果：PASS。

```text
Setting SWD clock to 50 kHz
Target type:  nrf54l
Vendor:       Nordic Semiconductor
Part number:  NRF54L15
DAP IDCODE:   0x6ba02477
Number  Name  Type
*0      None  Cortex-M33
3 APs: #0 AHB-AP, #1 AHB-AP, #2 AP
Target is unlocked
Core 0 (None): Running [Secure]
```

pyOCD 同时报告内部识别名 `nRF54B15 0CAA`，与执行单中的已知情况一致。

## 烧录结果

结果：PASS。

执行的是 50 kHz、显式 `sector` 模式，只写入本次 `zephyr.hex`：

```text
Loading ...\zephyr.hex
Erased 36864 bytes (9 sectors), programmed 36864 bytes (9 pages),
skipped 0 bytes (0 pages) at 33.51 kB/s
```

命令退出码为 0。烧录后固件成功启动并连续执行，证明写入的映像可正常读取和运行。

## RTT 与实机结果

结果：PASS（触摸动作测试除外）。

```text
*** Booting nRF Connect SDK v3.4.0-99553055607b ***
*** Using Zephyr OS v4.4.0-bf801e4e3d19 ***
Flow Ring SAFE bring-up - nRF54L15 QFAA
NO BLE / NO RADIO / NO ADC / NO CHARGER TEST
[PASS] CPU execution and scratch RAM
[PASS] nRF54L15 device ID: bf0d965c9f92d09c
[PASS] kernel timer
[PASS] IMU_INT1 and TOUCH_INT GPIO setup
[PASS] GPIO I2C controller
       IMU address=0x6a WHO_AM_I=0x6a
[PASS] LSM6DS3TR-C WHO_AM_I=0x6A
[PASS] LSM6DS3TR-C configuration
IMU A[ 1894 16244 -1119] G[ 237 -473 41] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=0
IMU A[ 1885 16271 -1043] G[ 228 -485 41] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=8
IMU A[ 1217 16857 -5978] G[-1446 2319 -1650] INT1=1 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=48
IMU A[ 7453 15776  4100] G[  640 -2120 2073] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=49
IMU A[-2838  3737 17619] G[ -169  -157 -597] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=59
IMU A[  494 16456  1156] G[  228  -487   44] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=84
IMU A[  581 16458  1171] G[  208  -487   27] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=107
IMU A[ 7481 21123 -1056] G[-2167 -6038 22074] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=120
IMU A[ 1066 16386   399] G[  353  -500   115] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=140
IMU A[ 8559 13487  4721] G[ 1284 -1067  -458] INT1=0 TOUCH=0 pass=0x000001ff fail=0x00000000 loop=152
```

判定：

- `pass_bits=0x1FF`，所有固件自检位均置位；`fail_bits=0` 全程不变。
- Device ID：`bf0d965c9f92d09c`。
- IMU 地址 `0x6A`、`WHO_AM_I=0x6A`，配置与连续读取通过。
- 转动/晃动时加速度和陀螺仪数据显著变化；静置时有一轴约为 1 g。
- INT1 多次观察到 0/1 切换。
- RTT 中 `loop` 从 0 连续增加到 152，超过两分钟，未观察到复位、死机或错误位。
- 停止 RTT 后再次只读连接，内核处于 `Sleeping [Secure]`，符合 Zephyr 空闲睡眠状态。
- P0.03 已成功配置并持续读到稳定的 `TOUCH=0`；AE1 实际触摸/松开 10 次测试按用户要求暂不执行，不能据此判定触摸灵敏度。

## 当前结论与未完成项

- MCU、RRAM 程序执行、CPU、RAM、Device ID、内核计时、SWD、RTT：PASS。
- LSM6DS3TR-C 地址、身份、配置、连续采样、运动响应：PASS。
- IMU INT1：PASS。
- AT42QT1010/P0.03 GPIO 配置与读取：PASS；AE1 实际触摸功能：未测试。
- 实验电源实际电压、限流、静态/运行电流和器件温升：软件侧无法测量，待人工补录。
- 冷启动 10 次、HFXO/LFXO 专项启动测试、补 L2/L3 后的 BLE，以及背面电源/充电链路：属于后续门禁，尚未执行。
- 源码修改：无。

