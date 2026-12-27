# 静态低模测试与复现 / Static mesh fixtures

所有示例由 Blender 脚本生成，未使用客户资产。测试目录使用新的空路径。以下命令在仓库根目录执行，输出目录必须尚不存在。

Run at the repository root with Blender on PATH. Choose fresh paths. The first command generates original geometry. The second reconstructs eligible rings on the fangs and horns and gives the jaw extra weight.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/fixtures.py -- demo-input
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- demo-input/beast.fbx --out demo-result --max-tris 4200 --auto-rings --weight Jaw=1.3
```

![Wireframe](beast-wire.png)

Linux · Blender 4.3.2 · 15 个网格对象。该次演示从 27,760 三角面降到 4,150。四视图轮廓差异为 0.328%、0.293%、0.284%、0.278%。这些是单个静态样例测量结果。不同版本和导入设置可能改变结果。眼、口、下颌是独立测试部件，未绑定或测试动作。

The demo uses 15 separate static objects. This run yielded 4,150 from 27,760 triangles. The worst of the four projected mask differences was 0.328%. Results depend on the asset, import and Blender version. The sample does not test deformation.

## Regression tests

```sh
python tests/integration.py
```

The suite runs in a temporary directory. It checks mesh and UV locks, an open bore, circular spacing, intersecting triangles, a static creature, FBX and OBJ rocks, rejected rig edits, budget failures, strict distance and mask thresholds, readback through the original auditor, output collisions and input hashes. It deliberately applies different weights and ring selection to the creature than the screenshot demo.
