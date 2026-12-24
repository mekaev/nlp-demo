"""Read-only local index, including lessons created by earlier Studio versions."""
from datetime import datetime
import json
import re
from .core import BASE, LEVELS, DEMO_TOPIC

RUN = r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}"
EXAMPLES = {
    "/add-k": ("add-k.html","Как сглаживание add-k меняет вероятности биграмм","Предсказание результата, эксперимент и задачи с проверкой"),
    "/lora": ("lora.html","LoRA и низкоранговые обновления","Две обучаемые матрицы и замороженный слой"),
    "/attention": ("attention.html","Как работает внимание в трансформере","10 разделов · от Q, K и V до KV-кэша"),
    "/word-weight": ("word-weight.html","TF-IDF · от частоты к весу слова","Сравнение документов · разбор трёх формул"),
    "/cosine": ("cosine.html","Косинусное сходство документов","Поворот вектора · численный пример"),
    "/example": ("library.html",DEMO_TOPIC,"Библиотека и вызов функций"),
    "/tfidf": ("tfidf.html","Как TF-IDF выделяет важные слова","Частоты в коллекции из четырёх заметок"),
    "/sampling": ("index.html","Где уснёт кот? Температура и top-p","Распределение вероятностей и выбор токена")
}


def index(dest):
    saved = []
    for folder in sorted(dest.iterdir(), reverse=True) if dest.is_dir() else []:
        if not re.fullmatch(RUN, folder.name) or folder.is_symlink() or not (folder/"index.html").is_file():
            continue
        try:
            cfg = json.loads((folder/"settings.json").read_text(encoding="utf-8"))
            date = datetime.strptime(folder.name[:15], "%Y%m%d-%H%M%S")
            level = LEVELS[cfg["level"]]["name"]
            item = dict(topic=cfg["topic"], model=cfg["model"] or cfg["provider"], provider=cfg["provider"],
                        effort=cfg.get("effort",""), level=level, date=date.strftime("%d.%m.%Y · %H:%M"),
                        url="/lessons/"+folder.name+"/index.html", gif=(folder/"storyboard.json").is_file() or (folder/"steps.gif").is_file(),
                        storyboard=(folder/"storyboard.json").is_file(), image=(folder/"image.png").is_file())
        except (OSError,ValueError,TypeError,KeyError):
            continue
        saved.append(item)
    examples = []
    for url,(filename,title,description) in EXAMPLES.items():
        path = BASE.parent/"dist"/filename
        if not path.is_file():
            continue
        examples.append(dict(url=url,topic=title,description=description))
    return dict(saved=saved,examples=examples)
