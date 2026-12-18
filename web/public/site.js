// justdostuff.eu: the light/dark switch and the Latest news carousel.
// The theme is set before the page draws by the small script in each page's <head> (saved choice, else the system's).
(function () {
  var root = document.documentElement;
  root.classList.remove("no-js");

  // ---- light/dark switch ----
  var sw = document.querySelector(".sw");
  function setTheme(t, save) {
    root.setAttribute("data-theme", t);
    if (sw) sw.setAttribute("aria-checked", t === "dark" ? "true" : "false");
    if (save) { try { localStorage.setItem("jds-theme", t); } catch (e) {} }
  }
  setTheme(root.getAttribute("data-theme") === "dark" ? "dark" : "light", false);
  if (sw) sw.addEventListener("click", function () {
    setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark", true);
  });

  // ---- Latest news: auto-advances, stops while hovered or focused, and never moves by itself with reduced motion ----
  var news = document.querySelector(".news");
  if (!news) return;
  var slides = news.querySelector(".slides"), items = news.querySelectorAll(".slide"), dots = news.querySelectorAll(".dot");
  var n = items.length, i = 0, timer = null, hover = false, focus = false;
  var every = (parseInt(news.getAttribute("data-seconds"), 10) || 6) * 1000;
  var still = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
  function show(k) {
    i = (k + n) % n;
    slides.style.transform = "translateX(" + (-100 * i) + "%)";
    items.forEach(function (el, j) {
      el.setAttribute("aria-hidden", j === i ? "false" : "true");
      if ("inert" in el) el.inert = j !== i;
    });
    dots.forEach(function (d, j) { d.setAttribute("aria-current", j === i ? "true" : "false"); });
  }
  function stop() { clearInterval(timer); timer = null; }
  function start() {
    stop();
    if (n < 2 || still.matches || hover || focus || document.hidden) return;
    timer = setInterval(function () { show(i + 1); }, every);
  }
  news.querySelector(".prev").addEventListener("click", function () { show(i - 1); start(); });
  news.querySelector(".next").addEventListener("click", function () { show(i + 1); start(); });
  dots.forEach(function (d, j) { d.addEventListener("click", function () { show(j); start(); }); });
  news.addEventListener("mouseenter", function () { hover = true; stop(); });
  news.addEventListener("mouseleave", function () { hover = false; start(); });
  news.addEventListener("focusin", function () { focus = true; stop(); });
  news.addEventListener("focusout", function (e) { if (!news.contains(e.relatedTarget)) { focus = false; start(); } });
  document.addEventListener("visibilitychange", start);
  if (still.addEventListener) still.addEventListener("change", start);
  show(0);
  start();
})();
