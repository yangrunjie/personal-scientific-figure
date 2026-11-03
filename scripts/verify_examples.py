"""用明确的构造数据核验尺寸、混排、刻度和失败拦截，不生成研究结论。"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FormatStrFormatter
import numpy as np
from PIL import Image

from figure_style import FigureStyleError, audit_layout, create_figure, finish_and_export


def verify(output):
    output.mkdir(parents=True, exist_ok=True)
    source = output/"synthetic_input.csv"
    source.write_text("x,y\n0,0.2\n0.5,0.275\n1,0.35\n", encoding="utf-8")
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    x = np.linspace(0, 1, 21)
    cases = [("single_bilingual", 1, 1, 80, "4:3"),
             ("pair", 2, 2, None, "4:3"), ("triple", 3, 3, None, "4:3"),
             ("grid", 4, 2, None, "4:3"), ("wide_pair", 2, 2, None, "16:9"),
             ("single_column", 2, 1, 100, "16:9"),
             ("waveform", 1, 1, 100, "3:1"), ("log_and_category", 2, 2, None, "4:3")]
    results = []
    for name, count, columns, width, ratio in cases:
        fig, axes = create_figure(count=count, columns=columns, width_mm=width, ratio=ratio)
        categories = ()
        for index, ax in enumerate(axes):
            ax.plot(x, .2+.15*x, label="模型 Model" if name=="single_bilingual" else "Model")
            ax.set_xlabel("时间 (s)" if name=="single_bilingual" else "Time (s)")
            ax.set_ylabel("响应" if name=="single_bilingual" else "y")
            ax.set_ylim(0, 1)
            ax.legend(loc="upper right")
        if name=="log_and_category":
            axes[0].clear()
            axes[0].set_xscale("log")
            axes[0].plot([1, 10, 100], [.2, .3, .4])
            axes[0].set_ylim(0, 1)
            axes[0].set_xlabel("Time (s)");axes[0].set_ylabel("y")
            axes[0].xaxis.set_major_locator(FixedLocator([1, 10, 100]))
            axes[0].xaxis.set_major_formatter(FormatStrFormatter("%g"))
            axes[1].clear()
            axes[1].scatter(["A", "B", "C"], [.2, .3, .4], facecolors="none", edgecolors="black")
            axes[1].set_ylim(0, 1)
            axes[1].set_xlabel("Group");axes[1].set_ylabel("y")
            categories = ((axes[1], "x"),)
        # 默认三格式同名同步导出，不附带额外预览或QA旁文件。
        report = finish_and_export(fig, axes, output/name, source_files=[source],
                                   categorical_axes=categories)
        assert report["status"]=="PASS"
        assert len(fig._personal_labels)==(count if count>1 else 0)
        assert np.allclose(fig.get_size_inches()*25.4, fig._personal_layout["size_mm"])
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        # 编号按实际纵轴标签左缘对齐，必要文字间距在固定画布内保留。
        for ax, panel_label in zip(axes, fig._personal_labels):
            assert abs(panel_label.get_window_extent(renderer).x0-
                       ax.yaxis.label.get_window_extent(renderer).x0)<.5
        for i in range(count-1):
            if i//columns==(i+1)//columns:
                assert axes[i].get_position().x1<axes[i+1].get_position().x0
        assert sorted(p.name for p in output.glob(name+".*"))==[name+".png",name+".svg",name+".tiff"]
        assert set(report["exports"])=={"png","tiff","svg"}
        with Image.open(output/(name+".tiff")) as tiff, Image.open(output/(name+".png")) as png:
            assert all(abs(float(value)-600)<.01 for value in tiff.info["dpi"]+png.info["dpi"])
            assert tiff.size==png.size
            assert tiff.convert("RGB").tobytes()==png.convert("RGB").tobytes()
            assert np.allclose(np.asarray(tiff.size)/600*25.4,fig._personal_layout["size_mm"],atol=.1)
        svg = ET.parse(output/(name+".svg")).getroot()
        assert svg.get("width").endswith("pt") and svg.get("height").endswith("pt")
        svg_size = [float(svg.get(key)[:-2])*25.4/72 for key in ("width","height")]
        assert np.allclose(svg_size,fig._personal_layout["size_mm"],atol=.01)
        for ax in axes:
            for direction in ("x", "y"):
                axis = getattr(ax, direction+"axis")
                minor = axis.get_minorticklocs()
                if (ax, direction) in categories:
                    assert len(minor)==0
                    continue
                major = axis.get_majorticklocs()
                low, high = sorted(axis.get_view_interval())
                for left, right in zip(major[:-1], major[1:]):
                    if left>=low-1e-8 and right<=high+1e-8:
                        assert np.count_nonzero((minor>left+1e-8)&(minor<right-1e-8))==1
        results.append({"case": name, "size_mm": fig._personal_layout["size_mm"], "status": "PASS"})
        plt.close(fig)
    fig, axes = create_figure()
    axes[0].set_xlabel("Wrong size", fontsize=8)
    assert any("9 pt" in item for item in audit_layout(fig, axes)["failures"])
    plt.close(fig)
    try:
        create_figure(line_width=.65)
    except FigureStyleError:
        pass
    else:
        raise AssertionError("非法线宽未被拦截。")
    try:
        create_figure(count=3, columns=3, ratio="3:1")
    except FigureStyleError:
        pass
    else:
        raise AssertionError("非正绘图区高度未被拦截。")
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
    # 生成反例供独立PDF审计：父字号检查不能替代真实字体和上下标字号检查。
    negative = output/"negative"
    negative.mkdir(exist_ok=True)
    for name, text, family, size in [("wrong_font", "Wrong font", "DejaVu Sans", 9),
                                     ("wrong_size", "Wrong size", "Times New Roman", 8),
                                     ("math_script", "$c_0$", "Times New Roman", 9)]:
        fig = plt.figure(figsize=(80/25.4, 60/25.4))
        fig.text(.2, .5, text, fontfamily=family, fontsize=size)
        fig.savefig(negative/(name+".pdf"), bbox_inches=None)
        plt.close(fig)
    summary = {"synthetic_test_data_only": True, "examples": results,
               "wrong_font_size_rejected": True, "invalid_line_width_rejected": True,
               "impossible_margins_rejected": True, "input_unchanged": True,
               "panel_labels_aligned_to_ylabel": True, "necessary_text_spacing_preserved": True,
               "raster_600dpi_checked": True, "png_tiff_pixels_match": True,
               "svg_physical_size_checked": True, "three_format_delivery_checked": True}
    (output/"verification.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    verify(parser.parse_args().output_dir)
