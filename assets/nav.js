/* Tandai tautan navigasi aktif sesuai bagian yang sedang terlihat (garis kiri/bawah). */
(function () {
  // Ponsel: daftar sektor dilipat agar ringkasan langsung terlihat
  function collapseOnMobile() {
    var d = document.querySelector(".side__filter");
    if (!d) return setTimeout(collapseOnMobile, 200);
    if (window.matchMedia("(max-width: 960px)").matches) d.removeAttribute("open");
  }
  collapseOnMobile();
  function init() {
    var links = Array.prototype.slice.call(document.querySelectorAll(".nav__link"));
    if (!links.length || !("IntersectionObserver" in window)) { return setTimeout(init, 400); }
    var targets = links.map(function (a) { return document.querySelector(a.getAttribute("href")); });
    if (targets.some(function (t) { return !t; })) { return setTimeout(init, 400); }
    function set(id) {
      links.forEach(function (a) {
        var on = a.getAttribute("href") === "#" + id;
        a.classList.toggle("is-active", on);
        if (on) a.setAttribute("aria-current", "location"); else a.removeAttribute("aria-current");
      });
    }
    set("ringkasan");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) set(e.target.id); });
    }, { rootMargin: "-20% 0px -70% 0px" });
    targets.forEach(function (t) { io.observe(t); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
