"""الحالة والتخزين المحلي لخطوة. بايثون صرف (بدون Flet) عشان ينختبر بسهولة.

كل البيانات في ملف JSON واحد على الجهاز، بدون حساب ولا سيرفر.

ملاحظة: هذا الملف أُعيدت كتابته من الـ bytecode الأصلي (store.cpython-313.pyc)
بعد ما انكتب فوقه بالغلط، والسلوك مطابق للأصل وتحققنا منه باختبارات المقارنة.
"""
from __future__ import annotations

import copy
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

from daily_plan import ALL_IDS, plan_for
from tasks import LIGHT_TASKS, TASKS_BY_FOCUS, StepTask  # noqa: F401

FOCUSES = ["الدراسة", "الشغل", "الحياة بشكل عام"]
LIGHT_ACHIEVEMENT = "كتبت فكرة وراجعتها بواقعية"

_DEFAULTS: dict = {
    "name": "",
    "focus": FOCUSES[0],
    "onboarded": False,
    "heavy_day": False,
    "reminder_on": False,
    "reminder_hour": 17,
    "reminder_minute": 0,
    "achievements": [],
    "thoughts": [],
    "moods": [],
    "reviews": [],
    "tm_scores": {},
    "plan_done": {},
    "mood_reminder_on": False,
    "mood_reminder_hour": 21,
    "mood_reminder_minute": 0,
    "day": "",
    "skip": 0,
    "light_today": False,
}


def default_path() -> Path:
    # على الموبايل Flet يعطينا مجلد دائم في FLET_APP_STORAGE_DATA
    base = os.getenv("FLET_APP_STORAGE_DATA")
    folder = Path(base) if base else Path.home() / ".khatwa"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "khatwa.json"


class Store:
    def __init__(self, path: Path | None = None, now: Callable[[], datetime] = datetime.now):
        self.path = Path(path) if path else default_path()
        self._now = now
        self.data = self._load()
        self._roll_day()

    def __getattr__(self, key):
        # name / focus / onboarded / heavy_day / reminder_* ... تنقرأ مباشرة من data
        try:
            return self.__dict__["data"][key]
        except KeyError:
            raise AttributeError(key) from None

    # ---------- التخزين ----------
    def _load(self) -> dict:
        data = {k: copy.deepcopy(v) for k, v in _DEFAULTS.items()}
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for key in _DEFAULTS:
                    # نقبل القيمة بس إذا نوعها نفس نوع الافتراضي (ملف تالف ما يكسر التطبيق)
                    if key in loaded and type(loaded[key]) is type(_DEFAULTS[key]):
                        data[key] = loaded[key]
        except (OSError, ValueError):
            pass
        if data["focus"] not in TASKS_BY_FOCUS:
            data["focus"] = FOCUSES[0]
        return data

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def _roll_day(self) -> None:
        today = self._now().date().isoformat()
        if self.data["day"] != today:
            self.data.update(day=today, skip=0, light_today=False)
            self.save()

    # ---------- الإنجازات ----------
    @property
    def achievements(self) -> list:
        return self.data["achievements"]

    # ---------- خطوة اليوم ----------
    @property
    def today_task(self) -> StepTask:
        self._roll_day()
        if self.data["heavy_day"] or self.data["light_today"]:
            pool = LIGHT_TASKS
        else:
            pool = TASKS_BY_FOCUS[self.data["focus"]]
        now = self._now()
        day_of_year = (now.date() - date(now.year, 1, 1)).days
        return pool[(day_of_year + self.data["skip"]) % len(pool)]

    @property
    def today_done(self) -> bool:
        title = self.today_task.title
        today = self._now().date().isoformat()
        return any(a["title"] == title and a["at"][:10] == today for a in self.achievements)

    def complete_today(self) -> None:
        if self.today_done:
            return
        task = self.today_task
        self._add_achievement(task.title, task.minutes)
        self.save()

    def lighter(self) -> None:
        """"مو اليوم؟ خذ خطوة أخف": مهمة أسهل بدون لوم ولا إنجاز وهمي."""
        self.data["light_today"] = True
        self.data["skip"] += 1
        self.save()

    def _add_achievement(self, title: str, minutes: int) -> None:
        self.achievements.insert(
            0, {"title": title, "minutes": minutes, "at": self._now().isoformat(timespec="seconds")}
        )

    # ---------- الأسبوع ----------
    def week(self) -> list[tuple[date, bool]]:
        """آخر ٧ أيام (الأقدم أول، اليوم آخر واحد): هل فيه إنجاز؟"""
        today = self._now().date()
        done_days = {a["at"][:10] for a in self.achievements}
        days = [today - timedelta(days=6 - i) for i in range(7)]
        return [(d, d.isoformat() in done_days) for d in days]

    @property
    def week_count(self) -> int:
        return sum(1 for _, done in self.week() if done)

    # ---------- الأفكار ----------
    def add_thought(self, thought: str, evidence: str, alternative: str, step: str) -> bool:
        thought = thought.strip()
        if not thought:
            return False
        self.data["thoughts"].insert(
            0,
            {
                "thought": thought,
                "evidence": evidence.strip(),
                "alternative": alternative.strip(),
                "step": step.strip(),
                "at": self._now().isoformat(timespec="seconds"),
            },
        )
        # كتابة الفكرة ومراجعتها فعل بحد ذاته: تنحسب إنجاز إذا كتب الخطوة الصغيرة.
        if step.strip():
            self._add_achievement(LIGHT_ACHIEVEMENT, 3)
        self.save()
        return True

    # ---------- المزاج ----------
    def mood_today(self):
        """تسجيل اليوم (مزاج وطاقة) إذا انحفظ، وإلا None."""
        today = self._now().date().isoformat()
        for m in self.data["moods"]:
            if m["at"][:10] == today:
                return m
        return None

    def add_mood(self, mood: int, energy: int) -> bool:
        """يحفظ تسجيل واحد بس باليوم. يرجع False إذا اليوم انسجّل قبل."""
        if self.mood_today() is not None:
            return False
        mood = min(5, max(1, int(mood)))
        energy = min(5, max(1, int(energy)))
        self.data["moods"].insert(
            0, {"mood": mood, "energy": energy, "at": self._now().isoformat(timespec="seconds")}
        )
        self.save()
        return True

    def update_mood_today(self, mood: int, energy: int) -> bool:
        """يعدّل تسجيل اليوم (إذا موجود). يرجع False إذا ما فيه تسجيل اليوم."""
        entry = self.mood_today()
        if entry is None:
            return False
        entry["mood"] = min(5, max(1, int(mood)))
        entry["energy"] = min(5, max(1, int(energy)))
        self.save()
        return True

    def recent_series(self, key: str, n: int = 7) -> list:
        """آخر n تسجيلات لمفتاح (mood/energy): [(تاريخ ISO، قيمة)] الأقدم أول."""
        last = self.data["moods"][:n]
        return [(m["at"][:10], m[key]) for m in reversed(last)]

    def recent_energy(self) -> list[int]:
        """آخر ٧ قيم للطاقة (الأقدم أول)."""
        last = self.data["moods"][:7]
        return [m["energy"] for m in reversed(last)]

    # ---------- مراجعة الأسبوع ----------
    def week_summary(self) -> dict:
        """ملخص آخر ٧ أيام من البيانات المحفوظة (ما يخزّن شي، يحسبه كل مرة)."""
        today = self._now().date()
        start = (today - timedelta(days=6)).isoformat()
        moods = [m for m in self.data["moods"] if m["at"][:10] >= start]
        thoughts = [t for t in self.data["thoughts"] if t["at"][:10] >= start]
        steps = [a for a in self.achievements if a["at"][:10] >= start]

        def avg(key):
            return round(sum(m[key] for m in moods) / len(moods), 1) if moods else None

        best = max(moods, key=lambda m: (m["energy"], m["at"]), default=None)
        return {
            "week": f"{today.isocalendar()[0]}-W{today.isocalendar()[1]:02d}",
            "active_days": self.week_count,
            "steps": len(steps),
            "minutes": sum(a["minutes"] for a in steps),
            "thoughts": len(thoughts),
            "mood_days": len(moods),
            "mood_avg": avg("mood"),
            "energy_avg": avg("energy"),
            "best_energy_day": best["at"][:10] if best else None,
        }

    def review_this_week(self):
        week = self.week_summary()["week"]
        for r in self.data["reviews"]:
            if r["week"] == week:
                return r
        return None

    def save_review(self, note: str) -> bool:
        """يحفظ مراجعة الأسبوع (مع لقطة من الأرقام). إذا انحفظت قبل، تتحدّث الملاحظة."""
        summary = self.week_summary()
        note = note.strip()
        existing = self.review_this_week()
        if existing is not None:
            existing.update(summary=summary, note=note, at=self._now().isoformat(timespec="seconds"))
        else:
            self.data["reviews"].insert(
                0, {"week": summary["week"], "summary": summary, "note": note,
                    "at": self._now().isoformat(timespec="seconds")}
            )
        del self.data["reviews"][26:]  # نحتفظ بآخر نص سنة
        self.save()
        return True

    # ---------- برنامج اليوم ----------
    def plan_today(self) -> list:
        """[(id، نص، تبويب، زر، تم؟)] لتمارين اليوم."""
        today = self._now().date()
        done = set(self.data["plan_done"].get(today.isoformat(), []))
        return [(i, text, tab, btn, i in done) for i, text, tab, btn in plan_for(today, self.data["heavy_day"])]

    def toggle_plan(self, plan_id: str) -> bool:
        """يقلب حالة التمرين. يرجع الحالة الجديدة، أو False لو الـid مو معروف."""
        if plan_id not in ALL_IDS:
            return False
        key = self._now().date().isoformat()
        done = self.data["plan_done"].setdefault(key, [])
        if plan_id in done:
            done.remove(plan_id)
            new = False
        else:
            done.append(plan_id)
            new = True
        for old in sorted(self.data["plan_done"])[:-14]:   # نحتفظ بآخر 14 يوم
            del self.data["plan_done"][old]
        self.save()
        return new

    def plan_progress(self) -> tuple:
        items = self.plan_today()
        return sum(1 for it in items if it[4]), len(items)

    # ---------- أخلاقيات التقنية ----------
    def tm_best(self, meeting: int):
        """أفضل نتيجة لاختبار اللقاء: (صح، المجموع) أو None."""
        v = self.data["tm_scores"].get(str(meeting))
        return tuple(v) if v else None

    def tm_record(self, meeting: int, correct: int, total: int) -> None:
        old = self.tm_best(meeting)
        if old is None or correct > old[0]:
            self.data["tm_scores"][str(meeting)] = [int(correct), int(total)]
            self.save()

    # ---------- الإعدادات ----------
    def finish_onboarding(self, name: str, focus: str) -> None:
        self.data["name"] = name.strip()
        self.data["focus"] = focus if focus in TASKS_BY_FOCUS else FOCUSES[0]
        self.data["onboarded"] = True
        self.save()

    def set_heavy_day(self, value: bool) -> None:
        self.data["heavy_day"] = bool(value)
        self.save()

    def set_reminder_on(self, value: bool) -> None:
        self.data["reminder_on"] = bool(value)
        self.save()

    def set_mood_reminder_on(self, value: bool) -> None:
        self.data["mood_reminder_on"] = bool(value)
        self.save()

    def set_mood_reminder_time(self, hour: int, minute: int) -> None:
        self.data["mood_reminder_hour"] = int(hour) % 24
        self.data["mood_reminder_minute"] = int(minute) % 60
        self.save()

    def set_reminder_time(self, hour: int, minute: int) -> None:
        self.data["reminder_hour"] = int(hour) % 24
        self.data["reminder_minute"] = int(minute) % 60
        self.save()
