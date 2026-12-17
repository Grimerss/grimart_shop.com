// Єдиний конфіг сайту-візитки GRIMART_SHOP.
// Змініть дані тут — сайт оновиться автоматично.
window.SHOP_CONFIG = {
  brandName: "GRIMART_SHOP",
  tagline: "Обери свій дизайн та замовляй · DTF-друк на одязі",
  city: "Україна",
  currency: "₴",
  telegramBotUsername: "your_grimart_bot", // Замініть на username вашого бота без @
  telegramManagerUsername: "your_manager_nick", // Замініть на ваш Telegram без @
  instagramHandle: "@grimart_shop",
  instagramUrl: "https://www.instagram.com/grimart_shop/",

  // Режим роботи магазину:
  // "preorder" — пауза / збір передзамовлень до запуску нового станка (діє знижка −10%)
  // "open"     — звичайний прийом замовлень
  mode: "preorder",
  preorderDiscountPercent: 10,

  statusBanner: {
    preorder: {
      badge: "Скоро перезапуск · Знижка −10%",
      text: "Оновлюємо обладнання та готуємо запуск нового станка. Залишайте передзамовлення або записуйтесь у лист очікування — фіксуємо знижку −10%."
    },
    open: {
      badge: "Приймаємо замовлення",
      text: "Яскравий DTF-друк на ваших речах або наших футболках та худі. Від 1 штуки за 1–3 дні."
    }
  },

  // Реальна матриця цін GRIMART_SHOP (грн)
  garments: [
    {
      id: "tshirt",
      name: "Футболка",
      note: "Щільна бавовна, від 1 шт.",
      customDesignFee: 140, // 540 + 140 = 680 ₴ як у прайсі
      prices: { a4_1: 540, a3_1: 580, a4_2: 720, a3_2: 790 }
    },
    {
      id: "hoodie",
      name: "Худі",
      note: "Трьохнитка, тепле/петля",
      customDesignFee: 280, // 1310 + 280 = 1590 ₴ як у прайсі
      prices: { a4_1: 1310, a3_1: 1345, a4_2: 1430, a3_2: 1630 }
    },
    {
      id: "client_item",
      name: "На вашому одязі",
      note: "Лише DTF-плівка + перенос",
      customDesignFee: 140,
      prices: { a4_1: 350, a3_1: 390, a4_2: 530, a3_2: 600 }
    }
  ],

  printVariants: [
    { id: "a4_1", name: "З однієї сторони · A4", note: "210 × 297 мм (груди або спина)" },
    { id: "a3_1", name: "З однієї сторони · A3", note: "297 × 420 мм (великий принт)" },
    { id: "a4_2", name: "З двох сторін · A4", note: "Перед + спина формату A4" },
    { id: "a3_2", name: "З двох сторін · A3", note: "Перед + спина формату A3" }
  ],

  bulkDiscounts: [
    { minQty: 20, percent: 20 },
    { minQty: 10, percent: 15 },
    { minQty: 5, percent: 10 }
  ]
};
