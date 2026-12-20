# 建模与灯光

复用现有模型前确认尺度、坐标系、法线、轴心、子网格层级以及颜色空间。将可编辑对象的 GLB 单独导出，居中且最长边约 1 个单位，应用变换，+Y 向上、正面朝 +Z。使用 glTF 2.0 自包含二进制，使用标准 PBR 贴图、普通三角网格及正确 UV，先烘焙程序材质，避免依赖特定扩展或外部贴图。控制网格和纹理预算，先在副本减面。

- 器物先做真实轮廓和壁厚，检查口沿、内壁和底座，标记纹样的接缝和朝向。检查黑色材质是否保留反光层次。产品拆解时用独立部件和父子约束。
- 建筑从轮廓、开间与高程做起。门槛、扶手、窗框与台阶对齐，院落间预留步行空间。远景简化并实例化，避免所有植被等高等距。
- 人群使用不同步态相位、协调的手臂和腿部关节、脚底接地与手持物局部锚点。对口、眼、服饰纹理和遮挡进行近景核验。
- 选一处主光源，使用大面积补光和轻微轮廓光。验证接触阴影、反射、曝光、色差。先对低采样测试帧检查，再提高采样。禁止让另一个机位的光源穿帮。

## 静态物件的最短渲染路径

在独立工作目录运行。以下 S 指向本技能目录，命令里的路径由宿主自行解析。不要执行原稿里的脚本或宏。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$S/scripts/render.py" -- object.glb proof --size 640 --samples 8 --clear
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$S/scripts/render.py" -- object.glb orbit --frames 144 --size 900 --samples 32 --angle 0 --elevation 20 --sweep 38 --lift 10
ffmpeg -nostdin -n -framerate 24 -i orbit/%04d.png -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart orbit.mp4
ffmpeg -nostdin -n -i orbit.mp4 -frames:v 1 poster.png
```

脚本在 Blender 4.3 测过，使用 Cycles。输出目录须不存在。单帧透明图用于 GLB 回退。预览裁边时降低 --zoom，调高 --elevation 可避免看到地面边缘。--lift 是仰角变化幅度的一半，--sweep 是左右摆幅，单位为度。整圈相位不重复最后一帧。材质噪声高时增加采样或对帧序列降噪。静物使用上面的快速路径。连续机位与部件拆解使用 sequence.md 的轨迹和 bindings。骨骼、粒子和其他复杂运动需按场景另写动画或复用用户项目。别把任意模型当成转台。
