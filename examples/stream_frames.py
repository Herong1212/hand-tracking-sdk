"""Stream assembled hand frames from HTS and print a concise summary. --- 从 HTS 流式传输组装的手部帧并打印简洁摘要

Example:
    uv run python examples/stream_frames.py --transport tcp_server --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import argparse

from hand_tracking_sdk import (
    HandFrame,
    HeadFrame,
    HTSClient,
    HTSClientConfig,
    StreamOutput,
    TransportMode,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stream assembled hand frames from HTS."
    )

    # 定义传输模式
    parser.add_argument(
        "--transport",
        choices=[mode.value for mode in TransportMode],
        default=TransportMode.TCP_SERVER.value,
        help="Transport mode for inbound stream. Optional: udp、tcp_server、tcp_client",
    )

    # 定义主机地址和端口号
    parser.add_argument("--host", default="0.0.0.0", help="Host bind/connect address.")
    parser.add_argument(
        "--port", type=int, default=8000, help="Host bind/connect port."
    )

    # 定义 I/O 超时时间
    parser.add_argument(
        "--timeout", type=float, default=1.0, help="I/O timeout in seconds."
    )

    # 定义输出模式
    parser.add_argument(
        "--output",
        choices=(StreamOutput.FRAMES.value,),
        default=StreamOutput.FRAMES.value,
        help="Frame output mode. Includes optional head frames when available.",
    )

    # 定义最大帧数限制，默认：0（表示无限流式传输）
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Stop after N frames. Use 0 to stream indefinitely.",
    )
    return parser.parse_args()


def _main() -> int:
    args = _parse_args()
    max_frames = args.max_frames if args.max_frames > 0 else None

    # NOTE 核心，创新客户端对象
    client = HTSClient(
        HTSClientConfig(
            transport_mode=TransportMode(args.transport),
            host=args.host,
            port=args.port,
            timeout_s=args.timeout,
            output=StreamOutput(args.output),
        )
    )

    # 定义一个帧计数器
    emitted = 0

    # * 使用迭代器模式遍历接收到的事件（帧）
    # iter_events() 方法会返回 HandFrame 或 HeadFrame 对象
    for frame in client.iter_events():
        emitted += 1

        # case1 头部帧处理 (HeadFrame)
        if isinstance(frame, HeadFrame):
            # 打印头部帧的序列 ID、手部侧别、帧 ID、时间戳等元数据
            print(
                "frame"
                f" seq={frame.sequence_id}"
                f" side={frame.side.value}"
                f" frame_id={frame.frame_id}"
                f" recv_ts_ns={frame.recv_ts_ns}"
                f" source_ts_ns={frame.source_ts_ns}"
                f" source_frame_seq={frame.source_frame_seq}"
                f" head=({frame.head.x:.3f}, {frame.head.y:.3f}, {frame.head.z:.3f})"
            )
            if max_frames is not None and emitted >= max_frames:
                break
            continue

        # case2 手部帧处理 (HandFrame)
        assert isinstance(frame, HandFrame)
        print(
            "frame"
            f" seq={frame.sequence_id}"
            f" side={frame.side.value}"
            f" frame_id={frame.frame_id}"
            f" recv_ts_ns={frame.recv_ts_ns}"
            f" source_ts_ns={frame.source_ts_ns}"
            f" source_frame_seq={frame.source_frame_seq}"
            f" wrist=({frame.wrist.x:.3f}, {frame.wrist.y:.3f}, {frame.wrist.z:.3f}, {frame.wrist.qx:.3f}, {frame.wrist.qy:.3f}, {frame.wrist.qz:.3f}, {frame.wrist.qw:.3f})"
            f" landmarks={len(frame.landmarks.points)}"
        )

        if max_frames is not None and emitted >= max_frames:
            break

    # 获取客户端统计信息
    # get_stats() 方法返回一个 ClientStats 对象，这是一个不可变的数据类（使用 @dataclass(frozen=True, slots=True) 装饰器）
    stats = client.get_stats()
    print(
        "done"
        f" frames_emitted={stats.frames_emitted}"  # 发射的帧数
        f" packets_emitted={stats.packets_emitted}"  # 发射的数据包数
        f" parse_errors={stats.parse_errors}"  # 解析错误次数
        f" dropped_lines={stats.dropped_lines}"  # 丢弃的行数
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
