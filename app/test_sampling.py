"""Offline regression tests for the sampling, review and build stages."""
from pathlib import Path
import copy
import json
import unittest

from build import EDITED, render
from generate import ROOT, TOPIC, check, resolved_keys, simulate


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class SamplingTest(unittest.TestCase):
    def test_examples(self):
        for case, expected in zip([TOPIC["default"]] + TOPIC["cases"], [
            (3, 47.1, "ковре"), (2, 71.9, "диване"), (2, 61.5, "ковре"), (4, 33.4, "кресле")
        ]):
            result = simulate(case)
            self.assertEqual((result["count"], result["chance"], result["token"]), expected)

    def test_stops_on_equality(self):
        for p, count in [(0.4, 1), (0.65, 2), (0.66, 3), (0.85, 3), (1, 5)]:
            self.assertEqual(simulate(dict(T=1, p=p, u=0.1))["count"], count)

    def test_half_open_intervals(self):
        for u, token in [(0, "диване"), (0.399, "диване"), (0.4, "ковре"), (0.65, "кресле"),
                         (0.85, "полке"), (0.95, "клавиатуре"), (0.999, "клавиатуре")]:
            self.assertEqual(simulate(dict(T=1, p=1, u=u))["token"], token)

    def test_reject_invalid_settings(self):
        for key, value in [("p", 0), ("p", 1.1), ("T", 0), ("u", 1), ("u", -0.01)]:
            with self.assertRaises(ValueError):
                simulate({**TOPIC["default"], key: value})


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.data = load(EDITED)

    def test_reproduces_wrong_choice(self):
        bad = load(ROOT / "runs/pilot/baseline.json")
        self.assertEqual(bad["practice"][1]["token"], "диване")
        self.assertEqual(check(bad)["wrong_fields"]["2"], ["token"])
        self.assertEqual(check(bad)["correct_fields"], 4)
        with self.assertRaises(ValueError):
            render(bad, False)

    def test_judge_gets_text_not_index(self):
        original = copy.deepcopy(self.data)
        self.assertEqual([q["correct_option_text"] for q in resolved_keys(self.data)["quiz"]],
                         ["Шансы сблизятся, а порядок слов сохранится.",
                          "Набор слов и их итоговые шансы останутся прежними.",
                          "Положение метки и выбранное слово."])
        self.assertEqual(self.data, original)
        self.data["quiz"][0]["answer"] = 0
        with self.assertRaises(ValueError):
            resolved_keys(self.data)

    def test_edited_key_regression(self):
        old = resolved_keys(load(ROOT / "runs/seed-29/agent.json"))["quiz"]
        new = resolved_keys(load(ROOT / "runs/recheck-29/agent.json"))["quiz"]
        self.assertEqual(old[2]["correct_option_text"], "Первый")
        self.assertEqual(new[2]["correct_option_text"], "Второй")
        self.assertEqual(new[1]["correct_option_text"], "Два")

    def test_invalid_quiz(self):
        options = self.data["quiz"][0]["options"]
        options[2] = options[0].upper() + " "
        with self.assertRaises(ValueError):
            render(self.data, False)
        del self.data["practice"][0]
        with self.assertRaises(ValueError):
            check(self.data)

    def test_safe_html(self):
        self.data["intro"] = '</p><script>unexpected()</script>'
        page = render(self.data, False)
        self.assertNotIn(self.data["intro"], page)
        self.assertIn("&lt;script&gt;unexpected()", page)

    def test_saved_lesson(self):
        self.assertEqual(check(self.data)["solved_cases"], 3)
        page = render(self.data, True)
        self.assertEqual(page, (ROOT / "dist/index.html").read_text(encoding="utf-8"))
        self.assertEqual(page.count("<form "), 6)
        self.assertNotIn("@@", page)
        unedited = render(load(ROOT / "runs/seed-43/agent.json"), False)
        self.assertEqual(unedited, (ROOT / "dist/agent.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
