"""Update routing, order conversation FSM, and admin controls for GRIMART_SHOP."""

import html
from typing import Any, Dict, List, Optional, Tuple

from .config import BotConfig
from .pricing import calculate_order_price, parse_start_deeplink
from .storage import ShopStorage
from .telegram_api import TelegramAPIError

COLORS = ["Чорний", "Білий", "Синій", "Графіт", "Інший"]
QUICK_QTYS = [1, 2, 5, 10, 20]

STATUS_LABELS = {
    "new": "🆕 Нова",
    "in_progress": "🛠 В роботі",
    "done": "✅ Готово",
    "cancelled": "❌ Скасовано",
}


def _kb(rows: List[List[Dict[str, str]]]) -> Dict[str, Any]:
    return {"inline_keyboard": rows}


def _btn(text: str, callback_data: str) -> Dict[str, str]:
    return {"text": text, "callback_data": callback_data}


def _user_meta(user_obj: Dict[str, Any]) -> Tuple[str, str]:
    username = user_obj.get("username") or ""
    first = user_obj.get("first_name") or ""
    last = user_obj.get("last_name") or ""
    full_name = f"{first} {last}".strip() or username or "Клієнт"
    return username, full_name


class BotRouter:
    """Routes Telegram message and callback updates for the GRIMART_SHOP bot."""

    def __init__(self, config: BotConfig, storage: ShopStorage, api: Any):
        self.config = config
        self.storage = storage
        self.api = api

    def handle_update(self, update: Dict[str, Any]) -> None:
        if "callback_query" in update:
            self._handle_callback(update["callback_query"])
        elif "message" in update:
            self._handle_message(update["message"])

    def _main_menu_markup(self) -> Dict[str, Any]:
        order_label = (
            "👕 Передзамовлення / Розрахунок"
            if self.config.mode == "preorder"
            else "👕 Оформити замовлення"
        )
        rows = [
            [_btn(order_label, "menu:order")],
            [_btn("💰 Прайс-лист", "menu:price"), _btn("ℹ️ Про DTF-друк", "menu:info")],
            [_btn("📦 Мої заявки", "menu:my_orders")],
        ]
        if self.config.mode == "preorder":
            rows.append([_btn("🔔 Записатися на запуск (−10%)", "menu:waitlist")])
        return _kb(rows)

    def _send_home(
        self, chat_id: int, full_name: str, edit_msg_id: Optional[int] = None
    ) -> None:
        safe_name = html.escape(full_name)
        safe_brand = html.escape(self.config.brand_name)
        if self.config.mode == "preorder":
            status_line = (
                f"🛠 <b>Зараз оновлюємо обладнання та готуємо перезапуск станка.</b>\n"
                f"Ви можете вже зараз розрахувати ціну, залишити передзамовлення або записатися у лист очікування зі знижкою <b>−{self.config.preorder_discount_percent}%</b>."
            )
        else:
            status_line = "🔥 Приймаємо замовлення від 1 штуки на вашому одязі та наших речах."

        text = (
            f"Привіт, {safe_name}! Це бот <b>{safe_brand}</b> ({html.escape(self.config.instagram_handle)}).\n\n"
            f"{status_line}\n\n"
            "Обери дію нижче:"
        )
        markup = self._main_menu_markup()
        if edit_msg_id:
            self.api.edit_message_text(chat_id, edit_msg_id, text, reply_markup=markup)
        else:
            self.api.send_message(chat_id, text, reply_markup=markup)

    def _garment_keyboard(self) -> Dict[str, Any]:
        rows: List[List[Dict[str, str]]] = []
        for g in self.config.garments:
            min_price = min(g.prices.values())
            rows.append([_btn(f"{g.name} (від {min_price} {self.config.currency})", f"order:g:{g.id}")])
        rows.append([_btn("⬅️ В меню", "menu:home")])
        return _kb(rows)

    def _variant_keyboard(self, garment_id: str) -> Dict[str, Any]:
        garment = self.config.garment_map()[garment_id]
        rows = [
            [_btn(f"{v.name} — {garment.prices[v.id]} {self.config.currency}", f"order:v:{v.id}")]
            for v in self.config.print_variants
        ]
        rows.append([_btn("⬅️ Назад до вибору речі", "menu:order")])
        return _kb(rows)

    def _design_type_keyboard(self, garment_id: str) -> Dict[str, Any]:
        fee = self.config.garment_map()[garment_id].custom_design_fee
        rows = [
            [_btn("🎨 У мене є готовий макет / картинка", "order:dt:0")],
            [_btn(f"✨ Потрібен індивідуальний дизайн (+{fee} {self.config.currency})", "order:dt:1")],
            [_btn("⬅️ В меню", "menu:home")],
        ]
        return _kb(rows)

    def _color_keyboard(self) -> Dict[str, Any]:
        rows = [[_btn(color, f"order:c:{color}")] for color in COLORS]
        rows.append([_btn("⬅️ В меню", "menu:home")])
        return _kb(rows)

    def _qty_keyboard(self) -> Dict[str, Any]:
        qty_buttons = [_btn(f"{q} шт.", f"order:q:{q}") for q in QUICK_QTYS]
        rows = [
            qty_buttons[:3],
            qty_buttons[3:],
            [_btn("⬅️ В меню", "menu:home")],
        ]
        return _kb(rows)

    def _ask_color(
        self,
        chat_id: int,
        draft: Dict[str, Any],
        edit_msg_id: Optional[int] = None,
        prefix: str = "",
    ) -> None:
        g_name = html.escape(self.config.garment_map()[draft["garment_id"]].name)
        v_name = html.escape(self.config.variant_map()[draft["variant_id"]].name)
        text = (
            f"{prefix}"
            f"Виріб: <b>{g_name}</b>\n"
            f"Формат: <b>{v_name}</b>\n\n"
            "Оберіть <b>колір виробу</b>:"
        )
        markup = self._color_keyboard()
        if edit_msg_id:
            self.api.edit_message_text(chat_id, edit_msg_id, text, reply_markup=markup)
        else:
            self.api.send_message(chat_id, text, reply_markup=markup)

    def _ask_design(
        self, chat_id: int, draft: Dict[str, Any], edit_msg_id: Optional[int] = None
    ) -> None:
        calc = calculate_order_price(
            self.config,
            draft["garment_id"],
            draft["variant_id"],
            draft["qty"],
            bool(draft.get("custom_design", False)),
        )
        discount_line = (
            f"\n• Знижка: <b>−{calc.discount_percent}%</b>"
            if calc.discount_percent
            else ""
        )
        design_type_label = "Індивідуальний дизайн" if calc.custom_design else "Готовий макет"
        text = (
            "📊 <b>Попередній розрахунок:</b>\n"
            f"• Виріб: {html.escape(calc.garment.name)}\n"
            f"• Формат: {html.escape(calc.variant.name)}\n"
            f"• Колір: {html.escape(draft['color'])}\n"
            f"• Дизайн: {design_type_label}\n"
            f"• Кількість: {calc.qty} шт.{discount_line}\n"
            f"• Разом: <b>{calc.total} {html.escape(self.config.currency)}</b>\n\n"
            "Тепер <b>надішліть фото / файл принта</b> або опишіть текстом, що хочете надрукувати."
        )
        markup = _kb(
            [
                [_btn("Пропустити / обговорити з менеджером", "order:skip_design")],
                [_btn("❌ Скасувати", "menu:home")],
            ]
        )
        if edit_msg_id:
            self.api.edit_message_text(chat_id, edit_msg_id, text, reply_markup=markup)
        else:
            self.api.send_message(chat_id, text, reply_markup=markup)

    def _ask_contact(
        self, chat_id: int, username: str, edit_msg_id: Optional[int] = None
    ) -> None:
        rows: List[List[Dict[str, str]]] = []
        if username:
            rows.append([_btn(f"Залишити мій @{username}", "order:use_tg")])
        rows.append([_btn("❌ Скасувати", "menu:home")])
        text = (
            "Останній крок! Напишіть, як з вами зв’язатися та місто/відділення для доставки "
            "(або натисніть кнопку нижче):"
        )
        markup = _kb(rows)
        if edit_msg_id:
            self.api.edit_message_text(chat_id, edit_msg_id, text, reply_markup=markup)
        else:
            self.api.send_message(chat_id, text, reply_markup=markup)

    def _finalize_order(
        self,
        chat_id: int,
        username: str,
        full_name: str,
        draft: Dict[str, Any],
        contact_info: str,
    ) -> None:
        is_custom = bool(draft.get("custom_design", False))
        calc = calculate_order_price(
            self.config,
            draft["garment_id"],
            draft["variant_id"],
            draft["qty"],
            is_custom,
        )
        design_prefix = "[Інд. дизайн] " if is_custom else ""
        design_note = f"{design_prefix}{draft.get('design_note', '')}".strip()

        order_id = self.storage.create_order(
            {
                "chat_id": chat_id,
                "username": username,
                "customer_name": full_name,
                "garment_id": calc.garment.id,
                "garment_name": calc.garment.name,
                "size_id": calc.variant.id,
                "size_name": calc.variant.name,
                "color": draft.get("color", "Не вказано"),
                "qty": calc.qty,
                "total_price": calc.total,
                "currency": self.config.currency,
                "design_note": design_note,
                "photo_file_id": draft.get("photo_file_id", ""),
                "contact_info": contact_info,
            }
        )
        self.storage.upsert_session(chat_id, username, full_name, state="idle", draft={})

        user_msg = (
            f"✅ <b>Заявку #{order_id} прийнято!</b>\n\n"
            f"• Виріб: {html.escape(calc.garment.name)} ({html.escape(draft.get('color', ''))})\n"
            f"• Формат: {html.escape(calc.variant.name)}\n"
            f"• Кількість: {calc.qty} шт.\n"
            f"• Сума: <b>{calc.total} {html.escape(self.config.currency)}</b>\n\n"
            "Ми переглянемо макет і напишемо вам найближчим часом."
        )
        self.api.send_message(chat_id, user_msg, reply_markup=self._main_menu_markup())
        self._notify_admins_new_order(order_id, draft)

    def _notify_admins_new_order(self, order_id: int, draft: Dict[str, Any]) -> None:
        order = self.storage.get_order(order_id)
        if not order or not self.config.admin_chat_ids:
            return
        user_tag = f"@{order['username']}" if order["username"] else f"id:{order['chat_id']}"
        admin_text = (
            f"🔥 <b>Нова заявка #{order_id}</b> ({STATUS_LABELS.get(order['status'], order['status'])})\n"
            f"👤 Клієнт: {html.escape(order['customer_name'])} ({html.escape(user_tag)})\n"
            f"👕 Виріб: {html.escape(order['garment_name'])} · {html.escape(order['color'])}\n"
            f"📐 Формат: {html.escape(order['size_name'])}\n"
            f"🔢 Кількість: {order['qty']} шт.\n"
            f"💵 Сума: <b>{order['total_price']} {html.escape(order['currency'])}</b>\n"
            f"📞 Контакт: {html.escape(order['contact_info'])}\n"
            f"🎨 Макет: {html.escape(order['design_note'] or 'без опису')}"
        )
        admin_markup = _kb(
            [
                [
                    _btn("🛠 В роботу", f"adm:status:{order_id}:in_progress"),
                    _btn("✅ Готово", f"adm:status:{order_id}:done"),
                ],
                [_btn("❌ Скасувати", f"adm:status:{order_id}:cancelled")],
            ]
        )
        doc_id = draft.get("document_file_id", "")
        photo_id = order.get("photo_file_id", "")
        for admin_id in self.config.admin_chat_ids:
            try:
                self.api.send_message(admin_id, admin_text, reply_markup=admin_markup)
                if photo_id:
                    self.api.send_photo(admin_id, photo_id, caption=f"Макет до заявки #{order_id}")
                elif doc_id:
                    self.api.send_document(admin_id, doc_id, caption=f"Файл макета до заявки #{order_id}")
            except TelegramAPIError:
                continue

    def _handle_message(self, msg: Dict[str, Any]) -> None:
        chat_id = msg["chat"]["id"]
        username, full_name = _user_meta(msg.get("from", {}))
        text = (msg.get("text") or "").strip()

        if text.startswith("/start"):
            parts = text.split(maxsplit=1)
            payload = parts[1].strip() if len(parts) > 1 else ""
            parsed = parse_start_deeplink(self.config, payload)
            if parsed:
                g_id, v_id, qty, is_custom = parsed
                draft = {
                    "garment_id": g_id,
                    "variant_id": v_id,
                    "qty": qty,
                    "custom_design": is_custom,
                }
                self.storage.upsert_session(
                    chat_id, username, full_name, state="choose_color", draft=draft
                )
                self._ask_color(
                    chat_id,
                    draft,
                    prefix=f"✅ Підтягнули ваш розрахунок із сайту (<b>{qty} шт.</b>)!\n\n",
                )
                return

            self.storage.upsert_session(chat_id, username, full_name, state="idle", draft={})
            self._send_home(chat_id, full_name)
            return

        if text == "/admin":
            self._handle_admin_command(chat_id)
            return

        state, draft = self.storage.get_session(chat_id)

        if state == "choose_qty":
            try:
                qty = int(text)
            except ValueError:
                self.api.send_message(chat_id, "Введіть ціле число від 1 до 500 або оберіть кнопку вище.")
                return
            if not 1 <= qty <= 500:
                self.api.send_message(chat_id, "Кількість має бути від 1 до 500.")
                return
            draft["qty"] = qty
            self.storage.upsert_session(chat_id, username, full_name, state="await_design", draft=draft)
            self._ask_design(chat_id, draft)
            return

        if state == "await_design":
            photos = msg.get("photo")
            doc = msg.get("document")
            if photos:
                draft["photo_file_id"] = photos[-1]["file_id"]
                draft["design_note"] = (msg.get("caption") or "Фото макета прикріплено").strip()
            elif doc:
                draft["document_file_id"] = doc["file_id"]
                file_name = doc.get("file_name") or "файл"
                caption = (msg.get("caption") or "").strip()
                draft["design_note"] = f"Документ: {file_name}" + (f" ({caption})" if caption else "")
            elif text:
                draft["design_note"] = text
            else:
                self.api.send_message(chat_id, "Надішліть картинку, файл або текстовий опис принта.")
                return

            self.storage.upsert_session(chat_id, username, full_name, state="await_contact", draft=draft)
            self._ask_contact(chat_id, username)
            return

        if state == "await_contact":
            if not text:
                self.api.send_message(chat_id, "Напишіть текстом контакти для зв’язку (або натисніть кнопку вище).")
                return
            self._finalize_order(chat_id, username, full_name, draft, text)
            return

        self.storage.upsert_session(chat_id, username, full_name)
        self._send_home(chat_id, full_name)

    def _handle_admin_command(self, chat_id: int) -> None:
        if chat_id not in self.config.admin_chat_ids:
            self.api.send_message(chat_id, "Ця команда доступна лише адміністратору магазину.")
            return
        stats = self.storage.get_stats()
        by_st = stats["orders_by_status"]
        lines = [
            f"📊 <b>Статистика {html.escape(self.config.brand_name)}</b>",
            f"• Усього заявок: <b>{stats['total_orders']}</b>",
            f"• Нових: {by_st.get('new', 0)} | В роботі: {by_st.get('in_progress', 0)} | Готово: {by_st.get('done', 0)}",
            f"• У листі очікування до запуску: <b>{stats['waitlist_count']}</b>",
        ]
        if stats["recent_orders"]:
            lines.append("\n<b>Останні заявки:</b>")
            for o in stats["recent_orders"]:
                u = f"@{o['username']}" if o["username"] else "без ніку"
                lines.append(
                    f"#{o['id']} · {html.escape(o['garment_name'])} ×{o['qty']} "
                    f"({o['total_price']} {html.escape(o['currency'])}) — {STATUS_LABELS.get(o['status'], o['status'])} · {html.escape(u)}"
                )
        self.api.send_message(chat_id, "\n".join(lines))

    def _handle_callback(self, cb: Dict[str, Any]) -> None:
        cb_id = cb["id"]
        msg = cb.get("message") or {}
        chat_id = msg["chat"]["id"]
        msg_id = msg["message_id"]
        username, full_name = _user_meta(cb.get("from", {}))
        data = cb.get("data") or ""

        self.api.answer_callback_query(cb_id)
        state, draft = self.storage.get_session(chat_id)

        if data == "menu:home":
            self.storage.upsert_session(chat_id, username, full_name, state="idle", draft={})
            self._send_home(chat_id, full_name, edit_msg_id=msg_id)
            return

        if data == "menu:order":
            self.storage.upsert_session(chat_id, username, full_name, state="choose_garment", draft={})
            self.api.edit_message_text(
                chat_id,
                msg_id,
                "👕 <b>Крок 1.</b> Оберіть виріб для друку:",
                reply_markup=self._garment_keyboard(),
            )
            return

        if data == "menu:price":
            self._show_price_list(chat_id, msg_id)
            return

        if data == "menu:info":
            self._show_dtf_info(chat_id, msg_id)
            return

        if data == "menu:my_orders":
            self._show_my_orders(chat_id, msg_id)
            return

        if data == "menu:waitlist":
            self._handle_waitlist(chat_id, msg_id, username, full_name)
            return

        if data.startswith("order:g:"):
            garment_id = data.split(":", 2)[2]
            if garment_id not in self.config.garment_map():
                return
            draft = {"garment_id": garment_id}
            self.storage.upsert_session(chat_id, username, full_name, state="choose_variant", draft=draft)
            self.api.edit_message_text(
                chat_id,
                msg_id,
                "📐 <b>Крок 2.</b> Оберіть формат і сторони друку:",
                reply_markup=self._variant_keyboard(garment_id),
            )
            return

        if data.startswith("order:v:"):
            variant_id = data.split(":", 2)[2]
            if variant_id not in self.config.variant_map() or "garment_id" not in draft:
                return
            draft["variant_id"] = variant_id
            self.storage.upsert_session(chat_id, username, full_name, state="choose_design_type", draft=draft)
            self.api.edit_message_text(
                chat_id,
                msg_id,
                "🎨 <b>Крок 3.</b> Є готовий макет чи потрібен індивідуальний дизайн?",
                reply_markup=self._design_type_keyboard(draft["garment_id"]),
            )
            return

        if data.startswith("order:dt:"):
            if "garment_id" not in draft or "variant_id" not in draft:
                return
            draft["custom_design"] = data.split(":", 2)[2] == "1"
            self.storage.upsert_session(chat_id, username, full_name, state="choose_color", draft=draft)
            self._ask_color(chat_id, draft, edit_msg_id=msg_id)
            return

        if data.startswith("order:c:"):
            color = data.split(":", 2)[2]
            if "garment_id" not in draft or "variant_id" not in draft:
                return
            draft["color"] = color
            if "qty" in draft:
                self.storage.upsert_session(chat_id, username, full_name, state="await_design", draft=draft)
                self._ask_design(chat_id, draft, edit_msg_id=msg_id)
                return

            self.storage.upsert_session(chat_id, username, full_name, state="choose_qty", draft=draft)
            self.api.edit_message_text(
                chat_id,
                msg_id,
                "🔢 <b>Оберіть кількість штук</b> (або напишіть число в чат):",
                reply_markup=self._qty_keyboard(),
            )
            return

        if data.startswith("order:q:"):
            if "garment_id" not in draft or "variant_id" not in draft:
                return
            qty = int(data.split(":", 2)[2])
            draft["qty"] = qty
            draft.setdefault("color", "Не вказано")
            self.storage.upsert_session(chat_id, username, full_name, state="await_design", draft=draft)
            self._ask_design(chat_id, draft, edit_msg_id=msg_id)
            return

        if data == "order:skip_design":
            if state != "await_design":
                return
            draft["design_note"] = "Обговорити макет з менеджером"
            self.storage.upsert_session(chat_id, username, full_name, state="await_contact", draft=draft)
            self._ask_contact(chat_id, username, edit_msg_id=msg_id)
            return

        if data == "order:use_tg":
            if state != "await_contact":
                return
            contact = f"Telegram @{username}" if username else f"Telegram ID {chat_id}"
            self._finalize_order(chat_id, username, full_name, draft, contact)
            return

        if data.startswith("adm:status:"):
            self._handle_admin_status_change(chat_id, msg_id, data)

    def _show_price_list(self, chat_id: int, msg_id: int) -> None:
        cur = html.escape(self.config.currency)
        sections = []
        for g in self.config.garments:
            lines = [f"<b>{html.escape(g.name)}:</b>"]
            for v in self.config.print_variants:
                lines.append(f"• {html.escape(v.name)}: <b>{g.prices[v.id]} {cur}</b>")
            if g.custom_design_fee:
                lines.append(f"• Індивідуальний дизайн: <b>+{g.custom_design_fee} {cur}</b>")
            sections.append("\n".join(lines))

        discounts_lines = ", ".join(
            f"від {d.min_qty} шт. (−{d.percent}%)"
            for d in sorted(self.config.bulk_discounts, key=lambda r: r.min_qty)
        )
        preorder_note = (
            f"\n🔥 <b>Діє знижка −{self.config.preorder_discount_percent}% на передзамовлення до запуску!</b>"
            if self.config.mode == "preorder"
            else ""
        )
        text = (
            f"💰 <b>Прайс-лист {html.escape(self.config.brand_name)}</b>\n\n"
            + "\n\n".join(sections)
            + f"\n\n<b>Знижки на тираж:</b> {html.escape(discounts_lines)}{preorder_note}"
        )
        markup = _kb([[_btn("👕 Розрахувати / замовити", "menu:order")], [_btn("⬅️ В меню", "menu:home")]])
        self.api.edit_message_text(chat_id, msg_id, text, reply_markup=markup)

    def _show_dtf_info(self, chat_id: int, msg_id: int) -> None:
        text = (
            f"ℹ️ <b>Про DTF-друк у {html.escape(self.config.brand_name)}</b>\n\n"
            "• Яскравий повноколірний перенос на бавовняні та змішані тканини.\n"
            "• Плівка тонка й еластична — не тріскається, витримує 50+ прань.\n"
            "• Догляд: прати навиворіт при 30–40 °C, не прасувати напряму по принту.\n"
            f"• Наш Instagram: {html.escape(self.config.instagram_url)}"
        )
        markup = _kb([[_btn("👕 Замовити", "menu:order")], [_btn("⬅️ В меню", "menu:home")]])
        self.api.edit_message_text(chat_id, msg_id, text, reply_markup=markup)

    def _show_my_orders(self, chat_id: int, msg_id: int) -> None:
        orders = self.storage.get_user_orders(chat_id)
        if not orders:
            text = "📦 У вас поки що немає оформлених заявок."
        else:
            lines = ["📦 <b>Ваші останні заявки:</b>\n"]
            for o in orders:
                st = STATUS_LABELS.get(o["status"], o["status"])
                lines.append(
                    f"<b>#{o['id']}</b> · {html.escape(o['garment_name'])} ×{o['qty']} "
                    f"— <b>{o['total_price']} {html.escape(o['currency'])}</b> ({st})"
                )
            text = "\n".join(lines)
        markup = _kb([[_btn("👕 Нова заявка", "menu:order")], [_btn("⬅️ В меню", "menu:home")]])
        self.api.edit_message_text(chat_id, msg_id, text, reply_markup=markup)

    def _handle_waitlist(
        self, chat_id: int, msg_id: int, username: str, full_name: str
    ) -> None:
        is_new = self.storage.add_to_waitlist(chat_id, username, full_name)
        text = (
            "🔔 <b>Ви у списку очікування!</b>\n\n"
            f"Щойно запустимо новий станок — напишемо першими та закріпимо знижку −{self.config.preorder_discount_percent}% на замовлення."
        )
        self.api.edit_message_text(
            chat_id,
            msg_id,
            text,
            reply_markup=_kb([[_btn("⬅️ В меню", "menu:home")]]),
        )
        if is_new:
            u = f"@{username}" if username else f"id:{chat_id}"
            for admin_id in self.config.admin_chat_ids:
                try:
                    self.api.send_message(
                        admin_id,
                        f"🔔 <b>Новий запис у лист очікування!</b>\n👤 {html.escape(full_name)} ({html.escape(u)})",
                    )
                except TelegramAPIError:
                    continue

    def _handle_admin_status_change(self, chat_id: int, msg_id: int, data: str) -> None:
        if chat_id not in self.config.admin_chat_ids:
            return
        _, _, raw_id, new_status = data.split(":", 3)
        if new_status not in STATUS_LABELS:
            return
        order = self.storage.update_order_status(int(raw_id), new_status)
        if not order:
            return

        label = STATUS_LABELS[new_status]
        user_tag = f"@{order['username']}" if order["username"] else f"id:{order['chat_id']}"
        updated_text = (
            f"Заявка <b>#{order['id']}</b> · Статус: <b>{label}</b>\n"
            f"👤 {html.escape(order['customer_name'])} ({html.escape(user_tag)})\n"
            f"👕 {html.escape(order['garment_name'])} ({html.escape(order['color'])}) ×{order['qty']}\n"
            f"💵 {order['total_price']} {html.escape(order['currency'])}"
        )
        self.api.edit_message_text(chat_id, msg_id, updated_text)
        try:
            self.api.send_message(
                order["chat_id"],
                f"ℹ️ Статус вашої заявки <b>#{order['id']}</b> змінився: <b>{label}</b>",
            )
        except TelegramAPIError:
            pass
