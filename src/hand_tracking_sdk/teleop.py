"""
可复用的手部到机器人遥操作映射逻辑。

本模块提供与仿真器无关的工具，用于将手部跟踪数据映射为机械臂目标。
无论下游使用哪种仿真后端 (MuJoCo、Isaac 等)，捏合距离的计算和夹爪控制值的映射方式都相同。
"""

# 启用延迟求值的类型注解机制，避免在定义函数或类时立即解析类型注解中的表达式，也便于使用尚未定义的类型名称
from __future__ import annotations

# 导入标准库数学模块
import math

# 导入序列抽象类型
from collections.abc import Sequence

# 导入数据类装饰器，用来为主要存储数据的类自动生成常用方法
from dataclasses import dataclass

from hand_tracking_sdk.frame import HandFrame
from hand_tracking_sdk.models import JointName


# frozen=True：创建对象后，普通的属性赋值和删除会被禁止，如 config.open_dist = 0.10 会失败！但可以初始化时自定义参数：config = GripConfig(open_dist=0.10)
# slots=True：为字段生成槽位，此类的实例不使用普通实例字典保存属性，通常能减少内存开销
@dataclass(frozen=True, slots=True)
class GripConfig:
    """
    捏合距离到夹爪控制值的映射参数。

    :param open_dist:
        夹爪完全张开时对应的捏合距离，单位为米。
    :param close_dist:
        夹爪完全闭合时对应的捏合距离，单位为米。
    :param ctrl_min:
        夹爪完全闭合时的执行器控制值。
    :param ctrl_max:
        夹爪完全张开时的执行器控制值。
    """

    open_dist: float = 0.06  # 捏合距离达到 0.06 米，即 6 厘米时，夹爪全开
    close_dist: float = 0.02  # 捏合距离降低到 0.02 米，即 2 厘米时，夹爪全闭
    ctrl_min: float = 0.002  # 全闭状态对应的控制值
    ctrl_max: float = 0.037  # 全开状态对应的控制值


@dataclass(frozen=True, slots=True)
class ArmTarget:
    """
    从手部帧提取的机械臂末端执行器目标。

    :param position:
        右手坐标系中的末端执行器目标位置 ``(x, y, z)``。
    :param orientation:
        末端执行器目标朝向的四元数 ``(qw, qx, qy, qz)``。
    :param grip:
        由捏合距离映射得到的夹爪执行器控制值。
    """

    # 以下三个字段均无默认值，所以正常构造时需要全部提供：target = ArmTarget(position=(1.0, 2.0, 3.0), orientation=(1.0, 0.0, 0.0, 0.0), grip=0.02)
    position: tuple[float, float, float]
    orientation: tuple[float, float, float, float]
    grip: float


# 创建一个使用默认参数的 GripConfig 实例
# ps 名称有两个约定：开头的 _ 表示模块内部使用，全大写表示它被当作常量使用
_DEFAULT_GRIP_CONFIG = GripConfig()


# * 计算「拇指尖」和「食指尖」之间的直线距离（欧氏距离）
def pinch_distance(frame: HandFrame) -> float:
    """
    计算拇指尖与食指尖之间的欧氏距离。

    :param frame:
        包含关键点数据的手部帧。
    :returns:
        距离，单位与关键点坐标的单位相同。
    """
    thumb = frame.get_joint(JointName.THUMB_TIP)  # 读取拇指尖坐标
    index = frame.get_joint(JointName.INDEX_TIP)  # 读取食指尖坐标

    # 返回计算出的三维欧氏距离 d=sqrt{ (x_t-x_i)^2 + (y_t-y_i)^2 + (z_t-z_i)^2} )
    # zip(thumb, index, strict=True)：将两个坐标按对应位置配对，如 (thumb[0], index[0])、(thumb[1], index[1])、(thumb[2], index[2])
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(thumb, index, strict=True)))


# * 将捏合距离线性映射为夹爪控制值
# 把上面的 "捏合距离" 线性映射成一个 [ctrl_min, ctrl_max] 之间的控制值，喂给机器人夹爪
def grip_value(frame: HandFrame, config: GripConfig = _DEFAULT_GRIP_CONFIG) -> float:
    """
    将捏合距离映射为夹爪执行器控制值。

    :param frame:
        包含关键点数据的手部帧。
    :param config:
        夹爪控制值的映射参数。
    :returns:
        位于 ``[config.ctrl_min, config.ctrl_max]`` 区间内的执行器控制值。
    """

    # 先获取当前拇指尖到食指尖的距离
    dist = pinch_distance(frame)

    # 计算张开比例 t
    # 使用 max() 限制下界：比例低于 0.0 时，取 0.0
    t = max(
        0.0,
        # 使用 min() 限制上界：若比例超过 1.0 时，取 1.0
        min(1.0, (dist - config.close_dist) / (config.open_dist - config.close_dist)),
    )

    # 把比例映射到控制值区间
    # ? 这里不太懂！
    # t 虽然已经代表夹爪的开合比例了，但机器人控制接口需要的可能是“夹爪应该移动到哪个位置”，所以还要把比例转换成具体控制值。
    # 可以类比音量：t = 0.5 表示“开到一半”，如果设备的音量范围是 0～100，就需要把它转换成 50；
    # 这里也是一样，只是控制范围是 0.002～0.037；计算公式为：目标值 = 起始控制值 + 开合比例 × 控制值的总跨度
    return config.ctrl_min + t * (config.ctrl_max - config.ctrl_min)


# * 将 手腕位置 + 朝向 + 夹爪抓握值 ——> 机械臂末端执行器目标
# 把「手腕位置 + 手腕朝向 + 抓握值」打包成一个 ArmTarget，给机械臂末端用
def extract_arm_target(
    frame: HandFrame,
    grip_config: GripConfig = _DEFAULT_GRIP_CONFIG,
) -> ArmTarget:
    """
    从手部帧提取机械臂末端执行器的目标位姿和夹爪控制值。

    :param frame:
        手部帧（应已完成坐标转换，使用右手坐标系）。
    :param grip_config:
        夹爪控制值的映射参数。
    :returns:
        包含位置、朝向和夹爪控制值的机械臂目标。
    """
    # 把手腕位姿对象保存为局部变量 w
    # 这是获取对象引用，不是复制一个新的 WristPose。后面用 w.x 代替较长的 frame.wrist.x
    w = frame.wrist

    # ⚠️ 注意一个细节：orientation=(w.qw, w.qx, w.qy, w.qz)，顺序是 (w, x, y, z)，而 WristPose 里存的是 (qx, qy, qz, qw)，顺序是 x, y, z, w。这里故意交换了顺序 —— 因为不同的机器人库对四元数顺序要求不同，ArmTarget 用的是 (w, x, y, z) 约定
    return ArmTarget(
        position=(w.x, w.y, w.z),  # 手腕位置 = 末端位置
        orientation=(w.qw, w.qx, w.qy, w.qz),  # 手腕朝向 = 末端朝向（注意顺序！）
        grip=grip_value(frame, grip_config),  # 抓握值
    )


# ---------------------------------------------------------------------------
# 手指弯曲角度
# ---------------------------------------------------------------------------

# 每根手指的关键点链：每条链都是从根部到指尖排列的关节序列。
# 每个内部关节的角度，是沿链进入该关节和离开该关节的两个骨段向量之间的夹角。
# ! key 是字符串，即手指名称。value 是由 JointName 元素组成的变长元组。
_FINGER_CHAINS: dict[str, tuple[JointName, ...]] = {
    "thumb": (
        JointName.WRIST,  # 手腕
        JointName.THUMB_METACARPAL,  # 掌骨
        JointName.THUMB_PROXIMAL,  # 近节
        JointName.THUMB_DISTAL,  # 远节
        JointName.THUMB_TIP,  # 指尖
    ),
    "index": (
        JointName.WRIST,  # 手腕
        JointName.INDEX_PROXIMAL,  # 近节
        JointName.INDEX_INTERMEDIATE,  # 中节
        JointName.INDEX_DISTAL,  # 远节
        JointName.INDEX_TIP,  # 指尖
    ),
    "middle": (
        JointName.WRIST,
        JointName.MIDDLE_PROXIMAL,
        JointName.MIDDLE_INTERMEDIATE,
        JointName.MIDDLE_DISTAL,
        JointName.MIDDLE_TIP,
    ),
    "ring": (
        JointName.WRIST,
        JointName.RING_PROXIMAL,
        JointName.RING_INTERMEDIATE,
        JointName.RING_DISTAL,
        JointName.RING_TIP,
    ),
    "little": (
        JointName.WRIST,
        JointName.LITTLE_PROXIMAL,
        JointName.LITTLE_INTERMEDIATE,
        JointName.LITTLE_DISTAL,
        JointName.LITTLE_TIP,
    ),
}


# 内部辅助函数：向量相减
def _vec_sub(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


# 内部辅助函数：根据点积公式，计算两个向量之间的夹角
def _angle_between(
    u: tuple[float, float, float],
    v: tuple[float, float, float],
) -> float:
    """
    计算两个三维向量之间的夹角，单位为弧度。
    """
    dot = u[0] * v[0] + u[1] * v[1] + u[2] * v[2]  # 计算点积，结果是一个标量值
    len_u = math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)  # 计算向量 u 的长度
    len_v = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)  # 计算向量 v 的长度
    denom = len_u * len_v  # 计算公式中的分母
    # 检查长度乘积是否等于零，防止除零
    if denom == 0.0:
        return 0.0

    # 限制数值范围，避免浮点误差导致反余弦计算超出定义域
    # dot/denom = cos(theta)，然后使用 min 限制上限为 1.0，再用 max 限制下限为 -1.0，最后求 反余弦 得到 theta
    return math.acos(max(-1.0, min(1.0, dot / denom)))


# * 将 手指弯曲 ——> 手指关节角度
def finger_curl_angles(
    frame: HandFrame,
    fingers: Sequence[str] | None = None,
) -> dict[str, tuple[float, ...]]:
    """
    沿每根手指的关键点链计算关节处的弯曲角度。

    1、对于包含 N 个关节的链，函数返回 N - 2 个角度（每个内部关节一个）。
    2、每个角度都是沿链进入该关节和离开该关节的两个骨段向量之间的夹角，单位为弧度。
    3、伸直的手指对应接近 0 的角度；完全弯曲的手指对应较大的角度（最大为 π）。
    4、默认计算全部五根手指。

    :param frame:
        包含关键点数据的手部帧
    :param fingers:
        要计算的手指名称子集（默认计算全部五根手指）。
        有效名称："thumb"、"index"、"middle"、"ring"`、"little".
    :returns:
        将手指名称映射到角度元组的字典，角度单位为弧度。如：
        {
            "thumb": (0.0, 1.5708, 0.0)
            "index": (0.0, 1.5708, 1.5708)
            ......
        }

    usage:
        finger_curl_angles(frame)                     # 全部手指
        finger_curl_angles(frame, ["index"])          # 仅食指
        finger_curl_angles(frame, ("thumb", "index")) # 拇指和食指
    """

    # 让局部变量 chains 引用预定义字典
    chains = _FINGER_CHAINS
    if fingers is not None:
        chains = {k: v for k, v in chains.items() if k in fingers}

    # 创建一个空结果字典，并给出类型注解
    result: dict[str, tuple[float, ...]] = {}

    # 遍历需要计算的每根手指
    # 例如处理食指时：
    # name = "index"
    # chain = (
    #     JointName.WRIST,
    #     JointName.INDEX_PROXIMAL,
    #     JointName.INDEX_INTERMEDIATE,
    #     JointName.INDEX_DISTAL,
    #     JointName.INDEX_TIP,
    # )
    for name, chain in chains.items():
        positions = [frame.get_joint(j) for j in chain]
        angles: list[float] = []

        # len(positions) 是关键点数量
        for i in range(1, len(positions) - 1):
            incoming = _vec_sub(positions[i], positions[i - 1])  # 进来的那段骨头
            outgoing = _vec_sub(positions[i + 1], positions[i])  # 出去的那段骨头
            angles.append(_angle_between(incoming, outgoing))  # 两段的夹角
        result[name] = tuple(angles)

    return result
