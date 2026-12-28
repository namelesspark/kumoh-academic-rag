// 오른쪽 학적 정보 판(저장소 소유자 요청, 2026-12-27: 오른쪽 칸에 불투명하게, 육각형 그래프로, 아이콘이 먼저 뜨고 누르면 나타나게).
// 프로필 메뉴(student-ring.js)와 채팅 답의 버튼이 연다. chat.js 다음에 불리며, 글은 chat.js의 사전(t)으로 옮긴다.
// 화면은 다섯이다: 학적 정보(육각형 그래프), 성적(학기별 평점평균과 과목), 졸업 요건, 비교과 성향, 즐겨찾기한 공지.
// 숫자는 서버가 센 것을 그대로 그린다. 넓은 화면에서는 오른쪽에 붙은 판이라 뒤 화면을 계속 쓸 수 있고, 좁은 화면(960px 이하)에서는
// 화면을 다 덮고 뒤 화면을 막는다. 뒤로 버튼과 Esc로 닫고, 초점은 연 버튼으로 돌려준다.
// - StudentPanel.open(화면, 연 버튼), StudentPanel.close(), StudentPanel.views(이름과 아이콘 목록)
(() => {
  "use strict";
  const doc = document, main = doc.querySelector("#main-screen"), Records = globalThis.StudentRecord;
  if (!main || !Records || typeof doc.createElementNS !== "function" || typeof t !== "function") return;
  const { make, icon, heading, meter, needs, unchecked, warning, kinds } = studentKit();
  const VIEWS = [
    { id: "record", name: "학적 정보", icon: "record" }, { id: "grades", name: "성적", icon: "grades" },
    { id: "needs", name: "졸업 요건", icon: "needs" }, { id: "kinds", name: "비교과 성향", icon: "kinds" },
    { id: "stars", name: "즐겨찾기한 공지", short: "즐겨찾기 공지", icon: "stars" },
  ];
  const STAR_KEY = "kumoh-notice-stars:v1", SVG = "http://www.w3.org/2000/svg", STEEP = 4.5;
  const narrow = () => window.matchMedia?.("(max-width: 960px)")?.matches === true;

  const panel = make("aside", "student-panel");
  panel.id = "student-panel";
  panel.hidden = true;
  panel.setAttribute("aria-labelledby", "student-panel-title");
  const back = make("button", "screen-back"), backText = make("span");
  back.type = "button";
  const arrow = doc.querySelector("#chat-back svg")?.cloneNode?.(true);
  if (arrow) back.append(arrow);
  back.append(backText);
  const title = make("h2", "panel-title");
  title.id = "student-panel-title";
  title.tabIndex = -1;
  const head = make("div", "panel-head"), tabs = make("div", "student-tabs"), body = make("div", "student-body");
  head.append(back, title);
  tabs.setAttribute("role", "group");
  const buttons = new Map(VIEWS.map(view => {
    const button = make("button", "student-tab"), name = make("span", "student-tab-name");
    button.type = "button";
    button.append(icon(view.icon), name);
    button.addEventListener("click", () => show(view.id));
    tabs.append(button);
    return [view.id, { button, name }];
  }));
  panel.append(head, tabs, body);
  main.append(panel);

  let view = null, origin = null, frozen = [], drawing = 0;
  const shape = (name, attributes, className) => {
    const node = doc.createElementNS(SVG, name);
    if (className) node.setAttribute("class", className);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
    return node;
  };
  const near = value => Math.round(value * 10) / 10;

  // 육각형 그래프. 여섯 요건마다 꼭짓점이 하나이고, 바깥 점선이 졸업 기준, 안쪽 면이 지금까지 채운 만큼이다.
  // 꼭짓점의 둥근 아이콘은 마우스나 초점이 닿으면 옆으로 커지며 이름과 숫자를 보이고, 누르면 아래에 그 요건의 설명이 나타난다.
  // 같은 숫자를 그래프 아래의 막대 목록이 늘 글로도 보인다.
  const WIDTH = 360, HEIGHT = 324, REACH = 100, OUT = 138;
  function hexagon(record) {
    const box = make("div", "hexa"), sides = record.axes.length;
    const at = (index, reach) => {
      const angle = (index / sides) * 2 * Math.PI - Math.PI / 2;
      return [near(WIDTH / 2 + Math.cos(angle) * reach), near(HEIGHT / 2 + Math.sin(angle) * reach)];
    };
    const ring = reach => record.axes.map((_, index) => at(index, typeof reach === "function" ? reach(index) : reach).join(",")).join(" ");
    const chart = shape("svg", { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, "aria-hidden": "true", focusable: "false" }, "hexa-chart");
    for (const part of [0.25, 0.5, 0.75]) chart.append(shape("polygon", { points: ring(REACH * part) }, "hexa-grid"));
    record.axes.forEach((_, index) => {
      const [x, y] = at(index, REACH);
      chart.append(shape("line", { x1: WIDTH / 2, y1: HEIGHT / 2, x2: x, y2: y }, "hexa-grid"));
    });
    chart.append(shape("polygon", { points: ring(REACH) }, "hexa-goal"));
    const filled = shape("g", {}, "hexa-filled");
    filled.append(shape("polygon", { points: ring(index => REACH * Math.max(record.axes[index].ratio, 0.03)) }, "hexa-area"));
    record.axes.forEach((axis, index) => {
      const [x, y] = at(index, REACH * Math.max(axis.ratio, 0.03));
      filled.append(shape("circle", { cx: x, cy: y, r: 4.5 }, axis.short ? "hexa-dot lacking" : "hexa-dot"));
    });
    chart.append(filled);
    box.append(chart);
    const detail = make("div", "hexa-detail"), rows = make("ul", "hexa-list");
    detail.setAttribute("aria-live", "polite");
    let picked = null;
    const nodes = record.axes.map((axis, index) => {
      const [x, y] = at(index, OUT), node = make("button", axis.short ? "hexa-node lacking" : "hexa-node");
      node.type = "button";
      node.dataset.side = Math.abs(x - WIDTH / 2) < 4 ? "middle" : x < WIDTH / 2 ? "left" : "right";
      node.style.setProperty("--node-x", `${near(x / WIDTH * 100)}%`);
      node.style.setProperty("--node-y", `${near(y / HEIGHT * 100)}%`);
      node.style.setProperty("--node-turn", String(index));
      node.setAttribute("aria-pressed", "false");
      node.setAttribute("aria-label", `${axis.label} ${axis.progress_text}, ${t(axis.short ? "부족" : "충족")}`);
      const words = make("span", "hexa-words");
      words.append(make("strong", null, axis.label), make("span", null, axis.progress_text));
      node.append(icon(axis.key), words);
      const row = make("li", "hexa-row"), name = make("span", "hexa-row-name", axis.label);
      row.append(name, meter(axis), make("span", axis.short ? "badge short" : "badge met", t(axis.short ? "부족" : "충족")));
      rows.append(row);
      const light = on => { node.classList.toggle("lit", on); row.classList.toggle("lit", on); };
      for (const each of [node, row]) {
        each.addEventListener("pointerenter", () => light(true));
        each.addEventListener("pointerleave", () => light(false));
      }
      node.addEventListener("focus", () => row.classList.add("lit"));
      node.addEventListener("blur", () => row.classList.remove("lit"));
      node.addEventListener("click", () => {
        picked = picked === axis.key ? null : axis.key;
        nodes.forEach((other, place) => other.setAttribute("aria-pressed", String(record.axes[place].key === picked)));
        detail.replaceChildren(...(picked ? [axisDetail(record, axis)] : []));
      });
      return node;
    });
    box.append(...nodes);
    const goal = make("p", "hexa-key");
    goal.append(make("span", "hexa-key-goal"), t("졸업 기준"), make("span", "hexa-key-now"), t("지금까지"));
    return [box, goal, detail, rows];
  }
  // 아이콘을 눌러 나타나는 설명. 부족하면 졸업 요건 화면과 같은 칸을, 채웠으면 채운 값을 보인다.
  function axisDetail(record, axis) {
    const only = { ...record, shortages: record.shortages.filter(item => item.key === axis.key), met: [], unchecked: [] };
    if (only.shortages.length) {
      const card = needs(only);
      card.querySelector("h3")?.remove();
      return card;
    }
    const card = make("section", "record-need");
    const line = make("p", "record-need-head");
    line.append(make("strong", null, axis.label), make("span", "badge met", t("충족")));
    card.append(line, meter(axis));
    return card;
  }

  // 성적: 전체 평점평균과 학점, 학기별 평점평균의 선 그래프, 학기마다 들은 과목.
  function gradeChart(record, openTerm) {
    const terms = record.terms.map(term => ({ ...term, score: Number(term.gpa) })).filter(term => Number.isFinite(term.score));
    if (terms.length < 2) return [];
    const width = 360, height = 176, left = 30, right = 14, top = 16, bottom = 28;
    const x = index => near(left + index / (terms.length - 1) * (width - left - right));
    const y = score => near(top + (1 - Math.min(score, STEEP) / STEEP) * (height - top - bottom));
    const box = make("div", "grade-chart");
    const chart = shape("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true", focusable: "false" });
    const words = (content, attributes, className) => { const node = shape("text", attributes, className); node.textContent = content; return node; };
    for (const score of [0, 1.5, 3, 4.5]) {
      chart.append(shape("line", { x1: left, x2: width - right, y1: y(score), y2: y(score) }, "grade-grid"));
      chart.append(words(score.toFixed(1), { x: left - 6, y: y(score) + 3.5, "text-anchor": "end" }, "grade-tick"));
    }
    const floor = Number(record.warning.threshold);
    if (Number.isFinite(floor)) chart.append(shape("line", { x1: left, x2: width - right, y1: y(floor), y2: y(floor) }, "grade-floor"));
    chart.append(shape("polyline", { points: terms.map((term, index) => `${x(index)},${y(term.score)}`).join(" ") }, "grade-line"));
    // 숫자는 마지막 학기와 학사경고를 받은 학기에만 적는다. 나머지는 점을 가리키거나 아래 목록에서 본다.
    terms.forEach((term, index) => {
      chart.append(shape("circle", { cx: x(index), cy: y(term.score), r: 4.5 }, term.warned ? "grade-dot short" : "grade-dot"));
      chart.append(words(shortTerm(term), { x: x(index), y: height - 9, "text-anchor": "middle" }, "grade-tick"));
      // 경고를 받은 학기의 점은 학사경고 기준선 아래에 있으므로 숫자를 점 아래에 적어 선과 겹치지 않게 한다.
      if (term.warned || index === terms.length - 1) chart.append(words(term.gpa, { x: x(index), y: y(term.score) + (term.warned ? 18 : -10), "text-anchor": index === terms.length - 1 ? "end" : "middle" }, term.warned ? "grade-value short" : "grade-value"));
    });
    box.append(chart);
    const tip = make("span", "grade-tip");
    tip.hidden = true;
    terms.forEach((term, index) => {
      const spot = make("button", "grade-spot");
      spot.type = "button";
      spot.style.setProperty("--spot-x", `${near(x(index) / width * 100)}%`);
      spot.style.setProperty("--spot-y", `${near(y(term.score) / height * 100)}%`);
      const line = [term.label, term.gpa, creditText(term.credits_earned), term.warned ? t("학사경고") : null].filter(Boolean).join(" · ");
      spot.setAttribute("aria-label", line);
      const tell = () => {
        tip.textContent = line;
        tip.dataset.side = index > terms.length / 2 ? "right" : "left";
        tip.style.setProperty("--spot-x", spot.style.getPropertyValue("--spot-x"));
        tip.style.setProperty("--spot-y", spot.style.getPropertyValue("--spot-y"));
        tip.hidden = false;
      };
      const hush = () => { tip.hidden = true; };
      for (const type of ["pointerenter", "focus"]) spot.addEventListener(type, tell);
      for (const type of ["pointerleave", "blur"]) spot.addEventListener(type, hush);
      spot.addEventListener("click", () => openTerm(term.id));
      box.append(spot);
    });
    box.append(tip);
    const key = make("p", "hexa-key");
    if (Number.isFinite(floor)) key.append(make("span", "grade-key-floor"), t("학사경고 기준 {score}", { score: record.warning.threshold }));
    return [box, key];
  }
  // 「2026-2」를 축에 적을 짧은 이름 「26-2」로 줄인다.
  function shortTerm(term) {
    const match = /^20(\d\d)-(\d)$/.exec(term.id ?? "");
    return match ? `${match[1]}-${match[2]}` : "";
  }
  function termTable(term) {
    const table = make("table", "grade-table"), top = make("tr"), rows = make("tbody"), start = make("thead");
    for (const name of ["과목", "구분", "학점", "성적"]) {
      const cell = make("th", null, t(name));
      cell.scope = "col";
      top.append(cell);
    }
    start.append(top);
    for (const each of term.courses) {
      const row = make("tr", each.replaced ? "replaced" : null), name = make("th", null, each.name), grade = make("td", null);
      name.scope = "row";
      if (each.code) name.append(" ", make("span", "course-code", each.code));
      if (each.retake) name.append(" ", make("span", "badge plain", t("재수강")));
      grade.append(make("span", each.grade === "F" ? "grade-mark short" : "grade-mark", each.grade));
      if (each.replaced) grade.append(" ", make("small", null, t("재수강으로 취소")));
      row.append(name, make("td", null, each.kind_label), make("td", null, String(each.credits)), grade);
      rows.append(row);
    }
    table.append(start, rows);
    return table;
  }
  function grades(record) {
    const facts = make("dl", "grade-facts");
    for (const [name, value] of [["평점평균", `${record.summary.gpa} / ${record.summary.gpa_scale}`], ["이수 학점", `${record.summary.earned_credits} / ${record.summary.required_credits}`]]) {
      const box = make("div");
      box.append(make("dt", null, t(name)), make("dd", null, value));
      facts.append(box);
    }
    const terms = new Map(), listed = make("div", "grade-terms");
    [...record.terms].reverse().forEach((term, index) => {
      const box = make("details", "grade-term"), line = make("summary");
      box.open = index === 0;
      line.append(make("strong", null, term.label), make("span", null, `${term.gpa} · ${creditText(term.credits_earned)}`));
      if (term.warned) line.append(make("span", "badge short", t("학사경고")));
      box.append(line, termTable(term));
      listed.append(box);
      terms.set(term.id, { box, line });
    });
    const openTerm = id => {
      const found = terms.get(id);
      if (!found) return;
      found.box.open = true;
      found.line.scrollIntoView?.({ block: "nearest" });
      found.line.focus?.({ preventScroll: true });
    };
    return [warning(record), facts, heading("h3", t("학기별 평점평균")), ...gradeChart(record, openTerm), heading("h3", t("학기별 과목")), listed].filter(Boolean);
  }

  // 별을 누른 공지. 공지 지도(campus-map.js)가 이 브라우저에 적어 둔 목록을 읽기만 한다.
  function starred() {
    let saved = [];
    try { saved = JSON.parse(historyStorage()?.getItem(STAR_KEY) || "[]"); } catch { /* 읽지 못하면 없는 것으로 본다. */ }
    const notices = (Array.isArray(saved) ? saved : []).flatMap(item => globalThis.RelatedNotices?.clean([item]) ?? []);
    const toMap = make("button", "record-link", t("공지 지도에서 고르기"));
    toMap.type = "button";
    toMap.addEventListener("click", () => {
      close(false);
      goHome(() => {
        doc.querySelector("#campus-map")?.scrollIntoView?.({ block: "start" });
        const title = doc.querySelector("#campus-map-title");
        if (title) { title.tabIndex = -1; title.focus?.({ preventScroll: true }); }
      });
    });
    const parts = notices.map(item => globalThis.RelatedNotices.block([item], doc, { say: t, lang: uiLang, title: null }));
    return parts.length ? [...parts, toMap] : [make("p", "student-empty", t("즐겨찾기한 공지가 없어요.")), toMap];
  }
  // 채팅 화면이면 첫 화면으로 돌아간 뒤에 이어서 한다. 화면이 바뀌는 때는 body의 data-view로 안다.
  function goHome(then) {
    if (!chatView) { then(); return; }
    const seen = new MutationObserver(() => {
      if (doc.body.dataset.view === "chat") return;
      seen.disconnect();
      requestAnimationFrame(then);
    });
    seen.observe(doc.body, { attributes: true, attributeFilter: ["data-view"] });
    setChatView(false);
  }
  function needsView(record) {
    const all = make("button", "record-link", t("전체 진단 보기"));
    all.type = "button";
    all.addEventListener("click", () => { close(false); goHome(() => featureCards.find(card => card.dataset.feature === "graduation")?.click()); });
    // 여기서는 지금 학사경고 상태라는 말만 한 줄로 보인다. 할 일은 학적 정보와 성적 화면에 있다.
    return [record.warning.status === "current" ? warning(record, true) : null, needs(record), all].filter(Boolean);
  }
  function recordView(record) {
    const who = make("p", "student-who");
    who.append(make("strong", null, record.profile.label), " ", [record.profile.department, record.profile.standing].join(" · "));
    return [who, ...hexagon(record), warning(record), record.unchecked.length ? unchecked(record) : null].filter(Boolean);
  }

  // 지금 화면을 그린다. 기록이 늦게 오면 앞에 고른 화면의 그림은 버린다.
  async function draw() {
    const turn = ++drawing, now = view, student = selectedStudent;
    const chosen = VIEWS.find(each => each.id === now);
    backText.textContent = t("뒤로");
    tabs.setAttribute("aria-label", t("내 정보"));
    title.textContent = t(chosen.name);
    for (const each of VIEWS) {
      const { button, name } = buttons.get(each.id);
      name.textContent = t(each.short ?? each.name);
      button.setAttribute("aria-label", t(each.name));
      button.setAttribute("aria-pressed", String(each.id === now));
    }
    if (now === "stars") { body.replaceChildren(...starred()); return; }
    if (now === "kinds") { body.replaceChildren(kinds({ title: false })); return; }
    body.replaceChildren(make("p", "student-empty", t("불러오는 중…")));
    const record = await Records.load(student?.id, uiLang);
    if (turn !== drawing || view !== now || selectedStudent !== student) return;
    if (!record) {
      const again = make("button", "retry", t("다시 시도"));
      again.type = "button";
      again.addEventListener("click", () => { title.focus(); void draw(); });
      body.replaceChildren(make("p", "student-empty", t("학적 정보를 불러오지 못했어요.")), again);
      return;
    }
    const notice = make("p", "student-note", t("가상 이수 내역을 규칙으로 계산한 결과예요. 실제 학적 정보가 아니에요."));
    body.replaceChildren(...(now === "grades" ? grades(record) : now === "needs" ? needsView(record) : recordView(record)), notice);
  }
  function show(next) {
    if (view === next) return;
    view = next;
    body.scrollTop = 0;
    void draw();
  }
  // 좁은 화면에서는 판이 화면을 다 덮으므로 뒤 화면을 막는다. 넓은 화면에서는 판에 가린 테크모만 초점을 받지 않게 한다.
  function freeze() {
    thaw();
    const modal = narrow();
    if (modal) { panel.setAttribute("role", "dialog"); panel.setAttribute("aria-modal", "true"); }
    else { panel.removeAttribute("role"); panel.removeAttribute("aria-modal"); }
    const cover = panel.getBoundingClientRect(), pet = doc.querySelector("#pet-dock"), spot = pet?.getBoundingClientRect();
    const hiddenPet = spot && spot.left >= window.innerWidth - panel.offsetWidth - 8 && spot.top >= cover.top - 8;
    for (const node of modal ? main.children : hiddenPet ? [pet] : []) {
      if (node === panel || node.inert) continue;
      node.inert = true;
      frozen.push(node);
    }
  }
  function thaw() {
    for (const node of frozen) node.inert = false;
    frozen = [];
  }
  let hiding = null;
  function open(next, from = doc.activeElement) {
    if (!selectedStudent) return;
    if (view === null) origin = from;
    if (hiding !== null) { clearTimeout(hiding); hiding = null; }
    panel.hidden = false;
    show(VIEWS.some(each => each.id === next) ? next : "record");
    // 숨김을 푼 모양을 한 번 계산하게 한 뒤에 여는 표시를 붙여야 판이 오른쪽에서 미끄러져 들어온다.
    void panel.offsetWidth;
    doc.body.setAttribute("data-student-panel", "open");
    freeze();
    title.focus({ preventScroll: true });
  }
  function close(restore = true) {
    if (view === null) return;
    view = null;
    drawing++;
    thaw();
    doc.body.removeAttribute("data-student-panel");
    const rest = () => { hiding = null; if (view === null) { panel.hidden = true; body.replaceChildren(); } };
    if (reducedMotion()) rest(); else hiding = setTimeout(rest, 340);
    const target = origin;
    origin = null;
    if (restore) (target?.isConnected ? target : doc.querySelector("#profile-button"))?.focus?.({ preventScroll: true });
  }
  back.addEventListener("click", () => close());
  panel.addEventListener("keydown", event => {
    if (event.key !== "Escape" || event.defaultPrevented) return;
    event.preventDefault();
    event.stopPropagation();
    close();
  });
  // 사용법 안내는 뒤 화면을 가리키므로 판을 먼저 닫는다.
  doc.querySelector("#guide-button")?.addEventListener("click", () => close(false), true);
  window.addEventListener("resize", () => { if (view !== null) freeze(); });
  onLangChange(() => { if (view !== null) void draw(); });
  onStudentChange(() => { if (!selectedStudent) close(false); else if (view !== null) void draw(); });

  globalThis.StudentPanel = { open, close, views: VIEWS, isOpen: () => view !== null };
})();
