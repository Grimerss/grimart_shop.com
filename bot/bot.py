"""Entry point for running the DTF Print Shop Telegram bot via long polling."""

from pathlib import Path
import sys
import time

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.config import load_config
from bot.handlers import BotRouter
from bot.storage import ShopStorage
from bot.telegram_api import TelegramAPIError, TelegramClient


def main() -> None:
    config = load_config()
    if not config.bot_token:
        print(
            "Ошибка: не задан BOT_TOKEN.\n"
            "Скопируйте bot/.env.example в bot/.env и впишите токен от @BotFather."
        )
        sys.exit(1)

    storage = ShopStorage(config.db_path)
    api = TelegramClient(config.bot_token)
    router = BotRouter(config, storage, api)

    print(f"Бот {config.brand_name} запущен. Нажмите Ctrl+C для остановки.")
    offset = None
    try:
        while True:
            try:
                updates = api.get_updates(offset=offset, timeout=30)
                for update in updates:
                    offset = update["update_id"] + 1
                    try:
                        router.handle_update(update)
                    except Exception as exc:  # noqa: BLE001 - keep polling loop alive
                        print(f"Ошибка обработки апдейта {update.get('update_id')}: {exc}")
            except TelegramAPIError as exc:
                print(f"Сетевая ошибка Telegram API: {exc}. Повтор через 3 сек...")
                time.sleep(3)
    except KeyboardInterrupt:
        print("\nОстановка бота...")
    finally:
        storage.close()


if __name__ == "__main__":
    main()
