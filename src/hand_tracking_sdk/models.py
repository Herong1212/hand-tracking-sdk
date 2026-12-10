"""
用于 HTS 遥测数据的带类型定义的数据包模型。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from hand_tracking_sdk._compat import StrEnum
from hand_tracking_sdk.constants import STREAMED_JOINT_NAMES


# 表示是哪只手
class HandSide(StrEnum):
    """
    跟踪对象的逻辑侧别，包含左手、右手和头部。
    """

    # 最需要区分的是成员名称和成员值：
    # HandSide.LEFT.name   # "LEFT"
    # HandSide.LEFT.value  # "Left"
    LEFT = "Left"
    RIGHT = "Right"
    HEAD = "Head"


# 表示数据包的类型
class PacketType(StrEnum):
    """
    HTS 发出的数据包类别。
    """

    WRIST = "wrist"
    LANDMARKS = "landmarks"
    POSE = "pose"


# 表示手部关节的名称
class JointName(StrEnum):
    """
    与 HTS 关键点顺序一致的标准关节名称。
    """

    WRIST = "Wrist"  # 手腕
    THUMB_METACARPAL = "ThumbMetacarpal"  # 拇指掌骨
    THUMB_PROXIMAL = "ThumbProximal"  # 拇指近节骨
    THUMB_DISTAL = "ThumbDistal"  # 拇指远节骨
    THUMB_TIP = "ThumbTip"  # 拇指指尖
    INDEX_PROXIMAL = "IndexProximal"  # 食指近节骨
    INDEX_INTERMEDIATE = "IndexIntermediate"  # 食指中节骨
    INDEX_DISTAL = "IndexDistal"  # 食指远节骨
    INDEX_TIP = "IndexTip"  # 食指指尖
    MIDDLE_PROXIMAL = "MiddleProximal"  # 中指近节骨
    MIDDLE_INTERMEDIATE = "MiddleIntermediate"  # 中指中节骨
    MIDDLE_DISTAL = "MiddleDistal"  # 中指远节骨
    MIDDLE_TIP = "MiddleTip"  # 中指指尖
    RING_PROXIMAL = "RingProximal"  # 无名指近节骨
    RING_INTERMEDIATE = "RingIntermediate"  # 无名指中节骨
    RING_DISTAL = "RingDistal"  # 无名指远节骨
    RING_TIP = "RingTip"  # 无名指指尖
    LITTLE_PROXIMAL = "LittleProximal"  # 小指近节骨
    LITTLE_INTERMEDIATE = "LittleIntermediate"  # 小指中节骨
    LITTLE_DISTAL = "LittleDistal"  # 小指远节骨
    LITTLE_TIP = "LittleTip"  # 小指指尖


# 表示手指的名称
class FingerName(StrEnum):
    """
    便捷查询方法支持的手指分组。
    """

    WRIST = "wrist"  # 手腕

    THUMB = "thumb"  # 拇指
    INDEX = "index"  # 食指
    MIDDLE = "middle"  # 中指
    RING = "ring"  # 无名指
    LITTLE = "little"  # 小指


# 定义一个名称到索引的字典
# enumerate(STREAMED_JOINT_NAMES)：为每个名称附上序号，从零开始，即
# (0, "Wrist")
# (1, "ThumbMetacarpal")
# (2, "ThumbProximal")
# ...
# (8, "IndexTip")
_JOINT_INDEX_BY_NAME: dict[str, int] = {
    name: index for index, name in enumerate(STREAMED_JOINT_NAMES)
}
# usage：_JOINT_INDEX_BY_NAME["IndexTip"]  # 8


# @ 表示使用装饰器，对紧接着定义的类进行处理
# 这里根据字段自动生成常用方法：__init__、__repr__、__eq__ 和 __hash__ 等
# frozen=True：禁止普通方式修改或删除实例字段，如 debug.source_frame_seq = 10 会报错！
# slots=True：用槽位保存字段，这些类的实例没有普通实例字典，通常能减少内存占用，也限制随意添加属性！
@dataclass(frozen=True, slots=True)
class PacketDebugInfo:
    """
    附加在单个流式数据包上的可选发送端的元数据。
    """

    # 下面两个是来自 Quest3端 的字段
    source_frame_seq: int | None = None  # 发送端提供的帧序号
    source_ts_ns: int | None = None  # 发送端提供的时间戳，ns 表示纳秒
    # 下面两个是来自 电脑端 的字段
    # sequence_id: int | None = None  # SDK 组装并输出帧时维护的序号
    # recv_ts_ns: int | None = None  # 接收时间戳，使用单调时钟


@dataclass(frozen=True, slots=True)
class WristPose:
    """
    手腕的笛卡尔坐标位置和表示朝向的四元数。
    """

    x: float
    y: float
    z: float
    qx: float
    qy: float
    qz: float
    qw: float

    # * 实例转字典
    def to_dict(self) -> dict[str, float]:
        """
        将手腕位姿序列化为便于映射访问的字典。

        :returns:
            字段及其顺序固定的字典，包含位置和四元数字段。
        """
        return {
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "qx": self.qx,
            "qy": self.qy,
            "qz": self.qz,
            "qw": self.qw,
        }

    # * 字典转实例
    # @classmethod 把方法定义为类方法，与普通实例方法的区别是：普通实例方法接收 self，类方法接收 cls
    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> WristPose:
        """
        从序列化的映射数据构造 class:WristPose

        :param values:
            包含 x, y, z, qx, qy, qz, qw 的映射。
        :returns:
            解析得到的手腕位姿实例。
        """

        # 使用 cls 的好处是：如果子类继承并调用这个方法，cls 可以指向那个子类
        return cls(
            x=float(values["x"]),
            y=float(values["y"]),
            z=float(values["z"]),
            qx=float(values["qx"]),
            qy=float(values["qy"]),
            qz=float(values["qz"]),
            qw=float(values["qw"]),
        )


@dataclass(frozen=True, slots=True)
class HeadPose:
    """
    头部的笛卡尔坐标位置和表示朝向的四元数。
    """

    x: float
    y: float
    z: float
    qx: float
    qy: float
    qz: float
    qw: float

    def to_dict(self) -> dict[str, float]:
        """
        将头部位姿序列化为便于映射访问的字典。
        """

        return {
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "qx": self.qx,
            "qy": self.qy,
            "qz": self.qz,
            "qw": self.qw,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> HeadPose:
        """
        从序列化的映射数据构造 class:HeadPose
        """

        return cls(
            x=float(values["x"]),
            y=float(values["y"]),
            z=float(values["z"]),
            qx=float(values["qx"]),
            qy=float(values["qy"]),
            qz=float(values["qz"]),
            qw=float(values["qw"]),
        )


@dataclass(frozen=True, slots=True)
class HandLandmarks:
    """
    按顺序保存的 21 个手部关键点，每个点表示为 (x, y, z)。
    """

    # 从内向外理解：tuple[float, float, float] 表示表示一个三维坐标 (0.1, 0.2, 0.3)；
    # 外层：tuple[某种元素类型, ...]，表示由这种元素组成的变长元组；
    # 合起来就是👇
    # points = (
    #     (x0, y0, z0),
    #     (x1, y1, z1),
    #     (x2, y2, z2),
    #     ...
    # )
    # ! 这里类型注解中的 ... 表示长度不固定，不是要求真的放入一个省略号对象
    points: tuple[tuple[float, float, float], ...]

    # * 按名称查询一个点
    def get_joint(self, joint: JointName | str) -> tuple[float, float, float]:
        """
        根据名称返回一个关节的坐标点。

        :param joint:
            要查询的关节，可以是 class:JointName 或标准关节名称字符串（例如 "IndexTip"）
        :returns:
            关节三维坐标的 (x, y, z) 元组
        :raises ValueError:
            关节名称未知时抛出
        """
        # ! 注意这里并没有做大小写转换，所以是区分大小写的！frame.get_joint("indextip") != frame.get_joint("IndexTip")
        # isinstance(joint, JointName)：检查 joint 是否为 JointName 的实例。如果传入 JointName.INDEX_TIP，就取 joint.value；如果传入 "IndexTip"，就直接使用原字符串
        joint_name = joint.value if isinstance(joint, JointName) else joint
        # 上面这句等价于下面👇
        # if isinstance(joint, JointName):
        #     joint_name = joint.value
        # else:
        #     joint_name = joint

        index = _JOINT_INDEX_BY_NAME.get(joint_name)
        if index is None:
            raise ValueError(f"Unknown joint name: {joint_name!r}")

        # ps 从当前实例的 points 中取出指定索引的坐标并返回
        return self.points[index]

    # * 查询整根手指
    def get_finger(
        self,
        finger: FingerName | str,
    ) -> dict[JointName, tuple[float, float, float]]:
        """
        返回一个手指分组的全部关节坐标点。

        :param finger:
            要查询的手指分组。接受 class:FingerName 或以下名称之一: wrist、thumb、index、middle、ring、little
        :returns:
            所选手指分组的字典，将 :class:JointName 映射到对应的 (x, y, z) 坐标点，即：
            {
                JointName.INDEX_PROXIMAL: (x, y, z),
                JointName.INDEX_INTERMEDIATE: (x, y, z),
                JointName.INDEX_DISTAL: (x, y, z),
                JointName.INDEX_TIP: (x, y, z),
            }
        :raises ValueError:
            手指分组未知时抛出

        使用示例：
            index_points = frame.get_finger("index")
            # 返回 dict[JointName, tuple[float, float, float]]:
            # {
            #   JointName.INDEX_PROXIMAL: (x, y, z),
            #   JointName.INDEX_INTERMEDIATE: (x, y, z),
            #   JointName.INDEX_DISTAL: (x, y, z),
            #   JointName.INDEX_TIP: (x, y, z),
            # }
        """
        # ! 注意这里做了大小写转换，所以 frame.get_finger("INDEX") == frame.get_finger("Index")
        finger_name = finger.value if isinstance(finger, FingerName) else finger.lower()
        # if isinstance(finger,FingerName):
        #     finger_name = finger.value
        # else:
        #     finger_name = finger.lower()

        # 手腕单独处理（只有一个点）
        if finger_name == FingerName.WRIST.value:
            # 创建一个只有一个键值对的字典：{JointName.WRIST: 手腕坐标}
            return {JointName.WRIST: self.get_joint(JointName.WRIST)}

        # 其他手指按"前缀"匹配
        prefixes = {
            FingerName.THUMB.value: "Thumb",
            FingerName.INDEX.value: "Index",
            FingerName.MIDDLE.value: "Middle",
            FingerName.RING.value: "Ring",
            FingerName.LITTLE.value: "Little",
        }
        prefix = prefixes.get(finger_name)
        if prefix is None:
            raise ValueError(f"Unknown finger name: {finger_name!r}")

        result: dict[JointName, tuple[float, float, float]] = {}
        for joint in JointName:
            if joint is JointName.WRIST:
                continue
            if joint.value.startswith(prefix):
                result[joint] = self.get_joint(joint)

        return result

    # ps 关键点对象转字典
    def to_dict(self) -> dict[str, list[list[float]]]:
        """
        将关键点序列化为便于映射访问的字典。

        :returns:
            包含有序 ``points`` 列表的字典。
        """

        # coordinate_lists = []
        # for x, y, z in self.points:
        #     coordinate_lists.append([x, y, z])
        # return {"points": coordinate_lists}
        # 等价于下面的最后一句👇
        return {"points": [[x, y, z] for x, y, z in self.points]}

    # ps 字典转关键点对象
    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> HandLandmarks:
        """
        从序列化的映射数据构造 :class:HandLandmarks

        :param values:
            包含 points 的映射，该字段以嵌套列表保存坐标。
        :returns:
            解析得到的关键点实例，保留原有点的顺序。
        """
        raw_points = values["points"]
        parsed_points = tuple(
            (float(point[0]), float(point[1]), float(point[2])) for point in raw_points
        )
        return cls(points=parsed_points)


@dataclass(frozen=True, slots=True)
class WristPacket:
    """
    解析后的单侧手腕数据包。
    """

    side: HandSide  # 数据属于哪一侧，例如 HandSide.LEFT
    kind: PacketType  # 数据类别，手腕包通常使用 PacketType.WRIST
    data: WristPose  # 具体数据，是一个 WristPose 实例
    debug: PacketDebugInfo | None = None  # 可选调试信息，默认没有


@dataclass(frozen=True, slots=True)
class LandmarksPacket:
    """
    解析后的单侧手部关键点数据包。
    """

    side: HandSide
    kind: PacketType
    data: HandLandmarks
    debug: PacketDebugInfo | None = None


# 注意：头部姿态数据包，包含用户的头部在 3D 空间中的位置和朝向信息
@dataclass(frozen=True, slots=True)
class HeadPosePacket:
    """
    解析后的头部位姿数据包。
    """

    side: HandSide
    kind: PacketType
    data: HeadPose
    debug: PacketDebugInfo | None = None


ParsedPacket = WristPacket | LandmarksPacket | HeadPosePacket
