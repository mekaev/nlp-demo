"""Portable math and lesson-specific learning activities."""
from functools import lru_cache
from html import escape as h
import base64
import re
from .core import BASE


@lru_cache(maxsize=1)
def math_assets():
    root=BASE/"katex"
    css=(root/"katex.min.css").read_text(encoding="utf-8")
    def inline_font(match):
        data=base64.b64encode((root/"fonts"/match[1]).read_bytes()).decode("ascii")
        return f'src:url(data:font/woff2;base64,{data}) format("woff2")'
    css=re.sub(r'src:url\(fonts/([A-Za-z0-9_-]+\.woff2)\)[^}]+',inline_font,css)
    js=(root/"katex.min.js").read_text(encoding="utf-8")
    license=(root/"LICENSE").read_text(encoding="utf-8")
    return "/* KaTeX 0.19.1\n"+license+" */\n"+css, js+"\n;\n"+(BASE/"equations.js").read_text(encoding="utf-8")


def foundation(lesson, attention):
    if attention:
        return (BASE/"attention.html").read_text(encoding="utf-8")
    terms="".join(f'<dt>{h(t["name"])}</dt><dd>{h(t["definition"])}</dd>' for t in lesson["terms"])
    return f'<section class="concept" id="terms"><small>Основные понятия</small><dl class="terms">{terms}</dl></section>'


def formulas(lesson, section):
    blocks = []
    for i, f in enumerate(lesson.get("formulas", []), 1):
        if f.get("section", 2) != section:
            continue
        anchor = "formula" if i == 1 else f"formula-{i}"
        blocks.append(f"""<section class="concept" id="{anchor}">
          <div class="mathnote"><h3>{h(f['purpose'].rstrip('.'))}</h3>
          <div class="equation">{h(f['latex'])}</div><p>{h(f['symbols'])}</p>
          <div class="equation">{h(f['calculation'])}</div><p>{h(f['meaning'])}</p></div></section>""")
    return "".join(blocks)
