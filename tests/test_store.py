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
