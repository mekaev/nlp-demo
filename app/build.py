"""Compile one checked lesson to a portable file, without a model, server or packages."""
import argparse
import json
import re
from html import escape
from pathlib import Path
from generate import ROOT, TOPIC, check

VIEW = ROOT / "view"
EDITED = ROOT / "lesson.json"


def text(value):
    return escape(str(value), quote=True)


def number(n):
    return f"{n:g}".replace(".", ",")


def exercise(task, i, practice=False):
    prefix = "case" if practice else "test"
    name = f"{prefix}-{i + 1}"
    hint, link, style, conditions = "", "", "", ""
    if practice:
        case = TOPIC["cases"][i]
        conditions = (f'<span class="params">T = {number(case["T"])} · top-p = {number(case["p"])}'
                      f' · u = {number(case["u"])}</span>')
        hint = '<details><summary>Подсказка</summary>' + text(task["hint"]) + '</details>'
        link = f'<a class="trycase" href="#lab" data-case="{i}" hidden>Показать на схеме</a>'
        style = " short"
        question, choices, expected = [
            ("Сколько слов пройдут отбор?", ["1", "2", "3"], str(task["count"])),
            ('Каков шанс слова "диване" после отбора?', ["40%", "65%", "61,5%"], number(task["chance"])+"%"),
            ("Какое слово выпадет?", ["кресле", "диване", "ковре"], task["token"])
        ][i]
        answer = choices.index(expected) + 1
        reason = task["explain"]
    else:
        question, choices, answer, reason = (task[k] for k in ("question", "options", "answer", "reason"))
    labels = "".join(f'<label><input type="radio" name="{name}" value="{j}" required>{text(choice)}</label>'
                     for j, choice in enumerate(choices, 1))
    correct = text(choices[answer - 1].rstrip("."))
    return f"""<form id="{name}" data-key="{answer}" data-explanation="{text(reason)}">
      <fieldset><legend>{conditions}{text(question)}</legend><div class="options{style}">{labels}</div></fieldset>
      <div class="row"><button type="submit">Проверить</button>{hint}</div>
      <div class="feedback" role="status"></div>{link}
      <noscript><details><summary>Решение</summary>{correct}. {text(reason)}</details></noscript>
    </form>"""


def render(data, edited):
    report = check(data)
    if report["wrong_fields"] or report["duplicate_options"]:
        raise ValueError(f"Fix the lesson before rendering: {report}")
    values = {k: text(data[k]) for k in ("intro", "temperature", "nucleus", "draw", "limit")}
    values["version"] = "" if edited else "Черновик модели · "
    values["temp_detail"] = (
        'Сначала настроим температуру T. Она управляет тем, насколько лидер отрывается от остальных. '
        'При T = 1 оставляем исходные шансы. Уменьши T и сравни длины полос у слов "диване" и "полке". '
        'Что будет с их отношением, если затем поднять T до двух?'
        if edited else 'Сравни шансы пяти слов при трёх температурах.'
    )
    values["challenge"] = ('Сохрани порог 0,8 и метку 0,63. При T = 0,5, 1 и 2 '
                           'одно и то же число попадёт на три разных участка. Почему так происходит?')
    values["origin"] = ("Текст, задачи и тесты отредактированы после генерации." if edited else
                        "Это автоматически собранный черновик. Ключи практики проверены расчётом. Текст и тесты требуют вычитки.")
    values["tasks"] = "\n".join(exercise(x, i, True) for i, x in enumerate(data["practice"]))
    values["quiz"] = "\n".join(exercise(x, i) for i, x in enumerate(data["quiz"]))
    scene = {k: TOPIC[k] for k in ("tokens", "base", "default", "cases")}
    values["topic"] = json.dumps(scene, ensure_ascii=False).replace("<", r"\u003c")
    for key, file in (("cat", "cat.svg"), ("style", "style.css"), ("script", "lesson.js")):
        values[key] = (VIEW / file).read_text(encoding="utf-8")
    return re.sub(r"@@(\w+)@@", lambda m: values[m[1]], (VIEW / "lesson.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lesson", type=Path, default=EDITED)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    edited = args.lesson.resolve() == EDITED
    out = args.out or (ROOT / "dist/index.html" if edited else args.lesson.with_suffix(".html"))
    page = render(json.loads(args.lesson.read_text(encoding="utf-8")), edited)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out)
