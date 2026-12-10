"""Protocol constants for Hand Tracking Streamer packet parsing."""

WRIST_VALUE_COUNT = 7
LANDMARK_COUNT = 21
LANDMARK_VALUE_COUNT = LANDMARK_COUNT * 3

STREAMED_JOINT_NAMES: tuple[str, ...] = (
    "Wrist",  # 手腕

    "ThumbMetacarpal",  # 拇指掌骨
    "ThumbProximal",  # 拇指近节
    "ThumbDistal",  # 拇指远节
    "ThumbTip",  # 拇指尖

    "IndexProximal",  # 食指近节
    "IndexIntermediate",  # 食指中节
    "IndexDistal",  # 食指远节
    "IndexTip",  # 食指尖

    "MiddleProximal",  # 中指近节
    "MiddleIntermediate",  # 中指中节
    "MiddleDistal",  # 中指远节
    "MiddleTip",  # 中指尖

    "RingProximal",  # 无名指近节
    "RingIntermediate",  # 无名指中节
    "RingDistal",  # 无名指远节
    "RingTip",  # 无名指尖
    
    "LittleProximal",  # 小指近节
    "LittleIntermediate",  # 小指中节
    "LittleDistal",  # 小指远节
    "LittleTip",  # 小指尖
)
