# Gesture name audio

These development WAV files speak the recognized gesture name in Chinese:

- `gesture_punch_forward.wav`: 前冲拳
- `gesture_flick_up.wav`: 向上弹
- `gesture_swipe_side.wav`: 侧滑
- `gesture_wrist_roll.wav`: 转腕

They were generated locally with the installed Microsoft Huihui Chinese voice.
They are classifier-debug assets, not final production audio.

Copy the four WAV files and `install.py` to the RK, then run:

```sh
python3 install.py
sudo systemctl restart cypher-audio-engine.service
sudo systemctl restart flow-ring-usb-gateway.service
```

The installer keeps one `.before-gesture-names` backup of the RK Audio Engine
source and Gateway configuration, adds the four named effects idempotently,
and maps both banks to spoken gesture names.
