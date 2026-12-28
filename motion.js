/* Silliq o‘tishlar. Faqat ko‘rinish: app.js dagi ishlash mexanizmiga tegmaydi,
   faqat pastki menyuda qaysi bo‘lim tanlanganini kuzatadi. */
(() => {
  "use strict";

  const nav = document.querySelector(".bottom-nav");
  if (!nav || !window.MutationObserver || !window.ResizeObserver) return;

  const root = document.documentElement;
  const TABS = ["home", "shop", "history", "rating", "profile"];
  const HOME_SECTIONS = ".greeting, .balance-card, #services, .stats-grid, .notice-card";
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const activeButton = () => nav.querySelector(".nav-item.active");

  let current = activeButton()?.dataset.tab || "home";

  // Pastki menyudagi oq fon bosilgan bo‘limga sirpanib boradi
  const pill = document.createElement("span");
  pill.className = "nx-pill";
  pill.setAttribute("aria-hidden", "true");
  nav.prepend(pill);
  root.classList.add("nx-motion");

  function placePill(animate) {
    const button = activeButton();
    if (!button) return;

    // Markaz bo‘yicha o‘lchanadi: tugma bosilganda kichrayishi joylashuvga ta’sir qilmaydi
    const navBox = nav.getBoundingClientRect();
    const box = button.getBoundingClientRect();
    const size = window.getComputedStyle(button);
    const width = parseFloat(size.width);
    const height = parseFloat(size.height);
    const left = (box.left + box.right - width) / 2 - navBox.left - nav.clientLeft;
    const top = (box.top + box.bottom - height) / 2 - navBox.top - nav.clientTop;

    pill.style.transition = animate ? "" : "none";
    pill.style.width = `${width}px`;
    pill.style.height = `${height}px`;
    pill.style.transform = `translate(${left}px, ${top}px)`;
  }

  function playPage(tab) {
    const targets = tab === "home"
      ? [...document.querySelectorAll(HOME_SECTIONS)]
      : [document.getElementById("tabContent")].filter(Boolean);

    document.querySelectorAll(".nx-enter").forEach((element) => {
      element.classList.remove("nx-enter");
    });
    void document.body.offsetWidth; // animatsiya boshidan boshlanishi uchun

    targets.forEach((element, index) => {
      element.style.setProperty("--nx-i", index);
      element.classList.add("nx-enter");
    });
  }

  document.addEventListener("animationend", (event) => {
    if (event.animationName === "nx-page") {
      event.target.classList.remove("nx-enter");
    }
  });

  new MutationObserver(() => {
    const tab = activeButton()?.dataset.tab;
    if (!tab || tab === current) return;

    // O‘ngdagi bo‘limga o‘tilsa o‘ngdan, chapdagiga o‘tilsa chapdan kiradi
    const forward = TABS.indexOf(tab) > TABS.indexOf(current);
    root.style.setProperty("--nx-shift", forward ? "16px" : "-16px");
    current = tab;

    placePill(true);
    window.scrollTo(0, 0);
    playPage(tab);
  }).observe(nav, { subtree: true, attributes: true, attributeFilter: ["class"] });

  new ResizeObserver(() => placePill(false)).observe(nav);
  placePill(false);

  // Profil oynasi yopilganda ham silliq so‘nadi (nusxasini bosib bo‘lmaydi)
  new MutationObserver((records) => {
    records.forEach((record) => {
      record.removedNodes.forEach((node) => {
        if (node.id !== "profileSheet" || reducedMotion.matches) return;
        if (document.getElementById("profileSheet")) return;

        node.removeAttribute("id");
        node.classList.add("nx-leaving");
        document.body.append(node);
        setTimeout(() => node.remove(), 240);
      });
    });
  }).observe(document.body, { childList: true });
})();
