"""Regression tests for Siyami. Run: pip install pytest playwright && playwright install chromium && pytest tests"""
import pathlib, pytest
from playwright.sync_api import sync_playwright

URL = (pathlib.Path(__file__).parent.parent / "index.html").resolve().as_uri()

@pytest.fixture
def page():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 390, "height": 844})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(URL)
        pg.evaluate("localStorage.clear()"); pg.reload()
        pg.errs = errs
        yield pg
        b.close()

def test_loads_without_errors(page):
    assert page.locator("#go").inner_text() == "ابدأ الصيام"
    assert page.errs == []

def test_five_plans_default_16(page):
    assert page.locator("#plans button").count() == 5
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
    assert page.locator("#rcards .rcard").count() == 12

def test_recipes_filter_by_category(page):
    open_recipes(page)
    page.click("#rcats button[data-c=snack]")
    assert page.locator("#rcards .rcard").count() == 2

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
    assert page.locator("#rcards .rcard").count() == 12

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
        assert (root / href).exists(), href
    assert page.locator(".hero .brand .mark").count() == 1
    assert page.locator(".hero h1").inner_text().strip() == "صيامي"

def set_state(page, js):
    page.evaluate("s=JSON.parse(localStorage.getItem('siyami-v1')||'{}');" + js + ";localStorage.setItem('siyami-v1',JSON.stringify(s))")
    page.reload()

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
    page.fill("#dailyT", "19:30")
    with page.expect_download() as d:
        page.click("#icsDaily")
    txt = pathlib.Path(d.value.path()).read_text(encoding="utf-8")
    assert "RRULE:FREQ=DAILY" in txt and "T193000" in txt
