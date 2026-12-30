# 游戏美术低模拓扑 Skill

[English](README.md) · [MIT 许可](LICENSE) · 作者 **两条鱼**

适用于游戏资产的高模重拓、低模制作与优化、LOD 规划，以及 UV 和烘焙检查。根据项目需求制定网格版本和三角面预算，不设固定面数或减面比例。

![狮首原模型、四边面重建和闭合环线](examples/guided-lion.webp)

[打开离线三维对照文件](examples/Sculpture-Lab.html) · [实测结果与复现步骤](examples/README.md)

下载 HTML 后用浏览器打开，选择“五官特写”和“同预算对照”。三个视窗同步旋转，金色线条来自 FBX 回读后的真实网格边。可以切换均衡减面、手动保护、自动保护、普通四边面和引导四边面。两件雕塑来自 [Poly Haven](https://polyhaven.com/license)，按 CC0 使用。

## 安装与使用

1. 下载仓库 ZIP 并解压，找到直接包含 [SKILL.md](retopo-for-baking/SKILL.md) 的 `retopo-for-baking` 文件夹。
2. 将这个文件夹复制到个人技能目录。Windows 默认位置为 `%USERPROFILE%\.codex\skills\`，macOS 和 Linux 为 `~/.codex/skills/`。自定义了 CODEX_HOME 时使用其下的 skills 文件夹。已有同名版本请先备份。
3. 在模型项目中开启新的 Codex 会话，指出输入文件和目标用途。

**第一人称道具**

> 用 $retopo-for-baking 检查当前目录的武器 FBX。分别评估瞄准、换弹和第三人称远景，给出分件预算和依据。先做分析，保留原文件。

**带表情的生物**

> 用 $retopo-for-baking 检查这只角色的张嘴动作，逐侧核对牙齿、口腔和嘴角环线。找出需要改几何的区域，再安排 UV 与局部试烘。

**模块化场景**

> 用 $retopo-for-baking 评估街道模块。对比近景拐角和远景天际线，考虑同屏实例与材质槽，分开报告各级 LOD 的实际三角面数。

## 包含哪些能力

- [预算与游戏流程](retopo-for-baking/references/project-budget.md) 涵盖近景、远景、移动端、VR、群体和多机位。
- [分类布线](retopo-for-baking/references/asset-types.md) 涵盖硬表面、有机物、生物、人物和混合资产。
- [UV 与试烘](retopo-for-baking/references/bake.md) 帮助区分轮廓缺失、投射串面、切线差异和显示问题。

## V2.1 预览版 · 自动生成静态低模

在 Blender 4.3.2 上用可信的静态 FBX、OBJ 测试。无需另装插件。复制整个 Skill，保留 `scripts` 和 `templates`。

> 用 $retopo-for-baking 分析 prop.fbx，按整件 2,000 三角面的上限生成静态道具低模。锁定 Trigger，导出 FBX 和 Blender 文件，给我看线框、四视图轮廓差异和回读结果。

> 用 $retopo-for-baking 检查正面头像的五官定位。确认区域准确后，在项目预算内分别试做自动保护和引导式四边面，给我能旋转的离线对照页。四边面试作可舍弃原 UV 和材质。

在仓库根目录可直接运行。以下面数和名称只用于示例。每次使用新的输出目录。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_check" --analyze
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_v01" --max-tris 2000 --lock "Trigger" --viewer
```

分析模式会生成源模型四视图和零件统计。制作模式会按零件分配预算，支持特征加权简化、规则圆截面重建、误差超限重试和候选回退。打开 `report.md` 查看图片和数据。检查 `report.json` 的 `status`，`candidate` 仅表示通过已配置的自动检查，`review` 需要继续处理。未指定门槛时只报告偏差。

[自动制作参数与验收规则](retopo-for-baking/references/automatic.md) · [可复现的测试案例](examples/README.md)

| 目的 | 用法 | 核对要点 |
| --- | --- | --- |
| 快速看形 | `--mode fast` | 保留 FBX 回读与检查图 |
| 曲面减面 | `--mode adaptive` | 在同一预算下比较三轮锐边权重和几何误差 |
| 保住五官细节 | `--analyze --portrait`，检查后用 `--portrait --max-tris N` | 正面朝 −Y，Z 向上。查看定位图和保护点缺失数 |
| 只改局部 | `--local X Y Z R` | 核对球外和跨界面的连接、点位、材质槽与 UV |
| 对称物件 | `--symmetry X` | 仅对有镜像关系的输入启用，沿局部轴验证位置和面连接 |
| 静态四边面 | `--mode quad` 或 `--mode guided --portrait` | 单一闭合连通网格。引导版检查每圈面连接，保留可选的环线顶点组 |
| 离线检查 | `--viewer` | 在浏览器打开输出目录里的 `review.html`。内嵌真实几何，请按原模型授权范围分享 |

![均衡减面与自动五官保护](examples/auto-detail.webp)

保留细节时用 `--protect` 手动保护球内点位。需要在其他部位引导四边面时用 `--mode guided --guide X Y Z R`。所有球的坐标相对于世界包围盒中心，按最长边归一化。

四边面重建会丢弃原 UV、材质与逐点对应。正面定位依赖几何启发式，闭合边环不能保证表情和关节变形。自动流程限静态网格。绑定、UV 重展、烘焙和引擎表现需单独验证。

## 可选的 Blender 检查

已在 Blender 4.0.2 测试。将 Blender 加入 PATH，在仓库根目录执行以下命令，替换末尾的文件路径。

```sh
blender --background --factory-startup --python-exit-code 1 --python retopo-for-baking/scripts/audit_fbx.py -- "path/to/low.fbx"
```

脚本在独立后台场景读取可信的低模 FBX，不写回模型。输出中查找 `RETOPO_AUDIT`，其后的 JSON 包含多边形与三角面统计、边界、非流形和活动 UV 数据。

仅当整份 FBX 有明确三角面硬上限时，追加 `--max-tris N` 并将 N 替换为项目上限。检查结果里的 `over_budget`，脚本成功运行不代表预算通过。多个互斥 LOD 需要分开核算。轮廓、变形、UV 重叠和实际烘焙效果仍需单独验证。

反馈问题时请注明软件版本、镜头用途、预期与实测结果。分享前移除私人路径和未获授权的项目资料。仓库中的外部作品链接仅作参考。
