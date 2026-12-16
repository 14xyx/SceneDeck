# SceneDeck

让 AI Agent 读懂已有 PowerPoint，选择值得演示的变化，再把可编辑文字、逐步显现、点击分支与三维镜头组合成离线放映的 PPTX。

SceneDeck is an agent skill and a local Python toolkit for editable, presenter-paced PowerPoint presentations. The agent plans and designs. The tools inspect, compile and audit the actual file.

## 给 Agent 使用

下载仓库并解压，将包含 `SKILL.md` 的目录命名为 `scenedeck`，放入宿主支持的技能目录。也可让能访问本地文件的 Agent 直接读取入口文件。将原稿和输出放在仓库之外。

> 请用 SceneDeck 改造这份 PPT。保留原文、图表和备注，挑出最值得动态解释的部分。比较几种讲法，让我能按讲解节奏点击推进。交付离线 PPTX，并说明哪些效果已经实际试播。

## 本地运行

使用 Python 3.10 或更新版本，在虚拟环境中运行以下命令。

```sh
python -m pip install -r requirements.txt
python scripts/deck.py doctor
python scripts/selftest.py
python scripts/arttest.py
python scripts/deck.py scan ../input.pptx > ../inventory.json
```

查看 [制作流程](references/workflow.md)、[原生动画](references/native.md)、[三维分镜](references/sequence.md) 和 [视觉评审](references/criticism.md)。FFmpeg 与 ffprobe 用于视频检查，Blender 用于渲染三维模型。若使用外部引擎，请先确认本地授权和素材来源。

- 重要内容可以原样保护。脚本不会自动判断内容是否真实。
- 演示时可以按讲解点停留。复杂三维动画采用预渲染视频，原生模型在支持的编辑器中调整。
- 文件检查和静态导出不能替代 Windows 或 Mac 桌面 PowerPoint 的实际试播。
- 不要提交个人演示文稿、素材、运行日志或本地配置。仓库中的测试使用合成数据。

## License

[MIT](LICENSE). Third-party software and user-supplied media retain their own licenses.
