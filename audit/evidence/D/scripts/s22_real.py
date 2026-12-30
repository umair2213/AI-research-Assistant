from common import *
errs=[]
with browser() as c:
    p = open_app(c, errs); time.sleep(1)
    print("exceptions on page:", p.locator('[data-testid="stException"]').count(), "| errors:", errs[:3], "| title:", p.title())
    print("Stop/deploy/menu visible:", p.get_by_role("button", name="Deploy").is_visible(), p.locator('#MainMenu, [data-testid="stMainMenu"]').first.is_visible())
