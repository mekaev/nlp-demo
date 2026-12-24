"""Generate one lesson, then let the same model revise it using a sampling calculator."""
import argparse
import json
import math
from pathlib import Path
from urllib import request

ROOT = Path(__file__).resolve().parent
TOPIC = json.loads((ROOT / "topic.json").read_text(encoding="utf-8"))
MODEL = "fabricaai/swift-qwen4-gsq:iq3_xxs-bf16"


def simulate(case):
    """Reference implementation for this topic. All supplied base probabilities are sorted."""
    t, p, u = case["T"], case["p"], case["u"]
    if not (t > 0 and 0 < p <= 1 and 0 <= u < 1):
        raise ValueError("Expected T > 0, 0 < p ≤ 1 and 0 ≤ u < 1")
    weights = [x ** (1 / t) for x in TOPIC["base"]]
    total = sum(weights)
    before = [x / total for x in weights]
    mass = 0.0
    for k, x in enumerate(before, 1):
        mass += x
        if mass >= p - 1e-12:
            break
    after = [x / mass for x in before[:k]]
    idx = next(i for i in range(k) if u < sum(after[:i + 1]) - 1e-12 or i == k - 1)
    return dict(count=k, chance=round(100 * after[0], 1), token=TOPIC["tokens"][idx],
                before_pct=[round(x * 100, 4) for x in before],
                mass_pct=round(mass * 100, 4), after_pct=[round(x * 100, 4) for x in after])


def record(**fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def triple(item):
    return {"type": "array", "items": item, "minItems": 3, "maxItems": 3}


STRING = {"type": "string"}
CHOICE = {"type": "integer", "minimum": 1, "maximum": 3}
LESSON = record(
    intro=STRING, temperature=STRING, nucleus=STRING, draw=STRING, limit=STRING,
    practice=triple(record(hint=STRING, count={"type": "integer"}, chance={"type": "number"},
                           token=STRING, explain=STRING)),
    quiz=triple(record(question=STRING, options=triple(STRING), answer=CHOICE, reason=STRING))
)
AUTHOR = """Подготовь короткий интерактивный урок по переданным данным. Верни JSON по схеме.
Пиши по-русски, на "ты", простыми словами, без разметки, канцелярита, двоеточий и фраз "не X, а Y".
Не придумывай данные, не меняй порядок слов. Не упоминай поля JSON, ход генерации, преподавателя или задание автора.
intro – начни с фразы про кота и вопроса о разных продолжениях, объясни токен, 2–3 предложения.
temperature, nucleus, draw – три коротких связанных абзаца лекции по 2–4 предложения. Объясни, что меняется и почему, на нашем примере. Назови top-p, объясни границу, нормировку и роль u. Формулы, интерактив и числа для default будут рядом на странице.
limit – чем выбор по вероятностям отличается от жадного и чего нельзя гарантировать.
practice – решения для трёх cases в заданном порядке. В каждом дай hint (короткая подсказка без ответа), count (сколько слов осталось), chance (вероятность "диване" после top-p в процентах, округли до десятых), token (выбранное при u слово), explain (почему результат такой, 1–2 предложения). Считай до округления. Задания и числа подставит интерфейс.
quiz – три разных вопроса на понимание, по одному о температуре, top-p и случайном выборе. Для каждого дай три правдоподобных коротких варианта, номер единственного верного answer (1, 2 или 3, чередуй позиции) и объяснение reason, понятное без номера. Избегай двусмысленности и вопросов на запоминание фразы.
"""


def ask(messages, schema, model, seed, temperature=0.3):
    body = dict(model=model, messages=messages, format=schema, stream=False, think=False,
                options=dict(seed=seed, temperature=temperature, num_ctx=8192, num_predict=3000),
                keep_alive="3m")
    req = request.Request("http://127.0.0.1:11434/api/chat", json.dumps(body, ensure_ascii=False).encode(),
                          {"Content-Type": "application/json"})
    with request.build_opener(request.ProxyHandler({})).open(req, timeout=300) as r:
        data = json.load(r)
    if data["done_reason"] != "stop":
        raise RuntimeError(f"Incomplete generation: {data['done_reason']}")
    return json.loads(data["message"]["content"]), {
        "model": data["model"], "created_at": data["created_at"], "options": body["options"],
        "input_tokens": data["prompt_eval_count"], "output_tokens": data["eval_count"],
        "seconds": round(data["total_duration"] / 1e9, 2), "load_seconds": round(data["load_duration"] / 1e9, 2)
    }


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def draft(model, seed):
    messages = [{"role": "system", "content": AUTHOR},
                {"role": "user", "content": json.dumps(TOPIC, ensure_ascii=False)}]
    return ask(messages, LESSON, model, seed)


def validate(obj, schema, path="lesson"):
    """Check the small JSON Schema subset used by the local prompts."""
    kind = schema["type"]
    if kind == "object":
        if not isinstance(obj, dict) or obj.keys() != schema["properties"].keys():
            raise ValueError(f"{path}: unexpected or missing fields")
        for key, subschema in schema["properties"].items():
            validate(obj[key], subschema, f"{path}.{key}")
    elif kind == "array":
        if not isinstance(obj, list) or not schema["minItems"] <= len(obj) <= schema["maxItems"]:
            raise ValueError(f"{path}: wrong item count")
        for i, item in enumerate(obj):
            validate(item, schema["items"], f"{path}[{i}]")
    elif kind == "string":
        if not isinstance(obj, str) or not obj.strip() or ("enum" in schema and obj not in schema["enum"]):
            raise ValueError(f"{path}: invalid string")
    elif kind in ("integer", "number"):
        if (type(obj) not in (int, float) or not math.isfinite(obj) or
                (kind == "integer" and type(obj) != int) or
                not schema.get("minimum", -math.inf) <= obj <= schema.get("maximum", math.inf)):
            raise ValueError(f"{path}: invalid number")
    else:
        raise ValueError(f"Unknown schema type {kind}")


def check(lesson):
    validate(lesson, LESSON)
    misses = {}
    for i, (entry, case) in enumerate(zip(lesson["practice"], TOPIC["cases"]), 1):
        expected = simulate(case)
        wrong = [key for key in ("count", "chance", "token") if entry[key] != expected[key]]
        if wrong:
            misses[str(i)] = wrong
    duplicates = [i for i, q in enumerate(lesson["quiz"], 1)
                  if len({s.strip().casefold() for s in q["options"]}) != 3]
    return {"wrong_fields": misses, "duplicate_options": duplicates,
            "correct_fields": 9 - sum(map(len, misses.values())), "solved_cases": 3 - len(misses)}


DECISION = record(
    action={"type": "string", "enum": ["calculate", "edit", "finish"]},
    cases={"type": "array", "items": CHOICE, "minItems": 0, "maxItems": 3},
    focus=STRING
)
REVIEW = """Ты редактор урока. Проверь черновик по исходным фактам и отчёту проверки. Выбери следующее действие.
calculate – запроси точные промежуточные расчёты для нужных номеров практики (cases от 1 до 3) перед правкой, если в числах или выборе есть сомнения. После расчёта сразу получишь возможность отредактировать урок.
edit – внеси правку сразу, если расчёты не нужны.
finish – оставь урок как есть только если все проверки прошли, русский естественный, тесты однозначны, ответы и пояснения согласованы.
В focus перечисли кратко, что проверить или поправить. Для edit и finish оставь cases пустым."""
REVISE = """Верни полную исправленную версию урока по исходной схеме. Исправь все ошибки, в том числе в пояснениях. Результаты инструмента важнее черновика. В расчётах before_pct – проценты до top-p, after_pct – после, mass_pct – сумма оставленных до нормировки. В explain покажи, где относительно u лежит граница или интервал. В hint дай полезный первый шаг без решения.
Пиши грамотным естественным русским языком. Заключай обсуждаемые слова в прямые кавычки. Для чисел в тексте используй запятую. Убери англоязычные вставки кроме top-p, T, p, u, softmax. Избегай жаргона. Отдельно проверь формулировки и верные номера тестов. При вопросе о температуре уточни, что сравниваешь шансы до отсечения. Не добавляй редакторских комментариев."""


def resolved_keys(lesson):
    """Show the actual keyed answer to reviewers so index conventions cannot leak into their judgments."""
    validate(lesson, LESSON)
    quiz = []
    for question in lesson["quiz"]:
        q = question.copy()
        q["correct_option_text"] = q["options"][q.pop("answer") - 1]
        quiz.append(q)
    return dict(lesson, quiz=quiz)


def improve(lesson, model, seed, directory, numeric_review=False):
    trace = []
    for step in (1, 2):
        report = check(lesson)
        context = {"topic": TOPIC, "draft": lesson if numeric_review else resolved_keys(lesson), "checks": report}
        decision, stats = ask([{"role": "system", "content": REVIEW},
                               {"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
                              DECISION, model, seed, 0)
        validate(decision, DECISION)
        entry = dict(before=report, decision=decision, review_call=stats)
        trace.append(entry)
        if decision["action"] == "finish" and report["correct_fields"] == 9 and not report["duplicate_options"]:
            break
        if decision["action"] == "calculate":
            if not decision["cases"]:
                raise ValueError("calculate requires at least one case")
            entry["calculator"] = {str(i): simulate(TOPIC["cases"][i - 1]) for i in decision["cases"]}
        feedback = dict(focus=decision["focus"], checks=report, calculator=entry.get("calculator", {}))
        messages = [{"role": "system", "content": AUTHOR},
                    {"role": "user", "content": json.dumps(TOPIC, ensure_ascii=False)},
                    {"role": "assistant", "content": json.dumps(lesson, ensure_ascii=False)},
                    {"role": "user", "content": REVISE + "\n" + json.dumps(feedback, ensure_ascii=False)}]
        lesson, entry["edit_call"] = ask(messages, LESSON, model, seed, 0.1)
        save(directory / f"revision-{step}.json", lesson)
        entry["after"] = check(lesson)
        save(directory / "trace.json", trace)
        if entry["after"]["correct_fields"] == 9 and not entry["after"]["duplicate_options"]:
            break
    save(directory / "trace.json", trace)
    save(directory / "agent.json", lesson)
    return lesson, trace


def run(directory, seed, model, resume=False, numeric_review=False):
    if not resume:
        directory.mkdir(parents=True, exist_ok=False)
        lesson, stats = draft(model, seed)
        save(directory / "baseline.json", lesson)
        save(directory / "baseline_stats.json", stats)
    else:
        if (directory / "agent.json").exists():
            raise FileExistsError("Choose a fresh run directory")
        lesson = json.loads((directory / "baseline.json").read_text(encoding="utf-8"))
        stats = json.loads((directory / "baseline_stats.json").read_text(encoding="utf-8"))
        if model != stats["model"] or seed != stats["options"]["seed"]:
            raise ValueError("Baseline model and seed must match")
    print(directory.name, "baseline", check(lesson), flush=True)
    revised, trace = improve(lesson, model, seed, directory, numeric_review)
    calls = [stats] + [e[key] for e in trace for key in ("review_call", "edit_call") if key in e]
    result = {"seed": seed, "review_keys": "number" if numeric_review else "text", "baseline": check(lesson), "agent": check(revised), "calls": len(calls),
              "baseline_seconds": stats["seconds"], "agent_seconds": round(sum(c["seconds"] for c in calls), 2),
              "baseline_tokens": stats["input_tokens"] + stats["output_tokens"],
              "agent_tokens": sum(c["input_tokens"] + c["output_tokens"] for c in calls)}
    save(directory / "result.json", result)
    print(directory.name, "agent", result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--resume-baseline", action="store_true")
    parser.add_argument("--numeric-review", action="store_true", help="Reproduce the original pilot with 1-based numeric keys")
    args = parser.parse_args()
    run(args.directory, args.seed, args.model, args.resume_baseline, args.numeric_review)
