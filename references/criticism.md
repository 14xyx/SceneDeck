# 05 审美评审与 06 返工

先以观众视角检查实际画面，不读创作理由或候选分数。能做独立评审且获授权时只提供演示目的、观看环境、素材和成片，标记 independent。默认 separate_pass，先记录直观问题，再回看分镜和技术限制。自评不等同于独立人员评审。不得把分数当作实测满意度。

## 先观察再评分

按顺序回答 observations。第一眼看到了什么，拿掉文字能读出什么关系，哪里有模板痕迹，哪个表面最缺乏质感，哪个动作可删，是否有更清楚的替代，最弱与最强各是哪页，是否愿意交付并说明原因。适当指出无需三维或动画的部分。先写页码、位置和时间，再写原因与改法。不能只填“很好”。

使用十项独立 0–10 整数分。0 表示缺失或误导，3 表示明显破坏观看，5 表示勉强可用，7 表示可靠但仍有清晰问题，9 表示在本次任务与目标设备下表现突出，10 必须给出具体比较依据。每项都应记录观察和证据。不同题材不套同一种美术风格。

|键|权重|重点问题|
|---|---:|---|
|composition|12|缩略图第一眼是否落在主角，文字区与主体是否互让|
|color|10|关键信息的颜色是否稳定，氛围是否符合语境|
|model|13|体量和结构能否支撑近景，比例、接地和连接是否合理|
|material|12|光影能否读出材质、边界和厚度|
|type|10|最长标题与小字能否读完，字级和版心是否清楚|
|motion|12|动作的起因、节奏、接触与停止是否可信|
|camera|10|镜头能否交代方位，运动中有没有丢失锚点|
|originality|10|能否指出一处服务此题材的独创视觉选择|
|coherence|6|相邻页面和最弱页能否保持同一视觉语言|
|finish|5|边缘、纹理、遮挡、按钮和文字对齐是否经得起放大|

S ≥95，A ≥90，B ≥85，C ≥75，D ≥60，F 低于 60。默认争取 A。任一适用项低于 6、严重缺陷或结构错误优先返工，即使平均分高也不能放行。无建模、材质、镜头或动作时，仅对应项可填 na，说明原因，按适用权重换算。不能因表现不佳填 na。评分不完整时不输出等级。原有综合验收与审美评分独立，不互相抵消。

## 执行

```sh
python "$S/scripts/critique.py" audit.json --choice look.json > eyes.json
# 先在项目目录填 eyes.json
python "$S/scripts/critique.py" audit.json --choice look.json --form eyes.json --result output.pptx > art.json
python "$S/scripts/acceptance.py" checks.json --audit audit.json --result output.pptx --art art.json --reel quality.json
```

未比较视觉方向的局部修复省略 --choice，未使用视频的项目省略 --reel。全稿有 decisions 时默认需独立视觉评审。审核所有页，evidence 用自选 id 作键，指向与评审文件同目录或子目录的实际素材。不要填原始调色板或设计稿来替代终稿。示例片段如下。

```json
{"p3":{"page":3,"kind":"image","file":"pages/03.png"},"m3":{"page":3,"kind":"video","file":"trial.mp4","time":"00:04–00:06"}}
```

每个 checks 项写 score、observation、refs 列表和 fix。refs 使用 evidence 中的键。动态演示的 motion 与适用的 camera 需要实际动画或录屏。静态项提供全尺寸页面图。每页至少一张 PNG、JPEG 或 WebP。文件检查仅识别格式、引用和变动，不能证明视觉或语义正确。核对每份图像与实际页面的对应关系。严重问题写入 blockers，同时记录到综合检查。无图像或放映环境时报告部分完成，不补造分数或证据。art.json 与 eyes.json 放同一目录。退出 0 已达内部目标，1 返工，2 需要补充证据。

## 修正路径

```sh
python "$S/scripts/refine.py" art.json --attempt 1 > repairs.json
# 仅当运镜过强时，可在同一页码体系下生成候选副本
python "$S/scripts/refine.py" art.json --attempt 1 --take styled.json --pages 3 --output softer.json > camera-repair.json
```

检查 rerender，未产生调整时不会写候选文件。只有指定的运镜问题页才会降低相邻过场的附加参数。该工具不更改正文、主轨迹端点或事实。其它问题由 Agent 按记录主动回到相应步骤修复。严重缺陷先恢复可用版本。B 精修，C 重点返工，D 或 F 重新做方案。连续两轮局部修改仍无效时替换创意或简化动作，禁止一味叠加效果。

修复后重新制作受影响的素材并复核相邻段，生成新成品和新 audit。新表单在 recheck 下按上一轮 repair 中每个 axis 写 observation 和新版 refs。用新版表单执行 critique.py，附加 --prior 上轮的 art.json。核对同一位置的前后差别。若甲项提高而文字或证据退步，恢复原版重新选择。打分与验收文件只留在工作区，用户要求时再交付。
