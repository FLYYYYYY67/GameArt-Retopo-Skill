# 雕塑低模实测 / Sculpture study

下载 [Sculpture-Lab.html](Sculpture-Lab.html) 后用桌面浏览器打开。页面内嵌原模型和 FBX 回读的候选网格。三个视窗同步旋转，使用相同机位和光照，可切换平滑或平面着色。四边面只显示原始网格边。顶点遮蔽由实际几何采样，不使用材质纹理、法线贴图或细分。

Download the HTML and open it locally. Drag to rotate, scroll to zoom and Shift-drag to pan. Select the left mode for balanced simplification, the middle for manually targeted facial protection or the right for QuadriFlow. The comparison uses the same view and lighting, vertex ambient occlusion and no texture maps.

| Source / 输入 | Method / 方法 | Input tris | Output tris | Max mask difference | P95 distance |
| --- | --- | ---: | ---: | ---: | ---: |
| Lion Head | 均衡减面 | 46,880 | 6,200 | 0.506% | 0.50 mm |
| Lion Head | 五官保护 | 46,880 | 6,200 | 0.643% | 0.64 mm |
| Lion Head | QuadriFlow · 3,307 quads | 46,880 | 6,614 | 2.328% | 3.63 mm |
| Marble Bust | 均衡减面 | 17,456 | 4,600 | 0.270% | 0.49 mm |
| Marble Bust | 五官保护 | 17,456 | 4,600 | 0.400% | 0.62 mm |
| Marble Bust | QuadriFlow · 2,855 quads | 17,456 | 5,710 | 1.467% | 2.60 mm |

![狮首](lion-comparison.webp)
![胸像](bust-comparison.webp)

五官保护版在两个模型上分别保住了 982 和 761 个手动圈定的顶点位置，局部眼睑更清楚，但鬃毛或肩部的几何误差增加。眼口特写优先看保护版，远景可选均衡版。四边面重建的轮廓误差更大，仍需手工恢复眼口细节。四边面版使用独立的三角面上限。

![特写](details.webp)
![四边面拓扑](quad.webp)

Measurements are from one Linux run in Blender 4.3.2. The mask metric is the largest symmetric difference divided by the union across four 420 px orthographic views. P95 is the 95th percentile of sampled bidirectional surface distances, assuming one Blender unit per meter. Results are static geometry candidates. The quad meshes use separate budgets and lose fine facial details. No deformation, baking or UV suitability is implied.

## 来源和授权 / Sources

- Tina · [Lion Head](https://polyhaven.com/a/lion_head) · [FBX](https://dl.polyhaven.org/file/ph-assets/Models/fbx/1k/lion_head/lion_head_1k.fbx). Original 47,214 tris. Separate the independent 334-triangle pedestal before comparison. It contacts the sculpture and the combined mesh triggers the intersection check.
- Rico Cilliers · [Marble Bust 01](https://polyhaven.com/a/marble_bust_01) · [FBX](https://dl.polyhaven.org/file/ph-assets/Models/fbx/1k/marble_bust_01/marble_bust_01_1k.fbx). Full object and integral plinth.
- Both models are [CC0 assets from Poly Haven](https://polyhaven.com/license). The embedded meshes were converted and simplified for this demonstration. The repository MIT license applies to the code and documentation.

## 复现 / Reproduce

Save the two source files as `lion_head.fbx` and `marble_bust_01.fbx`. From the repository root, use new output directories and Blender on PATH. QuadriFlow can vary by run or build. The example coordinates are specific to these files.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P examples/prepare_lion.py -- lion_head.fbx lion.fbx

# POSIX shell
run_sculpture_study() {
  blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "$@"
}
run_sculpture_study lion.fbx --out lion-tri --max-tris 6200 --feature-factor 0.0001
run_sculpture_study lion.fbx --out lion-focus --max-tris 6200 --feature-factor 0.0001 --protect -.082 -.096 .158 .0336 --protect .082 -.101 .16 .0336 --protect 0 -.232 .05 .0469 --protect 0 -.219 -.02 .0399
run_sculpture_study lion.fbx --out lion-quad --max-tris 8400 --mode quad --quad-seed 1
run_sculpture_study marble_bust_01.fbx --out bust-tri --max-tris 4600 --feature-factor 0.0001
run_sculpture_study marble_bust_01.fbx --out bust-focus --max-tris 4600 --feature-factor 0.0001 --protect -.121 -.208 .265 .0343 --protect .005 -.228 .258 .0336 --protect -.088 -.28 .17 .0287 --protect -.077 -.259 .125 .0336
run_sculpture_study marble_bust_01.fbx --out bust-quad --max-tris 5900 --mode quad --quad-seed 2
```

## 回归测试 / Regression tests

`python tests/integration.py` runs a separate procedural fixture suite in a temporary directory. It checks planar reduction, circular sections, locks, protected positions, QuadriFlow, rig refusal, error thresholds, FBX round trips and source hashes. It needs no network access or downloaded model.
