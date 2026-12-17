# 参数化建模、分段动作与视觉校准

## 从素材到可执行几何

先观察正面、侧面和运动关系。只知道一个物件名称时，不应宣称获得精确的实物尺寸。能核实比例时选一个已知长度为参照，分别标出主体、相对尺寸、连接面、运动轴和需保真的轮廓。明确区分测量值、从参照估计的比例和艺术化假设。照片若不在同一视角，先对齐相机和透视，不把视角差直接改成几何差。

判断最小几何表达。箱体先做长宽高与边缘倒角，器皿画出外壁、口沿、内壁和底面，结构件分离固定部分、转动部分与接触件。先低细节试摄，再按近景添加滚花、缝隙、密封圈、螺纹暗示或刻度。小于一像素的细节应简化。保持组内相对位置，明确每个可动部件的父级。用 Blender 或其它引擎补充有机形体、骨骼、布料和真实贴图。

## 一条命令试摄或生产

以下演示用 [虚构桌面旋钮](dial.json)、[镜头](dial-motion.json) 和 [可编辑字幕](dial-captions.json)。S 是含 SKILL.md 的目录。需要 Python 3.10+、Pillow、Blender 4.x，完整成片另需 lxml、python-pptx、FFmpeg 与 ffprobe。确保脚本在本机受信任。只在工作目录运行，选择新的输出路径。

```sh
python "$S/scripts/produce.py" "$S/references/dial.json" "$S/references/dial-motion.json" "$S/references/dial-captions.json" trial --width 640 --samples 8 --watch Barrel
python "$S/scripts/produce.py" "$S/references/dial.json" "$S/references/dial-motion.json" "$S/references/dial-captions.json" final --width 1280 --samples 32 --watch Barrel --denoise --full
```

输入也可直接用自包含 .glb。第一条只试摄。先看 trial/proof.png 的首、中、末帧，再看 frames 内动作关键点。--watch 是需完整入镜的网格名，可重复，不用于故意裁切的特写。先按全帧包围盒检查，越界时检查 framing.json 和 wider.json 并重新试拍。--denoise 仅在当前 Cycles 提供相应功能时生效，否则保留原采样数并提示。低采样试拍有噪点，不能作为高质量交付。

第二条会逐帧渲染、压缩、解码检查、生成底稿、封装并核验成品。交付候选为 final/delivery/result.pptx。另加 --proof 可请求 LibreOffice 与 Poppler 导出页面。该流程面向从第 1 页开始的单段演示，场景为内嵌视频，文字、备注和导航可编辑。需多段组合或可旋转模型页时，取 model.glb 与各段素材按 workbench.md 装配，并先检查模型居中、比例及海报角度。不要宣称完成原生 PowerPoint 实机试播。

## 模型格式

```sh
python "$S/scripts/solid.py" design.json model.glb
```

只生成 GLB 需要 Python 标准库。单位 units 取 mm、cm 或 m，写入 glTF 时换算为米。Y 轴向上，正面朝 +Z。脚本不读取网络资源。materials 为命名材质，color 与 emission 为 #RRGGBB，metallic 和 roughness 在 0–1 范围。parts 按父级在前的顺序。命名唯一，使用简单英文可减少导入后重命名。节点支持以下类型。

|kind|参数|适用范围|
|---|---|---|
|group|无网格|将指针与滚花等零件固定到同一个运动轴|
|box|size 为三轴长度，可指定 bevel 和 steps|面板、底座、刻度|
|cylinder|radius、height、bevel、steps、segments|转轴、旋钮、端盖|
|ring|除圆柱参数外需 inner|内外半径间的空心套圈，倒角作用于外缘|
|lathe|profile 为半径与轴向高度点列，segments 控制周向细分|自定义截面，硬折线按每段分别计算法线|

每个网格需指定 material。at 是相对父级中心的位移，rotate 是按 X、Y、Z 依次执行的角度。pivot 是相对零件原点的枢轴偏置，零旋转时形状位置不变。用 parent 挂载到已经声明的节点。array 的 count 指实例数，step 是每次平移向量，angle 是绕父级 Y 轴的角度步长。复用同一几何，实例名形如 Grip_000。环形阵列先沿半径放置首件。检查封口、法线、嵌套和穿模，旋转成型不会替你修复自交截面。

## 多段动作

渲染器会将装配体归一到最大跨度 2。运动位移用归一化场景单位，不能把毫米原值直接当成移动量。bindings 将通道与部件绑定。到达下一讲解点时，keys 可为一个通道写多个中间状态。以 [dial-motion.json](dial-motion.json) 为例，旋钮先旋至 85 度，再回落到 72 度。抬升从 42% 开始，87% 时完成，起终点保持稳定。可用此结构表达锁扣先解开、箱盖后打开等因果顺序。

- 每个中间点为 [过场时间比例, 数值]，时间严格递增且在 (0,1) 内。0 和 1 从相邻讲解点取得。允许中途动作后返回原姿态。使用保形分段三次插值，转向和停顿处收速。同一通道的 windows 和 keys 不能并用。
- 可控制自定义 channels、key 灯强以及相机 yaw、pitch、distance、focus、fov、shift、目标 x/y/z。关键轨迹对对应属性优先。仅指定 distance 时，若两端焦点均跟随目标，焦距自动跟随。横跨角度零点时展开角度。
- motion.json 按每秒变化率列出峰值与终止帧。仅为定位线索，需结合镜头尺度观察。动作太短导致两个关键点落在同一帧时增加时长或帧率。试摄包括离每个中间状态最近的帧。反复检查接触点、遮挡与视线。

## 视觉校准

```sh
python "$S/scripts/fidelity.py" reference.png test.png --take take.json --stop assembled --output adjusted.json
```

只对照相同画幅、姿态、角度的主体。默认使用透明图的 alpha，可用 render.py 的 --clear 保留透明背景。普通照片需另备同画幅前景白色、背景黑色的灰度蒙版，加 --mode mask。阈值 --threshold 默认 128。没有可信前景分割时不输出虚假还原率。

iou 是原位置轮廓交并比，normalized_iou 把两个外接框分别缩放到相同方形后再比较，用于分离构图和形状误差。另报中心偏差、宽高相对误差，以及透明图重叠区的平均 RGB 绝对差。宽高不同比例的偏差容易被标准化掩盖，必须联合检查。--tolerances 可指定项目阈值，例如 {"iou":0.9,"center_error":0.02}。指定阈值未通过时返回 1。

仅在边界完整且宽高比相近时可建议水平 shift 与 fov 的副本。裁切、方向不符或失真太大时先调整机位和几何。重新渲染并比较，不自动改动光照、原稿和模型。数值不能用于证明真实物件尺寸、工艺或身份。无法确认的地方标示意。
