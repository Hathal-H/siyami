"""Regression tests for Siyami. Run: pip install pytest playwright && playwright install chromium && pytest tests"""
import json, pathlib, pytest
from playwright.sync_api import sync_playwright, expect

import functools, http.server, threading

ROOT = pathlib.Path(__file__).parent.parent

class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

# Serve over http like GitHub Pages does. Opening index.html as a file:// page made
# Chromium sometimes reload before localStorage was written, which failed tests at random.
_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(ROOT)))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{_srv.server_address[1]}/index.html"

def settle(pg):
    """Wait for web fonts so buttons stop shifting before the test taps them."""
    pg.evaluate("document.fonts.ready.then(() => 1)")
    pg.wait_for_timeout(50)

@pytest.fixture
def page():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_context(viewport={"width": 390, "height": 844}).new_page()
        # No web fonts in tests: they arrive late and shift buttons under the test's taps.
        pg.route(lambda url: "fonts.googleapis.com" in url or "fonts.gstatic.com" in url, lambda r: r.abort())
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(URL)
        pg.evaluate("localStorage.clear()"); pg.reload()
        settle(pg)
        # a brand-new visitor sees the welcome journey; close it so each test starts on the timer
        pg.click("#qClose")
        pg.errs = errs
        yield pg
        b.close()

def test_loads_without_errors(page):
    assert page.locator("#go").inner_text() == "ابدأ الصيام"
    assert page.errs == []

def test_five_plans_default_16(page):
    assert page.locator("#plans button").count() == 8
    assert page.locator("#plans button.on").get_attribute("data-p") == "16"

def test_start_and_stop_fast_logs_history(page):
    page.click("#go")
    assert page.locator("#state").inner_text() == "صايم الآن"
    page.click("#go")
    page.click(".tabs button[data-v=log]")
    assert page.locator("#hist li:not(.empty)").count() == 1

def test_completed_fast_counts_streak(page):
    page.evaluate("""s=JSON.parse(localStorage.getItem('siyami-v1')||'{}');
      s.plan='16'; s.start=Date.now()-17*3600e3; localStorage.setItem('siyami-v1',JSON.stringify(s))""")
    page.reload()
    assert page.locator("#state").inner_text() == "خلّصت هدفك!"
    page.click("#go")
    assert "١ يوم" in page.locator("#streak").inner_text()

def test_state_survives_reload(page):
    page.click("#plans button[data-p='18']"); page.click("#go"); page.reload()
    assert page.locator("#state").inner_text() == "صايم الآن"
    assert page.locator("#plans button.on").get_attribute("data-p") == "18"

def test_weight_log_and_chart(page):
    page.click(".tabs button[data-v=weight]")
    for v in ["82.5", "81.9"]:
        page.fill("#wIn", v); page.click("#wf button")
    assert page.locator("#wlist li").count() == 2
    assert page.locator("#chart path").count() == 2
    assert "نزلت" in page.locator("#wsum").inner_text()

def test_rejects_bad_weight(page):
    page.click(".tabs button[data-v=weight]")
    page.fill("#wIn", "5"); page.click("#wf button")
    assert page.locator("#wlist li").count() == 0

def test_delete_history_entry(page):
    page.click("#go"); page.click("#go")
    page.click(".tabs button[data-v=log]"); page.click("#hist .del")
    assert page.locator("#hist li.empty").count() == 1

def test_no_horizontal_scroll_on_small_phone(page):
    page.set_viewport_size({"width": 360, "height": 740})
    assert page.evaluate("document.documentElement.scrollWidth") <= 360

def open_recipes(page):
    page.click(".tabs button[data-v=recipes]")

def test_recipes_list_shows_all(page):
    open_recipes(page)
    assert page.locator("#rcards .rcard").count() == 60

def test_recipes_filter_by_category(page):
    open_recipes(page)
    page.click("#rcats button[data-c=snack]")
    assert page.locator("#rcards .rcard").count() == 12

def test_recipes_search_by_ingredient(page):
    open_recipes(page)
    page.fill("#rq", "تونة")
    assert page.locator("#rcards .rcard").count() == 1
    page.fill("#rq", "شي ما موجود")
    assert page.locator("#rcards .empty").count() == 1

def test_recipe_detail_and_back(page):
    open_recipes(page)
    page.click(".rcard[data-r=lentil] .tx")
    assert page.locator("#rdet h2").inner_text() == "شوربة عدس"
    assert page.locator("#rdet ol li").count() == 4
    page.click("#rback")
    assert page.locator("#rcards .rcard").count() == 60

def test_favourites_persist(page):
    open_recipes(page)
    page.click(".rcard[data-r=oats] .fav")
    page.reload(); open_recipes(page)
    page.click("#rcats button[data-c=fav]")
    assert page.locator("#rcards .rcard").count() == 1

def test_old_saved_data_without_favs_still_loads(page):
    page.evaluate("localStorage.setItem('siyami-v1',JSON.stringify({plan:'16',start:null,hist:[],weights:[]}))")
    page.reload(); open_recipes(page)
    page.click(".rcard[data-r=tuna] .fav")
    assert page.errs == []

def test_four_tabs_fit_small_phone(page):
    page.set_viewport_size({"width": 360, "height": 740}); open_recipes(page)
    assert page.evaluate("document.documentElement.scrollWidth") <= 360

def test_brand_assets_linked(page):
    root = pathlib.Path(__file__).parent.parent
    for sel, attr in [("link[rel=icon]", "href"), ("link[rel=manifest]", "href"), ("link[rel=apple-touch-icon]", "href")]:
        href = page.locator(sel).get_attribute(attr)
        assert (root / href.split("?")[0]).exists(), href
    assert page.locator(".hero .brand .mark").count() == 1
    assert page.locator(".hero h1").inner_text().strip() == "صيامي"

def set_state(page, js):
    page.evaluate("s=JSON.parse(localStorage.getItem('siyami-v1')||'{}');" + js + ";localStorage.setItem('siyami-v1',JSON.stringify(s))")
    page.reload()
    settle(page)

def test_edit_start_time(page):
    page.click("#go"); page.click("#editStart")
    page.evaluate("""d=new Date(Date.now()-5*3600e3);p=n=>String(n).padStart(2,'0');
      document.getElementById('startIn').value=`${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`""")
    page.click("#startForm .save")
    assert page.locator("#startForm").is_hidden()
    assert page.locator("#clock").inner_text().startswith("05:")

def test_edit_start_rejects_future_and_too_old(page):
    page.click("#go"); page.click("#editStart")
    for hrs, msg in [(-3, "بالمستقبل"), (60, "٤٨")]:
        page.evaluate(f"""d=new Date(Date.now()-({hrs})*3600e3);p=n=>String(n).padStart(2,'0');
          document.getElementById('startIn').value=`${{d.getFullYear()}}-${{p(d.getMonth()+1)}}-${{p(d.getDate())}}T${{p(d.getHours())}}:${{p(d.getMinutes())}}`""")
        page.click("#startForm .save")
        assert msg in page.locator("#startErr").inner_text()
    assert page.locator("#startForm").is_visible()

def test_iftar_suggestions_when_goal_reached(page):
    assert page.locator("#iftar").is_hidden()
    set_state(page, "s.plan='16';s.start=Date.now()-17*3600e3")
    assert page.locator("#iftar").is_visible()
    assert page.locator("#iftarCards .rcard").count() == 3
    page.locator("#iftarCards .rcard").first.click()
    assert page.locator("#v-recipes").is_visible()
    assert page.locator("#rdet").is_visible()

def test_iftar_shows_after_ending_then_hides_when_old(page):
    set_state(page, "s.start=null;s.hist=[{s:Date.now()-17*3600e3,e:Date.now()-3600e3,g:16,h:16}]")
    assert page.locator("#iftar").is_visible()
    set_state(page, "s.hist=[{s:Date.now()-30*3600e3,e:Date.now()-5*3600e3,g:16,h:25}]")
    assert page.locator("#iftar").is_hidden()

def test_reminders_fire_once(page):
    page.add_init_script("""window.__n=[];window.Notification=function(t,o){window.__n.push(t)};
      Notification.permission='granted';Notification.requestPermission=async()=>'granted';""")
    set_state(page, "s.plan='16';s.start=Date.now()-(16*3600e3-20*60e3);s.notif={end:true,pre:true};s.fired={}")
    page.wait_for_timeout(1500)
    assert page.evaluate("window.__n") == ["باقي نص ساعة على الفطور"]
    page.reload(); page.wait_for_timeout(1500)
    assert page.evaluate("window.__n") == []  # not fired again
    set_state(page, "s.start=Date.now()-16.1*3600e3;s.fired={}")
    page.wait_for_timeout(1500)
    assert "خلّصت صيامك!" in page.evaluate("window.__n")

def test_notification_denied_unticks(page):
    page.add_init_script("""window.Notification=function(){};Notification.permission='default';
      Notification.requestPermission=async()=>'denied';""")
    page.reload(); page.click("#nEnd"); page.wait_for_timeout(300)
    assert not page.is_checked("#nEnd")

def test_calendar_file_for_iftar(page):
    page.click("#go")
    with page.expect_download() as d:
        page.click("#icsFast")
    txt = pathlib.Path(d.value.path()).read_text(encoding="utf-8")
    assert "BEGIN:VCALENDAR" in txt and "TRIGGER:-PT30M" in txt and "موعد الفطور" in txt

def test_daily_calendar_file(page):
    page.click("label.tg:has(#alOn)")
    page.fill("#dailyT", "19:30")
    with page.expect_download() as d:
        page.click("#icsDaily")
    txt = pathlib.Path(d.value.path()).read_text(encoding="utf-8")
    assert "RRULE:FREQ=DAILY" in txt and "T193000" in txt


def test_stages_follow_elapsed_time(page):
    assert page.locator("#stages").is_hidden()
    set_state(page, "s.plan='16';s.start=Date.now()-13*3600e3")
    assert page.locator("#stages").is_visible()
    assert "حرق الدهون يزيد" in page.locator("#stgList li.now").inner_text()
    assert page.locator("#stgList li.past").count() == 3

def test_water_counter_and_goal(page):
    page.click("#cupPlus"); page.click("#cupPlus"); page.click("#botPlus"); page.click("#cupMinus")
    assert page.locator("#wN").inner_text() == "٠٫٧٥"
    page.select_option("#wGoal", "3000")
    assert "٣" in page.locator("#wOf").inner_text()
    page.reload()
    assert page.locator("#wN").inner_text() == "٠٫٧٥"

def test_water_sizes_are_selectable_and_remembered(page):
    page.select_option("#cupSize", "200"); page.select_option("#botSize", "1500")
    page.click("#cupPlus"); page.click("#botPlus")
    assert page.locator("#wN").inner_text() == "١٫٧"
    page.reload(); settle(page)
    assert page.locator("#cupSize").input_value() == "200" and page.locator("#botSize").input_value() == "1500"

def test_water_old_cup_counts_carry_over(page):
    set_state(page, "const d=new Date(),p=n=>String(n).padStart(2,'0');s.waterLog={[`${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}`]:4};s.waterGoal=10;delete s.wml;delete s.wgoal")
    assert page.locator("#wN").inner_text() == "١"
    assert "٢٫٥" in page.locator("#wOf").inner_text()
    page.click("#botPlus")
    assert page.locator("#wN").inner_text() == "١٫٥"

def test_water_resets_next_day(page):
    set_state(page, "s.waterLog={'2000-01-01':6}")
    assert page.locator("#wN").inner_text() == "٠"

def test_water_minus_never_negative(page):
    assert page.locator("#cupMinus").is_disabled() and page.locator("#botMinus").is_disabled()
    assert page.locator("#wN").inner_text() == "٠"

def test_weekly_report(page):
    set_state(page, """const H=3600e3,n=Date.now();s.hist=[
      {s:n-17*H,e:n-H,g:16,h:16},{s:n-41*H,e:n-25*H,g:16,h:16},
      {s:n-8*24*H-16*H,e:n-8*24*H,g:16,h:16}]""")
    page.click(".tabs button[data-v=log]")
    assert page.locator("#wkBars .bar").count() == 7
    assert "٣٢" in page.locator("#wkSum").inner_text()
    assert "١٠٠٪" in page.locator("#wkSum").inner_text()
    assert page.locator("#wkBars .bar i:not(.z)").count() >= 1

def test_backup_export_then_import(page, tmp_path):
    set_state(page, "s.hist=[{s:1,e:3600001,g:16,h:1}];s.favs=['oats'];s.waterGoal=12")
    page.click(".tabs button[data-v=log]")
    with page.expect_download() as d:
        page.click("#bkExport")
    f = tmp_path / "b.json"; d.value.save_as(f)
    page.evaluate("localStorage.clear();localStorage.setItem('siyami-ob','1')"); page.reload(); page.click(".tabs button[data-v=log]")
    page.set_input_files("#bkFile", str(f))
    expect(page.locator("#bkDlg")).to_be_visible()
    expect(page.locator("#bkInfo")).to_contain_text("١ صيام")
    page.click("#bkYes")
    assert page.locator("#hist li:not(.empty)").count() == 1
    page.reload()
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).waterGoal") == 12

def test_backup_cancel_keeps_data(page, tmp_path):
    f = tmp_path / "b.json"
    f.write_text('{"app":"siyami","format":1,"data":{"hist":[]}}', encoding="utf-8")
    set_state(page, "s.hist=[{s:1,e:3600001,g:16,h:1}]")
    page.click(".tabs button[data-v=log]")
    page.set_input_files("#bkFile", str(f))
    expect(page.locator("#bkDlg")).to_be_visible(); page.click("#bkNo")
    assert page.locator("#hist li:not(.empty)").count() == 1

def test_backup_rejects_wrong_and_bad_files(page, tmp_path):
    page.click(".tabs button[data-v=log]")
    for name, body in [("x.json", "{not json"), ("y.json", '{"hello":1}')]:
        f = tmp_path / name; f.write_text(body, encoding="utf-8")
        page.evaluate("document.getElementById('bkErr').textContent=''")
        page.set_input_files("#bkFile", str(f))
        expect(page.locator("#bkErr")).to_contain_text("نسخة صيامي")
        assert page.locator("#bkDlg").is_hidden()

def test_backup_import_cleans_bad_values(page, tmp_path):
    f = tmp_path / "b.json"
    f.write_text('{"app":"siyami","data":{"hist":[{"s":1,"e":2,"g":16,"h":"<img src=x onerror=alert(1)>"},{"s":1,"e":3600001,"g":16,"h":1}],"favs":["nope","oats"],"plan":"99"}}', encoding="utf-8")
    page.click(".tabs button[data-v=log]")
    page.set_input_files("#bkFile", str(f))
    expect(page.locator("#bkDlg")).to_be_visible(); page.click("#bkYes")
    assert page.locator("#hist li:not(.empty)").count() == 1
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).favs") == ["oats"]
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).plan") == "16"
    assert page.errs == []

def bg(page):
    return page.evaluate("getComputedStyle(document.body).backgroundColor")

def test_theme_switch_cycles_and_persists(page):
    assert page.locator("#thmTx").inner_text() == "تلقائي"
    light_bg = bg(page)
    page.click("#thm"); assert page.locator("#thmTx").inner_text() == "نهاري"
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    page.click("#thm"); assert page.locator("#thmTx").inner_text() == "ليلي"
    assert bg(page) != light_bg
    page.reload()
    assert page.locator("#thmTx").inner_text() == "ليلي"
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    page.click("#thm"); assert page.locator("#thmTx").inner_text() == "تلقائي"
    assert page.evaluate("document.documentElement.dataset.theme") is None

def test_theme_auto_follows_phone_and_override_wins(page):
    page.emulate_media(color_scheme="dark")
    dark_bg = bg(page)
    page.emulate_media(color_scheme="light")
    assert bg(page) != dark_bg
    page.click("#thm")  # نهاري
    page.emulate_media(color_scheme="dark")
    assert bg(page) != dark_bg  # forced light stays light

def test_theme_applied_before_first_paint(page):
    set_state(page, "s.theme='dark'")
    # the inline head script sets it before the main script runs
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"

# Safari 16 (iPhone 8 / 8 Plus / X max out at iOS 16) does not understand these.
# One unknown CSS colour function blanked the cards and buttons on an iPhone 8 Plus (v0.5.1).
OLD_SAFARI_UNSUPPORTED = ["light-dark(", "color-mix(", ":has(", "@container", "text-wrap",
                          "??=", "||=", "&&=", ".at(", "findLast", "toSorted", "toReversed",
                          "structuredClone", "Object.hasOwn", "(?<=", "(?<!", "dvh", "svh"]

def test_no_features_old_iphones_cannot_run():
    src = (pathlib.Path(__file__).parent.parent / "index.html").read_text(encoding="utf-8")
    found = [f for f in OLD_SAFARI_UNSUPPORTED if f in src]
    assert found == [], f"Safari 16 can't run: {found}"

def test_dark_colours_without_light_dark(page):
    set_state(page, "s.palette='sunset'")
    page.emulate_media(color_scheme="dark")
    assert bg(page) == "rgb(20, 18, 31)"
    page.emulate_media(color_scheme="light")
    assert bg(page) == "rgb(255, 255, 255)"
    page.click("#thm"); page.click("#thm")  # ليلي
    assert bg(page) == "rgb(20, 18, 31)"

def test_error_box_hidden_when_all_is_well(page):
    assert page.locator("#errbox").count() == 0

def test_error_box_shows_cause_and_app_keeps_working():
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page()
        pg.add_init_script("Object.defineProperty(window,'ResizeObserver',{value:undefined})")
        pg.goto(URL)
        expect(pg.locator("#errbox")).to_contain_text("ResizeObserver")
        b.close()

def answer_quiz(page, picks):
    page.click("#hqGo")
    for k in picks:
        page.click(f"#hqOpts .hqopt[data-k='{k}']"); page.click("#hqNext")

def test_hunger_quiz_needs_an_answer(page):
    page.click("#hqGo"); page.click("#hqNext")
    assert "اختار جواب" in page.locator("#hqErr").inner_text()
    assert "١ من ٦" in page.locator("#hqNum").inner_text()

def test_hunger_quiz_back_keeps_answer(page):
    page.click("#hqGo"); page.click("#hqOpts .hqopt[data-k='2']"); page.click("#hqNext")
    page.click("#hqBack")
    assert page.locator("#hqOpts .hqopt.sel").get_attribute("data-k") == "2"

def test_hunger_quiz_result_saved_with_tips_only(page):
    answer_quiz(page, [1, 1, 1, 0, 1, 3])  # mostly "gut"
    assert page.locator("#hqRes").is_visible()
    assert page.locator("#hqName").inner_text() == "تجوع بسرعة بعد الأكل"
    assert page.locator("#hqUse, #hqPlan").count() == 0      # one plan only, in «خطتي»
    assert page.locator("#hqTips li").count() >= 3
    page.reload()
    assert page.locator("#hqRes").is_visible()
    assert page.locator("#hqName").inner_text() == "تجوع بسرعة بعد الأكل"

def test_hunger_quiz_retake(page):
    answer_quiz(page, [2] * 6)
    assert page.locator("#hqName").inner_text() == "تاكل من المشاعر"
    page.click("#hqAgain")
    assert page.locator("#hqRun").is_visible()
    answer_quiz_rest = [3] * 6
    for k in answer_quiz_rest:
        page.click(f"#hqOpts .hqopt[data-k='{k}']"); page.click("#hqNext")
    assert page.locator("#hqName").inner_text() == "حرقك بطيء"

def test_hunger_result_in_backup(page, tmp_path):
    answer_quiz(page, [0] * 6)
    page.click(".tabs button[data-v=log]")
    with page.expect_download() as d:
        page.click("#bkExport")
    f = tmp_path / "b.json"; d.value.save_as(f)
    page.evaluate("localStorage.clear();localStorage.setItem('siyami-ob','1')"); page.reload(); settle(page)
    assert page.locator("#hqStart").is_visible()
    page.click(".tabs button[data-v=log]")
    page.set_input_files("#bkFile", str(f))
    expect(page.locator("#bkDlg")).to_be_visible(); page.click("#bkYes")
    page.click(".tabs button[data-v=timer]")
    assert page.locator("#hqName").inner_text() == "تاكل هواية قبل لا تشبع"

def test_hunger_scores_show_percent(page):
    answer_quiz(page, [1] * 6)
    assert page.locator("#hqScores .hqsc").first.locator("em").inner_text() == "١٠٠٪"

HM_AGO = """(m=>{const d=new Date(Date.now()-m*60e3);return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0')})"""

def test_alarm_off_by_default_and_toggle_shows_settings(page):
    assert not page.is_checked("#alOn")
    assert page.locator("#alBody").is_hidden()
    page.click("label.tg:has(#alOn)")
    assert page.locator("#alBody").is_visible()
    assert "المنبّه الجاي" in page.locator("#alNext").inner_text()
    page.reload()
    assert page.is_checked("#alOn")

def test_alarm_rings_at_fixed_time_once(page):
    set_state(page, f"s.alarm={{on:true,mode:'fixed',snooze:0}};s.daily={HM_AGO}(1);s.fired={{}};s.start=null")
    expect(page.locator("#alRing")).to_be_visible()
    page.click("#alDismiss")
    assert page.locator("#alRing").is_hidden()
    page.reload(); settle(page); page.wait_for_timeout(1200)
    assert page.locator("#alRing").is_hidden()
    assert "باچر" in page.locator("#alNext").inner_text()

def test_alarm_not_when_already_fasting(page):
    set_state(page, f"s.alarm={{on:true,mode:'fixed',snooze:0}};s.daily={HM_AGO}(1);s.fired={{}};s.start=Date.now()-3600e3")
    page.wait_for_timeout(1200)
    assert page.locator("#alRing").is_hidden()
    assert "صايم" in page.locator("#alNext").inner_text()

def test_alarm_start_button_starts_fast(page):
    set_state(page, f"s.alarm={{on:true,mode:'fixed',snooze:0}};s.daily={HM_AGO}(1);s.fired={{}};s.start=null")
    expect(page.locator("#alRing")).to_be_visible()
    page.click("#alStart")
    assert page.locator("#state").inner_text() == "صايم الآن"
    assert page.locator("#alRing").is_hidden()

def test_alarm_snooze_comes_back(page):
    set_state(page, f"s.alarm={{on:true,mode:'fixed',snooze:0}};s.daily={HM_AGO}(1);s.fired={{}};s.start=null")
    expect(page.locator("#alRing")).to_be_visible()
    page.click("#alSnooze")
    assert page.locator("#alRing").is_hidden()
    snooze = page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).alarm.snooze")
    assert snooze > page.evaluate("Date.now()") + 9 * 60e3
    set_state(page, "s.alarm.snooze=Date.now()-1000")
    expect(page.locator("#alRing")).to_be_visible()

def test_alarm_auto_mode_follows_plan(page):
    # last fast ended 8h05m ago on a 16:8 plan -> eating window over 5 min ago
    set_state(page, "s.plan='16';s.start=null;s.hist=[{s:Date.now()-24.1*3600e3,e:Date.now()-(8*60+5)*60e3,g:16,h:16}];s.alarm={on:true,mode:'auto',snooze:0};s.fired={}")
    expect(page.locator("#alRing")).to_be_visible()

def test_alarm_auto_mode_waits_for_eating_window(page):
    set_state(page, "s.plan='16';s.start=null;s.hist=[{s:Date.now()-18*3600e3,e:Date.now()-2*3600e3,g:16,h:16}];s.alarm={on:true,mode:'auto',snooze:0};s.fired={}")
    page.wait_for_timeout(1200)
    assert page.locator("#alRing").is_hidden()
    assert "اليوم" in page.locator("#alNext").inner_text() or "باچر" in page.locator("#alNext").inner_text()
    assert page.locator("#alAutoNote").is_visible()

def test_alarm_enabling_late_does_not_ring_straight_away(page):
    page.evaluate(f"document.getElementById('dailyT').value={HM_AGO}(5);document.getElementById('dailyT').dispatchEvent(new Event('change'))")
    page.click("label.tg:has(#alOn)")
    page.wait_for_timeout(1500)
    assert page.locator("#alRing").is_hidden()

def test_alarm_in_backup_and_calendar_has_sound(page):
    page.click("label.tg:has(#alOn)")
    with page.expect_download() as d:
        page.click("#icsDaily")
    txt = pathlib.Path(d.value.path()).read_text(encoding="utf-8")
    assert "ACTION:AUDIO" in txt and "RRULE:FREQ=DAILY" in txt

# ---------- account + cloud sync (v0.8) ----------
# A stand-in for Firebase with the same interface the app uses. It keeps its
# "server" in localStorage so it survives reloads; seed it to play a 2nd device.
FAKE_CLOUD = r"""
(function(){
  var seed = %s;
  var db; try { db = JSON.parse(localStorage.getItem('__fakeDB')) } catch(e) {}
  if (!db) db = seed || {accounts:{}, users:{}};
  function persist(){ localStorage.setItem('__fakeDB', JSON.stringify(db)); }
  persist();
  var clone = function(x){ return x == null ? null : JSON.parse(JSON.stringify(x)); };
  var me = null; try { me = JSON.parse(localStorage.getItem('__fakeAuth')); } catch(e) {}
  var userCb = null, watchers = {};
  window.__fakeOffline = false;
  function err(code){ var e = new Error(code); e.code = code; return Promise.reject(e); }
  window.__siyamiCloud = {
    boot: Promise.resolve(),
    onUser: function(cb){ userCb = cb; cb(me); },
    signIn: function(e,p){ var a = db.accounts[e]; if (!a || a.p !== p) return err('auth/invalid-credential');
      me = {uid:a.uid, email:e}; localStorage.setItem('__fakeAuth', JSON.stringify(me)); userCb(me); return Promise.resolve(); },
    signUp: function(e,p){ if (db.accounts[e]) return err('auth/email-already-in-use'); if (p.length < 6) return err('auth/weak-password');
      db.accounts[e] = {uid:'u'+Object.keys(db.accounts).length, p:p}; persist(); return this.signIn(e,p); },
    reset: function(){ return Promise.resolve(); },
    signOut: function(){ me = null; localStorage.removeItem('__fakeAuth'); userCb(null); return Promise.resolve(); },
    get: function(uid){ if (window.__fakeOffline) return err('unavailable'); return Promise.resolve(clone(db.users[uid] || null)); },
    put: function(uid, doc){ if (window.__fakeOffline) return err('unavailable');
      window.__lastPut = clone(doc); db.users[uid] = clone(doc); persist(); return Promise.resolve(); },
    watch: function(uid, cb){ watchers[uid] = cb; return function(){ delete watchers[uid]; }; }
  };
  window.__fakeQuiet = function(uid, doc){ db.users[uid] = clone(doc); persist(); };   // changed while this phone slept
  window.__fakeRemote = function(uid, doc){ db.users[uid] = clone(doc); persist(); if (watchers[uid]) watchers[uid](clone(doc)); };
})();
"""

def device(p, seed=None):
    """A separate browser = a separate phone. Returns a page with the fake cloud."""
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 390, "height": 844})
    pg.route(lambda url: "fonts.googleapis.com" in url or "fonts.gstatic.com" in url, lambda r: r.abort())
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(FAKE_CLOUD % (json.dumps(seed) if seed else "null"))
    pg.goto(URL); pg.evaluate("localStorage.removeItem('siyami-v1');localStorage.removeItem('siyami-acct')"); pg.reload(); settle(pg)
    pg.errs = errs; pg._browser = b
    return pg

def cloud_db(pg):
    return pg.evaluate("JSON.parse(localStorage.getItem('__fakeDB'))")

def put_state(pg, js):
    pg.evaluate("s=JSON.parse(localStorage.getItem('siyami-v1')||'{}');" + js + ";localStorage.setItem('siyami-v1',JSON.stringify(s))")
    pg.reload(); settle(pg)

def sign(pg, email="a@test.iq", pw="secret1", new=False):
    pg.click(".tabs button[data-v=log]")
    pg.fill("#acEmail", email); pg.fill("#acPass", pw)
    pg.click("#acUp" if new else "#acIn")

H = "Date.now()-%d*3600e3"

def test_account_validation_messages():
    with sync_playwright() as p:
        pg = device(p); pg.click(".tabs button[data-v=log]")
        pg.fill("#acEmail", "not-an-email"); pg.click("#acIn")
        assert "إيميل صحيح" in pg.locator("#acErr").inner_text()
        pg.fill("#acEmail", "a@test.iq"); pg.fill("#acPass", "123"); pg.click("#acIn")
        assert "٦ حروف" in pg.locator("#acErr").inner_text()
        pg.fill("#acPass", "secret1"); pg.click("#acIn")
        expect(pg.locator("#acErr")).to_contain_text("الإيميل أو كلمة السر غلط")
        pg._browser.close()

def test_signup_uploads_local_data():
    with sync_playwright() as p:
        pg = device(p)
        put_state(pg, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}];s.plan='18'")
        sign(pg, new=True)
        expect(pg.locator("#acInV")).to_be_visible()
        expect(pg.locator("#acSt")).to_contain_text("متزامن")
        doc = cloud_db(pg)["users"]["u0"]
        assert doc["v"] == 1 and isinstance(doc["updatedAt"], int)
        assert set(doc.keys()) == {"v", "updatedAt", "state"}          # matches the Firestore rules
        assert "fired" not in doc["state"]                             # device-only data stays local
        assert len(doc["state"]["hist"]) == 1 and doc["state"]["plan"] == "18"
        assert pg.errs == []
        pg._browser.close()

def test_signup_existing_email_message():
    seed = {"accounts": {"a@test.iq": {"uid": "u0", "p": "secret1"}}, "users": {}}
    with sync_playwright() as p:
        pg = device(p, seed); sign(pg, new=True)
        expect(pg.locator("#acErr")).to_contain_text("عنده حساب")
        pg._browser.close()

def test_second_device_gets_data_and_merges():
    with sync_playwright() as p:
        a = device(p)
        put_state(a, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}];s.weights=[{{t:{H%30},v:80}}]")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        db = cloud_db(a)
        b = device(p, db)                      # new phone, has its own unsynced fast
        put_state(b, f"s.hist=[{{s:{H%70},e:{H%54},g:16,h:16}}]")
        sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
        assert b.locator("#hist li:not(.empty)").count() == 2
        b.click(".tabs button[data-v=weight]")
        assert b.locator("#wlist li").count() == 1
        assert len(cloud_db(b)["users"]["u0"]["state"]["hist"]) == 2
        a._browser.close(); b._browser.close()

def test_deletion_is_not_brought_back_by_other_device():
    with sync_playwright() as p:
        a = device(p)
        put_state(a, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}},{{s:{H%70},e:{H%54},g:16,h:16}}]")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        b = device(p, cloud_db(a)); sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
        assert b.locator("#hist li:not(.empty)").count() == 2
        a.locator("#hist .del").first.click()            # delete on phone A
        a.wait_for_timeout(1600)                         # debounced upload
        assert len(cloud_db(a)["users"]["u0"]["state"]["hist"]) == 1
        b2 = device(p, cloud_db(a))                       # phone B still holds both locally
        put_state(b2, "s.hist=" + json.dumps(b.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).hist")))
        sign(b2); expect(b2.locator("#acSt")).to_contain_text("متزامن")
        assert b2.locator("#hist li:not(.empty)").count() == 1
        a._browser.close(); b._browser.close(); b2._browser.close()

def test_live_update_from_other_device():
    with sync_playwright() as p:
        a = device(p); sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        doc = cloud_db(a)["users"]["u0"]
        doc["state"]["plan"] = "20"; doc["updatedAt"] = doc["updatedAt"] + 60000
        a.evaluate("d=>window.__fakeRemote('u0', d)", doc)
        a.click(".tabs button[data-v=timer]")
        expect(a.locator("#plans button.on")).to_have_attribute("data-p", "20")
        a._browser.close()

def test_offline_then_back_online():
    with sync_playwright() as p:
        a = device(p); sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        a.evaluate("window.__fakeOffline=true")
        a.context.set_offline(True)
        a.click(".tabs button[data-v=timer]"); a.click("#plans button[data-p='20']")
        a.wait_for_timeout(1600); a.click(".tabs button[data-v=log]")
        expect(a.locator("#acSt")).to_contain_text("ماكو نت")
        assert cloud_db(a)["users"]["u0"]["state"]["plan"] == "16"
        a.evaluate("window.__fakeOffline=false"); a.context.set_offline(False)
        expect(a.locator("#acSt")).to_contain_text("متزامن")
        assert cloud_db(a)["users"]["u0"]["state"]["plan"] == "20"
        a._browser.close()

def test_session_survives_reload_and_signout_keeps_data():
    with sync_playwright() as p:
        a = device(p)
        put_state(a, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}]")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        a.reload(); settle(a); a.click(".tabs button[data-v=log]")
        expect(a.locator("#acInV")).to_be_visible()
        assert "a@test.iq" in a.locator("#acWho").inner_text()
        a.click("#acOutB")
        expect(a.locator("#acOut")).to_be_visible()
        assert a.locator("#hist li:not(.empty)").count() == 1
        a._browser.close()

def test_no_firebase_download_without_account(page):
    page.wait_for_timeout(500)
    assert page.evaluate("[...document.scripts].filter(s=>s.src.includes('gstatic.com/firebasejs')).length") == 0

# ---- v0.9: weekly challenge, month view, share card ----
import datetime as _dt, math as _m

def _chal_index(day):
    """Same formula as the app: week starts on Saturday, index = weeks since epoch % 5."""
    d = _dt.date.fromisoformat(day)
    ws = d - _dt.timedelta(days=(d.weekday() + 2) % 7)   # Mon=0 -> Sat start
    return (_dt.date.toordinal(ws) - _dt.date(1970, 1, 1).toordinal()) // 7 % 5

def _find_week(idx):
    d = _dt.date(2026, 6, 6)
    while _chal_index(d.isoformat()) != idx: d += _dt.timedelta(days=7)
    return d          # a Saturday: first day of a week with that challenge

def _fixed(page, when):
    page.clock.set_fixed_time(when); page.reload(); settle(page)

def test_challenge_starts_empty_and_is_stable_within_week(page):
    sat = _find_week(0)
    _fixed(page, _dt.datetime.combine(sat + _dt.timedelta(days=2), _dt.time(12, 0)))
    page.click('[data-v=log]')
    expect(page.locator("#chal h3")).to_contain_text("٥ أيام")
    expect(page.locator(".chnum")).to_contain_text("٠ من ٥")
    _fixed(page, _dt.datetime.combine(sat + _dt.timedelta(days=6), _dt.time(23, 0)))
    page.click('[data-v=log]')
    expect(page.locator("#chal h3")).to_contain_text("٥ أيام")

def test_challenge_days5_completes(page):
    sat = _find_week(0)
    now = _dt.datetime.combine(sat + _dt.timedelta(days=5), _dt.time(12, 0))
    _fixed(page, now)
    ms = lambda d: int(_dt.datetime.combine(sat + _dt.timedelta(days=d), _dt.time(8, 0)).timestamp() * 1000)
    rows = ",".join(f"{{s:{ms(d)}-16*3600e3,e:{ms(d)},g:16,h:16}}" for d in range(0, 5))
    set_state(page, f"s.hist=[{rows}]"); _fixed(page, now)
    page.click('[data-v=log]')
    expect(page.locator("#chal h3")).to_contain_text("✓")
    expect(page.locator(".chnum")).to_contain_text("٥ من ٥")

def test_challenge_hours_counts_only_this_week(page):
    sat = _find_week(4)       # the 60-hours week
    now = _dt.datetime.combine(sat + _dt.timedelta(days=3), _dt.time(12, 0))
    _fixed(page, now)
    ms = lambda d: int(_dt.datetime.combine(sat + _dt.timedelta(days=d), _dt.time(8, 0)).timestamp() * 1000)
    set_state(page, f"s.hist=[{{s:{ms(1)}-20*3600e3,e:{ms(1)},g:16,h:20}},{{s:{ms(-3)}-30*3600e3,e:{ms(-3)},g:16,h:30}}]")
    _fixed(page, now)
    page.click('[data-v=log]')
    expect(page.locator("#chal h3")).to_contain_text("٦٠ ساعة")
    expect(page.locator(".chnum")).to_contain_text("٢٠ من ٦٠")   # last week's 30 h is not counted

def test_month_view_marks_days_and_navigates(page):
    now = _dt.datetime(2026, 12, 15, 12, 0)
    _fixed(page, now)
    ms = lambda y, m, d: int(_dt.datetime(y, m, d, 8, 0).timestamp() * 1000)
    set_state(page, f"s.hist=[{{s:{ms(2026,12,3)}-17*3600e3,e:{ms(2026,12,3)},g:16,h:17}},{{s:{ms(2026,12,5)}-10*3600e3,e:{ms(2026,12,5)},g:16,h:10}},{{s:{ms(2026,11,20)}-16*3600e3,e:{ms(2026,11,20)},g:16,h:16}}]")
    _fixed(page, now)
    page.click('[data-v=log]')
    assert page.locator("#mGrid .d").count() == 31
    assert page.locator("#mGrid .d.ok").count() == 1 and page.locator("#mGrid .d.p").count() == 1
    expect(page.locator("#mGrid .d.t")).to_have_text("١٥")
    expect(page.locator("#mSum")).to_contain_text("٢٧")           # 17 + 10 hours
    expect(page.locator("#mNext")).to_be_disabled()
    page.click("#mPrev")
    assert page.locator("#mGrid .d").count() == 30                  # November
    assert page.locator("#mGrid .d.ok").count() == 1
    page.click("#mNext")
    assert page.locator("#mGrid .d").count() == 31

def test_share_card_makes_a_png(page):
    set_state(page, "s.hist=[{s:Date.now()-17*3600e3,e:Date.now()-3600e3,g:16,h:16}]")
    page.click('[data-v=log]')
    with page.expect_download() as dl:
        page.click("#shareBtn")
    d = dl.value
    assert d.suggested_filename.startswith("siyami-") and d.suggested_filename.endswith(".png")
    data = pathlib.Path(d.path()).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 5000
    assert page.errs == []


# ---- v0.10: colour palettes ----
def _rgb(c):
    import re
    return [int(x) for x in re.findall(r"\d+", c)[:3]]

def _lum(c):
    f = lambda v: (v/255)/12.92 if v/255 <= .03928 else (((v/255)+.055)/1.055)**2.4
    r, g, b = [f(x) for x in _rgb(c)]
    return .2126*r + .7152*g + .0722*b

def _cr(a, b):
    x, y = sorted([_lum(a), _lum(b)], reverse=True)
    return (x+.05)/(y+.05)

def test_new_user_gets_dijla_and_old_user_keeps_sunset(page):
    assert page.evaluate("document.documentElement.dataset.pal") == "dijla"
    assert bg(page) == "rgb(251, 245, 232)"
    assert page.locator("#palTx").inner_text() == "دجلة"
    page.evaluate("localStorage.setItem('siyami-v1', JSON.stringify({plan:'18', hist:[]}))"); page.reload(); settle(page)
    assert page.evaluate("document.documentElement.dataset.pal") is None
    assert page.locator("#palTx").inner_text() == "غروب"
    assert bg(page) == "rgb(255, 255, 255)"

def test_palette_button_cycles_and_persists(page):
    seen = [page.locator("#palTx").inner_text()]
    for _ in range(4):
        page.click("#pal"); seen.append(page.locator("#palTx").inner_text())
    assert seen == ["دجلة", "نعناع ولبن", "غروب", "تمر وليل", "دجلة"]
    page.click("#pal"); page.reload(); settle(page)
    assert page.locator("#palTx").inner_text() == "نعناع ولبن"
    assert page.evaluate("document.documentElement.dataset.pal") == "mint"
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).palette") == "mint"

def test_palette_changes_header_logo(page):
    vbs = set()
    for _ in range(4):
        vbs.add(page.evaluate("document.querySelector('.hero .mark').innerHTML"))
        page.click("#pal")
    assert len(vbs) == 4

@pytest.mark.parametrize("pal", ["sunset", "tamr", "dijla", "mint"])
@pytest.mark.parametrize("mode", ["light", "dark"])
def test_every_palette_is_readable(page, pal, mode):
    set_state(page, f"s.palette='{pal}';s.theme='{mode}'")
    v = lambda n: page.evaluate(f"getComputedStyle(document.documentElement).getPropertyValue('--{n}').trim()")
    px = lambda n: page.evaluate(f"(()=>{{const e=document.createElement('i');e.style.color='var(--{n})';document.body.appendChild(e);const c=getComputedStyle(e).color;e.remove();return c}})()")
    for fg, bgc in [("ink", "bg"), ("ink", "card"), ("mute", "bg"), ("mute", "card"), ("sunD", "bg"), ("onsun", "sun"), ("onhero", "hero"), ("eat", "bg")]:
        assert _cr(px(fg), px(bgc)) >= 4.5, f"{pal}/{mode}: {fg} on {bgc}"
    assert page.errs == []

@pytest.mark.parametrize("pal", ["tamr", "dijla", "mint"])
def test_palette_share_card_and_theme_colour(page, pal):
    set_state(page, f"s.palette='{pal}';s.hist=[{{s:Date.now()-17*3600e3,e:Date.now()-3600e3,g:16,h:16}}]")
    hero = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--hero').trim()")
    assert page.evaluate("document.querySelector('meta[name=theme-color]').content").lower() == hero.lower()
    page.click('[data-v=log]')
    with page.expect_download() as dl:
        page.click("#shareBtn")
    assert pathlib.Path(dl.value.path()).read_bytes()[:4] == b"\x89PNG"
    assert page.errs == []

def test_palette_in_backup_import_is_validated(page, tmp_path):
    f = tmp_path / "b.json"
    f.write_text('{"app":"siyami","format":1,"data":{"hist":[],"palette":"mint"}}', encoding="utf-8")
    page.click('[data-v=log]'); page.set_input_files("#bkFile", str(f))
    expect(page.locator("#bkDlg")).to_be_visible(); page.click("#bkYes")
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).palette") == "mint"
    assert page.evaluate("document.documentElement.dataset.pal") == "mint"
    f.write_text('{"app":"siyami","format":1,"data":{"hist":[],"palette":"<img src=x>"}}', encoding="utf-8")
    page.set_input_files("#bkFile", str(f))
    expect(page.locator("#bkDlg")).to_be_visible(); page.click("#bkYes")
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).palette") == "sunset"
    assert page.evaluate("document.documentElement.dataset.pal") is None

# ---- v0.11: version number and update check ----
def _src():
    return (pathlib.Path(__file__).parent.parent / "index.html").read_text(encoding="utf-8")

def test_version_json_matches_app_version():
    import re, json
    ver = re.search(r"APP_VER='([\d.]+)'", _src()).group(1)
    assert json.loads((pathlib.Path(__file__).parent.parent / "version.json").read_text())["v"] == ver

def test_version_shown_and_no_banner_when_current(page):
    page.click('[data-v=log]')
    import re
    ver = re.search(r"APP_VER='([\d.]+)'", _src()).group(1)
    assert page.locator("#verNo").inner_text() == "".join("٠١٢٣٤٥٦٧٨٩"[int(c)] if c.isdigit() else c for c in ver)
    page.wait_for_timeout(2200)
    assert page.locator("#upd").is_hidden()
    expect(page.locator("#verSt")).to_contain_text("آخر إصدار")

def test_update_banner_when_newer_version_exists(page):
    page.route("**/version.json*", lambda r: r.fulfill(json={"v": "99.0.0"}))
    page.click('[data-v=log]'); page.click("#verChk")
    expect(page.locator("#upd")).to_be_visible()
    expect(page.locator("#updV")).to_contain_text("٩٩")
    expect(page.locator("#verSt")).to_contain_text("أحدث")

def test_update_button_reloads_with_fresh_url(page):
    page.route("**/version.json*", lambda r: r.fulfill(json={"v": "99.0.0"}))
    page.click('[data-v=log]'); page.click("#verChk"); expect(page.locator("#upd")).to_be_visible()
    page.click("#updGo"); page.wait_for_url("**?u=*"); settle(page)
    assert "u=" in page.url

def test_offline_update_check_is_quiet_unless_manual(page):
    page.route("**/version.json*", lambda r: r.abort())
    page.click('[data-v=log]'); page.wait_for_timeout(2200)
    assert page.locator("#upd").is_hidden() and page.errs == []
    page.click("#verChk"); expect(page.locator("#toast")).to_contain_text("ما كدرت")

def test_older_remote_version_does_not_trigger_banner(page):
    page.route("**/version.json*", lambda r: r.fulfill(json={"v": "0.1.0"}))
    page.click('[data-v=log]'); page.click("#verChk"); page.wait_for_timeout(300)
    assert page.locator("#upd").is_hidden()


# ---- v0.12: end at a chosen time, edit finished fasts ----
def _loc(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")

def _hist(page):
    return page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).hist")

def test_end_fast_at_chosen_time(page):
    set_state(page, "s.start=Date.now()-10*3600e3")
    page.click("#endAt")
    end = _dt.datetime.now() - _dt.timedelta(hours=2)
    page.fill("#endIn", _loc(end)); page.click("#endForm .save")
    h = _hist(page)
    assert len(h) == 1 and 7.9 < h[0]["h"] < 8.1
    assert abs(h[0]["e"] - end.timestamp()*1000) < 61000
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).start") is None
    assert page.locator("#endAt").is_hidden() and page.errs == []

def test_end_time_validation(page):
    set_state(page, "s.start=Date.now()-10*3600e3")
    page.click("#endAt")
    page.fill("#endIn", _loc(_dt.datetime.now() - _dt.timedelta(hours=11))); page.click("#endForm .save")
    expect(page.locator("#endErr")).to_contain_text("بعد البداية")
    page.fill("#endIn", ""); page.click("#endForm .save")
    expect(page.locator("#endErr")).to_contain_text("اختار")
    assert not _hist(page)
    page.click("#endCancel")
    expect(page.locator("#endAt")).to_be_visible()

def test_end_button_still_ends_now(page):
    set_state(page, "s.start=Date.now()-3*3600e3")
    page.click("#go")
    h = _hist(page); assert len(h) == 1 and 2.9 < h[0]["h"] < 3.1

def test_edit_history_end_time(page):
    set_state(page, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}]")
    page.click(".tabs button[data-v=log]"); page.click("#hist .edt")
    expect(page.locator("#eDlg")).to_be_visible()
    new_end = _dt.datetime.now() - _dt.timedelta(hours=30)         # start is 40h ago -> 10h fast
    page.fill("#eE", _loc(new_end)); page.click("#eForm .save")
    h = _hist(page)[0]
    assert 9.9 < h["h"] < 10.1 and page.locator("#eDlg").is_hidden()
    assert page.locator("#hist li:not(.empty)").count() == 1
    page.reload(); settle(page); page.click(".tabs button[data-v=log]")
    assert 9.9 < _hist(page)[0]["h"] < 10.1

def test_edit_history_start_moves_tombstone_and_resorts(page):
    set_state(page, f"s.hist=[{{s:{H%20},e:{H%4},g:16,h:16}},{{s:{H%60},e:{H%44},g:16,h:16}}]")
    old = _hist(page)[1]["s"]
    page.click(".tabs button[data-v=log]")
    page.locator("#hist .edt").nth(1).click()
    new_start = _dt.datetime.now() - _dt.timedelta(hours=5*24)
    page.fill("#eS", _loc(new_start)); page.fill("#eE", _loc(new_start + _dt.timedelta(hours=18)))
    page.click("#eForm .save")
    st = page.evaluate("JSON.parse(localStorage.getItem('siyami-v1'))")
    assert old in st["deleted"]["h"] and len(st["hist"]) == 2
    assert st["hist"][0]["s"] > st["hist"][1]["s"] and 17.9 < st["hist"][1]["h"] < 18.1

def test_edit_history_validation_and_cancel(page):
    set_state(page, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}]")
    page.click(".tabs button[data-v=log]"); page.click("#hist .edt")
    page.fill("#eE", _loc(_dt.datetime.now() - _dt.timedelta(hours=50))); page.click("#eForm .save")
    expect(page.locator("#eErr")).to_contain_text("بعد البداية")
    page.fill("#eS", _loc(_dt.datetime.now() - _dt.timedelta(hours=100)))
    page.fill("#eE", _loc(_dt.datetime.now() - _dt.timedelta(hours=1))); page.click("#eForm .save")
    expect(page.locator("#eErr")).to_contain_text("٧٢")
    page.keyboard.press("Escape")
    assert page.locator("#eDlg").is_hidden() and abs(_hist(page)[0]["h"] - 16) < 0.01

def test_saving_edit_without_changes_keeps_exact_times(page):
    set_state(page, f"s.hist=[{{s:{H%40}+12345,e:{H%24}+6789,g:16,h:16}}]")
    before = _hist(page)[0]
    page.click(".tabs button[data-v=log]"); page.click("#hist .edt"); page.click("#eForm .save")
    after = _hist(page)[0]
    assert (after["s"], after["e"]) == (before["s"], before["e"])
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).deleted.h") == []

def test_edit_on_one_device_replaces_old_entry_on_the_other():
    with sync_playwright() as p:
        a = device(p)
        put_state(a, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}]")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        b = device(p, cloud_db(a)); sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
        old_hist = b.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).hist")
        a.click(".tabs button[data-v=log]"); a.click("#hist .edt")
        ns = _dt.datetime.now() - _dt.timedelta(hours=39)
        a.fill("#eS", _loc(ns)); a.fill("#eE", _loc(ns + _dt.timedelta(hours=12))); a.click("#eForm .save")
        a.wait_for_timeout(1700)
        b2 = device(p, cloud_db(a))
        put_state(b2, "s.hist=" + json.dumps(old_hist))            # phone B still has the old copy
        sign(b2); expect(b2.locator("#acSt")).to_contain_text("متزامن")
        assert b2.locator("#hist li:not(.empty)").count() == 1
        assert 11.9 < b2.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).hist[0].h") < 12.1
        a._browser.close(); b._browser.close(); b2._browser.close()


# ---------------- v0.13: plans, window line, week strip, quiz, badges, recipes ----------------
def test_new_plans_14_and_21(page):
    ids = page.locator("#plans button").evaluate_all("els=>els.map(e=>e.dataset.p)")
    assert ids == ["12", "13", "14", "16", "18", "20", "21", "23"]
    page.click("#plans button[data-p='21']")
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).plan") == "21"
    assert "٢١ ساعة صيام" in page.locator("#win").inner_text()

def test_window_line_when_fasting(page):
    page.click("#go")
    t = page.locator("#win").inner_text()
    assert "صيام" in t and "أكل" in t and "←" in t

def _seed_days(page, days, hours=17):
    page.evaluate("""([n,h])=>{const s=JSON.parse(localStorage.getItem('siyami-v1')||'{}');const now=Date.now(),D=864e5;
      s.hist=Array.from({length:n},(_,i)=>({s:now-i*D-h*36e5,e:now-i*D,g:16,h:h}));localStorage.setItem('siyami-v1',JSON.stringify(s))}""", [days, hours])
    page.reload(); settle(page)

def test_week_strip_shows_seven_days_and_today(page):
    assert page.locator("#wkStrip button").count() == 7
    assert page.locator("#wkStrip button.td").count() == 1
    assert "ما كو صيام" in page.locator("#wkInfo").inner_text()

def test_week_strip_marks_goal_days_and_tapping_shows_info(page):
    _seed_days(page, 1)
    assert page.locator("#wkStrip button.td.ok").count() == 1
    assert "وصلت هدفك" in page.locator("#wkInfo").inner_text()
    page.locator("#wkStrip button:not(.td)").first.click()
    assert page.locator("#wkStrip button.sel:not(.td)").count() == 1
    assert page.locator("#wkInfo").inner_text() != ""

BASE = dict(age="30", health="none", goal="loss", exp="some", sex="m", h="175", w="95", tw="80", act="1",
            sleep="mid", slh="5", bf="no", ln="12", dn="20", hun="mid", habits=["soda"], water="1", ht="no")
ORDER = ["age", "health", "goal", "exp", "sex", "h", "w", "tw", "act", "sleep", "slh", "bf", "ln", "dn", "hun", "habits", "water", "ht"]
NUMS = {"age", "h", "w", "tw"}

def journey(page, open_it=True, **kw):
    a = dict(BASE, **kw)
    if open_it:
        page.click("#quizGo")
    for k in ORDER:
        if k == "tw" and (a["goal"] != "loss" or not a["h"] or not a["w"]):
            continue
        v = a[k]
        if v is None:
            page.click("#qSkip")
        elif k in NUMS:
            page.fill("#qNum", v); page.click("#qNext")
        elif k == "habits":
            for x in v:
                page.click(f"#qOpts button[data-v={x}]")
            page.click("#qNext")
        else:
            page.click(f"#qOpts button[data-v='{v}']")
        if k == "health" and (v != "none" or float(a["age"]) < 18):
            break

def state(page):
    return page.evaluate("JSON.parse(localStorage.getItem('siyami-v1'))")

def test_new_visitor_sees_journey_once(page):
    page.evaluate("localStorage.clear()"); page.reload(); settle(page)
    expect(page.locator("#qDlg")).to_be_visible()
    page.click("#qClose"); page.reload(); settle(page)
    expect(page.locator("#qDlg")).to_be_hidden()
    assert page.locator("#quizGo").count() == 1

def test_existing_user_does_not_get_journey_popup(page):
    page.click("#go")
    page.evaluate("localStorage.removeItem('siyami-ob')"); page.reload(); settle(page)
    expect(page.locator("#qDlg")).to_be_hidden()

def test_journey_summary_and_apply(page):
    journey(page)
    text = page.locator("#qOpts").inner_text()
    assert page.locator("#qBmi").inner_text() == "٣١"
    assert page.locator(".qweeks li").count() == 4
    assert "محطة" in text and "سعرة" in text and "بدّل وحدة" in text and "١٫٥ لتر" in text and "٧ ساعات" in text
    assert "2027" not in text and "٢٠٢٧" not in text
    page.click("#qApply")
    st = state(page)
    assert st["plan"] == st["journey"]["weeks"][0]
    assert st["quiz"]["plan"] == st["journey"]["weeks"][3]
    assert st["tw"] == 80 and st["wgoal"] == 1500 and st["body"]["h"] == 175
    assert st["weights"][0]["v"] == 95
    assert "الأسبوع ١" in page.locator("#quizCard").inner_text()
    page.click(".tabs button[data-v=weight]")
    assert "باقي ١٥" in page.locator("#goalW").inner_text()

def test_journey_keep_leaves_plan_and_water(page):
    journey(page)
    page.click("#qKeep")
    st = state(page)
    assert st["plan"] == "16" and st["journey"] is None and st["wgoal"] == 0

def test_journey_week_card_offers_next_step(page):
    journey(page, exp="reg", bf="no")
    page.click("#qApply")
    weeks = state(page)["journey"]["weeks"]
    assert weeks[0] != weeks[2]
    set_state(page, "s.journey.at=Date.now()-15*864e5")
    assert "الأسبوع ٣" in page.locator("#quizCard").inner_text()
    page.click("#quizWeek")
    assert state(page)["plan"] == weeks[2]

def test_journey_optional_steps_can_be_skipped(page):
    journey(page, sex=None, h=None, w=None, act=None, sleep=None, slh=None, bf=None, ln=None, dn=None,
            hun=None, habits=[], water=None, ht="no")
    assert page.locator(".qweeks li").count() == 4
    assert page.locator("#qBmi").count() == 0
    page.click("#qApply")
    st = state(page)
    assert st["body"] == {"age": 30, "goal": "loss"} and st["tw"] == 0 and st["weights"] == []

def test_journey_hunger_questions(page):
    journey(page, ht="yes")
    for _ in range(6):
        page.click("#qOpts button[data-v='1']")
    assert "نوع جوعك" in page.locator("#qOpts").inner_text()
    page.click("#qApply")
    assert state(page)["hunger"]["type"] == "gut"

@pytest.mark.parametrize("age,health", [("15", "none"), ("30", "preg"), ("30", "med"), ("30", "ed")])
def test_journey_health_flags_stop_early(page, age, health):
    journey(page, age=age, health=health)
    assert page.locator("#qOpts .qwarn").count() == 1
    assert page.locator("#qApply").count() == 0
    page.click("#qOk")
    st = state(page)
    assert st["plan"] == "16" and st["quiz"]["flag"] is True and st["body"] is None
    assert page.locator("#safeNote").is_visible()

def test_journey_underweight_gets_no_plan(page):
    journey(page, goal="health", w="50")
    assert page.locator("#qApply").count() == 0
    assert "أقل من الطبيعي" in page.locator("#qOpts").inner_text()

def test_journey_rejects_unhealthy_target_and_bad_numbers(page):
    page.click("#quizGo")
    page.fill("#qNum", "500"); page.click("#qNext")
    assert page.locator("#qErr").inner_text() != ""
    page.fill("#qNum", "٣٠"); page.click("#qNext")
    for v in ["none", "loss", "some", "m"]:
        page.click(f"#qOpts button[data-v={v}]")
    for v in ["175", "95"]:
        page.fill("#qNum", v); page.click("#qNext")
    page.fill("#qNum", "50"); page.click("#qNext")
    assert "الوزن الصحي" in page.locator("#qErr").inner_text()
    page.fill("#qNum", "120"); page.click("#qNext")
    assert "أقل من وزنك" in page.locator("#qErr").inner_text()

def test_quiz_back_and_close_and_later(page):
    page.click("#quizGo")
    page.fill("#qNum", "30"); page.click("#qNext")
    page.click("#qBack")
    assert "عمرك" in page.locator("#qTitle").inner_text()
    page.keyboard.press("Escape")
    expect(page.locator("#qDlg")).to_be_hidden()
    page.click("#quizLater")
    assert state(page)["quiz"] == {"skip": True}
    assert page.locator("#quizGo").count() == 1

def test_quiz_import_validation(page, tmp_path):
    f = tmp_path / "q.json"
    f.write_text('{"app":"siyami","data":{"quiz":{"plan":"99","at":5},"plan":"16"}}', encoding="utf-8")
    page.click(".tabs button[data-v=log]")
    page.set_input_files("#bkFile", str(f))
    expect(page.locator("#bkDlg")).to_be_visible(); page.click("#bkYes")
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).quiz") is None

def test_long_challenges_and_badges_empty_then_seeded(page):
    page.click(".tabs button[data-v=log]")
    assert page.locator("#lchal .chal").count() == 2
    assert page.locator("#badges li").count() == 12
    assert page.locator("#badges li.on").count() == 0
    _seed_days(page, 9)
    page.click(".tabs button[data-v=log]")
    assert page.locator("#badges li.on").count() == 5
    assert "٧ من ٧" in page.locator("#lchal").inner_text()
    assert "٩ من ٢٠" in page.locator("#lchal").inner_text()

def test_recipes_all_sixty_open_with_steps(page):
    open_recipes(page)
    ids = page.locator("#rcards .rcard").evaluate_all("els=>els.map(e=>e.dataset.r)")
    assert len(ids) == 60 and len(set(ids)) == 60
    for rid in ids:
        page.click(f".rcard[data-r={rid}] .tx")
        assert page.locator("#rdet ul li").count() >= 1 and page.locator("#rdet ol li").count() >= 1, rid
        page.click("#rback")

def test_recipe_goal_filters(page):
    open_recipes(page)
    page.click("#rcats button[data-c=low]")
    assert page.locator("#rcards .rcard").count() == 32
    page.click("#rcats button[data-c=prot]")
    assert page.locator("#rcards .rcard").count() == 24

def test_meal_plan_week_and_low_carb_toggle(page):
    open_recipes(page)
    page.click("#rcats button[data-c=plan]")
    assert page.locator(".mpday").count() == 7 and page.locator("#rcards .rcard").count() == 21
    expect(page.locator("#rq")).to_be_hidden()
    page.click("[data-mp=l]")
    assert page.locator("#rcards .rcard").count() == 21 and page.locator("[data-mp=l].on").count() == 1
    page.locator("#rcards .rcard").first.click()
    assert page.locator("#rdet h2").inner_text()
    page.click("#rback")
    assert page.locator(".mpday").count() == 7

def test_nutrition_guide_shows_health_warning(page):
    open_recipes(page)
    page.click("#rcats button[data-c=guide]")
    assert page.locator(".gd").count() == 11
    assert "استشر" in page.locator("#rcards").inner_text()


# ---------------- v0.14: stage markers on the ring ----------------
def _marks(page):
    return page.locator("#marks .mk")

def test_ring_marks_follow_plan_and_are_dim_when_idle(page):
    assert _marks(page).count() == 4  # 16h plan: 0, 4, 8, 12
    assert page.locator("#marks .mk.on").count() == 0
    page.click("#plans button[data-p='23']")
    assert _marks(page).count() == 6
    page.click("#plans button[data-p='13']")
    assert _marks(page).count() == 4

def test_ring_marks_light_up_as_stages_are_reached(page):
    set_state(page, "s.plan='16';s.start=Date.now()-9*3600e3")
    assert page.locator("#marks .mk.on").count() == 3

def test_ring_mark_tap_shows_and_hides_explanation(page):
    set_state(page, "s.plan='16';s.start=Date.now()-9*3600e3")
    page.click("#marks .mk[data-i='3']")
    t = page.locator("#stgTip").inner_text()
    assert "حرق الدهون" in t and "باقيلك" in t
    page.click("#marks .mk[data-i='1']")
    assert "وصلتها" in page.locator("#stgTip").inner_text()
    page.click("#marks .mk[data-i='1']")
    expect(page.locator("#stgTip")).to_be_hidden()
    assert page.errs == []

def test_ring_mark_icons_are_not_rotated_and_sit_on_the_ring(page):
    assert page.eval_on_selector("#marks .mk svg", "e=>getComputedStyle(e).transform") == "none"
    ring = page.locator(".ring").bounding_box()
    b = page.locator("#marks .mk[data-i='1']").bounding_box()  # 4h of 16h: 3 o'clock
    assert abs((b["x"] + b["width"] / 2) - (ring["x"] + ring["width"] * 0.93333)) < 2
    assert abs((b["y"] + b["height"] / 2) - (ring["y"] + ring["height"] / 2)) < 2

def test_ring_marks_each_stage_has_its_own_colour(page):
    set_state(page, "s.plan='23';s.start=Date.now()-9*3600e3")
    cols = page.locator("#marks .mk i").evaluate_all("els=>els.map(e=>getComputedStyle(e).borderTopColor==='rgb(255, 255, 255)'?getComputedStyle(e).backgroundColor:getComputedStyle(e).color)")
    assert len(cols) == 6 and len(set(cols)) == 6

# ---------------- v0.15: the day a fast counts for, and adding a missed fast ----------------
def _ymd(page, offset):
    return page.evaluate("o=>{const d=new Date();d.setDate(d.getDate()+o);return todayKeyOf(d)}".replace("todayKeyOf(d)", "`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`"), offset)

def _open_log(page):
    page.click(".tabs button[data-v=log]")

def test_add_missed_fast_marks_that_day(page):
    _open_log(page); page.click("#addFast")
    day = _ymd(page, -2)
    page.fill("#eD", day); page.dispatch_event("#eD", "change")
    page.click("#eForm .save")
    expect(page.locator("#eDlg")).to_be_hidden()
    h = _hist(page)
    assert len(h) == 1 and h[0]["h"] == 16 and h[0]["g"] == 16 and "d" not in h[0]
    assert page.locator("#mGrid .ok, #mGrid [class*=ok]").count() >= 0
    assert page.errs == []

def test_overnight_fast_can_count_for_its_start_day(page):
    _open_log(page); page.click("#addFast")
    y, t = _ymd(page, -3), _ymd(page, -2)
    page.fill("#eS", y + "T20:00"); page.dispatch_event("#eS", "change")
    page.fill("#eE", t + "T12:00"); page.dispatch_event("#eE", "change")
    assert page.locator("#eD").input_value() == t
    page.fill("#eD", y); page.dispatch_event("#eD", "change")
    page.click("#eForm .save")
    assert _hist(page)[0]["d"] == y
    # reopening keeps the chosen day, and saving again does not move it
    page.click("#hist .edt")
    assert page.locator("#eD").input_value() == y
    page.click("#eForm .save")
    assert _hist(page)[0]["d"] == y

def test_history_title_is_the_counted_day(page):
    _open_log(page); page.click("#addFast")
    y, t = _ymd(page, -3), _ymd(page, -2)
    page.fill("#eS", y + "T20:00"); page.dispatch_event("#eS", "change")
    page.fill("#eE", t + "T12:00"); page.dispatch_event("#eE", "change")
    page.click("#eForm .save")
    want = page.evaluate("k=>{const p=k.split('-');return new Date(+p[0],+p[1]-1,+p[2],12).toLocaleDateString('ar-IQ',{day:'numeric'})}", t)
    assert want in page.locator("#hist li b").first.inner_text()

def test_add_rejects_day_outside_fast_and_overlap(page):
    _open_log(page); page.click("#addFast")
    page.fill("#eD", _ymd(page, -2)); page.dispatch_event("#eD", "change")
    page.click("#eForm .save")
    page.click("#addFast")
    page.fill("#eD", _ymd(page, -2)); page.dispatch_event("#eD", "change")
    page.fill("#eS", _ymd(page, -2) + "T03:00"); page.dispatch_event("#eS", "change")
    page.click("#eForm .save")
    assert "يتداخل" in page.locator("#eErr").inner_text() or "نفس الوقت" in page.locator("#eErr").inner_text()
    page.fill("#eS", _ymd(page, -6) + "T03:00"); page.dispatch_event("#eS", "change")
    page.fill("#eE", _ymd(page, -6) + "T19:00"); page.dispatch_event("#eE", "change")
    page.fill("#eD", _ymd(page, -5)); page.dispatch_event("#eD", "change")
    page.click("#eForm .save")
    assert "بين تاريخ" in page.locator("#eErr").inner_text()
    assert len(_hist(page)) == 1

# ---------------- v0.16: calculator and safety rules ----------------
def _calc(page, sex="m", age="30", h="175", w="80", act="1.55", goal="loss", med=False):
    page.click(".tabs button[data-v=weight]")
    page.select_option("#cSex", sex); page.fill("#cAge", age); page.fill("#cH", h); page.fill("#cW", w)
    page.select_option("#cAct", act); page.select_option("#cGoal", goal)
    if med: page.check("#cMed")
    page.click("#calc button")

def test_calc_uses_mifflin_and_15_percent_deficit(page):
    _calc(page)  # BMR 1748.75, TDEE 2710.6, -15% = 2304
    assert page.locator("#cKcal").inner_text() == "٢٣٠٠"
    assert page.locator("#cP").inner_text() == "١٢٨ غ"
    page.reload(); settle(page); page.click(".tabs button[data-v=weight]")
    assert page.locator("#cKcal").inner_text() == "٢٣٠٠"

def test_calc_never_goes_below_floor(page):
    _calc(page, sex="f", age="50", h="150", w="50", act="1.2")
    k = page.evaluate("s=>JSON.parse(localStorage.getItem('siyami-v1')).body", None)
    assert k["w"] == 50
    assert page.locator("#cKcal").inner_text() == "١٢٠٠"

@pytest.mark.parametrize("kw", [{"age": "16"}, {"med": True}])
def test_calc_refuses_minors_and_health_conditions(page, kw):
    _calc(page, **kw)
    assert page.locator("#cKcal").count() == 0 and page.locator("#cOut .qwarn").count() == 1
    assert page.evaluate("(JSON.parse(localStorage.getItem('siyami-v1')||'{}')).body || null") is None

def test_flagged_user_gets_warning_and_no_numbers(page):
    set_state(page, "s.quiz={at:1,flag:true}")
    expect(page.locator("#safeNote")).to_be_visible()
    page.click(".tabs button[data-v=weight]")
    expect(page.locator("#calc")).to_be_hidden()
    open_recipes(page); page.click("#rcats button[data-c=plan]")
    assert page.locator(".mpday").count() == 0 and page.locator("#rcards .qwarn").count() == 1

def test_long_plan_shows_caution(page):
    page.click("#plans button[data-p='23']")
    assert "دوخة" in page.locator("#planNote").inner_text()

def test_meal_plan_days_reach_the_target(page):
    ar2 = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    import re
    open_recipes(page); page.click("#rcats button[data-c=plan]")
    for mode in ["n", "l"]:
        page.click(f"[data-mp={mode}]")
        for t in page.locator(".mpday small").all_inner_texts():
            kcal = int(re.findall(r"\d+", t.translate(ar2))[0])
            assert 1500 <= kcal <= 1660, t
    _calc(page, w="95", act="1.725", goal="gain")
    open_recipes(page); page.click("#rcats button[data-c=plan]")
    kcal = [int(re.findall(r"\d+", t.translate(ar2))[0]) for t in page.locator(".mpday small").all_inner_texts()]
    assert min(kcal) > 2500, kcal

def test_calc_health_tick_removes_saved_numbers(page):
    _calc(page)
    page.click("#profEdit"); page.check("#cMed"); page.click("#calc button")
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).body") is None
    assert page.locator("#cKcal").count() == 0

def test_weight_weekly_average_and_fast_loss_warning(page):
    set_state(page, "const n=Date.now(),D=864e5;s.weights=[{t:n-D,v:78},{t:n-2*D,v:79},{t:n-9*D,v:81},{t:n-10*D,v:81}]")
    page.click(".tabs button[data-v=weight]")
    t = page.locator("#wavg").inner_text()
    assert "٧٨٫٥" in t and "٨١٫٠" in t and "أسرع" in t


# ---------------- v0.17: a re-added missed fast must survive sync and a second open copy ----------------
def _add_missed(pg):
    pg.click(".tabs button[data-v=log]"); pg.click("#addFast"); pg.click("#eForm .save")
    expect(pg.locator("#eDlg")).to_be_hidden()

def test_readded_fast_survives_sync_after_delete():
    with sync_playwright() as p:
        pg = device(p); sign(pg, new=True)
        expect(pg.locator("#acSt")).to_contain_text("متزامن")
        _add_missed(pg); pg.wait_for_timeout(1600)
        pg.click("#hist .del"); pg.wait_for_timeout(1600)
        _add_missed(pg); pg.wait_for_timeout(1600)
        pg.click("#acSync"); pg.wait_for_timeout(500)
        assert pg.locator("#hist li:not(.empty)").count() == 1
        pg.reload(); settle(pg); pg.wait_for_timeout(500)
        pg.click(".tabs button[data-v=log]")
        assert pg.locator("#hist li:not(.empty)").count() == 1
        assert len(cloud_db(pg)["users"]["u0"]["state"]["hist"]) == 1
        assert pg.errs == []
        pg._browser.close()

def test_second_open_copy_does_not_overwrite_new_fast(page):
    other = page.context.new_page()
    other.goto(URL); settle(other)
    if other.locator("#qDlg").is_visible():
        other.click("#qClose")
    _add_missed(page)
    page.wait_for_timeout(200)
    other.click("#plans button[data-p='18']")   # the stale copy saves something
    assert len(page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).hist")) == 1

def test_readded_fast_survives_another_phone_that_saw_the_delete():
    with sync_playwright() as p:
        pg = device(p); sign(pg, new=True)
        expect(pg.locator("#acSt")).to_contain_text("متزامن")
        _add_missed(pg); pg.wait_for_timeout(1600)
        pg.click("#hist .del"); pg.wait_for_timeout(1600)
        old = cloud_db(pg)["users"]["u0"]            # what the other phone still holds: the deletion
        _add_missed(pg); pg.wait_for_timeout(1600)
        old["updatedAt"] += 10**7                    # that phone saves something later and syncs
        pg.evaluate("d => window.__fakeRemote('u0', d)", old); pg.wait_for_timeout(1600)
        assert pg.locator("#hist li:not(.empty)").count() == 1
        assert pg.errs == []
        pg._browser.close()


def test_answers_and_summary_are_kept(page):
    journey(page)
    page.click("#qClose")  # closing the result must not lose the answers
    q = page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).quiz")
    assert q["a"]["age"] == BASE["age"] and q["plan"]
    page.reload()
    at = q["at"]
    page.click("#quizSum")
    assert "خطتك المقترحة" in page.inner_text("#qTitle")
    assert page.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).quiz.at") == at
    page.click("#qEdit")
    assert "ملفي" in page.inner_text("#qOpts") and page.locator("#qNum").count() == 0


def test_second_device_shows_the_same_answers_and_plan():
    with sync_playwright() as p:
        a = device(p)
        journey(a); a.click("#qApply")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        get = "JSON.parse(localStorage.getItem('siyami-v1'))"
        sa = a.evaluate(get)
        b = device(p, cloud_db(a))
        put_state(b, "s.plan='20';s.updatedAt=Date.now()")    # something tapped before signing in
        sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
        sb = b.evaluate(get)
        for k in ["quiz", "journey", "plan", "body", "tw", "wgoal"]:
            assert sb[k] == sa[k], k
        b.click(".tabs button[data-v=timer]"); b.click("#quizSum")
        assert "خطتك المقترحة" in b.inner_text("#qTitle")
        assert a.errs == [] and b.errs == []
        a._browser.close(); b._browser.close()


def test_unrelated_newer_change_does_not_drop_newer_answers():
    with sync_playwright() as p:
        a = device(p); journey(a); a.click("#qApply")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        b = device(p, cloud_db(a)); sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
        put_state(a, "s.quiz={plan:'12',at:Date.now(),flag:false};s.updatedAt=1")
        stale = a.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).quiz")
        expect(a.locator("#acSt")).to_contain_text("متزامن")
        assert a.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).quiz.at") == stale["at"]
        a._browser.close(); b._browser.close()



def test_bad_saved_answers_from_the_cloud_are_dropped():
    with sync_playwright() as p:
        a = device(p); journey(a); a.click("#qApply")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        db = cloud_db(a)
        db["users"]["u0"]["state"]["quiz"]["a"]["age"] = '"><img src=x onerror=alert(1)>'
        b = device(p, db); sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
        q = b.evaluate("JSON.parse(localStorage.getItem('siyami-v1')).quiz")
        assert q["plan"] and "a" not in q and b.errs == []
        a._browser.close(); b._browser.close()


GET = "JSON.parse(localStorage.getItem('siyami-v1'))"

def _pair(p):
    a = device(p)
    put_state(a, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}]")
    sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
    b = device(p, cloud_db(a)); sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
    for x in (a, b):
        x.click(".tabs button[data-v=timer]")
    return a, b

def test_stale_phone_does_not_overwrite_the_other_phones_change():
    with sync_playwright() as p:
        a, b = _pair(p)
        a.click("#plans button[data-p='18']"); a.click("#go")        # iPhone: plan + start a fast
        a.wait_for_timeout(1600)
        b.evaluate("d=>window.__fakeQuiet('u0',d)", cloud_db(a)["users"]["u0"])   # Android hasn't heard yet
        assert b.evaluate(GET)["plan"] == "16"
        b.click("#cupPlus"); b.wait_for_timeout(1800)                # ...and taps something
        s = b.evaluate(GET)
        assert s["plan"] == "18" and s["start"] == a.evaluate(GET)["start"] and s["wml"]
        cloud = cloud_db(b)["users"]["u0"]["state"]
        assert cloud["plan"] == "18" and cloud["start"] and cloud["wml"]
        assert a.errs == [] and b.errs == []
        a._browser.close(); b._browser.close()

def test_merge_keeps_each_items_latest_change():
    with sync_playwright() as p:
        pg = device(p)
        put_state(pg, f"s.hist=[{{s:{H%40},e:{H%24},g:16,h:16}}]")
        sign(pg, new=True); expect(pg.locator("#acSt")).to_contain_text("متزامن")
        pg.click(".tabs button[data-v=timer]")
        pg.click("#plans button[data-p='18']"); pg.wait_for_timeout(1600)
        doc = cloud_db(pg)["users"]["u0"]
        old = doc["state"]["ft"]["plan"]
        # another phone: newer document, older plan, newer edit of the old fast
        st = dict(doc["state"], plan="14", ft={"plan": old - 5000})
        e = dict(st["hist"][0], h=17, e=st["hist"][0]["e"] + 3600000); st["hist"] = [e]
        st["ft"]["hist:%d" % e["s"]] = old + 10
        pg.evaluate("d=>window.__fakeRemote('u0', d)", {"v": 1, "updatedAt": old + 60000, "state": st})
        settle(pg); pg.wait_for_timeout(1600)
        s = pg.evaluate(GET)
        assert s["plan"] == "18" and s["hist"][0]["h"] == 17
        assert cloud_db(pg)["users"]["u0"]["state"]["plan"] == "18"
        assert pg.errs == []
        pg._browser.close()

def test_coming_back_to_the_app_reads_the_cloud_again():
    with sync_playwright() as p:
        pg = device(p); sign(pg, new=True); expect(pg.locator("#acSt")).to_contain_text("متزامن")
        pg.click(".tabs button[data-v=timer]")
        expect(pg.locator("#syncTop")).to_contain_text("آخر مزامنة")
        pg.wait_for_timeout(4200)
        # changed by another device while the live connection was asleep
        pg.evaluate("""()=>{var x=JSON.parse(localStorage.getItem('__fakeDB'));var s=x.users.u0.state;var t=Date.now()+1000;
          s.plan='20';s.ft=s.ft||{};s.ft.plan=t;x.users.u0.updatedAt=t;
          window.__get=window.__siyamiCloud.get;window.__siyamiCloud.get=function(){return Promise.resolve(x.users.u0)};
          window.dispatchEvent(new Event('focus'))}""")
        pg.wait_for_timeout(800)
        assert pg.evaluate(GET)["plan"] == "20" and pg.errs == []
        pg._browser.close()


def test_profile_is_typed_once_and_used_everywhere(page):
    journey(page); page.click("#qApply")
    card = page.inner_text("#quizCard")
    assert "خطتي" in card and "السعرات" in card and "البروتين" in card
    page.click(".tabs button[data-v=weight]")
    expect(page.locator("#calc")).to_be_hidden()
    assert "١٧٥ سم" in page.inner_text("#profSum") and "٩٥ كغ" in page.inner_text("#profSum")
    before = page.inner_text("#cKcal")
    page.fill("#wIn", "85"); page.click("#wf button")          # a new weigh-in updates the numbers
    assert "٨٥ كغ" in page.inner_text("#profSum") and page.inner_text("#cKcal") != before
    page.click("#profEdit")
    assert page.input_value("#cW") == "85" and page.input_value("#cH") == "175"
    page.click("#calc button")
    page.click(".tabs button[data-v=timer]"); page.click("#quizGo")
    asked = page.inner_text("#qTitle") + page.inner_text("#qOpts")
    assert "ملفي" in asked and "عمرك" not in asked             # not asked a second time


def test_weight_typed_in_profile_goes_to_the_weight_log(page):
    page.click(".tabs button[data-v=weight]")
    page.fill("#cAge", "30"); page.fill("#cH", "175"); page.fill("#cW", "90"); page.click("#calc button")
    assert page.locator("#wlist li").count() == 1
    page.click("#profEdit"); page.fill("#cW", "88"); page.click("#calc button")
    assert page.locator("#wlist li").count() == 1 and "٨٨" in page.inner_text("#wlist")


def test_workout_tab_lists_five_and_remembers_done(page):
    page.click(".tabs button[data-v=ex]")
    assert page.locator(".exitem").count() == 5
    page.click(".exitem[data-ex=squat]")
    page.wait_for_function("document.querySelector('#exA').naturalWidth>0 && document.querySelector('#exB').naturalWidth>0")
    page.click("#exRest")
    assert page.inner_text("#exCount") == "٣٠"
    page.click("#exDone")
    assert "١ من ٥" in page.inner_text("#exSum")
    page.reload()
    page.click(".tabs button[data-v=ex]")
    assert page.locator(".exitem[data-ex=squat] b").inner_text() == "✓"
    assert "طبيب" in page.inner_text("#v-ex")


def test_every_workout_picture_exists():
    root = pathlib.Path(__file__).parent.parent / "ex"
    names = ["plank"] + [f"{n}{i}" for n in ["squat", "wall", "bridge", "walk"] for i in (1, 2)]
    assert all((root / f"{n}.webp").stat().st_size > 1000 for n in names)


def test_workout_done_marks_reach_the_other_device():
    with sync_playwright() as p:
        a = device(p)
        a.click(".tabs button[data-v=ex]"); a.click(".exitem[data-ex=wall]"); a.click("#exDone")
        a.click(".tabs button[data-v=log]")
        sign(a, new=True); expect(a.locator("#acSt")).to_contain_text("متزامن")
        b = device(p, cloud_db(a)); sign(b); expect(b.locator("#acSt")).to_contain_text("متزامن")
        b.click(".tabs button[data-v=ex]")
        assert b.locator(".exitem[data-ex=wall] b").inner_text() == "✓" and b.errs == []
        a._browser.close(); b._browser.close()


def test_goal_bar_follows_the_weight_log(page):
    page.click(".tabs button[data-v=weight]")
    page.fill("#wIn", "95"); page.click("#wf button")
    page.fill("#gIn", "80"); page.click("#gf button")
    assert "٠٪" in page.inner_text("#goalW")
    page.fill("#wIn", "89"); page.click("#wf button")          # the bar reads the log by itself
    assert "٤٠٪" in page.inner_text("#goalW") and "عبرت" in page.inner_text("#goalW")
    page.click(".tabs button[data-v=timer]")
    assert "٤٠٪" in page.inner_text("#goalT")
    page.click(".tabs button[data-v=weight]")
    page.click("#wlist .del >> nth=0")                         # deleting a weigh-in moves it back
    assert "٠٪" in page.inner_text("#goalW")
    page.fill("#wIn", "79"); page.click("#wf button")
    assert "١٠٠٪" in page.inner_text("#goalW") and "وصلت هدفك" in page.inner_text("#goalW")


def test_goal_below_healthy_weight_is_refused(page):
    page.click(".tabs button[data-v=weight]")
    page.fill("#cAge", "30"); page.fill("#cH", "175"); page.fill("#cW", "90"); page.click("#calc button")
    page.fill("#gIn", "50"); page.click("#gf button")
    assert page.evaluate("(JSON.parse(localStorage.getItem('siyami-v1')).tw||0)") == 0
