"""Offline checks for the configurator. All network and paid-provider calls are stubbed."""
import base64
from io import BytesIO
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from studio import core, providers
from studio.__main__ import build
from studio.animation import Movie, animate, inspect_plan
from studio.render import archived, page


def config(**kwargs):
    values = dict.fromkeys(core.OPTIONS, False)
    values.update(provider="demo", level="standard", topic=core.DEMO_TOPIC,
                  image_provider="openai")
    values.update(kwargs)
    return core.settings(values)


def response_data(lesson):
    reply = dict(lesson, sections=[dict(s, body=s["body"].split("\n\n")) for s in lesson["sections"]])
    if "scene" in reply:
        reply["scene"] = dict(reply["scene"], flow="sequence", section=1)
    return reply


def with_infographic(cfg):
    lesson = core.demo(dict(cfg, image=False))
    lesson["infographic"] = dict(section=2, question="Как агент узнаёт адрес?",
                                 visual="Сопоставить поля запроса и ответа каталога.",
                                 takeaway="Номер зала и полка приходят из каталога.")
    return lesson


def verdict(*, sections=7, diagram=False, movie=False, infographic=False, edits=None, decision="pass"):
    evidence = dict(numbers="Данные сопоставлены", formulas="Обозначения согласованы",
                    sections=["Согласовано"]*sections)
    if infographic:
        evidence["infographic"] = "Сопоставлены данные до и после поиска"
    if diagram:
        evidence["diagram"] = ["Связи верны"]*4
    if movie:
        evidence["title"] = "Заголовок верен"
        evidence["animation"] = ["Движение согласовано"]*3
    return dict(decision=decision, evidence=evidence, edits=edits or [])


class LessonTest(unittest.TestCase):
    def test_long_form_has_distinct_titles_and_paragraph_counts(self):
        for level, count in (("basic",2),("standard",3),("deep",4)):
            cfg=config(level=level)
            reply=response_data(core.demo(cfg))
            self.assertTrue(all(len(s["body"])==count for s in reply["sections"]))
            self.assertEqual(core.manuscript(reply,cfg),core.demo(cfg))
            reply["sections"][0]["title"]=reply["sections"][1]["title"]
            with self.assertRaisesRegex(ValueError, "повторяются"):
                core.manuscript(reply,cfg)
            reply["sections"][0]["body"].pop()
            with self.assertRaisesRegex(ValueError,"wrong item count"):
                core.manuscript(reply,cfg)

    def test_every_combination(self):
        for level, (parts, tasks, questions) in zip(("basic","standard","deep"), ((4,1,1),(7,2,3),(10,3,5))):
            placeholder = Movie(2,"Сцена","Вопрос",[dict(caption="Текст")])
            options = [key for key in core.OPTIONS if key != "image"]
            for mask in product([True,False], repeat=len(options)):
                cfg = config(level=level, **dict(zip(options,mask)))
                lesson = core.demo(cfg)
                html = page(cfg, lesson, movie=placeholder if cfg["gif"] else None)
                self.assertEqual(len(lesson["sections"]), parts)
                self.assertEqual(html.count('<div class="task">'), tasks if cfg["practice"] else 0)
                self.assertEqual(html.count('<form data-correct='), questions if cfg["quiz"] else 0)
                self.assertEqual(html.count("<aside>"), parts if cfg["examples"] else 0)
                for key in ("diagram","gif","interactive","image","practice","quiz","summary"):
                    self.assertEqual(f'id="{key}"' in html, cfg[key], (key, cfg))
                self.assertEqual("scene" in lesson, cfg["diagram"])
                self.assertEqual("experiment" in lesson, cfg["interactive"])

    def test_minimal_contract_and_untrusted_text(self):
        cfg = config()
        self.assertEqual(set(core.schema(cfg)["properties"]), {"lead","sections","terms","formulas"})
        self.assertNotIn("scene", core.prompt(cfg))
        lesson = core.demo(cfg)
        lesson["lead"] = '</p><img src=x onerror="alert(1)">'
        self.assertNotIn("<img", page(cfg, lesson))
        with self.assertRaises(ValueError):
            core.verify(dict(lesson,extra="not requested"), cfg)

    def test_invalid_inputs(self):
        for kwargs in ({"level":"super"}, {"gif":1}, {"provider":"other"}, {"topic":"Моя тема"},
                       {"image":True}, {"provider":"codex","image":True,"image_kind":"illustration"},
                       {"provider":"codex","model":"--help"}, {"provider":"codex","image":True,"image_provider":"other"}):
            with self.assertRaises(ValueError):
                config(**kwargs)
        cfg = config(quiz=True)
        lesson = core.demo(cfg)
        lesson["quiz"][0]["alternatives"][0] = lesson["quiz"][0]["correct"].upper()
        with self.assertRaises(ValueError):
            core.verify(lesson,cfg)

    def test_no_missing_definitions_or_quantitative_formula(self):
        cfg=config(provider="codex",topic="TF-IDF")
        self.assertEqual(core.schema(cfg)["properties"]["formulas"]["minItems"],1)
        with self.assertRaises(ValueError):
            core.verify(dict(lead="x",sections=[dict(title="x",body="y")]*7,
                             terms=[dict(name="DF",definition="Number")],formulas=[]),cfg)
        basic=config(provider="codex",topic="Self-attention", level="basic")
        html=page(basic,dict(lead="x",sections=[dict(title="x",body="y")]*4))
        for marker in ["Query","Key","Value",r"\sqrt{d_k}",r"\operatorname{softmax}","Классическая формула","KaTeX"]:
            self.assertIn(marker,html)
        self.assertNotIn("fonts/KaTeX_",html)
        self.assertNotIn('id="interactive"',html)


    def test_formula_and_diagram_follow_selected_sections(self):
        cfg=config(provider="codex",topic="LoRA",diagram=True)
        data = response_data(core.demo(config(diagram=True)))
        data["formulas"] = [dict(section=4,purpose="Число весов",latex="P=2rd",symbols="Размеры",
                                  calculation="2\\cdot1\\cdot2=4",meaning="Четыре веса")]
        data["scene"].update(section=3,flow="parallel")
        html=page(cfg,core.manuscript(data,cfg))
        self.assertIn('data-flow="parallel"',html)
        self.assertLess(html.index(data["sections"][2]["title"]),html.index('id="diagram"'))
        self.assertLess(html.index('id="diagram"'),html.index(data["sections"][3]["title"]))
        self.assertLess(html.index(data["sections"][3]["title"]),html.index('id="formula"'))
        self.assertLess(html.index('id="formula"'),html.index(data["sections"][4]["title"]))
        data["scene"]["steps"].pop()
        with self.assertRaisesRegex(ValueError,"двух веток"):
            core.manuscript(data,cfg)
        data["formulas"][0]["section"]=8
        with self.assertRaisesRegex(ValueError,"section"):
            core.manuscript(data,cfg)


def storyboard(lesson):
    marker = dict(id="m", shape="ellipse", x=40, y=140, w=110, h=100, ink="teal", label="А")
    beats = [dict(caption=f"Положение {i}", hold_ms=2400, move_ms=420, remove=[],
                  put=[dict(marker, x=x)]) for i, x in enumerate((40, 440, 840), 1)]
    beats[0]["put"].append(dict(id="axis", shape="arrow", x=1020, y=300, w=-950, h=0, ink="navy", label="-"))
    beats[-1]["remove"] = ["axis"]
    return dict(section=1, source=lesson["sections"][0]["body"][:32], goal="Куда движется А?",
                title="Перемещение", beats=beats)


class DirectorTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config(provider="codex", model="listed", effort="medium", topic="Новая тема", gif=True,
                          examples=True)
        self.lesson = core.demo(self.cfg)
        self.plan = storyboard(self.lesson)
        self.sections = self.lesson["sections"]

    def test_timeline_preserves_unchanged_objects_and_measures_labels(self):
        movie=animate(self.plan,self.sections)
        frames=[{n["id"]:n for n in beat["nodes"]} for beat in movie.timeline]
        self.assertIn("axis", frames[1])
        self.assertNotIn("axis", frames[2])
        self.assertEqual([frame["m"]["x"] for frame in frames],[40,440,840])
        self.assertEqual(frames[0]["m"]["lines"],["А"])
        self.assertTrue(frames[0]["m"]["size"]>20)

    def test_short_bar_keeps_a_legible_label(self):
        for beat in self.plan["beats"]:
            beat["put"][0].update(shape="solid",w=350,h=30,label="A  8 × 4096")
        node=animate(self.plan,self.sections).timeline[0]["nodes"][0]
        self.assertGreaterEqual(node["size"],22)
        self.assertFalse(node["vertical"])

    def test_narrow_bar_rotates_long_label_and_preserves_bounds(self):
        for beat in self.plan["beats"]:
            beat["put"][0].update(shape="solid",w=56,h=340,label="4096 × 8")
        node=animate(self.plan,self.sections).timeline[0]["nodes"][0]
        self.assertTrue(node["vertical"])
        self.assertEqual((node["w"],node["h"],node["lines"]),(56,340,["4096 × 8"]))
        self.plan["beats"][0]["put"].append(dict(id="other", shape="text", x=38, y=340, w=60,
                                                 h=40, ink="teal", label="8"))
        with self.assertRaisesRegex(ValueError,"Пересекаются"):
            inspect_plan(self.plan,self.sections)

    def test_no_download_controls_and_no_model_script_in_animation(self):
        self.plan["beats"][0]["caption"]='</canvas><script>unexpected()</script>'
        html=page(self.cfg,self.lesson,animate(self.plan,self.sections))
        for value in ("<script>unexpected()", "download=", "Скачать", "data-still=", ">GIF<"):
            self.assertNotIn(value,html)
        self.assertIn('id="seek"',html)

    def test_graphics_must_refer_to_content_fit_and_change(self):
        from copy import deepcopy
        def rejects(edit):
            plan=deepcopy(self.plan)
            edit(plan)
            with self.assertRaises(ValueError):
                inspect_plan(plan, self.sections)
        rejects(lambda p:p.update(source="цитата не из урока"))
        rejects(lambda p:p.update(section=8))
        rejects(lambda p:p["beats"][1].update(remove=["absent"]))
        rejects(lambda p:p["beats"][1].update(put=[]))
        rejects(lambda p:p["beats"][0]["put"].append(p["beats"][0]["put"][0]))
        rejects(lambda p:p["beats"][0]["put"].append(dict(p["beats"][0]["put"][0],id="second")))
        for fields in (dict(x=1150), dict(w=-5), dict(label="a"*62), dict(shape="script"), dict(ink="other")):
            rejects(lambda p:p["beats"][0]["put"][0].update(fields))
        for i, beat in enumerate(self.plan["beats"]):
            beat.update(put=[dict(beat["put"][0], x=50, label=str(i))], remove=[])
        with self.assertRaisesRegex(ValueError,"подписи"):
            inspect_plan(self.plan, self.sections)

    @patch("studio.providers.structured")
    def test_gif_uses_actual_lesson_and_repairs_one_rejected_plan(self, llm):
        from studio.library import index
        self.plan["goal"]="<script>bad()</script>"
        llm.side_effect=[response_data(self.lesson), dict(self.plan,source="неверный фрагмент"), self.plan, verdict(movie=True)]
        with TemporaryDirectory() as work:
            result = build(Path(work), self.cfg, {"openai":"secret-key"})
            self.assertTrue(result["storyboard"] and result["gif"])
            self.assertEqual(result["warnings"],[])
            root=Path(work)/Path(result["url"]).name
            self.assertEqual(json.loads((root/"storyboard.json").read_text()), self.plan)
            self.assertTrue(index(Path(work))["saved"][0]["storyboard"])
            html=(root/"index.html").read_text()
            self.assertNotIn(self.plan["goal"],html)
            self.assertLess(html.index('id="gif"'),html.index(self.sections[1]["title"]))
            self.assertEqual(html.count("data-scene="),1)
        author, director, repair, editor = llm.call_args_list
        self.assertIn("animation.beats.0.caption",editor.args[2])
        self.assertNotIn("scene",author.args[3]["properties"])
        self.assertEqual(director.args[:2],author.args[:2])
        self.assertIn(json.dumps(self.sections[0]["body"],ensure_ascii=False),director.args[2])
        self.assertIn(json.dumps(self.sections[2]["example"],ensure_ascii=False),director.args[2])
        self.assertNotIn("secret-key",director.args[2])
        self.assertIn("точной цитатой",repair.args[2])

    @patch("studio.providers.structured")
    def test_invalid_json_retries_once_but_provider_fault_does_not(self, llm):
        from studio.motion import direct
        llm.side_effect=[json.JSONDecodeError("invalid", "", 0)]*2
        with self.assertRaisesRegex(ValueError, "Повторный"):
            direct(self.cfg, {}, self.lesson)
        self.assertEqual(llm.call_count, 2)
        llm.reset_mock()
        llm.side_effect=RuntimeError("HTTP 429")
        with self.assertRaisesRegex(RuntimeError, "429"):
            direct(self.cfg, {}, self.lesson)
        llm.assert_called_once()

    @patch("studio.providers.structured")
    def test_failed_plan_preserves_lesson_without_canned_movie(self, llm):
        cfg=dict(self.cfg, topic="Как работает BPE", diagram=True)
        lesson = core.demo(cfg)
        llm.side_effect=[response_data(lesson), {}, {}, verdict(diagram=True)]
        with TemporaryDirectory() as work:
            result=build(Path(work),cfg,{})
            self.assertEqual(llm.call_count,4)
            self.assertTrue(result["warnings"])
            self.assertFalse(result["gif"] or result["storyboard"])
            root=Path(work)/Path(result["url"]).name
            self.assertFalse((root/"steps.gif").exists())
            html=(root/"index.html").read_text()
            self.assertIn('id="diagram"', html)
            self.assertNotIn('id="gif"',html)

    @patch("studio.providers.structured")
    def test_no_gif_skips_director_and_gif_has_no_topic_routing(self, llm):
        with TemporaryDirectory() as work:
            llm.side_effect=[response_data(self.lesson),verdict()]
            build(Path(work), dict(self.cfg,gif=False), {})
            self.assertEqual(llm.call_count,2)
            llm.side_effect=None
            llm.return_value=verdict()
            for title in ("TF-IDF", "BPE", "Механизм внимания", "Косинусное сходство", "Тема без шаблона"):
                cfg=dict(self.cfg,topic=title)
                self.assertEqual(core.prompt(cfg),core.prompt(dict(cfg,gif=False)))
                self.assertEqual(core.schema(cfg),core.schema(dict(cfg,gif=False)))
                self.assertNotIn("scene",core.schema(cfg)["properties"])
                example=core.demo(dict(cfg,topic="Новая тема"))
                sample = {k:example[k] for k in core.schema(cfg)["properties"]}
                if "formulas" in sample:
                    sample["formulas"] = [dict(purpose="Сумма",latex="a+b",symbols="Два числа",
                                               calculation="1+1=2",meaning="Всего два")]
                with patch("studio.providers.generate",return_value=sample), \
                     patch("studio.motion.direct",side_effect=RuntimeError("HTTP 429")) as director:
                    result=build(Path(work),cfg,{})
                    director.assert_called_once()
                    self.assertIn("429",result["warnings"][0])


    @patch("studio.providers.structured")
    def test_local_director_selects_verbatim_excerpt(self, llm):
        from studio.motion import direct, excerpts
        source = excerpts(self.sections)["2.1"]
        plan = dict(self.plan, source="2.1")
        del plan["section"]
        llm.return_value=plan
        saved, movie = direct(dict(self.cfg,provider="ollama"), {}, self.lesson)
        self.assertEqual(movie.section,2)
        self.assertEqual(saved["source"],source)
        self.assertIn(source,self.sections[1]["body"])
        self.assertIn("2.1",llm.call_args.args[3]["properties"]["source"]["enum"])


class ProviderTest(unittest.TestCase):
    @patch("studio.providers.call")
    def test_reasoning_is_routed(self,call):
        for provider,value in [("openai","medium"),("openrouter","high"),("ollama","false"),("ollama","high")]:
            cfg=config(provider=provider,model="model",effort=value,level="basic")
            text=json.dumps(response_data(core.demo(cfg)))
            if provider=="ollama":
                call.side_effect=[{"models":[{"name":"model"}]},{"message":{"content":text}}]
            else:
                call.side_effect=[{"choices":[{"message":{"content":text}}]}]
            providers.generate(cfg, {provider:"secret"})
            sent=call.call_args.args[1]
            if provider=="openrouter":
                self.assertEqual(sent["reasoning"],dict(effort=value))
            elif provider=="openai":
                self.assertEqual(sent["reasoning_effort"],value)
            else:
                self.assertEqual(sent["think"],False if value=="false" else value)
        with self.assertRaises(ValueError):
            config(provider="codex",effort="unlimited")

    @patch("studio.providers.subprocess.run")
    @patch("studio.providers.CODEX",__file__)
    def test_codex_effort_for_topic_proposals(self,run):
        cfg=config(provider="codex",model="model",effort="high")
        run.return_value.returncode=0
        run.return_value.stdout=json.dumps(dict(topics=[dict(topic=f"Тема {n}",notes="Цель") for n in range(5)]))
        result=providers.suggest(cfg,{})
        self.assertEqual(len(result),5)
        argv=run.call_args.args[0]
        self.assertEqual(argv[argv.index("-c")+1],'model_reasoning_effort="high"')
        self.assertEqual(argv[argv.index("--model")+1],"model")

    @patch("studio.providers.call")
    def test_refresh_reads_ollama_capabilities(self,call):
        call.side_effect=[{"models":[{"name":"local"},{"name":"hosted:cloud"}]},
                          {"thinking":{"values":[False,"low","medium"]}}]
        self.assertEqual(providers.catalog("ollama",{}),[dict(id="local",efforts=["false","low","medium"],default="false")])

    @patch("studio.providers.call")
    def test_local_auto_uses_advertised_budget_only(self, call):
        cfg=config(provider="ollama", model="listed", level="basic")
        for options, default in [([False,"high"],False),(["low","high"],"low"),([],None)]:
            answer=json.dumps(response_data(core.demo(cfg)))
            call.side_effect=[{"models":[{"name":"listed"}]}, {"thinking":{"values":options}},
                              {"done_reason":"stop","message":{"content":answer}}]
            providers.generate(cfg,{})
            self.assertEqual(call.call_args.args[1].get("think"),default)

    @patch("studio.providers.call")
    def test_truncated_ollama_object_is_discarded_before_assembly(self, call):
        cfg=config(provider="ollama", model="listed", level="basic")
        lesson=core.demo(cfg)
        whole=response_data(lesson)
        parts=whole.pop("sections")
        replies=iter([None,dict(lead=whole.pop("lead"),example="Данные",titles=[s["title"] for s in parts]),
                      dict(sections=parts[:2]),dict(sections=parts[2:]),whole])
        def local(url,body=None,**kwargs):
            if url.endswith("/api/tags"):
                return {"models":[{"name":"listed"}]}
            if url.endswith("/api/show"):
                return {"thinking":{"default":"high","values":[False,"low","high"]}}
            self.assertEqual(url,providers.OLLAMA+"/api/chat")
            self.assertIs(body["think"],False)
            reply=next(replies)
            if reply is None:
                return {"done_reason":"length","message":{"content":'{"lead":"обрыв'}}
            return {"done_reason":"stop","message":{"content":json.dumps(reply)}}
        call.side_effect=local
        self.assertEqual(providers.generate(cfg,{}),lesson)

    @patch("studio.providers.structured")
    def test_local_split_recovers_length_and_preserves_depth(self, llm):
        for level in ("basic","standard","deep"):
            cfg=config(provider="ollama",model="listed",level=level,effort="low",examples=True,
                       practice=True,quiz=True,summary=True,interactive=True,diagram=True)
            chapter=dict(cfg,practice=False,interactive=False)
            data=response_data(core.demo(chapter))
            sections=data["sections"]
            plan=dict(lead=data["lead"],example="Сквозной пример",titles=[s["title"] for s in sections])
            extra={k:v for k,v in data.items() if k not in ("lead","sections")}
            limit=providers.OutputLimit("length")
            size=2 if level=="basic" else 3
            llm.reset_mock()
            llm.side_effect=([limit] if level=="basic" else [])+[plan]+[
                dict(sections=sections[i:i+size]) for i in range(0,len(sections),size)]+[extra]
            stages=[]
            self.assertEqual(providers.write_chapter(chapter,{},stages.append),core.manuscript(data,chapter))
            self.assertEqual(len([s for s in stages if s.startswith("Пишу раздел")]),len(sections[::size]))
            self.assertIn(f"из {len(sections)}",stages[-2])
            self.assertTrue(all(c.args[0]["effort"]=="low" for c in llm.call_args_list))
            self.assertIn(plan["example"],llm.call_args.args[2])
        llm.reset_mock()
        llm.side_effect=[plan,limit,limit]
        with self.assertRaises(providers.OutputLimit):
            providers.generate(cfg,{},progress=stages.append)
        self.assertEqual(llm.call_count,3)
        self.assertEqual(stages[-2:],["Пишу разделы 1–3 из 10","Пишу раздел 1 из 10"])

    def test_existing_lesson_index(self):
        from studio.library import index
        with TemporaryDirectory() as work:
            folder=Path(work)/"20261217-100001-000001fa"
            folder.mkdir()
            (folder/"settings.json").write_text(json.dumps(dict(provider="codex",level="basic",model="old",topic="Testing",notes="private")))
            self.assertEqual(index(Path(work))["saved"],[])
            (folder/"index.html").write_text("OK")
            row=index(Path(work))["saved"][0]
            self.assertEqual(row["effort"],"")
            self.assertNotIn("notes",row)
            self.assertEqual(row["url"],"/lessons/20261217-100001-000001fa/index.html")

    @patch.dict("os.environ",{"OPENAI_API_KEY":""})
    @patch("studio.providers.call")
    def test_image_key_checked_before_generation(self, call):
        with self.assertRaisesRegex(ValueError, "API-ключ"):
            providers.generate(config(provider="openrouter", model="model", image=True), {"openrouter":"secret"})
        call.assert_not_called()

    @patch("studio.providers.call")
    def test_provider_keys_and_saved_files(self, call):
        with TemporaryDirectory() as tmp:
            for provider in ("openai","openrouter"):
                cfg = config(provider=provider, model="m", image=True, unknown="ignored")
                lesson = with_infographic(cfg)
                buf = BytesIO()
                Image.new("RGB", (1, 1)).save(buf, "PNG")
                image = buf.getvalue()
                call.reset_mock()
                call.side_effect = [{"choices":[{"message":{"content":json.dumps(response_data(lesson))}}]},
                                    {"choices":[{"message":{"content":json.dumps(verdict(infographic=True))}}]},
                                    {"data":[{"b64_json":base64.b64encode(image).decode()}]}]
                keys = dict(openai="oa-secret",openrouter="or-secret")
                response = build(Path(tmp),cfg,keys)
                self.assertEqual(response["warnings"],[])
                chat, editor, art = call.call_args_list
                self.assertEqual(editor.args[0],chat.args[0])
                self.assertEqual(editor.args[2],keys[provider])
                self.assertEqual(chat.args[0],providers.CHAT[provider])
                self.assertEqual(chat.args[2],keys[provider])
                self.assertEqual(art.args[0],providers.IMAGE_API)
                self.assertEqual(art.args[2],keys["openai"])
                self.assertIn("инфографика",art.args[1]["prompt"])
                folder = Path(tmp)/Path(response["url"]).name
                self.assertEqual((folder/"image.png").read_bytes(),image)
                self.assertEqual((folder/"image-prompt.txt").read_text(),art.args[1]["prompt"])
                html = (folder/"index.html").read_text()
                self.assertLess(html.index(lesson["sections"][1]["title"]),html.index('<figure id="image"'))
                self.assertLess(html.index(lesson["infographic"]["takeaway"]),html.index(lesson["sections"][2]["title"]))
                self.assertIn(lesson["infographic"]["question"],html)
                self.assertNotIn("unknown",json.loads((folder/"settings.json").read_text()))
                for file in folder.iterdir():
                    for token in keys.values():
                        self.assertNotIn(token.encode(),file.read_bytes())

    @patch("studio.providers.structured",return_value=verdict(infographic=True))
    @patch("studio.providers.generate")
    @patch("studio.providers.infographic", side_effect=RuntimeError("HTTP 429"))
    def test_image_failure_preserves_draft(self, art, text, editor):
        cfg = config(provider="codex",image=True,image_provider="codex")
        text.return_value = with_infographic(cfg)
        with TemporaryDirectory() as tmp:
            response = build(Path(tmp),cfg,{})
            self.assertFalse(response["image"])
            self.assertIn("429",response["warnings"][0])
            html = (Path(tmp)/Path(response["url"]).name/"index.html").read_text()
            self.assertIn(text.return_value["lead"],html)
            self.assertNotIn('<figure id="image"',html)

    def test_infographic_uses_only_selected_section_and_its_formulas(self):
        cfg = config(provider="codex", image=True, examples=True)
        lesson = with_infographic(cfg)
        self.assertEqual(core.verify(lesson, cfg), lesson)
        formula = dict(section=2, purpose="Количество адресов", latex="a=b", symbols="a, b",
                       calculation="1=1", meaning="Одна запись")
        lesson["formulas"] = [dict(formula, section=1), formula]
        brief = json.loads(providers.image_prompt(cfg,lesson).split("\n")[-1])
        self.assertEqual(brief,dict(topic=cfg["topic"],plan=lesson["infographic"],
                                    section=lesson["sections"][1],formulas=[formula]))
        for number in (0, 8):
            lesson["infographic"]["section"] = number
            with self.assertRaises(ValueError):
                core.verify(lesson,cfg)

    @patch("studio.providers.CODEX",__file__)
    @patch("studio.providers.infographic",return_value=b"png")
    @patch("studio.providers.structured")
    def test_only_reviewed_infographic_is_drawn(self, model, art):
        cfg = config(provider="codex", image=True, image_provider="codex")
        lesson = with_infographic(cfg)
        edit = dict(field="infographic.visual",reason="Уточнить исходные поля",
                    value="Слева только название. Справа зал 2 и полка Б7.")
        model.side_effect = [response_data(lesson), verdict(infographic=True,decision="fix",edits=[edit]),
                             verdict(infographic=True)]
        with TemporaryDirectory() as tmp:
            response = build(Path(tmp),cfg,{})
            self.assertTrue(response["image"])
            art.assert_called_once()
            self.assertIn(edit["value"],art.call_args.args[1])
            self.assertNotIn(lesson["infographic"]["visual"],art.call_args.args[1])

    def test_archived_cover_hidden_but_wide_infographic_kept(self):
        with TemporaryDirectory() as tmp:
            old = Path(tmp)/"index.html"
            for wide in (False,True):
                css = ' class="wide"' if wide else ''
                original = ('<title>Тема</title><main><div class="intro"></div>'
                            f'<figure id="image"{css}><img></figure></main><footer>Источник.</footer>')
                old.write_text(original)
                self.assertEqual('<figure id="image"' in archived(old), wide)
                self.assertEqual(old.read_text(), original)

    def test_codex_only_reads_single_file_of_completed_thread(self):
        thread="696f6279-7793-49ce-ab72-b626a67d8edc"
        with TemporaryDirectory() as tmp, patch.dict("os.environ",{"CODEX_HOME":tmp}):
            folder=Path(tmp)/"generated_images"/thread
            folder.mkdir(parents=True)
            (folder/"item.png").write_bytes(b"selected")
            done={"type":"item.completed","item":{"tool":"image_generation"}}
            start={"type":"thread.started","thread_id":thread}
            self.assertEqual(providers.codex_picture([start,done]),b"selected")
            with self.assertRaises(RuntimeError):
                providers.codex_picture([start])
            with self.assertRaises(RuntimeError):
                providers.codex_picture([dict(start,thread_id="../"),done])
            (folder/"second.png").write_bytes(b"extra")
            with self.assertRaises(RuntimeError):
                providers.codex_picture([start,done])


if __name__ == "__main__":
    unittest.main()
