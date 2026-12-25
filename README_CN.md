# 游戏美术低模拓扑 Skill

[English](README.md) · [MIT 许可](LICENSE) · 作者 **两条鱼**

同一把武器在第一人称瞄准时，瞄具的内圈可能占据画面中心。换到远处其他玩家手里，枪托和枪管的外轮廓更重要。这个 Codex 技能会先看镜头、动作和平台，再判断哪些地方值得加面、哪些细节可以交给贴图。

**没有默认面数，也没有固定减面比例。** 适合高模重拓、已有低模优化、无高模制作、LOD 规划和烘焙问题排查。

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

当前版本提供 Codex 工作流和可选检查脚本。实际制作依赖可用的建模与烘焙工具及源文件。没有内置一键自动重拓算法，也无需安装 Blender 插件。

## 可选的 Blender 检查

已在 Blender 4.0.2 测试。将 Blender 加入 PATH，在仓库根目录执行以下命令，替换末尾的文件路径。

```sh
blender --background --factory-startup --python-exit-code 1 --python retopo-for-baking/scripts/audit_fbx.py -- "path/to/low.fbx"
```

脚本在独立后台场景读取可信的低模 FBX，不写回模型。输出中查找 `RETOPO_AUDIT`，其后的 JSON 包含多边形与三角面统计、边界、非流形和活动 UV 数据。

仅当整份 FBX 有明确三角面硬上限时，追加 `--max-tris N` 并将 N 替换为项目上限。检查结果里的 `over_budget`，脚本成功运行不代表预算通过。多个互斥 LOD 需要分开核算。轮廓、变形、UV 重叠和实际烘焙效果仍需单独验证。

反馈问题时请注明软件版本、镜头用途、预期与实测结果。分享前移除私人路径和未获授权的项目资料。仓库中的外部作品链接仅作参考。
