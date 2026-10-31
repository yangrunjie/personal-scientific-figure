"""个人科研绘图：固定物理尺寸、混合字体、单次刻度及可追溯导出。"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import warnings

import matplotlib as mpl
from matplotlib import font_manager, colors
from matplotlib.lines import Line2D
from matplotlib.text import Text
from matplotlib.ticker import FixedLocator, MaxNLocator, NullFormatter, NullLocator
import numpy as np

WIDTHS = (0.25, 0.5, 0.75, 1.0, 1.5)
RATIOS = {"4:3": 4/3, "16:9": 16/9, "3:1": 3.0}
PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000")
MM_PER_INCH = 25.4


class FigureStyleError(ValueError):
    """图形不满足规范时保留具体原因。"""


def configure_style(line_width=.5):
    """检查真实字体文件，不静默替换宋体或Times New Roman。"""
    if line_width not in WIDTHS:
        raise FigureStyleError(f"线宽须从{WIDTHS}中选择。")
    fonts = {}
    for name in ("Times New Roman", "SimSun"):
        try:
            fonts[name] = font_manager.findfont(name, fallback_to_default=False)
        except ValueError as exc:
            raise FigureStyleError(f"缺少字体{name}；请先解决字体来源，不能静默替换。") from exc
    mpl.rcParams.update({
        "font.family": ["Times New Roman", "SimSun"], "font.size": 9,
        "axes.labelsize": 9, "axes.titlesize": 9, "xtick.labelsize": 9,
        "ytick.labelsize": 9, "legend.fontsize": 9, "legend.title_fontsize": 9,
        "figure.titlesize": 9, "figure.labelsize": 9, "axes.linewidth": .5,
        "lines.linewidth": line_width, "lines.markersize": 3,
        "lines.markeredgewidth": .5, "axes.prop_cycle": mpl.cycler(color=PALETTE),
        "axes.grid": False, "axes.unicode_minus": True,
        "xtick.direction": "in", "ytick.direction": "in",
        "xtick.top": True, "ytick.right": True,
        "xtick.major.size": 3, "ytick.major.size": 3,
        "xtick.minor.size": 1.5, "ytick.minor.size": 1.5,
        "xtick.major.width": .5, "ytick.major.width": .5,
        "xtick.minor.width": .5, "ytick.minor.width": .5,
        "legend.frameon": False, "legend.facecolor": "none",
        "legend.loc": "upper right", "legend.labelspacing": .2,
        "legend.handlelength": 2.3, "legend.handletextpad": .5,
        "figure.facecolor": "white", "axes.facecolor": "white",
        "savefig.facecolor": "white", "savefig.bbox": None,
        "figure.constrained_layout.use": False, "figure.autolayout": False,
        "svg.fonttype": "none", "pdf.fonttype": 42, "ps.fonttype": 42,
        "mathtext.fontset": "custom", "mathtext.rm": "Times New Roman",
        "mathtext.it": "Times New Roman:italic", "mathtext.bf": "Times New Roman:bold",
        "mathtext.fallback": None,
    })
    return fonts


def create_figure(count=1, columns=1, width_mm=None, ratio="4:3", line_width=.5, margins_mm=None):
    """按固定完整画布建立紧凑布局，保留坐标文字所需边距。"""
    import matplotlib.pyplot as plt
    if not isinstance(count, int) or count<1 or columns not in (1, 2, 3) or columns>count:
        raise FigureStyleError("count须为正整数，columns须为不超过count的1、2或3。")
    if ratio not in RATIOS:
        raise FigureStyleError(f"宽高比须从{tuple(RATIOS)}中选择。")
    expected = {1: (80, 100), 2: (70,), 3: (46,)}[columns]
    width_mm = expected[0] if width_mm is None else width_mm
    if width_mm not in expected:
        raise FigureStyleError(f"每行{columns}幅时，单幅宽度须为{expected} mm。")
    fonts = configure_style(line_width)
    height_mm = width_mm/RATIOS[ratio]
    left, right, bottom, top = margins_mm or ((13 if columns==3 else 14), 2, 11.5, 4.5)
    if min(left, right, bottom, top)<0 or width_mm<=left+right or height_mm<=bottom+top:
        raise FigureStyleError("当前尺寸不足以容纳指定内边距；请调整允许的比例或合理共享坐标标注，不能缩小9 pt字号。")
    rows = math.ceil(count/columns)
    total_w, total_h = columns*width_mm, rows*height_mm
    fig = plt.figure(figsize=(total_w/MM_PER_INCH, total_h/MM_PER_INCH))
    axes, cells = [], []
    for i in range(count):
        row, col = divmod(i, columns)
        x0, y0 = col*width_mm, (rows-row-1)*height_mm
        cell = [x0, y0, x0+width_mm, y0+height_mm]
        ax = fig.add_axes([(x0+left)/total_w, (y0+bottom)/total_h,
                           (width_mm-left-right)/total_w, (height_mm-bottom-top)/total_h])
        ax.set_gid(f"panel-{i}")
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        axes.append(ax)
        cells.append(cell)
    fig._personal_layout = {"size_mm": [total_w, total_h], "panel_size_mm": [width_mm, height_mm],
                            "columns": columns, "rows": rows, "cells_mm": cells,
                            "margins_mm": [left, right, bottom, top],
                            "axes_gap_mm": [left+right, bottom+top], "ratio": ratio,
                            "fonts": {name: Path(path).name for name, path in fonts.items()}}
    return fig, axes


def _letter(index):
    """超过26个子图时继续使用aa、ab等字母序号。"""
    label = ""
    while True:
        index, rest = divmod(index, 26)
        label = chr(97+rest)+label
        if index==0:
            return label
        index -= 1


def _prepare(fig, axes, categorical_axes):
    """在最后一次主刻度布局后设置单个次刻度，并建立统一标号。"""
    for old in getattr(fig, "_personal_labels", []):
        old.remove()
    labels = []
    for ax in axes:
        for direction in ("x", "y"):
            axis = getattr(ax, direction+"axis")
            axis.set_minor_formatter(NullFormatter())
            if (ax, direction) in categorical_axes:
                axis.set_minor_locator(NullLocator())
                continue
            major = np.asarray(axis.get_majorticklocs(), dtype=float)
            transform = axis.get_transform()
            transformed = transform.transform(major)
            middle = transform.inverted().transform((transformed[:-1]+transformed[1:])/2)
            axis.set_minor_locator(FixedLocator(np.asarray(middle)[np.isfinite(middle)]))
    # 最终坐标文字布局稳定后再读取真实边界，编号不参与轴边距计算。
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    spec = getattr(fig, "_personal_layout", None)
    for i, ax in enumerate(axes):
        if len(axes)<=1:
            break
        if ax.yaxis.label.get_text().strip():
            left = ax.yaxis.label.get_window_extent(renderer).x0
        else:
            tick_boxes = [text.get_window_extent(renderer) for text in ax.get_yticklabels()
                          if text.get_visible() and text.get_text().strip()]
            left = min((box.x0 for box in tick_boxes), default=ax.bbox.x0)
        x = fig.transFigure.inverted().transform((left, 0))[0]
        if spec:
            top = (spec["cells_mm"][i][3]-.4)/spec["size_mm"][1]
        else:
            top = min(.99, (ax.get_tightbbox(renderer).y1+fig.dpi*9/72)/fig.bbox.height)
        label = fig.text(x, top, f"({_letter(i)})", fontsize=9, fontfamily="Times New Roman",
                         ha="left", va="top")
        labels.append(label)
    fig._personal_labels = labels


def _inside(box, outer, tolerance):
    return box.x0>=outer.x0-tolerance and box.y0>=outer.y0-tolerance and box.x1<=outer.x1+tolerance and box.y1<=outer.y1+tolerance


def audit_layout(fig, axes):
    """检查可确定的排版问题；散点及复杂场图遮挡仍需人工检查。"""
    failures = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fig.canvas.draw()
    failures.extend(str(w.message) for w in caught if "Glyph" in str(w.message) and "missing" in str(w.message))
    renderer = fig.canvas.get_renderer()
    tolerance = fig.dpi/72*.4
    # 定位器可以返回视野之外的刻度；这些文字不会实际绘制，不能误报裁切。
    outside_tick_labels = set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            low, high = sorted(axis.get_view_interval())
            for tick in (*axis.get_major_ticks(), *axis.get_minor_ticks()):
                if not low-1e-9<=tick.get_loc()<=high+1e-9:
                    outside_tick_labels.update((id(tick.label1), id(tick.label2)))
    texts = []
    for text in fig.findobj(match=Text):
        if id(text) in outside_tick_labels or not text.get_visible() or not text.get_text().strip():
            continue
        box = text.get_window_extent(renderer)
        if not np.isfinite(box.extents).all():
            failures.append(f"文字坐标无效：{text.get_text()}")
            continue
        if not math.isclose(text.get_fontsize(), 9, abs_tol=.01):
            failures.append(f"文字不是9 pt：{text.get_text()}")
        if not _inside(box, fig.bbox, tolerance):
            failures.append(f"文字超出画布：{text.get_text()}")
        texts.append((text, box))
    for i, (first, a) in enumerate(texts):
        for second, b in texts[i+1:]:
            ix = min(a.x1, b.x1)-max(a.x0, b.x0)
            iy = min(a.y1, b.y1)-max(a.y0, b.y0)
            if ix>tolerance and iy>tolerance and ix*iy>min(a.width*a.height, b.width*b.height)*.12:
                failures.append(f"文字重叠：{first.get_text()} / {second.get_text()}")
    panels = []
    for line in fig.findobj(match=Line2D):
        if line.get_visible() and line.get_linestyle() not in ("None", "", None) and line.get_linewidth() not in WIDTHS:
            failures.append("可见数据线或图例线的宽度不在规定集合内。")
    for i, ax in enumerate(axes):
        if ax.get_title() or ax.get_title(loc="left") or ax.get_title(loc="right"):
            failures.append(f"子图{i+1}含额外文字标题。")
        legend = ax.get_legend()
        if legend is not None and legend.get_frame_on():
            failures.append(f"子图{i+1}图例带框。")
        if any(spine.get_visible() and spine.get_linewidth() not in WIDTHS for spine in ax.spines.values()):
            failures.append(f"子图{i+1}坐标框线宽不在规定集合内。")
        for line in ax.lines:
            if line.get_visible() and line.get_linestyle() not in ("None", "", None) and line.get_linewidth() not in WIDTHS:
                failures.append(f"子图{i+1}数据线宽不在规定集合内。")
            if not line.get_visible() or line.get_linestyle() in ("None", "", None):
                continue
            path = line.get_transform().transform_path(line.get_path())
            for text, box in texts:
                if box.overlaps(ax.bbox):
                    inner = box.padded(-tolerance)
                    if inner.width>0 and inner.height>0 and path.intersects_bbox(inner, filled=False):
                        failures.append(f"数据曲线穿过文字：{text.get_text()}")
        p = ax.get_position()
        width, height = fig.get_size_inches()*72
        panels.append({"index": i, "bbox_pt": [p.x0*width, p.y0*height, p.x1*width, p.y1*height]})
    spec = getattr(fig, "_personal_layout", None)
    if spec:
        if not np.allclose(fig.get_size_inches()*MM_PER_INCH, spec["size_mm"], atol=.01):
            failures.append("完整画布尺寸已被修改。")
        for i, first in enumerate(panels):
            a = first["bbox_pt"]
            for second in panels[i+1:]:
                b = second["bbox_pt"]
                if abs((a[2]-a[0])-(b[2]-b[0]))>1.5 or abs((a[3]-a[1])-(b[3]-b[1]))>1.5:
                    failures.append("相同单元格的绘图区宽或高不一致。")
                if i//spec["columns"]==second["index"]//spec["columns"] and max(abs(a[1]-b[1]), abs(a[3]-b[3]))>1.5:
                    failures.append("同一行绘图区上下未对齐。")
                if i%spec["columns"]==second["index"]%spec["columns"] and max(abs(a[0]-b[0]), abs(a[2]-b[2]))>1.5:
                    failures.append("同一列绘图区左右未对齐。")
    return {"status": "PASS" if not failures else "FAIL", "failures": list(dict.fromkeys(failures)),
            "layout": spec, "panels": panels, "text_count": len(texts),
            "manual_review_required": ["散点符号、填色/图片遮挡", "图例空白区域压线", "配色和灰度可分性", "数据意义和统计正确性"],
            "pdf_font_and_geometry_audit": "尚须对导出PDF运行audit_pdf.py"}


def finish_and_export(fig, axes, prefix, formats=("pdf", "svg", "png", "tiff"), source_files=(), raster_dpi=600, categorical_axes=()):
    """保留精确画布，导出前检查，另存灰度预览和数据签名。"""
    from PIL import Image, ImageOps
    prefix = Path(prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    if raster_dpi<600:
        raise FigureStyleError("默认科研位图至少600 dpi；用户另有明确要求时使用自定义导出。")
    if set(formats)-{"pdf", "svg", "png", "tiff"}:
        raise FigureStyleError("默认支持pdf、svg、png、tiff。")
    _prepare(fig, axes, categorical_axes)
    report = audit_layout(fig, axes)
    report["inputs"] = [{"name": Path(p).name, "sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest()} for p in source_files]
    report["raster_dpi"] = raster_dpi
    preview = prefix.with_name(prefix.name+".preview.png")
    fig.savefig(preview, dpi=200, bbox_inches=None)
    with Image.open(preview) as original:
        ImageOps.grayscale(original).save(prefix.with_name(prefix.name+".grayscale.png"))
    prefix.with_name(prefix.name+".qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if report["status"]!="PASS":
        raise FigureStyleError("；".join(report["failures"]))
    for fmt in formats:
        options = {"dpi": raster_dpi} if fmt in ("png", "tiff") else {}
        if fmt=="tiff":
            options["pil_kwargs"] = {"compression": "tiff_lzw"}
        fig.savefig(prefix.with_name(prefix.name+"."+fmt), bbox_inches=None, **options)
    return report
