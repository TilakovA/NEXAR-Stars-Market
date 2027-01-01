/* =========================================================
   PREMIUM KARTALARIDAGI EMOJI
   Emoji Telegramdagi paketdan server orqali keladi. Bir marta yuklangani
   qurilmada saqlanadi, keyingi safar darrov chiqadi. Server tayyor
   bo‘lmasa yoki xato bo‘lsa, gift-ui.js dagi o‘z rasmlarimiz qoladi.
   Xarid mexanizmiga tegmaydi.
   ========================================================= */
(() => {
  "use strict";

  const LOTTIE_URL = "vendor/lottie_light.min.js?v=5.13.0";
  const WAIT_LIMIT = 6000; // shunchada kelmasa o‘z rasmlarimiz ko‘rsatiladi
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  const assets = new Map(); // fayl yo‘li -> Promise<{ data, saved }>
  const stored = new Set(); // qurilmaga yozilgan fayllar
  const pending = new Map(); // javobi kutilayotgan so‘rovlar
  const waiting = [];
  const urgent = new Set(); // ekranda kutilayotgan fayllar
  let running = 0;
  let lottiePromise = null;
  let dbPromise = null;
  let scene = null; // ochiq turgan premium oynasi

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  function request(api, path, options = {}) {
    return fetch(api.base + path, {
      ...options,
      headers: {
        Authorization: "Bearer " + api.initData,
        ...(options.body ? { "Content-Type": "application/json" } : {})
      }
    });
  }

  // Oldindan yuklashda bir vaqtda ko‘pi bilan 4 ta fayl olinadi.
  // Ekranda kerak bo‘lgan fayl navbat kutmaydi.
  function queue(path, task) {
    return new Promise((resolve, reject) => {
      const start = () => {
        running++;
        task().then(resolve, reject).finally(() => {
          running--;
          next();
        });
      };
      if (urgent.has(path)) return start();
      waiting.push({ path, start });
      next();
    });
  }

  function next() {
    while (running < 4 && waiting.length) waiting.shift().start();
  }

  function hurry(path) {
    urgent.add(path);
    const index = waiting.findIndex((job) => job.path === path);
    if (index >= 0) waiting.splice(index, 1)[0].start();
  }

  function loadLottie() {
    if (window.lottie) return Promise.resolve();
    if (!lottiePromise) {
      lottiePromise = new Promise((resolve, reject) => {
        const script = el("script");
        script.src = LOTTIE_URL;
        script.onload = resolve;
        script.onerror = () => {
          lottiePromise = null;
          script.remove();
          reject(new Error("lottie"));
        };
        document.head.append(script);
      });
    }
    return lottiePromise;
  }

  // ---------- Qurilmada saqlash ----------
  function memoKey(api, name) {
    let user = 0;
    try { user = JSON.parse(new URLSearchParams(api.initData).get("user")).id; } catch (_) { /* 0 */ }
    return "nexar-" + name + "-" + user;
  }

  function recall(api, name) {
    try { return JSON.parse(localStorage.getItem(memoKey(api, name))); } catch (_) { return null; }
  }

  function remember(api, name, value) {
    try { localStorage.setItem(memoKey(api, name), JSON.stringify(value)); } catch (_) { /* shart emas */ }
  }

  function database() {
    if (!dbPromise) {
      dbPromise = new Promise((resolve) => {
        try {
          const open = indexedDB.open("nexar-stickers", 1);
          open.onupgradeneeded = () => open.result.createObjectStore("files");
          open.onsuccess = () => resolve(open.result);
          open.onerror = () => resolve(null);
        } catch (_) {
          resolve(null);
        }
        setTimeout(() => resolve(null), 1500);
      });
    }
    return dbPromise;
  }

  async function readFile(path) {
    const db = await database();
    if (!db) return null;
    return new Promise((resolve) => {
      try {
        const get = db.transaction("files").objectStore("files").get(path);
        get.onsuccess = () => resolve(get.result || null);
        get.onerror = () => resolve(null);
      } catch (_) {
        resolve(null);
      }
    });
  }

  async function writeFile(path, value) {
    const db = await database();
    if (!db) return;
    try { db.transaction("files", "readwrite").objectStore("files").put(value, path); } catch (_) { /* shart emas */ }
  }

  // ---------- Serverdan olish ----------
  // Bir xil so‘rov ketayotgan bo‘lsa, ikkinchisi yuborilmaydi.
  function info(api, path) {
    if (!pending.has(path)) {
      pending.set(path, request(api, path)
        .then((response) => {
          if (!response.ok) throw new Error(String(response.status));
          return response.json();
        })
        .finally(() => pending.delete(path)));
    }
    return pending.get(path);
  }

  async function download(api, path, format) {
    const response = await request(api, path);
    if (!response.ok) throw new Error(String(response.status));
    if (format === "lottie") return { text: await response.text() };
    return { buffer: await response.arrayBuffer(), type: response.headers.get("content-type") || "" };
  }

  // keep: kartada ishlatiladigan fayl qurilmada saqlab qo‘yiladi.
  // now: fayl ekranda kutilyapti.
  function asset(api, path, format, keep, now) {
    if (!assets.has(path)) {
      const job = (async () => {
        const library = format === "lottie" ? loadLottie() : Promise.resolve();
        library.catch(() => {});
        let saved = await readFile(path);
        if (saved) stored.add(path);
        else saved = await queue(path, () => download(api, path, format));
        await library;
        const data = saved.text !== undefined
          ? { text: saved.text }
          : { url: URL.createObjectURL(new Blob([saved.buffer], { type: saved.type })) };
        return { data, saved };
      })();
      job.catch(() => assets.delete(path));
      assets.set(path, job);
    }
    if (now) hurry(path);
    const job = assets.get(path);
    if (keep) {
      job.then(({ saved }) => {
        if (stored.has(path)) return;
        stored.add(path);
        writeFile(path, saved);
      }).catch(() => {});
    }
    return job.then(({ data }) => data);
  }

  const emoji = (api, item, keep, now) =>
    asset(api, "/api/premium-emoji/file/" + item.id, item.format, keep, now);

  // Yuklanayotganda eski rasm ko‘rinmay turadi (almashib qolmasligi uchun).
  const hold = (box) => box.classList.add("nxs-wait");
  const release = (box) => box.classList.remove("nxs-wait");

  // Emojini olib, o‘z rasmimizni qaytaradi.
  function restore(box) {
    if (box.nxsOriginal) box.replaceChildren(...box.nxsOriginal);
    release(box);
  }

  // ---------- Animatsiyalarni yuritish ----------
  // Hammasini bitta hisoblagich yuritadi: har biri sekundiga ko‘pi bilan 30 kadr.
  // Kadrga ajratilgan vaqt tugasa, qolganlari keyingisida chiziladi,
  // shunda sekin telefonda ham bosishlar kechikmaydi.
  const STEP = 1000 / 30;
  const BUDGET = 7; // ms
  const playing = new Set();
  let frame = 0;

  function tick(now) {
    frame = 0;
    const start = performance.now();
    const due = [...playing]
      .filter((item) => now - item.drawn >= STEP - 4 && !item.holder.closest("[hidden]"))
      .sort((a, b) => a.drawn - b.drawn); // eng ko‘p kutgani birinchi
    for (const item of due) {
      item.render(now);
      if (performance.now() - start >= BUDGET) break;
    }
    loop();
  }

  function loop() {
    if (!frame && playing.size) frame = requestAnimationFrame(tick);
  }

  function lottiePlayer(holder, animation) {
    let elapsed = 0;
    let since = 0;
    const item = {
      holder,
      drawn: 0,
      render(now) {
        item.drawn = now;
        const seconds = (elapsed + Math.max(0, now - since)) / 1000;
        animation.goToAndStop((seconds * animation.frameRate) % animation.totalFrames, true);
      }
    };
    return {
      play() {
        if (still || playing.has(item)) return;
        since = performance.now();
        playing.add(item);
        loop();
      },
      pause() {
        if (playing.delete(item)) elapsed += performance.now() - since;
      },
      destroy() {
        playing.delete(item);
        animation.destroy();
      }
    };
  }

  // Animatsiya yasash og‘ir ish: navbat bilan bir kadrda bittadan,
  // oyna ochilishi qotib qolmasin.
  let line = Promise.resolve();
  const turn = () => (line = line.then(() =>
    new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve)))));

  // box ichiga emojini qo‘yadi; qaytgan obyekt bilan to‘xtatiladi.
  function draw(box, format, data) {
    if (!box.nxsOriginal) box.nxsOriginal = [...box.childNodes];
    release(box);

    if (format === "lottie") {
      const holder = el("span", "nxe-play");
      // lottie obyektni o‘zgartiradi, shuning uchun har safar yangidan o‘qiladi.
      const animationData = JSON.parse(data.text);
      box.replaceChildren(holder);
      const animation = window.lottie.loadAnimation({
        container: holder, renderer: "svg", loop: true, autoplay: false, animationData
      });
      const player = lottiePlayer(holder, animation);
      player.play();
      return player;
    }

    if (format === "video") {
      const video = el("video", "nxe-play");
      video.muted = true;
      video.loop = true;
      video.playsInline = true;
      video.autoplay = !still;
      video.src = data.url;
      box.replaceChildren(video);
      const play = () => { if (!still) video.play().catch(() => {}); };
      play();
      return { play, pause: () => video.pause(), destroy: () => { video.pause(); video.removeAttribute("src"); video.load(); } };
    }

    const image = el("img", "nxe-play");
    image.alt = "";
    image.src = data.url;
    box.replaceChildren(image);
    return { play() {}, pause() {}, destroy() {} };
  }

  function close() {
    if (!scene) return;
    clearTimeout(scene.timer);
    scene.observers.forEach((observer) => observer.disconnect());
    scene.cards.forEach((player) => player.destroy());
    scene.thumbs.forEach((player) => player.destroy());
    scene.thumbs.clear();
    scene.panel?.remove();
    scene = null;
  }

  // Tanlangan emojini hamma premium kartasiga qo‘yadi.
  async function dress(mine, item) {
    mine.wanted = item.id;
    const data = await emoji(mine.api, item, true, true);
    if (scene !== mine || mine.wanted !== item.id || mine.shown === item.id) return;
    mine.cards.forEach((player) => player.destroy());
    mine.cards = mine.boxes.map((box) => draw(box, item.format, data));
    mine.shown = item.id;
  }

  function undress(mine) {
    mine.wanted = mine.shown = "";
    mine.cards.forEach((player) => player.destroy());
    mine.cards = [];
    mine.boxes.forEach(restore);
  }

  function buildPanel(mine, info) {
    const panel = el("div", "nxe-admin");
    const toggle = el("button", "nxe-toggle", "Emoji tanlash (faqat admin ko‘radi)");
    const body = el("div", "nxe-body");
    const list = el("div", "nxe-list");
    const status = el("p", "nxe-status");
    const actions = el("div", "nxe-actions");
    const publish = el("button", "nxe-publish", "Hammaga ko‘rsatish");
    const hide = el("button", "nxe-hide", "Yashirish");
    toggle.type = publish.type = hide.type = "button";

    let saved = info.selected?.id || "";
    let chosen = saved;
    let published = Boolean(info.published && saved);
    let busy = false;

    function paint(message) {
      list.querySelectorAll(".nxe-item").forEach((button) => {
        button.classList.toggle("on", button.dataset.id === chosen);
        button.setAttribute("aria-pressed", String(button.dataset.id === chosen));
      });
      publish.disabled = busy || !chosen || (published && chosen === saved);
      hide.hidden = !published;
      hide.disabled = busy;
      status.textContent = message || (
        published && chosen === saved ? "Hozir hamma foydalanuvchi ko‘ryapti."
          : chosen ? "Bu tanlov hozircha faqat sizda ko‘rinyapti."
            : "Yoqqan emojini bosing."
      );
    }

    async function save(emojiId, visible) {
      busy = true;
      paint("Saqlanmoqda…");
      let message = "";
      try {
        const response = await request(mine.api, "/api/admin/premium-emoji", {
          method: "PUT",
          body: JSON.stringify({ emoji_id: emojiId, published: visible })
        });
        if (!response.ok) throw new Error(String(response.status));
        saved = emojiId;
        published = visible;
      } catch (_) {
        message = "Saqlanmadi. Mini App’ni qayta ochib urinib ko‘ring.";
      }
      busy = false;
      paint(message);
    }

    publish.addEventListener("click", () => save(chosen, true));
    hide.addEventListener("click", () => save(saved, false));

    // Faqat ko‘rinib turgan emojilar chiziladi, telefon qotmasligi uchun.
    const visible = new Set();
    const viewer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        const button = entry.target;
        if (!entry.isIntersecting) {
          visible.delete(button);
          mine.thumbs.get(button)?.destroy();
          mine.thumbs.delete(button);
          button.replaceChildren();
          return;
        }
        visible.add(button);
        const item = button.nxeItem;
        emoji(mine.api, item).then((data) => {
          if (scene !== mine || !visible.has(button) || mine.thumbs.has(button)) return;
          mine.thumbs.set(button, draw(button, item.format, data));
        }).catch(() => {});
      });
    }, { root: list, rootMargin: "40px 0px" });
    mine.observers.push(viewer);

    info.items.forEach((item, index) => {
      const button = el("button", "nxe-item");
      button.type = "button";
      button.dataset.id = item.id;
      button.nxeItem = item;
      button.setAttribute("aria-label", "Emoji " + (index + 1));
      button.addEventListener("click", () => {
        chosen = item.id;
        paint();
        dress(mine, item).catch(() => paint("Bu emoji yuklanmadi."));
      });
      list.append(button);
      viewer.observe(button);
    });

    body.hidden = published;
    toggle.setAttribute("aria-expanded", String(!body.hidden));
    toggle.addEventListener("click", () => {
      body.hidden = !body.hidden;
      toggle.setAttribute("aria-expanded", String(!body.hidden));
    });

    actions.append(publish, hide);
    body.append(list, status, actions);
    panel.append(toggle, body);
    mine.root.append(panel);
    mine.panel = panel;
    paint();
  }

  // Oyna yopilsa animatsiyalar to‘xtaydi, boshqa oynaga o‘tilsa o‘chiriladi.
  function watch(mine) {
    const removed = new MutationObserver(() => {
      if (!mine.root.isConnected && scene === mine) close();
    });
    removed.observe(mine.root.parentNode, { childList: true });
    mine.observers.push(removed);

    const backdrop = mine.root.closest(".modal-backdrop");
    if (!backdrop) return;
    const hidden = new MutationObserver(() => {
      const method = backdrop.hidden ? "pause" : "play";
      mine.cards.forEach((player) => player[method]());
      mine.thumbs.forEach((player) => player[method]());
    });
    hidden.observe(backdrop, { attributes: true, attributeFilter: ["hidden"] });
    mine.observers.push(hidden);
  }

  async function show(select, api) {
    close();
    const root = select?.parentNode?.querySelector(".nxg"); // gift-ui.js chizgan kartalar
    if (!root || !api?.initData) return;

    const mine = scene = {
      root, api, boxes: [...root.querySelectorAll(".nxg-grid .nxg-art")],
      cards: [], thumbs: new Map(), observers: [], panel: null, wanted: "", shown: "", timer: 0
    };
    watch(mine);

    const giveUp = () => { if (scene === mine && !mine.shown) mine.boxes.forEach(release); };

    // Oxirgi ma’lum holat darrov qo‘llanadi, javob kutilmaydi.
    const last = recall(api, "premium");
    if (!last || last.selected) {
      mine.boxes.forEach(hold);
      mine.timer = setTimeout(giveUp, WAIT_LIMIT);
    }
    if (last?.selected) dress(mine, last.selected).catch(giveUp);

    try {
      const fresh = await info(api, "/api/premium-emoji");
      remember(api, "premium", { selected: fresh.selected });
      if (scene !== mine) return;
      if (fresh.admin && fresh.items?.length) buildPanel(mine, fresh);
      if (fresh.selected) await dress(mine, fresh.selected);
      else undress(mine);
    } catch (_) {
      giveUp(); // xato bo‘lsa o‘z rasmlarimiz qoladi
    }
  }

  // Mini App ochilganda oldindan yuklab qo‘yiladi.
  async function preload(api) {
    if (!api?.initData) return;
    try {
      const fresh = await info(api, "/api/premium-emoji");
      remember(api, "premium", { selected: fresh.selected });
      if (fresh.selected) await emoji(api, fresh.selected, true);
    } catch (_) {
      // oyna ochilganda qayta uriniladi
    }
  }

  window.NexarPremiumEmoji = { show, preload };
  // gift-stickers.js ham ishlatadi.
  window.NexarSticker = { request, info, asset, draw, turn, hold, release, restore, recall, remember, WAIT_LIMIT };
})();
