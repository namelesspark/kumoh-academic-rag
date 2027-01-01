// 학생 기록 묶음(저장소 소유자 요청, 2026-12-27: 「학생은 이런 요건이 부족하니 이런 걸 채워야 한다」고 알려 주기).
// 로그인한 가상 학생의 기록을 서버에서 받아, 무엇이 얼마나 부족하고 무엇으로 채우는지와 채우러 갈 버튼을 그린다.
// 숫자는 모두 서버가 센 것이고(GET /api/v1/student-record) 이 파일은 받은 값을 그리기만 한다.
// - StudentRecord.load(학생, 언어): 기록을 받아 모양을 확인한다. 받지 못하면 null이다. 같은 학생·언어는 한 번만 받는다.
// - StudentRecord.clean(값): 채팅 답에 딸려 온 기록에서 버튼을 그리는 데 쓰는 것만 남긴다. 받을 때와 저장한 대화를 읽을 때 쓴다.
// - StudentRecord.kit(도구): 그리는 함수들. 도구는 { doc, say(사전으로 옮기기), link(새 탭 링크), course(과목 줄), lang(화면 언어) }이다.
// chat.js보다 먼저 불린다. 저장한 대화를 읽을 때부터 clean을 쓰기 때문이다. 이 파일을 받지 못하면 화면은 예전처럼 합계 표만 보인다.
(function (root) {
  "use strict";

  const STUDENT = /^demo-d0[2-8]$/, WAIT_MS = 6000;
  // 채팅 답의 주제마다 오른쪽 판에서 열 화면(student-panel.js).
  const VIEWS = new Map([["graduation", "needs"], ["credits", "needs"], ["required_courses", "needs"],
    ["extracurricular", "kinds"], ["grades", "grades"], ["warning", "record"]]);
  const ACTIONS = ["department_notices", "biskit", "counseling_center"];
  const BISKIT = "https://biskit.kumoh.ac.kr/";
  // 비교과 갈래. 이름과 맞는 공지는 서버가 준다(GET /api/v1/activity-kinds). 고른 갈래는 이 브라우저에만 적고 서버로 보내지 않는다.
  // 앞의 일곱은 목적(무엇을 위해), 뒤의 열은 분야(어느 산업)다. 묶음은 서버가 준 group을 따른다.
  const KINDS = ["major", "career", "mind", "learning", "startup", "global", "volunteer",
    "chip", "car", "robot", "vision", "ai", "energy", "material", "bio", "build", "defense"];
  const KIND_KEY = "kumoh-activity-kinds:v1", KIND_AGE = 5 * 60_000;
  const SVG = "http://www.w3.org/2000/svg";
  // 24칸 선 그림. 글이면 선 하나, 배열이면 [이름, 선] 또는 ["원", 가로, 세로, 반지름, 이름]이다. 이름 a는 노란 선, f는 노란 채움이다(chat.css의 .band-icon).
  const ICONS = {
    record: ["M12 3.4 19.4 7.7v8.6L12 20.6l-7.4-4.3V7.7Z", ["a", "M12 7.6l3.9 2.7-.7 4.2L12 16.2l-4.2-1.5.9-4.6Z"]],
    grades: ["M4.5 4v15.5H20", ["a", "m7.6 15.2 3.3-4.3 3.1 2.3 4.7-6.4"]],
    needs: ["M5.2 16.5a8 8 0 1 1 13.6 0", ["a", "m8.6 12.4 2.5 2.5 4.5-5"], "M4 19.5h16"],
    kinds: [["원", 5.5, 6.5, 2], ["원", 5.5, 17.5, 2], ["원", 18, 12, 2.6, "a f"], "M7.5 6.5H11l3 4.2M7.5 17.5H11l3-4.2", "M11 6.5v11"],
    stars: [["a", "m12 3.8 2.5 5.1 5.6.8-4 4 .9 5.6-5-2.7-5 2.7.9-5.6-4-4 5.6-.8Z"]],
    leave: ["M10.5 4.5H6.8A1.8 1.8 0 0 0 5 6.3v11.4a1.8 1.8 0 0 0 1.8 1.8h3.7", ["a", "M10 12h10M16.4 8.4 20 12l-3.6 3.6"]],
    person: [["원", 12, 8.6, 3.7], "M4.8 19.6c.9-3.6 3.6-5.6 7.2-5.6s6.3 2 7.2 5.6", ["a", "M9.6 19.6h4.8"]],
    total_credits: ["m12 3.8 8.2 4.1L12 12 3.8 7.9Z", ["a", "m3.8 12 8.2 4.1 8.2-4.1"], "m3.8 16.1 8.2 4.1 8.2-4.1"],
    major: ["M7 7h10v10H7Z", ["a", "M10.4 10.4h3.2v3.2h-3.2Z"], "M9.6 3.8V7M14.4 3.8V7M9.6 17v3.2M14.4 17v3.2M3.8 9.6H7M3.8 14.4H7M17 9.6h3.2M17 14.4h3.2"],
    major_required: ["M6 3.8h12v16.4H6Z", ["a", "m8.7 8.8 1.3 1.3 2.4-2.6M8.7 14.8l1.3 1.3 2.4-2.6"], "M14.3 9h1.4M14.3 15h1.4"],
    general: ["M12 6.6C10 5.1 7 4.6 3.9 5v13.2c3.1-.4 6.1 0 8.1 1.5 2-1.5 5-1.9 8.1-1.5V5C17 4.6 14 5.1 12 6.6Z", ["a", "M12 6.6v13.1"]],
    career: ["M4 8.4h16v10.8H4Z", "M9 8.4V6.2A1.2 1.2 0 0 1 10.2 5h3.6A1.2 1.2 0 0 1 15 6.2v2.2", ["a", "M4 13h16M12 11.7v2.6"]],
    extracurricular: [["원", 5.5, 6.5, 2], ["원", 5.5, 17.5, 2], ["원", 18, 12, 2.6, "a f"], "M7.5 6.5H11l3 4.2M7.5 17.5H11l3-4.2", "M11 6.5v11"],
    gpa: ["M4.9 17.6a8 8 0 1 1 14.2 0", ["a", "m12 13.6 3.7-4.4"], ["원", 12, 13.6, 1.1, "a f"]],
    open: ["M10 6H6v12h12v-4", "M13.5 5H19v5.5M18.6 5.4 11.5 12.5"],
    // 비교과 갈래의 그림. 이름은 kind_와 갈래의 key다. 컵, 나침반, 하트, 책, 로켓, 지구, 손과 하트 / 칩, 자동차, 로봇, 눈, 코드, 전지, 플라스크, DNA, 건물, 방패.
    kind_major: ["M8 4.4h8v5.4a4 4 0 0 1-8 0Z", "M8 6.2H5v1a3 3 0 0 0 3 3M16 6.2h3v1a3 3 0 0 1-3 3", ["a", "M12 13.8v3.6M8.6 19.6h6.8"]],
    kind_career: [["원", 12, 12, 8], ["a", "m15.4 8.6-2.1 4.7-4.7 2.1 2.1-4.7Z"]],
    kind_mind: ["M12 19.6c-5-3.4-7.6-6.2-7.6-9.6A4 4 0 0 1 12 8.1a4 4 0 0 1 7.6 1.9c0 3.4-2.6 6.2-7.6 9.6Z", ["a", "M7.8 12.4h2.4l1.3-2.6 1.6 4.4 1.1-1.8h2"]],
    kind_learning: ["M12 6.6C10 5.1 7 4.6 3.9 5v13.2c3.1-.4 6.1 0 8.1 1.5 2-1.5 5-1.9 8.1-1.5V5C17 4.6 14 5.1 12 6.6Z", ["a", "M12 6.6v13.1"]],
    kind_startup: ["M12 3.6c3 2.3 4.4 5.2 4.4 8.8L14.8 16H9.2l-1.6-3.6c0-3.6 1.4-6.5 4.4-8.8Z", "M7.8 12.8 5 15.8v3l3.4-2.2M16.2 12.8l2.8 3v3l-3.4-2.2", ["원", 12, 9.8, 1.5, "a"], ["a", "M12 18.2v2.4"]],
    kind_global: [["원", 12, 12, 8], "M12 4c2.4 2.2 3.6 4.9 3.6 8s-1.2 5.8-3.6 8c-2.4-2.2-3.6-4.9-3.6-8S9.6 6.2 12 4Z", ["a", "M4.2 12h15.6"]],
    kind_volunteer: ["M3.8 14.6h2.9l3-1.1h3.2a1.2 1.2 0 0 1 0 2.4h-2.3M13.9 15.4l4.4-1.9a1.2 1.2 0 0 1 1 2.2l-5.9 3.9H7l-3.2-.9", ["a", "M12.4 10.6c-2.2-1.5-3.4-2.7-3.4-4.2a1.8 1.8 0 0 1 3.4-.8 1.8 1.8 0 0 1 3.4.8c0 1.5-1.2 2.7-3.4 4.2Z"]],
    kind_chip: ["M7 7h10v10H7Z", ["a", "M10.4 10.4h3.2v3.2h-3.2Z"], "M9.6 3.8V7M14.4 3.8V7M9.6 17v3.2M14.4 17v3.2M3.8 9.6H7M3.8 14.4H7M17 9.6h3.2M17 14.4h3.2"],
    kind_car: ["M6 16.2H3.8v-3.4l2.1-.7 2-3.6a1.6 1.6 0 0 1 1.4-.8h4.8a1.6 1.6 0 0 1 1.3.6l2.6 3.6 2.2.7v3.6h-2.1M9.8 16.2h4.5", "M6.2 12h11.6", ["원", 7.9, 16.4, 1.8, "a"], ["원", 16.2, 16.4, 1.8, "a"]],
    kind_robot: ["M6 8.6h12v9.6H6Z", "M12 8.6V6M3.6 11.8v3.2M20.4 11.8v3.2M9.8 15.4h4.4", ["원", 12, 4.8, 1.2], ["원", 9.4, 12, .9, "a f"], ["원", 14.6, 12, .9, "a f"]],
    kind_vision: ["M4.4 8.4v-4h4M15.6 4.4h4v4M19.6 15.6v4h-4M8.4 19.6h-4v-4", "M6.8 12c1.5-2.5 3.2-3.7 5.2-3.7s3.7 1.2 5.2 3.7c-1.5 2.5-3.2 3.7-5.2 3.7S8.3 14.5 6.8 12Z", ["원", 12, 12, 1.3, "a f"]],
    kind_ai: ["M8.2 7.8 4 12l4.2 4.2M15.8 7.8 20 12l-4.2 4.2", ["a", "m13.6 5.4-3.2 13.2"]],
    kind_energy: ["M3.8 7.4h14.4v9.4H3.8Z", "M20.6 10.4v3.4", ["a", "m11.8 9-2.6 3.4h3.6L10.4 15.4"]],
    kind_material: ["M9.4 4.2h5.2M10.4 4.2v5.2l-5 8.3a1.5 1.5 0 0 0 1.3 2.3h10.6a1.5 1.5 0 0 0 1.3-2.3l-5-8.3V4.2", ["a", "M7.7 14.4h8.6"]],
    kind_bio: ["M8 3.8c0 5.6 8 10.8 8 16.4M16 3.8C16 9.4 8 14.6 8 20.2", ["a", "M8.9 6.8h6.2M8.9 17.2h6.2M10.8 9.8h2.4M10.8 14.2h2.4"]],
    kind_build: ["M5 19.8V9.4l6.4-4.2v14.6M11.4 10.4h7.6v9.4M3.6 19.8h16.8", ["a", "M7.4 12.2h1.6M7.4 15.6h1.6M14.2 13.6h2M14.2 16.8h2"]],
    kind_defense: ["M12 3.6 19.2 6.2v5.4c0 4.1-2.7 7-7.2 8.8-4.5-1.8-7.2-4.7-7.2-8.8V6.2Z", ["a", "m8.9 11.8 2.3 2.3 4-4.4"]],
  };

  const text = value => (typeof value === "string" && value.trim() ? value.trim() : null);
  const isNumber = value => typeof value === "number" && Number.isFinite(value);
  const list = value => (Array.isArray(value) ? value : []);

  // 학교 사이트(kumoh.ac.kr)의 https 주소만 버튼으로 만든다. 저장해 둔 대화에서 읽은 주소도 여기를 지난다.
  function schoolUrl(value) {
    if (typeof value !== "string" || !value.startsWith("https://") || /[\p{Z}\p{C}\\]/u.test(value)) return false;
    try {
      const url = new URL(value);
      return /(^|\.)kumoh\.ac\.kr$/.test(url.hostname) && !url.username && !url.password && !url.port;
    } catch { return false; }
  }
  function cleanActions(value) {
    const seen = new Set();
    return list(value).filter(item => item && ACTIONS.includes(item.key) && text(item.label) && schoolUrl(item.url) &&
      !seen.has(item.key) && seen.add(item.key)).map(({ key, label, url }) => ({ key, label: text(label).slice(0, 80), url }));
  }
  function clean(value) {
    if (!value || typeof value !== "object" || !VIEWS.has(value.topic)) return null;
    return { topic: value.topic, actions: cleanActions(value.actions) };
  }

  // 그리는 데 꼭 필요한 값이 빠졌으면 null이다. 그때는 이 묶음이 그리는 칸이 통째로 빠지고 예전 화면이 남는다.
  function shape(value, student) {
    if (value?.profile?.id !== student || value.profile.is_fictional !== true || !value.summary || !value.warning) return null;
    const axes = list(value.axes).filter(axis => axis && text(axis.key) && text(axis.label) && text(axis.progress_text) && isNumber(axis.ratio));
    if (axes.length < 3) return null;
    return {
      ...value, axes, actions: cleanActions(value.actions), met: list(value.met).filter(text), basis: list(value.basis),
      shortages: list(value.shortages).filter(item => item && text(item.key) && text(item.label) && text(item.how)),
      unchecked: list(value.unchecked).filter(item => item && text(item.label) && text(item.reason)),
      terms: list(value.terms).filter(term => term && text(term.label) && Array.isArray(term.courses)),
    };
  }
  function wait() {
    return typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(WAIT_MS) : undefined;
  }
  async function getJson(path) {
    try {
      const response = await root.fetch(path, { headers: { Accept: "application/json" }, signal: wait() });
      return response.ok ? await response.json() : null;
    } catch { return null; }
  }
  const records = new Map();
  function load(student, lang = "ko") {
    if (typeof student !== "string" || !STUDENT.test(student)) return Promise.resolve(null);
    const key = `${student}|${lang}`;
    if (!records.has(key)) {
      const path = `/api/v1/student-record?student_id=${encodeURIComponent(student)}${lang === "ko" ? "" : `&lang=${lang}`}`;
      records.set(key, getJson(path).then(value => {
        const record = shape(value, student);
        if (!record) records.delete(key);
        return record;
      }));
    }
    return records.get(key);
  }

  // 갈래와 맞는 공지. 서버가 가진 공지는 30분마다 새로워지므로 받은 것은 5분만 쓴다.
  const kindAnswers = new Map();
  function loadKinds(lang) {
    const kept = kindAnswers.get(lang);
    if (kept && Date.now() - kept.at < KIND_AGE) return kept.answer;
    const answer = getJson(`/api/v1/activity-kinds${lang === "ko" ? "" : `?lang=${lang}`}`).then(value => {
      const kinds = list(value?.kinds).filter(kind => kind && KINDS.includes(kind.key) && text(kind.label));
      if (!kinds.length) kindAnswers.delete(lang);
      return kinds.length ? kinds : null;
    });
    kindAnswers.set(lang, { at: Date.now(), answer });
    return answer;
  }
  function readKinds() {
    try {
      const saved = JSON.parse(root.localStorage.getItem(KIND_KEY) || "[]");
      return KINDS.filter(key => list(saved).includes(key));
    } catch { return []; }
  }
  let chosen = null;
  const chosenKinds = () => (chosen ??= readKinds());
  function toggleKind(key) {
    chosen = KINDS.filter(each => (each === key) !== chosenKinds().includes(each));
    try { root.localStorage.setItem(KIND_KEY, JSON.stringify(chosen)); } catch { /* 적어 두지 못해도 이 화면에서는 고른 대로 보인다. */ }
  }
  // 같은 갈래 판이 비교과 화면과 오른쪽 판에 함께 떠 있을 수 있다. 한쪽에서 고르면 화면에 붙어 있는 판을 모두 다시 그린다.
  let boards = [];

  function kit({ doc, say, link, course = null, lang = () => "ko" }) {
    const make = (tag, className, content) => {
      const node = doc.createElement(tag);
      if (className) node.className = className;
      if (content !== undefined && content !== null) node.textContent = content;
      return node;
    };
    const icon = (name, className = "band-icon") => {
      const drawing = doc.createElementNS(SVG, "svg");
      for (const [key, value] of [["class", className], ["viewBox", "0 0 24 24"], ["width", "22"], ["height", "22"], ["aria-hidden", "true"], ["focusable", "false"]]) drawing.setAttribute(key, value);
      for (const part of ICONS[name] ?? []) {
        const [kind, ...rest] = Array.isArray(part) ? part : ["", part];
        const node = doc.createElementNS(SVG, kind === "원" ? "circle" : "path");
        if (kind === "원") {
          const [cx, cy, r, tone] = rest;
          for (const [key, value] of [["cx", cx], ["cy", cy], ["r", r]]) node.setAttribute(key, String(value));
          if (tone) node.setAttribute("class", tone);
        } else {
          node.setAttribute("d", rest[0]);
          if (kind) node.setAttribute("class", kind);
        }
        drawing.append(node);
      }
      return drawing;
    };
    const heading = (level, label, count) => {
      const node = make(level, null, label);
      if (count) node.append(" ", make("span", "count", count));
      return node;
    };
    // 얼마나 찼는지 보이는 막대와 숫자. 숫자가 같은 말을 하므로 막대는 낭독기에 들리지 않는다.
    const meter = axis => {
      const row = make("div", axis.short ? "record-meter short" : "record-meter");
      const bar = make("span", "record-bar"), fill = make("span");
      bar.setAttribute("aria-hidden", "true");
      fill.style?.setProperty("--record-ratio", `${Math.round(Math.min(Math.max(axis.ratio, 0), 1) * 1000) / 10}%`);
      bar.append(fill);
      row.append(bar, make("span", "record-amount", axis.progress_text));
      return row;
    };
    // 바로 가기 버튼. 학교 사이트가 새 탭에서 열린다.
    const action = item => {
      const node = item && schoolUrl(item.url) ? link(item.url, item.label, say("학교 사이트")) : null;
      if (!node) return null;
      node.className = "record-link";
      node.append(icon("open", "record-link-mark"));
      return node;
    };
    const missing = item => (text(item.missing_text) ? say("{amount} 부족", { amount: item.missing_text }) : say("아직 채우지 못함"));

    // 부족한 요건 하나: 이름과 모자란 양, 막대, 채우는 방법, 세부 항목, 들을 과목, 채우러 갈 버튼.
    const need = (record, item) => {
      const courses = course ? list(item.courses) : [];
      // 과목 목록이 있는 칸은 길어지므로 넓은 화면에서 한 줄을 다 쓴다.
      const box = make("li", courses.length ? "record-need wide" : "record-need");
      box.dataset.key = item.key;
      const head = make("p", "record-need-head");
      head.append(make("strong", null, item.label), make("span", "record-missing", missing(item)));
      box.append(head);
      const axis = record.axes.find(each => each.key === item.key);
      if (axis) box.append(meter(axis));
      box.append(make("p", "record-how", item.how));
      // 채운 세부 항목은 이 칸의 할 일이 아니므로 모자란 것만 적는다. 취업진로는 교육과 상담 두 가지를 모두 채워야 하므로 채운 것도 나란히 보인다.
      const parts = list(item.parts).filter(part => part && text(part.label) && (text(part.missing_text) || item.key === "career"));
      if (parts.length) {
        const rows = make("ul", "record-parts");
        for (const part of parts) {
          const row = make("li");
          row.append(make("span", null, part.label), text(part.missing_text) ? make("span", "record-missing", missing(part)) : make("span", "badge met", say("충족")));
          row.append(isNumber(part.ratio) ? meter({ ...part, short: Boolean(text(part.missing_text)) }) : make("span", "record-amount", part.progress_text));
          rows.append(row);
        }
        box.append(rows);
      }
      if (courses.length) {
        const rows = make("ul", "course-list");
        for (const each of courses) {
          const row = course(each);
          if (each?.next_term === true) row.append(make("span", "badge next", say("다음 학기 신청 가능")));
          rows.append(row);
        }
        box.append(rows);
      }
      const go = action(record.actions.find(each => each.key === item.action));
      if (go) box.append(go);
      return box;
    };
    // 부족한 요건 모음. 이미 채운 요건은 이름만, 이 기록으로 알 수 없는 요건은 까닭과 함께 아래에 적는다.
    const needs = record => {
      const section = make("section", "record-needs");
      const count = record.shortages.length;
      section.append(count ? heading("h3", say("졸업까지 부족한 요건"), say("{count}가지", { count })) : heading("h3", say("부족한 졸업 요건이 없어요")));
      if (count) {
        const rows = make("ul", "record-need-list");
        for (const item of record.shortages) rows.append(need(record, item));
        section.append(rows);
      }
      if (record.met.length) {
        const met = make("p", "record-met");
        met.append(make("span", "badge met", say("충족")), " ", record.met.join(" · "));
        section.append(met);
      }
      if (record.unchecked.length) section.append(unchecked(record));
      return section;
    };
    const unchecked = record => {
      const box = make("div", "record-unchecked");
      box.append(heading("h4", say("이 기록만으로 알 수 없는 요건"), say("{count}가지", { count: record.unchecked.length })));
      const rows = make("ul");
      for (const item of record.unchecked) {
        const row = make("li");
        row.append(make("strong", null, item.label), " ", item.reason);
        rows.append(row);
      }
      box.append(rows);
      return box;
    };
    // 학사경고. 지금 경고 상태면 할 일과 상담센터 버튼까지, 앞서 받은 적만 있으면 한 줄과 까닭만 보인다. 받은 적이 없으면 null이다.
    // brief면 첫 줄만 보인다.
    const warning = (record, brief = false) => {
      const state = record.warning.status;
      if (state !== "current" && state !== "past") return null;
      const box = make("section", state === "current" ? "record-warning current" : "record-warning");
      const head = make("h3", null);
      head.append(make("span", state === "current" ? "badge short" : "badge needs-check", say("학사경고")), " ", make("span", null, record.warning.headline));
      box.append(head);
      if (brief) return box;
      const steps = list(record.warning.steps).filter(text);
      if (steps.length) {
        const rows = make("ul");
        for (const step of steps) rows.append(make("li", null, step));
        box.append(rows);
      }
      const go = state === "current" ? action(record.actions.find(each => each.key === "counseling_center")) : null;
      if (go) box.append(go);
      return box;
    };
    // 비교과 점수 칸. 모자라면 채우는 방법과 BISKIT 버튼을, 다 채웠으면 채웠다는 표시를 보인다.
    const mileage = record => {
      const axis = record.axes.find(each => each.key === "extracurricular");
      if (!axis) return null;
      const item = record.shortages.find(each => each.key === axis.key);
      const section = make("section", "record-mileage");
      const head = make("h3", null, axis.label);
      head.append(" ", item ? make("span", "record-missing", missing(item)) : make("span", "badge met", say("충족")));
      section.append(head, meter(axis));
      if (item) section.append(make("p", "record-how", item.how));
      const go = action(record.actions.find(each => each.key === "biskit")) ?? action({ url: BISKIT, label: say("BISKIT 열기") });
      if (go) section.append(go);
      return section;
    };

    // 관심 있는 비교과 고르기. 갈래는 목적과 분야 두 묶음이고 여럿을 고를 수 있다(하나라도 맞는 공지를 모두 보인다).
    // 결과는 한 목록이다. 공지마다 어느 갈래에 맞는지 작은 이름표를 붙이고, 두 갈래에 맞는 공지도 한 번만 적는다.
    // 맞는 공지가 없는 갈래는 이름을 적어 알리고, 갈 곳(담당 부서나 그 분야를 가르치는 학과, BISKIT)은 아래에 모은다.
    const GROUPS = [["purpose", "목적"], ["field", "분야"]];
    function kindResults(picked) {
      const found = new Map();
      for (const kind of picked) for (const notice of root.RelatedNotices?.clean(kind.notices) ?? []) {
        if (!found.has(notice.url)) found.set(notice.url, { notice, marks: [] });
        found.get(notice.url).marks.push(kind.label);
      }
      const parts = [];
      if (found.size) {
        const newest = [...found.values()].sort((a, b) => b.notice.posted_on.localeCompare(a.notice.posted_on));
        parts.push(root.RelatedNotices.block(newest.map(each => each.notice), doc,
          { say, lang: lang(), title: null, most: newest.length, marks: notice => found.get(notice.url).marks }));
      }
      const empty = picked.filter(kind => !root.RelatedNotices?.clean(kind.notices).length);
      if (empty.length) parts.push(make("p", "kind-none", say("맞는 새 공지 없음: {names}", { names: empty.map(kind => kind.label).join(", ") })));
      if (picked.length) {
        const places = make("div", "kind-places"), seen = new Set();
        for (const place of [...picked.map(kind => kind.office), { url: BISKIT, label: say("BISKIT에서 찾기") }]) {
          if (!place || seen.has(place.url)) continue;
          seen.add(place.url);
          const go = action(place);
          if (go) places.append(go);
        }
        parts.push(places);
      }
      return parts;
    }
    const kinds = ({ title = true } = {}) => {
      const board = make("section", "kind-board");
      if (title) board.append(heading("h3", say("관심 있는 비교과")));
      const groups = make("div", "kind-groups"), results = make("div", "kind-results");
      results.setAttribute("aria-live", "polite");
      board.append(groups, results);
      let known = null;
      const buttons = new Map();
      const draw = () => {
        const picked = chosenKinds();
        for (const [key, button] of buttons) button.setAttribute("aria-pressed", String(picked.includes(key)));
        results.replaceChildren(...kindResults((known ?? []).filter(kind => picked.includes(kind.key))));
      };
      const tile = kind => {
        const button = make("button", "kind-tile"), name = make("span", "kind-name");
        button.type = "button";
        button.dataset.kind = kind.key;
        // 가운뎃점 뒤와 중국어의 与 앞에서 줄을 바꿀 수 있게 한다. 그러지 않으면 「자동차·모빌리티」가 낱말 가운데에서 갈라진다.
        name.append(...(kind.label.match(/与?[^·与]+·?/g) ?? [kind.label]).flatMap((part, at) => (at ? [make("wbr"), part] : [part])));
        button.append(icon(`kind_${kind.key}`), name);
        button.addEventListener("click", () => {
          toggleKind(kind.key);
          boards = boards.filter(each => each.board.isConnected !== false);
          for (const each of boards) each.draw();
        });
        buttons.set(kind.key, button);
        return button;
      };
      const fill = () => {
        results.replaceChildren(make("p", "kind-wait", say("불러오는 중…")));
        void loadKinds(lang()).then(answer => {
          known = answer;
          if (!known) {
            const again = make("button", "retry", say("다시 시도"));
            again.type = "button";
            again.addEventListener("click", fill);
            results.replaceChildren(make("p", "kind-wait", say("비교과 갈래를 불러오지 못했어요.")), again);
            return;
          }
          buttons.clear();
          // 묶음을 모르는 갈래(예전 서버)는 목적에 둔다. 빈 묶음은 그리지 않는다.
          groups.replaceChildren(...GROUPS.map(([key, name]) => [name, known.filter(kind => (kind.group === "field" ? "field" : "purpose") === key)])
            .filter(([, members]) => members.length).map(([name, members]) => {
              const group = make("div", "kind-group"), tiles = make("div", "kind-tiles");
              group.setAttribute("role", "group");
              group.setAttribute("aria-label", say(name));
              tiles.append(...members.map(tile));
              group.append(make("h4", "kind-group-name", say(name)), tiles);
              return group;
            }));
          draw();
        });
      };
      boards.push({ board, draw });
      fill();
      return board;
    };

    // 채팅 답 아래의 버튼 줄: 채우러 갈 학교 사이트와, 오른쪽 판을 여는 버튼(open이 있을 때만).
    const links = (answer, open = null) => {
      const row = make("div", "record-links");
      for (const item of answer.actions) {
        const go = action(item);
        if (go) row.append(go);
      }
      if (open) {
        const button = make("button", "record-link", say("내 학적 정보 보기"));
        button.type = "button";
        button.addEventListener("click", () => open(VIEWS.get(answer.topic)));
        row.append(button);
      }
      return row.children.length ? row : null;
    };

    return { make, icon, heading, meter, action, needs, unchecked, warning, mileage, kinds, links };
  }

  root.StudentRecord = { load, clean, kit };
})(typeof globalThis !== "undefined" ? globalThis : this);
