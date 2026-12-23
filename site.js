"use strict";

const byId = id => document.getElementById(id);
const pages = Array.from(document.querySelectorAll("main section"));
const last = pages.length - 1;
const menu = byId("menu");
const number = n => String(n).padStart(2, "0");
const hash = n => n === last ? "#library" : "#show/" + pages[n].id;
const links = pages.map((section, index) => {
  const link = document.createElement("a");
  link.href = hash(index);
  const marker = document.createElement("span");
  marker.textContent = index === last ? "+" : number(index + 1);
  link.append(marker, section.dataset.name);
  link.onclick = () => menu.close();
  menu.querySelector("nav").append(link);
  return link;
});

let current = 0;
let returnPage = 0;
function render() {
  const id = location.hash.replace(/^#(show\/)?/, "");
  const index = pages.findIndex(page => page.id === id);
  if (index === last && current !== last) returnPage = current;
  current = Math.max(0, index);
  const page = pages[current];
  document.body.classList.toggle("dark", page.dataset.tone === "ink");
  pages.forEach((section, n) => {
    section.hidden = n !== current;
    if (n === current) links[n].setAttribute("aria-current", "step");
    else links[n].removeAttribute("aria-current");
  });
  document.title = page.querySelector("h1,h2").textContent + " – NLP в движении";
  byId("counter").textContent = current === last ? "Приложение" : number(current + 1) + " / " + number(last);
  byId("caption").textContent = page.dataset.name;
  byId("prev").disabled = current === 0;
  byId("next").textContent = current === last ? "К началу" : current === last - 1 ? "К урокам" : "Дальше";
  window.scrollTo(0, 0);
}
function go(n) {
  if (n < 0 || n > last) return;
  location.hash = hash(n);
}
byId("prev").onclick = () => go(current === last ? returnPage : current - 1);
byId("next").onclick = () => go(current === last ? 0 : current + 1);
byId("contents").onclick = () => menu.showModal();
menu.addEventListener("click", event => {
  if (event.target === menu) {
    const rect = menu.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) menu.close();
  }
});
const full = byId("full");
full.hidden = !document.fullscreenEnabled;
full.onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch (error) {
    full.title = "Полноэкранный режим недоступен. Используйте режим презентации браузера.";
    console.warn(error);
  }
};
document.addEventListener("fullscreenchange", () => {
  full.ariaLabel = document.fullscreenElement ? "Свернуть" : "Во весь экран";
  full.title = full.ariaLabel + " (F)";
});
document.addEventListener("keydown", event => {
  if (menu.open || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.target.matches("input") && !["PageUp", "PageDown", "Escape"].includes(event.key)) return;
  switch (event.key) {
    case "ArrowRight": case "PageDown": go(current + 1); break;
    case "ArrowLeft": case "PageUp": byId("prev").click(); break;
    case "Home": go(0); break;
    case "End": go(last - 1); break;
    case "Escape": if (current === last) go(returnPage); else event.target.blur(); break;
    default: if (event.code === "KeyF" && !full.hidden) full.click(); else return;
  }
  event.preventDefault();
});

const examples = {
  lab: {
    title: "Изменить параметр",
    body: "В уроке о внимании студент меняет оценки и видит, как перераспределяются веса. Можно проверить прогноз и вернуться к формуле.",
    path: "attention.html#interactive", link: "Открыть эксперимент", image: "student",
    alt: "Управление весами и результат в уроке о внимании"
  },
  diagram: {
    title: "Проследить ход вычислений",
    body: "В уроке про LoRA видно, какие данные получает каждый слой и как складываются результаты двух ветвей. Рядом есть анимация с пояснениями.",
    path: "lora.html#diagram", link: "Открыть схему", image: "lora",
    alt: "Схема из урока LoRA с двумя ветвями вычисления"
  },
  task: {
    title: "Решить задачу самостоятельно",
    body: "В уроке о сглаживании студент получает новые исходные данные. Он вводит ответ, проверяет его и при необходимости открывает подсказку или решение.",
    path: "add-k.html#practice", link: "Открыть задание", image: "solved",
    alt: "Проверка численного ответа в уроке о сглаживании"
  }
};
const switches = document.querySelectorAll("[data-example]");
function chooseExample(button) {
  const item = examples[button.dataset.example];
  for (const control of switches) control.setAttribute("aria-pressed", control === button);
  byId("example-title").textContent = item.title;
  byId("example-body").textContent = item.body;
  byId("example-link").textContent = item.link;
  byId("example-link").href = "lessons/" + item.path;
  document.querySelector(".example-view").href = byId("example-link").href;
  byId("example-image").src = "assets/" + item.image + ".jpg";
  byId("example-image").alt = item.alt;
}
for (const control of switches) control.onclick = () => chooseExample(control);
window.addEventListener("hashchange", render);
window.addEventListener("pageshow", render);
render();
