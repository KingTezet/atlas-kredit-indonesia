/* Interaksi antarmuka: popover (Filter sektor, Periode), ⌘K, bagikan, menu ponsel, menu aktif. */
(function () {
  var openPop = null, opener = null;

  function $(s, r) { return (r || document).querySelector(s); }
  function within(el, sel) { return el && el.closest && el.closest(sel); }

  function place(pop, trigger) {
    var r = trigger.getBoundingClientRect();
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    pop.style.visibility = "hidden"; pop.classList.add("is-measuring");
    var pw = pop.offsetWidth, ph = pop.offsetHeight;
    pop.classList.remove("is-measuring"); pop.style.visibility = "";
    var left = r.left; if (left + pw > vw - 12) left = Math.max(12, r.right - pw);
    var top = r.bottom + 8; if (top + ph > vh - 12) top = Math.max(12, r.top - ph - 8);
    if (vw < 560) { left = 12; }
    pop.style.left = left + "px"; pop.style.top = top + "px";
  }
  function close() {
    if (!openPop) return;
    openPop.classList.remove("is-open");
    if (opener) { opener.setAttribute("aria-expanded", "false"); }
    var o = opener; openPop = null; opener = null;
    if (o && document.activeElement && document.activeElement.closest(".pop")) o.focus();
  }
  function open(id, trigger) {
    var pop = document.getElementById(id);
    if (!pop) return;
    if (openPop === pop) { close(); return; }
    close();
    place(pop, trigger);
    pop.classList.add("is-open");
    openPop = pop; opener = trigger;
    trigger.setAttribute("aria-expanded", "true");
    var f = trigger.getAttribute("data-focus");
    var target = f ? document.getElementById(f) : pop.querySelector("input, button");
    setTimeout(function () { if (target && target.focus) target.focus(); }, 30);
  }

  document.addEventListener("click", function (e) {
    var t = within(e.target, "[data-pop]");
    if (t) { e.preventDefault(); open(t.getAttribute("data-pop"), t); closeSide(); return; }
    if (within(e.target, "[data-pop-close]")) { close(); return; }
    // klik di dalam popover atau menu dropdown (portal) tidak menutup
    if (openPop && !within(e.target, ".pop") && !within(e.target, "[class*='dropdown-content'], [role='listbox'], [data-radix-popper-content-wrapper]")) close();
    if (within(e.target, "#side-open")) openSide();
    if (within(e.target, "#side-close, #scrim")) closeSide();
    if (within(e.target, ".side .nav__item[href^='#']")) closeSide();
    var ex = within(e.target, "[data-export]");
    if (ex) { var b = document.querySelector("#" + ex.getAttribute("data-export") + " button.export"); if (b) b.click(); }
    var sh = within(e.target, "#btn-share");
    if (sh) share(sh.getAttribute("data-url"));
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { close(); closeSide(); }
    if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
      e.preventDefault();
      var t = $(".side-search"); if (t && t.offsetParent) open("pop-sectors", t);
      else { var a = $("#audit [data-pop='pop-sectors']"); if (a) open("pop-sectors", a); }
    }
  });
  window.addEventListener("resize", function () { if (openPop && opener) place(openPop, opener); });
  window.addEventListener("scroll", function () { if (openPop && opener) place(openPop, opener); }, true);

  function toast(msg) {
    var t = $("#toast"); if (!t) return;
    t.textContent = msg; t.classList.add("is-on");
    clearTimeout(t._h); t._h = setTimeout(function () { t.classList.remove("is-on"); }, 2200);
  }
  function share(url) {
    url = url || location.href;
    if (navigator.share) { navigator.share({ title: "Atlas Kredit Indonesia", url: url }).catch(function () {}); return; }
    if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { toast("Tautan disalin"); });
  }
  function openSide() { document.body.classList.add("side-open"); }
  function closeSide() { document.body.classList.remove("side-open"); }

  // menu aktif mengikuti bagian yang terlihat
  function initNav() {
    var links = Array.prototype.slice.call(document.querySelectorAll(".nav__item[href^='#']"))
      .filter(function (a) { return a.getAttribute("href").length > 1; });
    var main = links.filter(function (a) { return ["#ringkasan", "#perbandingan", "#audit", "#metode"].indexOf(a.getAttribute("href")) >= 0; });
    var targets = main.map(function (a) { return document.querySelector(a.getAttribute("href")); });
    if (!main.length || targets.some(function (t) { return !t; }) || !("IntersectionObserver" in window)) return setTimeout(initNav, 400);
    function set(id) {
      main.forEach(function (a) {
        var on = a.getAttribute("href") === "#" + id;
        a.classList.toggle("is-active", on);
        if (on) a.setAttribute("aria-current", "location"); else a.removeAttribute("aria-current");
      });
    }
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) set(e.target.id); });
    }, { rootMargin: "-15% 0px -75% 0px" });
    targets.forEach(function (t) { io.observe(t); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initNav); else initNav();
})();
