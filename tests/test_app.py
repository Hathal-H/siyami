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
