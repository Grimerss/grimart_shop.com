"""Unit tests for GRIMART_SHOP pricing, deep-links, SQLite storage, and bot flows."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from bot.config import load_config
from bot.handlers import BotRouter
from bot.pricing import calculate_order_price, parse_start_deeplink
from bot.storage import ShopStorage


class FakeTelegramAPI:
    """In-memory stub recording outgoing Telegram API calls."""

    def __init__(self):
        self.sent_messages = []
        self.edited_messages = []
        self.sent_photos = []
        self.sent_documents = []
        self.callbacks = []

    def send_message(self, chat_id, text, reply_markup=None, parse_mode="HTML"):
        self.sent_messages.append(
            {"chat_id": chat_id, "text": text, "reply_markup": reply_markup, "parse_mode": parse_mode}
        )

    def edit_message_text(self, chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
        self.edited_messages.append(
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
                "reply_markup": reply_markup,
            }
        )

    def send_photo(self, chat_id, photo_file_id, caption="", reply_markup=None, parse_mode="HTML"):
        self.sent_photos.append({"chat_id": chat_id, "file_id": photo_file_id, "caption": caption})

    def send_document(self, chat_id, document_file_id, caption="", reply_markup=None, parse_mode="HTML"):
        self.sent_documents.append({"chat_id": chat_id, "file_id": document_file_id, "caption": caption})

    def answer_callback_query(self, callback_query_id, text=""):
        self.callbacks.append((callback_query_id, text))


class GrimartBotFlowTests(unittest.TestCase):
    def setUp(self):
        base_cfg = load_config(Path(__file__).resolve().parent.parent)
        self.config = base_cfg.__class__(
            bot_token="test-token",
            admin_chat_ids=[999],
            brand_name=base_cfg.brand_name,
            city=base_cfg.city,
            currency=base_cfg.currency,
            mode=base_cfg.mode,
            preorder_discount_percent=base_cfg.preorder_discount_percent,
            instagram_handle=base_cfg.instagram_handle,
            instagram_url=base_cfg.instagram_url,
            manager_username=base_cfg.manager_username,
            site_url=base_cfg.site_url,
            db_path=Path(":memory:"),
            garments=base_cfg.garments,
            print_variants=base_cfg.print_variants,
            bulk_discounts=base_cfg.bulk_discounts,
        )
        self.storage = ShopStorage(Path(":memory:"))
        self.api = FakeTelegramAPI()
        self.router = BotRouter(self.config, self.storage, self.api)

    def tearDown(self):
        self.storage.close()

    def test_exact_grimart_matrix_and_discounts(self):
        # Preorder mode applies 10% discount on 1 item: 540 * 0.9 = 486
        tee_a4 = calculate_order_price(self.config, "tshirt", "a4_1", 1, custom_design=False)
        self.assertEqual(tee_a4.unit_raw, 540)
        self.assertEqual(tee_a4.discount_percent, 10)
        self.assertEqual(tee_a4.total, 486)

        # Custom design hoodie A4: 1310 + 280 = 1590 raw
        hoodie_custom = calculate_order_price(self.config, "hoodie", "a4_1", 10, custom_design=True)
        self.assertEqual(hoodie_custom.unit_raw, 1590)
        self.assertEqual(hoodie_custom.discount_percent, 15)
        self.assertEqual(hoodie_custom.unit_final, 1352)

    def test_deeplink_parsing(self):
        self.assertEqual(
            parse_start_deeplink(self.config, "o--hoodie--a3_2--5--1"),
            ("hoodie", "a3_2", 5, True),
        )
        self.assertIsNone(parse_start_deeplink(self.config, "o--unknown--a3_1--5--0"))

    def test_full_order_wizard_with_photo_and_admin_status(self):
        user = {"id": 101, "username": "alex_test", "first_name": "Alex"}

        self.router.handle_update(
            {"message": {"chat": {"id": 101}, "from": user, "text": "/start o--hoodie--a4_1--5--1"}}
        )
        state, draft = self.storage.get_session(101)
        self.assertEqual(state, "choose_color")
        self.assertTrue(draft["custom_design"])

        self.router.handle_update(
            {
                "callback_query": {
                    "id": "cb1",
                    "from": user,
                    "message": {"chat": {"id": 101}, "message_id": 10},
                    "data": "order:c:Синій",
                }
            }
        )
        state, _ = self.storage.get_session(101)
        self.assertEqual(state, "await_design")

        self.router.handle_update(
            {
                "message": {
                    "chat": {"id": 101},
                    "from": user,
                    "photo": [{"file_id": "small"}, {"file_id": "large_img_id"}],
                    "caption": "Spider logo",
                }
            }
        )
        state, _ = self.storage.get_session(101)
        self.assertEqual(state, "await_contact")

        self.router.handle_update(
            {
                "callback_query": {
                    "id": "cb2",
                    "from": user,
                    "message": {"chat": {"id": 101}, "message_id": 11},
                    "data": "order:use_tg",
                }
            }
        )
        orders = self.storage.get_user_orders(101)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["photo_file_id"], "large_img_id")
        self.assertIn("[Інд. дизайн]", orders[0]["design_note"])
        self.assertEqual(len(self.api.sent_photos), 1)

        order_id = orders[0]["id"]
        admin_user = {"id": 999, "username": "owner", "first_name": "Owner"}
        self.router.handle_update(
            {
                "callback_query": {
                    "id": "cb3",
                    "from": admin_user,
                    "message": {"chat": {"id": 999}, "message_id": 50},
                    "data": f"adm:status:{order_id}:in_progress",
                }
            }
        )
        self.assertEqual(self.storage.get_order(order_id)["status"], "in_progress")

    def test_waitlist_and_admin_stats(self):
        user = {"id": 202, "username": "kate", "first_name": "Kate"}
        self.router.handle_update(
            {
                "callback_query": {
                    "id": "cb_w",
                    "from": user,
                    "message": {"chat": {"id": 202}, "message_id": 1},
                    "data": "menu:waitlist",
                }
            }
        )
        self.assertEqual(self.storage.get_stats()["waitlist_count"], 1)

        admin_user = {"id": 999, "username": "owner", "first_name": "Owner"}
        self.router.handle_update(
            {"message": {"chat": {"id": 999}, "from": admin_user, "text": "/admin"}}
        )
        self.assertIn("У листі очікування до запуску: <b>1</b>", self.api.sent_messages[-1]["text"])


if __name__ == "__main__":
    unittest.main()
