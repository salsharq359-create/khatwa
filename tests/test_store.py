from datetime import datetime, timedelta

import pytest

from store import FOCUSES, LIGHT_ACHIEVEMENT, Store
from tasks import LIGHT_TASKS, TASKS_BY_FOCUS


class Clock:
    def __init__(self, start=datetime(2026, 11, 12, 15, 0)):
        self.t = start

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    return Store(tmp_path / "s.json", now=clock)


def test_defaults(store):
    assert store.onboarded is False
    assert store.focus == FOCUSES[0]
    assert store.reminder_on is False
    assert store.achievements == []


def test_complete_today_once(store):
    assert not store.today_done
    store.complete_today()
    assert store.today_done
    store.complete_today()  # الضغط مرتين ما يضيف إنجاز ثاني
    assert len(store.achievements) == 1
    assert store.achievements[0]["title"] == store.today_task.title


def test_lighter_gives_light_task_without_penalty(store):
    before = store.today_task
    store.lighter()
    assert store.today_task in LIGHT_TASKS
    assert store.today_task != before
    assert store.achievements == []  # ما فيه عقوبة ولا إنجاز وهمي


def test_heavy_day_uses_light_tasks(store):
    store.set_heavy_day(True)
    assert store.today_task in LIGHT_TASKS


def test_day_rollover_resets_light_and_skip(store, clock):
    store.lighter()
    clock.advance(days=1)
    assert store.today_task in TASKS_BY_FOCUS[store.focus]
    assert store.data["skip"] == 0
    assert store.data["light_today"] is False


def test_task_rotates_by_day(store, clock):
    seen = set()
    for _ in range(7):
        seen.add(store.today_task.title)
        clock.advance(days=1)
    assert len(seen) == 7


def test_week_marks_only_done_days(store, clock):
    store.complete_today()
    clock.advance(days=2)
    store.complete_today()
    week = store.week()
    assert len(week) == 7
    assert week[-1][0] == clock().date() and week[-1][1] is True
    assert week[-3][1] is True
    assert week[-2][1] is False  # اليوم اللي بينهم فاضي، وما نعاقب عليه
    assert store.week_count == 2


def test_thought_requires_text_and_step_counts_as_achievement(store):
    assert store.add_thought("  ", "a", "b", "c") is False
    assert store.add_thought("ما أقدر", "ما خلصت", "أقدر شوي", "افتح الملف") is True
    assert store.data["thoughts"][0]["thought"] == "ما أقدر"
    assert store.achievements[0]["title"] == LIGHT_ACHIEVEMENT


def test_thought_without_step_is_not_achievement(store):
    store.add_thought("فكرة", "", "", "")
    assert store.achievements == []


def test_mood_clamped_and_recent_energy_order(store, clock):
    store.add_mood(9, 0)
    assert store.data["moods"][0]["mood"] == 5
    assert store.data["moods"][0]["energy"] == 1
    for e in (2, 3, 4):
        clock.advance(days=1)
        store.add_mood(3, e)
    assert store.recent_energy() == [1, 2, 3, 4]  # الأقدم أول


def test_mood_only_once_per_day(store, clock):
    assert store.mood_today() is None
    assert store.add_mood(4, 2) is True
    assert store.mood_today()["energy"] == 2
    clock.advance(hours=5)
    assert store.add_mood(1, 1) is False          # نفس اليوم: ما ينحفظ
    assert len(store.data["moods"]) == 1 and store.data["moods"][0]["mood"] == 4
    clock.advance(days=1)
    assert store.mood_today() is None
    assert store.add_mood(2, 3) is True


def test_persistence_roundtrip(tmp_path, clock):
    s1 = Store(tmp_path / "s.json", now=clock)
    s1.finish_onboarding("  ناصر ", "الشغل")
    s1.complete_today()
    s1.set_reminder_on(True)
    s1.set_reminder_time(8, 30)
    s2 = Store(tmp_path / "s.json", now=clock)
    assert s2.name == "ناصر"
    assert s2.focus == "الشغل"
    assert s2.onboarded is True
    assert s2.today_done is True
    assert (s2.reminder_on, s2.reminder_hour, s2.reminder_minute) == (True, 8, 30)


def test_corrupt_file_falls_back_to_defaults(tmp_path, clock):
    p = tmp_path / "s.json"
    p.write_text("{not json", encoding="utf-8")
    s = Store(p, now=clock)
    assert s.onboarded is False


def test_wrong_types_in_file_are_ignored(tmp_path, clock):
    p = tmp_path / "s.json"
    p.write_text('{"focus": "غير موجود", "reminder_hour": "x", "achievements": 5}', encoding="utf-8")
    s = Store(p, now=clock)
    assert s.focus == FOCUSES[0]
    assert s.reminder_hour == 17
    assert s.achievements == []


def test_reminder_time_wraps(store):
    store.set_reminder_time(25, 61)
    assert (store.reminder_hour, store.reminder_minute) == (1, 1)


def test_all_tasks_are_small_and_nonempty():
    pools = list(TASKS_BY_FOCUS.values()) + [LIGHT_TASKS]
    for pool in pools:
        assert pool
        for t in pool:
            assert t.title and t.hint
            assert 1 <= t.minutes <= 5


def test_update_mood_today_and_week_summary(tmp_path):
    from datetime import datetime
    from store import Store
    now = [datetime(2026, 11, 22, 9, 0)]
    s = Store(tmp_path / "s.json", now=lambda: now[0])
    assert s.update_mood_today(3, 3) is False
    s.add_mood(2, 4)
    assert s.update_mood_today(9, 0) is True          # يتقيّد بين 1 و5
    assert s.mood_today()["mood"] == 5 and s.mood_today()["energy"] == 1
    s.complete_today()
    s.add_thought("ما أقدر", "", "", "خطوة")
    w = s.week_summary()
    assert w["active_days"] == 1 and w["thoughts"] == 1 and w["mood_avg"] == 5.0 and w["mood_days"] == 1
    assert s.review_this_week() is None
    s.save_review("  ملاحظة ")
    s.save_review("ملاحظة محدثة")                    # نفس الأسبوع: يتحدث بدون تكرار
    assert len(s.data["reviews"]) == 1 and s.review_this_week()["note"] == "ملاحظة محدثة"
    s2 = Store(tmp_path / "s.json", now=lambda: now[0])  # يبقى بعد إعادة التشغيل
    assert s2.review_this_week()["summary"]["steps"] == w["steps"]


def test_plan_rotates_and_prunes(tmp_path):
    from datetime import datetime, timedelta
    from daily_plan import plan_for
    clock = [datetime(2026, 12, 1, 9, 0)]
    from store import Store
    s = Store(tmp_path / "p.json", now=lambda: clock[0])
    seen = set()
    for _ in range(20):
        ids = [i for i, *_ in s.plan_today()]
        assert len(ids) == len(set(ids)) == 3
        seen.update(ids)
        s.toggle_plan(ids[0])
        clock[0] += timedelta(days=1)
    assert len(seen) >= 8                                   # التمارين تتبدل
    assert len(s.data["plan_done"]) <= 14                   # يحتفظ بآخر 14 يوم
    assert len(plan_for(clock[0].date(), heavy=True)) == 2
    s2 = Store(tmp_path / "p.json", now=lambda: clock[0])
    assert s2.data["plan_done"] == s.data["plan_done"]      # تنحفظ


def test_plan_auto_completes_verifiable_items(tmp_path):
    from datetime import datetime
    from store import Store
    s = Store(tmp_path / "a.json", now=lambda: datetime(2026, 12, 11, 9, 0))
    assert s.plan_progress()[0] == 0
    s.add_mood(3, 3)
    assert dict((i, d) for i, _, _, _, d in s.plan_today())["mood_log"] is True
    assert s.plan_progress()[0] == 1


def make_store(tmp_path, clock):
    from store import Store
    return Store(tmp_path / "sec.json", now=lambda: clock[0])


def test_pin_set_check_and_lockout(tmp_path):
    from datetime import datetime, timedelta
    clock = [datetime(2026, 12, 12, 10, 0)]
    s = make_store(tmp_path, clock)
    assert not s.has_pin and s.set_pin("12") is False and s.set_pin("abcd") is False
    assert s.set_pin("٤٥٦٧")                                  # أرقام عربية تتحول
    assert s.has_pin and "4567" not in (tmp_path / "sec.json").read_text()   # ما ينخزن كما هو
    assert s.check_pin("4567") and not s.check_pin("0000")
    for _ in range(5):
        assert not s.check_pin("1111")
    assert s.pin_lock_remaining() > 0
    assert not s.check_pin("4567")                            # مقفول حتى لو الرمز صح
    clock[0] += timedelta(seconds=61)
    assert s.pin_lock_remaining() == 0 and s.check_pin("4567")
    assert make_store(tmp_path, clock).check_pin("4567")      # يبقى بعد إعادة التشغيل
    s.clear_pin()
    assert not s.has_pin


def test_erase_all_resets_everything(tmp_path):
    from datetime import datetime
    s = make_store(tmp_path, [datetime(2026, 12, 12, 10, 0)])
    s.finish_onboarding("نورة", "الدراسة")
    s.complete_today()
    s.add_thought("فكرة", "", "", "خطوة")
    s.set_pin("1234")
    s.erase_all()
    assert not s.onboarded and s.name == "" and not s.thoughts and not s.achievements and not s.has_pin


def test_corrupt_file_is_quarantined_not_crashing(tmp_path):
    from datetime import datetime
    (tmp_path / "sec.json").write_text("{not json", encoding="utf-8")
    s = make_store(tmp_path, [datetime(2026, 12, 12, 10, 0)])
    assert not s.onboarded
    assert (tmp_path / "sec.corrupt").exists()                # الملف التالف انحفظ جنب


def test_inputs_are_clipped_and_cleaned(tmp_path):
    from datetime import datetime
    s = make_store(tmp_path, [datetime(2026, 12, 12, 10, 0)])
    s.finish_onboarding("ا" * 500, "الدراسة")
    assert len(s.name) == 40
    s.add_thought("x" * 5000 + "\u202e\x00", "e" * 5000, "", "")
    t = s.thoughts[0]
    assert len(t["thought"]) == 1000 and len(t["evidence"]) == 1000 and "\x00" not in t["thought"]
    s.save_review("n" * 5000)
    assert len(s.review_this_week()["note"]) == 1000


def test_data_file_permissions_private(tmp_path):
    import os, stat
    from datetime import datetime
    s = make_store(tmp_path, [datetime(2026, 12, 12, 10, 0)])
    s.save()
    if os.name == "posix":
        assert stat.S_IMODE(os.stat(tmp_path / "sec.json").st_mode) == 0o600


def test_wins(store):
    assert store.add_win("  خلصت مشروع رغم الضغط ")
    assert not store.add_win("خلصت مشروع رغم الضغط")   # مكرر
    assert not store.add_win("   ")
    assert store.data["wins"][0]["text"] == "خلصت مشروع رغم الضغط"
    assert store.delete_win(0) and not store.delete_win(5)
    for i in range(70):
        store.add_win(f"نجاح {i}")
    assert len(store.data["wins"]) == 60


def test_period_notes_and_values(store, clock):
    assert store.period_note("m") == ""
    assert store.save_period_note("m", "تعلمت الصبر")
    assert store.period_note("m") == "تعلمت الصبر"
    assert not store.save_period_note("x", "؟")
    clock.advance(days=40)
    assert store.period_note("m") == ""
    assert store.past_period_notes("m") == [("2026-11", "تعلمت الصبر")]
    assert not store.set_values("  \n ")
    assert store.set_values("الصدق\nالصبر\nالتعلم\nرابعة تنقص")
    assert store.values_items == ["الصدق", "الصبر", "التعلم"]
    assert not store.values_due()
    clock.advance(days=31)
    assert store.values_due()


def test_streak_is_gentle(store, clock):
    assert store.streak() == 0
    store.complete_today()
    assert store.streak() == 1
    clock.advance(days=1)
    assert store.streak() == 1          # اليوم لسا ما سويتي فيه شي: ما انكسرت
    store.complete_today()
    assert store.streak() == 2
    clock.advance(days=3)
    assert store.streak() == 0


def test_search(store):
    store.add_thought("ما أقدر أخلص شي", "", "أقدر أبدأ بشوي", "افتح الملف")
    store.add_thought("أنا فاشلة", "", "", "")
    assert len(store.search_thoughts("فاشلة")) == 1
    assert store.search_thoughts("") == []
    assert len(store.search_achievements("فكرة")) == 1


def test_backup_roundtrip_and_validation(tmp_path, clock):
    a = Store(tmp_path / "a.json", now=clock)
    a.finish_onboarding("سارة", FOCUSES[1])
    a.complete_today()
    a.add_win("نجاح")
    a.set_dark(True)
    a.set_pin("1234")
    text = a.export_json()
    assert "pin_hash" not in text and "1234" not in text
    b = Store(tmp_path / "b.json", now=clock)
    ok, msg = b.import_json(text)
    assert ok and b.name == "سارة" and b.focus == FOCUSES[1]
    assert len(b.achievements) == 1 and b.data["wins"][0]["text"] == "نجاح" and b.data["dark"] is True
    assert not b.has_pin                              # الرمز ما ينتقل
    assert not b.import_json("")[0]
    assert not b.import_json("not json")[0]
    assert not b.import_json('{"app": "other", "data": {}}')[0]
    bad = '{"app":"khatwa","version":1,"data":{"achievements":[{"title":1}],"moods":[{"mood":9,"energy":1,"at":"2026-01-01"}],"name":5}}'
    ok, _ = b.import_json(bad)
    assert ok and b.achievements == [] and b.data["moods"] == []
    assert not b.import_json("x" * 2_100_000)[0]
