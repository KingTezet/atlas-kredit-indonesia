/* Transisi angka KPI: dari nilai lama ke nilai baru, ease-out ~550 ms.
   - Angka perantara aria-hidden; pembaca layar membaca span .sr-only (nilai akhir).
   - prefers-reduced-motion: nilai akhir langsung.
   - Pembaruan beruntun: animasi lama dibatalkan, hasil akhir = pilihan terakhir. */
(function () {
  var last = [null, null, null, null];
  var cur = [null, null, null, null]; // nilai yang sedang tampil
  var token = 0;
  var lastSpecs = null;
  var DURATION = 550;

  function fmtID(v, d, sign) {
    if (v === null || v === undefined || isNaN(v)) return "—";
    var s = Math.abs(v).toFixed(d).split(".");
    var intp = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    var out = intp + (d > 0 ? "," + s[1] : "");
    var zero = Math.abs(v) < Math.pow(10, -d) / 2;
    if (v < 0 && !zero) return "−" + out;
    if (sign && !zero) return "+" + out;
    return out;
  }

  function reduced() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function paint(i, spec, v) {
    var el = document.getElementById("kpi" + (i + 1) + "-num");
    var un = document.getElementById("kpi" + (i + 1) + "-unit");
    if (!el) return;
    if (spec === null || spec.v === null || spec.v === undefined) {
      el.textContent = "Tidak tersedia";
      cur[i] = null;
      el.classList.add("num--na");
      if (un) un.textContent = "";
      return;
    }
    el.classList.remove("num--na");
    cur[i] = v;
    el.textContent = (spec.pre || "") + fmtID(v, spec.d, spec.sign);
    if (un) un.textContent = spec.unit === "T" ? " triliun" : spec.unit;
  }

  window.atlasAnimate = function (data) {
    if (!data || !data.values) return;
    var my = ++token;
    var specs = data.values;
    lastSpecs = specs;
    var start = performance.now();
    var from = specs.map(function (s, i) {
      if (!s || s.v === null || s.v === undefined) return null;
      // kunjungan pertama: masuk dari 0
      return cur[i] === null ? 0 : cur[i];
    });
    var instant = reduced() || data.reduce || document.hidden;
    specs.forEach(function (s, i) { last[i] = s && s.v !== null && s.v !== undefined ? s.v : null; });
    if (instant) {
      specs.forEach(function (s, i) { paint(i, s, s ? s.v : null); });
      return;
    }
    function frame(now) {
      if (my !== token) return; // dibatalkan oleh pembaruan baru
      var t = Math.min(1, (now - start) / DURATION);
      var e = 1 - Math.pow(1 - t, 3); // ease-out cubic
      specs.forEach(function (s, i) {
        if (!s || s.v === null || s.v === undefined || from[i] === null) { paint(i, s, null); return; }
        paint(i, s, t >= 1 ? s.v : from[i] + (s.v - from[i]) * e);
      });
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  };

  // Mode cetak: pastikan nilai akhir
  window.addEventListener("beforeprint", function () {
    token++;
    if (lastSpecs) lastSpecs.forEach(function (s, i) { paint(i, s, s ? s.v : null); });
  });
})();
