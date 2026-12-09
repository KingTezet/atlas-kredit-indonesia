/* Transisi angka KPI (Atlas Kredit Indonesia)
   - Dari angka yang sedang terlihat ke nilai terbaru, ~500 ms ease-out, digit tabular, format Indonesia.
   - Filter berubah cepat: animasi lama dibatalkan, animasi baru mulai dari angka yang sedang tampil.
   - Angka perantara aria-hidden; pembaca layar membaca span .sr-only (nilai akhir).
   - prefers-reduced-motion / tab tersembunyi / cetak: nilai akhir langsung. */
(function () {
  var DURATION = 500;  // ±500 ms
  var cur = {};      // id -> nilai yang sedang tampil
  var raf = {};      // id -> token animasi
  var lastSpecs = [];

  function fmtID(v, d, sign) {
    var s = Math.abs(v).toFixed(d).split(".");
    var intp = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    var out = intp + (d > 0 ? "," + s[1] : "");
    var zero = Math.abs(v) < Math.pow(10, -d) / 2;
    if (v < 0 && !zero) return "−" + out;
    if (sign && !zero) return "+" + out;
    return out;
  }
  function text(spec, v) { return (spec.pre || "") + fmtID(v, spec.d, spec.sign) + (spec.suf || ""); }
  function reduced() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }
  function paint(spec, v) {
    var el = document.getElementById(spec.id);
    if (!el) return;
    if (v === null || v === undefined || isNaN(v)) {
      el.textContent = "Tidak tersedia"; el.classList.add("num--na"); cur[spec.id] = null; return;
    }
    el.classList.remove("num--na");
    el.textContent = text(spec, v);
    cur[spec.id] = v;
  }
  function animate(spec, instant) {
    var el = document.getElementById(spec.id);
    if (!el) return;
    var token = (raf[spec.id] || 0) + 1;
    raf[spec.id] = token;
    var to = spec.v;
    var from = cur[spec.id];
    if (to === null || to === undefined) { el.style.minWidth = ""; paint(spec, null); return; }
    if (from === null || from === undefined) from = 0;   // kunjungan pertama: masuk dari 0
    if (instant || from === to) { el.style.minWidth = ""; paint(spec, to); return; }
    // Cadangkan lebar (px) teks terpanjang di antara nilai yang terlihat dan nilai akhir, supaya lencana
    // di sebelah angka tidak bergoyang. Lebar diukur, bukan ditebak dengan "ch".
    // lebar yang sedang terlihat (termasuk cadangan animasi sebelumnya bila filter diganti cepat)
    var wFrom = el.getBoundingClientRect().width;
    el.style.transition = "";
    el.style.minWidth = "";
    paint(spec, to);
    var wTo = el.getBoundingClientRect().width;
    paint(spec, from);
    el.style.minWidth = Math.ceil(Math.max(wFrom, wTo)) + "px";
    var t0 = null;
    function frame(now) {
      if (raf[spec.id] !== token) return;
      if (t0 === null) t0 = now;            // mulai dari frame pertama: tidak ada lompatan awal
      var t = Math.min(1, (now - t0) / DURATION);
      var e = 1 - Math.pow(1 - t, 3);       // ease-out cubic
      paint(spec, t >= 1 ? to : from + (to - from) * e);
      if (t < 1) requestAnimationFrame(frame);
      else {
        // lepas cadangan lebar secara halus
        el.style.transition = "min-width .2s cubic-bezier(.2,.8,.2,1)";
        void el.offsetWidth;                // paksa reflow agar transisi min-width benar-benar berjalan
        el.style.minWidth = Math.ceil(wTo) + "px";
        setTimeout(function () { if (raf[spec.id] === token) { el.style.transition = ""; el.style.minWidth = ""; } }, 220);
      }
    }
    requestAnimationFrame(frame);
  }
  window.atlasAnimate = function (data) {
    if (!data || !data.values) return;
    lastSpecs = data.values;
    var instant = reduced() || data.reduce || document.hidden;
    data.values.forEach(function (s) { animate(s, instant); });
  };
  window.addEventListener("beforeprint", function () {
    lastSpecs.forEach(function (s) { raf[s.id] = (raf[s.id] || 0) + 1; paint(s, s.v); });
  });
})();
