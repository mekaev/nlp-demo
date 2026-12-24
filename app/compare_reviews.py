"""Paired, local-only editorial benchmark. No library writes or hosted model calls."""
import argparse
from copy import deepcopy
import hashlib
from html import escape
import json
from pathlib import Path
import time
from unittest.mock import patch

from studio import activities, core, providers, reports, review
from studio.render import page


def store(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def measure(calls, seed):
    original = providers.call

    def counted(url, body=None, key=None, timeout=360):
        if not url.startswith(providers.OLLAMA + "/"):
            raise ValueError("Разрешена только Ollama")
        if url != providers.OLLAMA + "/api/chat":
            return original(url, body, key, timeout)
        body["options"]["seed"] = seed
        start = time.monotonic()
        row = dict(input=None, output=None, reason="failed")
        calls.append(row)
        try:
            result = original(url, body, key, timeout)
            row.update(input=result.get("prompt_eval_count"), output=result.get("eval_count"),
                       reason=result.get("done_reason"))
            return result
        finally:
            row["seconds"] = round(time.monotonic()-start, 2)
            print(row, flush=True)

    return patch.object(providers, "call", counted)


def digest(draft):
    return hashlib.sha256(json.dumps(draft, sort_keys=True).encode()).hexdigest()


def run(cfg, draft, seed, focused):
    log = dict(mode="focused" if focused else "full", seed=seed, topic=cfg["topic"],
               model=cfg["model"], calls=[], review={}, status="failed")
    log["input_sha256"] = digest(draft)
    start = time.monotonic()
    try:
        with measure(log["calls"], seed):
            final, _, _ = review.review(cfg, {}, deepcopy(draft), None, focused=focused,
                                        report=log["review"], progress=lambda s: print(s, flush=True))
        page(cfg, final)
        log.update(status="accepted", lesson=final)
    except (ValueError, RuntimeError) as exc:
        log["error"] = str(exc)
    log["seconds"] = round(time.monotonic() - start, 2)
    log["tokens"] = tokens(log["calls"])
    return log


def tokens(calls):
    if not calls or any(c.get("input") is None or c.get("output") is None for c in calls):
        return None
    return sum(c["input"] + c["output"] for c in calls)


def recovered(log, task):
    """Match the original numeric key at the question's precision, not the editor's verdict."""
    def value(expr):
        return activities.rounded(activities.calculate(expr), int(task["digits"]))
    answer = log["injected"]
    for step in log["review"].get("passes", []):
        for edit in step["changes"]:
            if edit["field"] == "practice.0.answer":
                answer = edit["value"]
            if edit["field"] in ("practice.0.task", "practice.0.digits"):
                return "Изменено условие"
    try:
        actual = value(answer)
    except ValueError:
        return "Некорректный ключ"
    return actual + (" ✓" if actual == value(log["reference"]) else " ≠")


def summarize(files, inject):
    """Rebuild a local HTML comparison from immutable input / result pairs, without an LLM."""
    modes = ["full", "focused"]
    totals = [0, 0]
    accepted = [0, 0]
    generation = 0
    rows, details = [], []
    for path in files:
        source = json.loads(path.read_text(encoding="utf-8"))
        cfg = core.settings(source["cfg"])
        draft = core.verify(source["lesson"], cfg)
        base = tokens(source["calls"])
        if base is None:
            raise ValueError(f"{path.name} – нет полных счётчиков генерации")
        generation += base
        task = draft["practice"][0] if inject else {}
        original = task.get("answer")
        if inject:
            task["answer"] = "1/0"
        tag = "-fault-" if inject else "-original-"
        pair = [json.loads(path.with_name(path.stem+tag+mode+".result").read_text(encoding="utf-8"))
                for mode in modes]
        if pair[0]["seed"] != pair[1]["seed"]:
            raise ValueError(f"{path.name} – разный seed")
        name = escape(cfg["topic"])
        details.append(f'<h2>{name}</h2><p>{escape(cfg["model"])} · seed {pair[0]["seed"]} · '
                       f'черновик – {reports.num(base)} токенов.</p>')
        result = []
        for i, log in enumerate(pair):
            if (log["mode"] != modes[i] or log["topic"] != cfg["topic"] or log["model"] != cfg["model"]
                    or log["input_sha256"] != digest(draft) or log["tokens"] != tokens(log["calls"])
                    or log["reference"] != original or log["injected"] != ("1/0" if inject else None)):
                raise ValueError(f"{path.name} – нарушена сопоставимость пары")
            if log["tokens"] is None:
                raise ValueError(f"{path.name} – нет полных счётчиков проверки")
            totals[i] += log["tokens"]
            passed = log["status"] == "accepted"
            accepted[i] += int(passed)
            result.append("Да" if passed else "Нет")
            status = "Одобрен" if passed else "Отклонён" if log["review"].get("status") == "rejected" else "Ошибка"
            title = ["А · Полная проверка", "Б · С точечной правкой при возможности"][i]
            key = " · ключ " + escape(recovered(log, task)) if inject else ""
            calls = [[str(k), reports.num(c["input"]), reports.num(c["output"]), str(c["seconds"])]
                     for k, c in enumerate(log["calls"], 1)]
            details.append(f'<details><summary>{title} · {status}{key} · {log["seconds"]} с</summary>'
                           + reports.table(["Вызов", "Вход", "Выход", "Секунды"], calls)
                           + reports.audit(log["review"]) + '<p class="error">' + escape(log.get("error", "")) +
                           '</p></details>')
        a,b = (log["tokens"] for log in pair)
        rows.append([name, reports.num(base), reports.num(a), reports.num(b), reports.num(b-a), " / ".join(result)])
    rows.append(["<b>Всего</b>", reports.num(generation), *map(reports.num, totals),
                 reports.num(totals[1]-totals[0]), f"{accepted[0]} / {accepted[1]}"])
    body = ('<h1>Сколько стоит проверка урока</h1><p>А – редактор всегда получает весь урок. '
            'Б – при ошибке в одном блоке редактор может один раз получить только этот блок и его контекст. '
            'Оба режима требуют одобрения всего урока. Лимит – три прохода.</p>')
    if inject:
        body += ('<p>В каждой паре в одно и то же числовое задание внесена ошибка <code>1/0</code>. '
                 'Галочка означает совпадение с исходным ключом после округления. '
                 'Это отдельная проверка, она не доказывает верность исходного решения.</p>')
    body += reports.table(["Тема", "Черновик", "Проверка А", "Проверка Б", "Б − А", "Допуск А / Б"], rows)
    body += (f'<p>С учётом подготовки одинаковых черновиков на каждый режим приходится '
             f'<b>{reports.num(generation+totals[0])}</b> и <b>{reports.num(generation+totals[1])}</b> токенов.</p>'
             '<p class="sub">Сумма входных и выходных токенов Ollama за все вызовы, включая отказы. '
             'Черновик создавался один раз на пару. Время указано для проверки и сборки HTML без генерации черновика. '
             'Вложенные таблицы показывают длительность самих вызовов. Уроки в библиотеку не записывались.</p>')
    return reports.document("Сравнение режимов проверки", body + "".join(details))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--summary", type=Path, help="Read saved pairs offline and write HTML")
    parser.add_argument("--seed", type=int, default=29)
    parser.add_argument("--inject", action="store_true", help="Replace the first numeric answer by 1/0")
    parser.add_argument("--topics", nargs="+", help="Generate new drafts instead of reusing draft-*.json")
    parser.add_argument("--model")
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    if args.summary and args.topics:
        parser.error("--summary only reads existing pairs")
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.topics:
        if not args.model:
            parser.error("--topics requires --model")
        for i, topic in enumerate(args.topics, 1):
            path = args.folder / f"draft-{i}.json"
            if path.exists():
                raise FileExistsError(path)
            cfg = core.settings(dict.fromkeys(core.OPTIONS, False) | dict(
                provider="ollama", model=args.model, level="basic", topic=topic, notes=args.notes,
                examples=True, quiz=True, summary=True, interactive=True, practice=True))
            calls = []
            with measure(calls, args.seed):
                lesson = providers.generate(cfg, {}, progress=print)
            store(path, dict(cfg=cfg, lesson=lesson, calls=calls))
    files = sorted(args.folder.glob("draft-*.json"))
    if not files:
        parser.error("Provide draft-*.json or --topics")
    if args.summary:
        if args.summary.suffix != ".html":
            parser.error("--summary requires an .html path")
        args.summary.write_text(summarize(files, args.inject), encoding="utf-8")
        return
    for number, path in enumerate(files):
        run_data = json.loads(path.read_text(encoding="utf-8"))
        cfg = core.settings(run_data["cfg"])
        if cfg["provider"] != "ollama" or cfg["gif"] or cfg["image"]:
            raise ValueError("Только локальные текстовые черновики без генерации медиа")
        draft = core.verify(run_data["lesson"], cfg)
        reference = None
        if args.inject:
            if not draft.get("practice") or draft["practice"][0].get("kind") != "number":
                raise ValueError("Для этого опыта нужно числовое задание")
            task = draft["practice"][0]
            reference = task["answer"]
            task["answer"] = "1/0"
        for focused in ((False, True) if number % 2 == 0 else (True, False)):
            tag = ("fault" if args.inject else "original") + ("-focused" if focused else "-full")
            target = args.folder / (path.stem + "-" + tag + ".result")
            if target.exists():
                raise FileExistsError(target)
            print(path.name, cfg["topic"], tag, flush=True)
            result = run(cfg, draft, args.seed, focused)
            result.update(injected="1/0" if args.inject else None, reference=reference)
            store(target, result)
            print(result["status"], result["tokens"], flush=True)


if __name__ == "__main__":
    main()
