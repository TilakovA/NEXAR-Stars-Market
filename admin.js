
"use strict";

const API_BASE = "https://lefdauuovr.apps.bot-hosting.cloud";
const API = `${API_BASE}/api/admin`;

const tg = window.Telegram?.WebApp;

if (tg) {
    tg.ready();
    tg.expand();
    tg.setHeaderColor?.("#080d1b");
    tg.setBackgroundColor?.("#080d1b");
}

const initData = tg?.initData || "";

let currentUserId = null;
let currentUserBlocked = false;
let allOrders = [];
let allUsers = [];
let allPromos = [];
let allGifts = [];
let toastTimer = null;

const $ = id => document.getElementById(id);

const titles = {
    dashboard: "Boshqaruv paneli",
    orders: "Buyurtmalar",
    users: "Foydalanuvchilar",
    statistics: "Statistika",
    catalog: "Katalog",
    notifications: "Xabar yuborish",
    promos: "Promo-kodlar",
    security: "Xavfsizlik",
    settings: "Sozlamalar",
      botBalance: "Bot balansi",};

/* HELPERS */

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

function money(value) {
    return Number(value || 0).toLocaleString("uz-UZ") + " so‘m";
}

function dateFormat(value) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleString("uz-UZ", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit"
    });
}

function statusName(status) {
    const names = {
        pending: "Kutilmoqda",
        pending_payment: "To‘lov kutilmoqda",
        completed: "Yakunlangan",
        cancelled: "Bekor qilingan"
    };
    return names[status] || status || "Noma’lum";
}

function statusHTML(status) {
    return `<span class="status ${escapeHTML(status)}">${escapeHTML(statusName(status))}</span>`;
}

function showToast(message, type = "success") {
    const toast = $("toast");
    if (!toast) return;

    toast.textContent = message;
    toast.style.borderColor = type === "error" ? "#ff617870" : "#27c99570";
    toast.classList.add("show");

    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 3500);
}

function setLoading(button, loading, text = "Yuborilmoqda...") {
    if (!button) return;

    if (loading) {
        if (!button.dataset.originalText) {
            button.dataset.originalText = button.textContent;
        }
        button.disabled = true;
        button.textContent = text;
    } else {
        button.disabled = false;
        button.textContent = button.dataset.originalText || button.textContent;
        delete button.dataset.originalText;
    }
}

async function api(path, options = {}) {
    if (!initData) {
        throw new Error("Telegram sessiyasi topilmadi. Bot ichidagi /admin orqali kiring.");
    }

    const response = await fetch(`${API}${path}`, {
        ...options,
        headers: {
            Authorization: `Bearer ${initData}`,
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    let data = null;
    try {
        data = await response.json();
    } catch {
        data = null;
    }

    if (!response.ok) {
        throw new Error(data?.detail || data?.message || `Server xatosi: ${response.status}`);
    }

    return data;
}

function handleError(error) {
    console.error("NEXAR ADMIN:", error);
    showToast(error.message || "Noma’lum xatolik yuz berdi.", "error");
}

function emptyRow(columns, text = "Ma’lumot topilmadi.") {
    return `<tr><td colspan="${columns}" class="empty-cell">${escapeHTML(text)}</td></tr>`;
}

/* NAVIGATION */

function openPage(page) {
    if (!titles[page]) return;

    document.querySelectorAll(".page").forEach(item => item.classList.remove("active"));
    document.querySelectorAll(".nav-item").forEach(item => {
        item.classList.toggle("active", item.dataset.page === page);
    });

    $(`page-${page}`)?.classList.add("active");
    $("pageTitle").textContent = titles[page];

    loadPage(page);
}

document.querySelectorAll(".nav-item").forEach(button => {
    button.addEventListener("click", () => openPage(button.dataset.page));
});

document.querySelectorAll("[data-go]").forEach(button => {
    button.addEventListener("click", () => openPage(button.dataset.go));
});

/* ADMIN IDENTITY */

function initializeAdmin() {
    const user = tg?.initDataUnsafe?.user;
    if (!user) return;

    const name = user.first_name || "Administrator";
    $("adminName").textContent = name;
    $("welcomeName").textContent = name;

    const avatar = document.querySelector(".admin-avatar");
    if (avatar) avatar.textContent = name.charAt(0).toUpperCase();
}

function connectionStatus(online, text) {
    const dot = $("systemStatus");
    dot.style.background = online ? "#27c995" : "#ff6178";
    dot.style.color = online ? "#27c995" : "#ff6178";
    $("connectionText").textContent = text;
}

/* DASHBOARD */

async function loadDashboard() {
    try {
        const data = await api("/dashboard");
        const stats = data.stats || {};

        $("usersStat").textContent = Number(stats.users || 0).toLocaleString("uz-UZ");
        $("ordersStat").textContent = Number(stats.orders || 0).toLocaleString("uz-UZ");
        $("completedStat").textContent = Number(stats.completed || 0).toLocaleString("uz-UZ");
        $("pendingStat").textContent = Number(stats.pending || 0).toLocaleString("uz-UZ");
        $("revenueStat").textContent = money(stats.revenue);

        connectionStatus(true, "Server ulangan");
        await loadRecentOrders();
    } catch (error) {
        connectionStatus(false, "Server bilan aloqa yo‘q");
        handleError(error);
    }
}

async function loadRecentOrders() {
    const body = $("recentOrders");

    try {
        const orders = await api("/orders?limit=8");

        if (!orders.length) {
            body.innerHTML = emptyRow(5);
            return;
        }

        body.innerHTML = orders.map(order => `
            <tr>
                <td>#${escapeHTML(order.id)}</td>
                <td>${escapeHTML(order.product)}</td>
                <td>${escapeHTML(order.first_name || order.username || order.telegram_id || "—")}</td>
                <td>${money(order.amount_uzs)}</td>
                <td>${statusHTML(order.status)}</td>
            </tr>
        `).join("");
    } catch (error) {
        body.innerHTML = emptyRow(5, "Buyurtmalarni yuklab bo‘lmadi.");
        handleError(error);
    }
}

/* ORDERS */

async function loadOrders() {
    const body = $("ordersList");
    body.innerHTML = emptyRow(6, "Buyurtmalar yuklanmoqda...");

    try {
        allOrders = await api("/orders?limit=100");
        renderOrders();
    } catch (error) {
        body.innerHTML = emptyRow(6, "Buyurtmalar yuklanmadi.");
        handleError(error);
    }
}

function renderOrders() {
    const query = $("orderSearch").value.trim().toLowerCase();
    const filter = $("orderFilter").value;

    const filtered = allOrders.filter(order => {
        const searchable = [
            order.id, order.target, order.product,
            order.username, order.telegram_id, order.first_name
        ].join(" ").toLowerCase();

        return (!query || searchable.includes(query)) &&
            (!filter || order.status === filter);
    });

    if (!filtered.length) {
        $("ordersList").innerHTML = emptyRow(6);
        return;
    }

    $("ordersList").innerHTML = filtered.map(order => {
        const canUpdate = ["pending", "pending_payment"].includes(order.status);

        return `
            <tr>
                <td>#${escapeHTML(order.id)}</td>
                <td>${escapeHTML(order.product)}</td>
                <td>${escapeHTML(order.target || "—")}</td>
                <td>${money(order.amount_uzs)}</td>
                <td>${statusHTML(order.status)}</td>
                <td>
                    ${canUpdate ? `
                        <button class="small-btn success" data-order-action="completed" data-id="${Number(order.id)}">Yakunlash</button>
                        <button class="small-btn danger" data-order-action="cancelled" data-id="${Number(order.id)}">Bekor qilish</button>
                    ` : "—"}
                </td>
            </tr>
        `;
    }).join("");
}

$("orderSearch").addEventListener("input", renderOrders);
$("orderFilter").addEventListener("change", renderOrders);
$("ordersRefreshBtn").addEventListener("click", loadOrders);

$("ordersList").addEventListener("click", async event => {
    const button = event.target.closest("[data-order-action]");
    if (!button) return;

    const id = Number(button.dataset.id);
    const status = button.dataset.orderAction;

    if (!confirm(`#${id} buyurtma holatini "${statusName(status)}" ga o‘zgartirasizmi?`)) return;

    try {
        button.disabled = true;
        await api(`/orders/${id}/status`, {
            method: "PATCH",
            body: JSON.stringify({ status, note: null })
        });

        showToast("Buyurtma holati yangilandi.");
        await loadOrders();
        await loadDashboard();
    } catch (error) {
        handleError(error);
        button.disabled = false;
    }
});

/* USERS */

async function loadUsers() {
    const body = $("usersList");
    body.innerHTML = emptyRow(5, "Foydalanuvchilar yuklanmoqda...");

    try {
        const query = $("userSearch").value.trim();
        const params = new URLSearchParams({ limit: "100" });
        if (query) params.set("q", query);

        allUsers = await api(`/users?${params}`);
        renderUsers();
    } catch (error) {
        body.innerHTML = emptyRow(5, "Foydalanuvchilar yuklanmadi.");
        handleError(error);
    }
}

function renderUsers() {
    if (!allUsers.length) {
        $("usersList").innerHTML = emptyRow(5);
        return;
    }

    $("usersList").innerHTML = allUsers.map(user => `
        <tr>
            <td><strong>${escapeHTML(user.first_name || "Foydalanuvchi")}</strong><br><small>@${escapeHTML(user.username || "username yo‘q")}</small></td>
            <td>${escapeHTML(user.telegram_id)}</td>
            <td>${money(user.balance_uzs)}</td>
            <td>${user.is_blocked ? '<span class="status blocked">Bloklangan</span>' : '<span class="status active">Faol</span>'}</td>
            <td><button class="small-btn" data-user-id="${Number(user.id)}">Batafsil</button></td>
        </tr>
    `).join("");
}

$("userSearchBtn").addEventListener("click", loadUsers);
$("userSearch").addEventListener("keydown", event => {
    if (event.key === "Enter") loadUsers();
});

$("usersList").addEventListener("click", event => {
    const button = event.target.closest("[data-user-id]");
    if (button) openUser(Number(button.dataset.userId));
});

async function openUser(id) {
    currentUserId = id;
    $("userModal").classList.add("show");
    $("userDetails").textContent = "Ma’lumot yuklanmoqda...";

    try {
        const data = await api(`/users/${id}`);
        const user = data.user;

        currentUserBlocked = Boolean(user.is_blocked);

        $("userDetails").innerHTML = `
            <div class="statistics-list">
                <div class="statistics-row"><span>Ism</span><strong>${escapeHTML(user.first_name || "—")}</strong></div>
                <div class="statistics-row"><span>Telegram ID</span><strong>${escapeHTML(user.telegram_id)}</strong></div>
                <div class="statistics-row"><span>Username</span><strong>@${escapeHTML(user.username || "—")}</strong></div>
                <div class="statistics-row"><span>Balans</span><strong>${money(user.balance_uzs)}</strong></div>
                <div class="statistics-row"><span>Ro‘yxatdan o‘tgan</span><strong>${dateFormat(user.created_at)}</strong></div>
                <div class="statistics-row"><span>Holat</span><strong>${currentUserBlocked ? "Bloklangan" : "Faol"}</strong></div>
            </div>
            <h3 style="margin-top:22px">Buyurtmalar tarixi</h3>
            ${data.orders?.length ? data.orders.map(order => `
                <div class="statistics-row">
                    <div><strong>#${escapeHTML(order.id)} — ${escapeHTML(order.product)}</strong><br><small>${dateFormat(order.created_at)}</small></div>
                    <div>${money(order.amount_uzs)}<br>${statusHTML(order.status)}</div>
                </div>
            `).join("") : "<p>Buyurtmalar mavjud emas.</p>"}
        `;

        $("blockUserBtn").textContent = currentUserBlocked ? "Blokdan chiqarish" : "Foydalanuvchini bloklash";
        $("blockUserBtn").className = currentUserBlocked ? "primary-btn full-btn" : "danger-btn full-btn";
    } catch (error) {
        $("userDetails").textContent = "Profilni yuklab bo‘lmadi.";
        handleError(error);
    }
}

function closeUserModal() {
    $("userModal").classList.remove("show");
    currentUserId = null;
}

$("closeUserModal").addEventListener("click", closeUserModal);
$("userModal").addEventListener("click", event => {
    if (event.target === $("userModal")) closeUserModal();
});

/* BALANCE */

$("saveBalanceBtn").addEventListener("click", async () => {
    if (!currentUserId) return;

    const amount = Number($("balanceAmount").value);
    const action = $("balanceAction").value;
    const button = $("saveBalanceBtn");

    if (!Number.isInteger(amount) || amount <= 0) {
        showToast("To‘g‘ri summani kiriting.", "error");
        return;
    }

    try {
        setLoading(button, true);
        await api(`/users/${currentUserId}/balance`, {
            method: "PATCH",
            body: JSON.stringify({
                amount,
                action,
                reason: "Admin panel orqali balans boshqaruvi"
            })
        });

        $("balanceAmount").value = "";
        showToast("Foydalanuvchi balansi yangilandi.");
        await openUser(currentUserId);
        await loadUsers();
    } catch (error) {
        handleError(error);
    } finally {
        setLoading(button, false);
    }
});

/* BLOCK / UNBLOCK */

$("blockUserBtn").addEventListener("click", async () => {
    if (!currentUserId) return;

    const blocked = !currentUserBlocked;
    if (!confirm(blocked ? "Foydalanuvchini bloklashni tasdiqlaysizmi?" : "Foydalanuvchini blokdan chiqarasizmi?")) return;

    try {
        await api(`/users/${currentUserId}/block`, {
            method: "PATCH",
            body: JSON.stringify({
                blocked,
                reason: blocked ? "Administrator qarori" : null
            })
        });

        showToast(blocked ? "Foydalanuvchi bloklandi." : "Foydalanuvchi blokdan chiqarildi.");
        await openUser(currentUserId);
        await loadUsers();
    } catch (error) {
        handleError(error);
    }
});

/* STATISTICS */

async function loadStatistics() {
    try {
        const [stats, dashboard] = await Promise.all([
            api("/statistics"),
            api("/dashboard")
        ]);

        $("todayRevenue").textContent = money(stats.daily?.revenue);
        $("monthlyRevenue").textContent = money(stats.monthly?.revenue);
        $("monthlyOrders").textContent = Number(stats.monthly?.orders || 0).toLocaleString("uz-UZ");
        $("totalRevenue").textContent = money(dashboard.stats?.revenue);
        $("statisticsOrders").textContent = Number(dashboard.stats?.orders || 0).toLocaleString("uz-UZ");
        $("statisticsUsers").textContent = Number(dashboard.stats?.users || 0).toLocaleString("uz-UZ");
        $("completedOrders").textContent = Number(dashboard.stats?.completed || 0).toLocaleString("uz-UZ");
        $("pendingOrders").textContent = Number(dashboard.stats?.pending || 0).toLocaleString("uz-UZ");
        $("cancelledOrders").textContent = Number(dashboard.stats?.cancelled || 0).toLocaleString("uz-UZ");

        const days = stats.last_7_days || [];

        if (!days.length) {
            $("dailyStatistics").textContent = "Statistika mavjud emas.";
        } else {
            const maxRevenue = Math.max(1, ...days.map(day => Number(day.revenue || 0)));

            $("dailyStatistics").innerHTML = days.map(day => {
                const percent = Math.max(1, Number(day.revenue || 0) / maxRevenue * 100);
                return `
                    <div>
                        <div class="statistics-row"><span>${escapeHTML(day.date)}</span><strong>${money(day.revenue)}</strong></div>
                        <div class="statistics-bar"><span style="width:${percent}%"></span></div>
                        <small>${Number(day.orders || 0)} ta buyurtma</small>
                    </div>
                `;
            }).join("");
        }

        const products = stats.products || [];
        $("productStatistics").innerHTML = products.length ? products.map(item => `
            <div class="statistics-row">
                <span>${escapeHTML(item.product)}</span>
                <div style="text-align:right"><strong>${Number(item.orders || 0)} ta</strong><br><small>${money(item.revenue)}</small></div>
            </div>
        `).join("") : "Hozircha yakunlangan buyurtmalar mavjud emas.";
    } catch (error) {
        handleError(error);
    }
}

$("statisticsRefreshBtn").addEventListener("click", loadStatistics);
/* CATALOG */

async function loadCatalog() {
    try {
        const data = await api("/catalog");

        const prices = data.premium_prices || {};

        $("premiumPrice1").value = prices["1"] ?? 0;
        $("premiumPrice3").value = prices["3"] ?? 0;
        $("premiumPrice6").value = prices["6"] ?? 0;
        $("premiumPrice12").value = prices["12"] ?? 0;
        $("boostPrice").value = data.boost_price_uzs ?? 0;

        allGifts = Array.isArray(data.gifts) ? data.gifts : [];
        renderGifts();
    } catch (error) {
        $("giftCatalogList").innerHTML = emptyRow(6, "Katalogni yuklab bo‘lmadi.");
        handleError(error);
    }
}

function renderGifts() {
    const body = $("giftCatalogList");

    if (!allGifts.length) {
        body.innerHTML = emptyRow(6, "Hozircha Gift qo‘shilmagan.");
        return;
    }

    body.innerHTML = allGifts.map(gift => `
        <tr>
            <td><strong>${escapeHTML(gift.name)}</strong></td>
            <td>${escapeHTML(gift.telegram_id || "—")}</td>
            <td>${money(gift.price_uzs)}</td>
            <td>${Number(gift.price_stars || 0)} ⭐</td>
            <td>
                ${gift.active && Number(gift.price_uzs) > 0
                    ? '<span class="status active">Faol</span>'
                    : '<span class="status blocked">O‘chirilgan</span>'}
            </td>
            <td>
                <button class="small-btn" data-gift-action="edit"
                    data-id="${escapeHTML(gift.id)}">Tahrirlash</button>
                <button class="small-btn ${gift.active ? "danger" : "success"}"
                    data-gift-action="toggle"
                    data-id="${escapeHTML(gift.id)}">
                    ${gift.active ? "Faolsizlantirish" : "Faollashtirish"}
                </button>
                <button class="small-btn danger"
                    data-gift-action="delete"
                    data-id="${escapeHTML(gift.id)}">Butunlay o‘chirish</button>
            </td>
        </tr>
    `).join("");
}

$("premiumCatalogForm").addEventListener("submit", async event => {
    event.preventDefault();

    const prices = {
        "1": Number($("premiumPrice1").value),
        "3": Number($("premiumPrice3").value),
        "6": Number($("premiumPrice6").value),
        "12": Number($("premiumPrice12").value)
    };

    if (Object.values(prices).some(price =>
        !Number.isInteger(price) || price < 0 || price > 1000000000
    )) {
        showToast("Premium narxlarini to‘g‘ri kiriting.", "error");
        return;
    }

    const button = $("savePremiumPricesBtn");

    try {
        setLoading(button, true);

        await api("/catalog/premium", {
            method: "PUT",
            body: JSON.stringify({ prices })
        });

        showToast("Premium narxlari saqlandi.");
        await loadCatalog();
    } catch (error) {
        handleError(error);
    } finally {
        setLoading(button, false);
    }
});

$("boostCatalogForm").addEventListener("submit", async event => {
    event.preventDefault();

    const price = Number($("boostPrice").value);

    if (!Number.isInteger(price) || price < 0 || price > 100000000) {
        showToast("Boost narxini to‘g‘ri kiriting.", "error");
        return;
    }

    const button = $("saveBoostPriceBtn");

    try {
        setLoading(button, true);

        await api("/catalog/boost", {
            method: "PUT",
            body: JSON.stringify({ price_uzs: price })
        });

        showToast("Boost narxi saqlandi.");
        await loadCatalog();
    } catch (error) {
        handleError(error);
    } finally {
        setLoading(button, false);
    }
});

$("giftCatalogForm").addEventListener("submit", async event => {
    event.preventDefault();

    const name = $("newGiftName").value.trim();
    const telegram_id = $("newGiftTelegramId").value.trim() || null;
    const price_uzs = Number($("newGiftPrice").value);
    const price_stars = Number($("newGiftStarsPrice").value);

    if (!name || !Number.isInteger(price_uzs) ||
        price_uzs < 0 || price_uzs > 1000000000 ||
        !Number.isInteger(price_stars) ||
        price_stars < 0 || price_stars > 1000000) {
        showToast("Gift ma’lumotlarini to‘g‘ri kiriting.", "error");
        return;
    }

    const button = $("addGiftBtn");

    try {
        setLoading(button, true);

        await api("/catalog/gifts", {
            method: "POST",
            body: JSON.stringify({ name, telegram_id, price_uzs, price_stars })
        });

        $("giftCatalogForm").reset();
        showToast("Yangi Gift qo‘shildi.");
        await loadCatalog();
    } catch (error) {
        handleError(error);
    } finally {
        setLoading(button, false);
    }
});

$("giftCatalogList").addEventListener("click", async event => {
    const button = event.target.closest("[data-gift-action]");
    if (!button) return;

    const id = button.dataset.id;
    const action = button.dataset.giftAction;
    const gift = allGifts.find(item => String(item.id) === String(id));

    if (!gift) return;

    try {
        if (action === "delete") {
            if (!confirm(`"${gift.name}" Gift turini butunlay o‘chirasizmi?`)) {
                return;
            }

            await api(`/catalog/gifts/${encodeURIComponent(id)}`, {
                method: "DELETE"
            });

            showToast("Gift o‘chirildi.");
        }

        if (action === "toggle") {
            const active = !gift.active && Number(gift.price_uzs) > 0;

            await api(`/catalog/gifts/${encodeURIComponent(id)}`, {
                method: "PUT",
                body: JSON.stringify({
                    name: gift.name,
                    telegram_id: gift.telegram_id || null,
                    price_uzs: Number(gift.price_uzs),
                    price_stars: Number(gift.price_stars || 0),
                    active
                })
            });

            showToast(active ? "Gift faollashtirildi." : "Gift o‘chirildi.");
        }

        if (action === "edit") {
            const name = prompt("Gift nomi:", gift.name);
            if (name === null) return;

            const telegram_id = prompt(
                "Telegram Gift ID (bo‘sh qoldirish mumkin):",
                gift.telegram_id || ""
            );
            if (telegram_id === null) return;

            const priceInput = prompt("Gift narxi (UZS):", gift.price_uzs);
            if (priceInput === null) return;

            const price_uzs = Number(priceInput);

            const starsInput = prompt(
                "Telegram Stars narxi:",
                gift.price_stars ?? 0
            );
            if (starsInput === null) return;

            const price_stars = Number(starsInput);

            if (!name.trim() || !Number.isInteger(price_uzs) ||
                price_uzs < 0 || price_uzs > 1000000000 ||
                !Number.isInteger(price_stars) ||
                price_stars < 0 || price_stars > 1000000) {
                showToast("Gift ma’lumotlarini to‘g‘ri kiriting.", "error");
                return;
            }

            await api(`/catalog/gifts/${encodeURIComponent(id)}`, {
                method: "PUT",
                body: JSON.stringify({
                    name: name.trim(),
                    telegram_id: telegram_id.trim() || null,
                    price_uzs,
                    price_stars,
                    active: Boolean(gift.active)
                })
            });

            showToast("Gift ma’lumotlari yangilandi.");
        }

        await loadCatalog();
    } catch (error) {
        handleError(error);
    }
});

$("catalogRefreshBtn").addEventListener("click", loadCatalog);

/* BROADCAST */

$("broadcastForm").addEventListener("submit", async event => {
    event.preventDefault();

    const message = $("broadcastMessage").value.trim();
    const audience = $("broadcastAudience").value;
    const button = $("broadcastSendBtn");

    if (!message) {
        showToast("Xabar matnini kiriting.", "error");
        return;
    }

    if (!confirm("Ushbu xabarni yuborishni tasdiqlaysizmi?")) return;

    try {
        setLoading(button, true);
        const result = await api("/broadcast", {
            method: "POST",
            body: JSON.stringify({ message, audience })
        });

        showToast(`Yuborildi: ${result.sent}. Xatolik: ${result.failed}.`);
        $("broadcastMessage").value = "";
        await loadBroadcastHistory();
    } catch (error) {
        handleError(error);
    } finally {
        setLoading(button, false);
    }
});

async function loadBroadcastHistory() {
    try {
        const rows = await api("/broadcasts");

        $("broadcastHistory").innerHTML = rows.length ? rows.map(row => `
            <tr>
                <td>${dateFormat(row.created_at)}</td>
                <td>${row.audience === "buyers" ? "Xaridorlar" : "Barchasi"}</td>
                <td>${Number(row.total)}</td>
                <td>${Number(row.sent)}</td>
                <td>${Number(row.failed)}</td>
            </tr>
        `).join("") : emptyRow(5);
    } catch (error) {
        $("broadcastHistory").innerHTML = emptyRow(5, "Tarix yuklanmadi.");
        handleError(error);
    }
}

/* PROMO CODES */

async function loadPromos() {
    try {
        allPromos = await api("/promos");
        renderPromos();
    } catch (error) {
        $("promosList").innerHTML = emptyRow(5, "Promo-kodlar yuklanmadi.");
        handleError(error);
    }
}

function renderPromos() {
    if (!allPromos.length) {
        $("promosList").innerHTML = emptyRow(5);
        return;
    }

    $("promosList").innerHTML = allPromos.map(promo => `
        <tr>
            <td><strong>${escapeHTML(promo.code)}</strong></td>
            <td>${Number(promo.discount_percent)}%</td>
            <td>${Number(promo.used_count)} / ${Number(promo.max_uses)}</td>
            <td>${promo.is_active ? '<span class="status active">Faol</span>' : '<span class="status blocked">O‘chirilgan</span>'}</td>
            <td>
                <button class="small-btn ${promo.is_active ? "danger" : "success"}"
                    data-promo-id="${Number(promo.id)}"
                    data-promo-active="${promo.is_active ? "false" : "true"}">
                    ${promo.is_active ? "O‘chirish" : "Faollashtirish"}
                </button>
            </td>
        </tr>
    `).join("");
}

$("promoForm").addEventListener("submit", async event => {
    event.preventDefault();

    const code = $("promoCode").value.trim().toUpperCase();
    const discount = Number($("promoDiscount").value);
    const maxUses = Number($("promoMaxUses").value);
    const expires = $("promoExpires").value;

    if (!/^[A-Z0-9_-]{3,40}$/.test(code)) {
        showToast("Promo-kod 3–40 belgidan iborat bo‘lsin.", "error");
        return;
    }

    if (!Number.isInteger(discount) || discount < 1 || discount > 100) {
        showToast("Chegirma 1 dan 100 gacha bo‘lishi kerak.", "error");
        return;
    }

    if (!Number.isInteger(maxUses) || maxUses < 1) {
        showToast("Foydalanish limitini to‘g‘ri kiriting.", "error");
        return;
    }

    try {
        await api("/promos", {
            method: "POST",
            body: JSON.stringify({
                code,
                discount_percent: discount,
                max_uses: maxUses,
                expires_at: expires ? new Date(expires).toISOString() : null
            })
        });

        showToast("Promo-kod yaratildi.");
        $("promoForm").reset();
        await loadPromos();
    } catch (error) {
        handleError(error);
    }
});

$("promosList").addEventListener("click", async event => {
    const button = event.target.closest("[data-promo-id]");
    if (!button) return;

    const id = Number(button.dataset.promoId);
    const active = button.dataset.promoActive === "true";

    try {
        await api(`/promos/${id}`, {
            method: "PATCH",
            body: JSON.stringify({ active })
        });

        showToast("Promo-kod holati yangilandi.");
        await loadPromos();
    } catch (error) {
        handleError(error);
    }
});

/* SECURITY */

async function loadSecurity() {
    try {
        const [security, audit] = await Promise.all([
            api("/security"),
            api("/audit?limit=50")
        ]);

        $("securityInfo").innerHTML = `
            <div><strong>Joriy administrator:</strong> ${escapeHTML(security.current_admin)}</div>
            <div><strong>Avtorizatsiya:</strong> ${escapeHTML(security.authentication)}</div>
            <div><strong>Kirish huquqi:</strong> ${escapeHTML(security.admin_access)}</div>
            <div><strong>Ruxsat berilgan administratorlar soni:</strong> ${escapeHTML(security.authorized_admin_count ?? 0)}</div>
        `;

        $("auditList").innerHTML = audit.length ? audit.map(row => `
            <tr>
                <td>${escapeHTML(row.admin_id)}</td>
                <td>${escapeHTML(row.action)}</td>
                <td>${escapeHTML(row.entity)}</td>
                <td>${escapeHTML(row.details || "—")}</td>
                <td>${dateFormat(row.created_at)}</td>
            </tr>
        `).join("") : emptyRow(5);
    } catch (error) {
        $("securityInfo").textContent = "Xavfsizlik ma’lumotlari yuklanmadi.";
        $("auditList").innerHTML = emptyRow(5);
        handleError(error);
    }
}

/* SETTINGS */

function applyPanelTitle(value) {
    const title = String(value || "").trim() || "NEXAR STARS";
    const brandTitle = document.querySelector(".brand h2");
    const breadcrumb = document.querySelector(".breadcrumb");

    if (brandTitle) brandTitle.textContent = title;
    if (breadcrumb) breadcrumb.textContent = title + " / ADMIN";
    document.title = title + " — Admin Panel";
}

async function loadSettings() {
    try {
        const data = await api("/settings");
        const values = {};

        (data.settings || []).forEach(item => {
            values[item.key] = item.value;
        });

        $("settingPanelTitle").value = values.panel_title || "";
        $("settingSupport").value = values.support_username || "";
        $("settingMaintenance").value = values.maintenance_notice || "";

        renderMaintenanceState(
            String(values.maintenance_mode || "false").toLowerCase() === "true"
        );

        applyPanelTitle(values.panel_title);
    } catch (error) {
        handleError(error);
    }
}

$("settingsForm").addEventListener("submit", async event => {
    event.preventDefault();

    const settings = {
        panel_title: $("settingPanelTitle").value.trim(),
        support_username: $("settingSupport").value.trim(),
        maintenance_notice: $("settingMaintenance").value.trim()
    };

    const submitButton = event.currentTarget.querySelector(
        'button[type="submit"]'
    );

    setLoading(submitButton, true, "Saqlanmoqda...");

    try {
        await api("/settings", {
            method: "PUT",
            body: JSON.stringify({ settings })
        });

        applyPanelTitle(settings.panel_title);
        showToast("Sozlamalar saqlandi.");
    } catch (error) {
        handleError(error);
    } finally {
        setLoading(submitButton, false);
    }
});

function renderMaintenanceState(enabled) {
    const status = $("maintenanceStatus");
    const stopBtn = $("maintenanceStopBtn");
    const startBtn = $("maintenanceStartBtn");

    if (status) {
        status.textContent = enabled
            ? "⛔ TEXNIK XIZMAT REJIMI YOQILGAN"
            : "✅ TIZIM ISHLAYAPTI";
        status.style.color = enabled ? "#d92d20" : "#16803c";
    }

    if (stopBtn) stopBtn.disabled = enabled;
    if (startBtn) startBtn.disabled = !enabled;
}

async function changeMaintenanceMode(enabled) {
    const question = enabled
        ? "Barcha mijozlar uchun bot va Mini App xizmatlari to'xtatiladi. Davom etasizmi?"
        : "Xizmatlar qayta ishga tushiriladi. Davom etasizmi?";

    if (!window.confirm(question)) return;

    const stopBtn = $("maintenanceStopBtn");
    const startBtn = $("maintenanceStartBtn");

    if (stopBtn) stopBtn.disabled = true;
    if (startBtn) startBtn.disabled = true;

    try {
        await api("/settings/maintenance_mode", {
            method: "PUT",
            body: JSON.stringify({
                value: enabled ? "true" : "false"
            })
        });

        renderMaintenanceState(enabled);
        showToast(
            enabled
                ? "Texnik xizmat rejimi yoqildi."
                : "Xizmatlar qayta ishga tushdi."
        );
    } catch (error) {
        renderMaintenanceState(!enabled);
        handleError(error);
    }
}

$("maintenanceStopBtn").addEventListener("click", () => {
    changeMaintenanceMode(true);
});

$("maintenanceStartBtn").addEventListener("click", () => {
    changeMaintenanceMode(false);
});


async function loadBotBalance() {
    const balance = document.getElementById("botStarsBalance");
    const updated = document.getElementById("botStarsUpdatedAt");
    const refresh = document.getElementById("botStarsRefreshBtn");

    if (refresh) refresh.disabled = true;
    if (balance) balance.textContent = "Yuklanmoqda...";

    try {
        const result = await api("/bot-balance");
        if (balance) {
            balance.textContent =
                Number(result.balance).toLocaleString("uz-UZ");
        }
        if (updated) {
            updated.textContent = "Yangilangan: " +
                new Date(result.updated_at).toLocaleString();
        }
    } catch (error) {
        if (balance) balance.textContent = "Xatolik";
        if (updated) updated.textContent =
            error.message || "Balansni olish imkonsiz";
    } finally {
        if (refresh) refresh.disabled = false;
    }
}

async function createBotStarsInvoice(event) {
    event.preventDefault();

    const amount = Number(
        document.getElementById("botStarsTopupAmount").value
    );
    const button = document.getElementById("botStarsTopupBtn");
    const message = document.getElementById("botStarsTopupMessage");

    if (!Number.isInteger(amount) || amount < 1 || amount > 100000) {
        message.textContent = "Miqdor 1–100000 oralig‘ida bo‘lishi kerak.";
        return;
    }

    button.disabled = true;
    message.textContent = "Invoice yaratilmoqda...";

    try {
        const result = await api("/bot-balance/invoice", {
            method: "POST",
            body: JSON.stringify({amount})
        });

        if (!result.invoice_link) {
            throw new Error("Invoice havolasi olinmadi.");
        }

        if (tg && typeof tg.openInvoice === "function") {
            tg.openInvoice(result.invoice_link, function(status) {
                if (status === "paid") {
                    message.textContent = "To‘lov muvaffaqiyatli!";
                    setTimeout(loadBotBalance, 1500);
                } else if (status === "cancelled") {
                    message.textContent = "To‘lov bekor qilindi.";
                } else if (status === "failed") {
                    message.textContent = "To‘lov amalga oshmadi.";
                }
            });
        } else {
            window.open(result.invoice_link, "_blank", "noopener");
            message.textContent = "Invoice yangi oynada ochildi.";
        }
    } catch (error) {
        message.textContent =
            error.message || "Invoice yaratishda xatolik.";
    } finally {
        button.disabled = false;
    }
}


/* PAGE LOADER */

async function loadPage(page) {
    switch (page) {
        case "dashboard":
            return loadDashboard();

        case "orders":
            return loadOrders();

        case "users":
            return loadUsers();

        case "statistics":
            return loadStatistics();

        case "catalog":
            return loadCatalog();

        case "notifications":
            return loadBroadcastHistory();

        case "promos":
            return loadPromos();

        case "security":
            return loadSecurity();

        case "settings":
            return loadSettings();
        case "botBalance": return loadBotBalance();

        default:
            return loadDashboard();
    }
}

/* REFRESH */

$("refreshBtn").addEventListener("click", () => {
    const page = document.querySelector(".page.active")?.id?.replace("page-", "") || "dashboard";
    loadPage(page);
});

/* START */

async function startAdmin() {
    initializeAdmin();

    if (!initData) {
        connectionStatus(false, "Telegram orqali kiring");
        showToast("Admin panelni bot ichidagi /admin buyrug‘i orqali oching.", "error");
        return;
    }

    await loadDashboard();
}

startAdmin();
