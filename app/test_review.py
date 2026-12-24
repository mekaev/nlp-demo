"""Model-independent regressions for the last editorial pass."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from studio import checks, core, review
from studio.__main__ import build
from studio.animation import animate
from test_studio import config, storyboard, verdict


class ArithmeticTest(unittest.TestCase):
    def test_numeric_subset_and_literal_tex(self):
        tests = [
            (r"4\times5=20", True), ("6×4=25", False),
            (r"\frac{1}{256}\approx0{,}39\%", True),
            (r"\frac{1}{256}\approx39\%", False),
            (r"\frac{2 \cdot 8}{4096}=\frac{1}{256}", True),
            (r"2\cdot4096\cdot8=65\,536", True),
            (r"1/0=10", False), ("2^{10}=1 025", False)]
        for expression, expected in tests:
            self.assertEqual([x for x,_ in checks.arithmetic(expression)], [expected], expression)
        self.assertEqual([x for x,_ in checks.arithmetic(
            r"\begin{aligned}P&=7^2=49\\Q&=7\cdot3=20\end{aligned}")], [True,False])
        for expr in ("x + y", "foo()", "2**5000", "1//3", "__import__('os')", "1;print(3)"):
            self.assertIsNone(checks.number(expr))

    def test_numeric_claims_in_diagram_and_frame_text(self):
        stats=checks.inspect({"scene.steps.1.state":"Сумма: 4 × 3 = 15 клеток",
                              "animation.beats.0.caption":"Получили 7 · 3 = 21, проверяем",
                              "lead":"x + 2 = 4, отсюда x = 2"})
        self.assertEqual(list(stats["errors"]),["scene.steps.1.state"])
        self.assertEqual(stats["comparisons"],2)

    def test_quiz_distractors_are_typeset_but_not_forced_to_be_true(self):
        stats=checks.inspect({"quiz.0.alternatives.0":r"\(4 \times 3 = 15\)",
                              "quiz.0.alternatives.1":"4 × 3 = 8",
                              "quiz.0.correct":"4 × 3 = 7"})
        self.assertEqual(list(stats["errors"]), ["quiz.0.correct"])
        self.assertEqual(stats["expressions"],1)

    def test_broken_math_is_detected_before_rendering(self):
        stats=checks.inspect({"quiz.0.reason":r"Результат \(1 + 2",
                              "formulas.1.latex":r"\unknown{a}",
                              "formulas.2.latex":r"X^\top"})
        self.assertIn("quiz.0.reason",stats["errors"])
        if stats["katex"]:
            self.assertIn("formulas.1.latex",stats["errors"])
        self.assertNotIn("formulas.2.latex",stats["errors"])


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.cfg=config(provider="codex",model="listed",topic="Площадь поля",diagram=True,gif=True,
                        examples=True, level="basic")
        self.lesson=core.demo(self.cfg)
        self.lesson["formulas"]=[dict(latex="S=ab", purpose="Площадь",symbols="Длины сторон",
                                      calculation="4*3=15",meaning="Площадь 12")]
        self.plan=storyboard(self.lesson)
        self.ok=verdict(sections=4,diagram=True,movie=True)

    @patch("studio.providers.structured")
    def test_approval_cannot_override_arithmetic_or_publish_partial_data(self, model):
        model.return_value=self.ok
        with TemporaryDirectory() as work, patch("studio.providers.generate",return_value=self.lesson), \
             patch("studio.motion.direct",return_value=(self.plan,animate(self.plan,self.lesson["sections"]))):
            with self.assertRaisesRegex(ValueError,"не сохранён"):
                build(Path(work),self.cfg,{})
            self.assertEqual(list(Path(work).iterdir()),[])
        self.assertEqual(model.call_count,review.MAX_PASSES)

    @patch("studio.providers.structured")
    def test_explicit_rejection_skips_image_and_keeps_library_intact(self, model):
        model.return_value=dict(self.ok,decision="reject")
        cfg=dict(self.cfg,image=True,image_provider="openai",image_kind="infographic")
        with TemporaryDirectory() as work, patch("studio.providers.generate",return_value=self.lesson), \
             patch("studio.motion.direct",return_value=(self.plan,animate(self.plan,self.lesson["sections"]))), \
             patch("studio.providers.infographic") as art:
            with self.assertRaisesRegex(ValueError,"не сохранён"):
                build(Path(work),cfg,{})
            art.assert_not_called()
            self.assertEqual(list(Path(work).iterdir()),[])

    @patch("studio.providers.structured")
    def test_write_failure_does_not_publish_partial_folder(self, model):
        self.lesson["formulas"][0]["calculation"]="4*3=12"
        model.return_value=self.ok
        save_text=Path.write_text
        def fail_html(path,*args,**kwargs):
            if path.name=="index.html":
                raise OSError("disk full")
            return save_text(path,*args,**kwargs)
        with TemporaryDirectory() as work, patch("studio.providers.generate",return_value=self.lesson), \
             patch("studio.motion.direct",return_value=(self.plan,animate(self.plan,self.lesson["sections"]))), \
             patch.object(Path,"write_text",fail_html):
            with self.assertRaisesRegex(OSError,"disk full"):
                build(Path(work),self.cfg,{})
            self.assertEqual(list(Path(work).iterdir()),[])

    @patch("studio.providers.structured")
    def test_changes_rechecked_in_every_medium_and_published_together(self, model):
        fixes={"formulas.0.calculation":r"4\cdot3=12","scene.steps.1.state":"12",
               "animation.beats.0.caption":"Получили 12","animation.beats.0.put.0.label":"12",
               "sections.1.body.0":"Поле состоит из двенадцати клеток."}
        changes=[dict(field=k,value=v,reason="Проверка площади <script>bad()</script>") for k,v in fixes.items()]
        model.side_effect=[dict(self.ok,decision="fix",edits=changes),self.ok]
        with TemporaryDirectory() as work, patch("studio.providers.generate",return_value=self.lesson), \
             patch("studio.motion.direct",return_value=(self.plan,animate(self.plan,self.lesson["sections"]))):
            stages=[]
            result=build(Path(work),self.cfg,{"codex":"private-key"},progress=stages.append)
            self.assertEqual(stages,["Собираю анимацию","Проверяю урок","Повторно проверяю урок · проход 2",
                                     "Сохраняю урок в библиотеке"])
            root=Path(work)/Path(result["url"]).name
            self.assertEqual(result["review"],{"passes":2,"corrected":len(changes)})
            self.assertEqual(json.loads((root/"review.json").read_text())["status"],"passed")
            self.assertIn("Получили 12",(root/"storyboard.json").read_text())
            self.assertIn("Получили 12",(root/"index.html").read_text())
            html=(root/"index.html").read_text()
            self.assertIn("Что проверил агент",html)
            self.assertIn('id="review"',html)
            self.assertIn("Проверка площади &lt;script&gt;",html)
            self.assertNotIn("<script>bad()</script>",html)
            self.assertNotIn("4*3=15",(root/"lesson.json").read_text())
            for f in root.iterdir():
                self.assertNotIn("private-key",f.read_text())
            self.assertEqual(self.lesson["formulas"][0]["calculation"],"4*3=15")
            self.assertEqual(self.plan["beats"][0]["put"][0]["label"],"А")
            self.assertIn("Получили 12",model.call_args.args[2])
            self.assertNotIn("4*3=15",model.call_args.args[2])

    @patch("studio.providers.structured")
    def test_unsafe_targets_are_rejected(self, model):
        for path in ["__class__", "animation.beats.0.put.0.w", "settings.model", "scene.section"]:
            model.return_value=dict(self.ok,decision="fix",edits=[dict(field=path,value="1",reason="X")])
            with self.assertRaisesRegex(ValueError,"invalid string"):
                review.review(self.cfg,{},self.lesson,self.plan)

    @patch("studio.providers.structured")
    def test_change_diagram_connections_with_existing_layouts_only(self, model):
        self.lesson["formulas"]=[]
        self.lesson["scene"].update(section=1,flow="sequence")
        def layout(name):
            return dict(self.ok,decision="fix",edits=[dict(field="scene.flow",value=name,
                                                           reason="Показать два параллельных расчёта")])
        model.side_effect=[layout("invalid"),layout("parallel"),self.ok]
        lesson, _, report=review.review(self.cfg,{},self.lesson,self.plan)
        self.assertIn("invalid",report["passes"][0])
        self.assertEqual(lesson["scene"]["flow"],"parallel")
        self.assertEqual(report["corrected"],1)

    @patch("studio.providers.structured")
    def test_rejected_layout_is_not_applied_and_new_draft_is_rechecked(self, model):
        self.lesson["formulas"][0]["calculation"]="4*3=12"
        model.side_effect=[dict(self.ok,decision="fix",edits=[dict(field="animation.beats.0.put.0.label",
                            value="Текст"*30,reason="Уточнение")]),
                           dict(self.ok,decision="fix",edits=[dict(field="animation.beats.0.put.0.label",
                            value="12",reason="Уточнение")]),self.ok]
        _, plan, report=review.review(self.cfg,{},self.lesson,self.plan)
        self.assertIn("invalid",report["passes"][0])
        self.assertEqual(plan["beats"][0]["put"][0]["label"],"12")
        self.assertEqual(report["corrected"],1)

    @patch("studio.providers.structured")
    def test_unrelated_paraphrase_does_not_cancel_a_numeric_fix(self, model):
        edits=[dict(field="formulas.0.calculation",value="4*3=12",reason="Число клеток"),
               dict(field="animation.source",value="Просто пересказ исходной фразы",reason="Цитата")]
        model.side_effect=[dict(self.ok,decision="fix",edits=edits),self.ok]
        lesson, plan, report=review.review(self.cfg,{},self.lesson,self.plan)
        self.assertEqual(lesson["formulas"][0]["calculation"],"4*3=12")
        self.assertEqual(plan["source"],self.plan["source"])
        self.assertIn("skipped",report["passes"][0])
        self.assertEqual(report["corrected"],1)

    @patch("studio.providers.structured")
    def test_invalid_fix_is_not_forgotten_on_empty_approval(self, model):
        self.lesson["formulas"][0]["calculation"]="4*3=12"
        model.side_effect=[dict(self.ok,decision="fix",edits=[dict(field="animation.beats.0.put.0.label",
                            value="Текст"*30,reason="Уточнение")]),self.ok,self.ok]
        with self.assertRaisesRegex(ValueError,"не сохранён"):
            review.review(self.cfg,{},self.lesson,self.plan)

    @patch("studio.providers.structured")
    @patch("studio.motion.direct")
    def test_redraw_is_verified_before_release(self, director, model):
        self.lesson["formulas"][0]["calculation"]="4*3=12"
        new=dict(self.plan,title="Новое движение")
        director.return_value=(new,animate(new,self.lesson["sections"]))
        model.side_effect=[dict(self.ok,decision="redraw"),self.ok]
        _, plan, report=review.review(self.cfg,{},self.lesson,self.plan)
        self.assertEqual(plan,new)
        self.assertIn(new["title"],model.call_args.args[2])
        self.assertEqual(director.call_args.kwargs["feedback"],"\n".join(self.ok["evidence"]["animation"]))
        self.assertEqual(report["corrected"],1)
