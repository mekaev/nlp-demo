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

for (const meter of document.querySelectorAll(".meter")) {
  for (let n = 0; n < 9; n++) {
    const cell = document.createElement("i");
    if (n < Number(meter.dataset.score)) cell.className = "hit";
    meter.append(cell);
  }
}

const draw = byId("draw");
function updateExample() {
  const u = Number(draw.value);
  const first = u < .40 / .65;
  byId("word").textContent = first ? "диване" : "ковре";
  byId("word").style.color = first ? "var(--blue)" : "var(--teal)";
  byId("value").textContent = u.toFixed(2).replace(".", ",");
  document.querySelector(".scale i").style.left = (100 * u) + "%";
  draw.setAttribute("aria-valuetext", byId("value").textContent + ", " + byId("word").textContent);
}
draw.oninput = updateExample;
byId("reset").onclick = () => { draw.value = draw.defaultValue; updateExample(); };
window.addEventListener("hashchange", render);
window.addEventListener("pageshow", () => { render(); updateExample(); });
render();
updateExample();
