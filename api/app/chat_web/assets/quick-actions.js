// + 메뉴(#137의 빠른 실행 링을 2026-12-21에 메뉴로 다시 만들었다). 입력 줄 맨 앞의 + 버튼을 누르면
// 사진 첨부·손글씨 입력과 자주 쓰는 학사 기능 세 가지가 아이콘과 이름이 함께 적힌 메뉴로 열린다.
// chat.js 다음에 불리며, 새 기능을 만들지 않고 이미 있는 버튼을 대신 누른다. 사진은 #photo-attach,
// 손글씨는 #handwriting-button, 학사 기능은 첫 화면의 [data-feature] 카드다. 시연 계정 확인은 카드가 맡는다.
//
// 이 메뉴가 켜진 입력 줄에서는 클립·펜 버튼을 줄에서 감춘다(quick-actions.css). 두 버튼은 문서에 그대로 남아
// 메뉴가 대신 누른다. 메뉴는 body 바로 아래의 화면 고정 층이고, + 버튼 위에 자리가 있으면 위로, 없으면 아래로 연다.
// 질문 칸(textarea)에는 아무것도 덮거나 붙이지 않는다. iPad 손글씨 입력(Scribble)이 그 칸에서 그대로 동작한다.
(() => {
  "use strict";
  const doc = document;
  const row = doc.querySelector(".composer-row");
  if (!row || typeof doc.createElementNS !== "function" || typeof row.insertBefore !== "function" || !doc.body) return;

  // 문구 사전. chat.js의 사전과 따로 두고, <html lang>이 바뀌면 이 표로 다시 쓴다. 학사 기능의 이름은 첫 화면 카드와 같다.
  const text = {
    ko: { toggle: "첨부·바로가기", photo: "사진 첨부", handwriting: "손글씨 입력", graduation: "졸업 체크", biskit: "비교과 추천", calendar: "학사 일정" },
    en: { toggle: "Attach and shortcuts", photo: "Attach photo", handwriting: "Handwriting input", graduation: "Graduation check", biskit: "Extracurricular picks", calendar: "Academic calendar" },
    zh: { toggle: "附件与快捷方式", photo: "附加照片", handwriting: "手写输入", graduation: "毕业检查", biskit: "非学科活动推荐", calendar: "学年日程" },
  };
  const svgNs = "http://www.w3.org/2000/svg";
  // 아이콘은 24칸 선 그림이다. 졸업 체크·비교과 추천·손글씨는 화면의 카드·펜 버튼과 같은 그림을 쓴다.
  // 앞의 둘은 입력 줄의 버튼을, 뒤의 셋은 첫 화면의 카드를 대신 누른다. group이 바뀌는 자리에 구분선을 긋는다.
  const actions = [
    { id: "photo", group: "attach", selector: "#photo-attach", paths: ["M4 8.5A1.5 1.5 0 0 1 5.5 7h2.2l1.5-2h5.6l1.5 2h2.2A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5Z"], circles: [[12, 13, 3.2]] },
    { id: "handwriting", group: "attach", selector: "#handwriting-button", paths: ["M4 20h4L19 9a2.83 2.83 0 0 0-4-4L4 16Z", "m13.5 6.5 4 4"] },
    { id: "graduation", group: "feature", feature: "graduation", paths: ["M5.2 16.5a8 8 0 1 1 13.6 0", "m8.6 12.4 2.5 2.5 4.5-5", "M4 19.5h16"] },
    { id: "biskit", group: "feature", feature: "biskit", paths: ["M7.5 6.5H11l3 4.2M7.5 17.5H11l3-4.2", "M11 6.5v11"], circles: [[5.5, 6.5, 2], [5.5, 17.5, 2], [18, 12, 2.6]] },
    { id: "calendar", group: "feature", feature: "calendar", paths: ["M5 6.5h14v13H5Z", "M5 10.5h14", "M9 4v4.5M15 4v4.5"] },
  ];
  // 카드는 채팅 화면에서 문서 밖으로 빠지므로 처음 한 번 찾아 둔다. chat.js도 같은 때 카드를 기억해 둔다.
  const cards = new Map(actions.filter(action => action.feature)
    .map(action => [action.feature, doc.querySelector(`[data-feature="${action.feature}"]`)]));
  // edge는 메뉴와 화면 가장자리 사이, gap은 메뉴와 + 버튼 사이의 간격이다. waitMs는 홈으로 돌아가길 기다리는 한도다.
  const edge = 8, gap = 8, waitMs = 1500;

  const lang = () => {
    const value = String(doc.documentElement?.getAttribute?.("lang") || "").toLowerCase();
    return value.startsWith("en") ? "en" : value.startsWith("zh") ? "zh" : "ko";
  };
  const say = key => text[lang()][key];
  const nextFrame = callback => (typeof window.requestAnimationFrame === "function"
    ? window.requestAnimationFrame(callback) : setTimeout(() => callback(Date.now()), 16));
  const svg = (name, attributes = {}) => {
    const node = doc.createElementNS(svgNs, name);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
    return node;
  };
  const icon = ({ paths = [], circles = [] }) => {
    const node = svg("svg", { viewBox: "0 0 24 24", width: 22, height: 22, "aria-hidden": "true", focusable: "false" });
    for (const d of paths) node.append(svg("path", { d }));
    for (const [cx, cy, r] of circles) node.append(svg("circle", { cx, cy, r }));
    return node;
  };
  const make = (tag, className) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    return node;
  };

  // + 버튼. 사진·펜 버튼과 같은 .attach-button이라 44px 조작 영역과 3:1 경계를 그대로 받는다.
  const toggle = make("button", "attach-button quick-toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-haspopup", "menu");
  toggle.setAttribute("aria-expanded", "false");
  toggle.setAttribute("aria-controls", "quick-menu");
  toggle.append(icon({ paths: ["M12 5v14M5 12h14"] }));
  row.insertBefore(toggle, row.firstChild);
  row.setAttribute("data-quick-actions", "");

  // 메뉴는 body 바로 아래 고정 층이다. 유리 판(backdrop-filter)이 고정 위치의 기준을 바꾸지 않게 판 밖에 둔다.
  const menu = make("div", "quick-menu");
  menu.id = "quick-menu";
  menu.setAttribute("role", "menu");
  menu.hidden = true;
  const rules = [];
  const entries = actions.map((action, index) => {
    if (index > 0 && actions[index - 1].group !== action.group) {
      const rule = make("div", "quick-menu-rule");
      rule.setAttribute("role", "separator");
      rules.push({ rule, before: actions[index - 1].group, after: action.group });
      menu.append(rule);
    }
    const item = make("button", "quick-menu-item");
    item.type = "button";
    item.tabIndex = -1;
    item.dataset.quickAction = action.id;
    item.setAttribute("role", "menuitem");
    const name = make("span", "quick-menu-name");
    item.append(icon(action), name);
    menu.append(item);
    return { action, item, name };
  });
  doc.body.append(menu);

  let open = false, waiting = 0, openedAt = null, openedView = null;
  const visible = () => entries.filter(entry => !entry.item.hidden);
  const enabled = () => visible().filter(entry => !entry.item.disabled);

  function label() {
    toggle.setAttribute("aria-label", say("toggle"));
    menu.setAttribute("aria-label", say("toggle"));
    for (const entry of entries) entry.name.textContent = say(entry.action.id);
  }
  function target(action) {
    return action.feature ? cards.get(action.feature) ?? null : doc.querySelector(action.selector);
  }
  // 대상 버튼이 없으면 그 항목을 숨기고, 잠겨 있으면 항목도 잠근다. 열 때마다 다시 본다.
  // 구분선은 앞뒤 묶음에 보이는 항목이 모두 있을 때만 보인다.
  function refresh() {
    for (const entry of entries) {
      const node = target(entry.action);
      entry.item.hidden = !node || node.hidden === true;
      const locked = Boolean(node?.disabled) || node?.getAttribute?.("aria-disabled") === "true";
      entry.item.disabled = locked;
      if (locked) entry.item.setAttribute("aria-disabled", "true");
      else entry.item.removeAttribute("aria-disabled");
    }
    const shown = group => visible().some(entry => entry.action.group === group);
    for (const { rule, before, after } of rules) rule.hidden = !(shown(before) && shown(after));
  }
  // 지금 보이는 칸. 화면을 확대했으면 보이는 칸(visualViewport)을 쓴다.
  function viewport() {
    const view = window.visualViewport;
    if (view && view.width > 0 && view.height > 0) {
      return { left: view.offsetLeft || 0, top: view.offsetTop || 0, width: view.width, height: view.height };
    }
    return { left: 0, top: 0, width: window.innerWidth || 360, height: window.innerHeight || 640 };
  }
  // 메뉴 자리. + 버튼 위에 메뉴가 들어갈 자리가 있으면 위로 연다. 없으면 아래를 보고, 둘 다 모자라면 더 넓은 쪽으로 연다.
  // 그래서 채팅 화면처럼 아래쪽에 있는 +는 위로, 첫 화면처럼 위쪽에 있는 +는 아래로 열린다. 왼쪽 선은 + 버튼에 맞추고
  // 화면 가장자리 8px 안으로 민다. 메뉴가 화면보다 크면 CSS의 max-height가 줄이고 메뉴 안에서 굴린다.
  function place() {
    const anchor = toggle.getBoundingClientRect(), box = menu.getBoundingClientRect(), view = viewport();
    const above = anchor.top - view.top - gap - edge, below = view.top + view.height - anchor.bottom - gap - edge;
    const up = box.height <= above || (box.height > below && above >= below);
    const top = up ? anchor.top - box.height - gap : anchor.bottom + gap;
    const x = Math.max(view.left + edge, Math.min(anchor.left, view.left + view.width - box.width - edge));
    const y = Math.max(view.top + edge, Math.min(top, view.top + view.height - box.height - edge));
    menu.style.setProperty("--quick-menu-x", `${Math.round(x)}px`);
    menu.style.setProperty("--quick-menu-y", `${Math.round(y)}px`);
    menu.setAttribute("data-side", up ? "above" : "below");
  }
  // 대화 목록 서랍이 열려 본문이 막힌 동안은 메뉴를 열지 않는다(chat.js가 서랍을 열 때 질문 폼을 inert로 만든다).
  function drawerOpen() {
    return doc.body.getAttribute("data-conversation-drawer") === "open" || doc.querySelector("#composer")?.inert === true;
  }
  function openMenu(focusLast = false) {
    if (open || drawerOpen()) return;
    cancelWaiting();
    refresh();
    if (!visible().length) return;
    open = true;
    openedView = doc.body.getAttribute("data-view");
    menu.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    place();
    // 연 순간의 + 자리. 자리를 다시 잡아도 고쳐 적지 않는다. 조금씩 밀려도 연 자리에서 1px 넘게 벗어나면 닫는다.
    const anchor = toggle.getBoundingClientRect();
    openedAt = { left: anchor.left, top: anchor.top };
    const list = enabled();
    (focusLast ? list[list.length - 1] : list[0])?.item.focus();
  }
  // 닫는 길은 이 함수 하나다. 초점이 메뉴 안에 남아 있으면 숨기기 전에 + 버튼으로 옮긴다.
  // 초점을 옮기며 화면을 굴리지 않는다. 문서가 굴러 +가 옮겨 가서 닫는 경우, 굴린 자리를 +가 보이는 곳으로 되돌리면 안 된다.
  function closeMenu(restore = false) {
    if (!open) return;
    open = false;
    if (restore || menu.contains(doc.activeElement)) toggle.focus({ preventScroll: true });
    menu.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
  }
  // 채팅 화면에서 학사 기능을 고르면 홈으로 돌아간 뒤, 홈 화면이 적용되고 카드가 문서에 다시 붙으면 누른다.
  // 기다리는 동안 학생이 화면을 옮기거나(뒤로 가기·다른 곳 누르기) 메뉴를 다시 열면 실행하지 않는다.
  function cancelWaiting() { waiting++; }
  // 누를 수 있는 대상인지. 열 때 항목을 숨기거나 잠근 규칙(disabled·hidden·aria-disabled)을 누르기 직전에도 다시 본다.
  function usable(node) {
    return Boolean(node) && !node.disabled && node.hidden !== true && node.getAttribute?.("aria-disabled") !== "true";
  }
  // 홈·채팅 화면이 아직 적용되지 않았어도, 이미 채팅 화면을 요청했는지 본다. chat.js는 채팅 화면을 요청하는 순간
  // 주소에 #chat을 붙이고(pushState) 전환 방향(data-chat-direction="forward")을 적는다. 화면은 그 뒤에 바뀐다.
  function chatRequested() {
    return window.location?.hash === "#chat" || doc.body.getAttribute("data-chat-direction") === "forward";
  }
  function afterHome(node, fire) {
    // 첫 화면에서는 바로 누른다. 카드가 화면에서 떨어져 나갔으면(isConnected false) 보관해 둔 카드를 누르지 않는다.
    if (doc.body.getAttribute("data-view") !== "chat") { if (usable(node) && node.isConnected !== false) fire(); return; }
    const home = doc.querySelector("#home-button");
    if (!home || home.hidden || home.disabled) return;
    const ticket = ++waiting;
    const started = Date.now();
    home.click();
    const check = () => {
      if (ticket !== waiting) return;
      const screen = doc.querySelector("#main-screen");
      if (screen?.hidden || Date.now() - started > waitMs) { cancelWaiting(); return; }
      // 홈에 닿았어도 그사이 학생이 다시 채팅 화면(새 대화 등)을 요청했으면 그 화면이 그려지기 전이라도 누르지 않는다.
      if (chatRequested()) { cancelWaiting(); return; }
      if (doc.body.getAttribute("data-view") === "home" && node.isConnected !== false) {
        cancelWaiting();
        // 홈으로 오는 사이 대상이 잠기거나 숨으면 누르지 않는다.
        if (usable(node)) fire();
        return;
      }
      nextFrame(check);
    };
    nextFrame(check);
  }
  function run(entry) {
    if (!open || entry.item.disabled || entry.item.hidden) return;
    const node = target(entry.action);
    // 메뉴가 사라져도 초점이 갈 곳이 있게 먼저 + 버튼에 둔다. 사진 창을 닫으면 초점은 + 버튼에 남고,
    // 필기 칸과 패널은 열리면서 초점을 가져간다.
    closeMenu(true);
    if (!usable(node)) return;
    // 입력 줄의 버튼(사진·손글씨)은 홈과 채팅 화면에 똑같이 있으므로 그 자리에서 바로 누른다.
    if (!entry.action.feature) { node.click(); return; }
    afterHome(node, () => node.click());
  }
  function step(from, delta) {
    const list = enabled();
    if (!list.length) return;
    const index = list.findIndex(entry => entry.item === from);
    const next = delta === "first" ? list[0] : delta === "last" ? list[list.length - 1]
      : list[((index < 0 ? 0 : index + delta) + list.length) % list.length];
    next.item.focus();
  }

  toggle.addEventListener("click", () => (open ? closeMenu(true) : openMenu()));
  toggle.addEventListener("keydown", event => {
    // 항목을 Enter로 고르면 초점이 +로 돌아온다. 키를 누르고 있어 되풀이되는 Enter·Space가 +를 눌러 메뉴를 다시 열면,
    // 홈으로 가던 실행이 취소된다. 되풀이 키는 기본 동작(click)을 막아 버린다.
    if ((event.key === "Enter" || event.key === " ") && event.repeat) { event.preventDefault(); return; }
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      if (open) step(null, event.key === "ArrowUp" ? "last" : "first");
      else openMenu(event.key === "ArrowUp");
    } else if (event.key === "Escape" && open) {
      event.preventDefault(); event.stopPropagation(); closeMenu(true);
    }
  });
  menu.addEventListener("keydown", event => {
    const current = doc.activeElement;
    const keys = { ArrowDown: 1, ArrowUp: -1, Home: "first", End: "last" };
    if (Object.hasOwn(keys, event.key)) { event.preventDefault(); step(current, keys[event.key]); return; }
    if (event.key === "Escape") {
      // 메뉴만 닫는다. 문서의 Esc 처리기(필기 패드·서랍·다른 메뉴)까지 올라가지 않게 막는다.
      event.preventDefault(); event.stopPropagation(); closeMenu(true);
    // Tab은 막지 않는다. 초점을 + 버튼에 먼저 돌려 두면 브라우저가 거기서 다음(Shift면 앞) 칸으로 옮긴다.
    // 메뉴는 body 끝에 있어 그대로 두면 초점이 문서 끝으로 건너뛴다.
    } else if (event.key === "Tab") closeMenu(true);
    // 버튼은 Enter·Space를 누르면 click을 한 번 낸다. 길게 눌러 되풀이되는 키는 막아 두 번 실행하지 않는다.
    else if ((event.key === "Enter" || event.key === " ") && event.repeat) event.preventDefault();
  });
  for (const entry of entries) entry.item.addEventListener("click", () => run(entry));
  // 바깥을 누르면 메뉴만 닫는다. 누른 자리의 기본 동작은 막지 않는다. 카드를 기다리던 실행도 이때 취소한다.
  doc.addEventListener("pointerdown", event => {
    if (menu.contains(event.target) || toggle.contains(event.target)) return;
    cancelWaiting();
    if (open) closeMenu(false);
  }, true);
  // 뒤로 가기·주소 조각 변화로 화면이 바뀌면 기다리던 실행을 버리고, 열린 메뉴도 닫는다.
  const leave = () => { cancelWaiting(); closeMenu(false); };
  window.addEventListener?.("popstate", leave);
  window.addEventListener?.("hashchange", leave);
  // 메뉴는 화면 좌표에 고정돼 있다. + 버튼이 옮겨 가면(문서가 굴렀거나 창 크기가 바뀌어) 닫는다.
  // 안쪽 칸(답이 이어 나오는 대화 칸)이 굴러도 신호가 오므로 + 버튼이 실제로 옮겨 갔을 때만 닫고,
  // +가 제자리면(키보드가 열리고 닫히는 등) 새 화면 크기에 맞춰 자리만 다시 잡는다.
  const follow = () => {
    if (!open || !openedAt) return;
    const box = toggle.getBoundingClientRect();
    if (Math.abs(box.left - openedAt.left) > 1 || Math.abs(box.top - openedAt.top) > 1) closeMenu(false);
    else place();
  };
  window.addEventListener?.("resize", follow);
  window.visualViewport?.addEventListener?.("resize", follow);
  window.visualViewport?.addEventListener?.("scroll", follow);
  doc.addEventListener("scroll", event => { if (!menu.contains(event.target)) follow(); }, true);
  if (typeof MutationObserver === "function" && doc.documentElement) {
    new MutationObserver(label).observe(doc.documentElement, { attributes: true, attributeFilter: ["lang"] });
    // 메뉴를 연 채 답이 끝나 사진 버튼이 다시 켜지는 것처럼, 대상의 잠금·숨김이 바뀌면 열린 메뉴의 항목도 바로 따라간다.
    const locks = new MutationObserver(() => {
      if (!open) return;
      refresh();
      if (!visible().length) { closeMenu(true); return; }
      // 초점을 가진 항목이 잠기거나 숨으면 초점을 + 버튼으로 옮긴다. 그대로 두면 초점이 문서(body)로 떨어져 Esc와 화살표가 메뉴에 닿지 않는다.
      if (menu.contains(doc.activeElement) && (doc.activeElement.disabled || doc.activeElement.hidden)) toggle.focus({ preventScroll: true });
      place();
    });
    for (const action of actions) {
      const node = target(action);
      if (node) locks.observe(node, { attributes: true, attributeFilter: ["disabled", "hidden", "aria-disabled"] });
    }
    // 열어 둔 사이 홈·채팅 화면이 바뀌면(알림을 눌러 대화를 여는 등) 메뉴를 닫는다. 화면이 바뀌면 + 자리도 바뀐다.
    // 대화 목록 서랍이 열리면(화면 낭독기로 연 경우 포함) 본문 조작이 막히므로 본문 밖에 붙은 메뉴도 닫는다.
    new MutationObserver(() => {
      if (!open) return;
      if (doc.body.getAttribute("data-view") !== openedView || drawerOpen()) closeMenu(false);
    }).observe(doc.body, { attributes: true, attributeFilter: ["data-view", "data-conversation-drawer"] });
    // 로그아웃처럼 본문 화면(#main-screen)이 통째로 숨어 로그인 화면으로 바뀌면 data-view는 그대로다.
    // 포인터 누름 없이(화면 낭독기·키보드) 바뀌어도 메뉴를 닫는다.
    const screen = doc.querySelector("#main-screen");
    if (screen) {
      new MutationObserver(() => { if (open && screen.hidden) closeMenu(false); })
        .observe(screen, { attributes: true, attributeFilter: ["hidden"] });
    }
  }
  label();
})();
