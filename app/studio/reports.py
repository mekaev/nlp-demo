"""Private, offline HTML and machine-readable attempt records, including failed builds."""
from datetime import datetime
from html import escape as h
import json
import re

from .core import LEVELS
from .library import RUN


STYLE = """
*{box-sizing:border-box}body{max-width:980px;padding:38px 28px 80px;margin:auto;font:17px/1.5 -apple-system,BlinkMacSystemFont,Arial,sans-serif;color:#1e2631;background:#fcfcfb;overflow-wrap:anywhere}
nav,.summary{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}
a,summary{color:#284cc4;text-underline-offset:4px;cursor:pointer}h1{font-size:2rem;line-height:1.16;letter-spacing:-.03em;margin:28px 0 10px}
h2{font-size:1.3rem;margin:32px 0 12px}p{margin:.45rem 0}small,.sub{color:#516278}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:right;border-bottom:1px solid #dfe2e6;padding:10px 6px}
th:first-child,td:first-child{text-align:left;padding-left:0}th{font-size:.92rem;color:#516278;font-weight:550}
td:not(:first-child){white-space:nowrap}strong,.ok{color:#007165}.error{color:#9e3b20}details{padding:10px 0;border-bottom:1px solid #dfe2e6}
.summary{margin:28px 0;border-block:1px solid #dfe2e6;padding:18px 0}.summary b{display:block;font-size:1.38rem}
summary{font-weight:550}code{font-size:.91em}del,ins{display:block;background:#ffefeb;padding:6px 12px;margin:6px 0;text-decoration:none}
ins{background:#e5f6ef}.scroll{overflow:auto}
"""
STATUS = {"saved":"Сохранён", "rejected":"Отклонён", "failed":"Ошибка сборки"}
DECISIONS = {"pass":"Одобрение", "fix":"Нужны исправления", "reject":"Отказ", "redraw":"Новая анимация"}


def document(title, body):
    return ('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>' + h(title) +
            '</title><style>' + STYLE + '</style><body>' + body + '</body></html>')


def num(value):
    return "—" if value is None else f"{value:,}".replace(",", " ")


def timestamp(run):
    return datetime.strptime(run[:15], "%Y%m%d-%H%M%S").strftime("%d.%m.%Y %H:%M")


def table(head, rows):
    return ('<div class="scroll"><table><thead><tr>' + "".join(f"<th>{x}</th>" for x in head)
            + '</tr></thead><tbody>' + "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row)
            + "</tr>" for row in rows) + "</tbody></table></div>")


def verdict(status):
    color = "ok" if status == "saved" else "error"
    return f'<span class="{color}">{STATUS[status]}</span>'


def history(dest):
    records = []
    for parent in (dest, dest/".failed"):
        if parent.is_symlink() or not parent.is_dir():
            continue
        for folder in parent.iterdir():
            if folder.is_symlink() or not re.fullmatch(RUN, folder.name):
                continue
            path = folder / "run.json"
            if path.is_file() and not path.is_symlink() and (folder / "report.html").is_file():
                records.append((folder.name, path))
    rows = []
    for name, path in sorted(records, reverse=True):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            link = f'<a href="/reports/{name}">{h(d["topic"])}</a>'
            rows.append([link + "<br><small>" + timestamp(name) + " · " + h(d["model"] or d["provider"]) +
                         "</small>", num(d["totals"]["tokens"]), str(d["seconds"])+" с", verdict(d["status"])])
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            rows.append([name, "—", "—", "Отчёт недоступен"])
    body = '<nav><a href="/#library">← Библиотека</a></nav><h1>Отчёты о сборках</h1>'
    body += table(["Урок", "Токены", "Время", "Итог"], rows) if rows else "<p>Здесь появятся отчёты новых сборок.</p>"
    return document("Отчёты о сборках", body)


def label(path):
    names = {"practice":"Задание", "formulas":"Формула", "sections":"Раздел", "quiz":"Тест",
             "experiment":"Эксперимент", "terms":"Определение", "scene":"Схема", "animation":"Анимация",
             "infographic":"Инфографика", "lead":"Введение", "summary":"Итог"}
    parts = path.split(".")
    block = names.get(parts[0],parts[0])
    if len(parts)>1 and parts[1].isdigit():
        block += f" {int(parts[1])+1}"
    field = {"answer":"ответ", "mistake":"типичная ошибка", "solution":"решение", "task":"условие",
             "expression":"выражение", "calculation":"расчёт", "latex":"запись", "caption":"подпись",
             "correct":"ответ", "question":"вопрос", "outcome":"результат", "why":"объяснение"}.get(parts[-1])
    return f'<span title="{h(path)}">{h(block)}' + (f" · {field}" if field else "") + "</span>"


def audit(review):
    parts = []
    for i, step in enumerate(review.get("passes", []), 1):
        scope = step["scope"]
        stage = "Весь урок" if scope == "full" else "Точечная правка · " + label(scope)
        local = step["local"]
        verdict = DECISIONS[step["decision"]]
        if step["decision"] == "pass" and local["errors"]:
            verdict = "Модель одобрила урок, но остались ошибки"
        if scope != "full" and not step["changes"]:
            verdict = "Локальная правка не применена"
        if step["changes"]:
            verdict = f'Применено правок – {len(step["changes"])}'
        parts.append(f'<h2>{i}. {stage}</h2><p>{verdict}</p>')
        computed = local.get("computed", {})
        counts = [("числовых сравнений", local["comparisons"]), ("проверено заданий", len(computed.get("practice", []))),
                  ("подстановок в эксперименте", len(computed.get("metrics", [])))]
        details = " · ".join(f"{key} – {value}" for key, value in counts if value)
        if details:
            parts.append(f'<p class="sub">{details[0].upper() + details[1:]}</p>')
        if local["expressions"]:
            parts.append(f'<p>Выражений KaTeX – {local["expressions"]}.</p>' if local["katex"]
                         else '<p>Проверка KaTeX недоступна.</p>')
        for field, reason in local["errors"].items():
            parts.append(f'<p class="error">{label(field)} · {h(reason)}</p>')
        for key in ("invalid", "skipped"):
            if key in step:
                parts.append(f'<p>{h(step[key])}</p>')
        for edit in step["changes"]:
            parts.append(f'<details><summary>{label(edit["field"])} · {h(edit["reason"])}</summary>'
                         f'<del>Было · {h(edit["before"])}</del><ins>Стало · {h(edit["value"])}</ins></details>')
        if step["evidence"]:
            notes = [h(x) for value in step["evidence"].values()
                     for x in (value if isinstance(value, list) else [value])]
            parts.append("<details><summary>Обоснование модели</summary><p>" + "</p><p>".join(notes) + "</p></details>")
    return "".join(parts)


def render(run, data, review):
    totals = data["totals"]
    saved = data["status"] == "saved"
    back = '<a href="/reports">← Все сборки</a>'
    lesson = f'<a href="/lessons/{run}/index.html">Открыть урок →</a>' if saved else ""
    body = f'<nav>{back}{lesson}</nav><h1>{h(data["topic"])}</h1>'
    body += (f'<p class="sub">{timestamp(run)} · {h(data["provider"])} · {h(data["model"])} · '
             f'{LEVELS[data["level"]]["label"]}</p>')
    metrics = [("Итог", verdict(data["status"])), ("Токены",num(totals["tokens"])),
               ("Вызовы", totals["calls"]), ("Время", f'{data["seconds"]} с'),
               ("Правки", review.get("corrected", 0))]
    body += '<div class="summary">' + "".join(f'<div><small>{key}</small><b>{val}</b></div>'
                                            for key, val in metrics) + '</div>'
    if data["error"]:
        body += f'<p class="error">{h(data["stage"])} · {h(data["error"])}</p>'
    for warning in data["warnings"]:
        body += f'<p class="error">{h(warning)}</p>'
    if data["calls"]:
        rows = []
        for call in data["calls"]:
            title = h(call["stage"]) + (" · сбой" if call.get("failed") else "")
            if call["kind"] == "image":
                title += " · " + h(call["provider"]) + " " + h(call["model"])
            rows.append([title, num(call["input"]), num(call["output"]), f'{call["seconds"]} с'])
        body += table(["Этап","Вход","Выход","Время"], rows)
        if totals["tokens"] is None:
            body += (f'<p>Полные счётчики доступны для {totals["measured"]} из {totals["calls"]} вызовов. '
                     'Прочерк означает отсутствие данных.</p>')
        else:
            body += f'<p class="sub">Вход – {num(totals["input"])} · выход – {num(totals["output"])}</p>'
    if data["provider"] == "demo":
        body += "<p>Встроенный пример без обращений к модели и редактору.</p>"
    return document("Отчёт о сборке", body + audit(review))


def write(folder, data, review):
    (folder/"run.json").write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    (folder/"report.html").write_text(render(folder.name, data, review), encoding="utf-8")
