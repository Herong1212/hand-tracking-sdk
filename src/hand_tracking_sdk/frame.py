"""
用于组合手腕与关键点数据包的帧组装工具。

models.py 定义了不同的数据包：
- WristPacket       # 手腕数据包
- LandmarksPacket   # 手部关键点数据包
- HeadPosePacket    # 头部位姿数据包

手腕和关键点可能分开发送、分别到达电脑：
- 收到左手手腕数据
- 收到右手手腕数据
- 收到左手关键点数据
- 收到右手关键点数据

但下游通常希望直接拿到：
- frame.wrist       # 手腕位姿
- frame.landmarks   # 关键点

所以, frame.py 就负责保存收到的数据，并把同一只手的手腕、关键点组合成一个 HandFrame。
最重要的规则是：它保存各类数据的最新状态，不要求手腕和关键点具有相同的 Quest 源帧序号。例如：
- 手腕 W1 到达 → 只有手腕，无法输出
- 关键点 L1 到达 → 输出 W1 + L1
- 手腕 W2 到达 → 输出 W2 + L1
- 关键点 L2 到达 → 输出 W2 + L2
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

# monotonic_ns()：单调时钟，返回纳秒数，基准点没有日期含义，常用于比较先后、计算同一时钟下的间隔
# time_ns()：自 Unix 纪元起的现实时间，单位纳秒，常用于记录日期时间、日志关联
from time import monotonic_ns, time_ns

# 导入 Any 类型注解，表示该位置允许任意类型
from typing import Any

from hand_tracking_sdk.models import (
    FingerName,
    HandLandmarks,
    HandSide,
    HeadPose,
    HeadPosePacket,
    JointName,
    LandmarksPacket,
    ParsedPacket,
    WristPacket,
    WristPose,
)

# 导入协议解析函数，把一行字符串转换为数据包对象
from hand_tracking_sdk.parser import parse_line


# * 手部帧的完整数据结构
@dataclass(frozen=True, slots=True)
class HandFrame:
    """由手腕与关键点数据包组装而成的单侧手部完整帧。

    :param side:
        此帧所属的手侧，左手还是右手
    :param frame_id:
        供下游中间件映射使用的帧标识符（例如 ROS2）
    :param wrist:
        本帧使用的手腕位姿对象
    :param landmarks:
        本帧使用的按顺序排列的 21 个手部关键点对象
    :param sequence_id:
        每只手独立维护的递增序号，每输出一帧递增一次
    :param recv_ts_ns:
        组装帧的单调时钟接收时间戳，取本帧两个组成部分接收时间戳的较大值
    :param recv_time_unix_ns:
        触发本次输出的传入操作对应的现实时间戳，以 Unix 纳秒表示
    :param source_ts_ns:
        上游发送端提供的源时间戳，可选；后面会说明选择规则
    :param source_frame_seq:
        上游源帧序号，可选的
    :param wrist_recv_ts_ns:
        本帧所含手腕数据的接收时间戳
    :param landmarks_recv_ts_ns:
        本帧所含关键点数据的接收时间戳
    """

    side: HandSide
    frame_id: str
    wrist: WristPose
    landmarks: HandLandmarks
    sequence_id: int
    recv_ts_ns: int
    recv_time_unix_ns: int | None
    source_ts_ns: int | None
    wrist_recv_ts_ns: int
    landmarks_recv_ts_ns: int
    source_frame_seq: int | None = None

    # 获取某个关节的位置 (x, y, z)
    def get_joint(self, joint: JointName | str) -> tuple[float, float, float]:
        """
        根据关节名称返回一个关键点三维坐标元组

        :param joint:
            要查询的关节，可以是 :class:`JointName` 或标准关节名称字符串。
        :returns:
            关节坐标的 ``(x, y, z)`` 元组。
        :raises ValueError:
            关节名称未知时抛出。
        """
        # 首先 self.landmarks 取得当前帧中的关键点对象，然后调用那个对象的 get_joint(joint)，最后返回结果
        return self.landmarks.get_joint(joint)

    def get_finger(
        self, finger: FingerName | str
    ) -> dict[JointName, tuple[float, float, float]]:
        """
        返回一个手指分组的全部关键点三维坐标

        :param finger:
            要查询的手指分组。
        :returns:
            所选手指分组的字典，将 :class:`JointName` 映射到
            对应的 ``(x, y, z)`` 坐标点。
        :raises ValueError:
            手指分组未知时抛出。
        """

        return self.landmarks.get_finger(finger)

    # ! 注意这里返回值使用 Any，因为不同字段的值类型不同：有字符串、整数、字典和 None
    def to_dict(self) -> dict[str, Any]:
        """
        将帧序列化为字段及其顺序固定、便于映射访问的字典

        :returns:
            适合适配层映射使用的字典表示。
        """
        return {
            "side": self.side.value,
            "frame_id": self.frame_id,
            "wrist": self.wrist.to_dict(),
            "landmarks": self.landmarks.to_dict(),
            "sequence_id": self.sequence_id,
            "recv_ts_ns": self.recv_ts_ns,
            "recv_time_unix_ns": self.recv_time_unix_ns,
            "source_ts_ns": self.source_ts_ns,
            "source_frame_seq": self.source_frame_seq,
            "wrist_recv_ts_ns": self.wrist_recv_ts_ns,
            "landmarks_recv_ts_ns": self.landmarks_recv_ts_ns,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> HandFrame:
        """
        从序列化的映射数据构造 class:HandFrame

        :param values:
            包含侧别、帧元数据和几何数据的映射
        :returns:
            解析得到的帧对象
        """
        return cls(
            side=HandSide(str(values["side"])),
            frame_id=str(values["frame_id"]),
            wrist=WristPose.from_dict(values["wrist"]),
            landmarks=HandLandmarks.from_dict(values["landmarks"]),
            sequence_id=int(values["sequence_id"]),
            recv_ts_ns=int(values["recv_ts_ns"]),
            recv_time_unix_ns=(
                None
                if values["recv_time_unix_ns"] is None
                else int(values["recv_time_unix_ns"])
            ),
            source_ts_ns=(
                None if values["source_ts_ns"] is None else int(values["source_ts_ns"])
            ),
            source_frame_seq=(
                None
                if values.get("source_frame_seq") is None
                else int(values["source_frame_seq"])
            ),
            wrist_recv_ts_ns=int(values["wrist_recv_ts_ns"]),
            landmarks_recv_ts_ns=int(values["landmarks_recv_ts_ns"]),
        )


# * 头部帧的完整数据结构
@dataclass(frozen=True, slots=True)
class HeadFrame:
    """
    具有统一元数据字段的头部位姿帧事件

    :param side:
        组装器输出时设置为 HandSide.HEAD
    :param frame_id:
        供下游中间件映射使用的头部帧标识符
    :param head:
        头部位姿数据
    :param sequence_id:
        头部帧的递增序号
    :param recv_ts_ns:
        输出帧的单调时钟接收时间戳
    :param recv_time_unix_ns:
        可选的现实时间戳，以 Unix 纳秒表示
    :param source_ts_ns:
        上游发送端提供的可选源时间戳
    :param source_frame_seq:
        可选的上游源帧序号
    """

    side: HandSide
    frame_id: str
    head: HeadPose
    sequence_id: int
    recv_ts_ns: int
    recv_time_unix_ns: int | None
    source_ts_ns: int | None
    source_frame_seq: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """
        将帧序列化为字段及其顺序固定、便于映射访问的字典
        """
        return {
            "side": self.side.value,
            "frame_id": self.frame_id,
            "head": self.head.to_dict(),
            "sequence_id": self.sequence_id,
            "recv_ts_ns": self.recv_ts_ns,
            "recv_time_unix_ns": self.recv_time_unix_ns,
            "source_ts_ns": self.source_ts_ns,
            "source_frame_seq": self.source_frame_seq,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> HeadFrame:
        """
        从序列化的映射数据构造 class:HeadFrame
        """
        return cls(
            side=HandSide(str(values["side"])),
            frame_id=str(values["frame_id"]),
            head=HeadPose.from_dict(values["head"]),
            sequence_id=int(values["sequence_id"]),
            recv_ts_ns=int(values["recv_ts_ns"]),
            recv_time_unix_ns=(
                None
                if values["recv_time_unix_ns"] is None
                else int(values["recv_time_unix_ns"])
            ),
            source_ts_ns=(
                None if values["source_ts_ns"] is None else int(values["source_ts_ns"])
            ),
            source_frame_seq=(
                None
                if values.get("source_frame_seq") is None
                else int(values["source_frame_seq"])
            ),
        )


# 内部状态：每只手的组装进度
# ! 这里没有 frozen=True，所以字段可以更新。原因是：帧对象用于交给外部读取，而组装状态需要随着每次收到数据不断变化
@dataclass(slots=True)
class _SideAssemblyState:
    """
    每只手的可变组装状态，记录已接收的数据以及上次输出所用的数据状态
    """

    wrist: WristPose | None = None  # 最新保存的手腕对象，尚未收到时为 None
    wrist_recv_ts_ns: int | None = None  # 该手腕对象的接收时间戳

    landmarks: HandLandmarks | None = None  # 最新保存的关键点对象
    landmarks_recv_ts_ns: int | None = None  # 该关键点对象的接收时间戳

    wrist_source_ts_ns: int | None = None  # 手腕的源时间戳
    landmarks_source_ts_ns: int | None = None  # 关键点的源时间戳

    wrist_source_frame_seq: int | None = None  # 手腕的源帧序号
    landmarks_source_frame_seq: int | None = None  # 关键点的源帧序号

    # ps 表示上次输出的 HandFrame 中，手腕数据对应的电脑端接收时间戳
    last_emitted_wrist_recv_ts_ns: int | None = None
    # ps 表示上次输出的 HandFrame 中，关键点数据对应的电脑端接收时间戳
    last_emitted_landmarks_recv_ts_ns: int | None = None
    # ps 表示下一次输出 HandFrame 时，应该分配的 SDK 帧序号
    next_sequence_id: int = 0


# 内部状态：头部的组装进度
@dataclass(slots=True)
class _HeadAssemblyState:
    """
    用于按需输出 HeadFrame 的可变头部组装状态
    """

    head: HeadPose | None = None  # 最新头部位姿

    head_recv_ts_ns: int | None = None  # 最新头部数据的接收时间戳

    head_source_ts_ns: int | None = None  # 头部源时间戳
    head_source_frame_seq: int | None = None  # 头部源帧序号

    last_emitted_head_recv_ts_ns: int | None = None  # 上次输出头部帧时使用的接收时间戳
    next_sequence_id: int = 0  # 下一个头部输出帧序号


# | 表示联合类型，组装器 push_packet 的返回类型：要么产出 HandFrame，要么产出 HeadFrame（或 None）
AssembledFrame = HandFrame | HeadFrame
""" 由 class:HandFrameAssembler 输出的帧事件 """


# * 核心：手部帧的组装器！
class HandFrameAssembler:
    """
    将收到并解析后的 HTS 数据包组装为完整帧，具体为：
    接收数据包
    ——> 确定时间戳
    ——> 更新对应缓存
    ——> 判断是否满足输出条件
    ——> 构造并返回帧

    输出规则：
    - 同一只手的手腕与关键点数据都存在后，才能输出手部帧；
    - 至少一种数据的接收时间戳推进时，才能再次输出新帧；
    - 比当前已保存同类数据更早的接收时间戳会被忽略；
    """

    def __init__(
        self,
        *,  # * 表示后面的参数只能使用关键字传入，如 HandFrameAssembler(include_head_frames=True)
        include_wall_time: bool = True,
        include_head_frames: bool = False,
        frame_id_by_side: Mapping[HandSide, str] | None = None,
    ) -> None:
        """
        创建帧组装器

        :param include_wall_time:
            若为 True 且调用方未提供现实时间戳，则使用 time.time_ns() 填充帧的 recv_time_unix_ns
        :param include_head_frames:
            是否输出头部帧，若为 True, 则为 Head pose 数据包输出 class:HeadFrame 事件
        :param frame_id_by_side:
            可选，一个字典，用来设置不同侧别输出的帧，分别使用什么名，并且不是逐帧递增的序号，是固定不变的
        """

        self._include_wall_time = include_wall_time
        self._include_head_frames = include_head_frames
        # 创建默认标识映射，三个键分别对应左手、右手、头部
        self._frame_id_by_side = {
            HandSide.LEFT: "hts_left_hand",
            HandSide.RIGHT: "hts_right_hand",
            HandSide.HEAD: "hts_head",
        }
        # 如果提供了自定义映射，就调用字典的 .update()
        # 例如 HandFrameAssembler(frame_id_by_side={HandSide.LEFT: "robot_left_target"})，表示只覆盖左手标识，右手和头部仍使用默认值
        if frame_id_by_side is not None:
            self._frame_id_by_side.update(frame_id_by_side)

        # 创建三份独立缓存，分别存放左手状态、右手状态和头部状态
        self._state: dict[HandSide, _SideAssemblyState] = {
            HandSide.LEFT: _SideAssemblyState(),
            HandSide.RIGHT: _SideAssemblyState(),
        }
        self._head_state = _HeadAssemblyState()

    def reset(self, side: HandSide | None = None) -> None:
        """
        重置组装器状态，可以指定重置某一侧，也可以省略参数重置全部

        :param side:
            可选的待重置侧别。省略时重置左右手及头部状态。
        """

        # case1 未指定侧别时，则重置全部三个状态，具体实现为 依次用新建的空状态替换左右手和头部状态，然后结束方法
        if side is None:
            self._state[HandSide.LEFT] = _SideAssemblyState()
            self._state[HandSide.RIGHT] = _SideAssemblyState()
            self._head_state = _HeadAssemblyState()
            return

        # case2 如果只指定头部，重置头部后结束
        if side == HandSide.HEAD:
            self._head_state = _HeadAssemblyState()
            return

        # 否则重置指定手侧
        self._state[side] = _SideAssemblyState()

    # * 接收一个已解析数据包
    def push_packet(
        self,
        packet: ParsedPacket,  # 已经解析好的数据包
        *,
        recv_ts_ns: int | None = None,  # 本次接收的单调时间戳
        recv_time_unix_ns: int | None = None,  # 本次接收的现实时间戳
        source_ts_ns: int | None = None,  # 调用方显式提供的源时间戳
    ) -> AssembledFrame | None:
        """
        传入一个已解析的数据包，并在条件满足时输出完整帧

        :param packet:
            已解析的手腕、关键点或头部位姿数据包
        :param recv_ts_ns:
            单调时钟接收时间戳，单位为纳秒。省略时使用 time.monotonic_ns() 生成
        :param recv_time_unix_ns:
            可选的 Unix 现实时间戳，单位为纳秒。省略且 include_wall_time=True 时，使用 time.time_ns() 生成
        :param source_ts_ns:
            上游发送端提供的可选源时间戳
        :returns:
            新组装的帧；数据不完整或未更新时返回 None
        """
        # 首先确定本次时间戳
        recv_ts_ns_value, recv_time_unix_ns_value = self._resolve_timestamps(
            recv_ts_ns=recv_ts_ns,
            recv_time_unix_ns=recv_time_unix_ns,
        )

        # case1 头部包处理
        if isinstance(packet, HeadPosePacket):
            # 如果没有启用头部输出，就结束本次处理
            if not self._include_head_frames:
                return None

            return self._emit_head_frame(
                packet=packet,
                recv_ts_ns=recv_ts_ns_value,
                recv_time_unix_ns=recv_time_unix_ns_value,
                source_ts_ns=source_ts_ns,
            )

        # case2 手腕包处理
        side_state = self._state[packet.side]
        if isinstance(packet, WristPacket):
            if (
                side_state.wrist_recv_ts_ns is not None
                and recv_ts_ns_value < side_state.wrist_recv_ts_ns
            ):
                return None

            side_state.wrist = packet.data
            side_state.wrist_recv_ts_ns = recv_ts_ns_value
            side_state.wrist_source_ts_ns = (
                packet.debug.source_ts_ns if packet.debug is not None else None
            )
            side_state.wrist_source_frame_seq = (
                packet.debug.source_frame_seq if packet.debug is not None else None
            )

        # case3 关键点包处理
        elif isinstance(packet, LandmarksPacket):
            if (
                side_state.landmarks_recv_ts_ns is not None
                and recv_ts_ns_value < side_state.landmarks_recv_ts_ns
            ):
                return None
            side_state.landmarks = packet.data
            side_state.landmarks_recv_ts_ns = recv_ts_ns_value
            side_state.landmarks_source_ts_ns = (
                packet.debug.source_ts_ns if packet.debug is not None else None
            )
            side_state.landmarks_source_frame_seq = (
                packet.debug.source_frame_seq if packet.debug is not None else None
            )

        # 缓存更新完成后，调用 _maybe_emit_frame() 判断是否可以输出
        return self._maybe_emit_frame(
            side=packet.side,
            recv_time_unix_ns=recv_time_unix_ns_value,
            source_ts_ns=source_ts_ns,
        )

    # 接收一行协议文本
    def push_line(
        self,
        line: str,
        *,
        recv_ts_ns: int | None = None,
        recv_time_unix_ns: int | None = None,
        source_ts_ns: int | None = None,
    ) -> AssembledFrame | None:
        """
        解析一行原始 HTS 数据，并将数据包传入组装器

        :param line:
            已完成 UTF-8 解码的一行原始 HTS CSV 文本，因为这个方法并没有调用 .decode()
        :param recv_ts_ns:
            单调时钟接收时间戳，单位为纳秒
        :param recv_time_unix_ns:
            可选的 Unix 现实时间戳，单位为纳秒
        :param source_ts_ns:
            上游发送端提供的可选源时间戳
        :returns:
            新组装的帧；数据不完整或未更新时返回 None
        """
        # 调用解析器，将协议文本转换成具体的数据包对象
        packet = parse_line(line)

        # 把解析结果交给刚才的 push_packet()，时间参数原样传递，再返回结果
        return self.push_packet(
            packet,
            recv_ts_ns=recv_ts_ns,
            recv_time_unix_ns=recv_time_unix_ns,
            source_ts_ns=source_ts_ns,
        )

    # ps 内部辅助方法：输出头部帧
    def _emit_head_frame(
        self,
        *,
        packet: HeadPosePacket,
        recv_ts_ns: int,
        recv_time_unix_ns: int | None,
        source_ts_ns: int | None,
    ) -> HeadFrame | None:
        """
        头部状态更新时输出 HeadFrame
        """

        # step1 忽略更旧的头部数据
        if (
            self._head_state.head_recv_ts_ns is not None
            and recv_ts_ns < self._head_state.head_recv_ts_ns
        ):
            return None

        # step2 更新缓存
        self._head_state.head = packet.data
        self._head_state.head_recv_ts_ns = recv_ts_ns
        self._head_state.head_source_ts_ns = (
            packet.debug.source_ts_ns if packet.debug is not None else None
        )
        self._head_state.head_source_frame_seq = (
            packet.debug.source_frame_seq if packet.debug is not None else None
        )

        # step3 检查是否已经输出过这个时间戳
        if (
            self._head_state.last_emitted_head_recv_ts_ns
            == self._head_state.head_recv_ts_ns
        ):
            return None

        # step4 分配输出序号
        sequence_id = self._head_state.next_sequence_id  # 将 "下一帧" 序号作为本帧序号
        self._head_state.next_sequence_id += 1
        self._head_state.last_emitted_head_recv_ts_ns = self._head_state.head_recv_ts_ns

        # step5 选择源时间戳
        resolved_source_ts_ns = source_ts_ns  # 优先使用调用方显式提供的值
        if resolved_source_ts_ns is None:  # 调用方未提供时，才使用包中携带的源时间戳
            resolved_source_ts_ns = self._head_state.head_source_ts_ns

        # step6 检查状态并构造对象
        if self._head_state.head is None or self._head_state.head_recv_ts_ns is None:
            return None

        return HeadFrame(
            side=HandSide.HEAD,
            frame_id=self._frame_id_by_side[HandSide.HEAD],
            head=self._head_state.head,
            sequence_id=sequence_id,
            recv_ts_ns=self._head_state.head_recv_ts_ns,
            recv_time_unix_ns=recv_time_unix_ns,
            source_ts_ns=resolved_source_ts_ns,
            source_frame_seq=self._head_state.head_source_frame_seq,
        )

    # ps 内部辅助方法：
    def _resolve_timestamps(
        self,
        *,
        recv_ts_ns: int | None,
        recv_time_unix_ns: int | None,
    ) -> tuple[int, int | None]:
        """
        确定本次传入数据包使用的接收时间戳

        :param recv_ts_ns:
            调用方提供的可选单调时钟时间戳
        :param recv_time_unix_ns:
            调用方提供的可选 Unix 现实时间戳
        :returns:
            (recv_ts_ns, recv_time_unix_ns)，即 (单调时间戳, 现实时间戳或 None)，其中缺省值按配置生成
        """

        recv_ts_ns_value = monotonic_ns() if recv_ts_ns is None else recv_ts_ns

        # 如果调用方提供了现实时间戳，直接返回它
        if recv_time_unix_ns is not None:
            return recv_ts_ns_value, recv_time_unix_ns

        # 没有显式现实时间，且启用了自动记录，就调用 time_ns()
        if self._include_wall_time:
            return recv_ts_ns_value, time_ns()

        # 没有提供，也没有启用自动生成，则现实时间为空
        return recv_ts_ns_value, None

    # ps 内部辅助方法：决定是否输出手部帧 --- 这是手部组装的核心方法
    def _maybe_emit_frame(
        self,
        *,
        side: HandSide,
        recv_time_unix_ns: int | None,
        source_ts_ns: int | None,
    ) -> HandFrame | None:
        """
        某只手的数据状态更新时，为该侧输出一帧

        :param side:
            本次尝试输出的目标手侧
        :param recv_time_unix_ns:
            本次操作对应的现实时间
        :param source_ts_ns:
            调用方可选的源时间戳覆盖值
        :returns:
            数据完整且有更新时返回新组装的帧，否则返回 None
        """
        # step1 取出状态，检查数据是否齐全
        side_state = self._state[side]  # 取得指定手侧的缓存
        if (
            side_state.wrist is None  # 有没有手腕数据？
            or side_state.wrist_recv_ts_ns is None  # 有没有手腕接收时间戳？
            or side_state.landmarks is None  # 有没有关键点数据？
            or side_state.landmarks_recv_ts_ns is None  # 有没有关键点接收时间戳？
        ):
            return None

        # step2 检查有没有新数据
        # 比较 上次输出使用的手腕时间戳 是否等于 当前缓存手腕时间戳
        has_new_wrist = (
            side_state.last_emitted_wrist_recv_ts_ns != side_state.wrist_recv_ts_ns
        )
        # 同样比较 上次输出使用的关键点时间戳 是否等于 当前缓存关键点时间戳
        has_new_landmarks = (
            side_state.last_emitted_landmarks_recv_ts_ns
            != side_state.landmarks_recv_ts_ns
        )
        # * 如果两者都没有更新的话，则不输出
        if not has_new_wrist and not has_new_landmarks:
            return None

        # step3 分配 SDK 输出序号
        sequence_id = side_state.next_sequence_id  # 先取得当前序号
        side_state.next_sequence_id += 1  # 再把下一序号加一

        # 记录本次输出用了哪两个接收时间戳，下一次会把新缓存与这两个值比较
        side_state.last_emitted_wrist_recv_ts_ns = side_state.wrist_recv_ts_ns
        side_state.last_emitted_landmarks_recv_ts_ns = side_state.landmarks_recv_ts_ns

        # step4 确定输出源时间戳
        resolved_source_ts_ns = source_ts_ns  # 优先采用调用方显式传入的源时间戳
        if resolved_source_ts_ns is None:  # 只有没提供时，才从两个缓存的源时间戳中选择
            source_ts_candidates = [
                ts
                for ts in (
                    side_state.wrist_source_ts_ns,
                    side_state.landmarks_source_ts_ns,
                )
                if ts is not None
            ]
            # 两包都有源时间戳 ——> 取较大值
            resolved_source_ts_ns = (
                max(source_ts_candidates) if source_ts_candidates else None
            )

        # step5 确定输出源帧序号
        source_frame_seq_candidates = [
            seq
            for seq in (
                side_state.wrist_source_frame_seq,
                side_state.landmarks_source_frame_seq,
            )
            if seq is not None
        ]
        # 有候选序号就取最大值，没有就用 None
        resolved_source_frame_seq = (
            max(source_frame_seq_candidates) if source_frame_seq_candidates else None
        )

        # step6 构造最终 HandFrame
        return HandFrame(
            side=side,
            frame_id=self._frame_id_by_side[side],
            wrist=side_state.wrist,
            landmarks=side_state.landmarks,
            sequence_id=sequence_id,
            recv_ts_ns=max(
                side_state.wrist_recv_ts_ns, side_state.landmarks_recv_ts_ns
            ),
            recv_time_unix_ns=recv_time_unix_ns,
            source_ts_ns=resolved_source_ts_ns,
            source_frame_seq=resolved_source_frame_seq,
            wrist_recv_ts_ns=side_state.wrist_recv_ts_ns,
            landmarks_recv_ts_ns=side_state.landmarks_recv_ts_ns,
        )
