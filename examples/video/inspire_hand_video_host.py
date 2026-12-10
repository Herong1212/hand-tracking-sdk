"""Run Inspire Hand bimanual video host with vector retargeting.

Maps Quest hand tracking to two Inspire dexterous hands using
``MujocoVectorRetargeter`` for finger pose optimization.

Usage::

    uv run examples/video/inspire_hand_video_host.py --mocap-tcp-port 5555
    uv run examples/video/inspire_hand_video_host.py --preset 1080p --perf
"""

# 推迟求值类型标注，避免在定义函数时立即解析标注中的类型。
from __future__ import annotations

import argparse
import asyncio
import os
from typing import Any

# as 为模块起别名，后续用 np 访问 NumPy 的数组和矩阵运算。
import numpy as np
from _common import build_base_parser, run_mujoco_host
from _retarget import MujocoVectorRetargeter, default_tasks
from _tracking import RelativeHeadCamera, RelativeWristTracker

from hand_tracking_sdk.convert import (
    unity_left_to_rfu_position,
    unity_left_to_rfu_rotation_matrix,
)
from hand_tracking_sdk.frame import HandFrame, HeadFrame
from hand_tracking_sdk.models import JointName

# __file__ 是当前脚本的路径；从脚本所在目录拼接场景 XML 路径。
# 名称前的单下划线表示内部使用，是约定，不是访问权限限制。
_DEFAULT_MODEL = os.path.join(
    os.path.dirname(__file__), "assets", "inspire", "scene_bimanual.xml"
)

# 分别声明左右手的机器人关节名称、参考点 site 和执行器映射
# 左右手共用一套处理逻辑，通过配置指定各自的模型对象名称。
# dict[str, dict[str, Any]]：外层键是字符串，值是另一个字典；Any 允许不同值类型。
# frame_key 对应 latest 中的数据键；base_actuators 是三个平移执行器的名称元组。
# ball_joint 指手腕球关节；finger_joints 是参与优化的关节名称列表。
# site_by_joint 把人体关节点枚举映射到模型中的 site（定位参考点）。
_SIDE_CONFIG: dict[str, dict[str, Any]] = {
    "left": {
        "frame_key": "Left",
        "base_actuators": (
            "left_pos_x_position",
            "left_pos_y_position",
            "left_pos_z_position",
        ),
        "ball_joint": "left_rot",
        "finger_joints": [
            "left_thumb_proximal_yaw_joint",
            "left_thumb_proximal_pitch_joint",
            "left_thumb_intermediate_joint",
            "left_thumb_distal_joint",
            "left_index_proximal_joint",
            "left_index_intermediate_joint",
            "left_middle_proximal_joint",
            "left_middle_intermediate_joint",
            "left_ring_proximal_joint",
            "left_ring_intermediate_joint",
            "left_pinky_proximal_joint",
            "left_pinky_intermediate_joint",
        ],
        "site_by_joint": {
            JointName.WRIST: "left_palm",
            JointName.THUMB_TIP: "left_thumb_tip",
            JointName.INDEX_TIP: "left_index_tip",
            JointName.MIDDLE_TIP: "left_middle_tip",
            JointName.RING_TIP: "left_ring_tip",
            JointName.LITTLE_TIP: "left_pinky_tip",
        },
    },
    "right": {
        "frame_key": "Right",
        "base_actuators": (
            "right_pos_x_position",
            "right_pos_y_position",
            "right_pos_z_position",
        ),
        "ball_joint": "right_rot",
        "finger_joints": [
            "right_thumb_proximal_yaw_joint",
            "right_thumb_proximal_pitch_joint",
            "right_thumb_intermediate_joint",
            "right_thumb_distal_joint",
            "right_index_proximal_joint",
            "right_index_intermediate_joint",
            "right_middle_proximal_joint",
            "right_middle_intermediate_joint",
            "right_ring_proximal_joint",
            "right_ring_intermediate_joint",
            "right_pinky_proximal_joint",
            "right_pinky_intermediate_joint",
        ],
        "site_by_joint": {
            JointName.WRIST: "right_palm",
            JointName.THUMB_TIP: "right_thumb_tip",
            JointName.INDEX_TIP: "right_index_tip",
            JointName.MIDDLE_TIP: "right_middle_tip",
            JointName.RING_TIP: "right_ring_tip",
            JointName.LITTLE_TIP: "right_pinky_tip",
        },
    },
}


# -> argparse.Namespace 表示返回值类型；类型标注本身不会强制检查运行时类型。
def _parse_args() -> argparse.Namespace:
    # 先获取公共参数解析器，再追加本示例独有的参数。
    parser = build_base_parser(
        "Host video service (Inspire vector retarget).",
        mujoco=True,
        default_mj_model=_DEFAULT_MODEL,
        default_mj_camera="overview",
        default_preset="720p",
        default_mocap_port=5555,
    )

    # type=int/float 传入转换函数；default 指定未提供该选项时采用的值。
    # GN 是高斯—牛顿优化；这里配置每帧最多迭代次数。
    parser.add_argument(
        "--retarget-iters", type=int, default=5, help="GN iterations per frame."
    )
    # 1e-3 是科学计数法，等于 0.001；阻尼有助于稳定求解。
    parser.add_argument(
        "--retarget-damping", type=float, default=1e-3, help="LM damping value."
    )
    # 每次迭代采用的更新步长比例。
    parser.add_argument(
        "--retarget-step", type=float, default=0.75, help="GN step size."
    )
    # 关节更新量足够小时提前结束迭代，tol 表示这一阈值。
    parser.add_argument(
        "--retarget-tol", type=float, default=1e-4, help="Early-stop dq norm."
    )
    # 正则项让本次解接近上一次的关节解，减小姿态突变。
    parser.add_argument(
        "--retarget-posture-weight",
        type=float,
        default=1e-2,
        help="Regularization weight toward previous joint solution.",
    )
    # 平滑系数越大越偏向新目标，越小越偏向上一时刻的平滑结果。
    parser.add_argument(
        "--motion-smoothing",
        type=float,
        default=0.75,
        help="Exponential smoothing alpha for wrist pose targets (0-1).",
    )

    # 默认读取命令行参数；--retarget-iters 会变成 args.retarget_iters 属性。
    return parser.parse_args()


# 工厂函数：创建并返回 pre_step 回调，此处不立即执行仿真更新。
def _build_pre_step(
    # | 表示联合类型：字典中的值可以是手部帧或头部帧
    latest: dict[str, HandFrame | HeadFrame],
    *,
    camera_name: str,
    max_iters: int,
    damping: float,
    step_size: float,
    tol: float,
    posture_weight: float,
    motion_smoothing: float,
) -> Any:
    # 闭包保存状态：外层返回后，内层函数仍能访问这个字典及 latest、配置参数。
    # 修改字典内容没有重新绑定 state 变量，所以不需要 nonlocal。
    state: dict[str, Any] = {}

    # * 每次仿真步进前更新状态
    # 嵌套函数：model 提供模型结构信息，data 保存当前仿真状态和控制量
    def pre_step(model: Any, data: Any) -> None:
        # 在实际调用回调时才导入可选的 MuJoCo 依赖。
        import mujoco

        # step1 首次调用时初始化
        # 空字典的布尔值为 False；正常初始化完成后，后续调用跳过这个分支。
        if not state:
            # 若存在 home 关键帧，就恢复该初始姿态。
            try:
                key_id = model.key("home").id
                mujoco.mj_resetDataKeyframe(model, data, key_id)
            except Exception:
                # pass 是空语句；这里忽略异常，沿用当前状态继续初始化。
                pass
            # 根据当前状态更新派生量，例如各个参考点的世界坐标。
            mujoco.mj_forward(model, data)

            # 头部跟踪器：把相对首次头部姿态的平移和旋转应用到相机。
            cam_id = model.camera(camera_name).id
            # 绕 Y 轴旋转 180°，用于对齐坐标转换后的头部和模型朝向。
            flip_y_180 = np.array([[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]])
            state["head_tracker"] = RelativeHeadCamera(
                model,
                cam_id,
                # 传递函数对象（没有括号），由跟踪器在需要转换坐标时调用。
                position_transform=unity_left_to_rfu_position,
                rotation_matrix_transform=unity_left_to_rfu_rotation_matrix,
                track_position=True,
                head_rot_correction=flip_y_180,
            )

            side_state: dict[str, Any] = {}
            # items() 产生键值对；side、cfg 分别解包为侧别字符串和该侧配置。
            for side, cfg in _SIDE_CONFIG.items():
                # 列表推导式：逐个按名称查找执行器，收集其整数 ID。
                base_ids = [model.actuator(name).id for name in cfg["base_actuators"]]
                # ctrl 保存执行器控制量；这里取三个位置执行器的初始目标位置。
                home_pos = np.array(
                    [
                        data.ctrl[base_ids[0]],
                        data.ctrl[base_ids[1]],
                        data.ctrl[base_ids[2]],
                    ]
                )
                # None 表示不提供 basis，改用显式转换函数；np.eye(3) 是 3×3 单位矩阵。
                wrist_tracker = RelativeWristTracker(
                    None,
                    home_pos,
                    np.eye(3),
                    position_transform=unity_left_to_rfu_position,
                    rotation_matrix_transform=unity_left_to_rfu_rotation_matrix,
                )

                finger_actuator_ids = []
                for jname in cfg["finger_joints"]:
                    # f-string 将表达式插入字符串；removesuffix 仅移除匹配的末尾后缀。
                    aname = f"{jname.removesuffix('_joint')}_position"
                    finger_actuator_ids.append(model.actuator(aname).id)

                # 每只手各建一个重定向器：通过匹配关节点之间的向量优化手指关节角。
                retargeter = MujocoVectorRetargeter(
                    model,
                    joint_names=cfg["finger_joints"],
                    site_by_joint=cfg["site_by_joint"],
                    tasks=default_tasks(),
                    position_transform=unity_left_to_rfu_position,
                    rotation_matrix_transform=unity_left_to_rfu_rotation_matrix,
                    damping=damping,
                    step_size=step_size,
                    max_iters=max_iters,
                    tol=tol,
                    posture_weight=posture_weight,
                    auto_scale=True,
                )
                # 关节 ID 与状态数组下标不同；此表给出该关节在 qpos 中的起始下标。
                ball_qpos_adr = int(
                    model.jnt_qposadr[model.joint(cfg["ball_joint"]).id]
                )

                # 缓存模型索引、跟踪器和优化器，避免每一步重新创建。
                # 球关节在 qpos 中占 4 个四元数分量，在 qvel 中占 3 个角速度分量。
                side_state[side] = {
                    "frame_key": cfg["frame_key"],
                    "base_ids": base_ids,
                    "wrist_tracker": wrist_tracker,
                    "finger_actuator_ids": np.array(
                        finger_actuator_ids, dtype=np.int32
                    ),
                    "retargeter": retargeter,
                    "ball_qpos_adr": ball_qpos_adr,
                    "ball_dof_adr": int(
                        model.jnt_dofadr[model.joint(cfg["ball_joint"]).id]
                    ),
                    "smoothed_pos": None,
                    "smoothed_rot": None,
                }

            state["sides"] = side_state

        # step2 更新头部
        # get() 在键不存在时返回 None；isinstance 检查是否是指定类型的实例。
        head = latest.get("Head")
        if isinstance(head, HeadFrame):
            state["head_tracker"].update(head, model)

        # 更新双手；_side 前的下划线提示此变量在循环体中未使用。
        for _side, s in state["sides"].items():
            # step3 计算并平滑手腕目标
            frame = latest.get(s["frame_key"])
            if not isinstance(frame, HandFrame):
                # 缺少有效手部帧时跳过这一只手，继续处理下一只。
                continue

            # 解包返回值：三维位置和 3×3 旋转矩阵。
            target_pos, target_rot = s["wrist_tracker"].update(frame.wrist)
            # clip 将系数限制在 [0, 1]，float 转为 Python 浮点数。
            alpha = float(np.clip(motion_smoothing, 0.0, 1.0))
            # is None 检查是否尚未初始化；copy() 创建独立数组，避免共享原数组内容。
            if s["smoothed_pos"] is None:
                s["smoothed_pos"] = target_pos.copy()
                s["smoothed_rot"] = target_rot.copy()
            else:
                # 指数平滑：新结果 = (1-alpha) × 旧结果 + alpha × 当前目标。
                s["smoothed_pos"] = (1.0 - alpha) * s[
                    "smoothed_pos"
                ] + alpha * target_pos
                # 旋转矩阵线性混合后通常不再正交，使用奇异值分解恢复正交性。
                # u, _, vh 是解包赋值；_ 表示不用奇异值；@ 表示矩阵乘法。
                rot_blend = (1.0 - alpha) * s["smoothed_rot"] + alpha * target_rot
                u, _, vh = np.linalg.svd(rot_blend)
                s["smoothed_rot"] = u @ vh

            # step4 写入手腕位置与朝向
            base_ids = s["base_ids"]
            data.ctrl[base_ids[0]] = s["smoothed_pos"][0]
            data.ctrl[base_ids[1]] = s["smoothed_pos"][1]
            data.ctrl[base_ids[2]] = s["smoothed_pos"][2]

            # 当前模型的球关节没有执行器，因此直接写 qpos 来设置手腕朝向。
            # empty 只分配空间，不保证初值；下面的函数将结果写入 quat（w、x、y、z）。
            quat = np.empty(4)
            # flatten() 把 3×3 矩阵展开为一维的 9 个数。
            mujoco.mju_mat2Quat(quat, s["smoothed_rot"].flatten())
            qadr = s["ball_qpos_adr"]
            # 切片左闭右开：从 qadr 起写入 4 个分量，不含 qadr + 4。
            data.qpos[qadr : qadr + 4] = quat
            # 清零球关节角速度，减少直接修改姿态时残留速度带来的抖动。
            dadr = s["ball_dof_adr"]
            # NumPy 广播赋值：用一个标量填充切片中的全部 3 个元素。
            data.qvel[dadr : dadr + 3] = 0.0

            # step5 求解并写入手指目标
            # 利用追踪数据求解机器人手指的目标关节角
            q_finger = s["retargeter"].solve(frame, full_qpos=data.qpos)
            # 使用 NumPy 整数数组索引，一次修改多个执行器
            data.ctrl[s["finger_actuator_ids"]] = q_finger

    # * 返回函数对象，而不是 pre_step(...) 的执行结果；宿主稍后会调用它。
    return pre_step


# 适配函数：把宿主提供的 latest、args 转换为上面工厂函数需要的参数
def _build_pre_step_from_args(
    latest: dict[str, HandFrame | HeadFrame],
    args: argparse.Namespace,
) -> Any:
    # 这个函数是一个适配层：公共宿主提供 latest 和 args，它从 args 读取属性，再按 _build_pre_step() 的参数名称传入
    return _build_pre_step(
        latest,
        camera_name=args.mj_camera,
        max_iters=args.retarget_iters,
        damping=args.retarget_damping,
        step_size=args.retarget_step,
        tol=args.retarget_tol,
        posture_weight=args.retarget_posture_weight,
        motion_smoothing=args.motion_smoothing,
    )


# async def 定义协程函数；调用 _run() 得到协程对象，并不会立即执行完整函数体。
async def _run() -> int:
    args = _parse_args()
    # await 等待异步宿主结束，并返回其退出码；第二个参数是构建回调的函数对象。
    return await run_mujoco_host(args, _build_pre_step_from_args)


# 直接运行此脚本时进入此分支；作为模块导入时不启动服务。
if __name__ == "__main__":
    # asyncio.run 驱动协程；SystemExit 用返回的整数作为进程退出码（通常 0 表示成功）。
    raise SystemExit(asyncio.run(_run()))
