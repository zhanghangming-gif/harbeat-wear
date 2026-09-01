# Flow Ring NFC Identity Protocol v1

## 1. 目标

当戒指靠近 NFC-102 读卡器时，RK3588 获得 NFC 标签 UID，把它解析为稳定的业务戒指编号，并合并已有 BLE 戒指网关的实时状态。

v1 不要求向 NFC 标签写入数据。标签 UID 是硬件键，业务 ID 存在 RK 注册表中。

## 2. 身份模型

- `tag_uid`：NFC 芯片原厂 UID，统一表示为 8–20 位大写十六进制，不含分隔符。
- `ring_id`：产品业务 ID，格式为 `RING-[A-Z0-9]{4,16}`。首枚戒指定义为 `RING-0001`。
- `ble_identity_address`：同一实体戒指的 BLE Identity Address，可选，用于把 NFC 身份与已有 BLE 戒指关联。

`tag_uid` 不是密码，也不应单独用于支付、门禁或高安全等级认证。

## 3. 读卡器输入

串口参数为 115200 8N1。每次读卡记录以换行或串口空闲结束。v1 接受：

- 十六进制：`04A1B2C3D4E5F6`、`04:A1:B2:C3:D4:E5:F6`；
- 带标签文本：`UID=04A1B2C3D4E5F6`、`CARD ID: 1234567890`；
- 纯十进制卡号：按大端整数转换成 UID 字节；
- 4、7 或 10 字节二进制 UID。

不符合 4–10 字节 UID 约束的记录被拒绝并写日志，不创建身份。

## 4. RK 注册表

`/var/lib/flow-ring-nfc/rings.json`：

```json
{
  "schema_version": 1,
  "rings": [
    {
      "ring_id": "RING-0001",
      "tag_uid": "04A1B2C3D4E5F6",
      "display_name": "Flow Ring 01",
      "ble_identity_address": "F0:10:00:94:15:9E",
      "enabled": true
    }
  ]
}
```

注册必须先通过本机控制接口进入 5–300 秒的 enrollment 窗口，窗口中的第一枚合法标签与指定 `ring_id` 绑定。一个 UID 只能绑定一个业务 ID，一个业务 ID 也只能绑定一个 UID。

同一时间只允许一个 enrollment 窗口。CLI 默认等待绑定成功或超时；`ok: true, enrolled: true` 才表示 UID 已持久化，单纯开启窗口不算完成。

## 5. 刷戒指事件

每次有效且未被 2 秒去重窗口抑制的刷卡产生一行 JSONL：

```json
{
  "v": 1,
  "kind": "ring_present",
  "event_id": "18c45c53d47de2ce",
  "observed_at": "2026-09-01T02:30:00+00:00",
  "tag_uid": "04A1B2C3D4E5F6",
  "known": true,
  "ring_id": "RING-0001",
  "reader": {"encoding": "ascii_hex", "raw_hex": "..."},
  "ring": {
    "registered": {"ring_id": "RING-0001", "tag_uid": "04A1B2C3D4E5F6"},
    "live": {"connected": true, "battery_pct": 72}
  },
  "enrollment": null
}
```

`registered` 来自 NFC 注册表；`live` 通过现有 Ring Gateway 本地 Unix Socket 拉取。BLE 不在线时仍返回注册信息，`live.available=false`。

## 6. 本机控制协议

Socket：`/run/flow-ring-nfc/gateway.sock`。帧格式与现有 Ring Gateway 一致：4 字节大端 JSON 长度 + UTF-8 JSON。

请求：

```json
{"cmd":"status"}
{"cmd":"list_rings"}
{"cmd":"get_ring","ring_id":"RING-0001"}
{"cmd":"arm_enrollment","ring_id":"RING-0001","display_name":"Flow Ring 01","ble_identity_address":"F0:10:00:94:15:9E","timeout_seconds":60}
{"cmd":"cancel_enrollment"}
```

所有响应都包含 `ok`。失败响应包含稳定的 `error` 字段。

## 7. 版本规则

v1 字段含义冻结。将来把签名数据写入 NFC 标签、改变 UID 解释方式或引入网络 API 时使用 v2，不静默改变 v1。
