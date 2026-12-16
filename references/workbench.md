# 制作台

有原稿时先 scan，定位对象与锁定页。可用已有底稿时直接 patch，避免整稿重排。没有底稿时可 compose。已有宿主工具能更好地保留母版、图表或动画时，可在副本中编辑后走 deck.py 的封装路径。

工具使用 Python 3.10+ 和 lxml。新稿及镜头装配还需 python-pptx 1.0.2+、Pillow 10+，视频需 FFmpeg 和 ffprobe。安装到独立环境。原稿、工程和产物保留在用户授权的本地项目中，绝不提交到工具的公共源码仓库。所有配置由 Agent 准备。使用 UTF-8，路径相对配置文件所在目录，禁止依赖外部素材服务。

## 直接修改原稿

```sh
python "$S/scripts/deck.py" scan source.pptx > inventory.json
python "$S/scripts/workbench.py" edit.json version1 --proof
```

edit.json 如下。实际名称可换成扫描出的数字 ID，页码从 1 开始。没有改文案授权就不写 text。若需校验扫描与操作之间的版本，在顶层填 source_sha256。

```json
{
  "source":"source.pptx","locked":[1,3],
  "slides":[{"slide":2,
    "edits":[
      {"shape":"Title","pt":32,"bold":true,"color":"#163D45","box":[0.07,0.07,0.76,0.17]},
      {"shape":"Heading","expect":"步骤二","text":"第二步"}
    ],
    "align":[{"mode":"left","shapes":["Title","Heading","Explanation"]}],
    "reveal":[{"shapes":["Heading","Explanation"],"effect":"fade","ms":400}]
  }]
}
```

- box 写页面宽高比例的左、上、宽、高。先 edits 后 align，后者以第一个对象为基准，支持 left、center、right、top、middle、bottom。space-x、space-y 按当前方位等间距分布，两端不变。继承母版但没有显式位置的对象需交给原生编辑器。避免移动有轨迹依赖的对象。
- 只替换单段单样式明文并核对 expect。复杂富文本、字段、已有超链接和原时间轴不得被覆盖。图表、图片、表格可按支持范围移动，保留图片比例，不直接拉伸原生表格。源稿模式不重建图表数据。
- 每页只写一个任务。locked 不接收任何任务。封装前后检查未选中页面、关联和原有资源。另用 review.py 配合原文映射复核授权改动。若需在原生图表页做定点移动，先核对表格、图表和内嵌工作簿仍然相同，再用专门的审核流程，不能绕过 exact 保护。

## 从分镜生成新稿

省略 source，按页序写完整 slides。默认宽屏，背景、字体可在整个工程、单页或对象范围分别设置。以表达需要确定版式。独立的正文、图表与按钮始终保留为原生对象。下面是展示输入结构的最小示例，数字是虚构测试值。

```json
{
  "font":"Aptos","east_asian":"Microsoft YaHei","ink":"#17334B","background":"#FAF9F6",
  "slides":[
    {"slide":1,"notes":"示例数据。先请听众比较，再点击显示观察结果。",
     "objects":[
       {"name":"Title","text":"乙组比甲组多多少？","box":[0.07,0.07,0.84,0.15],"pt":32,"bold":true},
       {"name":"Plot","kind":"chart","chart":"column","series_colors":["#006960"],"categories":["甲","乙"],"series":[{"name":"示例值","values":[4,7]}],"box":[0.06,0.27,0.48,0.57]},
       {"name":"Result","text":"乙比甲多 3。","box":[0.60,0.40,0.34,0.16],"pt":24},
       {"name":"Next","text":"查看数值","box":[0.60,0.73,0.28,0.09],"pt":16,"color":"#006960"}
     ],"reveal":[{"shapes":["Result"]}],"links":[{"shape":"Next","to":2}]},
    {"slide":2,"objects":[
      {"name":"Title","text":"示例数值","box":[0.07,0.08,0.78,0.14],"pt":32,"bold":true},
      {"name":"Table","kind":"table","rows":[["组别","示例值"],["甲",4],["乙",7]],"box":[0.07,0.3,0.86,0.38]},
      {"name":"Back","text":"返回比较","box":[0.07,0.78,0.3,0.08],"pt":16}
    ],"links":[{"shape":"Back","to":1}]}
  ],
  "navigation":{"home":1,"visit":[1,2],"return":[2]}
}
```

文字可设 font、east_asian、color、pt、bold、align。图表支持 column、bar、line，各序列与 categories 等长，数值必须有限。表格为矩形 rows。图片用 kind=image 和 file 指向 PNG/JPEG。默认 contain 保持完整画面，cover 居中裁切。作为 MP4 或 GLB 海报时只用 contain。需要 Morph 用相邻两页的同名 !! 对象，见 native.md。

## 连续镜头自动装配

先在 reel 内生成 tracks.json、plan.json、各片段的同名 MP4 和首帧 PNG，见 sequence.md。单独装配一段从第 1 页开始的连续镜头，镜头名称和按钮名与时间线完全一致。附录和独立封面可另用制作台完整任务编排。

```sh
python "$S/scripts/stage.py" reel captions.json version2 --proof
```

```json
{"stops":{
  "room":{"title":"从整体观察","body":"留意中心物件。","notes":"停下讨论。","actions":{"Next":"查看细节"}},
  "rim":{"side":"right","title":"观察边缘","actions":{"Back":"回到全景"}}
},"move_notes":{"rim":"等待镜头到达。"},"navigation":{"home":1,"visit":[1,2,3],"return":[3]}}
```

每个讲解点支持 title、body、title_pt、body_pt、notes、ink、accent、side 及最多三个有名称的 actions。选择背景安静一侧，不能按模板遮挡画面。需要独立布局时省略 title 和 body，改用 objects 数组。过场页不叠正文。成功后 reel/storyboard.json 可在工作副本中继续微调，下一轮用 workbench.py 重新制作。改渲染时使用新目录。

## 输出与检查

输出目录必须不存在。result.pptx 是交付文件。base.pptx、delivery.json、inventory.json、build.json、质量记录和媒体为本地工作文件。加 --proof 时需要 LibreOffice 和 Poppler，另输出 PDF 和每页 PNG。请仅渲染已信任的素材。检查 layout_review 列出的越界或文字框重叠。该项使用顶层对象边界，不能代替文字溢出、字体替代和实机放映检查。

```sh
python "$S/scripts/review.py" version2/result.pptx version2/delivery.json --base version2/base.pptx > audit.json
```

有原稿时加 --original 与 --map。整稿创作再按 workflow.md 附加决策和视觉检查。缺少放映环境时标明未测。
