# Flow Ring NFC Gateway

RK3588 上独立运行的戒指 NFC 身份服务。它不会修改现有手环 BLE 网关或戒指 BLE 网关。

首枚戒指的业务 ID 定义为 `RING-0001`。NFC 标签可以保持空白；服务读取标签原厂 UID，并在 RK 上完成 UID、业务 ID 和 BLE 戒指地址的绑定。

协议见 [`docs/protocol-v1.md`](docs/protocol-v1.md)。

## 开发测试

```sh
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q
.venv/bin/ruff check .
```

## RK 注册第一枚戒指

服务部署到 `/opt/flow-ring-nfc` 后，先安装全局控制命令入口：

```sh
sudo ln -s /opt/flow-ring-nfc/venv/bin/flow-ring-nfcctl \
  /usr/local/bin/flow-ring-nfcctl
```

然后执行：

```sh
flow-ring-nfcctl enroll \
  --ring-id RING-0001 \
  --name 'Flow Ring 01' \
  --ble-address F0:10:00:94:15:9E \
  --timeout 60
```

然后在 60 秒内将戒指靠近读卡器。查询：

`enroll` 默认保持等待，直到刷卡成功或超时；成功输出只有在 UID 已经写入 RK 注册表后才会出现。按 Ctrl+C 会取消窗口。需要脚本异步开启窗口时才使用 `--no-wait`。

```sh
flow-ring-nfcctl status
flow-ring-nfcctl list
flow-ring-nfcctl get RING-0001
```
