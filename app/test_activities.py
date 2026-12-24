"""Activities should work from lesson data for previously unseen subjects."""
import json
from unittest import TestCase
from unittest.mock import patch

from studio import activities, core, providers, review
from studio.render import page
from test_studio import config, response_data, verdict


def exercise():
    return dict(section=2, task="Какова доля трёх ошибок в восьми записях?",
                hint="Раздели число ошибок на размер выборки.", kind="number",
                answer="3/8", unit="-", digits="2", mistake="3/5",
                feedback="Ты учёл в знаменателе только верные записи.",
                solution="Три из восьми дают 0,375, после округления 0,38.")


def trial():
    return dict(section=2, question="Как меняется доля ошибок?",
                context="Добавляй только верные записи к четырём записям с одной ошибкой.",
                control="Новых записей", metrics=[dict(label="Доля ошибок", unit="%", expression="100/(4+x)")],
                cases=[dict(value=str(n), step=f"Добавь {n}.", outcome=f"Одна ошибка из {4+n}.",
                            why="Ошибок столько же, объём выборки растёт.") for n in (0, 1, 4)])


def offline_example():
    cfg=config(provider="codex", model="listed", level="basic", topic="Контроль качества",
               practice=True, interactive=True)
    lesson=core.demo(dict(cfg, practice=False, interactive=False))
    exp=trial()
    exp["metrics"].append(dict(label="Двойная доля", unit="%", expression="200/(4+x)"))
    return page(cfg,dict(lesson,practice=[exercise()],experiment=exp))


class ActivitiesTest(TestCase):
    def setUp(self):
        self.cfg=config(provider="codex", model="listed", level="basic", effort="medium",
                        topic="Обработка заявок", practice=True, interactive=True)
        self.draft=core.demo(dict(self.cfg, practice=False, interactive=False))
        self.lesson=dict(self.draft, practice=[exercise()], experiment=trial())

    @patch("studio.providers.structured")
    def test_selected_blocks_follow_the_manuscript_using_the_same_model(self, llm):
        for practice,interactive in [(False,False),(False,True),(True,False),(True,True)]:
            cfg=dict(self.cfg,practice=practice,interactive=interactive)
            llm.reset_mock()
            extra={}
            if practice:
                extra["practice"]=[exercise()]
            if interactive:
                extra["experiment"]=trial()
            llm.side_effect=[response_data(self.draft),extra]
            self.assertEqual(providers.generate(cfg,{}),dict(self.draft,**extra))
            self.assertEqual(llm.call_count,1+bool(extra))
            self.assertFalse({"practice","experiment"} & llm.call_args_list[0].args[3]["properties"].keys())
            if extra:
                args=llm.call_args.args
                self.assertEqual(args[0],cfg)
                self.assertEqual(json.loads(args[2].splitlines()[-1])["lesson"],self.draft)
                self.assertEqual(set(args[3]["properties"]),set(extra))

    def test_topic_has_no_power_to_select_an_experiment(self):
        self.lesson["formulas"]=[dict(section=2, purpose="Доля", latex="p=n/N", symbols="Часть и целое",
                                      calculation="1/2=0.5", meaning="Половина")]
        for topic in ["Attention","Распознавание сущностей","Выбор стратегии","LoRA"]:
            cfg=dict(self.cfg,topic=topic)
            self.assertEqual(activities.schema(cfg,core.LEVELS["basic"]),
                             activities.schema(self.cfg,core.LEVELS["basic"]))
            html=page(cfg,self.lesson)
            self.assertIn('class="wide explore investigation"',html)
            self.assertNotIn('id="delta"',html)
            self.assertLess(html.index('id="interactive"'),html.index(self.draft["sections"][2]["title"]))

    def test_numeric_keys_and_observations(self):
        results, errors=activities.inspect(self.lesson)
        self.assertFalse(errors)
        self.assertEqual(results["practice"],[dict(answers=["0.38"],mistake="0.60")])
        self.assertEqual(results["metrics"],[[25],[20],[12.5]])
        self.assertEqual(activities.calculate("log2(8)+sqrt(4)-abs(-3)"),2)
        self.assertEqual(activities.rounded(activities.calculate("-1/8"),2),"-0.13")

    def test_term_and_categorical_experiment(self):
        task=self.lesson["practice"][0]
        task.update(kind="term",answer="Токен| ЛЕКСЕМА ",mistake="Вектор")
        exp=self.lesson["experiment"]
        exp["metrics"]=[]
        exp["cases"][1].update(value="Запрос <script>",outcome="Первый класс")
        results, errors=activities.inspect(self.lesson)
        self.assertFalse(errors)
        self.assertEqual(results["practice"][0]["answers"],["токен","лексема"])
        html=page(self.cfg,self.lesson)
        self.assertIn("Запрос &lt;script&gt;",html)
        self.assertNotIn("Запрос <script>",html)
        self.assertNotIn('class="measure"',html)
        for c in exp["cases"]:
            c["outcome"]="Один исход"
        self.assertTrue(activities.inspect(self.lesson)[1])

    def test_reject_unsafe_expressions_and_misleading_keys(self):
        for expr in ("1/0", "x", "exp(10000)", "3^500", "open(1)", "log(0)", "__import__('os')", "sqrt(-2)"):
            with self.assertRaises(ValueError,msg=expr):
                activities.calculate(expr)
        self.lesson["practice"][0].update(mistake="0.379")
        self.lesson["experiment"]["metrics"][0]["expression"]="x-x"
        with self.assertRaisesRegex(ValueError,"совпадает"):
            page(self.cfg,self.lesson)
        self.lesson["practice"][0]=exercise()
        with self.assertRaisesRegex(ValueError,"не меняется"):
            page(self.cfg,self.lesson)
        self.lesson["experiment"]["cases"][1]["value"]="0.0"
        self.assertIn("experiment.cases.1.value",activities.inspect(self.lesson)[1])

    @patch("studio.providers.structured")
    def test_editor_must_resolve_numeric_failures_and_recheck(self, model):
        self.lesson["experiment"]["metrics"][0]["expression"]="100/x"
        ok=verdict(sections=4)
        ok["evidence"].update(practice=["Проверено"],experiment=["Исходное","Больше","Вдвое"])
        fix=dict(field="experiment.metrics.0.expression",reason="Нет исходных записей",value="100/(4+x)")
        model.side_effect=[ok,dict(ok,decision="fix",edits=[fix]),ok]
        lesson, _, report=review.review(self.cfg,{},self.lesson,None)
        self.assertEqual(lesson["experiment"],trial())
        self.assertIn(fix["field"],report["passes"][0]["local"]["errors"])
        observed=json.loads(model.call_args.args[2].splitlines()[-1])["computed"]
        self.assertEqual(observed["metrics"][2],[12.5])
        self.assertEqual(report["corrected"],1)
