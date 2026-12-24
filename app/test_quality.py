"""User-visible requirements. Only the model responses are stubbed."""
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from studio import core, activities
from studio.__main__ import build
from studio.library import index
from test_activities import trial, exercise
from test_studio import config, response_data, verdict


class Predictions(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons = []
        self.in_choices = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "data-answers" in values:
            self.answers = json.loads(values["data-answers"])
        if values.get("class") == "guesses":
            self.in_choices = True

    def handle_data(self, text):
        if self.in_choices:
            self.buttons.append(" ".join(text.split()))

    def handle_endtag(self, tag):
        if tag == "div":
            self.in_choices = False


class QualitySpec(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dest = Path(work.name) / "lessons"
        self.cfg = config(provider="ollama", model="local", level="basic", topic="Проверка заявок",
                          interactive=True, practice=True)
        self.chapter = response_data(core.demo(dict(self.cfg, practice=False, interactive=False)))
        self.extra = dict(practice=[exercise()], experiment=trial())
        self.ok = verdict(sections=4)
        self.ok["evidence"].update(practice=["Проверено"], experiment=["А","Б","В"])

    def test_equivalent_labels_have_one_button_and_one_correct_answer(self):
        """Two conditions with the same visible result must accept the same prediction."""
        exp = self.extra["experiment"]
        exp["metrics"] = []
        for case, outcome in zip(exp["cases"], ["Принято", "Принято ", "Отказ"]):
            case["outcome"] = outcome
        with patch("studio.providers.structured", side_effect=[self.chapter, self.extra, self.ok]):
            build(self.dest, self.cfg, {})
        saved, = index(self.dest)["saved"]
        ui = Predictions()
        ui.feed((self.dest.parent / saved["url"].lstrip("/")).read_text())
        self.assertCountEqual(ui.buttons, ["Принято","Отказ"])
        self.assertEqual([ui.buttons[i] for i in ui.answers], ["Принято","Принято","Отказ"])

    def test_numeric_task_repair_reads_only_its_dependencies_and_then_everything(self):
        self.extra["practice"][0]["answer"] = "1/0"
        fix = dict(field="practice.0.answer", value="3/8", reason="Задача про восемь записей")
        with patch("studio.providers.structured", side_effect=[self.chapter, self.extra,
                                                            {"edits":[fix]}, self.ok]) as model:
            out = build(self.dest, self.cfg, {})
        partial, final = [json.loads(c.args[2].splitlines()[-1]) for c in model.call_args_list[-2:]]
        self.assertIn("practice.0.answer", partial["errors"])
        self.assertEqual(self.chapter["sections"][1], partial["context"]["section"])
        self.assertTrue(all(k.startswith("practice.0.") for k in partial["fields"]))
        self.assertNotIn("sections.0.body.0", partial["fields"])
        self.assertIn("sections.0.body.0", final["fields"])
        self.assertIn("experiment.question", final["fields"])
        self.assertEqual(final["computed"]["practice"][0]["answers"], ["0.38"])
        folder = self.dest/Path(out["url"]).name
        report = json.loads((folder/"review.json").read_text())
        self.assertEqual([x["scope"] for x in report["passes"]], ["practice.0","full"])
        self.assertEqual(report["status"],"passed")
        ui = (folder/"report.html").read_text()
        self.assertIn("Было · 1/0", ui)
        self.assertIn("Стало · 3/8", ui)
        self.assertEqual(len(index(self.dest)["saved"]),1)

    def test_multiple_independent_errors_are_not_silently_excluded(self):
        self.extra["practice"][0]["answer"] = "1/0"
        self.extra["experiment"]["metrics"][0]["expression"] = "x-x"
        with patch("studio.providers.structured", side_effect=[self.chapter,self.extra]+[self.ok]*3) as model:
            with self.assertRaisesRegex(ValueError, "не сохранён"):
                build(self.dest,self.cfg,{},keep_failures=True)
        for c in model.call_args_list[2:]:
            msg = json.loads(c.args[2].splitlines()[-1])
            self.assertIn("practice.0.answer", msg["errors"])
            self.assertIn("experiment.metrics.0.expression", msg["errors"])
        self.assertEqual(index(self.dest)["saved"], [])

    def test_repair_cannot_edit_other_fields_and_cannot_release_an_unchecked_lesson(self):
        self.extra["practice"][0]["answer"] = "1/0"
        change = dict(field="sections.0.body.0", value="Изменить всё", reason="Не по адресу")
        with patch("studio.providers.structured", side_effect=[self.chapter,self.extra,{"edits":[change]}]):
            with self.assertRaises(ValueError):
                build(self.dest,self.cfg,{},keep_failures=True)
        self.assertFalse(index(self.dest)["saved"])

    def test_no_publication_after_scope_fix_if_final_reviewer_rejects(self):
        self.extra["experiment"]["metrics"][0]["expression"] = "x-x"
        repair = dict(field="experiment.metrics.0.expression",value="100/(4+x)",reason="Зависит от x")
        replies = [self.chapter,self.extra,{"edits":[repair]},dict(self.ok,decision="reject")]
        with patch("studio.providers.structured", side_effect=replies):
            with self.assertRaisesRegex(ValueError,"не сохранён") as failed:
                build(self.dest,self.cfg,{},keep_failures=True)
        run = Path(failed.exception.report_url).name
        folder = self.dest/".failed"/run
        self.assertEqual(index(self.dest)["saved"], [])
        self.assertFalse((folder/"index.html").exists())
        self.assertTrue((folder/"draft.json").is_file())
        self.assertEqual(json.loads((folder/"run.json").read_text())["status"], "rejected")
        self.assertIn("Отклонён", (folder/"report.html").read_text())

    def test_missing_telemetry_does_not_turn_into_zero(self):
        from studio import reports
        cfg = dict(self.cfg, provider="openai",topic="<script>hidden</script>")
        def response(text, counts):
            return dict(choices=[dict(message=dict(content=json.dumps(text)))], usage=counts)
        with patch("studio.providers.call", side_effect=[
                response(self.chapter,dict(prompt_tokens=5,completion_tokens=2)),response(self.extra,None),
                response(self.ok,dict(prompt_tokens=11,completion_tokens=4))]):
            out = build(self.dest,cfg,{"openai":"test-private-token"})
        folder = self.dest/Path(out["url"]).name
        usage = json.loads((folder/"run.json").read_text())
        self.assertEqual(usage["totals"], dict(calls=3,measured=2,input=16,output=6,tokens=None))
        self.assertIn("2 из 3", (folder/"report.html").read_text())
        for text in [reports.history(self.dest),(folder/"report.html").read_text(),(folder/"run.json").read_text()]:
            self.assertNotIn("test-private-token",text)
        self.assertNotIn("<script>hidden",reports.history(self.dest))
        self.assertNotIn("<script>hidden",(folder/"report.html").read_text())

    def test_timed_out_model_is_visible_in_failure_history_without_credentials(self):
        with patch("studio.providers.call", side_effect=RuntimeError("Таймаут")):
            with self.assertRaisesRegex(RuntimeError, "Таймаут"):
                build(self.dest,dict(self.cfg,provider="openrouter"),{"openrouter":"sensitive"},keep_failures=True)
        log, = (self.dest/".failed").glob("*/run.json")
        data = json.loads(log.read_text())
        self.assertIsNone(data["totals"]["tokens"])
        self.assertTrue(data["calls"][0]["failed"])
        self.assertEqual(data["status"],"failed")
        self.assertNotIn("sensitive", log.read_text())
        self.assertFalse(index(self.dest)["saved"])

    def test_clean_review_and_repeated_usage_do_not_leak_between_builds(self):
        outputs = iter([self.chapter,self.extra,self.ok]*2)
        def local(url, *args, **kwargs):
            if url.endswith("/tags"):
                return dict(models=[{"name":"local"}])
            if url.endswith("/show"):
                return {}
            return dict(message=dict(content=json.dumps(next(outputs))),prompt_eval_count=21,eval_count=7)
        with patch("studio.providers.call", side_effect=local):
            for _ in range(2):
                out = build(self.dest,self.cfg,{})
                folder = self.dest/Path(out["url"]).name
                log = json.loads((folder/"run.json").read_text())
                self.assertEqual(log["totals"]["tokens"],84)
                self.assertEqual(log["totals"]["calls"],3)
                self.assertEqual(out["review"]["passes"],1)
        self.assertEqual(len(index(self.dest)["saved"]),2)

    def test_quiz_cannot_offer_visually_duplicate_answers(self):
        cfg = dict(self.cfg, quiz=True, practice=False, interactive=False)
        lesson = core.demo(cfg)
        lesson["quiz"][0].update(correct="Все слова", alternatives=["Все  слова","Нет слов"])
        with self.assertRaisesRegex(ValueError, "совпадают"):
            core.verify(lesson, cfg)

    def test_reused_example_and_frozen_metric_block_release(self):
        lesson = dict(self.extra,sections=[dict(example=self.extra["practice"][0]["task"])])
        self.extra["experiment"]["metrics"][0]["expression"] = "x-x"
        _, errors = activities.inspect(lesson)
        self.assertIn("practice.0.task",errors)
        # Each independent requirement should be reported together.
        self.assertIn("experiment.metrics.0.expression",errors)

    def test_codex_usage_and_structured_answer_are_read_separately(self):
        from studio import providers, usage
        from types import SimpleNamespace
        def cli(argv, **kwargs):
            self.assertIn("--json", argv)
            Path(argv[argv.index("--output-last-message")+1]).write_text('{"value":"OK"}')
            events = [dict(type="thread.started", thread_id="private"),
                      dict(type="turn.completed",usage=dict(input_tokens=206,output_tokens=56,cached_input_tokens=80))]
            return SimpleNamespace(returncode=0, stdout="\n".join(map(json.dumps,events)))
        cfg = dict(self.cfg, provider="codex")
        trace = usage.Run(cfg,None)
        with trace.track(), patch("studio.providers.CODEX",__file__), patch("studio.providers.subprocess.run",side_effect=cli):
            result = providers.structured(cfg,{},"Текст",{})
        self.assertEqual(result,{"value":"OK"})
        self.assertEqual(trace.summary("saved")["totals"]["tokens"],262)
        self.assertNotIn("private",str(trace.calls))

    def test_last_turn_cannot_save_new_edits_without_verification(self):
        self.extra["practice"][0]["answer"] = "1/0"
        fix = dict(field="practice.0.answer",value="3/8",reason="Условие задачи")
        unresolved = dict(self.ok,decision="fix",edits=[fix])
        with patch("studio.providers.structured",side_effect=[self.chapter,self.extra,{"edits":[]},self.ok,unresolved]):
            with self.assertRaisesRegex(ValueError,"не сохранён"):
                build(self.dest,self.cfg,{},keep_failures=True)
        self.assertEqual(index(self.dest)["saved"],[])
        log, = (self.dest/".failed").glob("*/review.json")
        data = json.loads(log.read_text())
        self.assertEqual(data["corrected"],0)
        self.assertEqual(data["passes"][-1]["scope"],"full")

    def test_targeted_experiment_cannot_bypass_recalculation(self):
        self.extra["experiment"]["metrics"][0]["expression"] = "1/0"
        bad = dict(field="experiment.metrics.0.expression",value="x-x",reason="Ошибочная замена")
        with patch("studio.providers.structured",side_effect=[self.chapter,self.extra,{"edits":[bad]},self.ok,self.ok]) as model:
            with self.assertRaisesRegex(ValueError,"не меняется"):
                build(self.dest,self.cfg,{})
        self.assertEqual(index(self.dest)["saved"],[])
        for call in model.call_args_list[-2:]:
            self.assertIn("не меняется",call.args[2])

    def test_formula_repair_includes_linked_section_and_final_gate(self):
        self.chapter["formulas"] = [dict(section=2, purpose="Площадь",latex="S=ab",symbols="Длины",
                                           calculation="3*4=15",meaning="Площадь 12")]
        fix = dict(field="formulas.0.calculation",value="3*4=12",reason="Пересчёт")
        with patch("studio.providers.structured",side_effect=[self.chapter,self.extra,{"edits":[fix]},self.ok]) as model:
            result = build(self.dest,self.cfg,{})
        self.assertEqual(result["review"],{"passes":2,"corrected":1})
        scope = json.loads(model.call_args_list[2].args[2].splitlines()[-1])
        self.assertNotIn("experiment.question",scope["fields"])
        self.assertEqual(scope["context"]["section"],self.chapter["sections"][1])
        self.assertIn("3*4=12",model.call_args.args[2])


class PairedReviewTest(unittest.TestCase):
    def test_summary_requires_identical_inputs_and_measured_spend_including_rejections(self):
        from compare_reviews import digest, store, summarize
        cfg = config(provider="ollama", model="local", level="basic")
        lesson = core.demo(cfg)
        calls = [dict(input=100, output=50, seconds=3)]
        with TemporaryDirectory() as work:
            folder = Path(work)
            path = folder / "draft-1.json"
            store(path, dict(cfg=cfg, lesson=lesson, calls=calls))
            full = dict(mode="full", seed=29, topic=cfg["topic"], model=cfg["model"], reference=None, injected=None,
                        input_sha256=digest(lesson), status="failed", review=dict(status="rejected"),
                        seconds=6, calls=calls*2, tokens=300)
            partial = dict(full, mode="focused", status="accepted", review=dict(status="passed"),
                           seconds=3, calls=calls, tokens=150)
            store(folder / "draft-1-original-full.result", full)
            right = folder / "draft-1-original-focused.result"
            store(right, partial)
            summary = summarize([path], False)
            self.assertIn("Нет / Да", summary)
            self.assertIn("<b>450</b> и <b>300</b>", summary)
            for error in [dict(input_sha256="changed"), dict(tokens=42), dict(seed=0),
                          dict(calls=[dict(input=None, output=None, seconds=3)], tokens=None)]:
                right.write_text(json.dumps(partial | error))
                with self.assertRaises(ValueError):
                    summarize([path], False)
