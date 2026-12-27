# 静态低模候选制作

适用于能运行 Blender 的 Codex。已在 Linux 和 Blender 4.3.2 上实测。使用 Blender 自带的 Python、NumPy 和 FBX 导入导出工具。只读取可信的静态 FBX 或 OBJ。以仓库根目录为例，安装后将脚本路径换成该 Skill 内的实际绝对路径。含空格的路径和对象名要加引号。

## 先看源模型

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_check" --analyze
```

打开 `source.png` 看正、右、顶、斜四视图，读 `report.json` 的 `source` 和 `issues`。按导入后的准确名称选择零件，含 Blender 自动追加的编号。确认独立物体、单位、开口和细节。建议方法按几何特征判断，不推断部件语义。FBX 有骨架、动画、形态键或修改器时只能分析。OBJ 不包含原工程的绑定信息，已知是变形资产时不要通过换格式绕开保护。

只要求分析或明确要求确认后制作时，到此停止。实际制作前须有明确的整件三角面上限或用户同意的试作预算。互斥的 LOD、替换件、隐藏备用件、碰撞体和高低模混装输入要先拆分。

## 制作

下面的数值和对象名只适用于仓库测试件。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_v01" --max-tris 2000 --lock "Trigger"
```

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "beast.fbx" --out "beast_v01" --max-tris 4200 --auto-rings --weight "Jaw=1.3"
```

| 选项 | 使用条件 |
| --- | --- |
| `--out DIR` | 必须是新目录。每次运行换版本号。退出失败时，即使目录里已有模型也不能作为成品。 |
| `--max-tris N` | 正整数。按导入的全部网格对象计数。过低时可能拒绝生成或标为待复核。 |
| `--mode game` | 默认。对平面较多的物件先尝试合并共面区域，再进行特征加权的边折叠。最多三轮。 |
| `--mode fast` | 跳过平面预处理，最多两轮。仍保留回读和出图。 |
| `--lock NAME` | 整件保留并扣除其预算。回读核对顶点顺序和世界坐标、面连接、UV 层名和坐标。局部优化时可锁定其余对象。 |
| `--weight NAME=FACTOR` | 调整对象分配权重。默认依据原三角数、尺寸和锐边比例。提高权重不会保证精确面数。 |
| `--rings NAME` | 对指定零件按圆心、半径和相位重建等角截面，保留各层与通孔。结构不符会停止。 |
| `--auto-rings` | 对识别到的合格截面启用重建，跳过锁定件。其他物体沿用简化策略。 |
| `--max-distance D` | 用 Blender 场景单位指定每件双向采样最大距离上限。 |
| `--max-mask-error E` | 0 到 1 的小数。每视图允许的轮廓像素异或数除以并集像素数。 |

锁定、权重、指定截面可以重复传入。环线重建限单一封闭零件、局部 XY 平面内的规则圆截面、同点数连续四边面带，端部为平面封盖或闭合回路。局部 Z 轴可倾斜于世界轴。要求无 UV、无顶点色、最多一个材质。封盖可为多边形。切勿用于任意雕刻、三角化管件、椭圆或眼口变形环。普通简化会改变布线、UV 和法线，不能承诺保留手绘资产。输出为扁平的静态网格集合，不保留父子层级、动画、材质工程、外部贴图或自定义法线的完整交接。

## 读报告并判断

1. 成功执行应打印 `RETOPO_RESULT`。检查 `report.json` 中的 `status`。只有 `candidate` 表示通过已启用的自动检查。`analysis` 没有交付低模，`review` 要列出全部 `issues`，不可宣称通过。未提供距离或轮廓门槛时只测量，不做对应的通过承诺。
2. 核对 `before`、`limit`、`after`、`roundtrip_ok` 和 `parts`。导出 `low.blend` 和 `low.fbx` 后，新场景回读 FBX。检查对象、三角面、连通块、欧拉特征数、边界环、非流形、零面积、相交等。相交筛查限单件内部无共享顶点的三角面，超过 5 万面时该字段为 null。薄长面仅统计，不自动判错。
3. 逐行看 `compare.png` 的高模、低模和轮廓叠加。红色为缺失，青色为新增。检查 `wire.png` 可见线框，`heat.png` 显示可见低模到整件源模型的距离，色标上限为包围盒对角线的 1%。相邻表面可能掩盖错误。四张 420 像素正交视图只用于初筛，实际镜头、剖面、倒角高光和小孔需另查。
4. `parts.*.distance` 按同名零件双向采样，每方向最多各 6000 个顶点和三角形重心。记录最大值、95 分位、均方根和最差采样点世界坐标 `peak_world`。采样会漏掉局部问题。
5. 查看 `attempts` 与 `selected`。超预算会调整配额，误差超限时可提高偏差区域的折叠代价并重新分配面数。候选优先满足总预算和检查要求，再按误差选优。每轮记录指标，只保存选中网格。仍失败时定位部件，尝试锁定或增加权重并另存。不能解决时报告原因和手工修改建议。
6. 遇到面部、骨骼变形、精确 UV 保留、烘焙、引擎或全四边面需求，单独按对应指南检查。报告已测项和未测项。
