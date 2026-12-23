"""OCR 流水线（修正版）：fitz matrix 放大 → rapidocr → .md"""
import sys, time, argparse
from pathlib import Path
sys.path.insert(0, r"d:\新建文件夹 (2)\123\backend")

import fitz
import numpy as np
from rapidocr_onnxruntime import RapidOCR


def ocr_pdf(pdf_path: Path, output_md: Path, max_pages: int = 0, scale: float = 2.5) -> dict:
    """scale=2.5 → 180dpi，足够 OCR 中文"""
    ocr = RapidOCR()
    doc = fitz.open(str(pdf_path))
    total = doc.page_count
    pages = total if max_pages <= 0 else min(max_pages, total)

    t0 = time.time()
    all_texts = []
    mat = fitz.Matrix(scale, scale)

    for i in range(pages):
        page = doc.load_page(i)
        pix = page.get_pixmap(matrix=mat)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        if pix.n == 4: img = img[:, :, :3]

        result, _ = ocr(img)
        page_text = ""
        if result:
            result_sorted = sorted(result, key=lambda r: r[0][0][1])
            lines = []
            for r in result_sorted:
                try:
                    score = float(r[2])
                    text = r[1].strip()
                    if score > 0.3 and text:
                        lines.append(text)
                except (ValueError, IndexError):
                    continue
            page_text = "\n".join(lines)

        all_texts.append(f"## 第 {i+1} 页\n\n{page_text}")
        if (i+1) % 20 == 0:
            elapsed = time.time() - t0
            empty = sum(1 for t in all_texts[-20:] if not t.strip())
            print(f"   [{i+1}/{pages}] {elapsed:.0f}s, 近20页空页={empty}, 当前页字={len(page_text)}", flush=True)

    doc.close()
    md_body = "\n\n".join(all_texts)
    header = f"# {pdf_path.stem}（OCR 识别版）\n\n"
    header += f"- 原文件: `{pdf_path.name}`\n"
    header += f"- 原总页数: {total}, OCR 页数: {pages}\n"
    header += f"- 识别总字数: {len(md_body)}\n"
    header += f"- scale: {scale} ({int(scale*72)}dpi)\n\n---\n\n"
    output_md.write_text(header + md_body, encoding="utf-8")
    elapsed = time.time() - t0
    print(f"   ✅ 完成! {len(md_body)} 字 → {output_md.name} ({elapsed:.0f}s)")
    return {"pages": pages, "chars": len(md_body), "seconds": elapsed}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--file", type=str)
    parser.add_argument("--pages", type=int, default=0)
    parser.add_argument("--scale", type=float, default=2.5)
    args = parser.parse_args()

    kb = Path(r"d:\新建文件夹 (2)\123\backend\data\knowledge")
    targets = []
    if args.file:
        targets += list(kb.rglob(f"*{args.file}*.pdf"))
    elif args.all:
        # 只跑扫描版（之前诊断的 2 本）
        targets += list(kb.rglob("*发展党员工作实用手册*.pdf"))
        targets += list(kb.rglob("*2022年集大学生手册定稿*.pdf"))
    else:
        # 默认只跑党员手册（快一些）
        targets += list(kb.rglob("*发展党员工作实用手册*.pdf"))

    targets = [t for t in targets if t.exists()]
    if not targets:
        print("❌ 没找到 PDF"); return

    print(f"🎯 本次 OCR: {len(targets)} 个 PDF, scale={args.scale}")
    summary = []
    for pdf in targets:
        md_out = pdf.with_suffix(pdf.suffix + ".ocr.md")
        # 跳过已存在的（除非 --pages 改了）
        if md_out.exists() and args.pages == 0:
            print(f"⏭️  跳过 (已存在): {md_out.name}")
            continue
        info = ocr_pdf(pdf, md_out, max_pages=args.pages, scale=args.scale)
        summary.append((pdf.name, info))

    print(f"\n{'='*60}\n📊 汇总")
    for name, info in summary:
        print(f"  {name[:40]:<40} {info['pages']:>3}页 {info['chars']:>6}字 {info['seconds']:>4.0f}s")
    print("\n💡 下一步: 访问 http://localhost:8000 → 右侧知识库 → 🔄 全量重建索引")


if __name__ == "__main__":
    main()
