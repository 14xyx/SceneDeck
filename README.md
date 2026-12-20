# SceneDeck 3.7

[给 Agent 的完整指引](SKILL.md) · [如何取舍](references/decisions.md) · [具体编辑方法](references/examples.md) · [工具与权限](references/portability.md) · [MIT](LICENSE)

SceneDeck 帮助 AI Agent 改造已有 PPT，或把讲稿整理成可编辑的 PowerPoint。它提供读稿、判断、动手编辑和复核的方法。Agent 可以使用自己已有的编辑工具。文字、图表、叙事、版面和交互都在范围内。

## 怎样使用

把本仓库地址和本次材料交给 Agent，告诉它需要什么。下面的请求可以直接使用。

> 请先读这个仓库根目录的 SKILL.md，再优化我附上的 PPT。保留事实、出处和备注，交付可编辑的 .pptx。请说明改了什么、哪些地方还没验证。

也可以把 [SKILL.md 原文](https://raw.githubusercontent.com/14xyx/SceneDeck/main/SKILL.md) 直接交给 Agent，或[下载完整源码](https://github.com/14xyx/SceneDeck/archive/refs/heads/main.zip)，将包含 SKILL.md 的文件夹命名为 scenedeck，保留相对路径。阅读核心方法无需安装 Python。只分享本仓库链接不会让 Agent 自动获得你的演示文件或编辑权限。

SceneDeck is a general guide for agents editing PowerPoint presentations. Read SKILL.md first. Use the current brief and source material to decide what to preserve, rewrite, rearrange or animate. Use your own editor or the optional tools.

## 给只能读取本页的 Agent

1. 确认用户要建议、局部修订、整稿改造还是维护方法。只维护方法时不读取历史演示、不制作样片、不试编码、不渲染或启动自动制作流程。
2. 只依据本次获准材料，通读原稿、图表和备注。明确受众、观看方式、希望带走的信息和不可改变的内容。先保留原件。
3. 连读标题和证据，找出缺失前提、重复、指代不明、视觉层级混乱或使用障碍。确定值得保留的部分。在允许范围内先修讲述顺序，再动具体对象。没有依据时保留原有不确定性。
4. 让读者需要对照的内容靠近，保持单位和尺度可比。让标注紧贴对象，让标题、主证据和说明分出主次。按原稿气质和使用条件做设计。只在有讲解收益或用户需要时安排动作，明确谁触发、什么改变、哪里停下、如何返回。
5. 能编辑时交付可编辑的 .pptx。对照原稿核对数据、限定、备注、链接与可编辑性。遵守渲染限制，如实区分结构检查、画面检查和实际放映。只能写文字时给逐页操作说明，说明尚未生成文件。

## 3.7 的变化

- 核心指引不依赖某份样稿。先找读者遇到的具体问题，再决定保留、改写、重排或增加交互。静态稿可以完成全部改造。
- 可选规划器不再按题材关键词、年份或历史标签决定分组、选页、镜头和动作。默认逐页独立，动态焦点由 Agent 根据任务明确指定。普通页面不计运动分，同分保留原稿。
- 从旧工作目录迁移时，复核已有 direction.json 的分段和 focus。已有手工选择不会自动清除。需要中性起点时用 plan.py init 从映射生成新草稿，保留原记录。

## 按任务查阅

| 需要帮助的部分 | 参考 |
| --- | --- |
| 讲述顺序、层级、文字与图像 | [版面编辑](references/design.md) · [创意与审美](references/originality.md) |
| 动效或分支确有用途 | [原生动画](references/native.md) · [交互导航](references/navigation.md) · [表达方式](references/effects.md) |
| 需要具体的三维或媒体实现 | [分镜](references/directing.md) · [建模](references/modeling.md) · [镜头](references/sequence.md) · [运动](references/motion.md) |
| 选用仓库 Python 工具 | [工具流程](references/workflow.md) · [制作台](references/workbench.md) · [动态规划字段](references/concepts.md) · [局部重构](references/rebuild.md) |
| 经授权检查交付文件 | [画面检查](references/inspection.md) · [验收](references/quality.md) |

专项工具有各自的参数和适用范围。仅使用核心方法时无需运行脚本、填写 JSON、准备多个候选或给页面打分。仅在需要且获准时使用会生成媒体、试编码或调用渲染器的功能。工具依赖见 [requirements.txt](requirements.txt)。涉及母版、富文本或旧动画时优先选能完整保留它们的编辑方式。

## 维护与同步

不要把用户原稿、媒体、偏好或凭据放入公开项目。常规 CI 会生成合成示例。只维护方法且禁止渲染时，仅做静态检查和纯数据逻辑验证，在提交说明中使用 `[skip ci]`。不要启动完整测试套件、试编码或自动发布程序。

在获准制作测试文件时，维护者可查看 [自动检查](scripts/selftest.py)、[规划器测试](scripts/directortest.py) 和 [文件重构测试](scripts/rebuildtest.py)。[同步工具](tools/sync.py) 用于有写入权限的独立公开仓库克隆。先检查拟提交清单，确认可公开后再按需发布。同步工具会调用测试，不能替代隐私检查。

MIT license. Third-party software and user-supplied media retain their own licenses.
