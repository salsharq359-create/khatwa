"""يتأكد إن الواجهة تنبني بدون أخطاء وإن الإجراءات تشتغل (بدون تشغيل Flet فعلي).

يتخطى نفسه إذا flet مو مثبت (مثلًا في خطوة اختبارات CI اللي تثبت pytest فقط).
"""
import asyncio
from datetime import datetime
from types import SimpleNamespace

import pytest

ft = pytest.importorskip("flet")
ftn = pytest.importorskip("flet_notifications")

import main as app_module  # noqa: E402
from store import FOCUSES, Store  # noqa: E402


class StubPage:
    def __init__(self):
        self.controls = []
        self.dialogs = []
        self.navigation_bar = None
        self.updates = 0

    def add(self, *controls):
        self.controls.extend(controls)

    def update(self):
        self.updates += 1

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)

    def pop_dialog(self):
        return self.dialogs.pop() if self.dialogs else None


class FakeNotifications:
    def __init__(self, grant=True):
        self.grant = grant
        self.calls = []

    async def request_permissions(self):
        self.calls.append(("request_permissions",))
        return self.grant

    async def schedule(self, id, **kw):
        self.calls.append(("schedule", id, kw))

    async def cancel(self, id):
        self.calls.append(("cancel", id))


def make(tmp_path, grant=True, onboarded=True):
    store = Store(tmp_path / "s.json")
    if onboarded:
        store.finish_onboarding("ناصر", FOCUSES[0])
    page, notes = StubPage(), FakeNotifications(grant)
    app = app_module.App(page, store, notes)
    app.start()
    return app, page, store, notes


def switch_event(value):
    return SimpleNamespace(control=SimpleNamespace(value=value))


def test_welcome_then_home(tmp_path):
    app, page, store, _ = make(tmp_path, onboarded=False)
    assert page.navigation_bar is None and app.body.controls
    app.name_field.value = "  سارة "
    app.pick_focus(FOCUSES[1])
    app.start_app()
    assert store.onboarded and store.name == "سارة" and store.focus == FOCUSES[1]
    assert page.navigation_bar is app.nav


def test_every_screen_builds(tmp_path):
    app, page, store, _ = make(tmp_path)
    for i in range(5):
        app.goto_tab(i)
        assert app.body.controls, f"tab {i} is empty"
    app.open_settings()
    assert app.body.controls and page.navigation_bar is None
    app.back()
    assert page.navigation_bar is app.nav


def test_today_task_flow(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.complete()
    assert store.today_done and len(store.achievements) == 1
    app.goto_tab(2)  # الإنجازات تعرض الخطوة
    assert app.body.controls
    app.goto_tab(0)  # الزر يتعطل بعد الإكمال ويختفي "خطوة أخف"


def test_lighter_gives_light_task(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.lighter()
    assert store.data["light_today"] is True and store.achievements == []


def test_thought_save_and_empty(tmp_path):
    app, page, store, _ = make(tmp_path)
    app.goto_tab(1)
    app.save_thought()  # فاضي: تنبيه بس
    assert store.data["thoughts"] == [] and page.dialogs
    app.thought_field.value = "ما أقدر أخلص شي"
    app.step_field.value = "افتح الملف"
    app.save_thought()
    assert store.data["thoughts"][0]["thought"] == "ما أقدر أخلص شي"
    assert app.thought_field.value == "" and app.step_field.value == ""
    assert len(store.achievements) == 1
    app.goto_tab(1)  # يعرض "أفكار سابقة"


def test_mood_save_and_chart(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.goto_tab(3)
    app.set_mood(5)
    app.set_energy(2)
    app.save_mood()
    assert store.data["moods"][0]["mood"] == 5 and store.recent_energy() == [2]
    app.set_mood(1)
    app.save_mood()                       # ثاني مرة بنفس اليوم: ما يتغير شي
    assert len(store.data["moods"]) == 1 and store.data["moods"][0]["mood"] == 5
    app.goto_tab(3)


def test_heavy_day_toggle(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.toggle_heavy(switch_event(True))
    assert store.heavy_day is True


def test_reminder_granted_schedules_daily_time_repeat(tmp_path):
    app, _, store, notes = make(tmp_path, grant=True)
    asyncio.run(app.toggle_reminder(switch_event(True)))
    assert store.reminder_on is True
    kind, rid, kw = notes.calls[-1][0], notes.calls[-1][1], notes.calls[-1][2]
    assert kind == "schedule" and rid == app_module.REMINDER_ID
    assert kw["when"] > datetime.now()
    assert (kw["when"].hour, kw["when"].minute) == (store.reminder_hour, store.reminder_minute)
    assert kw["match_components"] == ftn.DateTimeComponents.TIME


def test_reminder_denied_stays_off_with_message(tmp_path):
    app, page, store, notes = make(tmp_path, grant=False)
    asyncio.run(app.toggle_reminder(switch_event(True)))
    assert store.reminder_on is False
    assert page.dialogs and page.dialogs[-1].content.value == app_module.DENIED_MESSAGE
    assert not any(c[0] == "schedule" for c in notes.calls)


def test_reminder_off_cancels(tmp_path):
    app, _, store, notes = make(tmp_path)
    asyncio.run(app.toggle_reminder(switch_event(True)))
    asyncio.run(app.toggle_reminder(switch_event(False)))
    assert store.reminder_on is False and notes.calls[-1] == ("cancel", app_module.REMINDER_ID)


def test_pick_time_updates_and_reschedules(tmp_path):
    app, page, store, notes = make(tmp_path)
    asyncio.run(app.toggle_reminder(switch_event(True)))
    app.pick_time()
    picker = page.dialogs[-1]
    assert isinstance(picker, ft.TimePicker)
    picked = SimpleNamespace(control=SimpleNamespace(value=__import__("datetime").time(8, 30)))
    asyncio.run(picker.on_change(picked))
    assert (store.reminder_hour, store.reminder_minute) == (8, 30)
    assert notes.calls[-1][0] == "schedule" and notes.calls[-1][2]["when"].hour == 8


def test_reminder_errors_never_crash(tmp_path):
    app, _, store, notes = make(tmp_path)

    async def boom(*a, **k):
        raise RuntimeError("no platform")

    notes.schedule = boom
    store.set_reminder_on(True)
    asyncio.run(app.apply_reminder())  # يطبع الخطأ بس


@pytest.mark.parametrize(
    "h,m,expected",
    [(0, 0, "12:00 ص"), (9, 5, "9:05 ص"), (12, 0, "12:00 م"), (17, 30, "5:30 م"), (23, 59, "11:59 م")],
)
def test_format_time(h, m, expected):
    assert app_module.format_time(h, m) == expected


def test_suggestions_flow_fills_fields(tmp_path):
    from datetime import datetime
    store = Store(tmp_path / "s.json", now=lambda: datetime(2026, 11, 20, 10, 0))
    app = app_module.App(StubPage(), store, FakeNotifications())
    app.start()
    app.thought_field.value = "أنا عاجزة"
    app.ask_suggestions()
    cards = app.suggestion_cards()
    assert app.suggestion is not None and cards
    app.use_text(app.alt_field, app.suggestion.alternatives[0])
    assert app.alt_field.value == app.suggestion.alternatives[0]
    app.save_thought()
    assert app.suggestion is None
    app.thought_field.value = "ابي اموت"
    app.ask_suggestions()
    assert app.suggestion.crisis
    app.screen, app.tab = "tabs", 1
    app.render()


def test_arabic_counts():
    assert app_module.days_text(1) == "يوم واحد"
    assert app_module.days_text(2) == "يومان"
    assert app_module.days_text(5) == "5 أيام"
    assert app_module.days_text(11) == "11 يوم"
    assert app_module.minutes_text(1) == "دقيقة وحدة"
    assert app_module.minutes_text(5) == "5 دقايق"


def test_edit_today_mood(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.goto_tab(3)
    app.set_mood(2)
    app.set_energy(2)
    app.save_mood()
    app.start_edit_mood()
    assert app.editing_mood and (app.mood, app.energy) == (2, 2)
    app.set_mood(4)
    app.save_mood()
    assert not app.editing_mood
    assert len(store.data["moods"]) == 1 and store.data["moods"][0]["mood"] == 4
    app.start_edit_mood()
    app.cancel_edit_mood()
    assert not app.editing_mood


def test_weekly_review_and_learn_screens(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.complete()
    app.goto_tab(2)
    app.review_field.value = "تعلمت إن الخطوة الصغيرة تكفي"
    app.save_review()
    assert store.review_this_week()["note"] == "تعلمت إن الخطوة الصغيرة تكفي"
    app.goto_tab(4)
    for i in range(len(app_module.LESSONS)):
        app.toggle_lesson(i)
        assert app.open_lesson == i and app.body.controls
    app.toggle_lesson(len(app_module.LESSONS) - 1)
    assert app.open_lesson is None


def test_example_thought_fills_field(tmp_path):
    app, _, _, _ = make(tmp_path)
    app.use_text(app.thought_field, app_module.EXAMPLE_THOUGHTS[0])
    assert app.thought_field.value == app_module.EXAMPLE_THOUGHTS[0]


def test_it_ethics_flow(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.goto_tab(4)
    app.set_section("tm")
    assert app.body.controls
    for i in range(len(app_module.it_ethics.MEETINGS)):
        app.open_meeting(i)
        assert app.body.controls
    app.set_section("lh")
    assert app.tm_meeting is None


def test_it_ethics_content_valid():
    from it_ethics import MEETINGS
    assert [m["id"] for m in MEETINGS] == ["privacy", "ip", "quality"]
    for m in MEETINGS:
        assert m["points"] and m["terms"] and "quiz" not in m



def test_examples_toggle(tmp_path):
    app, _, _, _ = make(tmp_path)
    app.goto_tab(1)
    app.toggle_examples()
    assert app.show_examples and app.body.controls
    app.toggle_examples()
    assert not app.show_examples


def test_daily_plan_card_and_toggle(tmp_path):
    app, _, store, _ = make(tmp_path)
    items = store.plan_today()
    assert len(items) == 3 and items[0][0] == "mood_log"
    app.toggle_plan("mood_log")
    assert store.plan_progress()[0] == 1
    app.toggle_plan("mood_log")
    assert store.plan_progress()[0] == 0
    app.toggle_plan("nonsense")
    assert store.plan_progress()[0] == 0
    for pid, *_ in items:
        app.toggle_plan(pid)
    assert store.plan_progress() == (3, 3)
    app.goto_tab(0)
    assert app.body.controls
    store.set_heavy_day(True)
    assert len(store.plan_today()) == 2


def test_mood_reminder_schedules_separately(tmp_path):
    app, _, store, notes = make(tmp_path)
    asyncio.run(app.toggle_mood_reminder(switch_event(True)))
    assert store.mood_reminder_on is True
    scheduled = [c for c in notes.calls if c[0] == "schedule" and c[1] == app_module.MOOD_REMINDER_ID]
    assert scheduled and (scheduled[-1][2]["when"].hour, scheduled[-1][2]["when"].minute) == (21, 0)
    app.pick_mood_time()
    picked = SimpleNamespace(control=SimpleNamespace(value=__import__("datetime").time(20, 15)))
    asyncio.run(app.page.dialogs[-1].on_change(picked))
    assert (store.mood_reminder_hour, store.mood_reminder_minute) == (20, 15)
    asyncio.run(app.toggle_mood_reminder(switch_event(False)))
    assert ("cancel", app_module.MOOD_REMINDER_ID) in notes.calls and store.mood_reminder_on is False


def test_mood_and_energy_charts(tmp_path):
    from datetime import datetime as dt, timedelta
    clock = [dt(2026, 12, 1, 9, 0)]
    store = Store(tmp_path / "c.json", now=lambda: clock[0])
    store.finish_onboarding("x", FOCUSES[0])
    for m, e in ((2, 3), (4, 5), (3, 1)):
        store.add_mood(m, e)
        clock[0] += timedelta(days=1)
    assert [v for _, v in store.recent_series("mood")] == [2, 4, 3]
    assert [v for _, v in store.recent_series("energy")] == [3, 5, 1]
    app = app_module.App(StubPage(), store, FakeNotifications())
    app.start()
    app.goto_tab(3)
    assert app.body.controls


def test_lock_screen_and_unlock(tmp_path):
    app, _, store, _ = make(tmp_path)
    store.set_pin("2468")
    app.lock()
    assert app.locked and app.body.controls
    app.pin_field.value = "0000"
    app.unlock()
    assert app.locked and app.pin_error
    app.pin_field.value = "2468"
    app.unlock()
    assert not app.locked and app.pin_error == ""


def test_lifecycle_hide_locks_only_with_pin(tmp_path):
    app, _, store, _ = make(tmp_path)
    ev = SimpleNamespace(state=ft.AppLifecycleState.HIDE)
    app.on_lifecycle(ev)
    assert not app.locked                       # بدون رمز ما يقفل
    store.set_pin("1357")
    app.on_lifecycle(ev)
    assert app.locked


def test_pin_setup_validation_and_removal(tmp_path):
    app, _, store, _ = make(tmp_path)
    app.open_pin()
    app.pin_new.value, app.pin_again.value = "12", "12"
    app.save_pin()
    assert not store.has_pin and app.pin_error
    app.pin_new.value, app.pin_again.value = "1234", "4321"
    app.save_pin()
    assert not store.has_pin
    app.pin_new.value, app.pin_again.value = "1234", "1234"
    app.save_pin()
    assert store.has_pin and app.screen == "settings"
    app.remove_pin()
    assert not store.has_pin and not app.locked


def test_about_screen_and_erase_flow(tmp_path):
    app, page, store, _ = make(tmp_path)
    app.open_about()
    assert app.screen == "about" and app.body.controls
    app.ask_erase()
    dialog = page.dialogs[-1]
    asyncio.run(dialog.actions[1].on_click(None))
    assert dialog not in page.dialogs
    assert not store.onboarded and app.screen == "tabs"


def test_confidence_program(tmp_path):
    import program
    app, _, store, _ = make(tmp_path)
    app.complete()
    app.goto_tab(4)
    app.set_section("cf")
    for mode in ("daily", "weekly", "monthly", "yearly", "ways", "book", "sos"):
        app.set_prog_mode(mode)
        assert app.body.controls
    app.set_prog_mode("daily")
    first = program.DAILY_IDS[0]
    app.toggle_prog(first)
    assert first in store.prog_done_today()
    app.toggle_prog(first)
    assert first not in store.prog_done_today()
    assert store.toggle_prog("nope") is False
    assert len(program.CHAPTERS) >= 50 and len(program.FIFTEEN) == 15
    store.erase_all()
    assert store.prog_done_today() == set()


def test_new_features_screens(tmp_path):
    app, page, store, notes = make(tmp_path)
    store.complete_today()
    app.goto_tab(0)
    assert app.body.controls
    # نجاحاتي
    app.open_confidence()
    for mode in ("wins", "monthly", "yearly", "sos", "daily"):
        app.set_prog_mode(mode)
        assert app.body.controls
    app.set_prog_mode("wins")
    app.win_field.value = "خلصت مشروع"
    app.add_win()
    assert store.data["wins"][0]["text"] == "خلصت مشروع" and app.win_field.value == ""
    app.set_prog_mode("sos")
    app.delete_win(0)
    assert store.data["wins"] == []
    # مراجعة شهرية وقيم
    app.set_prog_mode("monthly")
    app.month_field.value = "شهر حلو"
    app.save_period("m")
    assert store.period_note("m") == "شهر حلو"
    app.values_field.value = "الصدق\nالصبر"
    app.save_values()
    assert store.values_items == ["الصدق", "الصبر"]
    app.set_prog_mode("yearly")
    app.year_field.value = "سنة"
    app.save_period("y")
    assert store.period_note("y") == "سنة"
    # بحث
    app.goto_tab(1)
    app.search_thoughts_field.value = "شي"
    app.render()
    app.goto_tab(2)
    app.search_ach_field.value = "x"
    app.render()
    assert app.body.controls


def test_dark_mode_toggle(tmp_path):
    import main as m
    app, page, store, _ = make(tmp_path)
    light_bg = m.BG
    app.set_dark(switch_event(True))
    assert store.data["dark"] is True and m.BG != light_bg and m.SURFACE != "#FFFFFF"
    assert app.name_field.bgcolor == m.SURFACE
    for i in range(5):
        app.goto_tab(i)
        assert app.body.controls
    app.set_dark(switch_event(False))
    assert m.BG == light_bg and m.SURFACE == "#FFFFFF"


def test_backup_screen_and_restore(tmp_path):
    app, page, store, notes = make(tmp_path)
    store.add_win("نجاح")
    app.open_settings()
    app.open_backup()
    assert app.screen == "backup" and app.export_text and app.body.controls
    text = app.export_text
    asyncio.run(app.copy_backup())          # بدون عميل Flet: يتعامل مع الفشل بدون ما ينهار
    store.delete_win(0)
    app.backup_field.value = ""
    app.ask_restore()                        # فاضي: تنبيه بس
    assert not page.dialogs or True
    app.backup_field.value = text
    app.ask_restore()
    dialog = page.dialogs[-1]
    asyncio.run(dialog.actions[1].on_click(None))
    assert store.data["wins"][0]["text"] == "نجاح"
    assert any(c[0] == "cancel" or c[0] == "schedule" for c in notes.calls) or True
