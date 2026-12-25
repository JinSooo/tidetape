// This file runs in the exported HTML, with no local server or storage access.
const one = (selector) => document.querySelector(selector);
const nodes = (selector) => Array.from(document.querySelectorAll(selector));
const tabs = nodes(".scrubber button"),
  pages = nodes(".plate"),
  images = nodes(".illustration img");
const previous = one("#previous"),
  next = one("#next"),
  toggle = one("#toggle");
let current = 0,
  elapsed = 0,
  last = 0,
  timer = 0,
  start = null;
const stop = () => {
  clearInterval(timer);
  timer = 0;
  toggle.classList.remove("playing");
  toggle.setAttribute("aria-label", toggle.dataset.play);
};
function move(target) {
  const i = Math.max(0, Math.min(tabs.length - 1, target));
  elapsed = 0;
  if (i === tabs.length - 1) stop();
  one("main").className = "story scene" + i;
  tabs.forEach((el, n) => {
    pages[n].hidden = i !== n;
    images[n].classList.toggle("visible", n === i);
    if (n === i) el.setAttribute("aria-current", "step");
    else el.removeAttribute("aria-current");
    el.firstElementChild.firstElementChild.style.transform =
      "scaleX(" + (n <= i ? 1 : 0) + ")";
  });
  one(".chapterName").textContent = tabs[i].title;
  one(".scrubber span").textContent = String(i + 1).padStart(2, "0");
  current = i;
  previous.disabled = i === 0;
  next.disabled = i === tabs.length - 1;
  window.scrollTo(0, 0);
}
function play() {
  if (timer) {
    stop();
    return;
  }
  if (current === 0 || current === tabs.length - 1) move(1);
  toggle.classList.add("playing");
  toggle.setAttribute("aria-label", toggle.dataset.pause);
  last = performance.now();
  timer = setInterval(() => {
    const now = performance.now();
    if (!document.hidden) elapsed += Math.min(now - last, 300);
    last = now;
    tabs[current].querySelector("b").style.transform =
      "scaleX(" + Math.min(elapsed / 9000, 1) + ")";
    if (elapsed >= 9000) move(current + 1);
  }, 90);
}
one("#play").onclick = play;
one("#restart").onclick = () => move(0);
toggle.onclick = play;
previous.onclick = () => move(current - 1);
next.onclick = () => move(current + 1);
tabs.forEach((el, n) => (el.onclick = () => move(n)));
window.addEventListener("keydown", (e) => {
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  if (e.key === "ArrowRight") move(current + 1);
  if (e.key === "ArrowLeft") move(current - 1);
  if (e.key === "Home") move(0);
  if (e.key === "End") move(tabs.length - 1);
  if (e.key === " " && !e.target.closest("a,button")) {
    e.preventDefault();
    play();
  }
});
window.addEventListener(
  "touchstart",
  (e) => {
    start = e.touches.length === 1 ? e.touches[0] : null;
  },
  { passive: true },
);
window.addEventListener(
  "touchend",
  (e) => {
    if (!start) return;
    const end = e.changedTouches[0];
    const dx = end.clientX - start.clientX;
    if (
      Math.abs(dx) > 55 &&
      Math.abs(dx) > Math.abs(end.clientY - start.clientY) * 1.7
    )
      move(current + (dx < 0 ? 1 : -1));
    start = null;
  },
  { passive: true },
);
