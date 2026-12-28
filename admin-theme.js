/* Kunduzgi / tungi rejim. Faqat ko‘rinishni almashtiradi, panel ishlashiga tegmaydi. */
(function () {
    const KEY = "nexar-admin-theme";
    const COLORS = { dark: "#080d1b", light: "#edf0fa" };
    let theme = "dark";

    try {
        if (localStorage.getItem(KEY) === "light") theme = "light";
    } catch (error) { /* xotira yopiq bo‘lsa, tungi rejim qoladi */ }

    function apply() {
        document.documentElement.dataset.theme = theme;

        const meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.content = COLORS[theme];

        // Telegram oynasining tepa qismi ham rejimga moslashadi
        const tg = window.Telegram && window.Telegram.WebApp;
        try {
            tg?.setHeaderColor?.(COLORS[theme]);
            tg?.setBackgroundColor?.(COLORS[theme]);
        } catch (error) { /* eski Telegram rang o‘zgartirishni bilmaydi */ }

        // Tugmada bosilganda o‘tiladigan rejim yoziladi
        const button = document.getElementById("themeToggle");
        if (button) {
            const next = theme === "light" ? "Tungi" : "Kunduzgi";
            button.querySelector(".theme-label").textContent = next;
            button.setAttribute("aria-label", `${next} rejimga o‘tish`);
        }
    }

    apply();

    document.addEventListener("DOMContentLoaded", () => {
        apply();
        document.getElementById("themeToggle")?.addEventListener("click", () => {
            theme = theme === "light" ? "dark" : "light";
            try {
                localStorage.setItem(KEY, theme);
            } catch (error) { /* saqlanmasa ham rejim almashadi */ }
            apply();
        });
    });
})();
