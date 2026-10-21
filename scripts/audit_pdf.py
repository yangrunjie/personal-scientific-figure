"""核对最终科研图PDF的物理尺寸、真实字号、混排字体及页面边界。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re


def audit_pdf(path, expected_size_mm=None):
    try:
        import pymupdf
    except ImportError:
        return {"status": "NOT_AUDITED", "reason": "当前解释器缺少PyMuPDF，请复用可用的专用环境或项目环境。"}
    failures, pages = [], []
    with pymupdf.open(path) as document:
        for index, page in enumerate(document):
            size = [page.rect.width*25.4/72, page.rect.height*25.4/72]
            if expected_size_mm and max(abs(a-b) for a, b in zip(size, expected_size_mm))>.1:
                failures.append(f"第{index+1}页物理尺寸不符：{size}")
            spans = [s for block in page.get_text("dict")["blocks"] if "lines" in block for line in block["lines"] for s in line["spans"] if s["text"].strip()]
            if not spans:
                failures.append(f"第{index+1}页没有可核验的文字，不能确认字号和字体。")
            for span in spans:
                text, font = span["text"], span["font"].lower().replace(" ", "").replace("-", "")
                if abs(span["size"]-9)>.05:
                    failures.append(f"实际字号不是9 pt：{text} ({span['size']:.3f} pt)")
                if re.search(r"[\u3400-\u9fff]", text) and "simsun" not in font:
                    failures.append(f"中文字体不是宋体：{text} / {span['font']}")
                if re.search(r"[A-Za-z0-9]", text) and "timesnewroman" not in font:
                    failures.append(f"英文或数字字体不是Times New Roman：{text} / {span['font']}")
                x0, y0, x1, y1 = span["bbox"]
                if min(x0, y0)<-.5 or x1>page.rect.width+.5 or y1>page.rect.height+.5:
                    failures.append(f"文字超出页面边界：{text}")
            pages.append({"page": index+1, "size_mm": [round(n, 4) for n in size],
                          "font_sizes_pt": sorted({round(s["size"], 4) for s in spans}),
                          "fonts": sorted({s["font"] for s in spans}), "text_spans": len(spans)})
    return {"status": "PASS" if not failures else "FAIL", "pages": pages,
            "failures": list(dict.fromkeys(failures)),
            "limits": "此检查不证明统计、数据正确性或全部图形遮挡已通过；还需原图与灰度视觉复核。"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--size-mm", nargs=2, type=float)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    result = audit_pdf(args.pdf, args.size_mm)
    value = json.dumps(result, ensure_ascii=False, indent=2)
    print(value)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(value, encoding="utf-8")
    return 0 if result["status"]=="PASS" else 2 if result["status"]=="NOT_AUDITED" else 1


if __name__=="__main__":
    raise SystemExit(main())
