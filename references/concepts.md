# 从听众的问题出发

本页给出可选规划器的数据格式与评分。使用其他编辑器时保留创意比较和事实核查，直接按 [设计方法](design.md) 和 [案例](examples.md) 操作，不需要这些文件或分数。

小修、单点排错和纯咨询直接解决，不强制走创作流程。整稿创作按以下顺序形成内部工作记录，不把问卷丢给用户。

1. 通读原稿及备注，先不选技术。用一句话写听众当前相信什么，演示结束后能判断、复述或做出什么。区别事实、计划和示意。没有原稿时，从讲稿切分逻辑单元，把它们依次当作虚拟源页。
2. 运行 plan.py init 拿到草稿。按论点、时间线、证据关系修订分段。相同关键词不意味着相同任务。写 audience、purpose、takeaway 和 arc。arc 说明如何从起点经关键证据到结论。约束 fixed_count 取自任务，未知时评估是否值得加页。离线默认开启。逐页锁定不可改变的证据。确需处理风险页，先记 risk_review，与 mapping.json 的保护策略一致。
3. 每段问一个听众会问的 question，给可核实的 answer。anchor 是注意力锚点，可以是证据、数值、人物、文字或物件。handoff 交代下一段为什么出现，末段回扣结论。同一空间能解释关系才复用。把需要保留的页单独列成 locked 段，或在混合段之间保留它们原样，不得将锁定页当作动画中间帧。
4. 复核 focus 数组中的页码。看图补上漏掉的关键页。移除高潜力页时在对应 pages 项填 skip_reason。若整稿可编辑却没有合适的动态页，写顶层 no_focus_reason。每段最多一个焦点，先把最有价值的一段做出实物。cinematic 还要联排相邻段落，核对镜头方向、环境光、空间尺度和停留点。
5. 每段保留一个原样基准 still。焦点段另写三个动作各异的候选，treatment 分别为 graphic、spatial、original，比较图形解释、空间表达和自选讲法。按 artdirection.md 看代表画面。非焦点段少于三个总候选时写 shortlist_reason。完全锁定段仅填基准。用户硬性要求动态时设 motion_required。
6. accuracy 和 feasibility 各按 0–5 评分。两项或清晰度低于 3、blockers 非空、没有可执行路径的方案一律排除。ratings 每项给 0–5 整数，按表达清晰度、构图、运动逻辑、创意、连贯、演讲控制排序，权重为 25%、20%、20%、15%、10%、10%。3 表示足够，5 需要具体证据。客观上没有动作的方案运动项为 0。旧版五项计划仅用于兼容读取。
7. 焦点优先在能实际演示变化、运动项至少为 3 的候选中选择。当前可核对的路径为 morph、blender、three、video。限定 routes 以免选到只显现文字的路径。单个 GLB、链接或 native 显现可作辅助。没有可执行的场景时，先尝试相邻状态的 Morph 或有依据的平面动画。仍受限时写该段 fallback_reason，保留有用版本并说明降级。不能把降级稿标为完整创作验收。

## 示例

下例为虚构装置，原稿只给出两部件的遮挡关系。按实际素材、设备、页数与原稿重新评分。没有尺寸和运动依据时用示意图替代实物拆解。

```json
[
 {"concept":"保留原有剖面图","effect":"still","gain":"核对尺寸","risk":"难辨遮挡","ratings":[3,3,0,2,4,5],"accuracy":5,"feasibility":5},
 {"concept":"图中定位","treatment":"graphic","effect":"time","start":"标记在总图","action":"标记移向放大的连接点","end":"局部可读","gain":"保留位置参照","risk":"核对裁切","ratings":[4,4,4,3,4,5],"accuracy":5,"feasibility":4,"routes":["morph"],"extra_pages":1},
 {"concept":"沿轴拆开","treatment":"spatial","effect":"explode","start":"闭合","action":"外壳抬起露出卡扣","end":"卡扣居中","gain":"看清遮挡","risk":"核对轴心","ratings":[5,5,5,4,4,4],"accuracy":4,"feasibility":4,"routes":["blender","three"]},
 {"concept":"检查点推理","treatment":"original","effect":"explain","start":"留出问题","action":"点击出现已核实的剖面标注","end":"两处接点并列","gain":"现场停顿提问","risk":"标注过密","ratings":[4,3,1,4,4,5],"accuracy":5,"feasibility":5,"routes":["native"]}
]
```

依据计划制作可观察的状态变化。Morph 用两个相邻状态中同名的 !! 对象，至少一个标记有可测的位置或大小变化。媒体路线将实际制作的 MP4 放在该焦点页映射的区域，核对动作与停留帧。脚本只核对技术证据，语义仍需观察。向用户简述结果和限制。

## 取材记录

真实地点、工艺和产品的段落设 real_world 为 true，在 refs 写引用 id 列表。顶层 sources 逐项写 id、basis（文件页码或可靠链接）、use（用来确认什么）、limits（精度、版权、时间或不确定处）。优先查原始资料，联网时按授权补齐相互独立的参照。只能看不能分发的资料仅用于核对。离线缺资料时保留已确认部分，未知处标示意。详见 directing.md。
