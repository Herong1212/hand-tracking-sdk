"""Run host-side signaling/media service with a synthetic test pattern source.

直接运行脚本
  ↓
if __name__ == "__main__"
  ↓
asyncio.run(_run())
  ↓
_run()
  ├─ _parse_args()
  │    ├─ build_base_parser()：建立参数规则
  │    └─ parse_args()：读取命令行，生成 args
  │
  ├─ VideoServiceConfig(...)：保存服务配置
  │
  └─ await run_video_service(...)
       ├─ 启动跟踪数据 TCP 接收服务
       ├─ 创建 VideoService
       ├─ 启动 WebSocket 信令服务
       ├─ 等待并处理 Quest 的连接和消息
       │    └─ 收到 offer 后创建视频源和发送器
       └─ 退出时关闭资源
注意：前半段是顺序执行；进入等待阶段后，由网络事件触发不同的方法

Usage::

    uv run examples/video/test_pattern_video_host.py
    uv run examples/video/test_pattern_video_host.py --preset 1080p --verbose
"""

from __future__ import annotations

import argparse
import asyncio

from _common import build_base_parser, run_video_service

from hand_tracking_sdk.video.service import VideoServiceConfig

import pprint

pp = pprint.PrettyPrinter(2)


def _parse_args() -> argparse.Namespace:

    # 注意：build_base_parser() 只是定义参数规则，真正解析参数的是后面的 parse_args()！
    # parser = build_base_parser("Host video service (test pattern source).")
    # args = parser.parse_args()
    # return args
    # ps 上面三句等价于下面的一句
    # 不传参数调用 .parse_args() 时，它读取当前进程的命令行参数
    # “不传参调用”含义：parse_args() 方法实际上可以接收一个参数列表吗，如 parser.parse_args(["--preset", "480p", "--verbose"])，
    # 但如果没有传入 Python 参数，此时 parse_args() 会自动读取 sys.argv[1:]，也就是启动程序时，在终端命令中写在 Python 脚本后面的内容！
    # 注意 sys.argv[0] 是脚本名称，sys.argv[1:] 才是后面要解析的参数。
    return build_base_parser("Host video service (test pattern source).").parse_args()


# async def：定义协程函数
# * 由于 _run 使用 async def 定义，调用它时会创建一个协程对象，此时并不是像普通函数那样立即完整执行函数体
# 这里的 -> int 是类型注解，不是“函数一运行就返回一个整数”。服务正常运行时，它会长期停留在等待阶段
async def _run() -> int:
    args = _parse_args()
    pp.pprint(vars(args))  # 美化打印格式
    # {
    #     "disable_mocap_tcp": False,
    #     "mocap_tcp_host": "0.0.0.0",
    #     "mocap_tcp_port": 8000,
    #     "preset": "720p",
    #     "tcp_host": "0.0.0.0",
    #     "tcp_port": 8765,
    #     "verbose": True,
    # }

    # 创建一个 VideoServiceConfig 配置对象
    config = VideoServiceConfig(
        signaling_host=args.tcp_host,
        signaling_port=args.tcp_port,
        source="test",
        preset=args.preset,
        verbose=args.verbose,
    )

    # run_video_service() 启动服务后会一直等待；真正开始生成、发送视频，还需要 Quest 发来协商消息
    # ps await 表示等待协程完成。在协程等待网络等操作时，事件循环可以处理其他任务。它不等于自动启动新线程，也不是“调用后不管它，立刻返回”
    return await run_video_service(
        config,
        enable_mocap_tcp=not args.disable_mocap_tcp,  # 把“关闭开关”反过来变成“启用开关”
        mocap_tcp_host=args.mocap_tcp_host,  # 传入跟踪数据监听地址
        mocap_tcp_port=args.mocap_tcp_port,  # 传入跟踪数据监听端口
    )


if __name__ == "__main__":
    # asyncio.run(_run())：创建并运行事件循环，驱动这个协程开始执行，最终取得它的结果；
    # raise SystemExit(...)：使用结果作为进程退出信息。正常返回 0 表示成功退出；
    raise SystemExit(asyncio.run(_run()))
