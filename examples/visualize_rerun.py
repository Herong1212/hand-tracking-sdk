"""Run real-time hand telemetry visualization in rerun. 在 Rerun 中运行实时手部遥测数据可视化

这个脚本的主要功能是：
    1、连接到 HTS 服务接收手部追踪数据
    2、使用 Rerun SDK 将数据以 3D 可视化形式实时显示
    3、支持坐标系显示、抖动指标分析等高级可视化功能
    4、提供丰富的配置选项来定制可视化体验

Example:
    Rerun 可视化（需要 rerun-sdk）
        uv run --with rerun-sdk python examples/visualize_rerun.py --transport tcp_server --host 0.0.0.0 --port 8000

    To include optional head frame visualization:
        uv run --with rerun-sdk python examples/visualize_rerun.py --transport tcp_server --host 0.0.0.0 --port 8000 --output frames

    To render pose coordinate frames (head/wrist):
        uv run --with rerun-sdk python examples/visualize_rerun.py --transport tcp_server --host 0.0.0.0 --port 8000 --show-coordinate-frames
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable

from hand_tracking_sdk import (
    ErrorPolicy,  # 错误处理策略（STRICT/TOLERANT）
    HandFilter,  # 手部过滤器（BOTH/LEFT/RIGHT）
    HTSClient,
    HTSClientConfig,
    RerunVisualizer,  # Rerun 可视化器类
    RerunVisualizerConfig,  # 可视化器配置类
    StreamEvent,  # 流事件类型（HandFrame | HeadFrame | ParsedPacket）
    StreamOutput,
    TransportMode,
)


def _parse_args() -> argparse.Namespace:
    """解析命令行参数并返回配置命名空间。

    该函数负责设置和解析所有与HTS遥测数据可视化相关的命令行参数，
    包括传输模式、网络配置、输出选项、过滤设置以及Rerun可视化选项。

    Args:
        无显式参数（从命令行读取）

    Returns:
        argparse.Namespace: 包含所有解析后的命令行参数的命名空间对象，
                           各参数对应不同的可视化和连接配置选项。
    """
    parser = argparse.ArgumentParser(description="Visualize HTS telemetry in rerun.")

    parser.add_argument(
        "--transport",
        choices=[mode.value for mode in TransportMode],
        default=TransportMode.TCP_SERVER.value,
        help="Transport mode for inbound stream.",
    )

    parser.add_argument("--host", default="0.0.0.0", help="Host bind/connect address.")
    parser.add_argument(
        "--port", type=int, default=8000, help="Host bind/connect port."
    )

    parser.add_argument(
        "--timeout", type=float, default=1.0, help="I/O timeout in seconds."
    )

    # ! 定义 TCP 客户端重连延迟（默认 0.25 秒，仅在 TCP 模式下生效）
    parser.add_argument(
        "--reconnect-delay",
        type=float,
        default=0.25,
        help="Reconnect delay in seconds for TCP client mode.",
    )

    # * 定义输出模式（这里默认 StreamOutput.BOTH）
    parser.add_argument(
        "--output",
        choices=[output.value for output in StreamOutput],
        default=StreamOutput.BOTH.value,
        help="Client output mode used for visualization input.",
    )

    # 定义手部过滤（默认 BOTH），就是定义用哪只手啊！
    parser.add_argument(
        "--hand-filter",
        choices=[value.value for value in HandFilter],
        default=HandFilter.BOTH.value,
        help="Filter for emitted hand side.",
    )

    # 定义错误策略（默认 ErrorPolicy.TOLERANT），用于控制当解析 HTS（Hand Tracking Streamer）遥测数据时遇到错误的处理策略
    parser.add_argument(
        "--error-policy",
        choices=[value.value for value in ErrorPolicy],
        default=ErrorPolicy.TOLERANT.value,
        help="Line parse behavior.",
    )

    # Rerun 应用ID（默认 "hand-tracking-sdk"）
    parser.add_argument(
        "--application-id",
        default="hand-tracking-sdk",
        help="Rerun application id.",
    )

    # 启用抖动/丢帧标量时间序列面板
    # 抖动指的是数据包到达时间的不规律性。在理想情况下，HTS（Hand Tracking Streamer）应该以固定频率（比如60Hz或90Hz）发送手部追踪数据包，每个数据包之间的时间间隔应该是恒定的（比如16.7ms对应60Hz）。
    # 但在实际网络传输中，由于以下原因会导致时间间隔不稳定：
    #   1、网络拥塞或延迟变化；
    #   2、系统调度延迟；
    #   3、无线信号干扰（Quest设备通过WiFi传输）；
    parser.add_argument(
        "--show-jitter",
        action="store_true",
        default=False,
        help="Enable jitter/drop scalar timeseries panel.",
    )

    # 抖动百分位指标的滚动窗口大小（默认 200）
    parser.add_argument(
        "--jitter-window-size",
        type=int,
        default=200,
        help="Rolling window size for jitter percentile metrics.",
    )

    # 渲染手腕和头部姿态的局部 XYZ 坐标轴
    parser.add_argument(
        "--show-coordinate-frames",
        action="store_true",
        default=False,
        help="Render local XYZ frame axes for wrist and head poses.",
    )
    return parser.parse_args()


def _main() -> int:
    args = _parse_args()

    # NOTE 创建 HTSClient 实例
    client = HTSClient(
        HTSClientConfig(
            transport_mode=TransportMode(args.transport),
            host=args.host,
            port=args.port,
            timeout_s=args.timeout,
            reconnect_delay_s=args.reconnect_delay,
            output=StreamOutput(args.output),
            hand_filter=HandFilter(args.hand_filter),
            error_policy=ErrorPolicy(args.error_policy),
        )
    )

    # NOTE 创建 RerunVisualizer 实例
    visualizer = RerunVisualizer(
        RerunVisualizerConfig(
            application_id=args.application_id,
            show_jitter_panel=args.show_jitter,
            jitter_window_size=args.jitter_window_size,
            show_coordinate_frames=args.show_coordinate_frames,
        )
    )

    # 核心循环：遍历客户端事件并传递给可视化器
    # 使用 _stream_events() 包装器函数，便于未来扩展预处理逻辑
    for event in _stream_events(client.iter_events()):
        visualizer.log_event(event)

    return 0


# 辅助函数，一个简单的生成器包装器函数
def _stream_events(events: Iterable[StreamEvent]) -> Iterable[StreamEvent]:
    """Yield events unchanged so script remains easy to extend for preprocessing."""
    yield from events


if __name__ == "__main__":
    raise SystemExit(_main())
