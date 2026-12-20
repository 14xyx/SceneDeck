# 在已有 PPTX 里制作局部场景

这里是可选实现。init 会探测工具并可能试编码，build 可能调用渲染器。先按 [能力与授权](portability.md) 确定允许的步骤。仅维护指引或禁止渲染时，跳过本页的自动流程。

入口为 scripts/orchestrate.py。S 表示含 SKILL.md 的路径。以下命令从项目工作目录运行，原稿和素材留在本地。用新目录保存各轮结果。

```sh
python "$S/scripts/orchestrate.py" init original.pptx job
# 查看 job/inventory.json、mapping.json、caps.json，按 concepts.md 完成 job/direction.json
python "$S/scripts/orchestrate.py" plan job
# 把媒体或模型放在 job 内，编辑 job/scenes.json，保留原有 source_sha256 和 mode
python "$S/scripts/orchestrate.py" build original.pptx job output --proof --repair
```

- init 默认 reimagine。可用 --mode cinematic，或在用户明确要求小修时选 enhance、repair。后两种无需填创意计划，跳过 plan。单纯改版、改字请用 workbench.py。初始化不预选动态页。仅需静态改版时直接用编辑器或 [制作台](workbench.md)。
- 按 [规划字段](concepts.md) 设定 focus 或 no_focus_reason。scenes.json 中的 slides 初始为空。plan 显示入选动作、实现路径、对象编号和应填写字段。按返回的 actions 手动向 slides 添加对应条目，以 slide 指定源页号。段落有多个可改页时择其合适者。图形编号用整数，名称用字符串。先完成可核实的分镜与美术对照。不要把文字标题、真实数据、带链接的控件当成可牺牲的图片。
- build 重算决策，检查原稿指纹、受保护页、状态数量、可读原文与备注、跳转、嵌入素材、实际动作类型和未选中部件。运行前确认 caps 与本机相符。准备完整候选后才写入新输出目录。FFmpeg 和 ffprobe 用于视频，Blender 只在现场渲染时需要。--proof 额外需要 LibreOffice 和 Poppler，缺少时去掉该参数并使用可用的页面渲染方式。
- 不要把一次技术成功视为完整验收。看成品与原稿的并排预览，核对首中尾帧、字幕、遮挡、运动路径、点击和目标播放器。按照 quality.md 和 criticism.md 继续验收。output/result.pptx 是候选交付，audit.json 用于验收，quality.json 可用于视频解码对照，summary.json 记录映射、区域和未测项。

按 [画面对照与自动返工](inspection.md) 检查 inspection.json。--repair 允许移动本轮拟放置的场景、调整拟移动的文本，或选用 scene.alternates 中明确列出的等价片段。禁止改变位置时省略此选项。--proof 同时生成原稿与成品的并排预览。

## 填写 scenes.json 的 slides

下文各例仅替换 slides 数组。每个源页一项，页号和链接目标都使用**原始页号**，在构建时重新映射。保留静态的页面从数组删除。每项最多选一种动作，允许另加 links 或布局调整。坐标依次为左、上、宽、高，以整张幻灯片宽高为 1。素材路径相对 job，不接受越界或外部路径。

### 单页内嵌场景

```json
[
  {"slide":5,
   "edits":[{"shape":"说明","box":[0.06,0.32,0.25,0.26]}],
   "scene":{"name":"局部变化","alt":"两种状态的对应位置","file":"detail.mp4","autoplay":false}},
  {"slide":12,"links":[{"shape":"返回","to":1}]}
]
```

不填 box 时寻找原生对象间足够大的空白，避让文本和常见继承标题。也可在 scene 内加 "box":[0.36,0.25,0.58,0.58] 指定容器，或 "replace":"原主图" 沿用已核对的普通图片位置。替换会移除该图的可见内容，先核对图内信息、来源和替代内容。原始媒体仍可能保留在压缩包，不能用于隐私清除。保持比例居中，不拉伸。无法明确定位的对象、冲突区域或不够大的空白会中止构建。先用 edits 移动相邻内容再试。遮挡检查依据对象矩形，母版背景、复杂蒙版、字形溢出与动画中途仍须实看。

视频使用本地 H.264 yuv420p、方形像素。默认自动播放一次，autoplay 设 false 改为点击媒体播放。全帧解码并导出首中尾三张图。亮度变化近乎为零时停止构建。为需要可编辑原生模型的页面使用 "scene":{"name":"外观","file":"part.glb","poster":"part.png"}。确认 GLB 自包含、居中，海报与视角一致。原生模型不计为已播放的动画。

### 从模型渲染一个动作并直接装入原页

将 references 中的 dial.json 和 dial-motion.json 复制到 job。按 assembly.md 先校准模型并试摄。下面为虚构旋钮，替换为自己设计的主体与轨迹，clip 对应 timeline.py 输出的轨迹 id。

```json
[{"slide":5,"scene":{"name":"拆解","render":{"model":"dial.json","take":"dial-motion.json","clip":"02_move_open","width":1280,"samples":32}}}]
```

model 也可指向已打包资源的 GLB。width 是 32 的倍数。采样不足时提高 samples 并检查高光噪点。此方法把动作作为视频放入指定区域，保留原页文字。已有视频可复用 file，无需再渲染。

### 同一源页分成多个点击状态

```json
[{"slide":2,"states":[
  [{"shape":"年份标记","box":[0.38,0.4,0.07,0.08]}],
  [{"shape":"年份标记","box":[0.75,0.4,0.07,0.08]}]
]}]
```

每组增加一个紧邻页面，入选方案的 extra_pages 应等于新增数。移动已有的普通图形、文字或等比例图片。每一组从上一组的位置开始，使用 PowerPoint 平滑切换并提供淡化回退。保留原页备注并给每个新增状态创建独立备注副本。新增状态复制原有链接，新配置的 links 仅装在该源页首个状态。章节、自定义放映、复杂依赖、受保护页不做复制。

### 固定页数下的平滑切换

```json
[{"slide":3,"match":[{"from":"总图位置","to":"局部位置"}]}]
```

把第 2、3 页编在同一可编辑段，第 3 页为焦点，extra_pages 为 0。双方对象类型一致，位置或大小不同。每页最多参与一对，前页必须静态。现有图表、表格、公式、隐藏页、旧时间轴等硬锁不能解除。若相邻页没有连续关系，改为单页媒体或保留原稿。需要全新多段时间线时用 stage.py。
