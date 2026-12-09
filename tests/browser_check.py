"""Uji browser end-to-end (Playwright + Chrome). Bukan bagian pytest default.

python tests/browser_check.py http://127.0.0.1:8050 [out_dir]
Memeriksa: 3 kartu KPI + KPI YoY terisi, 5 grafik bertrace, grafik utama terlihat saat dibuka,
popover Filter sektor/Periode (buka, Escape, ⌘K), filter sektor/metrik/rentang mengubah nilai + judul,
kosong -> pesan + pulihkan, reset, animasi angka dari nilai yang tampil, keyboard, ponsel 390 px
(menu laci), reduced motion, error konsol/callback. Menyimpan screenshot.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8050"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "reports/shots")
OUT.mkdir(parents=True, exist_ok=True)
results: list[tuple[str, bool, str]] = []
INFLIGHT: dict = {}


def track(page):
    st = INFLIGHT.setdefault(id(page), {"n": 0})
    is_cb = lambda r: "_dash-update-component" in r.url
    def inc(r):
        if is_cb(r): st["n"] += 1
    def dec(r):
        if is_cb(r): st["n"] = max(0, st["n"] - 1)
    page.on("request", inc)
    page.on("requestfinished", dec)
    page.on("requestfailed", dec)


def check(name, cond, info=""):
    results.append((name, bool(cond), str(info)[:300]))
    print(("PASS " if cond else "FAIL ") + name + (f" — {info}" if info else ""), flush=True)


def wait_idle(page, timeout=30000):
    # tunggu sampai tidak ada callback Dash yang berjalan selama 700 ms berturut-turut
    inflight = INFLIGHT.setdefault(id(page), {"n": 0})
    deadline = time.time() + timeout / 1000
    quiet_since = None
    page.wait_for_timeout(150)
    while time.time() < deadline:
        if inflight["n"] == 0:
            quiet_since = quiet_since or time.time()
            if time.time() - quiet_since >= 0.7:
                break
        else:
            quiet_since = None
        page.wait_for_timeout(100)
    page.wait_for_function(
        "() => !document.querySelector('[data-dash-is-loading=\"true\"]')", timeout=timeout)
    # KPI yang tampil harus sama dengan nilai final untuk pembaca layar (animasi selesai)
    page.wait_for_function("""() => [['kpi1-num','kpi1-sr'],['kpi2-num','kpi2-sr'],['kpi3-num','kpi3-sr'],
                                    ['g1-big','g1-big-sr']].every(([a, b]) => {
        const sr = (document.getElementById(b)||{}).textContent||'';
        const n = (document.getElementById(a)||{}).textContent||'';
        const core = (n.match(/[\d.]+,\d+/) || [''])[0];
        return sr.startsWith('Tidak') || sr.includes('tidak tersedia') || (core && sr.includes(core)); })""", timeout=timeout)
    page.wait_for_timeout(300)


def state(page):
    return page.evaluate("""() => {
      const t = id => (document.getElementById(id)||{}).textContent || '';
      const graphs = ['g1','g2','g3','g4','g5'].map(g => {
        const el = document.querySelector('#'+g+' .js-plotly-plot');
        return el && el.data ? el.data.length : 0; });
      return {kpi: [t('kpi1-num'), t('kpi2-num'), t('kpi3-num'), t('mini4-val')],
              sr: [1,2,3].map(i => t('kpi'+i+'-sr')),
              ncards: document.querySelectorAll('.kpis > .kpi').length,
              titles: [1,2,3,4,5].map(i => t('G'+i+'-title')),
              texts: [1,2,3,4,5].map(i => t('G'+i+'-text')),
              graphs, count: t('sector-count'), empty: document.getElementById('empty').hidden,
              audit: document.querySelectorAll('#audit tbody tr').length};
    }""")


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
        page = ctx.new_page()
        track(page)
        errors = []
        where = lambda: results[-1][0] if results else "awal"
        page.on("console", lambda m: errors.append(f"{m.text} [setelah: {where()}]") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"{e} [setelah: {where()}] {(e.stack or '')[:300]}"))
        bad_resp = []
        page.on("response", lambda r: bad_resp.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        t0 = time.time()
        resp = page.goto(URL, wait_until="networkidle", timeout=90000)
        check("HTTP 200 halaman utama", resp and resp.status == 200, resp.status if resp else None)
        page.wait_for_selector("#g5 .js-plotly-plot", timeout=60000)
        wait_idle(page)
        check("waktu muat awal", True, f"{time.time() - t0:.1f}s")
        s0 = state(page)
        check("judul proyek", "Atlas Kredit Indonesia" in page.title(), page.title())
        check("3 kartu KPI + KPI YoY terisi", s0["ncards"] == 3 and all(k and "Tidak" not in k for k in s0["kpi"]),
              s0["kpi"])
        check("5 grafik bertrace", all(g > 0 for g in s0["graphs"]), s0["graphs"])
        check("5 judul dinamis", all(t for t in s0["titles"]), s0["titles"])
        check("tabel audit berisi", s0["audit"] > 0, s0["audit"])
        check("default 17 sektor", s0["count"] == "17/17", s0["count"])
        page.screenshot(path=str(OUT / "desktop_default.png"), full_page=True)
        page.screenshot(path=str(OUT / "desktop_fold.png"))

        # grafik utama terlihat tanpa gulir pada viewport referensi 1229×873
        page.set_viewport_size({"width": 1229, "height": 873})
        page.wait_for_timeout(500)
        box = page.locator("#g1 .js-plotly-plot").bounding_box()
        check("grafik utama terlihat saat dibuka", box and box["y"] + box["height"] <= 873 and box["height"] > 150, box)
        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(300)

        # popover: buka, Escape menutup, ⌘K membuka, Periode
        def pop_open(pid):
            return page.evaluate(f"document.getElementById('{pid}').classList.contains('is-open')")
        page.click(".side-search")
        page.wait_for_timeout(300)
        check("popover sektor terbuka + fokus pencarian",
              pop_open("pop-sectors") and page.evaluate("document.activeElement.id") == "sector-search")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        check("Escape menutup popover", not pop_open("pop-sectors"))
        page.keyboard.press("Control+k")
        page.wait_for_timeout(300)
        check("Ctrl/⌘K membuka Filter sektor", pop_open("pop-sectors"))
        page.keyboard.press("Escape")
        page.click(".btn--period")
        page.wait_for_timeout(300)
        check("popover periode terbuka", pop_open("pop-period"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)

        def open_sectors():
            if not pop_open("pop-sectors"):
                page.click(".side-search")
                page.wait_for_timeout(300)

        # metrik -> G1/G2 berubah
        page.click("#metric label:has-text('Saldo')")
        wait_idle(page)
        s1 = state(page)
        check("metrik mengubah judul G1", s1["titles"][0] != s0["titles"][0], s1["titles"][0])
        check("metrik mengubah judul G2", s1["titles"][1] != s0["titles"][1], s1["titles"][1])
        check("metrik tidak mengubah KPI", s1["kpi"] == s0["kpi"], s1["kpi"])

        # satu sektor (Pertanian) via pencarian + kosongkan + centang
        open_sectors()
        page.click("#btn-none")
        wait_idle(page)
        se = state(page)
        check("kosong -> pesan + tombol", se["empty"] is False and se["count"] == "0/17", se["count"])
        page.screenshot(path=str(OUT / "desktop_empty.png"))
        page.click("#btn-empty-all")
        try:
            page.wait_for_function("document.getElementById('sector-count').textContent === '17/17'", timeout=30000)
        except Exception:
            pass
        wait_idle(page)
        check("pulihkan semua sektor", state(page)["count"] == "17/17")
        open_sectors()
        page.click("#btn-none")
        wait_idle(page)
        page.fill("#sector-search", "pertanian")
        page.wait_for_timeout(600)
        n_opts = page.locator("#sectors label").count()
        check("pencarian sektor menyaring", n_opts == 1, n_opts)
        page.locator("#sectors label").first.click()
        wait_idle(page)
        page.keyboard.press("Escape")
        s2 = state(page)
        check("satu sektor dipilih", s2["count"] == "1/17", s2["count"])
        check("KPI berubah untuk satu sektor", s2["kpi"] != s1["kpi"], s2["kpi"])
        check("rasio Pertanian Des 2024 = 1,94%", "1,94" in s2["kpi"][2], s2["kpi"][2])
        check("YoY Pertanian = +5,25%", "5,25" in s2["kpi"][3], s2["kpi"][3])
        check("G5 komposisi 0 untuk satu sektor", "komposisi selalu nol" in s2["texts"][4], s2["texts"][4][:200])
        page.screenshot(path=str(OUT / "desktop_one_sector.png"), full_page=True)

        # beberapa sektor
        open_sectors()
        page.fill("#sector-search", "")
        page.wait_for_timeout(600)
        page.locator("#sectors label:has-text('Industri pengolahan')").click()
        wait_idle(page)
        page.locator("#sectors label:has-text('Konstruksi')").click()
        wait_idle(page)
        s3 = state(page)
        check("beberapa sektor", s3["count"] == "3/17", s3["count"])
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)

        # rentang: satu bulan
        def pick(dd, label):
            if not pop_open("pop-period"):
                page.click(".btn--period")
                page.wait_for_timeout(300)
            page.click(f"#{dd}")
            page.wait_for_timeout(300)
            page.get_by_role("option", name=label, exact=True).click()
            wait_idle(page)
        pick("m-from", "Des 2024")
        page.keyboard.press("Escape")
        s4 = state(page)
        check("satu bulan -> judul posisi", "pada Desember 2024" in s4["titles"][0], s4["titles"][0])
        # reset
        page.keyboard.press("Escape")
        page.click("#btn-reset")
        wait_idle(page)
        s5 = state(page)
        check("reset kembali ke awal", s5["kpi"] == s0["kpi"] and s5["titles"] == s0["titles"] and s5["count"] == "17/17",
              s5["titles"][0])
        # rentang penuh 2022
        pick("m-from", "Jan 2022")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        s6 = state(page)
        check("rentang mengubah G1/G5", s6["titles"][0] != s0["titles"][0] and s6["titles"][4] != s0["titles"][4],
              s6["titles"][4])
        # perubahan beruntun cepat: hasil akhir mengikuti pilihan terakhir
        for lbl in ("NPL", "Rasio", "Saldo", "NPL"):
            page.click(f"#metric label:has-text('{lbl}')")
        wait_idle(page)
        page.wait_for_timeout(800)
        s7 = state(page)
        check("filter beruntun -> pilihan terakhir", s7["titles"][0].startswith("Saldo bermasalah"), s7["titles"][0])
        page.click("#btn-reset")
        wait_idle(page)

        # animasi angka: ±500 ms, berlanjut dari angka yang sedang terlihat (tidak lompat ke 0)
        page.evaluate("""() => { window.__log = []; const el = document.getElementById('kpi3-num');
            new MutationObserver(() => window.__log.push([performance.now(), el.textContent]))
              .observe(el, {childList: true, characterData: true, subtree: true}); }""")
        page.evaluate("document.querySelector('#sectors input[value=LU02]').click()")
        page.wait_for_timeout(700)
        page.evaluate("document.querySelector('#sectors input[value=LU03]').click()")
        page.wait_for_timeout(120)
        page.evaluate("document.querySelector('#sectors input[value=LU04]').click()")
        wait_idle(page)
        log = page.evaluate("window.__log")
        vals = [v for _, v in log]
        zero = [v for v in vals if v.startswith("0,0")]
        frames = len(vals)
        dur = (log[-1][0] - log[0][0]) if log else 0
        check("animasi angka bertahap, tanpa lompat ke 0", frames >= 10 and not zero, f"{frames} frame, {dur:.0f} ms")
        import re as _re
        check("format angka Indonesia selama animasi", all(_re.fullmatch(r"\d+,\d{2}%", v) for v in vals), vals[:4])
        page.click("#btn-reset")
        wait_idle(page)

        # keyboard: Tab sampai tombol reset & tabel audit dapat difokus
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector("#g5 .js-plotly-plot", timeout=60000)
        wait_idle(page)
        page.keyboard.press("Tab")
        focused = page.evaluate("document.activeElement && (document.activeElement.className||document.activeElement.tagName)")
        check("Tab pertama ke skip link", "skip" in str(focused), focused)
        page.focus("#btn-reset")
        page.keyboard.press("Enter")
        wait_idle(page)
        page.locator("#audit td").first.click()
        page.keyboard.press("ArrowDown")
        active = page.evaluate("document.querySelector('#audit td.focused') !== null")
        check("tabel audit dinavigasi panah", active)
        check("tanpa error konsol/callback", not errors, errors[:5])
        check("tanpa respons HTTP >= 400", not bad_resp, bad_resp[:5])
        ctx.close()

        # ponsel + reduced motion
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3,
                                   is_mobile=True, has_touch=True, reduced_motion="reduce")
        m = mctx.new_page()
        track(m)
        merr = []
        m.on("pageerror", lambda e: merr.append(str(e)))
        m.goto(URL, wait_until="networkidle", timeout=90000)
        m.wait_for_selector("#g5 .js-plotly-plot", timeout=60000)
        wait_idle(m)
        sm = state(m)
        check("ponsel: KPI + grafik", all(sm["graphs"]) and all(sm["kpi"]), sm["kpi"])
        overflow = m.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("ponsel: tanpa gulir horizontal halaman", overflow <= 1, overflow)
        m.click("#side-open")
        m.wait_for_timeout(300)
        opened = m.evaluate("document.querySelector('#side').getBoundingClientRect().left >= 0")
        m.click("#side-close")
        m.wait_for_timeout(300)
        closed = m.evaluate("document.querySelector('#side').getBoundingClientRect().right <= 0")
        check("ponsel: menu laci buka/tutup", opened and closed, (opened, closed))
        # reduced motion: nilai akhir langsung muncul setelah update
        m.evaluate("document.querySelector('#sectors input[value=LU01]').click()")
        m.wait_for_function("document.getElementById('kpi3-sr').textContent.indexOf('2,15') < 0", timeout=20000)
        m.wait_for_timeout(30)
        snap = m.evaluate("[document.getElementById('kpi3-num').textContent, document.getElementById('kpi3-sr').textContent]")
        check("reduced motion: KPI final seketika", snap[0] in snap[1], snap)
        m.screenshot(path=str(OUT / "mobile_full.png"), full_page=True)
        m.screenshot(path=str(OUT / "mobile_fold.png"))
        check("ponsel: tanpa error JS", not merr, merr[:3])
        mctx.close()
        browser.close()
    ok = all(r[1] for r in results)
    (OUT / "browser_results.json").write_text(json.dumps(
        {"url": URL, "passed": sum(r[1] for r in results), "total": len(results),
         "results": results}, indent=2, ensure_ascii=False))
    print(f"{sum(r[1] for r in results)}/{len(results)} lolos")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
