# GRIMART_SHOP — Сайт-визитка и Telegram-бот для DTF-магазина

Проект настроен под фирменный стиль, логотипы и прайс **GRIMART_SHOP** (`@grimart_shop`).

## Что внутри
- **`site/`** — сайт-визитка в фирменных сине-чёрных цветах с вашими логотипами (`site/assets/`), 3D-худи, схемой A4/A3 и онлайн-калькулятором.
- **`bot/`** — Telegram-бот на чистом Python 3.9 (без сторонних библиотек) с приёмом макетов, расчётом по прайсу, листом ожидания к запуску станка и уведомлениями админу.

---

## 1. Настройка контактов и режима работы
Откройте `site/config.js` и `bot/shop_config.json`:
- Укажите ваш `telegramManagerUsername` / `manager_username` и `telegramBotUsername` (после создания бота у `@BotFather`).
- Пока копите на станок, стоит `"mode": "preorder"` (скидка −10% и лист ожидания к запуску). Когда станок будет запущен, поменяйте на `"open"`.

---

## 2. Посмотреть сайт на Mac
```bash
cd site
python3 -m http.server 8080
```
Откройте в браузере `http://localhost:8080`.

---

## 3. Запустить Telegram-бота
1. В Telegram создайте бота через `@BotFather` (`/newbot`) и скопируйте токен.
2. Узнайте свой Telegram ID через `@userinfobot`.
3. Скопируйте `bot/.env.example` в `bot/.env` и впишите `BOT_TOKEN` и `ADMIN_CHAT_ID`.
4. В `site/config.js` впишите `telegramBotUsername` (без `@`).
5. Запустите бота:
   ```bash
   python3 bot/bot.py
   ```

---

## 4. Автотесты бота
```bash
python3 -m unittest discover -s bot/tests
```
