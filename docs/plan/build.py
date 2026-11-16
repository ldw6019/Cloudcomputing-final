"""수행계획서 PDF 만들기: docs/plan.md -> docs/plan/plan.html -> docs/수행계획서_초안.pdf

실행: python docs/plan/build.py   (리포 루트에서, 또는 어디서든)
필요: Python 패키지 markdown, pymupdf(쪽수 확인용, 없으면 건너뜀), Microsoft Edge
"""
import subprocess
import sys
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "plan.md"
HTML = HERE / "plan.html"
PDF = HERE.parent / "수행계획서_초안.pdf"
EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]

CSS = """
@page { size: A4; margin: 13mm 14mm; }
:root { --ink:#1b1f27; --sub:#4a5262; --line:#c9ced8; --head:#eef1f6; --accent:#1f3d7a; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin:0; background:#fff; color:var(--ink); font-family:"Malgun Gothic","맑은 고딕",sans-serif; font-size:9.3pt; line-height:1.48; }
h1 { font-size:15pt; margin:0 0 1.5mm; color:var(--accent); }
.meta { color:var(--sub); font-size:8.8pt; margin-bottom:2mm; }
h2 { font-size:11pt; margin:3.6mm 0 1.4mm; padding-bottom:0.7mm; border-bottom:1.5px solid var(--accent); color:var(--accent); break-after:avoid; }
p { margin:0 0 1.4mm; }
ul { margin:0 0 1.4mm; padding-left:5mm; }
li { margin:0 0 0.5mm; }
table { width:100%; border-collapse:collapse; margin:0 0 1.8mm; font-size:8.8pt; }
tr { break-inside:avoid; }
th, td { border:1px solid var(--line); padding:0.9mm 1.5mm; vertical-align:top; text-align:left; }
th { background:var(--head); font-weight:700; white-space:nowrap; }
th:first-child, td:first-child { white-space:nowrap; }
.pb { break-before:page; }
code { font-family:Consolas,monospace; font-size:8.3pt; background:#f3f4f7; padding:0 1px; border-radius:2px; }
.fig { margin:1.2mm 0 2mm; break-inside:avoid; }
.fig svg { width:100%; height:auto; display:block; }
.cap { font-size:8.4pt; color:var(--sub); text-align:center; margin-top:0.8mm; }
.note { font-size:8.3pt; color:var(--sub); }
.ev img { width:100%; border:1px solid var(--line); }
"""


def main() -> int:
    body = markdown.markdown(SRC.read_text(encoding="utf-8"), extensions=["tables"])
    HTML.write_text(
        f'<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        f"<title>기말 팀 프로젝트 수행계획서</title><style>{CSS}</style></head><body>{body}</body></html>",
        encoding="utf-8",
    )
    edge = next((p for p in EDGE_CANDIDATES if p.exists()), None)
    if not edge:
        print("Edge를 찾지 못했습니다. plan.html을 브라우저로 열어 PDF로 인쇄하세요.")
        return 1
    subprocess.run(
        [str(edge), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         f"--user-data-dir={HERE / '.edge-profile'}", f"--print-to-pdf={PDF}", HTML.as_uri()],
        check=True, capture_output=True,
    )
    try:
        import pymupdf
        pages = len(pymupdf.open(PDF))
        print(f"{PDF.name}: {pages}쪽" + ("" if 3 <= pages <= 5 else "  ← 3~5쪽 범위 밖"))
    except ImportError:
        print(f"{PDF.name} 저장 (쪽수 확인은 pymupdf 필요)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
