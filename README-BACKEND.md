# NEXAR Stars Market — Backend v2

Bu bosqichda FastAPI API, Aiogram 3 bot va PostgreSQL uchun boshlang‘ich backend qo‘shiladi.

## Muhim holat

Bu hali real to‘lov yoki Stars yetkazib berish tizimi emas. Stars buyurtmasi `pending_payment` holatida bazaga yoziladi. To‘lov provayderi, webhook orqali to‘lov tasdig‘i va rasmiy Stars yetkazib berish integratsiyasi keyingi alohida bosqichda ulanadi. Balansni o‘zboshimchalik bilan oshiradigan endpoint yo‘q.

## Papka tuzilishi

- `backend/app/main.py` — FastAPI endpointlari.
- `backend/app/bot.py` — Aiogram bot buyruqlari.
- `backend/app/models.py` — User, Order, Transaction jadvallari.
- `backend/app/security.py` — Telegram Mini App `initData` HMAC tekshiruvi.
- `docker-compose.yml` — API, bot va PostgreSQL xizmatlari.

## Ishga tushirish

1. `backend/.env.example` faylidan nusxa olib `backend/.env` nomi bilan saqlang.
2. `BOT_TOKEN` qiymatiga BotFather tokenini kiriting.
3. `ADMIN_IDS` qiymatiga o‘z Telegram ID raqamingizni kiriting.
4. `WEBAPP_URL` qiymatiga Mini App HTTPS manzilini yozing.
5. `CORS_ORIGINS` qiymatiga frontend origin'ini yozing: faqat sxema va domen (masalan, `https://tilakova.github.io`), bir nechta bo‘lsa vergul bilan.
6. Root papkadagi `.env.example` faylidan `.env` nusxasini yarating va `POSTGRES_PASSWORD` yozing (`openssl rand -hex 24`). Parolsiz Docker Compose ishga tushmaydi. Baza avval boshqa parol bilan yaratilgan bo‘lsa, yangi qiymat uni o‘zi o‘zgartirmaydi.
7. Serverda Docker va Docker Compose o‘rnatilgan bo‘lsin.
8. Loyihaning root papkasida:

```bash
docker compose up -d --build
docker compose logs -f api bot
```

API tekshirish:
- `GET http://SERVER_IP:8000/health`
- `GET http://SERVER_IP:8000/docs`
- Botga `/start`, `/help`, `/balance`, `/admin` yuboring.

## API endpointlari

- `GET /health` — xizmat holati.
- `POST /api/auth/telegram` — Telegram initData tekshiradi va foydalanuvchini bazaga yozadi.
- `GET /api/me` — joriy foydalanuvchi profili.
- `GET /api/catalog` — xizmatlar va sozlangan Stars narxi.
- `POST /api/orders` — Stars uchun buyurtmani `pending_payment` holatida yaratadi.
- `GET /api/orders` — joriy foydalanuvchining buyurtmalari.
- `GET /api/stats` — bajarilgan buyurtmalar soni.

`/api/me` va `/api/orders` uchun:
`Authorization: Bearer <Telegram.WebApp.initData>`

## Xavfsizlik

- `backend/.env` faylini GitHub'ga yuklamang.
- Bot tokenini HTML yoki JavaScript ichiga yozmang.
- Mini App autentifikatsiyasi serverda Telegram `initData` imzosini tekshiradi.
- `initDataUnsafe` backend autentifikatsiyasi uchun ishlatilmaydi.
- Balans yoki buyurtmani admin tasdig‘isiz bajarilgan deb belgilash funksiyasi bu versiyada yo‘q.
- Ishlab chiqarish serverida HTTPS, kuchli PostgreSQL paroli, backup va migratsiyalarni sozlang.

## Keyingi bosqich

Frontendni API bilan ulash, to‘lov provayderi va rasmiy Telegram Stars yetkazib berish oqimini integratsiya qilish.
