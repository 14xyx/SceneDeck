# 文件接口

目标是兼容 Office 的标准 Transitional .pptx。使用 Python 3.10+、lxml 4.9+。需要时在独立环境安装 lxml。脚本不联网。若用户给了旧版 .ppt，先用受信任办公软件另存为 .pptx。保留原始副本。不要移除签名、密码或擅自转换含宏文件。

从工作目录运行，S 为技能目录。助理在自己的工作区准备素材和计划，不让用户手写配置。文件名区分大小写。PowerShell 须用合适的路径和 UTF-8 输出。

```sh
python "$S/scripts/deck.py" doctor
python "$S/scripts/deck.py" scan base.pptx > inventory.json
python "$S/scripts/deck.py" pack base.pptx plan.json final.pptx
python "$S/scripts/deck.py" validate final.pptx --against base.pptx --offline
```

1. 按原稿的版式与画布准备底稿。正文、标题、数据和来源用真实 PowerPoint 元素。用宿主编辑工具加入普通嵌入 PNG/JPEG 海报图，保持与视频或模型预览一致的宽高比。不要用分组、占位符、裁切、旋转、带效果或已绑定动作的插图。导航单独放在文字框或图片上。以扫描到的唯一名称或数字 ID 精确定位顶层对象。页码按放映文件顺序，从 1 开始，含隐藏页。
2. 每个模型以原点为中心，最长边约 1。rotate 按度给出三个轴，distance 默认 1.7，相机朝向原点。按实物大小调距离以匹配海报；方形图片最可预测。GLB 使用内嵌的网格和纹理，无法显示时使用原图。模型可在支持的 PowerPoint 编辑模式中调整。视频使用 H.264、yuv420p、偶数尺寸、可选 AAC。确认预览与第一个解码帧一致。每张无计时的幻灯片支持一段视频，默认自动循环，设 autoplay 为 false 则手动播放。播放控制会因软件版本不同而变化。
3. 普通 job 可含 assets、links、fade。原生 job 用 reveal、morph、links，详见 native.md。连续段中，hold 为 true 的页只能自动循环、手动前进；advance_ms 只用于自动播放一次的过场，不能和 fade 或既有切换并用。每页只允许一个 job。省略未用的字段。素材只能是 plan.json 所在目录及其子目录中的本地文件。下面示例需先在底稿创建对应对象，数字 ID 要替换成扫描结果。

```json
{
  "offline":true,
  "slides":[
    {"slide":1,"links":[{"shape":"Explore","to":2}]},
    {"slide":2,"fade":true,"assets":[{"shape":5,"file":"orbit.mp4","autoplay":true,"loop":true}],"links":[{"shape":"Detail","to":3}]},
    {"slide":3,"fade":true,"assets":[{"shape":"Poster","file":"object.glb","rotate":[18,0,0],"distance":1.65}],"links":[{"shape":"Home","to":1}]}
  ]
}
```

4. pack 保留已有转场，禁止覆盖已有文件。--against 要传封装前的底稿。脚本按原顺序比对文字和未选中的包部件。离线检查会拒绝依赖外部文件的资源，普通引用链接仅列出。解压上限 1 GiB。若原稿已带复杂动画，不能为插入媒体而重置计时树；改选无冲突页或按授权创建新页。修改底稿后重新扫描并刷新目标。
5. 若用户要跨 Agent 使用，让其在目标 Agent 支持的技能目录保留整个 scenedeck 文件夹结构，包括 SKILL.md、references 和 scripts。能读取文件但不支持技能发现的工具可直接读取 SKILL.md 再按相对路径加载。仅有文字对话的模型不能替代文件系统、三维渲染和封装运行时。

## 兼容性细节

视频默认在相同位置保留一张无动作的静态底图，避免部分预览器省略视频后画面留白。需要移动视频时同步移动底图，或在对应 asset 设置 "underlay":false。导航链接绑定到整个文本框或图片。在 PowerPoint 的幻灯片放映模式验收；PDF 或文件预览不保证保留动作。

模型接口依据 [Microsoft 3D XML 架构](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-odrawxml/6c414e62-4825-4100-9ca1-88fefc5fb699)。[PowerPoint 的放映与建模说明](https://support.microsoft.com/en-us/office/graphics-visuals/get-creative-with-3d-models) 可用于核对版本差异。没有授权时不要下载额外工具或外发原稿。
