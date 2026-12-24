"""A small data-only vector scene renderer. No lesson or topic routing."""
from functools import lru_cache
from pathlib import Path
import math
from typing import NamedTuple

from PIL import ImageColor, ImageFont
from generate import STRING, record, validate

INK = {"navy": "#1b3050", "blue": "#3158cf", "teal": "#007966", "orange": "#b44b12",
       "purple": "#7846ba", "red": "#bd3149", "gray": "#5c7085"}
RGB = {name: ImageColor.getrgb(value) for name, value in INK.items()}
WIDTH, HEIGHT = 1200, 500
SHAPES = ["text", "box", "solid", "ellipse", "arrow", "line"]


def number(lo, hi):
    return dict(type="integer", minimum=lo, maximum=hi)


def contract(sections):
    node = record(id=STRING, shape=dict(type="string", enum=SHAPES),
                  x=number(0, WIDTH), y=number(0, HEIGHT), w=number(-WIDTH, WIDTH), h=number(-HEIGHT, HEIGHT),
                  ink=dict(type="string", enum=list(INK)), label=STRING)
    beat = record(caption=STRING, hold_ms=number(2000, 5500), move_ms=number(300, 1200),
                  remove=dict(type="array", minItems=0, maxItems=26, items=STRING),
                  put=dict(type="array", minItems=0, maxItems=26, items=node))
    return record(section=number(1, sections), source=STRING, goal=STRING, title=STRING,
                  beats=dict(type="array", minItems=3, maxItems=6, items=beat))


@lru_cache(maxsize=60)
def font(size, bold):
    name = "Arial Bold.ttf" if bold else "Arial.ttf"
    choices = (Path("/System/Library/Fonts/Supplemental") / name,
               Path("/usr/share/fonts/truetype/dejavu") / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
               Path("C:/Windows/Fonts") / ("arialbd.ttf" if bold else "arial.ttf"))
    for file in choices:
        if file.is_file():
            return ImageFont.truetype(str(file), size)
    raise RuntimeError("Для разметки анимации нужен шрифт Arial или DejaVu Sans.")


class Movie(NamedTuple):
    section: int
    title: str
    goal: str
    timeline: list


def layout(value, width, height, maximum, minimum=22):
    """Wrap labels using the actual font metrics. Never cut the string to make it fit."""
    for size in range(maximum, minimum-1, -2):
        face = font(size, True)
        lines = []
        for word in value.split():
            if lines and face.getlength(lines[-1] + " " + word) <= width:
                lines[-1] += " " + word
            else:
                lines.append(word)
        if len(lines) == 2:
            # Balance the two lines to avoid a single orphaned word.
            while " " in lines[0]:
                first, last = lines[0].rsplit(" ", 1)
                other = last + " " + lines[1]
                if face.getlength(other) >= face.getlength(lines[0]):
                    break
                lines = [first, other]
        pitch = round(size*1.17)
        if len(lines)*pitch <= height and all(face.getlength(line) <= width for line in lines):
            return lines, face, pitch
    raise ValueError(f'Надпись "{value}" не помещается в {width} × {height}. Увеличь область или сократи текст.')


def label_layout(item):
    w, h = item["w"], item["h"]
    if item["shape"] == "ellipse":
        w, h = int(w*.8), int(h*.72)
    elif item["shape"] != "text":
        # Keep the outline clear without taking a third of a narrow bar for padding.
        w, h = w-16, h-min(10, max(4, h//8))
    maximum = 64 if len(item["label"]) < 5 else 42
    try:
        return (*layout(item["label"], w, h, maximum), False)
    except ValueError:
        # Keep a narrow vertical bar proportional to the data. Rotate only its label.
        if h <= w or item["shape"] not in ("solid", "box"):
            raise
        return (*layout(item["label"], h, w, maximum), True)


def check_objects(state):
    if not 1 <= len(state) <= 26:
        raise ValueError("Нужно от 1 до 26 видимых объектов.")
    labels = {}
    for key, obj in state.items():
        x, y, w, h = (obj[k] for k in ("x", "y", "w", "h"))
        if not (0 <= x+w <= WIDTH and 0 <= y+h <= HEIGHT):
            raise ValueError(f"{key} выходит за границы сцены.")
        if obj["shape"] in ("line", "arrow"):
            if obj["label"] != "-" or math.hypot(w, h) < 10:
                raise ValueError(f'{key} – линии нужны длина от 10 и label "-".')
            continue
        if w < 4 or h < 4:
            raise ValueError(f"{key} – ширина и высота фигуры должны быть от 4 пикселей.")
        if obj["label"] == "-":
            if obj["shape"] == "text":
                raise ValueError(f"{key} – пустой текст.")
            continue
        if len(obj["label"]) > 80:
            raise ValueError(f"{key} – сократи надпись до 80 символов.")
        lines, face, pitch, vertical = label_layout(obj)
        cx, cy = x+w/2, y+h/2
        rx = max(face.getlength(s) for s in lines)/2
        ry = (len(lines)*pitch - .3*face.size)/2
        if vertical:
            rx, ry = ry, rx
        for other, (ox, oy, ow, oh) in labels.items():
            if abs(ox-cx) < ow+rx and abs(oy-cy) < oh+ry:
                raise ValueError(f"Пересекаются подписи {key} и {other}. Раздвинь объекты.")
        labels[key] = cx, cy, rx, ry


def valid_source(plan, sections):
    section = sections[plan["section"]-1]
    quote = plan["source"]
    return 8 <= len(quote) <= 140 and any(quote in section.get(k, "") for k in ("body", "example"))


def inspect_plan(plan, sections):
    """Resolve the model's incremental edits into independently drawable keyframes."""
    validate(plan, contract(len(sections)), "storyboard")
    if not valid_source(plan, sections):
        raise ValueError("source должен быть точной цитатой из выбранного раздела длиной 8–140 символов.")
    if len(plan["title"]) > 60 or len(plan["goal"]) > 190:
        raise ValueError("Сократи заголовок или вопрос к рисунку.")
    layout(plan["title"], 1040, 60, 40, 26)
    states, state, previous = [], {}, None
    geometries = set()
    for i, beat in enumerate(plan["beats"], 1):
        try:
            if len(beat["caption"]) > 120:
                raise ValueError("Сократи пояснение до 105 знаков.")
            layout(beat["caption"], 1180, 96, 34, 26)
            changes = beat["put"]
            ids = beat["remove"] + [obj["id"] for obj in changes]
            if len(ids) != len(set(ids)) or any(len(key) > 48 for key in ids):
                raise ValueError("Используй каждый короткий id один раз за кадр.")
            for key in beat["remove"]:
                if key not in state:
                    raise ValueError(f"Объекта {key} нет для удаления.")
                del state[key]
            state.update((item["id"], item) for item in changes)
            check_objects(state)
            # Ignore id churn and caption edits when checking for a visible change.
            visual = sorted(tuple(item[k] for k in ("shape", "x", "y", "w", "h", "ink", "label"))
                            for item in state.values())
            if previous == visual:
                raise ValueError("На рисунке ничего не изменилось.")
            geometries.add(tuple(row[:5] for row in visual))
            previous = visual
            states.append(state.copy())
        except ValueError as exc:
            raise ValueError(f"Кадр {i}. {exc}") from exc
    if len(geometries) == 1:
        raise ValueError("Меняются лишь подписи или цвета. Покажи, как меняются сами объекты.")
    if all(all(obj["shape"] == "text" for obj in state.values()) for state in states):
        raise ValueError("Вместо смены фраз покажи механизм на графических объектах.")
    return states


def animate(plan, sections):
    """Supply measured geometry, never executable model output, to the offline player."""
    states = inspect_plan(plan, sections)
    timeline = []
    for beat, state in zip(plan["beats"], states):
        nodes = []
        for obj in state.values():
            node = dict(obj, color=RGB[obj["ink"]])
            if obj["label"] != "-":
                lines, face, pitch, vertical = label_layout(obj)
                node.update(lines=lines, size=face.size, pitch=pitch, vertical=vertical)
            nodes.append(node)
        timeline.append(dict(nodes=nodes, caption=beat["caption"], move=beat["move_ms"], read=beat["hold_ms"]))
    return Movie(plan["section"], plan["title"], plan["goal"], timeline)
