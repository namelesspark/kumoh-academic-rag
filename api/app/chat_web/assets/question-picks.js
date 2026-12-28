// 질문 추천(저장소 소유자 요청, 2026-12-28: 「현재 학생의 기준에 맞게 어떤 질문을 해야할지 판단해서 질문을 채팅창에다가 적어주는」 기능).
// 입력 줄 맨 앞의 「질문 추천」을 누르면 이 학생의 학적 기록을 보고 고른 질문이 까닭과 함께 목록으로 열린다. 하나를 고르면
// 그 글을 질문 칸에 적어 둔다. 보내지는 않는다. 읽어 보고 고쳐서 보내는 일은 학생이 한다.
//
// 고르는 일은 서버의 규칙이 한다(GET /api/v1/question-picks). 로그인하지 않았으면 누구에게나 맞는 규정 질문이 오고 로그인 버튼이 함께 나온다.
// 까닭에는 학생의 숫자가 들어 있다. 화면에 보이기만 하고, 질문 칸에 적거나 보내거나 저장하지 않는다.
//
// 이 자리에 있던 + 메뉴(#137)는 없앴다. 더하는 버튼처럼 생겼는데 졸업 요건 진단·비교과 추천·학사 일정이 나와 앞뒤가 맞지 않았다(같은 날 지적).
// 세 기능은 첫 화면의 카드에 있고, 사진 버튼은 다시 줄에 놓였다.
// chat.js 다음에 불린다. 질문 칸(textarea)에는 처리기도 덮개도 붙이지 않아 태블릿 펜 글씨가 그대로 들어간다. 목록은 body 바로 아래의 화면 고정 층이다.
(() => {
  "use strict";
  const doc = document, row = doc.querySelector(".composer-row"), screen = doc.querySelector("#main-screen");
  if (!row || !screen || !doc.body || typeof doc.createElementNS !== "function" || typeof row.insertBefore !== "function") return;

  // 한 번에 보일 질문 수. edge는 목록과 화면 가장자리 사이, gap은 목록과 입력 줄 사이의 간격이다. waitMs는 서버를 기다리는 한도다.
  const most = 4, edge = 8, gap = 8, waitMs = 6000;
  const svgNs = "http://www.w3.org/2000/svg";
  const make = (tag, className, content) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  };
  // 24칸 선 그림.
  const icon = (className, ...paths) => {
    const drawing = doc.createElementNS(svgNs, "svg");
    for (const [name, value] of [["class", className], ["viewBox", "0 0 24 24"], ["width", "20"], ["height", "20"], ["aria-hidden", "true"], ["focusable", "false"]]) drawing.setAttribute(name, value);
    for (const d of paths) {
      const path = doc.createElementNS(svgNs, "path");
      path.setAttribute("d", d);
      drawing.append(path);
    }
    return drawing;
  };

  const button = make("button", "picks-button"), buttonName = make("span", "picks-button-name");
  button.type = "button";
  button.id = "question-picks-button";
  button.setAttribute("aria-haspopup", "menu");
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", "question-picks");
  // 전구. 말풍선에 별을 넣은 그림은 작게 그리면 +로 보여 새 대화 그림과 헷갈렸다.
  button.append(icon("picks-button-icon", "M9.4 16.2v-1c0-.9-.4-1.6-1.1-2.2a5.6 5.6 0 1 1 7.4 0c-.7.6-1.1 1.3-1.1 2.2v1Z", "M9.8 19.6h4.4"), buttonName);
  row.insertBefore(button, row.firstChild);

  const menu = make("div", "question-picks");
  menu.id = "question-picks";
  menu.hidden = true;
  menu.setAttribute("role", "menu");
  doc.body.append(menu);

  // written은 여기서 질문 칸에 적어 준 글, kept는 그때 칸에 있던 학생의 글이다. 학생의 글은 지우지 않고 목록에 남겨 되돌릴 수 있게 한다.
  let open = false, openedAt = null, openedView = null, items = [], drawn = 0, written = null, kept = null;

  // 받은 질문은 학생과 언어마다 한 번만 받는다. 받지 못한 것은 남기지 않아 다시 누르면 또 받는다.
  const answers = new Map();
  const words = value => (typeof value === "string" && value.trim() ? value.trim().slice(0, 200) : null);
  function clean(value) {
    if (!Array.isArray(value?.picks)) return null;
    const picks = value.picks.filter(pick => words(pick?.question)).map(pick => ({ id: words(pick.id) ?? "", question: words(pick.question), reason: words(pick.reason) }));
    return picks.length ? picks : null;
  }
  async function ask(student, lang) {
    try {
      const response = await fetch(withLang(`/api/v1/question-picks${student ? `?student_id=${encodeURIComponent(student)}` : ""}`, lang),
        { headers: { Accept: "application/json" }, signal: AbortSignal.timeout(waitMs) });
      return response.ok ? clean(await response.json()) : null;
    } catch { return null; }
  }
  function load() {
    const student = selectedStudent?.id ?? "", lang = uiLang, key = `${student}|${lang}`;
    if (!answers.has(key)) {
      const entry = { picks: null };
      entry.done = ask(student, lang).then(picks => {
        entry.picks = picks;
        if (!picks) answers.delete(key);
        return picks;
      });
      answers.set(key, entry);
    }
    return answers.get(key);
  }
  // 이 대화에서 이미 물은 질문은 빼고 다음 질문을 보인다. 모두 물었으면 처음부터 다시 보인다.
  function choose(picks) {
    const asked = new Set((requestedChatView ? activeConversation?.messages ?? [] : []).filter(each => each.role === "question").map(each => String(each.text).trim()));
    const rest = picks.filter(pick => !asked.has(pick.question));
    return (rest.length ? rest : picks).slice(0, most);
  }

  function addItem(id, question, reason, run, mark) {
    const item = make("button", "question-pick");
    item.type = "button";
    item.tabIndex = -1;
    item.dataset.pick = id;
    item.setAttribute("role", "menuitem");
    if (reason) item.append(make("span", "question-pick-why", reason));
    item.append(make("span", "question-pick-text", question), mark);
    item.addEventListener("click", () => { if (open) run(); });
    menu.append(item);
    items.push(item);
  }
  // 칸에 적어 넣는다는 뜻의 화살표(왼쪽 위를 가리킨다). 누르면 바로 보내지는 것이 아님을 그림으로도 알린다.
  const fill = () => icon("question-pick-mark", "M7 15.5V7h8.5M7.4 7.4 17 17");
  function draw(state, picks = []) {
    menu.replaceChildren();
    items = [];
    if (state === "ready") {
      for (const pick of choose(picks)) addItem(pick.id, pick.question, pick.reason, () => write(pick.question), fill());
      if (kept !== null && kept !== input.value) addItem("kept", kept.trim(), t("쓰던 질문"), () => write(kept), fill());
      if (!selectedStudent) {
        const rule = make("div", "question-picks-rule");
        rule.setAttribute("role", "separator");
        menu.append(rule);
        addItem("login", t("로그인하고 내 기록으로 추천받기"), null, () => { closeMenu(false); openStudents(); },
          icon("question-pick-mark", "M12 5a3.6 3.6 0 1 1 0 7.2A3.6 3.6 0 0 1 12 5Z", "M5 19.5c.9-3.4 3.5-5.2 7-5.2s6.1 1.8 7 5.2"));
      }
      return;
    }
    const note = make("p", "question-picks-note", t(state === "waiting" ? "질문을 고르고 있어요…" : "추천 질문을 가져오지 못했어요"));
    note.setAttribute("role", "status");
    menu.append(note);
    if (state === "failed") addItem("retry", t("다시 시도"), null, () => void show(), icon("question-pick-mark", "M18.5 12a6.5 6.5 0 1 1-2-4.7", "M18.8 4.6v3.6h-3.6"));
  }
  // 받아 둔 질문이 있으면 바로 그린다. 없으면 기다리는 글을 보이다가 오는 대로 바꾼다. 그사이 닫거나 다시 열었으면 늦게 온 답은 버린다.
  async function show(focus = "first") {
    const turn = ++drawn, entry = load();
    if (!entry.picks) {
      if (menu.contains(doc.activeElement)) button.focus({ preventScroll: true });
      draw("waiting");
      place();
      await entry.done;
      if (turn !== drawn || !open) return;
    }
    draw(entry.picks ? "ready" : "failed", entry.picks ?? []);
    place();
    if (doc.activeElement === button || menu.contains(doc.activeElement)) step(focus);
  }

  // 고른 글을 질문 칸에 적는다. 마우스·키보드로는 초점을 칸 끝에 두어 이어서 고칠 수 있게 하고,
  // 손가락으로 쓰는 화면에서는 자판이 올라와 글을 가리지 않게 보내기 버튼에 둔다.
  function write(question) {
    const own = input.value;
    const back = question === kept;
    if (own.trim() && own !== written && own !== question) kept = own; else if (back) kept = null;
    input.value = question;
    written = back ? null : question;
    updateSend();
    closeMenu(true);
    if (window.matchMedia?.("(pointer: coarse)").matches && !send.disabled) { send.focus({ preventScroll: true }); return; }
    input.focus({ preventScroll: true });
    input.setSelectionRange?.(question.length, question.length);
  }

  // 지금 보이는 칸. 화면을 확대했거나 자판이 올라왔으면 보이는 칸(visualViewport)을 쓴다.
  function viewport() {
    const view = window.visualViewport;
    if (view && view.width > 0 && view.height > 0) return { left: view.offsetLeft || 0, top: view.offsetTop || 0, width: view.width, height: view.height };
    return { left: 0, top: 0, width: window.innerWidth || 360, height: window.innerHeight || 640 };
  }
  // 목록 자리. 왼쪽 선은 입력 줄에 맞추고, 입력 줄보다 넓어지지 않는다. 줄 아래에 다 들어갈 자리가 있으면 아래로, 없으면 위로 연다. 둘 다 모자라면 넓은 쪽으로 연다.
  // 그래서 줄이 아래쪽에 있는 채팅 화면에서는 위로, 위쪽에 있는 첫 화면에서는 아래로 열린다. 목록이 화면보다 크면 CSS가 줄이고 안에서 굴린다.
  function place() {
    const anchor = row.getBoundingClientRect(), view = viewport();
    menu.style.setProperty("--question-picks-width", `${Math.floor(anchor.width)}px`);
    const box = menu.getBoundingClientRect();
    const above = anchor.top - view.top - gap - edge, below = view.top + view.height - anchor.bottom - gap - edge;
    const up = box.height > below && (box.height <= above || above >= below);
    const top = up ? anchor.top - box.height - gap : anchor.bottom + gap;
    const x = Math.max(view.left + edge, Math.min(anchor.left, view.left + view.width - box.width - edge));
    const y = Math.max(view.top + edge, Math.min(top, view.top + view.height - box.height - edge));
    menu.style.setProperty("--question-picks-x", `${Math.round(x)}px`);
    menu.style.setProperty("--question-picks-y", `${Math.round(y)}px`);
    menu.setAttribute("data-side", up ? "above" : "below");
  }
  // 대화 목록 서랍이 열려 본문이 막힌 동안은 열지 않는다(chat.js가 서랍을 열 때 질문 폼을 inert로 만든다).
  const drawerOpened = () => doc.body.getAttribute("data-conversation-drawer") === "open" || row.closest?.("#composer")?.inert === true;
  function openMenu(focus = "first") {
    if (open || drawerOpened()) return;
    open = true;
    openedView = doc.body.getAttribute("data-view");
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    const anchor = button.getBoundingClientRect();
    openedAt = { left: anchor.left, top: anchor.top };
    // 버튼을 눌러도 초점을 주지 않는 브라우저가 있다. 초점이 버튼에 있어야 목록으로 옮겨 가고 Esc가 듣는다.
    button.focus({ preventScroll: true });
    void show(focus);
  }
  // 닫는 길은 이 함수 하나다. 초점이 목록 안에 남아 있으면 숨기기 전에 버튼으로 옮긴다. 옮기며 화면을 굴리지 않는다.
  function closeMenu(restore = false) {
    if (!open) return;
    open = false;
    drawn++;
    if (restore || menu.contains(doc.activeElement)) button.focus({ preventScroll: true });
    menu.hidden = true;
    button.setAttribute("aria-expanded", "false");
  }
  function step(delta) {
    if (!items.length) return;
    const now = items.indexOf(doc.activeElement);
    const next = delta === "first" ? 0 : delta === "last" ? items.length - 1 : ((now < 0 ? 0 : now + delta) + items.length) % items.length;
    items[next].focus({ preventScroll: true });
  }

  button.addEventListener("click", () => (open ? closeMenu(true) : openMenu()));
  button.addEventListener("keydown", event => {
    // 키를 누르고 있어 되풀이되는 Enter·Space는 방금 연 목록을 닫거나 다시 열지 않게 막는다.
    if ((event.key === "Enter" || event.key === " ") && event.repeat) event.preventDefault();
    else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      const focus = event.key === "ArrowUp" ? "last" : "first";
      event.preventDefault();
      if (open) step(focus); else openMenu(focus);
    } else if (event.key === "Escape" && open) { event.preventDefault(); event.stopPropagation(); closeMenu(true); }
  });
  const keys = { ArrowDown: 1, ArrowUp: -1, Home: "first", End: "last" };
  menu.addEventListener("keydown", event => {
    if (Object.hasOwn(keys, event.key)) { event.preventDefault(); step(keys[event.key]); }
    // 목록만 닫는다. 문서의 Esc 처리기(서랍·다른 메뉴)까지 올라가지 않게 막는다.
    else if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); closeMenu(true); }
    // 목록은 문서 끝에 있으므로 Tab은 초점을 버튼으로 돌려놓은 뒤 거기서 다음(Shift면 앞) 칸으로 가게 한다.
    else if (event.key === "Tab") closeMenu(true);
    else if ((event.key === "Enter" || event.key === " ") && event.repeat) event.preventDefault();
  });
  // 바깥을 누르면 목록만 닫는다. 누른 자리의 기본 동작은 막지 않는다.
  doc.addEventListener("pointerdown", event => {
    if (open && !menu.contains(event.target) && !button.contains(event.target)) closeMenu(false);
  }, true);
  for (const type of ["popstate", "hashchange"]) window.addEventListener(type, () => closeMenu(false));
  // 목록은 화면 좌표에 고정돼 있다. 문서가 굴러 버튼이 옮겨 가면 닫고, 버튼이 제자리면(안쪽 칸이 구르거나 자판이 열리고 닫히면) 자리만 다시 잡는다.
  const follow = () => {
    if (!open) return;
    const box = button.getBoundingClientRect();
    if (Math.abs(box.left - openedAt.left) > 1 || Math.abs(box.top - openedAt.top) > 1) closeMenu(false); else place();
  };
  window.addEventListener("resize", follow);
  window.visualViewport?.addEventListener("resize", follow);
  window.visualViewport?.addEventListener("scroll", follow);
  doc.addEventListener("scroll", event => { if (!menu.contains(event.target)) follow(); }, true);
  // 첫 화면과 채팅 화면이 바뀌거나, 대화 목록 서랍이 열리거나, 로그인 화면으로 나가면 닫는다.
  new MutationObserver(() => {
    if (open && (doc.body.getAttribute("data-view") !== openedView || drawerOpened())) closeMenu(false);
  }).observe(doc.body, { attributes: true, attributeFilter: ["data-view", "data-conversation-drawer"] });
  // 본문 화면이 보이면 미리 받아 두어, 누르는 순간 목록이 바로 나온다.
  const ahead = () => { if (!screen.hidden) load(); };
  new MutationObserver(() => { if (screen.hidden) closeMenu(false); else ahead(); }).observe(screen, { attributes: true, attributeFilter: ["hidden"] });

  function label() {
    buttonName.textContent = t("질문 추천");
    menu.setAttribute("aria-label", t("질문 추천"));
  }
  onLangChange(() => { closeMenu(false); label(); ahead(); });
  // 학생이 들어오거나 나가면, 앞사람의 기록으로 적어 준 질문과 앞사람이 쓰던 글을 남기지 않는다.
  onStudentChange(() => {
    closeMenu(false);
    if (written !== null && input.value === written) { input.value = ""; updateSend(); }
    written = kept = null;
    ahead();
  });
  label();
  ahead();
})();
