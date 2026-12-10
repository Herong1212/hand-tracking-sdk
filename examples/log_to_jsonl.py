"""Stream HTS events and persist them as JSON Lines. --- 流式处理 HTS 事件并持久化为 JSONL 格式
脚本功能: 将 HTS 的实时事件流捕获并保存为 JSON Lines 格式文件，用于后续的数据回放、分析和调试。

Example:
    uv run python examples/log_to_jsonl.py --transport tcp_server --host 0.0.0.0 --port 8000 --output frames --path logs/hts.jsonl
"""

# 启用延迟注解评估，支持前向引用
from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import time_ns
from typing import Any

from hand_tracking_sdk import (
    HandFrame,
    HeadFrame,
    HeadPosePacket,  #
    HTSClient,
    HTSClientConfig,
    LandmarksPacket,
    StreamOutput,
    TransportMode,
    WristPacket,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Log HTS stream events to JSONL.")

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

    # 同时输出两种类型：packets 和 frames
    parser.add_argument(
        "--output",
        choices=[value.value for value in StreamOutput],
        default=StreamOutput.BOTH.value,
        help="Event output type to log.",
    )

    # 定义输出文件路径，默认保存到 runs/hand_tracking.jsonl
    parser.add_argument(
        "--path",
        default="runs/hand_tracking.jsonl",
        help="Output JSONL file path.",
    )

    # 定义最大事件数限制，0 表示无限流式记录
    parser.add_argument(
        "--max-events",
        type=int,
        default=0,
        help="Stop after N events. Use 0 to stream indefinitely.",
    )

    return parser.parse_args()


# NOTE 事件转换函数，将不同类型的 HTS 事件转换为统一的字典格式
def _event_to_dict(
    event: HandFrame | HeadFrame | WristPacket | LandmarksPacket | HeadPosePacket,
) -> dict[str, Any]:

    # case1 HandFrame 处理
    if isinstance(event, HandFrame):
        return {
            "event_type": "frame",
            "frame_type": "hand",
            "logged_at_unix_ns": time_ns(),
            "data": event.to_dict(),
        }
    # case2 HeadFrame 处理
    if isinstance(event, HeadFrame):
        return {
            "event_type": "frame",
            "frame_type": "head",
            "logged_at_unix_ns": time_ns(),
            "data": event.to_dict(),
        }

    # case3 原始数据包处理（WristPacket/HeadPosePacket/LandmarksPacket）
    if isinstance(event, WristPacket):
        return {
            "event_type": "packet",
            "packet_type": "wrist",
            "side": event.side.value,
            "logged_at_unix_ns": time_ns(),
            "debug": (
                None
                if event.debug is None
                else {
                    "source_frame_seq": event.debug.source_frame_seq,
                    "source_ts_ns": event.debug.source_ts_ns,
                }
            ),
            "data": event.data.to_dict(),
        }
    if isinstance(event, HeadPosePacket):
        return {
            "event_type": "packet",
            "packet_type": "head_pose",
            "side": event.side.value,
            "logged_at_unix_ns": time_ns(),
            "debug": (
                None
                if event.debug is None
                else {
                    "source_frame_seq": event.debug.source_frame_seq,
                    "source_ts_ns": event.debug.source_ts_ns,
                }
            ),
            "data": event.data.to_dict(),
        }

    return {
        "event_type": "packet",
        "packet_type": "landmarks",
        "side": event.side.value,
        "logged_at_unix_ns": time_ns(),
        "debug": (
            None
            if event.debug is None
            else {
                "source_frame_seq": event.debug.source_frame_seq,
                "source_ts_ns": event.debug.source_ts_ns,
            }
        ),
        "data": event.data.to_dict(),
    }


def _main() -> int:
    args = _parse_args()

    # 自动创建父目录
    path = Path(args.path)
    path.parent.mkdir(parents=True, exist_ok=True)
    max_events = args.max_events if args.max_events > 0 else None

    # 使用配置创建 HTS 客户端实例
    client = HTSClient(
        HTSClientConfig(
            transport_mode=TransportMode(args.transport),
            host=args.host,
            port=args.port,
            timeout_s=args.timeout,
            output=StreamOutput(args.output),
        )
    )

    written = 0
    interrupted = False
    with path.open("w", encoding="utf-8") as handle:
        try:
            for event in client.iter_events():
                payload = _event_to_dict(event)
                handle.write(json.dumps(payload, separators=(",", ":")) + "\n")
                written += 1

                if max_events is not None and written >= max_events:
                    break

        except KeyboardInterrupt:
            interrupted = True

    stats = client.get_stats()
    if interrupted:
        print("stopped (keyboard interrupt)")
    print(
        f"wrote {written} event(s) to {path}"
        f" frames_emitted={stats.frames_emitted}"
        f" packets_emitted={stats.packets_emitted}"
        f" parse_errors={stats.parse_errors}"
        f" dropped_lines={stats.dropped_lines}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
