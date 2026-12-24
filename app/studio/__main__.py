"""Small loopback-only service. Run python3 -B -m studio from the repository root."""
import argparse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock
from urllib import request
import webbrowser

from . import providers, motion, review, reports, usage
from .animation import animate
from .core import BASE, DEMO_TOPIC, LEVELS, OPTIONS, settings, demo
from .render import page, archived
from .library import RUN, EXAMPLES, index

FILES = {"/": BASE / "index.html", "/app.css": BASE / "app.css", "/app.js": BASE / "app.js",
         "/roadmap.json": BASE / "roadmap.json", "/explore.js": BASE / "explore.js",
         **{path: BASE.parent / "dist" / meta[0] for path,meta in EXAMPLES.items()}}
for asset in ("choices.js", "typography.js", "typography.css"):
    FILES["/"+asset] = BASE/asset
TYPES = {".json":"application/json; charset=utf-8", ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".png": "image/png", ".gif": "image/gif"}
BUSY = Lock()


def info():
    try:
        models = [m for m in providers.local_models() if not m.endswith((":cloud", "-cloud"))]
    except (RuntimeError, ValueError, KeyError, OSError):
        models = []
    return dict(topic=DEMO_TOPIC, levels=LEVELS, models=models, codex=Path(providers.CODEX).is_file(),
                keys={k:bool(os.getenv(k.upper() + "_API_KEY")) for k in providers.CHAT})


def save(folder, name, obj):
    (folder / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def build(dest, cfg, keys, progress=None, *, focused=True, keep_failures=False):
    run = datetime.now().strftime("%Y%m%d-%H%M%S-") + token_hex(4)
    trace = usage.Run(cfg, progress)
    with trace.track():
        try:
            return assemble(dest, cfg, keys, run, trace, focused)
        except (ValueError, RuntimeError, KeyError, TypeError, IndexError, OSError, subprocess.TimeoutExpired) as exc:
            if keep_failures:
                # The public library only lists complete lessons. Never persist provider bodies or keys.
                reason = (str(exc) if isinstance(exc, (ValueError, RuntimeError)) and
                          not isinstance(exc, json.JSONDecodeError) else "Сбой на этапе сборки.")
                status = "rejected" if trace.review.get("status") == "rejected" else "failed"
                try:
                    failures = dest / ".failed"
                    failures.mkdir(parents=True, mode=0o700, exist_ok=True)
                    with TemporaryDirectory(dir=failures) as tmp:
                        folder = Path(tmp) / run
                        folder.mkdir(mode=0o700)
                        if trace.review:
                            save(folder, "review.json", trace.review)
                        if trace.draft:
                            save(folder, "draft.json", trace.draft)
                        reports.write(folder, trace.summary(status, reason), trace.review)
                        folder.rename(failures / run)
                    exc.report_url = "/reports/" + run
                except OSError:
                    exc.report_error = "Не удалось записать отчёт."
            raise


def assemble(dest, cfg, keys, run, trace, focused):
    progress = trace.advance
    lesson = providers.generate(cfg, keys, progress=progress)
    warnings = trace.warnings
    rendered = cfg.copy()
    movie = picture = storyboard = None
    if cfg["gif"]:
        if progress:
            progress("Собираю анимацию")
        try:
            if cfg["provider"] == "demo":
                storyboard = json.loads((BASE/"demo-motion.json").read_text(encoding="utf-8"))
                movie = animate(storyboard, lesson["sections"])
            else:
                storyboard, movie = motion.direct(cfg, keys, lesson)
        except (ValueError, RuntimeError, KeyError, TypeError, IndexError, OSError, subprocess.TimeoutExpired) as exc:
            rendered["gif"] = False
            reason = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else "Проверь доступ и формат ответа."
            warnings.append("Не удалось создать анимацию. " + reason)
    report = None
    if cfg["provider"] != "demo":
        trace.draft = dict(lesson=lesson, storyboard=storyboard)
        lesson, storyboard, report = review.review(rendered, keys, lesson, storyboard, progress=progress,
                                                   focused=focused, report=trace.review)
        movie = animate(storyboard, lesson["sections"]) if storyboard else None
        if not report["passes"][-1]["local"]["katex"]:
            warnings.append("На компьютере нет Node.js. Синтаксис формул проверила только модель.")
    image_prompt = None
    if cfg["image"]:
        if progress:
            progress("Создаю инфографику")
        image_prompt = providers.image_prompt(cfg, lesson)
        try:
            picture = providers.infographic(cfg, image_prompt, keys)
        except (ValueError, RuntimeError, KeyError, TypeError, IndexError, OSError, subprocess.TimeoutExpired) as exc:
            rendered["image"] = False
            reason = str(exc) if isinstance(exc, RuntimeError) else "Проверь доступ и формат ответа."
            provider = "Codex" if cfg["image_provider"] == "codex" else "GPT Image"
            warnings.append(provider + " не вернул инфографику. " + reason)
    if progress:
        progress("Сохраняю урок в библиотеке")
    visible = lesson if rendered["image"] == cfg["image"] else {k:v for k,v in lesson.items() if k != "infographic"}
    document = page(rendered, visible, movie, picture, report=report)
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    # The library only sees complete runs. Staging and destination share a filesystem.
    with TemporaryDirectory(dir=dest) as tmp:
        folder = Path(tmp) / run
        folder.mkdir(mode=0o700)
        save(folder, "settings.json", cfg)
        save(folder, "lesson.json", lesson)
        if report:
            save(folder, "review.json", report)
        if storyboard:
            save(folder, "storyboard.json", storyboard)
        if image_prompt:
            (folder/"image-prompt.txt").write_text(image_prompt, encoding="utf-8")
        if picture:
            (folder/"image.png").write_bytes(picture)
        (folder/"index.html").write_text(document, encoding="utf-8")
        reports.write(folder, trace.summary("saved"), trace.review)
        folder.rename(dest / run)
    return dict(url="/lessons/" + run + "/", warnings=warnings, report="/reports/" + run,
                gif=bool(movie), storyboard=bool(storyboard), image=bool(picture),
                review=dict(passes=len(report["passes"]), corrected=report["corrected"]) if report else None)


def guide(url):
    if url == "/attention":
        sample = json.loads((BASE/"attention-guide.json").read_text(encoding="utf-8"))
        movie = animate(sample["storyboard"], sample["lesson"]["sections"])
        return page(sample["cfg"], sample["lesson"], movie)
    cfg = settings(dict.fromkeys(OPTIONS, True)
                   | dict(provider="demo", level="standard", topic=DEMO_TOPIC, image=False))
    lesson = demo(cfg)
    plan = json.loads((BASE/"demo-motion.json").read_text(encoding="utf-8"))
    return page(cfg, lesson, animate(plan, lesson["sections"]))


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def json(self, data, status=200):
        self.send(json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def stream(self):
        """One JSON line per stage, then the usual result or an error. No shared job state."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def emit(data, status=200):
            # The HTTP status is already committed. Keep errors in the last record.
            if status != 200:
                data = dict(data, status=status)
            try:
                self.wfile.write((json.dumps(data, ensure_ascii=False) + "\n").encode())
            except ConnectionError:
                # Leaving the page must not cancel work already requested.
                self.log_message("Клиент отключился при сборке урока")
        return emit

    def allowed(self):
        return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == "/health":
            return self.json("nlp-studio")
        if self.path == "/config":
            return self.json(info())
        if self.path == "/reports":
            return self.send(reports.history(self.server.dest).encode(), TYPES[".html"])
        match = re.fullmatch(r"/reports/(" + RUN + r")", self.path)
        if match:
            for parent in (self.server.dest, self.server.dest / ".failed"):
                directory = parent / match[1]
                report = directory / "report.html"
                if not parent.is_symlink() and not directory.is_symlink() and not report.is_symlink() and report.is_file():
                    return self.send(report.read_bytes(), TYPES[".html"])
            return self.send_error(404)
        if self.path == "/library":
            return self.json(index(self.server.dest))
        if self.path in ("/attention", "/example"):
            return self.send(guide(self.path).encode(), TYPES[".html"])
        file = FILES.get(self.path)
        match = re.fullmatch(r"/lessons/(" + RUN + r")/(index\.html|image\.png)", self.path)
        if match:
            file = self.server.dest / match[1] / match[2]
        if file and file.is_file():
            if file.suffix == ".html" and (match or self.path == "/sampling"):
                return self.send(archived(file).encode(), TYPES[".html"])
            return self.send(file.read_bytes(), TYPES[file.suffix])
        if self.path == "/favicon.ico":
            return self.send(b"", "image/x-icon", 204)
        self.send_error(404)

    def do_POST(self):
        if not self.allowed() or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.send_error(403)
        if self.path not in ("/generate","/topics","/models") or self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        generating = self.path != "/models"
        if generating and not BUSY.acquire(blocking=False):
            return self.json(dict(error="Сейчас создаётся другой урок. Попробуй чуть позже."), 409)
        respond = self.json
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 32768:
                return self.json(dict(error="Проверь размер запроса."), 413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not isinstance(data.get("keys", {}), dict):
                raise ValueError("Проверь формат настроек.")
            keys = data.get("keys", {})
            if self.path == "/models":
                return self.json(dict(models=providers.catalog(data.get("provider"), keys)))
            cfg = settings(data.get("settings"))
            if self.path == "/topics":
                if cfg["provider"] == "demo":
                    raise ValueError("Для подбора тем выбери текстовую модель.")
                result = dict(topics=providers.suggest(cfg, keys))
            else:
                progress = None
                if self.headers.get("Accept") == "application/x-ndjson":
                    respond = self.stream()
                    progress = lambda stage: respond(dict(stage=stage))
                result = build(self.server.dest, cfg, keys, progress=progress, keep_failures=True)
        except (subprocess.TimeoutExpired, KeyError, TypeError, IndexError, ValueError, RuntimeError, OSError) as exc:
            status = 422
            if isinstance(exc, subprocess.TimeoutExpired):
                status, error = 504, "Codex не закончил урок за 7 минут. Попробуй меньший объём."
            elif isinstance(exc, OSError):
                status, error = 500, "Не удалось запустить модель или записать файлы. Проверь подключение и папку уроков."
            elif isinstance(exc, (KeyError, TypeError, IndexError, json.JSONDecodeError, UnicodeError)):
                error = "Не удалось прочитать данные. Проверь поддержку структурированных ответов."
            else:
                error = str(exc)
            if hasattr(exc, "report_error"):
                error += " " + exc.report_error
            return respond(dict(error=error, report=getattr(exc, "report_url", None)), status)
        finally:
            if generating:
                BUSY.release()
        respond(result)


def main():
    parser = argparse.ArgumentParser(description="Конструктор уроков")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--output", type=Path, default=BASE.parent / "lessons")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError:
        if args.open:
            try:
                with request.build_opener(request.ProxyHandler({})).open(url + "health", timeout=1) as r:
                    if json.load(r) == "nlp-studio":
                        webbrowser.open(url)
                        return
            except (OSError, ValueError):
                pass
        raise SystemExit(f"Порт {args.port} занят. Укажи другой через --port.")
    url = f"http://127.0.0.1:{server.server_port}/"
    server.dest = args.output.resolve()
    print(f"Конструктор уроков – {url}\nУроки сохраняются в {server.dest}\nОстановить – Ctrl+C", flush=True)
    if args.open:
        webbrowser.open(url)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Конструктор остановлен.")


if __name__ == "__main__":
    main()
