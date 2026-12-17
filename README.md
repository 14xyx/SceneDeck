# SceneDeck 3.1

[下载最新源码](https://github.com/14xyx/SceneDeck/archive/refs/heads/main.zip) · [制作台](references/workbench.md) · [运行测试](https://github.com/14xyx/SceneDeck/actions) · [MIT](LICENSE)

让 AI Agent 读懂一份演示，判断哪些信息值得动态解释，直接修改 PowerPoint 中的对象，或从分镜生成可编辑、可离线放映的 PPTX。

SceneDeck is an agent skill and local Python toolkit for editing PowerPoint, building native charts and tables, adding click sequences and assembling rendered 3D scenes. The agent designs the presentation. The tools make and check the file.

## 给 Agent 使用

解压后将包含 `SKILL.md` 的目录命名为 `scenedeck`，放入宿主支持的技能目录。也可让能访问本地文件的 Agent 读取 [SKILL.md](SKILL.md) 并按相对路径加载文档和脚本。普通用户无需编写 JSON。原稿、素材与输出保持在公共仓库以外。

> 请用 SceneDeck 改造这份 PPT。保留数据、图表和备注，选择真正值得动态解释的段落。让我能点击推进、停下讲解和返回。检查实际画面，交付离线 PPTX 并说明试播范围。

## 在本地做出第一份 PPTX

Python 3.10+，建议使用独立虚拟环境。在仓库根目录运行以下命令。示例数据仅用于功能验证。

```sh
python -m pip install -r requirements.txt
python scripts/deck.py doctor
python scripts/workbench.py example.json ../scenedeck-demo
```

打开 `../scenedeck-demo/result.pptx`。第 1 页包含原生柱状图，点击显示比较结果，再点“查看数值”进入可编辑表格，点击“返回比较”回到图表。若安装 LibreOffice 和 Poppler，可在制作命令后加 `--proof` 导出逐页 PNG 和 PDF。输出目录必须是新目录。

| 任务 | 入口 |
| --- | --- |
| 扫描已有 PPTX，定位对象、原文和时间轴 | `python scripts/deck.py scan ../input.pptx` |
| 定点改字、排版、对齐、保护指定页 | [workbench.py](scripts/workbench.py) 与 [编辑示例](references/workbench.md) |
| 选择叙事与美术方向 | [决策流程](references/workflow.md) 与 [画面比较](references/artdirection.md) |
| 点击逐步显现、对象切换与返回 | [原生动效](references/native.md) 与 [导航](references/navigation.md) |
| 三维制作与镜头自动装配 | [运镜](references/sequence.md) 与 [stage.py](scripts/stage.py) |
| 核对原稿、动效与画面证据 | [验收](references/quality.md) 与 [审美评审](references/criticism.md) |

## 从尺寸到装配演示

[三维制作指南](references/assembly.md) · [旋钮模型](references/dial.json) · [动作设计](references/dial-motion.json) · [演示文案](references/dial-captions.json)

用 Python 标准库从截面、阵列、材质与父级生成自包含 GLB。下面使用虚构旋钮演示一次转动、回落和拆开。

```sh
python scripts/solid.py references/dial.json ../dial.glb
python scripts/produce.py references/dial.json references/dial-motion.json references/dial-captions.json ../dial-proof --watch Barrel
```

第二条需本机 Blender。检查首、中、末帧与关键动作后，用新的输出目录并追加 `--full --width 1280 --samples 32` 渲染和装配 PPTX。全流程另需 FFmpeg 与 ffprobe。可用 `fidelity.py` 对照同角度的透明图或轮廓蒙版，校准视角与水平位置。测试指标只反映输入画面，不代表实物还原精度。

## 兼容性与隐私

- 复杂三维场景在本地预渲染为嵌入视频。原生 GLB 可在支持的编辑器中调整。FFmpeg 与 ffprobe 用于媒体检查，Blender 用于内置三维渲染。
- 原稿直接编辑支持显式位置和简单文本。复杂富文本、母版或已有动画冲突时，保留原对象并选用宿主编辑器。文件检查不能替代 Windows 或 Mac PowerPoint 的放映验证。
- 测试只用合成数据。请勿将真实 PPT、媒体、偏好或凭据放进公开项目。

## 开发与同步

```sh
python scripts/selftest.py
python scripts/arttest.py
python scripts/worktest.py
python scripts/stagetest.py
python scripts/solidtest.py
```

提交到 main 后自动运行测试并制作合成示例。持续集成使用只读仓库权限。视频端到端测试依赖 FFmpeg，缺少工具时本地会跳过该项。

维护者可在已获写入权限的独立公开源码克隆中运行 `python tools/sync.py` 查看候选文件。仅在明确要公开这些变更时使用 `--publish` 单次发布，或使用 `--watch` 在前台轮询，按 Ctrl+C 停止。它只考虑已受版本控制的入口、文档及脚本修改。新增文件、删除、工作流和个人目录不自动同步。测试失败、分支冲突和异常路径会停止发布。过滤不能取代人工保密检查。该工具不读取其他 Agent 的安装目录，不常驻后台，也不存储登录凭据。

MIT license. Third-party software and user-supplied media retain their own licenses.
