# 雕塑低模实测 / Sculpture study

下载 [Sculpture-Lab.html](Sculpture-Lab.html) 后用浏览器打开。点“五官特写”，再选“同预算对照”。左侧换成同一上限下的普通版，中间为当前低模，右侧显示实际网格边。再次点击回到原模型。可拖动同步旋转，滚轮缩放，按住 Shift 拖动平移。点击“环线高亮”或“保护区高亮”查看金色标记。对照页内嵌几何，不需要联网。

Download the HTML and open it locally. Select **五官特写** for a close-up and **同预算对照** for a baseline at the same triangle cap. Drag to rotate, scroll to zoom and Shift-drag to pan. The meshes share a camera, lighting and geometry-based ambient occlusion. The viewer uses no texture maps, normal maps or subdivision.

## 四边面重建 / Quad reconstruction

![普通重建、引导重建和闭合边环](guided-detail.webp)

| 模型 / Source | 方法 / Method | 输入 tris | 上限 | 实际 tris | Quads | 最大轮廓差异 | P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lion Head | 普通 / Quad | 46,880 | 6,614 | 6,224 | 3,112 | 2.370% | 3.77 mm |
| Lion Head | 引导 / Guided | 46,880 | 6,614 | 6,588 | 3,294 | 1.621% | 2.00 mm |
| Marble Bust | 普通 / Quad | 17,456 | 5,710 | 5,136 | 2,568 | 1.447% | 2.78 mm |
| Marble Bust | 引导 / Guided | 17,456 | 5,710 | 5,678 | 2,839 | 0.702% | 1.26 mm |

两种方法使用同一输入、三角面上限和起始种子 3。实际生成的面数不同。两件引导版均在双眼、鼻部和嘴部生成合计 26 圈闭合边环。FBX 回读逐圈验证了相邻四边面的连接，在低模 Blender 文件中可按 `Band_` 顶点组选择。普通版狮首有一处初始翻折，局部修正后为零。引导版狮首还剩 3 个角点法线偏离面法线超过 60° 的四边面，未达到 90°。复核鼻翼、唇缘和鬃毛的折面。

Both modes use the same cap and starting seed. The guided versions used more of the available triangles. Both produced 26 verified loops across four regions. These are closed surface patches for static meshes. They do not establish an eyelid opening, an oral cavity or deformation-ready edge flow. Both modes discard existing UVs and materials.

## 五官保护 / Feature protection

![相同实际面数下的自动保护](auto-detail.webp)

| 模型 / Source | 方法 / Method | 实际 tris | 保护点位 | 最大轮廓差异 | P95 |
| --- | --- | ---: | ---: | ---: | ---: |
| Lion Head | 均衡 / Balanced | 6,200 | — | 0.506% | 0.50 mm |
| Lion Head | 手动 / Manual | 6,200 | 982 | 0.643% | 0.64 mm |
| Lion Head | 自动 / Automatic | 6,200 | 1,044 | 0.650% | 0.65 mm |
| Marble Bust | 均衡 / Balanced | 4,600 | — | 0.270% | 0.49 mm |
| Marble Bust | 手动 / Manual | 4,600 | 761 | 0.400% | 0.62 mm |
| Marble Bust | 自动 / Automatic | 4,600 | 615 | 0.365% | 0.60 mm |

自动定位只读取正面几何。眼睑、鼻翼和嘴唇保留了更多点位，外围误差增加。近景优先检查自动保护版，远景可选均衡版。金色线条连接已保留的保护顶点。四边面和边折叠使用不同预算，不能直接比较各自的面数收益。

The measured trade-off is local detail versus global accuracy. All protected source positions were found after export in these examples. Distances are the 95th percentile of sampled bidirectional surface distances, assuming one Blender unit per metre. The silhouette metric is the largest symmetric difference divided by the union across four fixed 420 px orthographic views. Numbers are from one Linux run with Blender 4.3.2. Repeated runs or other builds can differ.

## 局部返工 / Local edits

在同一狮首上仅简化指定球内的区域，整件从 46,880 降到 44,500 三角面。回读核对了 21,098 个外围和跨界面，包括顶点位置、连接顺序、材质槽索引和每个面角的 UV。这个测试单独检查局部返工，未纳入五种展示模式。

## 来源和授权 / Sources

- Tina · [Lion Head](https://polyhaven.com/a/lion_head) · [FBX](https://dl.polyhaven.org/file/ph-assets/Models/fbx/1k/lion_head/lion_head_1k.fbx). Original 47,214 tris. Separate the independent 334-triangle pedestal before comparison. It contacts the sculpture and the combined mesh triggers the intersection check.
- Rico Cilliers · [Marble Bust 01](https://polyhaven.com/a/marble_bust_01) · [FBX](https://dl.polyhaven.org/file/ph-assets/Models/fbx/1k/marble_bust_01/marble_bust_01_1k.fbx). Full object and integral plinth.
- Both models are [CC0 assets from Poly Haven](https://polyhaven.com/license). The embedded meshes were converted and simplified for this demonstration. The repository MIT license applies to the code and documentation.

## 复现 / Reproduce

将下载的原始文件命名为 `lion_head.fbx` 和 `marble_bust_01.fbx`，放进 `sources` 文件夹。在仓库根目录运行，要求系统 Python 和 Blender 在 PATH 中。第二个目录必须是新目录。

Save both original FBX files in `sources` under the names above. From the repository root, run the optional offline regression. It splits the pedestal, analyzes the guides, builds both baselines and automatic variants, checks the editable vertex groups, tests the local edit and writes individual viewers and `summary.json`. It never downloads assets.

```sh
python tests/sculptures.py sources study
```

若只想试一个版本，使用以下命令。手动保护球仅适用于本页样例。不要把下列参数作为其他模型的默认预算或区域。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P examples/prepare_lion.py -- lion_head.fbx lion.fbx
run_sculpture_study() {
  blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "$@" --viewer
}
run_sculpture_study lion.fbx --out lion-plan --analyze --portrait
run_sculpture_study lion.fbx --out lion-balanced --max-tris 6200 --feature-factor .0001
run_sculpture_study lion.fbx --out lion-auto --max-tris 6200 --portrait
run_sculpture_study lion.fbx --out lion-quad --max-tris 6614 --mode quad --quad-seed 3
run_sculpture_study lion.fbx --out lion-guided --max-tris 6614 --mode guided --portrait --quad-seed 3
run_sculpture_study lion.fbx --out lion-local --max-tris 44500 --feature-factor .0001 --local 0 -.12 .10 .17
run_sculpture_study marble_bust_01.fbx --out bust-balanced --max-tris 4600 --feature-factor .0001
run_sculpture_study marble_bust_01.fbx --out bust-auto --max-tris 4600 --portrait
run_sculpture_study marble_bust_01.fbx --out bust-quad --max-tris 5710 --mode quad --quad-seed 3
run_sculpture_study marble_bust_01.fbx --out bust-guided --max-tris 5710 --mode guided --portrait --quad-seed 3
run_sculpture_study lion.fbx --out lion-focus --max-tris 6200 --feature-factor 0.0001 --protect -.082 -.096 .158 .0336 --protect .082 -.101 .16 .0336 --protect 0 -.232 .05 .0469 --protect 0 -.219 -.02 .0399
run_sculpture_study marble_bust_01.fbx --out bust-focus --max-tris 4600 --feature-factor 0.0001 --protect -.121 -.208 .265 .0343 --protect .005 -.228 .258 .0336 --protect -.088 -.28 .17 .0287 --protect -.077 -.259 .125 .0336
```

## 回归测试 / Regression tests

`python tests/integration.py` runs a separate fixture suite in a temporary directory. It checks planar reduction, circular sections, locks, regional edits, symmetry, protected positions, guided and ordinary quad meshes, partial guides, rig refusal, error thresholds, exported geometry, embedded viewer counts and source hashes. It needs no network access or downloaded model.
