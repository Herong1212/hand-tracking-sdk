<div align="center">
<img width="512" height="362" alt="sdk_logo" src="https://github.com/user-attachments/assets/33cbe2c6-2da9-4868-b5f0-c66e7abc6e3e" />
<h3 align="center">
    Python SDK for consuming telemetry from
    <a href="https://github.com/wengmister/hand-tracking-streamer">Hand Tracking Streamer (HTS)</a>
    Hand Tracking SDK 是一个 Python 包，用来接收 Hand Tracking Streamer（HTS）发送的手部追踪遥测数据

</h3>
</div>
<p align="center">

<a href="https://www.meta.com/experiences/hand-tracking-streamer/26303946202523164/">
<img src="https://img.shields.io/badge/VR_app-Meta_Quest_Store-FF5757?labelColor=grey" alt="Horizon Store Release">
</a>

<a href="https://github.com/wengmister/hand-tracking-streamer">
    <img src="https://img.shields.io/badge/VR_app-GitHub-orange?labelColor=grey" alt="Python SDK">
</a>

<a href="https://github.com/wengmister/hand-tracking-streamer/blob/main/LICENSE">
    <img src="https://img.shields.io/badge/license-Apache%20License%202.0-yellow.svg" alt="Apache 2.0">
</a>

<a href="https://hand-tracking-sdk.readthedocs.io/">
    <img src="https://img.shields.io/badge/API-ReadTheDocs-green.svg" alt="API Documentation">
</a>


</p>

**Hand Tracking SDK** is a Python package for consuming HTS hand-tracking telemetry (UDP/TCP), parsing wrist/landmark data into typed frames, and providing conversion, visualization, and integration-ready APIs.

即：HTS 只负责接收 UDP/TCP 手部追踪数据，将手腕和关节数据解析成带类型的帧，并提供坐标转换、可视化和系统集成 API。
- 其中，“带类型”指的是，原始数据不再只是字符串：Right wrist: 0.1, 0.2, 0.3, ...，解析后会成为 Python 对象：WristPacket(side=HandSide.RIGHT, data=WristPose(x=0.1, y=0.2, z=0.3, ...))

This SDK is hosted on [PyPI](https://pypi.org/project/hand-tracking-sdk/), with API documentation [Here](https://hand-tracking-sdk.readthedocs.io/)

## Installation

```bash
pip install hand-tracking-sdk
```

Optional visualization support with Rerun:

```bash
pip install "hand-tracking-sdk[visualization]"
```

视频和仿真还有另外两组可选依赖：
```
pip install "hand-tracking-sdk[video]"
pip install "hand-tracking-sdk[sim]"
```

## Quickstart

```python
# HTSClient：真正负责接收数据的客户端
# HTSClientConfig：客户端配置
# StreamOutput：决定客户端输出原始数据包还是组装后的帧
from hand_tracking_sdk import HTSClient, HTSClientConfig, StreamOutput

# 创建一个客户端
client = HTSClient(
    HTSClientConfig(
        output=StreamOutput.BOTH,  # packets + assembled frames
    )
)

# 开始接收事件
# iter_events() 是一个同步迭代器。它会：
#   1、打开 UDP/TCP 接收器。
#   2、等待 HTS 发来一行数据。
#   3、解析数据。
#   4、根据配置输出 packet 或 frame。
#   5、一直重复。
# 如果 Quest 没有发送数据，这段程序会一直等待，这不是程序卡死。
for event in client.iter_events():
    print(event)
# 但是，如果是 BOTH 模式下，event 的类型并不固定，调用方最好显式判断： 
for event in client.iter_events():
    if isinstance(event, HandFrame):
        print("手部帧", event)
    elif isinstance(event, HeadFrame):
        print("头部帧", event)
    else:
        print("原始数据包", event)
```

## What HTS Sends

HTS emits UTF-8 CSV lines（HTS 发送的是 UTF-8 编码的 CSV 文本行，而不是图片，也不是复杂的二进制协议。）:
- wrist packet: 7 floats (`x, y, z, qx, qy, qz, qw`) —— 手腕数据，一条手腕数据包含 7 个浮点数，分别表示手腕在三维空间中的位置和方向的四元数，解析后会得到：WristPose(x=0.1, y=0.2, z=0.3, qx=0.0, qy=0.0, qz=0.0, qw=1.0)
- landmarks packet: 63 floats (`21 x [x, y, z]`) —— 手部关键点数据，一只手有 21 个关键点，每个关键点有三维坐标
- head packet: 7 floats (`x, y, z, qx, qy, qz, qw`) —— 可能还会有头部数据，它会被解析成 HeadPosePacket，帧模式下会进一步生成 HeadFrame

The SDK validates packet labels, hand side, and exact value counts.—— 即 SDK 会检查下列内容：
- 数据不能为空，也就是不能是空行
- 标签和数值之间使用 : 分隔，即 Right wrist: 0.1, ...
- 标签必须是 SDK 支持的类型，标准标签包括：Left wrist、Right wrist、Left landmarks、Right landmarks、Head pose
- 侧别必须合法。只支持：Left、Right、Head，需要注意大小写和完整拼写，任意自定义值不会被自动接受
- 每个数据必须能转成浮点数，如 Right wrist: 0.1, hello, 0.3, ... 会失败，因为 hello 不是浮点数！
- wrist/pose 必须正好有 7 个值，landmarks 必须正好有 63 个值，数量少了或多了都会报错，可以防止字段错位之后仍然产生看似正常、实际上错误的数据

## Streaming Client

`HTSClient` provides a high-level sync stream with filtering and error policy controls. 

HTSClient 提供了一个高级的同步流式接口，并支持数据过滤和错误处理策略控制。
- high-level：表示 HTSClient 已经把底层的复杂步骤包装好了，如果不使用 HTSClient，可能需要自行完成创建 socket、绑定或连接 IP、端口等底层操作；
- sync：表示 iter_events() 会在当前线程里等待数据，所以如果 Quest 暂时没有发送数据，程序停在等待状态通常是正常现象，不代表死循环或崩；
- stream：表示数据不是一次全部返回，而是来一条处理一条，即 "持续" 接收；

- **Transport**: 支持 UDP、TCP 服务端、TCP 客户端三种网络传输模式；
- **Output**: 可以输出解析后的原始 packet、组装后的 frame，或者两者都输出；
- **Hand filter**: 可以只接收左手、只接收右手，或者两只手都接收；
- **Error policy**: 可以使用严格模式——遇到格式错误就抛出异常；也可以使用容忍模式——跳过格式错误的数据并继续运行；
- **Observability**: 可以通过 `get_stats()` 查看运行统计，通过 `log_hook` 接收结构化的运行日志事件，即可以简单理解为：程序运行时，能够知道它收到了多少数据、丢了多少数据、发生了什么错误、输出了多少 packet 和 frame；

### Frame Assembly

`HandFrameAssembler` correlates wrist + landmark packets into per-hand `HandFrame`
objects. Head pose packets produce `HeadFrame` events. Stale out-of-order updates
are discarded. 

HandFrameAssembler 会把同一只手的手腕数据包和关键点数据包对应起来，并将它们组装成这只手的 HandFrame 对象。头部位姿数据包不需要与其他数据包配对，它会直接生成 HeadFrame 事件。对于因为乱序而晚到、且已经过期的数据更新，组装器会将其丢弃。

一个 HandFrame 包含以下内容：
- `side`: 表示这是哪只手，左手或右手；
- `wrist`: `WristPose(x, y, z, qx, qy, qz, qw)`，即手腕的位置与旋转；
- `landmarks.points`: 21 MediaPipe-style `(x, y, z)` joints，即 21 个采用类似 MediaPipe 排列方式的三维手部关键点；
- Per-joint access: `frame.get_joint(JointName.INDEX_TIP)`，即可以通过 get_joint() 获取单个关节；
- Per-finger access: `frame.get_finger("index")`，即可以通过 get_finger() 获取整根手指；
- Timing metadata: `recv_ts_ns`, `source_ts_ns`, `sequence_id`，即包含接收时间戳、源时间戳和帧序号等时间信息；
    - `recv_ts_ns`：指 SDK 组装当前帧时采用的单调接收时间戳（单调时钟，单位纳秒），表示「Python 端什么时候收到数据」。手部帧包含两个接收时间 frame.wrist_recv_ts_ns 和 frame.landmarks_recv_ts_ns，整个帧的 recv_ts_ns 取两者中较新的一个，概念上相当于 frame.recv_ts_ns = max(frame.wrist_recv_ts_ns, frame.landmarks_recv_ts_ns)，即 `recv_ts_ns = max(wrist_recv_ts_ns, landmarks_recv_ts_ns)`。
    - `source_ts_ns`：指发送端（HTS/上游）提供的时间戳，表示「数据在上游是什么时候产生的」。它的「取较新」逻辑也确实存在，但取的是两个源时间戳（而非接收时间戳），并且只有在调用者没有显式传入 `source_ts_ns` 参数时才生效。即 `source_ts_ns = max(wrist_source_ts_ns, landmarks_source_ts_ns)`（当两者都有值时）。与 recv_ts_ns 的区别是，source_ts_ns 表示 HTS/上游什么时候产生数据，而 recv_ts_ns 表示 Python 端什么时候接收到数据。如果发送端没有附带源时间戳，那么 frame.source_ts_ns is None。
    - `sequence_id`：表示组装器生成的递增帧号，左手、右手和头部各自独立计数，如 Left HandFrame：0, 1, 2, ...，Right HandFrame：0, 1, 2, ...，HeadFrame：0, 1, 2, ...等，因此可能同时存在左手 sequence_id = 10，右手 sequence_id = 10，并且头部 sequence_id = 10，但它们不是同一个全局帧。

### Coordinate Conversion --- 坐标系转换

为什么需要坐标系转换？？答：HTS 数据来自 Meta Quest 头显，其内部使用 Unity 引擎，而 Unity 采用的是左手坐标系（left-handed）：
- x = right（右）
- y = up（上）
- z = forward（前）
而大多数机器人、物理仿真（如 MuJoCo）、ROS 等下游系统使用的右手坐标系或特定的约定（如 FLU、RFU）。因此 SDK 提供了一整套显式的转换函数，让使用者能把手部遥测数据从 Unity 坐标系转换成目标坐标系。

因而，`convert.py` 的核心思想是：把「坐标变换」统一抽象成 3×3 基变换矩阵（basis transform），位置和旋转都用同一个矩阵去变换。

Explicit Unity left-handed to right-handed converters:

```python
from hand_tracking_sdk.convert import (
    convert_hand_frame_unity_left_to_right,
    unity_left_to_rfu_position,          # right-forward-up
    unity_left_to_rfu_rotation_matrix,
)
```

### Joint & Finger Access

To get telemetry for a specific joint from a frame, use `get_joint(...)`.
Joint names and order follow the HTS streamed contract (wrist is `JointName.WRIST`). 即：要从一帧中获取某个特定关节的遥测数据，请使用 `get_joint(...)`。 关节名称和顺序遵循 HTS 流式传输的约定（手腕对应 `JointName.WRIST`）。


拿到一个 `HandFrame` 后，`landmarks` 字段里是 21 个 `(x, y, z)` 关键点。但如果你想拿"食指尖"或"整根无名指"，直接去数元组下标（`landmarks.points[8]`）既容易错又不直观。`get_joint()` 和 `get_finger()` 就是为此提供的按名字取点的便捷接口。

```python
from hand_tracking_sdk import HTSClient, HTSClientConfig, JointName, StreamOutput

client = HTSClient(HTSClientConfig(output=StreamOutput.FRAMES))

for frame in client.iter_events():
    x, y, z = frame.get_joint(JointName.INDEX_TIP)
    print(
        f"side={frame.side.value} joint={JointName.INDEX_TIP.value} "
        f"xyz=({x:.5f}, {y:.5f}, {z:.5f}) recv_ts_ns={frame.recv_ts_ns}"
    )·

# 以上示例如果数据流只有左右手，这样写没有问题；但 FRAMES 模式也可能输出 HeadFrame。HeadFrame 没有 get_joint() 方法。因此，处理可能包含头部数据的完整程序最好判断类型：
from hand_tracking_sdk import HandFrame, HeadFrame

for frame in client.iter_events():
    if isinstance(frame, HandFrame):
        x, y, z = frame.get_joint(JointName.INDEX_TIP)
        print(frame.side, x, y, z)

    elif isinstance(frame, HeadFrame):
        print("head:", frame.head.x, frame.head.y, frame.head.z)
```

You can also query by finger group:

```python
index_points = frame.get_finger("index")
# returns dict[JointName, tuple[float, float, float]]
# keys include JointName.INDEX_PROXIMAL, JointName.INDEX_TIP, ...
```

## Examples

### Telemetry

| Script | Description |
|--------|-------------|
| `examples/visualize_rerun.py` | Rerun 3D visualization with coordinate frames and jitter metrics，使用 Rerun 3D 做实时三维可视化，包括：手部关键点、关节连线、坐标轴等 |
| `examples/stream_frames.py` | Print assembled frames to console，最基础的完整帧示例，打印组装好的帧到控制台，最先跑这个验证网络和协议是否正常 |
| `examples/log_to_jsonl.py` | JSONL capture for replay and analysis，把数据保存为 JSON Lines，JSONL 通常是一行一个 JSON 对象，适合：长时间记录、后续重放、数据分析等 |
| `examples/jitter_report.py` | Timing jitter report，用于统计接收时间抖动，它关注的不是手在空间里抖不抖，而是数据流的时间间隔是否稳定，例如：理想周期是每 16.7 ms 一帧，而实际周期是 15 ms、18 ms、25 ms、12 ms…… |

代码运行示例：
```bash
uv run python examples/visualize_rerun.py --transport tcp_server --host 0.0.0.0 --port 8000
```

### Video Host (WebRTC)
前面的遥测链路方向是：Quest ── 手和头的追踪数据 ──► Python，Video Host 增加了反方向的视频链路：Python ── WebRTC 视频 ──► Quest，也就是说，电脑端可以把以下内容渲染成视频，再传回头显：测试图、USB 摄像头画面、MuJoCo 中的机器人手、MuJoCo 中的机械臂、仿真环境摄像机视角等

Host-side scripts that stream video back to the Quest headset over WebRTC. （主机端脚本，通过 WebRTC 把视频流回传到 Quest 头显。）
简单说：之前的例子都是"接收数据"，Video Host 增加了一条"反向发视频"的链路，电脑端把画面渲染成视频，用 WebRTC 传回 Quest 头显。

See [`examples/video/README.md`](examples/video/README.md) for details.

| Script | Source | Description |
|--------|--------|-------------|
| `test_pattern_video_host.py` | Test pattern | Colour bars — no hardware needed，即产生彩条测试图，不需要摄像头、Mujoco、机器人模型等，主要用于先验证 WebRTC 视频通路 |
| `webcam_video_host.py` | USB webcam | Streams a local camera feed，即读取电脑上的 USB 摄像头，再把画面传回 Quest |
| `inspire_hand_video_host.py` | MuJoCo | Bimanual Inspire Hand with vector retargeting，即在 MuJoCo 中控制双手 Inspire Hand，并用向量重定向把人的手部动作映射到机器人手 |
| `shadow_hand_video_host.py` | MuJoCo | Bimanual Shadow Hand E3M5 with vector retargeting，即在 MuJoCo 中控制双 Shadow Hand E3M5 |
| `aloha_video_host.py` | MuJoCo | ALOHA 2 bimanual arms with IK，即控制 ALOHA 2 双臂系统，使用逆运动学把追踪位姿映射为机械臂动作 |

```bash
# Test pattern — no extra dependencies:
uv run examples/video/test_pattern_video_host.py

# Shadow Hand bimanual retargeting:
# 其中 --mocap-tcp-port 5555 指定手部动作捕捉数据使用的 TCP 端口。
uv run examples/video/shadow_hand_video_host.py --mocap-tcp-port 5555
```

### Simulation Teleop

The MuJoCo video hosts close a full teleoperation loop: Quest sends hand + head mocap over TCP, Python drives a MuJoCo simulation, and the rendered camera view streams back to the headset over WebRTC. MuJoCo 视频主机形成了一个完整的遥操作闭环：Quest 通过 TCP 发送手部和头部的动作捕捉（mocap）数据，Python 驱动 MuJoCo 仿真，渲染出的摄像机画面再通过 WebRTC 流回传到头显。

一句话概括：Quest 采集手/头动作 → 发给 Python → Python 驱动 MuJoCo 里的机器人手 → 把仿真画面拍下来传回 Quest 让你看到，形成一个"你动 → 机器人跟着动 → 你看到它动 → 继续调整"的完整遥操作（teleoperation）回路。


```
Quest 3/3S ──TCP──► HTSClient ──► MuJoCo pre_step + mj_step + render
                                                     │
Quest 3/3S ◄────────────── WebRTC H.264 ◄────────────┘

图解👇：
Quest 3/3S
    │
    │ TCP：发送手部和头部动作捕捉数据
    ▼
HTSClient
    │
    ▼
MuJoCo pre_step
    │
    │ 将真人动作映射成机器人控制量
    ▼
mj_step
    │
    │ 执行一次物理仿真
    ▼
render
    │
    │ 生成仿真摄像机画面
    ▼
WebRTC H.264
    │
    ▼
Quest 3/3S

它形成了一个完整闭环：
    1、用户在 Quest 前移动手。
    2、Quest 采集手部和头部追踪。
    3、HTS 通过 TCP 发给 Python。
    4、SDK 解析并组装成帧。
    5、重定向或逆运动学计算机器人目标。
    6、MuJoCo 推进仿真。
    7、仿真摄像机渲染画面。
    8、画面经过 H.264/WebRTC 回传到 Quest。
    9、用户看到机器人或仿真环境的响应。
    10、用户根据画面继续调整动作。
```

## Protocol and Docs

- HTS protocol: [hand-tracking-streamer README](https://github.com/wengmister/hand-tracking-streamer/blob/main/README.md)
- SDK API docs: [hand-tracking-sdk.readthedocs.io](https://hand-tracking-sdk.readthedocs.io/)

## License

Apache-2.0
