# Video Examples

Host-side scripts that receive Quest hand/head tracking data and stream video
back to the headset over WebRTC.

## Setup

```bash
pip install hand-tracking-sdk[video]       # WebRTC + signaling
pip install hand-tracking-sdk[video,sim]   # + MuJoCo sim hosts
```

## Scripts

| Script | Source | Description |
|--------|--------|-------------|
| `test_pattern_video_host.py` | Test pattern | Synthetic colour bars — no hardware needed |
| `webcam_video_host.py` | USB webcam | Streams a local camera feed |
| `inspire_hand_video_host.py` | MuJoCo | Bimanual Inspire Hand with vector retargeting |
| `shadow_hand_video_host.py` | MuJoCo | Bimanual Shadow Hand E3M5 with vector retargeting |
| `aloha_video_host.py` | MuJoCo | ALOHA 2 bimanual arms with IK (requires `mink`) |

## Quick start

```bash
# Simplest — no dependencies beyond the SDK:
uv run examples/video/test_pattern_video_host.py

# MuJoCo hand retargeting (Shadow Hand):
uv run examples/video/shadow_hand_video_host.py --mocap-tcp-port 5555

# Common flags:
#   --tcp-port 8765         WebSocket 信令端口，用于协商建立 WebRTC 连接
#   --mocap-tcp-port 5555   接收 Quest 追踪数据的 TCP 端口
#   --preset 720p           设置视频分辨率，可选 480p、720p、1080p
#   --verbose               输出详细日志
#   --perf                  性能日志开关，用于输出 MuJoCo 视频处理每帧各阶段的耗时，帮助排查卡顿、定位性能瓶颈
```

Point the Quest app's signaling URL at `ws://<HOST_IP>:8765`.

## Internal modules

| File | Purpose |
|------|---------|
| `_common.py` | Shared argument parsing, mocap pump, MuJoCo host runner，即处理命令行参数、持续接收动作捕捉数据，以及运行 MuJoCo 主机程序 |
| `_tracking.py` | Relative head camera and wrist tracking from mocap frames，即从追踪帧中处理相对头部摄像机控制和手腕追踪 |
| `_retarget.py` | Lightweight vector-based finger retargeting for MuJoCo，即使用轻量的向量方法，将手指动作映射到 MuJoCo 机器人手 |

## Assets

MuJoCo XML models live under `assets/`:

- `assets/shadow_hand/` — Shadow Hand E3M5 (left, right teleop, bimanual scene)
- `assets/aloha/` — ALOHA 2 bimanual arm scene
- `assets/inspire/` — Inspire Hand (left, right, bimanual scenes)

Shadow Hand and ALOHA models are borrowed from
[MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie)
and follow their respective [license](https://github.com/google-deepmind/mujoco_menagerie/blob/main/LICENSE).
Inspire Hand assets are provided by Inspire Robots and slightly modified for simulation purposes.