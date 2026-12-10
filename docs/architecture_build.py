"""docs/architecture.svg를 docs/architecture.png로 그린다 (Microsoft Edge headless).

  python docs/architecture_build.py

그림을 고칠 때는 architecture.svg를 고치고 이 스크립트를 다시 돌린다.
아이콘은 AWS Architecture Icons(docs/plan/icons/)를 쓴다.
"""
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SVG = HERE / "architecture.svg"
PNG = HERE / "architecture.png"
SCALE = 2.1  # 680px 그림을 약 1,430px로
EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]


def main():
    edge = next((p for p in EDGE_CANDIDATES if p.exists()), None)
    if not edge:
        raise SystemExit("Edge를 찾지 못했습니다.")
    html = HERE / "_architecture.html"
    html.write_text(
        "<!DOCTYPE html><meta charset='utf-8'><style>html,body{margin:0;background:#fff}</style>"
        + SVG.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    try:
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            f"--user-data-dir={profile}", f"--force-device-scale-factor={SCALE}",
                            "--window-size=680,252", f"--screenshot={PNG}", html.as_uri()],
                           check=True, timeout=60)
    finally:
        html.unlink(missing_ok=True)
    print("만듦:", PNG)


if __name__ == "__main__":
    main()
