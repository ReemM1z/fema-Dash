"""Render a report chapter (Markdown, RTL) to HTML + PDF in the course format (A4, Arial 11, 1.5 spacing).

Run: python src/md_to_pdf.py report/part3_alternative_designs.md
Reuses the stylesheet of report/part2_data_and_tasks.html so all chapters look the same; prints with headless Chrome.
"""
import re
import subprocess
import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
EXTRA_CSS = """
  blockquote { margin: 0 0 12pt; padding: 6pt 9pt; background: var(--zebra); border-right: 3px solid var(--accent); color: var(--muted); font-size: 10pt; }
  blockquote p { margin: 0; }
  figure { margin: 6pt 0 8pt; text-align: center; break-inside: avoid; }
  figure img { max-width: 100%; max-height: 6.8cm; }
  table.tasks td:last-child, table.tasks th:last-child { direction: ltr; text-align: left; width: 34%; }
  figcaption { font-size: 9pt; color: var(--muted); margin-top: 2pt; }
  h3 { color: var(--ink); }
"""


def build(md_path: Path) -> Path:
    css = re.search(r"<style>(.*?)</style>", (ROOT / "report/part2_data_and_tasks.html").read_text(encoding="utf-8"), re.S).group(1)
    text = re.sub(r"</?div[^>]*>", "", md_path.read_text(encoding="utf-8"))
    body = markdown.markdown(text, extensions=["tables"])
    # images -> captioned figures (alt text is the caption)
    body = re.sub(r'<p><img alt="([^"]*)" src="([^"]*)" ?/?></p>', r'<figure><img src="\2" alt="\1"><figcaption>\1</figcaption></figure>', body)
    # isolate every Latin run (e.g. "horizontal position (log)", "{compare, trends}") so RTL bidi can't scramble it
    latin = re.compile(r"\{[^{}]+\}|[0-9]*[A-Za-z][A-Za-z0-9 .,&;/'+\-]*(?:\([A-Za-z0-9 ,.\-]*\))?(?<![ .,;\-])")
    parts = re.split(r"(<code>.*?</code>|<[^>]+>)", body, flags=re.S)
    body = "".join(s if i % 2 else latin.sub(r'<span class="en">\g<0></span>', s) for i, s in enumerate(parts))
    # task tables ({action, target} column) read left-to-right
    body = re.sub(r'<table>(\s*<thead>(?:(?!</thead>).)*\{action, target\})', r'<table class="tasks">\1', body, flags=re.S)
    title = re.search(r"<h1>(.*?)</h1>", body).group(1)
    html = f'<!doctype html>\n<html lang="he" dir="rtl">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<style>{css}{EXTRA_CSS}</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n'
    out_html = md_path.with_suffix(".html")
    out_html.write_text(html, encoding="utf-8")
    out_pdf = md_path.with_suffix(".pdf")
    out_pdf.unlink(missing_ok=True)
    subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={out_pdf}", out_html.resolve().as_uri()], check=True, capture_output=True)
    assert out_pdf.exists() and out_pdf.stat().st_size > 10_000, "PDF was not produced"
    return out_pdf


if __name__ == "__main__":
    print("wrote", build(Path(sys.argv[1]).resolve()))
