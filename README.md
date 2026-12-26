# NEXAR Stars Market — Mini App frontend

Telegram Stars do‘koni uchun birinchi frontend dizayn bosqichi.

## Fayllar

- `index.html` — sahifa tuzilishi.
- `style.css` — responsive Glassmorphism dizayn, light/dark rejim.
- `app.js` — Telegram WebApp SDK orqali foydalanuvchi ismini olish, modal oynalar, navigatsiya va tema almashtirish.

## Ishga tushirish

1. Uchta frontend faylni repozitoriy ildiziga joylang.
2. `index.html` faylini brauzerda ochib ko‘ring yoki statik hostingga joylang.
3. Telegram Mini App sifatida ishlatish uchun HTTPS manzil kerak.
4. BotFather orqali Web App URL manzilini sozlang.

## Muhim

Bu — frontendning boshlang‘ich dizayn versiyasi. Balans, to‘lov, Stars/Premium/Gift/Boost buyurtmalari, tarix, reyting va profil hali backendga ulanmagan. Hozirgi demo oynalar haqiqiy to‘lov yoki yetkazib berishni bajarmaydi.

Telegram `initDataUnsafe` faqat interfeysda ismni ko‘rsatish uchun ishlatilgan. Backendda foydalanuvchini aniqlashda Telegram `initData` server tomonda rasmiy usulda tekshirilishi shart. Bot tokenini frontend JavaScript ichiga yozmang.
