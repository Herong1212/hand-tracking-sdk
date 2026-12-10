# CLAUDE.md

本文档为 Claude Code (claude.ai/code) 在处理此代码仓库时提供指导。

## 项目概述

这是一个 Python SDK，用于从 [Hand Tracking Streamer (HTS)](https://github.com/wengmister/hand-tracking-streamer)（Meta Quest VR 应用）消费手部追踪遥测数据。该 SDK 将 UDP/TCP CSV 流中的手腕姿态和关键点数据解析为类型化的 Python 对象，组装成连贯的每手帧，并提供坐标转换、可视化和远程操作工具。

## 开发命令

所有命令都使用 `uv` 进行依赖管理。项目采用 `src/` 布局，使用 Hatch 作为构建后端。

```bash
uv sync --frozen                    # 安装锁定的开发环境
uv run pytest                       # 运行完整的测试套件
uv run pytest tests/test_parser.py  # 运行单个测试文件
uv run pytest -k test_name          # 按名称运行特定测试
uv run ruff check .                 # 代码检查（E, F, I, B, UP, N 规则）
uv run ruff check --fix .           # 代码检查并自动修复
uv run mypy src                     # 严格的类型检查
uv build                            # 构建源码分发包 + wheel
uv run sphinx-build -W -b html docs docs/_build/html  # 构建文档（警告视为错误）
```

CI 在 Python 3.10 和 3.12 上运行代码检查、mypy、pytest 和包构建。

## 架构

### 数据管道

HTS 通过 UDP 或 TCP 发送 UTF-8 CSV 行。每行包含标签和有效载荷：
- 手腕：`"Left wrist: x,y,z,qx,qy,qz,qw"`（7 个浮点数）
- 关键点：`"Right landmarks: x1,y1,z1,...,x21,y21,z21"`（63 个浮点数，21 个关节 × 3）
- 头部姿态：`"Head pose: x,y,z,qx,qy,qz,qw"`（7 个浮点数）
- 可选的调试元数据通过标签段中的管道分隔键值对提供（例如，`Left wrist | f=42 | t=123456:`）

处理流程如下：

```
网络 (UDP/TCP) → transport.py → parser.py → frame.py → client.py
                     LineReceiver    parse_line   HandFrameAssembler   HTSClient
```

1. **transport.py** – 三种 `LineReceiver` 实现（`UDPLineReceiver`、`TCPServerLineReceiver`、`TCPClientLineReceiver`）提供 `iter_lines()` 迭代器来遍历原始 CSV 字符串。全部使用上下文管理器处理套接字生命周期。

2. **parser.py** – `parse_line()` 验证并将一个 CSV 行转换为类型化的 `ParsedPacket`（`WristPacket | LandmarksPacket | HeadPosePacket` 的联合类型）。值计数根据 `constants.py` 中的协议常量进行验证。

3. **frame.py** – `HandFrameAssembler` 将每侧手的手腕 + 关键点数据包关联成 `HandFrame` 对象。发射需要两个组件；过时（时间戳较旧）的更新会被丢弃。当启用时，`HeadFrame` 会独立发射。组装器支持 `push_packet()`（类型化）和 `push_line()`（原始字符串）两种接口。

4. **client.py** – `HTSClient` 是高级入口点。它将传输层 → 解析器 → 组装器连接起来，具有可配置的输出模式（数据包、帧或两者）、手部过滤、错误策略（严格/宽容）和可观察性 `log_hook`。

### 支持模块

- **models.py** – 不可变的 `@dataclass(frozen=True, slots=True)` 类型：`WristPose`、`HeadPose`、`HandLandmarks`、`HandSide`/`PacketType`/`JointName`/`FingerName` 枚举。所有模型类型都有 `to_dict()`/`from_dict()` 用于序列化。
- **convert.py** – 从 Unity 左手坐标系到右手坐标系、RFU（右-前-上）和 FLU（前-左-上）基座的坐标转换。通用的 `basis_transform_position/rotation` 工具，使用 3×3 矩阵数学（核心部分无 numpy 依赖）。
- **teleop.py** – 与模拟器无关的手到机器人映射：`pinch_distance`、`grip_value`、`extract_arm_target`、`finger_curl_angles`。适用于任何下游模拟后端。
- **visualization.py** – 基于 Rerun 的可选 3D 可视化器（需要 `hand-tracking-sdk[visualization]`）。
- **video/** – 可选的 WebRTC 视频流子系统（需要 `hand-tracking-sdk[video]`）。`VideoService` 协调 WebSocket 信令 + WebRTC 发送器 + 视频源适配器（测试图案、网络摄像头、MuJoCo）。使用 asyncio。
- **_compat.py** – 为 Python 3.10 兼容性提供的 `StrEnum` 后向移植。
- **exceptions.py** – 异常层次结构以 `HTSError` 为根，包含 `ParseError`、`TransportError` 子树（`Timeout`/`Closed`/`Disconnected`）、`ClientError` 和 `VisualizationError`。

### 关键设计模式

- 所有数据模型都是冻结/槽位数据类，以确保不可变性和内存效率。
- 枚举使用 `StrEnum`（通过 `_compat.py`）以获得 JSON 友好的字符串值。
- 传输接收器遵循基于 `Protocol` 的接口（`__enter__`/`__exit__`/`iter_lines`），以便在 `HTSClient` 中进行依赖注入。
- 核心 SDK 具有最少的依赖（仅 `lark` 和 `pyyaml`）；重型依赖（rerun、aiortc、mujoco、numpy、opencv）位于可选扩展中。

## 代码风格

- 目标 Python 3.10+。Ruff 使用 100 字符行长度。
- Ruff 规则：`E`、`F`、`I`（isort）、`B`（bugbear）、`UP`（pyupgrade）、`N`（pep8-naming）。
- Mypy 严格模式 — 所有公共 API 都需要显式类型注解。
- 模块/函数/变量使用 `snake_case`，类/枚举使用 `PascalCase`。

## 第三方资源

不要在未检查本地 README 和 LICENSE 文件的情况下修改 `examples/video/assets/` 下的文件 — 这些是第三方机器人模型资源（Shadow Hand、ALOHA）。