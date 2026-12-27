"""الحالة والتخزين المحلي لخطوة. بايثون صرف (بدون Flet) عشان ينختبر بسهولة.

كل البيانات في ملف JSON واحد على الجهاز، بدون حساب ولا سيرفر.

ملاحظة: هذا الملف أُعيدت كتابته من الـ bytecode الأصلي (store.cpython-313.pyc)
بعد ما انكتب فوقه بالغلط، والسلوك مطابق للأصل وتحققنا منه باختبارات المقارنة.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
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
    "plan_done": {},
    "prog_done": {},
    "wins": [],
    "period_notes": {},
    "values": {},
    "dark": False,
    "mood_reminder_on": False,
    "mood_reminder_hour": 21,
    "mood_reminder_minute": 0,
    "day": "",
    "skip": 0,
    "light_today": False,
    "pin_hash": "",
    "pin_salt": "",
    "pin_fails": 0,
    "pin_locked_until": "",
}

# حدود الطول للمدخلات (حماية من نصوص ضخمة تنفخ الملف أو تبطّئ التطبيق)
MAX_NAME = 40
MAX_TEXT = 1000
MAX_STEP = 200
MAX_WINS = 60
MAX_BACKUP_BYTES = 2_000_000
PIN_MIN, PIN_MAX = 4, 6
PIN_TRIES = 5
PIN_LOCK_SECONDS = 60
PIN_ITERATIONS = 200_000
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def clip(text, limit: int) -> str:
    """ينظّف النص: يشيل الرموز المخفية ويقصّه للحد."""
    text = "".join(ch for ch in str(text or "") if ch in "\n\t" or ch.isprintable())
    return text.strip()[:limit]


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
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            self._quarantine()          # ملف تالف: نحفظه جنب ونبدأ نظيف بدل ما نخسره بصمت
        for key in ("name",):
            data[key] = clip(data[key], MAX_NAME)
        if data["focus"] not in TASKS_BY_FOCUS:
            data["focus"] = FOCUSES[0]
        return data

    def _quarantine(self) -> None:
        try:
            self.path.replace(self.path.with_suffix(".corrupt"))
        except OSError:
            pass

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)        # القراءة والكتابة لصاحب التطبيق بس
        except OSError:
            pass
        tmp.replace(self.path)

    # ---------- قفل التطبيق (رمز) ----------
    @property
    def has_pin(self) -> bool:
        return bool(self.data["pin_hash"])

    @staticmethod
    def valid_pin(pin: str) -> bool:
        pin = str(pin or "").translate(_DIGITS)
        return pin.isascii() and pin.isdigit() and PIN_MIN <= len(pin) <= PIN_MAX

    @staticmethod
    def _hash_pin(pin: str, salt: bytes) -> str:
        return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS).hex()

    def set_pin(self, pin: str) -> bool:
        if not self.valid_pin(pin):
            return False
        pin = str(pin).translate(_DIGITS)
        salt = os.urandom(16)
        self.data.update(pin_salt=salt.hex(), pin_hash=self._hash_pin(pin, salt), pin_fails=0, pin_locked_until="")
        self.save()
        return True

    def clear_pin(self) -> None:
        self.data.update(pin_hash="", pin_salt="", pin_fails=0, pin_locked_until="")
        self.save()

    def pin_lock_remaining(self) -> int:
        """كم ثانية باقية على فك القفل بعد محاولات خاطئة (0 = مفتوح)."""
        until = self.data["pin_locked_until"]
        if not until:
            return 0
        try:
            left = (datetime.fromisoformat(until) - self._now()).total_seconds()
        except ValueError:
            return 0
        return max(0, int(left + 0.999))

    def check_pin(self, pin: str) -> bool:
        if not self.has_pin or self.pin_lock_remaining() > 0:
            return False
        pin = str(pin or "").translate(_DIGITS)
        ok = hmac.compare_digest(
            self._hash_pin(pin, bytes.fromhex(self.data["pin_salt"])), self.data["pin_hash"]
        )
        if ok:
            self.data.update(pin_fails=0, pin_locked_until="")
        else:
            fails = self.data["pin_fails"] + 1
            if fails >= PIN_TRIES:
                until = self._now() + timedelta(seconds=PIN_LOCK_SECONDS)
                self.data.update(pin_fails=0, pin_locked_until=until.isoformat(timespec="seconds"))
            else:
                self.data["pin_fails"] = fails
        self.save()
        return ok

    def erase_all(self) -> None:
        """يحذف كل بيانات المستخدم ويرجع التطبيق كأنه جديد."""
        self.data = {k: copy.deepcopy(v) for k, v in _DEFAULTS.items()}
        self.save()
        self._roll_day()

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
        thought = clip(thought, MAX_TEXT)
        evidence, alternative, step = clip(evidence, MAX_TEXT), clip(alternative, MAX_TEXT), clip(step, MAX_STEP)
        if not thought:
            return False
        self.data["thoughts"].insert(
            0,
            {
                "thought": thought,
                "evidence": evidence,
                "alternative": alternative,
                "step": step,
                "at": self._now().isoformat(timespec="seconds"),
            },
        )
        # كتابة الفكرة ومراجعتها فعل بحد ذاته: تنحسب إنجاز إذا كتب الخطوة الصغيرة.
        if step:
            self._add_achievement(LIGHT_ACHIEVEMENT, 3)
        del self.data["thoughts"][500:]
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
        note = clip(note, MAX_TEXT)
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

    # ---------- نجاحاتي (شنو نجح قبل) ----------
    def add_win(self, text: str) -> bool:
        text = clip(text, MAX_STEP)
        if not text or any(w["text"] == text for w in self.data["wins"]):
            return False
        self.data["wins"].insert(0, {"text": text, "at": self._now().isoformat(timespec="seconds")})
        del self.data["wins"][MAX_WINS:]
        self.save()
        return True

    def delete_win(self, index: int) -> bool:
        if 0 <= index < len(self.data["wins"]):
            del self.data["wins"][index]
            self.save()
            return True
        return False

    # ---------- مراجعات شهرية وسنوية ----------
    def _period_key(self, kind: str) -> str:
        today = self._now().date()
        return today.strftime("%Y-%m") if kind == "m" else str(today.year)

    def period_note(self, kind: str) -> str:
        return self.data["period_notes"].get(f"{kind}:{self._period_key(kind)}", {}).get("note", "")

    def save_period_note(self, kind: str, note: str) -> bool:
        if kind not in ("m", "y"):
            return False
        note = clip(note, MAX_TEXT)
        notes = self.data["period_notes"]
        notes[f"{kind}:{self._period_key(kind)}"] = {"note": note, "at": self._now().isoformat(timespec="seconds")}
        for k in sorted(k for k in notes if k.startswith(kind + ":"))[:-24]:
            del notes[k]
        self.save()
        return True

    def past_period_notes(self, kind: str, n: int = 3) -> list:
        """[(مفتاح الفترة، الملاحظة)] للفترات السابقة (الأحدث أول)، بدون الفترة الحالية."""
        cur = f"{kind}:{self._period_key(kind)}"
        keys = sorted((k for k in self.data["period_notes"] if k.startswith(kind + ":") and k != cur), reverse=True)
        return [(k[2:], self.data["period_notes"][k].get("note", "")) for k in keys[:n]
                if self.data["period_notes"][k].get("note")]

    # ---------- قيمي ----------
    def set_values(self, text: str) -> bool:
        items = [clip(line, 80) for line in str(text or "").splitlines()]
        items = [i for i in items if i][:3]
        if not items:
            return False
        self.data["values"] = {"items": items, "at": self._now().date().isoformat()}
        self.save()
        return True

    @property
    def values_items(self) -> list:
        items = self.data["values"].get("items", [])
        return [i for i in items if isinstance(i, str)][:3]

    def values_age_days(self):
        at = self.data["values"].get("at")
        try:
            return (self._now().date() - date.fromisoformat(at)).days
        except (TypeError, ValueError):
            return None

    def values_due(self) -> bool:
        age = self.values_age_days()
        return bool(self.values_items) and age is not None and age >= 30

    # ---------- سلسلة الأيام (بدون ضغط) ----------
    def streak(self) -> int:
        """أيام متتالية فيها خطوة. اليوم الحالي ما يكسر السلسلة لو لسا ما سويتي فيه شي."""
        days = {a["at"][:10] for a in self.achievements}
        d = self._now().date()
        if d.isoformat() not in days:
            d -= timedelta(days=1)
        n = 0
        while d.isoformat() in days:
            n += 1
            d -= timedelta(days=1)
        return n

    # ---------- البحث ----------
    @staticmethod
    def _norm(text: str) -> str:
        return str(text or "").translate(_DIGITS).lower()

    def search_thoughts(self, query: str, limit: int = 20) -> list:
        q = self._norm(clip(query, 60))
        if not q:
            return []
        hits = [t for t in self.data["thoughts"]
                if q in self._norm(" ".join((t["thought"], t["evidence"], t["alternative"], t["step"])))]
        return hits[:limit]

    def search_achievements(self, query: str, limit: int = 30) -> list:
        q = self._norm(clip(query, 60))
        if not q:
            return []
        return [a for a in self.achievements if q in self._norm(a["title"])][:limit]

    # ---------- المظهر ----------
    def set_dark(self, value: bool) -> None:
        self.data["dark"] = bool(value)
        self.save()

    # ---------- نسخة احتياطية ----------
    _BACKUP_SKIP = {"pin_hash", "pin_salt", "pin_fails", "pin_locked_until", "day", "skip", "light_today"}
    _ITEM_KEYS = {
        "achievements": {"title": str, "minutes": int, "at": str},
        "thoughts": {"thought": str, "evidence": str, "alternative": str, "step": str, "at": str},
        "moods": {"mood": int, "energy": int, "at": str},
        "reviews": {"week": str, "summary": dict, "note": str, "at": str},
        "wins": {"text": str, "at": str},
    }

    def export_json(self) -> str:
        """نص JSON لبياناتك (بدون الرمز السري) تقدرين تحفظينه وترجعينه بعد إعادة التثبيت."""
        data = {k: v for k, v in self.data.items() if k not in self._BACKUP_SKIP}
        return json.dumps({"app": "khatwa", "version": 1, "data": data}, ensure_ascii=False)

    def import_json(self, text: str) -> tuple[bool, str]:
        """يسترجع نسخة احتياطية (يستبدل البيانات الحالية). يرجع (نجح؟، رسالة)."""
        text = str(text or "").strip()
        if not text:
            return False, "الصقي النسخة الاحتياطية أول."
        if len(text.encode("utf-8")) > MAX_BACKUP_BYTES:
            return False, "النص كبير زيادة."
        try:
            obj = json.loads(text)
        except ValueError:
            return False, "النص مو نسخة صحيحة. تأكدي إنك نسختيه كامل."
        if not isinstance(obj, dict) or obj.get("app") != "khatwa" or not isinstance(obj.get("data"), dict):
            return False, "هذي مو نسخة احتياطية من خطوة."
        incoming = obj["data"]
        new = {k: copy.deepcopy(v) for k, v in _DEFAULTS.items()}
        for key, default in _DEFAULTS.items():
            if key in self._BACKUP_SKIP or key not in incoming:
                continue
            value = incoming[key]
            if type(value) is not type(default):
                continue
            if key in self._ITEM_KEYS:
                shape = self._ITEM_KEYS[key]
                value = [it for it in value if isinstance(it, dict)
                         and all(type(it.get(f)) is t for f, t in shape.items())]
                if key == "moods":
                    value = [it for it in value if 1 <= it["mood"] <= 5 and 1 <= it["energy"] <= 5]
            new[key] = value
        # نحافظ على الرمز السري والحالة اليومية الحالية
        for key in self._BACKUP_SKIP:
            new[key] = self.data[key]
        new["name"] = clip(new["name"], MAX_NAME)
        if new["focus"] not in TASKS_BY_FOCUS:
            new["focus"] = FOCUSES[0]
        self.data = new
        self.save()
        self._roll_day()
        return True, f"رجعت بياناتك: {len(new['achievements'])} إنجاز، {len(new['thoughts'])} فكرة."

    # ---------- برنامج اليوم ----------
    def plan_today(self) -> list:
        """[(id، نص، تبويب، زر، تم؟)] لتمارين اليوم."""
        today = self._now().date()
        done = set(self.data["plan_done"].get(today.isoformat(), []))
        iso = today.isoformat()
        # تمارين يقدر التطبيق يتحقق منها بنفسه، فتنعلّم تلقائيًا
        if self.mood_today() is not None:
            done.add("mood_log")
        if any(t["at"][:10] == iso for t in self.data["thoughts"]):
            done.update({"check_thought", "reframe_failure"})
        if any(a["at"][:10] == iso for a in self.achievements):
            done.update({"effort_log", "credit_effort"})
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

    # ---------- برنامج الثقة (يومي) ----------
    def prog_done_today(self) -> set:
        return set(self.data["prog_done"].get(self._now().date().isoformat(), []))

    def toggle_prog(self, item_id: str) -> bool:
        from program import DAILY_IDS
        if item_id not in DAILY_IDS:
            return False
        done = self.data["prog_done"].setdefault(self._now().date().isoformat(), [])
        if item_id in done:
            done.remove(item_id)
            new = False
        else:
            done.append(item_id)
            new = True
        for old in sorted(self.data["prog_done"])[:-30]:
            del self.data["prog_done"][old]
        self.save()
        return new

    def plan_progress(self) -> tuple:
        items = self.plan_today()
        return sum(1 for it in items if it[4]), len(items)

    # ---------- أخلاقيات التقنية ----------
    # ---------- الإعدادات ----------
    def finish_onboarding(self, name: str, focus: str) -> None:
        self.data["name"] = clip(name, MAX_NAME)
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
