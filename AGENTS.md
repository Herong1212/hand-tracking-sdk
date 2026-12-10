# 仓库指南

## 项目结构与模块组织

这是一个使用 `src/` 布局的 Python 包。运行时代码位于
`src/hand_tracking_sdk/` 目录下，包含核心模块如 `client.py`、`parser.py`、
`frame.py`、`transport.py`，以及位于 `src/hand_tracking_sdk/video/` 下的可选视频支持。
测试代码在 `tests/` 目录中，文件命名如 `test_client.py` 和 `test_video_service.py`，
与功能区域相对应。示例代码在 `examples/` 目录中；WebRTC、MuJoCo 和机器人特定的演示位于
`examples/video/` 目录下，相关资源文件存放在 `examples/video/assets/` 目录中。
Sphinx 文档位于 `docs/` 目录。

## 构建、测试和开发命令

使用 `uv` 进行本地开发和依赖管理。

- `uv sync --frozen`: 安装锁定的开发环境。
- `uv run pytest`: 使用 pytest 运行完整的测试套件。
- `uv run ruff check .`: 对导入、命名、bugbear 规则和 Python 升级进行代码检查。
- `uv run mypy src`: 对包代码进行严格的类型检查。
- `uv build`: 构建源码和 wheel 发行版。
- `uv run sphinx-build -W -b html docs docs/_build/html`: 以警告作为错误的方式构建文档。

示例脚本可以通过 `uv run python examples/stream_frames.py` 运行，或者对于可执行的视频主机，
使用 `uv run examples/video/test_pattern_video_host.py`。

## 编码风格与命名规范

目标 Python 版本为 3.10+。Ruff 配置为 100 字符的行长度，并启用了
`E`、`F`、`I`、`B`、`UP` 和 `N` 规则。保持 Ruff 排序的导入顺序，
模块、函数和变量使用 snake_case 命名，类和枚举使用 PascalCase 命名。
Mypy 以严格模式运行，因此公共 API 应优先使用显式类型，并避免在 `src/` 中出现
无类型辅助函数边界。

## 测试指南

将测试代码放在 `tests/` 目录中，文件名匹配 `test_*.py` 模式。在相关功能区域附近添加针对性测试，
特别是针对解析器、帧组装、传输行为、模式变更和转换辅助函数。在提交更改前运行
`uv run pytest`；CI 也会在 Python 3.10 和 3.12 上运行测试。

## 提交与拉取请求指南

近期的提交历史使用简短的祈使语气提交主题，例如
`改进 qfrc 计算的可读性` 或 `添加 frame_type: 'hand'...`。保持主题简洁并描述行为变更。
拉取请求应包含清晰的摘要，在适用时链接相关问题，注明协议或模式变更，并提供测试证据，
如 `uv run pytest` 以及代码检查和类型检查结果。仅在可视化、文档或视频主机 UI 变更时
包含截图或录屏。

## 代理特定说明

除非更改明确需要，否则请勿将生成的文件和大型二进制资源包含在提交中。
在没有检查本地 README 或许可证文件的情况下，请勿重写 `examples/video/assets/` 目录中的
第三方机器人资源文件。