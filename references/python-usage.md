# Python脚本接口

使用项目既有解释器。`scripts/figure_style.py`依赖matplotlib、numpy和Pillow；`scripts/audit_pdf.py`的PyMuPDF是独立可选审计依赖。缺少可选依赖不等于检查通过。不要为了运行审计修改现有工具环境。

```python
import sys
from pathlib import Path

# 将当前skill的scripts绝对路径加入搜索路径；不要在项目中硬编码他人电脑路径。
sys.path.insert(0, str(skill_directory / "scripts"))
from figure_style import create_figure, finish_and_export

fig, axes = create_figure(count=2, columns=2, ratio="4:3", line_width=.5)
axes[0].plot(x, y, label="Model")
axes[0].set_xlabel("Frequency (MHz)")
axes[0].set_ylabel("Response (a.u.)")
axes[0].legend(loc="upper right")
axes[1].scatter(observed_x, observed_y, facecolors="none", edgecolors="black", s=9)
axes[1].set_xlabel("Frequency (MHz)")
axes[1].set_ylabel("Response (a.u.)")
finish_and_export(fig, axes, Path("figures/comparison"), source_files=[data_path])
```

## 参数与几何

- `create_figure(count=1, columns=1, width_mm=None, ratio="4:3", line_width=.5, margins_mm=None)`。
- 单列默认80 mm，可指定100 mm；两列固定70 mm，三列固定46 mm。多行由count自动计算，未用单元格为空，不生成空子图。
- ratio支持`4:3`、`16:9`、`3:1`，每个单元格高度为宽度除以比例。每个单元格包含坐标文字、图例和编号；在固定画布内保留必要文字间距，减少无效留白，不强制坐标框或文字之间的间距为零。
- margins_mm按左、右、下、上给定，默认14、2、11.5、4.5 mm；46 mm子图默认左边距13 mm。窄矮图若没有正的绘图区则报错，不能为了返回图形而偷偷改字号、尺寸或间距。
- 不同长度坐标名、外置共享图例、色标、跨列子图等复杂布局可手动建立，但须保留SKILL.md的尺寸约定并记录实际单元格边界。默认助手脚本不是禁止其他合理布局。
- 多图编号位于完整子图左上方，最终绘制后按纵轴标签实际文字边界左对齐；纵轴标题为空时回退到最左侧纵轴刻度文字，无刻度文字时采用坐标框左缘。编号不参与自动增宽，顶部在完整单元格内预留0.4 mm。
- 图例优先右上，放不下时在现有空白区域居中，逐子图微调以避开数据。
- 不使用tight_layout、constrained_layout或bbox_inches="tight"覆盖已经确定的物理版式。

## 格式与QA

`finish_and_export(fig, axes, prefix, formats=("pdf","svg","png","tiff"), source_files=(), raster_dpi=600, categorical_axes=())`：

1. 根据最终主刻度在每个连续坐标轴的相邻主刻度之间放一个次刻度，对数轴按变换中点处理。分类轴请传入`categorical_axes=[(axes[0],"x")]`。
2. 按纵轴标签左缘放置多图编号，核对字号、线宽、图例框、标题、画布裁切、文字重叠、数据曲线穿过文字及绘图区对齐。
3. 先保存QA预览及JSON；可靠问题阻止正式导出，保留预览便于修复。散点符号、热图、图片、色标和图例空白区域仍需视觉检查，不宣称程序覆盖所有遮挡。
4. 默认导出PDF、SVG、600 dpi TIFF及同尺寸PNG。图用于Markdown时，同步更新文档所引用的PNG预览；可按明确交付范围指定formats。这些导出均保持精确画布。另存灰度QA预览及输入签名。

导出完后检查PDF：

```powershell
python <skill目录>/scripts/audit_pdf.py figures/comparison.pdf --size-mm 140 52.5 --json-out figures/comparison.pdf-qa.json
```

该审计核对整页物理尺寸、真实文字字号、中文与英文实际字体及页面裁切；缺PyMuPDF返回未验证，不假装通过。数据正确性、统计意义、散点遮挡和图例是否读得懂仍须人工复核。

开发或迁移环境时可运行：

```powershell
python <skill目录>/scripts/verify_examples.py --output-dir <临时核验目录>
```

测试使用明确标注的构造数据，不作为研究结果。会检查单图无标号、多图编号与纵轴标签左缘对齐、混合字体、固定画布内保留必要文字间距、TIFF的600 dpi元数据、对数轴单次刻度、分类轴无伪次刻度、输入未改变及错误布局被拦截。
