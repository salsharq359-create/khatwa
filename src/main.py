"""خطوة: واجهة Flet 1.x مع تذكير يومي (flet-notifications).

ملاحظة: هذا الملف أُعيدت كتابته بعد ما انكتب فوق الأصل بالغلط. المنطق (store.py) مطابق للأصل،
والواجهة نفس الشاشات والألوان والنصوص، لكن الكود نفسه كتابة جديدة مو نسخة حرفية.
"""
from datetime import datetime, time, timedelta

import flet as ft
import flet_notifications as ftn

from store import FOCUSES, Store
import it_ethics
import legal
from learn import LESSONS, SOURCE_NOTE
from thoughts_ai import EXAMPLE_THOUGHTS, suggest

BG = "#F6F3EE"
INK = "#1F2A28"
MUTED = "#5B6663"
GREEN = "#2B7363"
DARK_GREEN = "#1F4F44"
MINT = "#E3F0EB"
LINE = "#E6E0D6"
DOT_OFF = "#ECE7DE"
WHITE = "#FFFFFF"
SOFT = "#DCEDE8"
SUB = "#3F514C"
FIELD_BORDER = "#CFC8BB"
BAR = "#5E9F8E"
DEEP = "#1F4F44"       # أخضر غامق ثابت (نص فوق الأبيض)
SURFACE = "#FFFFFF"    # خلفية البطاقات والحقول (تتغير بالوضع الليلي)

_LIGHT = dict(BG="#F6F3EE", INK="#1F2A28", MUTED="#5B6663", DARK_GREEN="#1F4F44", MINT="#E3F0EB",
              LINE="#E6E0D6", DOT_OFF="#ECE7DE", SURFACE="#FFFFFF", SUB="#3F514C")
_DARK = dict(BG="#121A18", INK="#ECF2EF", MUTED="#A3B5AF", DARK_GREEN="#9FD8C8", MINT="#1E3832",
             LINE="#2C3E39", DOT_OFF="#2A3A36", SURFACE="#1B2825", SUB="#C5D5CF")


def apply_theme(dark: bool) -> None:
    """يبدّل ألوان الواجهة (الدوال تقرأ هالمتغيرات وقت الرسم)."""
    globals().update(_DARK if dark else _LIGHT)

REMINDER_ID = 1
REMINDER_TITLE = "خطوة اليوم"
REMINDER_BODY = "برنامج اليوم جاهز: خطوة صغيرة وتمارين خفيفة. دقايق معدودة بس."
MOOD_REMINDER_ID = 2
MOOD_REMINDER_TITLE = "مزاجك وطاقتك"
MOOD_REMINDER_BODY = "سجّلي مزاجك وطاقتك اليوم، ثواني بس."
DENIED_MESSAGE = "الإشعارات مقفلة. فعّلها من إعدادات الجهاز لو تبي التذكير."

# الاثنين = 0 ... الأحد = 6
WEEKDAY_LETTER = dict(zip(range(7), ["ن", "ث", "ر", "خ", "ج", "س", "ح"]))
W500, W600, W700 = ft.FontWeight.W_500, ft.FontWeight.W_600, ft.FontWeight.W_700
TABS = ["اليوم", "أفكار", "إنجازات", "مزاج", "تعلّم"]


def count_label(n: int, one: str, two: str, few: str, many: str) -> str:
    """عدد مع معدوده بالعربي: 1 يوم، 2 يومان، 3-10 أيام، 11+ يوم."""
    if n == 1:
        return one
    if n == 2:
        return two
    return f"{n} {few if 3 <= n <= 10 else many}"


def days_text(n: int) -> str:
    return count_label(n, "يوم واحد", "يومان", "أيام", "يوم")


def minutes_text(n: int) -> str:
    return count_label(n, "دقيقة وحدة", "دقيقتين", "دقايق", "دقيقة")


def format_time(hour: int, minute: int) -> str:
    h12 = hour % 12 or 12
    return f"{h12}:{minute:02d} {'ص' if hour < 12 else 'م'}"


def label(value, size=16, weight=None, color=INK, **kw):
    return ft.Text(value, size=size, weight=weight, color=color, **kw)


def card(content, bgcolor=None, border=True, padding=20, radius=20, **kw):
    return ft.Container(
        content=content,
        bgcolor=bgcolor or SURFACE,
        border=ft.Border.all(1, LINE) if border else None,
        border_radius=radius,
        padding=padding,
        **kw,
    )


def big_button(text, on_click, bg=GREEN, fg=WHITE, disabled=False):
    return ft.Row(
        [
            ft.FilledButton(
                content=text,
                on_click=on_click,
                disabled=disabled,
                expand=True,
                height=52,
                style=ft.ButtonStyle(
                    bgcolor={ft.ControlState.DISABLED: SOFT, ft.ControlState.DEFAULT: bg},
                    color={ft.ControlState.DISABLED: DEEP, ft.ControlState.DEFAULT: fg},
                    shape=ft.RoundedRectangleBorder(radius=16),
                    text_style=ft.TextStyle(size=17, weight=W700),
                ),
            )
        ]
    )


class App:
    """كل الحالة في Store، والواجهة بس ترسم وتنادي الإجراءات."""

    def __init__(self, page: ft.Page, store: Store, notifications):
        apply_theme(store.data.get("dark", False))
        self.page = page
        self.store = store
        self.notifications = notifications
        self.tab = 0
        self.screen = "tabs"  # tabs | settings
        self.focus = FOCUSES[0]
        self.mood = 3
        self.energy = 3
        self.suggestion = None
        self.editing_mood = False
        self.open_lesson = None
        self.show_examples = False
        self.learn_section = "lh"  # lh | tm | cf
        self.prog_mode = "daily"
        self.open_chapters = False
        self.tm_meeting = None
        self.locked = store.has_pin
        self.pin_error = ""
        self.pin_field = self._pin_field("الرمز")
        self.pin_new = self._pin_field("رمز جديد (4 إلى 6 أرقام)")
        self.pin_again = self._pin_field("أعيدي كتابة الرمز")

        # الحقول كائنات ثابتة عشان النص المكتوب ما يضيع لما نعيد الرسم.
        self.name_field = ft.TextField(hint_text="اكتب اسمك", filled=True, bgcolor=SURFACE, border_radius=14)
        self.thought_field = ft.TextField(
            hint_text="مثال: ما أقدر أخلص شي", filled=True, bgcolor=SURFACE, border_radius=14,
            text_style=ft.TextStyle(size=17, weight=W600),
        )
        self.evidence_field = self._multiline("شنو الشي اللي يخليك تصدق الفكرة؟")
        self.alt_field = self._multiline("جملة أرحم وأقرب للحقيقة")
        self.step_field = self._multiline("شي تسويه في 5 دقايق")
        self.review_field = self._multiline("شنو لاحظتي أو تعلمتي هذا الأسبوع؟")
        self.win_field = self._multiline("شي نجحتي فيه قبل (مثلاً: خلصت مشروع رغم الضغط)")
        self.month_field = self._multiline("شنو أهم شي تعلمتيه هالشهر؟")
        self.year_field = self._multiline("شنو أهم شي تعلمتيه هالسنة؟")
        self.values_field = self._multiline("اكتبي 3 قيم تهمك، كل وحدة بسطر")
        self.search_thoughts_field = ft.TextField(
            hint_text="ابحثي في أفكارك", filled=True, bgcolor=SURFACE, border_radius=14,
            prefix_icon=ft.Icons.SEARCH, on_submit=lambda e: self.render(), on_blur=lambda e: self.render())
        self.search_ach_field = ft.TextField(
            hint_text="ابحثي في إنجازاتك", filled=True, bgcolor=SURFACE, border_radius=14,
            prefix_icon=ft.Icons.SEARCH, on_submit=lambda e: self.render(), on_blur=lambda e: self.render())
        self.backup_field = ft.TextField(
            hint_text="الصقي هنا النسخة الاحتياطية", multiline=True, min_lines=3, max_lines=6,
            filled=True, bgcolor=SURFACE, border_radius=14)
        self.export_text = ""

        self.body = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
        self.nav = ft.NavigationBar(
            selected_index=0,
            on_change=lambda e: self.goto_tab(int(e.control.selected_index)),
            bgcolor=SURFACE,
            indicator_color=MINT,
            destinations=[
                ft.NavigationBarDestination(icon=ft.Icons.HOME_OUTLINED, selected_icon=ft.Icons.HOME, label=TABS[0]),
                ft.NavigationBarDestination(icon=ft.Icons.EDIT_OUTLINED, selected_icon=ft.Icons.EDIT, label=TABS[1]),
                ft.NavigationBarDestination(icon=ft.Icons.CHECK_CIRCLE_OUTLINE, selected_icon=ft.Icons.CHECK_CIRCLE, label=TABS[2]),
                ft.NavigationBarDestination(icon=ft.Icons.MOOD_OUTLINED, selected_icon=ft.Icons.MOOD, label=TABS[3]),
                ft.NavigationBarDestination(icon=ft.Icons.MENU_BOOK_OUTLINED, selected_icon=ft.Icons.MENU_BOOK, label=TABS[4]),
            ],
        )

    def set_dark(self, e):
        self.store.set_dark(bool(e.control.value))
        self.restyle()
        self.render()

    def restyle(self):
        dark = bool(self.store.data["dark"])
        apply_theme(dark)
        p = self.page
        p.bgcolor = BG
        p.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.nav.bgcolor = SURFACE
        self.nav.indicator_color = MINT
        for f in (self.name_field, self.thought_field, self.evidence_field, self.alt_field, self.step_field,
                  self.review_field, self.win_field, self.month_field, self.year_field, self.values_field,
                  self.search_thoughts_field, self.search_ach_field, self.backup_field,
                  self.pin_field, self.pin_new, self.pin_again):
            f.bgcolor = SURFACE

    @staticmethod
    def _pin_field(hint):
        return ft.TextField(
            hint_text=hint, password=True, can_reveal_password=True, keyboard_type=ft.KeyboardType.NUMBER,
            max_length=6, filled=True, bgcolor=SURFACE, border_radius=14, text_align=ft.TextAlign.CENTER,
        )

    @staticmethod
    def _multiline(hint):
        return ft.TextField(
            hint_text=hint, multiline=True, min_lines=2, max_lines=3,
            filled=True, bgcolor=SURFACE, border_radius=14,
        )

    # ---------- الإقلاع والرسم ----------
    def start(self):
        p = self.page
        p.title = "خطوة"
        p.rtl = True
        p.bgcolor = BG
        p.padding = 0
        p.theme = ft.Theme(color_scheme_seed=GREEN)
        p.theme_mode = ft.ThemeMode.DARK if self.store.data["dark"] else ft.ThemeMode.LIGHT
        p.add(
            ft.SafeArea(
                expand=True,
                content=ft.Container(
                    content=self.body,
                    expand=True,
                    padding=ft.Padding.symmetric(horizontal=24, vertical=20),
                ),
            )
        )
        try:  # يقفل التطبيق لما يروح للخلفية
            p.on_app_lifecycle_state_change = self.on_lifecycle
        except Exception:  # noqa: BLE001
            pass
        self.render()

    def on_lifecycle(self, e):
        state = getattr(e, "state", None)
        if state in (ft.AppLifecycleState.HIDE, ft.AppLifecycleState.PAUSE) and self.store.has_pin:
            self.lock()

    def lock(self):
        if self.store.has_pin:
            self.locked = True
            self.pin_field.value = ""
            self.pin_error = ""
            self.render()

    def unlock(self, e=None):
        s = self.store
        wait = s.pin_lock_remaining()
        if wait:
            self.pin_error = f"انتظري {wait} ثانية وجرّبي مرة ثانية."
        elif s.check_pin(self.pin_field.value or ""):
            self.locked, self.pin_error = False, ""
        elif s.pin_lock_remaining():
            self.pin_error = "محاولات كثيرة. انتظري دقيقة."
        else:
            self.pin_error = "الرمز مو صحيح."
        self.pin_field.value = ""
        self.render()

    def lock_view(self):
        return [
            ft.Container(height=60),
            ft.Icon(ft.Icons.LOCK_OUTLINE, size=48, color=GREEN),
            label("خطوة مقفلة", 26, W700),
            label("اكتبي الرمز عشان تفتحين.", 14, color=MUTED),
            self.pin_field,
            label(self.pin_error, 13, color="#B3402A") if self.pin_error else ft.Container(height=0),
            big_button("افتحي", self.unlock),
        ]

    def render(self):
        s = self.store
        if self.locked and s.has_pin:
            self.page.navigation_bar = None
            self.body.controls = self.lock_view()
            self.page.update()
            return
        if not s.onboarded:
            self.page.navigation_bar = None
            controls = self.welcome_view()
        elif self.screen == "settings":
            self.page.navigation_bar = None
            controls = self.settings_view()
        elif self.screen == "pin":
            self.page.navigation_bar = None
            controls = self.pin_view()
        elif self.screen == "about":
            self.page.navigation_bar = None
            controls = self.about_view()
        elif self.screen == "backup":
            self.page.navigation_bar = None
            controls = self.backup_view()
        else:
            self.nav.selected_index = self.tab
            self.page.navigation_bar = self.nav
            controls = [self.home_view, self.thoughts_view, self.achievements_view, self.mood_view, self.learn_view][self.tab]()
        self.body.controls = controls
        self.page.update()

    def toast(self, message: str):
        self.page.show_dialog(ft.SnackBar(content=ft.Text(message)))

    def goto_tab(self, i: int):
        self.tab = i
        self.screen = "tabs"
        self.render()

    # ---------- التذكير ----------
    async def _schedule_daily(self, rid, on, hour, minute, title, body):
        """يجدول إشعار يومي بنفس الوقت (أو يلغيه). أي فشل يتجاهل بدون ما يوقف التطبيق."""
        try:
            if not on:
                await self.notifications.cancel(rid)
                return
            now = datetime.now()
            when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if when <= now:
                when += timedelta(days=1)
            await self.notifications.schedule(
                rid, when=when, title=title, body=body,
                match_components=ftn.DateTimeComponents.TIME,
            )
        except Exception as ex:  # noqa: BLE001
            print(f"reminder error: {ex}")

    async def apply_reminder(self):
        s = self.store
        await self._schedule_daily(MOOD_REMINDER_ID, s.mood_reminder_on, s.mood_reminder_hour,
                                   s.mood_reminder_minute, MOOD_REMINDER_TITLE, MOOD_REMINDER_BODY)
        await self._schedule_daily(REMINDER_ID, s.reminder_on, s.reminder_hour, s.reminder_minute,
                                   REMINDER_TITLE, REMINDER_BODY)

    async def _toggle(self, value, setter):
        if value:
            try:
                granted = await self.notifications.request_permissions()
            except Exception as ex:  # noqa: BLE001
                print(f"permission error: {ex}")
                granted = False
            if not granted:
                setter(False)
                self.render()
                self.toast(DENIED_MESSAGE)
                return
            setter(True)
        else:
            setter(False)
        await self.apply_reminder()
        self.render()

    async def toggle_reminder(self, e):
        await self._toggle(e.control.value, self.store.set_reminder_on)

    async def toggle_mood_reminder(self, e):
        await self._toggle(e.control.value, self.store.set_mood_reminder_on)

    def _time_picker(self, hour, minute, setter):
        async def changed(ev):
            t = ev.control.value
            if t is None:
                return
            setter(t.hour, t.minute)
            await self.apply_reminder()
            self.render()

        self.page.show_dialog(ft.TimePicker(value=time(hour, minute), on_change=changed))

    def pick_time(self, e=None):
        self._time_picker(self.store.reminder_hour, self.store.reminder_minute, self.store.set_reminder_time)

    def pick_mood_time(self, e=None):
        self._time_picker(self.store.mood_reminder_hour, self.store.mood_reminder_minute,
                          self.store.set_mood_reminder_time)

    # ---------- الإجراءات ----------
    def start_app(self, e=None):
        self.store.finish_onboarding(self.name_field.value or "", self.focus)
        self.render()

    def pick_focus(self, focus: str):
        self.focus = focus
        self.render()

    def complete(self, e=None):
        self.store.complete_today()
        self.render()

    def lighter(self, e=None):
        self.store.lighter()
        self.render()

    def open_settings(self, e=None):
        self.screen = "settings"
        self.render()

    def back(self, e=None):
        self.screen = "tabs"
        self.render()

    def back_settings(self, e=None):
        self.screen = "settings"
        self.render()

    def open_about(self, e=None):
        self.screen = "about"
        self.render()

    def open_pin(self, e=None):
        self.pin_new.value = self.pin_again.value = ""
        self.pin_error = ""
        self.screen = "pin"
        self.render()

    def save_pin(self, e=None):
        a, b = self.pin_new.value or "", self.pin_again.value or ""
        if not self.store.valid_pin(a):
            self.pin_error = "الرمز لازم يكون من 4 إلى 6 أرقام."
        elif a != b:
            self.pin_error = "الرمزان مو متطابقين."
        else:
            self.store.set_pin(a)
            self.pin_error = ""
            self.screen = "settings"
            self.toast("تفعّل قفل التطبيق.")
        self.render()

    def remove_pin(self, e=None):
        self.store.clear_pin()
        self.locked = False
        self.toast("انلغى قفل التطبيق.")
        self.render()

    def ask_erase(self, e=None):
        async def confirm(ev):
            self.page.pop_dialog()
            await self.erase_all()

        def cancel(ev):
            self.page.pop_dialog()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("حذف كل بياناتك؟"),
            content=ft.Text("بينحذف كل شي: الأفكار والمزاج والإنجازات والمراجعات والإعدادات. ما نقدر نرجعها."),
            actions=[ft.TextButton(content="إلغاء", on_click=cancel),
                     ft.TextButton(content="احذف كل شي", on_click=confirm)],
        ))

    async def erase_all(self):
        self.store.erase_all()
        self.locked = False
        self.suggestion = None
        self.screen, self.tab = "tabs", 0
        for f in (self.name_field, self.thought_field, self.evidence_field, self.alt_field,
                  self.step_field, self.review_field, self.pin_field, self.pin_new, self.pin_again,
                  self.win_field, self.month_field, self.year_field, self.values_field,
                  self.search_thoughts_field, self.search_ach_field, self.backup_field):
            f.value = ""
        self.export_text = ""
        self.restyle()
        self.render()
        await self.apply_reminder()

    def save_thought(self, e=None):
        ok = self.store.add_thought(
            self.thought_field.value or "",
            self.evidence_field.value or "",
            self.alt_field.value or "",
            self.step_field.value or "",
        )
        if not ok:
            self.toast("اكتب الفكرة أول.")
            return
        for f in (self.thought_field, self.evidence_field, self.alt_field, self.step_field):
            f.value = ""
        self.suggestion = None
        self.toast("انحفظت. خطوة حلوة.")
        self.render()

    def ask_suggestions(self, e=None):
        if not (self.thought_field.value or "").strip():
            self.toast("اكتب الفكرة أول، وبعدها اطلب البدائل.")
            return
        self.suggestion = suggest(self.thought_field.value)
        self.render()

    def use_text(self, field, text: str):
        field.value = text
        if field is not self.thought_field:
            self.toast("انحطت في الخانة. عدّليها بكلامك.")
        self.render()

    def suggestion_cards(self):
        sg = self.suggestion
        if sg is None:
            return []
        if sg.crisis:
            return [card(label(sg.message, 16, W600, DARK_GREEN), bgcolor=MINT, border=False, padding=18, radius=18)]
        out = []
        for title, explain in sg.patterns:
            out.append(card(ft.Column([label(title, 16, W700, DARK_GREEN), label(explain, 14, color=SUB)], spacing=4),
                            bgcolor=MINT, border=False, padding=14, radius=16))
        out.append(label("أسئلة تفحصين فيها الفكرة", 14, W600, MUTED))
        for q in sg.evidence:
            out.append(label("• " + q, 14, color=SUB))
        out.append(label("بدائل واقعية (اضغطي على اللي يناسبك)", 14, W600, MUTED))
        for alt in sg.alternatives:
            out.append(card(label(alt, 15, color=INK), padding=14, radius=16, ink=True,
                            on_click=lambda e, t=alt: self.use_text(self.alt_field, t)))
        out.append(label("خطوات صغيرة (5 دقايق)", 14, W600, MUTED))
        for step in sg.steps:
            out.append(card(label(step, 15, color=INK), padding=14, radius=16, ink=True,
                            on_click=lambda e, t=step: self.use_text(self.step_field, t)))
        out.append(label("هذي اقتراحات جاهزة من قواعد التطبيق وما هي ذكاء توليدي، فعدّليها بكلامك.", 12, color=MUTED))
        return out

    def set_mood(self, v: int):
        self.mood = v
        self.render()

    def set_energy(self, v: int):
        self.energy = v
        self.render()

    def start_edit_mood(self, e=None):
        today = self.store.mood_today()
        if today:
            self.mood, self.energy = today["mood"], today["energy"]
            self.editing_mood = True
        self.render()

    def cancel_edit_mood(self, e=None):
        self.editing_mood = False
        self.render()

    def save_mood(self, e=None):
        if self.editing_mood:
            self.store.update_mood_today(self.mood, self.energy)
            self.editing_mood = False
            self.toast("تعدّل تسجيل اليوم.")
        elif self.store.add_mood(self.mood, self.energy):
            self.toast("انحفظ. نشوفك بكرة.")
        else:
            self.toast("سجّلتي اليوم من قبل. ارجعي بكرة.")
        self.render()

    def toggle_plan(self, plan_id: str):
        self.store.toggle_plan(plan_id)
        self.render()

    def save_review(self, e=None):
        self.store.save_review(self.review_field.value or "")
        self.toast("انحفظت مراجعة الأسبوع.")
        self.render()

    def toggle_examples(self, e=None):
        self.show_examples = not self.show_examples
        self.render()

    def toggle_lesson(self, i: int):
        self.open_lesson = None if self.open_lesson == i else i
        self.render()

    def set_section(self, name: str):
        self.learn_section = name
        self.tm_meeting = None
        self.render()

    def set_prog_mode(self, name: str):
        self.prog_mode = name
        self.render()

    def toggle_prog(self, item_id: str):
        self.store.toggle_prog(item_id)
        self.render()

    def open_meeting(self, i):
        self.tm_meeting = i
        self.render()

    # ---------- نجاحاتي / مراجعات / قيم ----------
    def add_win(self, e=None):
        if self.store.add_win(self.win_field.value or ""):
            self.win_field.value = ""
            self.toast("انضاف لنجاحاتك.")
        else:
            self.toast("اكتبي شي جديد أول.")
        self.render()

    def delete_win(self, i: int):
        self.store.delete_win(i)
        self.render()

    def save_period(self, kind: str):
        field = self.month_field if kind == "m" else self.year_field
        self.store.save_period_note(kind, field.value or "")
        self.toast("انحفظت المراجعة.")
        self.render()

    def save_values(self, e=None):
        if self.store.set_values(self.values_field.value or ""):
            self.toast("انحفظت قيمك. بنذكّرك تراجعينها بعد شهر.")
        else:
            self.toast("اكتبي قيمة وحدة على الأقل.")
        self.render()

    # ---------- النسخة الاحتياطية ----------
    def open_backup(self, e=None):
        self.export_text = self.store.export_json()
        self.backup_field.value = ""
        self.screen = "backup"
        self.render()

    async def copy_backup(self, e=None):
        try:
            await ft.Clipboard().set(self.export_text)
            self.toast("اننسخت. الصقيها في ملاحظاتك أو أرسليها لنفسك.")
        except Exception as ex:  # noqa: BLE001
            print(f"clipboard error: {ex}")
            self.toast("ما قدرت أنسخ تلقائي. اضغطي على النص بالأسفل وانسخيه يدوي.")

    def ask_restore(self, e=None):
        async def confirm(ev):
            self.page.pop_dialog()
            ok, msg = self.store.import_json(self.backup_field.value or "")
            if ok:
                self.backup_field.value = ""
                self.export_text = self.store.export_json()
                self.restyle()
                await self.apply_reminder()
            self.toast(msg)
            self.render()

        def cancel(ev):
            self.page.pop_dialog()

        if not (self.backup_field.value or "").strip():
            self.toast("الصقي النسخة الاحتياطية أول.")
            return
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("استرجاع النسخة؟"),
            content=ft.Text("بتحل مكان البيانات الحالية. الرمز السري ما يتغير."),
            actions=[ft.TextButton(content="إلغاء", on_click=cancel),
                     ft.TextButton(content="استرجعي", on_click=confirm)],
        ))

    def toggle_heavy(self, e):
        self.store.set_heavy_day(bool(e.control.value))
        self.render()

    # ---------- الشاشات ----------
    def welcome_view(self):
        chips = ft.Row(
            wrap=True, spacing=10, run_spacing=10,
            controls=[
                ft.Chip(
                    label=ft.Text(f), selected=(f == self.focus), show_checkmark=False,
                    selected_color=MINT, on_click=lambda e, f=f: self.pick_focus(f),
                )
                for f in FOCUSES
            ],
        )
        return [
            ft.Container(height=24),
            ft.Container(
                width=64, height=64, border_radius=20, bgcolor=GREEN, alignment=ft.Alignment.CENTER,
                content=ft.Icon(ft.Icons.TRENDING_UP, color=WHITE, size=34),
            ),
            label("خطوة", 44, W700),
            label("خطوة صغيرة كل يوم، وتتغير الطريقة اللي تشوف فيها نفسك.", 18, color=MUTED),
            ft.Container(height=8),
            label("شنو اسمك؟", 15, W600),
            self.name_field,
            ft.Container(height=4),
            label("شنو أكثر شي يوقفك؟", 15, W600),
            chips,
            ft.Container(height=16),
            big_button("نبدأ", self.start_app),
            label("خطوة أداة دعم وعادات يومية، وما تغني عن مختص إذا كنت تحتاج واحد.", 13, color=MUTED,
                  text_align=ft.TextAlign.CENTER),
        ]

    def home_view(self):
        s = self.store
        task, done = s.today_task, s.today_done
        name = f"، {s.name}" if s.name else ""

        header = ft.Row(
            [
                ft.Column([label("مرحبا", 14, color=MUTED), label(f"أهلًا{name}", 24, W700)], spacing=2, expand=True),
                ft.IconButton(icon=ft.Icons.TUNE, tooltip="الإعدادات", on_click=self.open_settings),
            ]
        )

        task_items = [
            ft.Row([label("خطوة اليوم", 14, W600, SOFT), label(minutes_text(task.minutes), 14, color=SOFT)],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            label(task.title, 26, W700, WHITE),
            label(task.hint, 15, color=SOFT),
            big_button("سويتها، عاش عليك" if done else "سويتها", self.complete, bg=WHITE, fg=DEEP, disabled=done),
        ]
        if not done:
            task_items.append(
                ft.Row(
                    [ft.TextButton(content="مو اليوم؟ خذ خطوة أخف", on_click=self.lighter,
                                   style=ft.ButtonStyle(color=SOFT))],
                    alignment=ft.MainAxisAlignment.CENTER,
                )
            )

        dots = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Column(
                    [
                        ft.Container(width=32, height=32, border_radius=16, bgcolor=GREEN if d_done else DOT_OFF),
                        label(WEEKDAY_LETTER[d.weekday()], 12, color=MUTED),
                    ],
                    spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                )
                for d, d_done in s.week()
            ],
        )

        return [
            header,
            card(ft.Column(task_items, spacing=14), bgcolor=GREEN, border=False, padding=24, radius=24),
            self.plan_card(),
            self.confidence_card(),
            card(
                ft.Column(
                    [
                        ft.Row([label("هذا الأسبوع", 16, W600), label("ما بدأنا بعد" if s.week_count == 0 else days_text(s.week_count), 14, color=MUTED)],
                               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        dots,
                        label(self._streak_text(), 14, color=MUTED),
                    ],
                    spacing=14,
                )
            ),
            card(
                ft.Row(
                    [
                        ft.Column([label("فيه فكرة ثقيلة؟", 16, W600), label("اكتبها وخلنا نشوفها بواقعية", 14, color=SUB)],
                                  spacing=4, expand=True),
                        ft.Icon(ft.Icons.CHEVRON_LEFT, color=DARK_GREEN),
                    ]
                ),
                bgcolor=MINT, border=False, padding=16, ink=True, on_click=lambda e: self.goto_tab(1),
            ),
        ]

    def _streak_text(self) -> str:
        n = self.store.streak()
        if n >= 2:
            return f"{days_text(n)} ورا بعض فيها خطوة. وإذا فاتك يوم ما يضر، ارجعي بكرة."
        return "كل خطوة تحسب، حتى الصغيرة."

    def confidence_card(self):
        import program
        now = self.store._now()
        theme, text = program.WEEK_BY_WEEKDAY[now.weekday()]
        way, how = program.FIFTEEN[now.timetuple().tm_yday % len(program.FIFTEEN)]
        done_n = len(self.store.prog_done_today() & set(program.DAILY_IDS))
        rows = [
            ft.Row([label("برنامج الثقة", 16, W700, expand=True),
                    label(f"{done_n} من {len(program.DAILY_IDS)}", 14, color=MUTED)]),
            label(f"محور اليوم: {theme}", 14, W600, DARK_GREEN),
            label(text, 13, color=SUB),
            label(f"طريقة اليوم: {way}", 14, W600, DARK_GREEN),
            label(how, 13, color=SUB),
        ]
        if self.store.values_due():
            rows.append(label("صار لقيمك شهر. حان وقت مراجعتها (برنامج الثقة > شهري).", 13, W600, DARK_GREEN))
        rows.append(ft.TextButton(content="افتحي برنامج الثقة", on_click=self.open_confidence))
        return card(ft.Column(rows, spacing=6), bgcolor=MINT, border=False, padding=18, radius=20)

    def open_confidence(self, e=None):
        self.learn_section, self.prog_mode, self.tab, self.screen = "cf", "daily", 4, "tabs"
        self.render()

    def plan_card(self):
        done_n, total = self.store.plan_progress()
        rows = []
        for pid, text, tab, btn, done in self.store.plan_today():
            controls = [
                ft.Icon(ft.Icons.CHECK_CIRCLE if done else ft.Icons.RADIO_BUTTON_UNCHECKED,
                        color=GREEN if done else MUTED, size=26),
                label(text, 14, color=MUTED if done else INK, expand=True),
            ]
            if tab is not None and not done:
                controls.append(ft.TextButton(content=btn, on_click=lambda e, t=tab: self.goto_tab(t)))
            rows.append(ft.Container(
                content=ft.Row(controls, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ink=True, border_radius=12, padding=ft.Padding.symmetric(vertical=6),
                on_click=lambda e, pid=pid: self.toggle_plan(pid),
            ))
        head = ft.Row(
            [label("برنامج اليوم", 16, W700, expand=True),
             label("كملتيه 🎉" if done_n == total else f"{done_n} من {total}", 14, color=MUTED)],
        )
        return card(ft.Column([head, label("تمارين صغيرة من فكرة العجز المتعلم: اضغطي على التمرين إذا خلصتيه.", 13, color=MUTED),
                               *rows], spacing=6), padding=18)

    def _question(self, n, text, field):
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Container(width=26, height=26, border_radius=13, bgcolor=GREEN,
                                     alignment=ft.Alignment.CENTER, content=label(str(n), 14, W700, WHITE)),
                        label(text, 16, W600),
                    ],
                    spacing=10,
                ),
                field,
            ],
            spacing=6,
        )

    def thoughts_view(self):
        items = [
            label("مفكرة الأفكار", 26, W700),
            label("3 أسئلة بس، وتشوف الفكرة بشكل ثاني.", 14, color=MUTED),
            card(ft.Column([label("الفكرة اللي في بالك", 14, W600, MUTED), self.thought_field], spacing=6), padding=16),
            label("ما تدرين شنو تكتبين؟ جرّبي مثال:", 13, color=MUTED),
            ft.Row(
                wrap=True, spacing=8, run_spacing=8,
                controls=[ft.Chip(label=ft.Text(t, size=13), show_checkmark=False,
                                  on_click=lambda e, t=t: self.use_text(self.thought_field, t))
                          for t in (EXAMPLE_THOUGHTS if self.show_examples else EXAMPLE_THOUGHTS[:3])],
            ),
            ft.TextButton(content="أمثلة أقل" if self.show_examples else "أمثلة أكثر", on_click=self.toggle_examples),
            big_button("اقترح لي بدائل", self.ask_suggestions, bg=MINT, fg=DARK_GREEN),
            *self.suggestion_cards(),
            self._question(1, "شنو الدليل؟", self.evidence_field),
            self._question(2, "شنو البديل الواقعي؟", self.alt_field),
            self._question(3, "شنو أصغر خطوة؟", self.step_field),
            big_button("احفظ", self.save_thought),
        ]
        query = (self.search_thoughts_field.value or "").strip()
        history = self.store.search_thoughts(query) if query else self.store.data["thoughts"][:5]
        items.append(self.search_thoughts_field)
        if query and not history:
            items.append(label("ما لقيت شي بهالكلمة.", 14, color=MUTED))
        if history:
            items.append(label("نتائج البحث" if query else "أفكار سابقة", 14, W600, MUTED))
            for t in history:
                lines = [label(t["thought"], 16, W600)]
                if t["alternative"]:
                    lines.append(label(f"بصورة أرحم: {t['alternative']}", 14, color=SUB))
                items.append(card(ft.Column(lines, spacing=6), bgcolor=MINT, border=False, padding=14, radius=16))
        return items

    def _day_label(self, iso: str) -> str:
        today = datetime.fromisoformat(iso[:10]).date()
        now = self.store._now().date()
        if today == now:
            return "اليوم"
        if today == now - timedelta(days=1):
            return "أمس"
        return f"{today.day}/{today.month}"

    def achievements_view(self):
        items = self.store.achievements
        out = [
            label("إنجازاتي", 26, W700),
            card(
                ft.Row(
                    [
                        ft.Column(
                            [label("سويت لين الحين", 14, color=SUB),
                             label(f"{len(items)} خطوة", 34, W700, DARK_GREEN),
                             label("كل وحدة منها دليل إنك تقدر.", 14, color=SUB)],
                            spacing=6, expand=True,
                        ),
                        ft.Container(width=64, height=64, border_radius=32, bgcolor=GREEN, alignment=ft.Alignment.CENTER,
                                     content=ft.Icon(ft.Icons.CHECK, color=WHITE, size=32)),
                    ]
                ),
                bgcolor=MINT, border=False, padding=22, radius=24,
            ),
        ]
        out += self.review_card()
        if not items:
            out.append(label("لسا ما فيه شي هنا. أول خطوة تسويها بتظهر هنا.", 14, color=MUTED,
                             text_align=ft.TextAlign.CENTER))
        if items:
            out.append(self.search_ach_field)
        query = (self.search_ach_field.value or "").strip()
        shown = self.store.search_achievements(query) if query else items
        if query and not shown:
            out.append(label("ما لقيت شي بهالكلمة.", 14, color=MUTED))
        for a in shown:
            out.append(
                card(
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, color=GREEN),
                            label(a["title"], 16, W500, expand=True),
                            ft.Column([label(self._day_label(a["at"]), 13, color=MUTED),
                                       label(f"{a['minutes']} د", 12, color=MUTED)],
                                      spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END),
                        ],
                        spacing=12,
                    ),
                    padding=14, radius=18,
                )
            )
        return out

    def review_card(self):
        s = self.store
        w = s.week_summary()
        saved = s.review_this_week()
        if saved is not None and not self.review_field.value:
            self.review_field.value = saved["note"]
        mood = "لسا ما سجّلتي" if w["mood_avg"] is None else f"{w['mood_avg']} من 5"
        energy = "—" if w["energy_avg"] is None else f"{w['energy_avg']} من 5"
        rows = [
            label("مراجعة الأسبوع", 18, W700, DARK_GREEN),
            label(f"أيام فيها خطوة: {w['active_days']} من 7", 14, color=SUB),
            label(f"عدد الخطوات: {w['steps']} ({minutes_text(w['minutes'])})", 14, color=SUB),
            label(f"أفكار راجعتيها: {w['thoughts']}", 14, color=SUB),
            label(f"متوسط المزاج: {mood}، والطاقة: {energy}", 14, color=SUB),
            self.review_field,
            big_button("حدّثي المراجعة" if saved else "احفظي مراجعة الأسبوع", self.save_review),
        ]
        out = [card(ft.Column(rows, spacing=8), bgcolor=MINT, border=False, padding=18, radius=20)]
        past = [r for r in s.data["reviews"] if saved is None or r["week"] != saved["week"]][:4]
        if past:
            out.append(label("مراجعات سابقة", 14, W600, MUTED))
            for r in past:
                sm = r["summary"]
                lines = [label(f"{self._day_label(r['at'])}: {sm['active_days']} أيام فيها خطوة، {sm['steps']} خطوة", 14, W600)]
                if r["note"]:
                    lines.append(label(r["note"], 14, color=SUB))
                out.append(card(ft.Column(lines, spacing=4), padding=14, radius=16))
        return out

    def tm_view(self):
        if self.tm_meeting is None:
            out = [label(it_ethics.COURSE_TITLE, 20, W700, DARK_GREEN),
                   label("3 مواضيع: ملخص ومصطلحات لكل موضوع.", 14, color=MUTED)]
            for i, m in enumerate(it_ethics.MEETINGS):
                sub = f"{len(m['points'])} نقاط، {len(m['terms'])} مصطلحات"
                out.append(card(
                    ft.Row([ft.Column([label(m["title"], 15, W600), label(sub, 13, color=MUTED)], spacing=4, expand=True),
                            ft.Icon(ft.Icons.CHEVRON_LEFT, color=DARK_GREEN)]),
                    padding=14, radius=16, ink=True, on_click=lambda e, i=i: self.open_meeting(i)))
            out.append(label(it_ethics.NOTE, 12, color=MUTED))
            return out
        m = it_ethics.MEETINGS[self.tm_meeting]
        out = [ft.Row([label(m["title"], 18, W700, expand=True),
                       ft.TextButton(content="رجوع", on_click=lambda e: self.open_meeting(None))]),
               label("الملخص", 14, W600, MUTED)]
        out += [card(label("• " + p, 14, color=SUB), padding=12, radius=14) for p in m["points"]]
        out.append(label("مصطلحات", 14, W600, MUTED))
        out += [card(ft.Column([label(en, 15, W700, DARK_GREEN), label(ar, 14, color=SUB)], spacing=2),
                     bgcolor=MINT, border=False, padding=12, radius=14) for en, ar in m["terms"]]
        return out

    def period_form(self, kind: str, field, button: str):
        saved = self.store.period_note(kind)
        if saved and not field.value:
            field.value = saved
        out = [field, big_button("حدّثي" if saved else button, lambda e, k=kind: self.save_period(k))]
        past = self.store.past_period_notes(kind)
        if past:
            out.append(label("مراجعات سابقة", 14, W600, MUTED))
            for key, note in past:
                out.append(card(ft.Column([label(key, 13, W700, DARK_GREEN), label(note, 14, color=SUB)], spacing=2),
                                padding=12, radius=14))
        return out

    def values_card(self):
        s = self.store
        if s.values_items and not self.values_field.value:
            self.values_field.value = "\n".join(s.values_items)
        head = [label("قيمي", 16, W700, DARK_GREEN),
                label("شنو يهمك فعلاً؟ اكتبي 3 قيم، وراجعيها كل شهر.", 13, color=SUB)]
        if s.values_due():
            head.append(label("صار لها شهر أو أكثر. هل لسا تمثلك؟ عدّليها أو أكدي عليها بالحفظ.", 13, W600, DARK_GREEN))
        return [card(ft.Column([*head, self.values_field, big_button("احفظي قيمي", self.save_values)], spacing=8),
                     bgcolor=MINT, border=False, padding=16, radius=16)]

    def confidence_view(self):
        import program as P
        from datetime import date
        modes = (("daily", "يومي"), ("weekly", "أسبوعي"), ("monthly", "شهري"), ("yearly", "سنوي"),
                 ("wins", "نجاحاتي"), ("ways", "طرق سريعة"), ("book", "فصول"), ("sos", "طوارئ"))
        bar = ft.Row(wrap=True, spacing=8, run_spacing=8, controls=[
            ft.Chip(label=ft.Text(t), selected=(self.prog_mode == k), show_checkmark=False,
                    selected_color=MINT, on_click=lambda e, k=k: self.set_prog_mode(k))
            for k, t in modes])
        out = [bar]

        def items(rows):
            return [card(label("• " + t, 14, color=SUB), padding=12, radius=14) for t in rows]

        mode = self.prog_mode
        now = self.store._now()
        if mode == "daily":
            done = self.store.prog_done_today()
            total = len(P.DAILY_IDS)
            out.append(label(f"تمارين اليوم: {len(done & set(P.DAILY_IDS))} من {total}", 15, W700, DARK_GREEN))
            for title, rows in P.DAILY:
                out.append(label(title, 16, W600))
                for i, text in rows:
                    on = i in done
                    out.append(card(
                        ft.Row([ft.Icon(ft.Icons.CHECK_BOX if on else ft.Icons.CHECK_BOX_OUTLINE_BLANK, color=DARK_GREEN),
                                label(text, 14, color=SUB, expand=True)], spacing=10),
                        padding=12, radius=14, ink=True, on_click=lambda e, i=i: self.toggle_prog(i)))
            out.append(card(label(P.MINIMUM, 14, W600, DARK_GREEN), bgcolor=MINT, border=False, padding=12, radius=14))
        elif mode == "weekly":
            theme, text = P.WEEK_BY_WEEKDAY[now.weekday()]
            out.append(card(ft.Column([label("محور اليوم: " + theme, 17, W700, DARK_GREEN), label(text, 14, color=SUB)], spacing=4),
                            bgcolor=MINT, border=False, padding=14, radius=16))
            out.append(label("أيام الأسبوع", 14, W600, MUTED))
            for d, t, x in P.WEEK_THEMES:
                out.append(card(ft.Column([label(f"{d}: {t}", 15, W600), label(x, 13, color=SUB)], spacing=2), padding=12, radius=14))
            out.append(label("المراجعة الأسبوعية (آخر الأسبوع)", 16, W600))
            out += items(P.WEEKLY_REVIEW)
            out.append(label("تقدرين تكتبين ملاحظاتك في «مراجعة الأسبوع» بتبويب إنجازات.", 13, color=MUTED))
        elif mode == "monthly":
            out.append(label("محاور أسابيع الشهر", 16, W600))
            for w, t, what, ch in P.MONTH_WEEKS:
                out.append(card(ft.Column([label(f"{w}: {t}", 15, W700, DARK_GREEN), label(what, 13, color=SUB),
                                           label("التحدي: " + ch, 13, W600)], spacing=3), padding=12, radius=14))
            out.append(label("المراجعة الشهرية", 16, W600))
            out += items(P.MONTHLY_REVIEW)
            out += self.period_form("m", self.month_field, "احفظي مراجعة هالشهر")
            out += self.values_card()
        elif mode == "yearly":
            out.append(label("محور كل شهر", 16, W600))
            for n, t, what in P.YEAR_MONTHS:
                cur = int(n) == now.month
                out.append(card(ft.Row([label(f"{n}. {t}", 15, W700 if cur else W600, DARK_GREEN if cur else INK),
                                        label(what, 13, color=SUB, expand=True)], spacing=10),
                                bgcolor=MINT if cur else SURFACE, border=not cur, padding=12, radius=14))
            out.append(label("المراجعة السنوية", 16, W600))
            for t, q in P.YEARLY_REVIEW:
                out.append(card(ft.Column([label(t, 15, W700, DARK_GREEN), label(q, 14, color=SUB)], spacing=2), padding=12, radius=14))
            out += self.period_form("y", self.year_field, "احفظي مراجعة هالسنة")
        elif mode == "wins":
            out.append(label("شنو نجح قبل؟", 16, W600))
            out.append(label("اكتبي نجاحاتك السابقة، وترجعين لها وقت العجز.", 13, color=MUTED))
            out.append(self.win_field)
            out.append(big_button("أضيفي", self.add_win))
            if not self.store.data["wins"]:
                out.append(label("لسا ما كتبتي شي. ابدأي بنجاح واحد، حتى الصغير.", 13, color=MUTED))
            for i, w in enumerate(self.store.data["wins"]):
                out.append(card(ft.Row([label(w["text"], 14, color=SUB, expand=True),
                                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_size=20,
                                                      on_click=lambda e, i=i: self.delete_win(i))]),
                                padding=ft.Padding.symmetric(horizontal=12, vertical=4), radius=14))
        elif mode == "ways":
            out.append(label("15 طريقة سريعة لرفع الثقة", 16, W600))
            out.append(label("اختاري طريقتين بس كل أسبوع.", 13, color=MUTED))
            for i, (t, x) in enumerate(P.FIFTEEN, 1):
                out.append(card(ft.Column([label(f"{i}. {t}", 15, W700, DARK_GREEN), label(x, 14, color=SUB)], spacing=2), padding=12, radius=14))
        elif mode == "book":
            out.append(label("تمرين لكل فصل", 16, W600))
            for i, (t, rhythm, ex) in enumerate(P.CHAPTERS, 1):
                out.append(card(ft.Column([label(f"{i}. {t}  ({rhythm})", 14, W700, DARK_GREEN), label(ex, 13, color=SUB)], spacing=2),
                                padding=12, radius=14))
        else:
            wins = self.store.data["wins"][:5]
            if wins:
                out.append(card(ft.Column([label("شنو نجح معك قبل", 15, W700, DARK_GREEN),
                                           *[label("• " + w["text"], 14, color=SUB) for w in wins]], spacing=4),
                                bgcolor=MINT, border=False, padding=14, radius=14))
            out.append(label("بطاقة الطوارئ عند العجز", 16, W600))
            for i, t in enumerate(P.SOS, 1):
                out.append(card(label(f"{i}. {t}", 14, color=SUB), padding=12, radius=14))
            out.append(label(P.SOS_NOTE, 13, W600, DARK_GREEN))
        out.append(label(P.NOTE, 12, color=MUTED))
        return out

    def learn_view(self):
        chips = ft.Row(wrap=True, spacing=10, run_spacing=10, controls=[
            ft.Chip(label=ft.Text(t), selected=(self.learn_section == k), show_checkmark=False,
                    selected_color=MINT, on_click=lambda e, k=k: self.set_section(k))
            for k, t in (("lh", "العجز المتعلم"), ("cf", "برنامج الثقة"), ("tm", "أخلاقيات التقنية"))])
        if self.learn_section == "tm":
            return [label("تعلّم", 26, W700), chips, *self.tm_view()]
        if self.learn_section == "cf":
            return [label("تعلّم", 26, W700), chips, *self.confidence_view()]
        out = [
            label("تعلّم", 26, W700),
            chips,
            label("فكرة العجز المتعلم بشكل مبسّط، عشان تفهمين شنو يصير وكيف يتغيّر.", 14, color=MUTED),
        ]
        for i, (title, paras, tip) in enumerate(LESSONS):
            is_open = self.open_lesson == i
            head = ft.Row(
                [label(title, 16, W600, expand=True),
                 ft.Icon(ft.Icons.EXPAND_LESS if is_open else ft.Icons.EXPAND_MORE, color=DARK_GREEN)],
            )
            body = [head]
            if is_open:
                body += [label(p, 15, color=SUB) for p in paras]
                body.append(card(label("تمرين صغير: " + tip, 14, W600, DARK_GREEN),
                                 bgcolor=MINT, border=False, padding=12, radius=14))
            out.append(card(ft.Column(body, spacing=10), padding=16, radius=18, ink=True,
                            on_click=lambda e, i=i: self.toggle_lesson(i)))
        out.append(label(SOURCE_NOTE, 12, color=MUTED))
        return out

    def _scale(self, title, value, on_pick, low, high):
        buttons = ft.Row(
            spacing=8,
            controls=[
                (ft.FilledButton if value == i else ft.OutlinedButton)(
                    content=str(i), expand=True, height=48, on_click=lambda e, i=i: on_pick(i),
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=14), padding=0),
                )
                for i in range(1, 6)
            ],
        )
        return card(
            ft.Column(
                [label(title, 16, W600), buttons,
                 ft.Row([label(low, 13, color=MUTED), label(high, 13, color=MUTED)],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN)],
                spacing=12,
            ),
            padding=18,
        )

    def mood_view(self):
        done = self.store.mood_today()
        editing = bool(done) and self.editing_mood
        items = [
            label("مزاجي وطاقتي", 26, W700),
            label("تسجيل واحد باليوم، عشان تعرف شنو يرفع طاقتك.", 14, color=MUTED),
        ]
        if done and not editing:
            items.append(ft.Row([card(
                ft.Column([
                    label("سجّلتي اليوم", 18, W700, DARK_GREEN),
                    label(f"المزاج {done['mood']} من 5، والطاقة {done['energy']} من 5.", 15, color=SUB),
                    label("ارجعي بكرة لتسجيل جديد، أو عدّلي تسجيل اليوم لو تغيّر شعورك.", 14, color=MUTED),
                    ft.TextButton(content="عدّلي تسجيل اليوم", on_click=self.start_edit_mood),
                ], spacing=6),
                bgcolor=MINT, border=False, padding=18, radius=18, expand=True)]))
        else:
            items += [
                self._scale("كيف مزاجك الحين؟", self.mood, self.set_mood, "ثقيل", "ممتاز"),
                self._scale("وطاقتك؟", self.energy, self.set_energy, "مرهق", "نشيط"),
            ]
        for title, key in (("مزاجك آخر التسجيلات", "mood"), ("طاقتك آخر التسجيلات", "energy")):
            series = self.store.recent_series(key)
            if series:
                items.append(self._bar_card(title, series))
        if not done:
            items.append(big_button("احفظ", self.save_mood))
        elif editing:
            items.append(big_button("احفظ التعديل", self.save_mood))
            items.append(ft.Row([ft.TextButton(content="إلغاء", on_click=self.cancel_edit_mood)],
                                alignment=ft.MainAxisAlignment.CENTER))
        return items

    def _bar_card(self, title, series):
        last = len(series) - 1
        cols = []
        for i, (iso, v) in enumerate(series):
            letter = WEEKDAY_LETTER[datetime.fromisoformat(iso).weekday()]
            cols.append(ft.Column(
                [ft.Container(width=34, height=16 * v, border_radius=8, bgcolor=GREEN if i == last else BAR),
                 label(letter, 12, color=MUTED)],
                spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.END,
            ))
        bars = ft.Row(height=116, spacing=8, vertical_alignment=ft.CrossAxisAlignment.END,
                      alignment=ft.MainAxisAlignment.START, controls=cols)
        return card(ft.Column([label(title, 16, W600), bars], spacing=12), padding=18)

    def pin_view(self):
        return [
            ft.Row([label("قفل التطبيق", 26, W700, expand=True),
                    ft.TextButton(content="رجوع", on_click=self.back_settings)]),
            label("اختاري رمز من 4 إلى 6 أرقام. إذا نسيتيه، الحل الوحيد حذف التطبيق وتثبيته من جديد "
                  "(وتضيع بياناتك)، فاكتبيه في مكان آمن.", 14, color=SUB),
            self.pin_new,
            self.pin_again,
            label(self.pin_error, 13, color="#B3402A") if self.pin_error else ft.Container(height=0),
            big_button("فعّلي القفل", self.save_pin),
        ]

    def about_view(self):
        out = [ft.Row([label("الخصوصية والحقوق", 24, W700, expand=True),
                       ft.TextButton(content="رجوع", on_click=self.back_settings)])]
        for title, lines in legal.SECTIONS:
            out.append(label(title, 16, W700, DARK_GREEN))
            out.append(card(ft.Column([label("• " + t, 14, color=SUB) for t in lines], spacing=8),
                            padding=14, radius=16))
        out.append(label(legal.COPYRIGHT, 12, color=MUTED))
        out.append(label(f"خطوة {legal.VERSION}", 12, color=MUTED))
        return out

    def settings_view(self):
        s = self.store
        return [
            ft.Row([label("الإعدادات", 26, W700, expand=True), ft.TextButton(content="رجوع", on_click=self.back)]),
            card(
                ft.Column(
                    [
                        self._switch_row("تذكير يومي", "إشعار واحد بس باليوم", s.reminder_on, self.toggle_reminder),
                        ft.Divider(height=1, color=LINE),
                        ft.Row(
                            [
                                label("وقت التذكير", 16, W600, expand=True),
                                ft.OutlinedButton(
                                    content=format_time(s.reminder_hour, s.reminder_minute),
                                    disabled=not s.reminder_on, on_click=self.pick_time,
                                ),
                            ]
                        ),
                        ft.Divider(height=1, color=LINE),
                        self._switch_row("تذكير المزاج", "تسجيل المزاج والطاقة مساءً", s.mood_reminder_on,
                                         self.toggle_mood_reminder),
                        ft.Row(
                            [
                                label("وقت تذكير المزاج", 16, W600, expand=True),
                                ft.OutlinedButton(
                                    content=format_time(s.mood_reminder_hour, s.mood_reminder_minute),
                                    disabled=not s.mood_reminder_on, on_click=self.pick_mood_time,
                                ),
                            ]
                        ),
                        ft.Divider(height=1, color=LINE),
                        self._switch_row("وضع اليوم الثقيل", "خطوات أخف وبدون ضغط", s.heavy_day, self.toggle_heavy),
                        ft.Divider(height=1, color=LINE),
                        self._switch_row("الوضع الليلي", "ألوان أهدأ بالليل", s.data["dark"], self.set_dark),
                    ],
                    spacing=12,
                ),
                padding=16,
            ),
            card(
                ft.Column(
                    [
                        label("الأمان والخصوصية", 16, W700),
                        ft.Row([label("قفل التطبيق برمز", 15, W600, expand=True),
                                ft.OutlinedButton(content="إلغاء القفل" if s.has_pin else "تفعيل",
                                                  on_click=self.remove_pin if s.has_pin else self.open_pin)]),
                        ft.Divider(height=1, color=LINE),
                        ft.Row([label("نسخة احتياطية", 15, W600, expand=True),
                                ft.OutlinedButton(content="افتحي", on_click=self.open_backup)]),
                        ft.Divider(height=1, color=LINE),
                        ft.Row([label("الخصوصية والحقوق", 15, W600, expand=True),
                                ft.OutlinedButton(content="اقري", on_click=self.open_about)]),
                        ft.Divider(height=1, color=LINE),
                        ft.Row([label("حذف كل بياناتي", 15, W600, expand=True),
                                ft.OutlinedButton(content="احذف", on_click=self.ask_erase)]),
                    ],
                    spacing=12,
                ),
                padding=16,
            ),
            card(
                ft.Column(
                    [
                        label("تنبيه", 15, W700, DARK_GREEN),
                        label("خطوة أداة دعم وعادات يومية، وما تغني عن مختص. إذا حسيت إن الوضع ثقيل عليك لفترة "
                              "طويلة، تواصل مع مختص أو مرشد في جامعتك.", 14, color=SUB),
                    ],
                    spacing=8,
                ),
                bgcolor=MINT, border=False, padding=18,
            ),
        ]

    def backup_view(self):
        return [
            ft.Row([label("نسخة احتياطية", 26, W700, expand=True),
                    ft.TextButton(content="رجوع", on_click=self.back_settings)]),
            card(ft.Column([
                label("احفظي بياناتك", 16, W700, DARK_GREEN),
                label("التطبيق على آيفون ينتهي كل 7 أيام. انسخي بياناتك واحفظيها في ملاحظاتك أو أرسليها لنفسك، "
                      "وبعد إعادة التثبيت ارجعي لهالصفحة والصقيها تحت.", 14, color=SUB),
                big_button("انسخي بياناتي", self.copy_backup),
                ft.TextField(value=self.export_text, read_only=True, multiline=True, min_lines=2, max_lines=4,
                             filled=True, bgcolor=SURFACE, border_radius=14, text_size=12),
                label("النسخة ما فيها الرمز السري. وهي نص عادي، فاحفظيها في مكان آمن.", 12, color=MUTED),
            ], spacing=10), padding=18),
            card(ft.Column([
                label("استرجعي بياناتك", 16, W700, DARK_GREEN),
                self.backup_field,
                big_button("استرجعي", self.ask_restore, bg=MINT, fg=DEEP),
            ], spacing=10), padding=18),
        ]

    @staticmethod
    def _switch_row(title, subtitle, value, on_change):
        return ft.Row(
            [
                ft.Column([label(title, 16, W600), label(subtitle, 13, color=MUTED)], spacing=2, expand=True),
                ft.Switch(value=value, active_color=GREEN, on_change=on_change),
            ]
        )


async def main(page: ft.Page):
    store = Store()
    notifications = ftn.Notifications()
    app = App(page, store, notifications)
    app.start()
    # نعيد الجدولة كل فتحة: يضمن إن التذكير باقي بعد التحديثات أو تغيير المنطقة الزمنية.
    await app.apply_reminder()


if __name__ == "__main__":
    ft.run(main)
