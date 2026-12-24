"""Portable lessons. Model strings are always text, never HTML or executable code."""
import base64
import json
import re
from html import escape as h

from . import activities
from .core import BASE, verify, has_attention_lab
from .teaching import math_assets, foundation, formulas


def uri(data, kind):
    return f'data:image/{kind};base64,' + base64.b64encode(data).decode('ascii')


def graphic(scene):
    points = "".join(f'<li><b>{h(s["label"])}</b><em>{h(s["state"])}</em><span>{h(s["detail"])}</span></li>' for s in scene["steps"])
    flow = scene.get("flow", "sequence")
    return f'<figure id="diagram" data-flow="{h(flow)}" class="wide"><figcaption>{h(scene["title"])}</figcaption><ol>{points}</ol></figure>'


def film(movie):
    frames = h(json.dumps(movie.timeline, ensure_ascii=False, separators=(",", ":")))
    transcript = "".join(f'<p>{h(beat["caption"])}</p>' for beat in movie.timeline)
    return f"""<figure id="gif" class="wide motion">
      <figcaption>{h(movie.goal)}</figcaption>
      <canvas id="film" role="img" aria-label="{h(movie.title)}" width="2400" height="1000" data-scene="{frames}"></canvas>
      <p class="explain">{h(movie.timeline[0]["caption"])}</p>
      <div class="transport"><button type="button" id="play">Смотреть</button>
        <input id="seek" type="range" min="0" max="1000" step="1" value="0" aria-label="Ход анимации">
        <button type="button" id="replay" aria-label="Посмотреть сначала" title="Сначала">↺</button></div>
      <details><summary>Читать объяснение</summary>{transcript}</details></figure>"""


def experiment(exp):
    buttons, panels = [], []
    for i, case in enumerate(exp["cases"]):
        buttons.append(f'<button aria-controls="panel{i}" aria-pressed="{str(i==0).lower()}">{h(case["name"])}</button>')
        panels.append(f"""<div class="panel" id="panel{i}"><p><b>{h(case["name"])}</b> · {h(case["condition"])}</p>
          <details><summary>Проверить прогноз</summary>
          <p><strong>{h(case["outcome"])}</strong></p><p>{h(case["why"])}</p></details></div>""")
    return f"""<section id="interactive" class="wide explore">
      <h2>{h(exp["question"])}</h2><p>Выбери условие и предположи, что произойдёт.</p>
      <div class="branches">
        <div class="modes" role="group" aria-label="Условия опыта">{''.join(buttons)}</div>
        <svg class="paths" viewBox="0 0 100 180" preserveAspectRatio="none" fill="none" aria-hidden="true">
          <path d="M0 26 C55 26 45 90 100 90"/><path d="M0 90 H100"/><path d="M0 154 C55 154 45 90 100 90"/>
        </svg>
        <div aria-live="polite">{''.join(panels)}</div>
      </div></section>"""


def investigation(exp, rows):
    """The graph and its answer key share the same validated, precomputed samples."""
    options, panels, expected = [], [], []
    cases, metrics = exp["cases"], exp["metrics"]
    labels = [c["value"].replace(".", ",") if metrics else c["value"] for c in cases]
    if metrics:
        choices = ["Уменьшится", "Не изменится", "Увеличится"]
        predict = f'<b>{h(metrics[0]["label"])}</b> – как изменится этот показатель?'
    else:
        # Use the same equivalence classes as activities.inspect, including for the answer key.
        labels_by_key = {}
        for case in cases:
            text = " ".join(case["outcome"].split())
            labels_by_key.setdefault(activities.normalized(text), text)
        keys = sorted(labels_by_key)
        choices = [labels_by_key[key] for key in keys]
        predict = "Какой результат ожидаешь?"
    for i, case in enumerate(cases):
        title = h(labels[i]) + (" · исходное" if not i else "")
        options.append(f'<button type="button" aria-pressed="{str(not i).lower()}" aria-controls="trial-{i}">{title}</button>')
        if metrics:
            change = rows[i][0] - rows[0][0]
            expected.append(0 if change < 0 else 2 if change > 0 else 1)
        else:
            expected.append(keys.index(activities.normalized(case["outcome"])))
        panels.append(f"""<div id="trial-{i}" class="trial"{' hidden' if i else ''}>
          <p>{h(case["step"])}</p><p><strong>{h(case["outcome"])}</strong></p><p>{h(case["why"])}</p></div>""")
    chart = ""
    if metrics:
        chart = '<div class="measures" aria-live="polite"><div class="measure-note"></div>'
        for metric in metrics:
            unit = "" if metric["unit"] == "-" else " " + metric["unit"]
            chart += f"""<div class="measure" data-unit="{h(unit)}">
              <span>{h(metric["label"])}</span><b></b>
              <div class="track" aria-hidden="true"><i></i><em></em></div></div>"""
        chart += '</div>'
    options_html = "".join(f'<button type="button" aria-pressed="false">{h(s)}</button>' for s in choices)
    return f"""<section id="interactive" class="wide explore investigation"
        data-values="{h(json.dumps(rows))}" data-answers="{h(json.dumps(expected))}">
      <h2>{h(exp["question"])}</h2><p>{h(exp["context"])}</p>
      <div class="factor"><strong>{h(exp["control"])}</strong>
        <div class="settings" role="group" aria-label="{h(exp["control"])}">{''.join(options)}</div></div>
      <div class="observations">{chart}
        <p class="try-other">Выбери другое условие и сделай прогноз.</p>
        <div class="forecast" hidden><p>{predict}</p>
          <div class="guesses">{options_html}</div>
          <button type="button" class="skip">Посмотреть результат</button></div>
        <div class="verdict" role="status"></div>
        {''.join(panels)}
      </div></section>"""


def answer_form(task, key, index):
    numeric = task["kind"] == "number"
    if numeric:
        places = int(task["digits"])
        prompt = ("Округли до целого" if not places else
                  "Округли до " + str(places) + (" знака" if places == 1 else " знаков") + " после запятой")
    else:
        prompt = "Введи короткий ответ"
    unit = "" if task["unit"] == "-" else h(task["unit"])
    return f"""<form class="answer" data-key="{h(json.dumps(key, ensure_ascii=False))}"
               data-kind="{task['kind']}" data-digits="{task['digits']}">
      <label for="answer-{index}">{prompt}</label>
      <div class="answer-row">
        <input id="answer-{index}" aria-describedby="problem-{index}" inputmode="{'decimal' if numeric else 'text'}"
               maxlength="120" autocomplete="off" placeholder="Твой ответ"><span>{unit}</span>
        <button type="submit">Проверить</button>
        <button type="reset" class="start-over">Заново</button>
      </div>
      <div class="reply" role="status" hidden><strong></strong><p hidden>{h(task["feedback"])}</p></div>
      </form>"""


def exercises(tasks, keys):
    result = '<section id="practice"><h2>Практика</h2>'
    for i, t in enumerate(tasks, 1):
        field = answer_form(t, keys[i-1], i) if keys else ""
        link = f'<a class="revisit" href="#chapter-{t["section"]}">Повторить раздел {t["section"]}</a>' if keys else ""
        result += f"""<div class="task"><strong id="problem-{i}">{i}. {h(t["task"])}</strong>
          {field}<details><summary>Подсказка</summary><p>{h(t["hint"])}</p>{link}</details>
          <details><summary>Решение</summary><p>{h(t["solution"])}</p></details></div>"""
    return result + '</section>'


def questions(quiz):
    result = '<section id="quiz"><h2>Тест</h2>'
    for i, q in enumerate(quiz):
        choices = q["alternatives"].copy()
        idx = (i+1) % 3
        choices.insert(idx, q["correct"])
        labels = "".join(f'<label><input type="radio" name="q{i}" value="{j}" required>{h(s)}</label>'
                         for j,s in enumerate(choices))
        result += f"""<form data-correct="{idx}"><fieldset><legend>{i+1}. {h(q["question"])}</legend>
          {labels}</fieldset><button type="submit">Проверить</button>
          <div class="reply" hidden role="status"><strong></strong><p>{h(q["reason"])}</p></div>
          <noscript><details><summary>Ответ</summary>{h(q["correct"])} {h(q["reason"])}</details></noscript></form>"""
    return result + '<div class="toolbar"><strong id="score" aria-live="polite"></strong><button id="retry">Начать заново</button></div></section>'


def review_details(report):
    final = report["passes"][-1]
    local = final["local"]
    stats = [f'Проходов проверки – {len(report["passes"])}', f'правок – {report["corrected"]}',
             f'числовых сравнений – {local["comparisons"]}']
    if local["expressions"] and local["katex"]:
        stats.append(f'выражений KaTeX – {local["expressions"]}')
    labels = {"sections":"Текст", "terms":"Определения", "formulas":"Формулы", "scene":"Схема",
              "animation":"Анимация", "experiment":"Эксперимент", "practice":"Практика", "quiz":"Тест",
              "infographic":"Инфографика"}
    reasons = []
    for step in report["passes"]:
        for edit in step["changes"]:
            name = labels.get(edit["field"].split(".")[0], "Текст")
            reasons.append(f'<li><b>{name}</b> – {h(edit["reason"])}</li>')
        if step["decision"] == "redraw" and "invalid" not in step:
            reasons.append("<li><b>Анимация</b> – модель заново построила сцену.</li>")
    changes = "<ul>" + "".join(dict.fromkeys(reasons)) + "</ul>" if reasons else ""
    note = "Программа пересчитывает простые числовые равенства. Смысл формул и объяснений оценивает модель."
    if "animation" in final["evidence"] or "diagram" in final["evidence"]:
        note += " Для схем и анимаций модель видит описание объектов и подписи. Отображение на экране она не проверяет."
    if "infographic" in final["evidence"]:
        note += " Проверка инфографики охватывает только её план до создания изображения."
    return (f'<details class="review" id="review"><summary>Что проверил агент</summary>'
            f'<p>{", ".join(stats)}.</p>{changes}<p>{note}</p></details>')


def page(cfg, lesson, movie=None, picture=None, *, adapter_lab=False, report=None):
    verify(lesson, cfg)
    computed, errors = activities.inspect(lesson)
    if errors:
        raise ValueError(next(iter(errors.values())))
    if bool(movie) != cfg["gif"] or bool(picture) != cfg["image"]:
        raise ValueError("Выбранные материалы ещё не собраны.")
    attention = "terms" not in lesson and has_attention_lab(cfg)
    title = h(cfg["topic"])
    content = [f'<div class="intro"><h1>{title}</h1>'
               f'<p>{h(lesson["lead"])}</p></div>']
    plan = lesson.get("infographic")
    scene = lesson.get("scene")
    exp = lesson.get("experiment", {})
    for i, section in enumerate(lesson["sections"]):
        extra = f'<aside><b>Пример</b> {h(section["example"])}</aside>' if cfg["examples"] else ""
        paragraphs = "".join(f'<p>{h(block.strip())}</p>' for block in section["body"].split("\n\n") if block.strip())
        content.append(f'<section class="part"><h2>{h(section["title"])}</h2>{paragraphs}{extra}</section>')
        if i == 0 and not attention:
            content.append(foundation(lesson, False))
        if i == 1 and attention:
            content.append(foundation(lesson, True))
        if scene and scene.get("section", 1) == i+1:
            content.append(graphic(scene))
        content.append(formulas(lesson, i+1))
        if picture and plan["section"] == i+1:
            content.append(f'<figure id="image" class="wide"><figcaption>{h(plan["question"])}</figcaption>'
                           f'<img src="{uri(picture,"png")}" alt="{h(plan["visual"])}">'
                           f'<p>{h(plan["takeaway"])}</p></figure>')
        if movie and movie.section == i+1:
            content.append(film(movie))
        if exp.get("section") == i+1 and "metrics" in exp:
            content.append(investigation(exp, computed.get("metrics", [])))
        if i == 1 and attention and cfg["interactive"]:
            content.append((BASE/"lab.html").read_text(encoding="utf-8"))
        if i == 4 and adapter_lab:
            content.append((BASE/"adapter-lab.html").read_text(encoding="utf-8"))
    if cfg["interactive"] and not attention and not adapter_lab and "metrics" not in exp:
        content.append(experiment(lesson["experiment"]))
    if cfg["practice"]:
        content.append(exercises(lesson["practice"], computed.get("practice", [])))
    if cfg["quiz"]:
        content.append(questions(lesson["quiz"]))
    if cfg["summary"]:
        content.append(f'<section id="summary"><small>Итог</small><p>{h(lesson["summary"])}</p></section>')
    attribution = ('Учебный пример с вымышленным каталогом. '
                   '<a href="https://developers.openai.com/api/docs/guides/function-calling/">Как работает вызов функций</a>.'
                   if cfg["provider"] == "demo" else
                   f'Черновик подготовлен с помощью {h(cfg["model"] or cfg["provider"])}. Перед использованием проверь факты и решения.')
    if report:
        content.append(review_details(report))
    if adapter_lab:
        attribution = ('Учебный расчёт для двух токенов. Исходный текст модели отредактирован. '
                       '<a href="https://arxiv.org/pdf/2106.09685#page=4">Hu и др., LoRA, §4.1</a>.')
    if attention:
        attribution+=' <a href="https://arxiv.org/pdf/1706.03762#page=4">Vaswani и др., Attention Is All You Need, §3.2</a>.'
        attribution+=' <a href="https://huggingface.co/docs/transformers/cache_explanation">Как работает KV-кэш</a>.'
    if picture:
        attribution += " Инфографика – " + ("Codex." if cfg.get("image_provider") == "codex" else "GPT Image.")
    return reader(title, "".join(content), attribution)


def reader(title, body, attribution):
    def asset(name):
        return (BASE/name).read_text(encoding="utf-8")
    css=asset("lesson.css")+"\n"+asset("typography.css")
    js=asset("typography.js")+"\n"+asset("lesson.js")
    if "<canvas" in body:
        js+="\n"+asset("player.js")
    if any(x in body for x in ('class="equation"',r"\(",r"\[","$")):
        styles, engine=math_assets()
        css=styles+"\n"+css
        js=engine+"\n;\n"+js
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
    <style>{css}</style></head><body id="start">
    <header><div class="reader-head"><a class="brand" href="/#library">← Библиотека</a>
      <a class="running-title" href="#start">{title}</a>
      <div class="reading-tools"><button id="theme" type="button" aria-label="Тёмная тема"></button>
        <details data-type-settings></details></div></div><div class="reading-progress"></div></header>
    <div class="reader-layout">
      <details class="contents" open><summary>Содержание</summary><nav aria-label="Содержание"></nav></details>
      <div class="chapter"><main>{body}</main>
      <footer>{attribution} <a href="#start">Наверх</a></footer></div>
    </div><script>{js}</script></body></html>"""


def archived(path):
    """Reuse a saved chapter's original markup and assets without changing it on disk."""
    from .animation import animate
    edition = path.with_name("edition.json")
    if edition.is_file():
        # An edited reading copy can accompany a saved manuscript. The raw run stays intact.
        def load(name):
            return json.loads(path.with_name(name).read_text(encoding="utf-8"))
        cfg, lesson, edits = load("settings.json"), load("lesson.json"), load("edition.json")
        for number, changes in edits.pop("chapters").items():
            lesson["sections"][int(number)-1].update(changes)
        lab = edits.pop("lab") == "adapter"
        lesson.update(edits)
        movie = animate(load("storyboard.json"), lesson["sections"]) if cfg["gif"] else None
        picture = path.with_name("image.png").read_bytes() if cfg["image"] else None
        return page(cfg, lesson, movie, picture, adapter_lab=lab)
    document=path.read_text(encoding="utf-8")
    if '<main id="start">' in document:
        # The original sampling experiment has its own interactive lab and styles.
        css=(BASE/"typography.css").read_text(encoding="utf-8")
        js=(BASE/"typography.js").read_text(encoding="utf-8")
        document=document.replace("</nav>", '</nav><div class="reading-tools"><button id="theme" type="button" aria-label="Тёмная тема"></button><details data-type-settings></details></div>', 1)
        document=document.replace('>Опыт</a>', '>Выбор токена</a>').replace('>Разбор</a>', '>Температура и top-p</a>')
        style="""html:root{--serif:var(--reading);font-size:calc(18px * var(--type-scale))}
        @media(max-width:900px){.head{flex-wrap:wrap;padding:9px 0}.head nav{order:3;flex:0 0 100%;font-size:14px;flex-wrap:wrap;gap:6px;padding:8px 0}
        html:root{font-size:calc(16px * var(--type-scale))}}"""
        style += (BASE/"sampling-theme.css").read_text(encoding="utf-8")
        return document.replace("</head>",f"<style>{css}{style}</style></head>").replace("</body>",f"<script>{js}</script></body>")
    if '<main>' not in document or '<div class="intro">' not in document:
        return document
    title=document.split("<title>",1)[1].split("</title>",1)[0]
    body=document.split("<main>",1)[1].split("</main>",1)[0].replace("<section><h2>",'<section class="part"><h2>')
    body=body.replace('<details class="review">', '<details class="review" id="review">')
    body=body.replace('<small>Практика</small><h2>Попробуй самостоятельно</h2>', '<h2>Практика</h2>')
    body=body.replace('<small>Тест</small><h2>Проверь себя</h2>', '<h2>Тест</h2>')
    footer=document.split("<footer>",1)[1].split("</footer>",1)[0].split('<a href="#start">')[0]
    # Old covers lacked the wide class used for instructional infographics.
    if '<figure id="image">' in body:
        body=re.sub(r'<figure id="image">.*?</figure>', '', body, flags=re.S)
        footer=re.sub(r' Изображение создано [^.]+\.', '', footer)
    body=re.sub(r'<button id="save-image"[^>]*>[^<]*</button>', '', body)
    if '<figure id="gif"' in body and '<canvas id="film"' not in body:
        start=body.index('<figure id="gif"')
        end=body.index('</figure>',start)+len('</figure>')
        old=body[start:end]
        plan=path.with_name("storyboard.json")
        if plan.is_file():
            scene=json.loads(plan.read_text(encoding="utf-8"))
            parts=json.loads(path.with_name("lesson.json").read_text(encoding="utf-8"))["sections"]
            figure=film(animate(scene,parts))
        else:
            # Early saved examples only have a raster animation, with no object coordinates.
            still=old.split('<img id="film"',1)[1].split('>',1)[0]
            clip=old.split('id="download" href="',1)[1].split('"',1)[0]
            explanation=old[old.index("<details>"):old.index("</details>")+10]
            figure=(f'<figure id="gif" class="wide motion"><img id="legacy-film" data-motion="{clip}" {still}>'
                    f'<button id="legacy-play" type="button">Смотреть</button>{explanation}</figure>')
        body=body[:start]+figure+body[end:]
    return reader(title,body,footer)
