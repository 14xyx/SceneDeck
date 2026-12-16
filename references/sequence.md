# 连续三维演示

先确定三维化值得做的段落。整段只维护一个世界坐标系、一套几何和一条时间线。给讲解点命名，再把它们映射到幻灯片编号。默认让演讲者自己决定每个讲解点的时长。

## 用内容选择 A、B、C，按 E 编排

- A 产品特写。要看懂结构、涂层、接缝和工艺时，近距离布光，用稳定焦点和克制的摆动。清楚展示从无到有、拆开或换角度后可见的部分。不要把物体旋转当作各页的通用答案。
- B 纪录片。地理、人物和文化需要上下文。用实景依据安排景深、光照方向、材质磨损和人物活动。在同一地点切换远中近景，留下可观察的环境动作。
- C 过场。借路线、人物视线或物件把观众带到下一处。利用三维视差、绕行、跟随、抬升和焦点转移，交代空间关系。进出镜要有动机。没有位移需求就不用穿越镜头。
- E 按内容组合。先写主要讲解任务，再选一个主视角。常见组合为 B 建立环境，C 进入场景，A 展示动作细节，B 回到环境。可跳过无用段落。不要使用平面无限缩放代替换机位。证据密集页保持原生可读。
- 在文件顶层或特定讲解点设 style，默认 E。单点还可用 move_style 和 hold_style 分开覆盖。优先级为角色、单点、全局。E 在工艺、细节与材质镜头上优先 A，路线、方位变化至少 24 度或移动目标的其它过场优先 C，静物观察优先 A，其他场景用 B。主体由 Agent 根据内容填写 subject（process、material、detail、object、route、environment）。
- A 中段向主体推进并压窄视角，高光扫过。B 留出环境，稍微抬升，移动节奏较迟。C 更早启动，沿不同方向绕行，视野展开。所有模式在终点恢复指定姿态，停留时只调次级光影。E 在只使用一种题材时可以与单独的风格相同。强度 intensity 为全局 0–1，0 保留用户机位之间的基本缓动。仰角极端、狭小空间或严格路线应降强度。不要为了证明风格差异而添加无意义的动作。
- 机位、焦距和灯光由 director.py 逐帧给出。专用引擎应用 eye、target、focus、fov、shift，曝光乘 exposure，主光平移参考 sweep，次级光影幅度用 ambient_motion。主体动作另由通道数据决定。

## 先排一条时间线

用用户现有模型或建好场景。在首个完整动作前后各放一个“讲解点”。讲解点有固定主体机位、可循环的次级动作和可编辑文字。点按后进入“过场页”，只播放一次，首尾直接取两个讲解点的姿态。到达后自动进入新的讲解点。不要重复播放列车进站、颜料覆盖和零件拆开等单向事件。每次转场都应让听众看到具体变化。

|页面|时序|文字与控制|
|---|---|---|
|讲解点|自动播放并循环，禁止自动翻走|编辑标题、讲稿和有明确去向的导航，方向键可以按顺序讲|
|过场|自动播放一次，按片长和短余量设置下一页|不叠长文案，保留手动翻页作为放映计时关闭时的退路|
|原生模型附页|不自动翻页|提供返回入口，在编辑视图中检查模型|

N 个讲解点默认占 2N−1 页，额外附页另计。原稿页数锁定时，不能擅自插页。退到同页内嵌定长镜头和静态终态，或每页保留一个自洽的循环。要把新增页数和取舍告诉用户。不要在视频上覆盖会拦截点击的非必要装饰。避免声音同时叠播。

## 两点最小样例

复制到工作目录的 take.json，自行根据目标缩放取景。

```json
{
  "fps":24, "start":1, "poster":"Scene", "guard_ms":80,
  "stops":[
    {"id":"room","subject":"environment","target":[0,0,0],"yaw":-18,"pitch":15,"distance":5.6,"fov":38,"shift":0.14,"hold":4,"channels":{"key":0.85},"links":[{"shape":"Next","to":2}]},
    {"id":"rim","subject":"detail","target":[0,0.1,0],"yaw":28,"pitch":29,"distance":4.5,"fov":34,"shift":0.14,"move":3,"hold":4,"channels":{"key":1},"links":[{"shape":"Back","to":1}]}
  ]
}
```

start 和 links 中的 to 都按整份文件从 1 开始的绝对页码填写。已知总页数时用 total_slides 提前检查跳转范围。例如第 1 页是封面，之后有三个讲解点，设置 `"start":2,"total_slides":6`。讲解点在第 2、4、6 页，过场在第 3、5 页。前两处的继续按钮分别指向 3 和 5，返回封面指向 1。

每个 id 唯一。坐标使用 Y 向上，相机从 +Z 向物体看，yaw 为绕竖轴角度，pitch 是仰角，fov 是垂直视角，shift 正值使主体向画面右侧偏移，focus 是焦点距离，默认与 distance 相同。move 为从上个点抵达本点的秒数，hold 为待机循环秒数。帧率 12–60，单段 0.5–30 秒。相邻 yaw 差超过 180° 时拆段。旋转跨过零度时展开角度。所有点的 channels 键一致。

## 渲染和封装

S 为技能目录。用新工作目录，路径按宿主调整。先低分辨率试摄。制作带有海报图片和导航文字的底稿，图片命名为 Scene。讲解点的画面尽量充满屏幕，文字根据真实镜头留白叠在画面上。原生三维物件对照留给独立附页。

```sh
python "$S/scripts/timeline.py" take.json reel
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$S/scripts/render.py" -- world.glb proof --tracks reel/tracks.json --size 640 --samples 3 --proof
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$S/scripts/render.py" -- world.glb frames --tracks reel/tracks.json --size 1280 --samples 24
python "$S/scripts/reel.py" reel --encode frames
python "$S/scripts/deck.py" scan base.pptx > inventory.json
python "$S/scripts/deck.py" pack base.pptx reel/plan.json result.pptx
python "$S/scripts/deck.py" validate result.pptx --against base.pptx --offline
```

- 默认 Blender 路径把无动画 GLB 整体归一到最长边 2，中心为原点，加影棚灯光和地面。宽度取 32 的倍数。--proof 渲染每段首、中、末帧。--clip 可以只渲染一个片名。渲染后检查裁切、可读性、穿模、焦点和色彩，低噪点取样不足时加样本。默认渲染器处理风格、key 亮度、周期灯光和下文的组件动作。
- 对场景动画、车辆和工艺演示，在工作区写场景专用驱动器，复用 tracks.json。每帧使用 eye、target、shift、focus 和垂直 fov，不将位置重新归零。phase 为循环相位，讲解点取 [0,1)，过场取 [0,1]。物质变化由连续的自定义通道控制，如 paint 或 door。镜头插值用五次缓动，验证路径不会穿过人物和墙体。不可仅平移缩放位图冒充三维。
- 自制渲染器可直接在 reel 中生成各 id 同名的 MP4。执行 python "$S/scripts/reel.py" reel 解码检查并补齐首帧 PNG。首帧图放到对应的底稿页，使用 scan 校准对象名或 ID。plan.json 可增加模型页的资产和跳转。已有片段不得被静默覆盖。
- 逐项检查 reel 报告中的冻结、尺寸、帧数、亮度突跳、首尾差、接缝和海报差。差值是缩小到 96×54 后的平均灰度差，0–255 量纲。默认 6 只用于提示复查，不代表视觉合格。随机在循环中途点击，观察能否自然接入下一段。主要物体必须能从任意讲解时刻进入过场。
- 对照 validate 的 loops、timed_ms 和 jumps。确认桌面版 PowerPoint 放映勾选使用计时，关闭全局自动轮播。播放互动时点文字或按方向键。预览器与演示软件可能忽略计时或视频。可交付一次遍历所有主要镜头的 MP4 预览，同时保留主 PPTX。说明预览不含可点击分支。


## 让零件动起来

示例要求导入后的网格或空对象准确命名为 Lid，局部原点在转轴，模型整体归一后最长边为 2 个单位。修改名字后可直接使用。先让盖子升起，接着倾斜。原 GLB 的对象动画会被清除，已有骨骼、变形和复杂特效须用专用驱动器。确保每个自定义通道在渲染器中有消费者。

```json
{
  "style":"E","intensity":0.65,"fps":24,
  "bindings":[
    {"node":"Lid","channel":"lift","property":"move","axis":"y"},
    {"node":"Lid","channel":"tilt","property":"rotate","axis":"z"}
  ],
  "stops":[
    {"id":"closed","subject":"environment","target":[0,0,0],"distance":5,"yaw":-8,"pitch":12,"channels":{"lift":0,"tilt":0}},
    {"id":"open","subject":"process","target":[0,0.25,0],"distance":4.9,"yaw":25,"pitch":19,"move":3.5,
     "channels":{"lift":0.48,"tilt":28},"windows":{"lift":[0,0.65],"tilt":[0.42,1]}}
  ]
}
```

windows 只作用于抵达本点的过场。值为时间比例，需满足 0≤起点<终点≤1。每帧从初始姿态重新计算，防止累积误差。move 为沿父坐标轴平移的归一场景单位，rotate 是局部转角（度），scale 是局部轴的正缩放倍数，按 bindings 顺序应用。轴按 Y 向上的输入映射。嵌套装配件先父后子，检查导入后局部轴。key 是主光强度系数，应为非负数。使用 --watch 时只能指定实际网格名。

## 描线与路径跟随

在 take.json 顶层可加入以下字段。所有讲解点的 channels 同步提供 progress，起点为 0，完成为 1。需要匀速中段的特殊笔触时按项目调整时间函数。

```json
{"trails":[{"channel":"progress","radius":0.012,"color":[1,0.46,0.05],"marker":true,"points":[[-0.7,0.4,0.9],[0,0.2,0.9],[0.7,0.5,0.9]]}]}
```

points 在归一化的世界中沿 Y 向上，按弧长显露三维折线。相邻点不重合。marker 打开时运动中有一个小球指示端点。半径与场景同单位，颜色为线性 RGB。适用于地图路线、结构导引、教学过程。贴合器物需要用实际表面坐标加微小法向偏移并加密采样。曲面在移动时，应按同一变换更新轨迹。默认轨迹固定在世界中，不会自动贴附或模拟颜料。真实笔尖接触要从同一曲面参数计算笔尖与已涂区域的边界，先检查笔触中段，不能用浮在表面的线条代替颜料。
