"""Recompute the original paired pilot from raw outputs without calling the model."""
from statistics import median

from evaluate import read
from generate import ROOT, check

RUNS = ROOT / "runs"


def metrics(name):
    fields = cases = 0
    tokens, seconds, requests = [], [], []
    for folder in ("pilot", "seed-29", "seed-43"):
        run = RUNS / folder
        score = check(read(run / (name + ".json")))
        fields += score["correct_fields"]
        cases += score["solved_cases"]
        calls = [read(run / ("control_stats.json" if name == "control" else "baseline_stats.json"))]
        if name == "agent":
            for step in read(run / "trace.json"):
                calls.extend(step[k] for k in ("review_call", "edit_call") if k in step)
        tokens.append(sum(c["input_tokens"] + c["output_tokens"] for c in calls))
        seconds.append(sum(c["seconds"] for c in calls))
        requests.append(len(calls))
    return fields, cases, median(requests), median(tokens), round(median(seconds), 2)


def preferences(path):
    order_swaps = read(path)
    for category in ("lecture", "practice", "quiz"):
        winners = []
        for record in order_swaps:
            vote = record["judgment"][category]
            winners.append("tie" if vote == "tie" else record["order"]["AB".index(vote)])
        yield category, winners


if __name__ == "__main__":
    print("variant   fields   cases   calls   tokens   seconds (medians per lesson)")
    for name in ("baseline", "control", "agent"):
        fields, cases, calls, tokens, seconds = metrics(name)
        print(f"{name:9} {fields:2}/27    {cases}/9     {calls:3}   {tokens:6}    {seconds:6.2f}")
    for path in sorted((RUNS / "pilot").glob("judge-text-*.json")):
        print(path.name, dict(preferences(path)))
