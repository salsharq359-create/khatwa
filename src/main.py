"""خطوة: واجهة Flet 1.x مع تذكير يومي (flet-notifications).

ملاحظة: هذا الملف أُعيدت كتابته بعد ما انكتب فوق الأصل بالغلط. المنطق (store.py) مطابق للأصل،
والواجهة نفس الشاشات والألوان والنصوص، لكن الكود نفسه كتابة جديدة مو نسخة حرفية.
"""
from datetime import datetime, time, timedelta

import flet as ft
import flet_notifications as ftn

from store import FOCUSES, Store
import it_ethics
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


def card(content, bgcolor=WHITE, border=True, padding=20, radius=20, **kw):
    return ft.Container(
        content=content,
        bgcolor=bgcolor,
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
                    color={ft.ControlState.DISABLED: DARK_GREEN, ft.ControlState.DEFAULT: fg},
                    shape=ft.RoundedRectangleBorder(radius=16),
                    text_style=ft.TextStyle(size=17, weight=W700),
                ),
            )
        ]
    )


class App:
    """كل الحالة في Store، والواجهة بس ترسم وتنادي الإجراءات."""

    def __init__(self, page: ft.Page, store: Store, notifications):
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
        self.learn_section = "lh"  # lh | tm
        self.tm_meeting = None
        self.tm_answers = {}

        # الحقول كائنات ثابتة عشان النص المكتوب ما يضيع لما نعيد الرسم.
        self.name_field = ft.TextField(hint_text="اكتب اسمك", filled=True, bgcolor=WHITE, border_radius=14)
        self.thought_field = ft.TextField(
            hint_text="مثال: ما أقدر أخلص شي", filled=True, bgcolor=WHITE, border_radius=14,
            text_style=ft.TextStyle(size=17, weight=W600),
        )
        self.evidence_field = self._multiline("شنو الشي اللي يخليك تصدق الفكرة؟")
        self.alt_field = self._multiline("جملة أرحم وأقرب للحقيقة")
        self.step_field = self._multiline("شي تسويه في 5 دقايق")
        self.review_field = self._multiline("شنو لاحظتي أو تعلمتي هذا الأسبوع؟")

        self.body = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
        self.nav = ft.NavigationBar(
            selected_index=0,
            on_change=lambda e: self.goto_tab(int(e.control.selected_index)),
            bgcolor=WHITE,
            indicator_color=MINT,
            destinations=[
                ft.NavigationBarDestination(icon=ft.Icons.HOME_OUTLINED, selected_icon=ft.Icons.HOME, label=TABS[0]),
                ft.NavigationBarDestination(icon=ft.Icons.EDIT_OUTLINED, selected_icon=ft.Icons.EDIT, label=TABS[1]),
                ft.NavigationBarDestination(icon=ft.Icons.CHECK_CIRCLE_OUTLINE, selected_icon=ft.Icons.CHECK_CIRCLE, label=TABS[2]),
                ft.NavigationBarDestination(icon=ft.Icons.MOOD_OUTLINED, selected_icon=ft.Icons.MOOD, label=TABS[3]),
                ft.NavigationBarDestination(icon=ft.Icons.MENU_BOOK_OUTLINED, selected_icon=ft.Icons.MENU_BOOK, label=TABS[4]),
            ],
        )

    @staticmethod
    def _multiline(hint):
        return ft.TextField(
            hint_text=hint, multiline=True, min_lines=2, max_lines=3,
            filled=True, bgcolor=WHITE, border_radius=14,
        )

    # ---------- الإقلاع والرسم ----------
    def start(self):
        p = self.page
        p.title = "خطوة"
        p.rtl = True
        p.bgcolor = BG
        p.padding = 0
        p.theme = ft.Theme(color_scheme_seed=GREEN)
        p.theme_mode = ft.ThemeMode.LIGHT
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
        self.render()

    def render(self):
        s = self.store
        if not s.onboarded:
            self.page.navigation_bar = None
            controls = self.welcome_view()
        elif self.screen == "settings":
            self.page.navigation_bar = None
            controls = self.settings_view()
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

    def open_meeting(self, i):
        self.tm_meeting = i
        self.tm_answers = {}
        self.render()

    def answer_tm(self, q: int, choice: int):
        if q in self.tm_answers:
            return
        self.tm_answers[q] = choice
        quiz = it_ethics.MEETINGS[self.tm_meeting]["quiz"]
        if len(self.tm_answers) == len(quiz):
            right = sum(1 for k, c in self.tm_answers.items() if c == quiz[k][2])
            self.store.tm_record(self.tm_meeting, right, len(quiz))
        self.render()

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
            big_button("سويتها، عاش عليك" if done else "سويتها", self.complete, bg=WHITE, fg=DARK_GREEN, disabled=done),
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
            card(
                ft.Column(
                    [
                        ft.Row([label("هذا الأسبوع", 16, W600), label("ما بدأنا بعد" if s.week_count == 0 else days_text(s.week_count), 14, color=MUTED)],
                               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        dots,
                        label("كل خطوة تحسب، حتى الصغيرة.", 14, color=MUTED),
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
        history = self.store.data["thoughts"][:5]
        if history:
            items.append(label("أفكار سابقة", 14, W600, MUTED))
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
        for a in items:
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
                   label("7 لقاءات: ملخص ومصطلحات واختبار قصير لكل لقاء.", 14, color=MUTED)]
            for i, m in enumerate(it_ethics.MEETINGS):
                best = self.store.tm_best(i)
                sub = f"أفضل نتيجة: {best[0]} من {best[1]}" if best else "لسا ما جربتي الاختبار"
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
        out.append(label("اختبار قصير", 14, W600, MUTED))
        for qi, (text, opts, correct, why) in enumerate(m["quiz"]):
            chosen = self.tm_answers.get(qi)
            out.append(label(f"{qi + 1}. {text}", 15, W600))
            for oi, opt in enumerate(opts):
                bg, mark = WHITE, ""
                if chosen is not None:
                    if oi == correct:
                        bg, mark = SOFT, "✓ "
                    elif oi == chosen:
                        bg, mark = "#F6DDD6", "✗ "
                out.append(card(label(mark + opt, 14, color=INK), bgcolor=bg, padding=12, radius=14, ink=True,
                                on_click=lambda e, qi=qi, oi=oi: self.answer_tm(qi, oi)))
            if chosen is not None:
                out.append(label(("صح. " if chosen == correct else "مو صح. ") + why, 13, color=SUB))
        if len(self.tm_answers) == len(m["quiz"]):
            right = sum(1 for k, c in self.tm_answers.items() if c == m["quiz"][k][2])
            out.append(card(label(f"نتيجتك: {right} من {len(m['quiz'])}", 16, W700, DARK_GREEN),
                            bgcolor=MINT, border=False, padding=14, radius=16))
            out.append(big_button("أعيدي الاختبار", lambda e: self.open_meeting(self.tm_meeting)))
        return out

    def learn_view(self):
        chips = ft.Row(spacing=10, controls=[
            ft.Chip(label=ft.Text(t), selected=(self.learn_section == k), show_checkmark=False,
                    selected_color=MINT, on_click=lambda e, k=k: self.set_section(k))
            for k, t in (("lh", "العجز المتعلم"), ("tm", "أخلاقيات التقنية"))])
        if self.learn_section == "tm":
            return [label("تعلّم", 26, W700), chips, *self.tm_view()]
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
