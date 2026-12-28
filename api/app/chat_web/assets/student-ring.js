// 프로필 버튼과 둥근 메뉴(저장소 소유자 요청, 2026-12-27: 자그마한 동그란 프로필 버튼을 누르면 로지텍의 액션 링처럼 아이콘들이 둘레에 뜨게).
// 로그인하면 머리글의 이름 옆에 둥근 버튼이 생긴다. 누르면 그 아래로 여섯 아이콘이 둥글게 튀어나온다.
// 아이콘에 마우스나 키보드 초점이 닿으면 동그라미가 금공 심볼 모양으로 바뀌며 커지고 이름이 나온다. 손가락으로 쓰는 화면에서는 이름이 처음부터 보인다.
// 다섯 아이콘은 오른쪽 판(student-panel.js)의 화면을 열고, 하나는 로그아웃이다.
// chat.js와 student-panel.js 다음에 불린다. 판이 없으면 버튼도 만들지 않으므로 머리글은 예전 그대로다.
// 좁은 화면(680px 이하)에서는 로그아웃 버튼이 있던 자리에 이 버튼이 서고 로그아웃은 둥근 메뉴 안에서 한다(student.css의 data-profile-ring).
(() => {
  "use strict";
  const doc = document, Panel = globalThis.StudentPanel;
  const identity = doc.querySelector("#demo-identity"), logout = doc.querySelector("#demo-logout"), screen = doc.querySelector("#main-screen");
  const band = doc.querySelector("#main-screen > .masthead");
  if (!Panel || !identity || !logout || !screen || !doc.body || typeof identity.insertBefore !== "function") return;
  const { make, icon } = studentKit();
  // reach는 고리 가운데에서 아이콘 가운데까지, room은 커진 아이콘과 바탕 원까지 모두 들어가는 반지름이다. edge는 화면 가장자리와의 간격이다.
  const reach = 112, room = 168, edge = 8, leaveMs = 220;

  const button = make("button", "band-button profile-button");
  button.type = "button";
  button.id = "profile-button";
  button.setAttribute("aria-haspopup", "menu");
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", "profile-ring");
  button.append(icon("person"), make("span", "profile-mark"));
  identity.insertBefore(button, logout);
  identity.setAttribute("data-profile-ring", "");

  // 고리는 body 바로 아래의 화면 고정 층이다. 자리(--ring-x·y)와 줄임(--ring-scale)만 여기서 정하고 모양과 움직임은 student.css가 맡는다.
  const ring = make("div", "profile-ring");
  ring.id = "profile-ring";
  ring.hidden = true;
  ring.setAttribute("role", "menu");
  const hub = make("p", "ring-hub"), hubName = make("strong"), hubFacts = make("span");
  hub.setAttribute("aria-hidden", "true");
  hub.append(hubName, hubFacts);
  ring.append(hub);
  const choices = [
    ...Panel.views.map(view => ({ id: view.id, name: view.short ?? view.name, icon: view.icon, run: () => Panel.open(view.id, button) })),
    { id: "leave", name: "로그아웃", icon: "leave", run: () => logout.click() },
  ];
  const entries = choices.map((choice, index) => {
    const item = make("button", "ring-item"), name = make("span", "ring-name");
    const angle = index / choices.length * 2 * Math.PI - Math.PI / 2;
    item.type = "button";
    item.tabIndex = -1;
    item.dataset.ring = choice.id;
    item.setAttribute("role", "menuitem");
    item.style.setProperty("--ring-dx", `${Math.round(Math.cos(angle) * reach)}px`);
    item.style.setProperty("--ring-dy", `${Math.round(Math.sin(angle) * reach)}px`);
    item.style.setProperty("--ring-turn", String(index));
    item.append(icon(choice.icon), name);
    ring.append(item);
    return { choice, item, name };
  });
  doc.body.append(ring);

  let open = false, openedAt = null, openedView = null, hiding = null, seen = 0, record = null;
  function label() {
    button.setAttribute("aria-label", record?.warning.status === "current" ? t("내 정보, 학사경고 있음") : t("내 정보"));
    ring.setAttribute("aria-label", t("내 정보"));
    hubName.textContent = record?.profile.label ?? studentLabel ?? "";
    hubFacts.textContent = record?.profile.standing ?? "";
    for (const { choice, name } of entries) name.textContent = t(choice.name);
  }
  // 학사경고 표시(버튼의 붉은 점)와 가운데 원의 학년은 학생 기록에서 읽는다. 받지 못하면 이름만 보인다.
  async function refresh() {
    const turn = ++seen, student = selectedStudent;
    record = null;
    button.removeAttribute("data-warning");
    label();
    if (!student) return;
    const found = await globalThis.StudentRecord.load(student.id, uiLang);
    if (turn !== seen || !found) return;
    record = found;
    if (record.warning.status === "current") button.setAttribute("data-warning", "");
    label();
  }

  // 고리는 버튼 아래, 머리글 띠를 가리지 않는 자리에 뜨고, 화면 밖으로 나가지 않게 안쪽으로 민다. 화면이 고리보다 작으면 고리를 줄인다.
  function place() {
    const anchor = button.getBoundingClientRect(), width = window.innerWidth || 360, height = window.innerHeight || 640;
    const scale = Math.min(1, (width - edge * 2) / (room * 2), (height - edge * 2) / (room * 2)), half = room * scale;
    const within = (value, limit) => Math.min(Math.max(value, edge + half), limit - edge - half);
    const under = Math.max(anchor.bottom, band?.getBoundingClientRect().bottom ?? 0);
    ring.style.setProperty("--ring-x", `${Math.round(within(anchor.left + anchor.width / 2, width))}px`);
    ring.style.setProperty("--ring-y", `${Math.round(within(under + edge + half, height))}px`);
    ring.style.setProperty("--ring-scale", String(Math.round(scale * 100) / 100));
  }
  const drawerOpened = () => doc.body.getAttribute("data-conversation-drawer") === "open";
  function openRing(last = false) {
    if (open || !selectedStudent || drawerOpened()) return;
    if (hiding !== null) { clearTimeout(hiding); hiding = null; }
    // 좁은 화면에서는 오른쪽 판이 화면을 덮고 머리글을 막으므로 여기에 오지 않는다. 넓은 화면에서는 판을 열어 둔 채 다른 화면을 고를 수 있다.
    open = true;
    openedView = doc.body.getAttribute("data-view");
    ring.hidden = false;
    ring.inert = false;
    button.setAttribute("aria-expanded", "true");
    place();
    // 숨김을 푼 모양을 한 번 계산하게 한 뒤에 여는 표시를 붙여야 아이콘이 가운데에서 튀어나온다.
    void ring.offsetWidth;
    ring.setAttribute("data-open", "");
    const anchor = button.getBoundingClientRect();
    openedAt = { left: anchor.left, top: anchor.top };
    entries[last ? entries.length - 1 : 0].item.focus({ preventScroll: true });
  }
  // 닫는 길은 이 함수 하나다. 초점이 고리 안에 있으면 먼저 버튼으로 돌려놓는다. 아이콘이 모여드는 동안에는 누를 수 없다.
  function closeRing(restore = false) {
    if (!open) return;
    open = false;
    if (restore || ring.contains(doc.activeElement)) button.focus({ preventScroll: true });
    button.setAttribute("aria-expanded", "false");
    ring.removeAttribute("data-open");
    ring.inert = true;
    const rest = () => { hiding = null; if (!open) ring.hidden = true; };
    if (reducedMotion()) rest(); else hiding = setTimeout(rest, leaveMs);
  }
  function step(delta) {
    const now = entries.findIndex(entry => entry.item === doc.activeElement);
    const next = delta === "first" ? 0 : delta === "last" ? entries.length - 1 : ((now < 0 ? 0 : now + delta) + entries.length) % entries.length;
    entries[next].item.focus({ preventScroll: true });
  }

  button.addEventListener("click", () => (open ? closeRing(true) : openRing()));
  button.addEventListener("keydown", event => {
    if ((event.key === "Enter" || event.key === " ") && event.repeat) event.preventDefault();
    else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (open) step(event.key === "ArrowUp" ? "last" : "first"); else openRing(event.key === "ArrowUp");
    } else if (event.key === "Escape" && open) { event.preventDefault(); event.stopPropagation(); closeRing(true); }
  });
  const keys = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1, Home: "first", End: "last" };
  ring.addEventListener("keydown", event => {
    if (Object.hasOwn(keys, event.key)) { event.preventDefault(); step(keys[event.key]); }
    else if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); closeRing(true); }
    // 고리는 문서 끝에 있으므로 Tab은 초점을 버튼으로 돌려놓은 뒤 거기서 다음(Shift면 앞) 칸으로 가게 한다.
    else if (event.key === "Tab") closeRing(true);
    else if ((event.key === "Enter" || event.key === " ") && event.repeat) event.preventDefault();
  });
  for (const { choice, item } of entries) item.addEventListener("click", () => { if (open) { closeRing(true); choice.run(); } });
  // 아이콘이 아닌 곳(가운데 원, 바탕 원, 고리 밖)을 누르면 닫는다.
  doc.addEventListener("pointerdown", event => {
    if (open && !button.contains(event.target) && !entries.some(entry => entry.item.contains(event.target))) closeRing(false);
  }, true);
  // 화면 크기가 바뀌면 자리를 다시 잡고, 문서가 굴러 버튼이 옮겨 가면 닫는다.
  const follow = () => {
    if (!open) return;
    const box = button.getBoundingClientRect();
    if (Math.abs(box.left - openedAt.left) > 1 || Math.abs(box.top - openedAt.top) > 1) closeRing(false); else place();
  };
  window.addEventListener("resize", follow);
  doc.addEventListener("scroll", event => { if (!ring.contains(event.target)) follow(); }, true);
  window.addEventListener("popstate", () => closeRing(false));
  // 첫 화면과 채팅 화면이 바뀌거나, 대화 목록 서랍이 열리거나, 로그인 화면으로 나가면 닫는다.
  new MutationObserver(() => {
    if (open && (doc.body.getAttribute("data-view") !== openedView || drawerOpened())) closeRing(false);
  }).observe(doc.body, { attributes: true, attributeFilter: ["data-view", "data-conversation-drawer"] });
  new MutationObserver(() => { if (screen.hidden) closeRing(false); }).observe(screen, { attributes: true, attributeFilter: ["hidden"] });
  onLangChange(() => void refresh());
  onStudentChange(() => { if (!selectedStudent) closeRing(false); void refresh(); });
  void refresh();
})();
