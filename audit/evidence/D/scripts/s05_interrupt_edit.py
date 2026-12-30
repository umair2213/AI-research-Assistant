"""What happens to an in-flight chat edit when the user does something else."""
from common import *
NEW = BASE + "\n\nNEWLINE-FROM-EDIT"
OTHER = {"topic": "Other topic", "report": "# Other report", "log": [], "ts": "Jan 02 · 10:00", "chat": [], "versions": []}
def seeded_item(): return [h for h in history() if h["topic"] == "Seed topic"][0]
def run(name, action):
    reset_fake(); seed([OTHER])
    with browser() as c:
        p = open_app(c); open_chat(p)
        script([dict(edit_reply(NEW, "Added the line."), sleep=6)])
        chat(p, "Add a line", wait=False); time.sleep(2.0)
        st_btn = {n: p.get_by_role("button", name=n).first.is_enabled() for n in ("Download report (.md)", "Delete all chats", "Other topic")}
        action(p); time.sleep(8); idle(p)
        item = seeded_item() if history() else None
        print(f"== {name}\n   buttons enabled during edit: {st_btn}")
        print("   LLM calls:", len(chat_calls()), "| history saved edit:", bool(item) and "NEWLINE-FROM-EDIT" in item["report"], "| history chat msgs:", item and len(item["chat"]))
        print("   on screen: new line shown:", "NEWLINE-FROM-EDIT" in report_box(p), "| thread:", [t.split("\n")[-1] for t in thread(p)])
        shot(p, "10_" + name)
run("download_click", lambda p: p.get_by_role("button", name="Download report (.md)").click())
run("expand_manual", lambda p: p.get_by_text("Edit manually").click())
run("open_other_chat", lambda p: p.get_by_role("button", name="Other topic").click())
run("press_r_key", lambda p: (p.locator("h1").first.click(), p.keyboard.press("r")))
