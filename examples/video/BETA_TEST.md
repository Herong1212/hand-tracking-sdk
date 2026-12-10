# Video Streaming Beta Test

Pre-release test for the Quest-to-PC video streaming pipeline.

本文件是一份 Quest 与 PC 视频串流功能的发布前测试指南，目的是让测试者完成安装、运行示例，并反馈连接或画面问题。

它描述的使用效果是：Quest 向 PC 发送手部和头部追踪数据，PC 运行测试画面或机器人仿真，再将视频传回 Quest，在头显里观看。


![beta instruction](https://github.com/user-attachments/assets/f12a3644-eda6-493e-acb8-ddf2dc014c9f)


## What you need

- Meta Quest 3 or 3S
- PC on the same network (Wi-Fi or USB)
- Python 3.10+, `adb`（用于安装 Quest 应用）

## Setup

### 1. Quest app

Download the `.apk` from the `feat/videostream` branch and sideload:

```bash
adb install hand-tracking-streamer.apk
```

APK: [https://github.com/wengmister/hand-tracking-streamer/tree/feat/videostream/hand_tracking_streamer.apk](https://github.com/wengmister/hand-tracking-streamer/blob/feat/videostream/hand_tracking_streamer.apk)

### 2. SDK

```bash
git clone -b feat/videostream https://github.com/wengmister/hand-tracking-sdk.git
cd hand-tracking-sdk
pip install -e ".[video,sim]"
```

> Make sure both the Quest app and SDK are from `feat/videostream`.  
> 注意：Quest 应用与 SDK 都要使用 feat/videostream 分支的版本，以保证两端匹配。

### 3. Quest app settings


1. Open Hand Tracking Streamer on your Quest. 即：打开 Hand Tracking Streamer。
2. Enter your PC's IP and a port (e.g. `5555`). 即：填写 PC 的 IP 地址和端口，例如 5555。
3. Toggle on **Head Pose** and **Video Feed**. 即：开启 Head Pose（头部姿态）和 Video Feed（视频画面）。
4. Select **TCP Wireless** (or Wired). 即：选择 TCP Wireless，或有线模式。
5. Don't start yet — launch the host script first. 即：先不要点击 HTS 里的 Start 按钮，先在 PC 上启动 host 脚本，也就是负责运行画面、接收追踪数据和提供视频的程序。

### 4. Run a host script

```bash
# Test pattern (no MuJoCo needed): 显示测试图案，不需要 MuJoCo，适合先验证视频是否能正常显示
uv run examples/video/test_pattern_video_host.py --verbose

# Inspire Hand retargeting: 将手部追踪动作映射到 Inspire Hand
uv run examples/video/inspire_hand_video_host.py --mocap-tcp-port 5555 --verbose

# ALOHA 2 IK (needs mink): ALOHA 2 逆运动学演示，需要 mink
uv run examples/video/aloha_video_host.py --mocap-tcp-port 5555 --verbose

# Shadow Hand retargeting: 将手部追踪动作映射到 Shadow Hand
uv run examples/video/shadow_hand_video_host.py --mocap-tcp-port 5555 --verbose
```

### 5. Start streaming

Once the host prints `signaling endpoint (TCP/WebSocket): ws://<HOST_IP>:8765`,
tap **Start** in the Quest app. You should see the video feed in the headset.   即：等服务器终端出现下面这样的提示：signaling endpoint (TCP/WebSocket): ws://<HOST_IP>:8765。再在 Quest 中点击 Start，它表示用于建立串流连接的信令服务已经就绪。正常情况下，头显里应该出现视频画面。

## Troubleshooting

- **App won't connect** — check PC IP/port, make sure firewall allows TCP on 5555 and 8765. 连不上：检查 PC IP、端口和防火墙。
    - 5555：文档示例中的动作追踪数据端口。Quest 中填写的端口必须和 host 的 --mocap-tcp-port 一致。
    - 8765：信令服务端口，用于协商建立视频连接。
- **Black video** — add `--verbose`, check for errors; try `--preset 480p`. 画面黑屏：使用 --verbose 查看详细日志，也可以尝试 --preset 480p。
- **Hands don't move** — `--mocap-tcp-port` must match the port in the Quest app. 手不动：检查 Quest 端口与 --mocap-tcp-port 是否一致。
- **Laggy** — try USB tethering for wired TCP or `--preset 480p`. 延迟明显：尝试 USB 网络共享，或切换到 480p。

## Feedback

Let me know if this works for you or if you hit any snags! File issues at
https://github.com/wengmister/hand-tracking-sdk/issues or just message me directly.
Console output with `--verbose` is super helpful for debugging.
