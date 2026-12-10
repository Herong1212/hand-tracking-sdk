"""
High-level streaming client API for HTS telemetry. 即：用于接收 HTS 手部追踪遥测数据的高级流式客户端接口

"""

from __future__ import annotations

from collections.abc import Callable, Iterator

# @dataclass 装饰器：自动生成 __init__、__repr__、__eq__ 等方法，省去手写样板代码
from dataclasses import dataclass
from typing import Protocol

from hand_tracking_sdk._compat import StrEnum
from hand_tracking_sdk.exceptions import (
    ClientCallbackError,  # 用户回调出错时抛出（run 方法里）
    ClientConfigurationError,  # 配置无效时抛出（__post_init__ 校验里）
    ParseError,  # 解析失败时抛出（_parse_with_policy 里）
)
from hand_tracking_sdk.frame import HandFrame, HandFrameAssembler, HeadFrame

# * 由于项目下写了 __init__.py 文件，所以下面两行的效果是相同的！
# from hand_tracking_sdk import HandSide
from hand_tracking_sdk.models import HandSide, ParsedPacket

from hand_tracking_sdk.parser import parse_line
from hand_tracking_sdk.transport import (
    TCPClientConfig,  # TCP 客户端模式的配置
    TCPClientLineReceiver,  # TCP 客户端接收器（电脑主动连 Quest）
    TCPServerConfig,  # TCP 服务器模式的配置
    TCPServerLineReceiver,  # TCP 服务器接收器（电脑等 Quest 连进来）
    UDPLineReceiver,  # UDP 接收器
    UDPReceiverConfig,  # UDP 配置
)


# 传输类型（UDP/TCP_SERVER/TCP_CLIENT）
class TransportMode(StrEnum):
    """Transport mode used by :class:`HTSClient`."""

    # UDP 无连接模式：Quest 直接发数据报，低延迟但不保证送达
    UDP = "udp"
    # ps TCP 服务器模式：电脑监听端口，等 Quest 主动连进来（最常用）
    TCP_SERVER = "tcp_server"
    # TCP 客户端模式：电脑主动去连 Quest 的端口（少见）
    TCP_CLIENT = "tcp_client"


# 流输出类型（PACKETS/FRAMES/BOTH）
class StreamOutput(StrEnum):
    """Output type emitted by :meth:`HTSClient.iter_events`."""

    PACKETS = "packets"  # 只输出刚刚解析出来的单个原始数据包，例如 WristPacket(...)、LandmarksPacket(...) 或者 HeadPosePacket(...)，一行输入通常对应一个 packet！
    FRAMES = "frames"  # 只输出组装后的完整帧。真实业务通常更适合 FRAMES，这样主要处理 HandFrame，不必自己组合 wrist 和 landmarks，即：对于手部数据，SDK 会先等待同一只手的一个 wrist packet 和一个 landmarks packet，两者都存在后，才能产生 HandFrame！
    BOTH = "both"  # 两者都输出


# 手部过滤器（BOTH/LEFT/RIGHT）
class HandFilter(StrEnum):
    """Hand-side filter applied before packet/frame emission."""

    BOTH = "both"  # 左右手都接收
    LEFT = "left"  # 只接收左手
    RIGHT = "right"  # 只接收右手


# 错误处理策略（STRICT/TOLERANT）
class ErrorPolicy(StrEnum):
    """Error policy applied to parse failures."""

    STRICT = "strict"  # 严格模式：当遇到任何解析错误时，程序会立即抛出异常并停止执行
    TOLERANT = "tolerant"  # 容忍模式：当遇到格式错误、无效数据或解析问题时，SDK 会跳过这些有问题的数据包，继续处理后续的有效数据


# 日志事件类型（RECEIVED_LINE/PARSE_ERROR/FILTERED_PACKET/EMITTED_PACKET/EMITTED_FRAME/CALLBACK_ERROR）
class LogEventKind(StrEnum):
    """Structured log event kinds emitted by :class:`HTSClient`."""

    RECEIVED_LINE = "received_line"  # 收到一行原始数据
    PARSE_ERROR = "parse_error"  # 解析失败
    FILTERED_PACKET = "filtered_packet"  # 数据包被手部过滤器丢弃
    EMITTED_PACKET = "emitted_packet"  # 发射了一个 packet
    EMITTED_FRAME = "emitted_frame"  # 发射了一个 frame
    CALLBACK_ERROR = "callback_error"  # 用户回调函数出错


# ps 数据类 1：结构化日志事件
# frozen=True 表示不可变；slots=True 省内存
@dataclass(frozen=True, slots=True)
class StreamLogEvent:
    """Structured client log event for observability hooks. 即：供可观测性钩子使用的结构化日志事件。

    :param kind:
        Event kind discriminator.
    :param message:
        Human-readable event message.
    :param side:
        Optional hand side associated with the event.
    :param line:
        Optional raw input line associated with the event.
    :param exception:
        Optional exception associated with the event.
    """

    kind: LogEventKind  # 事件类型（上述 6 种之一）
    message: str  # 人类可读的描述文字
    side: HandSide | None = None  # 关联的手部侧别（可选）
    line: str | None = None  # 关联的原始输入行（可选）
    exception: Exception | None = None  # 关联的异常对象（可选）


# ps 数据类 2：客户端统计信息
@dataclass(frozen=True, slots=True)
class ClientStats:
    """
    Observable counters for :class:`HTSClient` runtime behavior. 即：客户端运行时行为的可观测计数器。

    """

    lines_received: int = 0  # 接收到的原始行数（从网络接收的 CSV 行）
    parse_errors: int = 0  # * 解析错误次数（格式错误、值数量不匹配等）

    # * 丢弃的行数（超时、无效标签等），大致等于 parse_errors + packets_filtered
    dropped_lines: int = 0

    packets_filtered: int = 0  # 被过滤掉的数据包数（根据 hand_filter 配置）
    packets_emitted: int = 0  # 发射的数据包数（在 PACKETS 或 BOTH 模式下）
    frames_emitted: int = 0  # * 发射的帧数（在 FRAMES 或 BOTH  模式下）
    callbacks_invoked: int = 0  # 调用的回调函数次数（log_hook）
    callback_errors: int = 0  # 回调函数中的错误次数


# ps 数据类 3：客户端配置
@dataclass(frozen=True, slots=True)
class HTSClientConfig:
    """Configuration for high-level HTS streaming client.

    :param transport_mode:
        Network transport mode.
    :param host:
        Host address used for bind/connect according to transport mode.
    :param port:
        Port used for bind/connect according to transport mode.
    :param timeout_s:
        I/O timeout in seconds for receive operations. In ``tcp_server`` mode,
        initial connection wait uses ``max(timeout_s, 5.0)`` to avoid premature
        startup timeouts while waiting for a device to connect.
    :param reconnect_delay_s:
        Delay used by TCP client reconnect loop.
    :param output:
        Event output mode (`packets`, `frames`, or `both`).
    :param hand_filter:
        Hand-side filter for emitted events.
    :param error_policy:
        Parse error handling strategy.
    :param include_wall_time:
        Whether assembled frames include `recv_time_unix_ns` by default.
    :param log_hook:
        Optional structured log callback invoked for client lifecycle events.
    """

    transport_mode: TransportMode = TransportMode.UDP
    host: str = "0.0.0.0"
    port: int = 9000
    timeout_s: float = 1.0  # 单次网络接收超时
    reconnect_delay_s: float = 0.25  # TCP 客户端重连的间隔（秒）
    output: StreamOutput = StreamOutput.FRAMES
    hand_filter: HandFilter = HandFilter.BOTH
    error_policy: ErrorPolicy = ErrorPolicy.STRICT
    include_wall_time: bool = True  # 是否在帧里带 recv_time_unix_ns（墙钟时间）
    log_hook: Callable[[StreamLogEvent], None] | None = None  # 可选的结构化日志回调

    # 验证配置参数的有效性
    def __post_init__(self) -> None:
        """Validate configuration constraints. 即：校验配置约束。

        :raises ClientConfigurationError:
            If one or more fields are invalid for runtime operation.
        """

        if not self.host:
            raise ClientConfigurationError("host must not be empty.")
        if self.port < 0 or self.port > 65535:
            raise ClientConfigurationError("port must be in range [0, 65535].")
        if self.timeout_s <= 0:
            raise ClientConfigurationError("timeout_s must be greater than 0.")
        if self.reconnect_delay_s < 0:
            raise ClientConfigurationError("reconnect_delay_s must be non-negative.")


# * Protocol 规定，_LineReceiver 必须实现 __enter__、__exit__、iter_lines 三个方法，但是所有的方法体都是 ...（省略号），表示只声明签名、不写实现 —— 协议只"提要求"，不"教怎么做"
class _LineReceiver(Protocol):
    """
    Protocol for line-oriented transport receivers used by :class:`HTSClient`.

    `Protocol` 是什么? 答: Protocol 来自 typing, 用于定义「结构协议」（也叫鸭子类型 / 面向接口）。
    - 它不是一个普通的类_而是一份「能力要求清单」。
    - 只要某个对象实现了清单里规定的方法，就自动"符合"这个协议，不需要继承它。

    """

    # 方法一：进入上下文（打开 socket）
    def __enter__(self) -> _LineReceiver: ...

    # 方法二：退出上下文（关闭 socket）
    def __exit__(self, *_: object) -> None: ...

    # 方法三：迭代产出一行行文本（从网络接收一行 CSV 数据）
    def iter_lines(self) -> Iterator[str]: ...


# 流事件类型（HandFrame | HeadFrame | ParsedPacket）
# ps 这一行的含义不是定义类，而是 "起别名"：StreamEvent 这个类型，要么是 ParsedPacket，要么是 HandFrame，要么是 HeadFrame
StreamEvent = ParsedPacket | HandFrame | HeadFrame
"""
Public event type emitted by :class:`HTSClient` streaming methods.

由于 ParsedPacket 本身也是个联合类型，即: ParsedPacket = WristPacket | LandmarksPacket | HeadPosePacket, 
所以 StreamEvent 展开后其实是 5 种具体的类型，即：
StreamEvent = ParsedPacket | HandFrame | HeadFrame
            = (WristPacket | LandmarksPacket | HeadPosePacket) | HandFrame | HeadFrame
            = WristPacket | LandmarksPacket | HeadPosePacket | HandFrame | HeadFrame

"""


# NOTE 核心类
class HTSClient:
    """High-level client for streaming parsed packets and assembled frames. 即：流式接收解析后的数据包和组装后帧的高级客户端。"""

    # 初始化客户端：创建帧组装器 + 初始化统计
    def __init__(
        self,
        config: HTSClientConfig,
        *,
        receiver_factory: Callable[[HTSClientConfig], _LineReceiver] | None = None,
    ) -> None:
        """
        Create a streaming client.

        :param config:
            Client configuration.
        :param receiver_factory:
            Optional factory for line receiver dependency injection.
        """
        self._config = config  # 保存 HTSClientConfig，后续所有方法都读它决定行为

        self._receiver_factory = receiver_factory

        # 创建帧组装器
        self._frame_assembler = HandFrameAssembler(
            include_wall_time=config.include_wall_time,  # 是否在帧里带墙钟时间（recv_time_unix_ns）
            include_head_frames=config.output
            in (
                StreamOutput.FRAMES,
                StreamOutput.BOTH,
            ),  # 只有输出帧模式才处理 HeadFrame（因为 HeadFrame 只在帧模式产出）
        )

        self._stats = ClientStats()  # 初始化全零统计

    # * 主循环，迭代产出事件：收 ——> 解析 ——> 过滤 ——> 输出
    # Iterator[StreamEvent] 表示：iter_events() 返回一个迭代器，每次 yield 出来的对象，类型就是 StreamEvent（5 种之一）
    def iter_events(self) -> Iterator[StreamEvent]:
        """
        Iterate streaming events from configured transport. 即：按配置的传输模式迭代产出事件流。

        :returns:
            Iterator yielding packet and/or frame events per configured output mode.
        :raises ParseError:
            When ``error_policy=strict`` and an incoming line cannot be parsed.
        """

        # 根据 transport_mode 创建 UDP/TCP 接收器
        receiver = self._make_receiver()
        # 进入上下文（打开 socket）
        with receiver:
            # 循环拿到一行行 CSV 文本
            for line in receiver.iter_lines():
                self._stats = self._stats_with(
                    lines_received=self._stats.lines_received + 1  # 收到行数 +1
                )
                self._emit_log(
                    StreamLogEvent(
                        kind=LogEventKind.RECEIVED_LINE,
                        message="Received input line.",
                        line=line,
                    )
                )

                # 解析成 packet
                packet = self._parse_with_policy(line)
                if packet is None:
                    continue

                if not self._matches_hand_filter(packet.side):
                    self._stats = self._stats_with(
                        packets_filtered=self._stats.packets_filtered + 1,
                        dropped_lines=self._stats.dropped_lines + 1,
                    )
                    self._emit_log(
                        StreamLogEvent(
                            kind=LogEventKind.FILTERED_PACKET,
                            message="Packet dropped due to hand filter.",
                            side=packet.side,
                        )
                    )
                    # 被过滤，跳过
                    continue

                if self._config.output in (StreamOutput.PACKETS, StreamOutput.BOTH):
                    self._stats = self._stats_with(
                        packets_emitted=self._stats.packets_emitted + 1
                    )
                    self._emit_log(
                        StreamLogEvent(
                            kind=LogEventKind.EMITTED_PACKET,
                            message="Emitted packet event.",
                            side=packet.side,
                        )
                    )
                    yield packet

                if self._config.output in (StreamOutput.FRAMES, StreamOutput.BOTH):
                    frame = self._frame_assembler.push_packet(packet)
                    if frame is not None:
                        self._stats = self._stats_with(
                            frames_emitted=self._stats.frames_emitted + 1
                        )
                        self._emit_log(
                            StreamLogEvent(
                                kind=LogEventKind.EMITTED_FRAME,
                                message="Emitted frame event.",
                                side=frame.side,
                            )
                        )
                        # * 产出帧事件
                        yield frame

    # 回调模式：对每个 event 调 callback
    def run(
        self,
        callback: Callable[[StreamEvent], None],
        *,
        max_events: int | None = None,
        wrap_callback_exceptions: bool = False,
    ) -> int:
        """
        Run stream loop and invoke callback for each emitted event. 即：运行流循环，对每个事件调用 callback。

        :param callback:
            Function called for each emitted stream event.
        :param max_events:
            Optional cap on processed events; useful for controlled execution.
        :param wrap_callback_exceptions:
            If ``True``, callback exceptions are re-raised as
            :class:`ClientCallbackError`.
        :returns:
            Number of callback invocations performed.
        :raises ParseError:
            When ``error_policy=strict`` and parsing fails.
        :raises ClientCallbackError:
            When callback raises and wrapping is enabled.
        """

        processed = 0

        # ! 内部还是靠 iter_events() 迭代事件，只是每个事件都调用 callback
        for event in self.iter_events():
            try:
                callback(event)
            except Exception as exc:
                self._stats = self._stats_with(
                    callback_errors=self._stats.callback_errors + 1
                )
                self._emit_log(
                    StreamLogEvent(
                        kind=LogEventKind.CALLBACK_ERROR,
                        message="Callback raised an exception.",
                        exception=exc,
                    )
                )
                if wrap_callback_exceptions:
                    raise ClientCallbackError(
                        "Callback failed during stream processing."
                    ) from exc
                raise

            processed += 1
            self._stats = self._stats_with(
                callbacks_invoked=self._stats.callbacks_invoked + 1
            )
            if max_events is not None and processed >= max_events:
                return processed
        return processed

    def get_stats(self) -> ClientStats:
        """Return a snapshot of current client counters."""
        return self._stats

    def reset_stats(self) -> None:
        """Reset client counters to zero values."""
        self._stats = ClientStats()

    # ps 工厂方法：创建接收器
    def _make_receiver(self) -> _LineReceiver:
        """Create a line receiver according to configured transport mode."""
        if self._receiver_factory is not None:
            return self._receiver_factory(self._config)

        if self._config.transport_mode == TransportMode.UDP:
            return UDPLineReceiver(
                UDPReceiverConfig(
                    host=self._config.host,
                    port=self._config.port,
                    timeout_s=self._config.timeout_s,
                )
            )

        if self._config.transport_mode == TransportMode.TCP_SERVER:
            return TCPServerLineReceiver(
                TCPServerConfig(
                    host=self._config.host,
                    port=self._config.port,
                    accept_timeout_s=max(self._config.timeout_s, 5.0),
                    read_timeout_s=self._config.timeout_s,
                )
            )

        return TCPClientLineReceiver(
            TCPClientConfig(
                host=self._config.host,
                port=self._config.port,
                connect_timeout_s=self._config.timeout_s,
                read_timeout_s=self._config.timeout_s,
                reconnect_delay_s=self._config.reconnect_delay_s,
            )
        )

    # ps 按策略解析
    def _parse_with_policy(self, line: str) -> ParsedPacket | None:
        """Parse one line according to configured strict/tolerant policy."""
        try:
            return parse_line(line)
        except ParseError as exc:
            self._stats = self._stats_with(
                parse_errors=self._stats.parse_errors + 1,
                dropped_lines=self._stats.dropped_lines + 1,
            )
            self._emit_log(
                StreamLogEvent(
                    kind=LogEventKind.PARSE_ERROR,
                    message="Failed to parse input line.",
                    line=line,
                    exception=exc,
                )
            )
            if self._config.error_policy == ErrorPolicy.STRICT:
                raise
            return None

    # ps 判断是否通过手部过滤
    def _matches_hand_filter(self, side: HandSide) -> bool:
        """Return whether a packet/frame side passes the configured hand filter."""
        if self._config.hand_filter == HandFilter.BOTH:
            return True
        if self._config.hand_filter == HandFilter.LEFT:
            return side == HandSide.LEFT
        return side == HandSide.RIGHT

    # ps 不可变地更新统计
    def _stats_with(self, **changes: int) -> ClientStats:
        """Return updated stats snapshot with selected counter changes."""
        return ClientStats(
            lines_received=changes.get("lines_received", self._stats.lines_received),
            parse_errors=changes.get("parse_errors", self._stats.parse_errors),
            dropped_lines=changes.get("dropped_lines", self._stats.dropped_lines),
            packets_filtered=changes.get(
                "packets_filtered", self._stats.packets_filtered
            ),
            packets_emitted=changes.get("packets_emitted", self._stats.packets_emitted),
            frames_emitted=changes.get("frames_emitted", self._stats.frames_emitted),
            callbacks_invoked=changes.get(
                "callbacks_invoked", self._stats.callbacks_invoked
            ),
            callback_errors=changes.get("callback_errors", self._stats.callback_errors),
        )

    # ps 发射日志
    def _emit_log(self, event: StreamLogEvent) -> None:
        """Emit one structured log event if a hook is configured."""
        if self._config.log_hook is not None:
            self._config.log_hook(event)
