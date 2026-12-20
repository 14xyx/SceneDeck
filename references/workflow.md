# 从原稿到成品

仅在选用仓库 Python 工具时使用本页。优先按 [设计方法](design.md) 确定表达。维护指引、只做方案或禁止渲染时，跳过会试编码、生成预览或渲染的入口，参阅 [能力与授权](portability.md)。

S 是本目录的上级，即 SKILL.md 所在路径。命令在工作目录运行，用新目录保存每轮产物。路径按宿主调整。先用 Python 3.10+，lxml，FFmpeg / ffprobe，按需 Blender 4.x 和演示文稿编辑工具。脚本不访问网络。没有原稿时跳过原稿对照，先用原生工具新建可编辑底稿。

已有稿件涉及动态改造时先走 [3.3 统一入口](rebuild.md)。它共用下面的决策和审查步骤，自动处理布局、封装与页码映射。不要在同一目录重复初始化。以下分步命令供自定义制作、全新演示与单点排查使用。

## 1 先读整稿，后挑技术

任务范围由 Agent 根据用户指令决定。只修局部用 repair，保留构图或轻度美化用 enhance，普通优化默认 reimagine，电影级制作选 cinematic。明确限制优先。小修允许直接使用制作台。不要因资料不全默默改成小修。

从**工作目录**运行下列命令。job 是新目录，输出仅在本地。可追加 --request 后跟用户的普通文字请求以获得模式提示，复核否定、混合语义及明确限制。建议 Agent 直接传 --mode 以消除歧义。不要将不可信文本拼接到 shell 命令中。

```sh
python "$S/scripts/intent.py" original.pptx job --mode reimagine
cd job
# 阅读 inventory.json、mapping.json、caps.json。按 concepts.md 补全 direction.json
python "$S/scripts/plan.py" check direction.json
python "$S/scripts/plan.py" choose direction.json --caps caps.json > decisions.json
```

在 job 内完成检查与制作，后文 original.pptx 使用原文件绝对路径或 ../original.pptx。无原稿时为讲稿分配虚拟页号，在 mapping.json 填 slide、title、subjects、risks、protect，运行 routes.py 保存 caps.json，再用 plan.py init mapping.json 生成 direction.json。此时交付计划顶层用 targets 数组写明虚拟页到输出页的对应，如 [{"slide":1,"targets":[1,2]}]。

只把工具探测用作可用性提示。先试做关键动作，再确认所选路线。核对 alternatives、blocked 和 skipped。任何剧情、素材或能力变化后都要重选。核对原稿映射，更新 targets 为成品页号。单页扩展为两个 Morph 状态时将两页都列入同一个源页的 targets。直接使用相邻源页时将目标页定为焦点，前一页放入同一可编辑段。初始分段按单页列出，focus 为空。由 Agent 根据讲解目的和实际内容分段并决定是否指定动态焦点，见 [规划字段](concepts.md)。subjects 仅保留外部标注，不参与判断。

三维适配评分是可选的诊断。需要时用 analysis.md 的五项评估填写 mapping.json 中的 ratings、reason 和 anchor、change、exit，再执行 story.py mapping.json --brief。不要把这些分数直接当作 ideas 中的创意评分。

- protect 或 preserve 为 exact 时，要求页面及其内部依赖字节保持一致。直接在原稿副本增改选中页，避免重新导出锁定页面。跨工具重存可能有无害的 XML 差别，出现差异就复核，不得默认忽略。
- 对入选重构并允许修改的页面设 protect 为 false 且 preserve 为 mapped。原始图表、表格、已有时间轴或转场、公式、嵌入对象和隐藏页仍须原样保留。数字不会自动锁定整页。带数字的原文及备注整行保护，不能用 approved_edits 豁免。按字面核对行文和讲者备注，允许新增内容。原稿有意改写须复核后逐行记入 approved_edits，不得整批自动豁免。图表与表格页必须锁定。图像内文字、公式含义、数值上下文、外观和新增论断仍需人工或视觉模型复核。

## 美术方向选择

视觉重设计在决策之后执行 [美术总监流程](artdirection.md)，重要画面先研究和试做再确定。原稿锁定、局部修复或用户限定单一方案时按实际范围工作。研究稿、参考出处和评审意见仅用于当前工作。纯文本环境不能声称观察过未渲染的效果。

```sh
python "$S/scripts/artboard.py" init decisions.json > board.json
# 填好参考、三个方向和关键画面证据，再比较
python "$S/scripts/artboard.py" compare decisions.json --board board.json > look.json
```

## 2 只执行被选中的路径

- 原生动画在工作区底稿中命名对象，按 native.md 和 navigation.md 写 delivery.json，直接到第 3 步。
- 既有媒体按 package.md 准备海报与同目录资产，用 visual.py 检查视频。GLB 用支持的渲染器对照外观。
- 三维连续镜头按 sequence.md 自行准备 take.json。使用下面的试摄流程。复杂项目可替换渲染驱动，保留原始轨迹与校验。无 look.json 的单点修复跳过 cinema.py，把后文 styled.json 替换为 take.json。

```sh
python "$S/scripts/cinema.py" take.json look.json styled.json > rhythm.json
python "$S/scripts/timeline.py" styled.json shots
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$S/scripts/render.py" -- world.glb test --size 640 --tracks shots/tracks.json --watch Lid --bounds-only
python "$S/scripts/framing.py" styled.json test/bounds.json --propose wider.json
```

将 Lid 换成导入后必须完整显示的网格名。可重复 --watch。仅部分镜头需全貌时，结合 --clip 精确指定片段。无全貌约束则跳过投影检查。脚本投影变换后的包围盒，默认四周留 4%，不能检测遮挡或精确轮廓。越界返回非零并可生成候选 wider.json，检查缩小后的主体和文字后重新编译及检测。穿过相机、位移过大时重排路线或减小偏移。若回退过远，适当抬高目标点或减小动作幅度。严禁未经复检直接采用建议。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$S/scripts/render.py" -- world.glb proof --tracks shots/tracks.json --proof --size 640 --samples 4
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$S/scripts/render.py" -- world.glb frames --tracks shots/tracks.json --size 1440 --samples 24
python "$S/scripts/reel.py" shots --encode frames > quality.json
```

项目专用引擎直接输出同名 MP4 后运行 reel.py shots。查看质量报告。出现警告，先看具体问题帧并修正。循环中间接入时的亮度跃变大，先收敛待机光源和主体摆动，必要时降低 intensity。光影周期应与转场首帧兼容。若有抖动，先查几何、轨迹采样和运动时长。切勿单纯抬高警告阈值。

## 3 打包与对照

```sh
python "$S/scripts/deck.py" scan base.pptx > base_inventory.json
# 将 shots/plan.json 扩充为含模型、路线的 shots/delivery.json，目标名以 scan 为准
python "$S/scripts/deck.py" pack base.pptx shots/delivery.json output.pptx
python "$S/scripts/review.py" output.pptx shots/delivery.json --mode reimagine --base base.pptx --original ../original.pptx --map mapping.json --decisions decisions.json > audit.json
```

--mode 与任务范围一致。无原稿时同时省略 --map 和 --original。scope 为 technical 时仅核对技术项。creative_pending 说明哪些创作目标未验证或已降级，最终验收保持 partial。review 拒绝外链媒体，核对交付媒体字节、页内按钮目标、计时和设定的路线。根据 repair 列表只修复相应环节，以原底稿重新打包。没有审查过的项目应明确标为未测。发现同一问题反复出现，降低动画复杂度并保留正常演讲路径。

纯原生项目将 shots/delivery.json 替换为实际路径。未生成决策记录的小修可省略 --decisions。若有原稿，在计划顶层设 original_expected 为 true。完成后按 quality.md 的检查与返工步骤走完交付，不能用 XML 成功代替视觉验收。

使用 decisions.json 的全稿任务默认要求审美评审。执行 [审美评审与返工](criticism.md)，在 acceptance.py 增加 --art art.json。按用户要求保留原稿、无视觉改动的纯修复可仅做技术核对。
