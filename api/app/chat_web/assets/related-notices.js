// 관련 공지 묶음(저장소 소유자 요청, 2026-12-19: 공지 찾아 주기 1단계).
// 학교 공지 게시판에서 질문과 제목이 맞는 글을 받아, 답 아래에 제목·게시판·부서·날짜와 학교 사이트 링크로 보여 준다.
// 공지는 답의 근거가 아니다. 서버는 공지의 제목만 가지고 있고(본문은 없다), 답을 쓰는 모델에게 공지를 주지도 않는다.
// 그래서 근거 상자(chat.js의 citationCard)와 따로 그리고, 본문은 학교 사이트에서 읽게 한다.
// - RelatedNotices.find(질문, 정지 신호): POST /api/v1/notices/related. 실패하거나 늦으면 빈 목록이다.
// - RelatedNotices.clean(목록): 학교 공지 주소이고 모양이 맞는 항목만 셋까지 남긴다. 받을 때와 저장한 대화를 읽을 때 쓴다.
// - RelatedNotices.block(목록, document, { say, lang, title, most, marks }): 공지 칸 요소를 만든다. say는 화면 언어로 옮기는 함수다.
//   title은 칸의 제목이고 null이면 제목 없이 그린다(비교과 갈래처럼 바깥에 이미 제목이 있을 때).
//   most는 그릴 공지의 최대 수(없으면 셋), marks는 공지마다 제목 위에 붙일 이름표들을 주는 함수다(고른 비교과 갈래의 이름).
// - RelatedNotices.track(링크, 주소, say): 그 링크로 공지를 열면 「열어 본 공지」로 적고 보라색으로 바꾼다. 공지 지도(campus-map.js)도 이것을 부른다.
// chat.js는 이 묶음이 있을 때만 공지를 찾는다. 이 파일을 받지 못하면 지금까지처럼 답만 보인다.
(function (root) {
  "use strict";

  const SCHOOL = "https://www.kumoh.ac.kr/";
  const MAX_NOTICES = 3, MAX_QUESTION = 500, WAIT_MS = 4000;
  const DAY = /^\d{4}-\d{2}-\d{2}$/;
  // 학번처럼 보이는 긴 숫자. 이런 숫자가 든 질문은 대화 기록에도 남기지 않으므로(chat.js) 여기서도 보내지 않는다.
  const LONG_NUMBER = /\b\d{8,10}\b/;

  // 학교 사이트의 https 주소만 링크로 만든다. 공백·제어 문자, 계정 정보, 다른 호스트로 읽히는 주소는 버린다.
  function schoolUrl(value) {
    if (typeof value !== "string" || !value.startsWith(SCHOOL) || /[\p{Z}\p{C}\\]/u.test(value)) return false;
    try {
      const url = new URL(value);
      return url.protocol === "https:" && url.hostname === "www.kumoh.ac.kr" && !url.username && !url.password && !url.port;
    } catch {
      return false;
    }
  }

  function text(value, size) {
    return typeof value === "string" ? value.trim().slice(0, size) : "";
  }

  function clean(value, most = MAX_NOTICES) {
    if (!Array.isArray(value)) return [];
    return value
      .filter(notice => notice && text(notice.title, 200) && schoolUrl(notice.url) &&
        typeof notice.posted_on === "string" && DAY.test(notice.posted_on))
      .slice(0, most)
      .map(notice => ({
        title: text(notice.title, 200), url: notice.url, board: text(notice.board, 40),
        writer: text(notice.writer, 60), posted_on: notice.posted_on,
      }));
  }

  // 정지 신호와 시간 제한을 함께 건다. 묶는 함수가 없는 브라우저에서는 있는 쪽 하나만 건다.
  function waitSignal(stop) {
    const timeout = typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function"
      ? AbortSignal.timeout(WAIT_MS) : null;
    if (stop && timeout && typeof AbortSignal.any === "function") return AbortSignal.any([stop, timeout]);
    return stop || timeout || undefined;
  }

  // 질문은 주소가 아니라 본문에 싣는다(주소는 접속 기록에 남는다). 어떤 실패든 빈 목록으로 끝난다.
  async function find(question, stop = null) {
    const asked = text(question, MAX_QUESTION);
    if (!asked || LONG_NUMBER.test(asked)) return [];
    try {
      const response = await root.fetch("/api/v1/notices/related", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: asked }), signal: waitSignal(stop),
      });
      if (!response.ok) return [];
      const result = await response.json();
      return result && (result.status === "ok" || result.status === "stale") ? clean(result.notices) : [];
    } catch {
      return [];
    }
  }

  // ----- 열어 본 공지 -----
  // 한 번 연 공지는 제목이 보라색이다(.notice-seen, chat.css. 저장소 소유자 요청, 2027-01-01). 공지 지도, 답 아래의 관련 공지, 비교과 갈래,
  // 즐겨찾기가 같은 표시를 쓰므로 한 곳에서 열면 다른 곳에서도 보라색이다. 낭독기에는 「열어 본 공지」라고 읽어 준다.
  // 무엇을 열었는지는 이 브라우저에만 적는다(서버로 보내지 않는다). 주소만 적고, 오래된 것부터 지워 300개까지 둔다.
  const SEEN_KEY = "kumoh-notice-seen:v1", SEEN_LIMIT = 300;
  let seen = null, tracked = [];
  // again이면 저장된 목록을 다시 읽어 합친다. 탭을 둘 열어 두고 번갈아 써도 다른 탭에서 연 것이 지워지지 않는다.
  // 저장된 목록이 앞이다. 다른 탭에서 방금 연 것이 그 맨 앞에 있어서, 뒤에 두면 300개가 찼을 때 그것부터 잘린다.
  function seenList(again = false) {
    if (seen && !again) return seen;
    try {
      const saved = JSON.parse(root.localStorage.getItem(SEEN_KEY) || "[]");
      seen = [...new Set([...(Array.isArray(saved) ? saved : []).filter(schoolUrl), ...(seen ?? [])])].slice(0, SEEN_LIMIT);
    } catch { seen ??= []; }
    return seen;
  }
  function mark(link, url, say) {
    if (link.classList.contains("notice-seen") || !seenList().includes(url)) return;
    link.classList.add("notice-seen");
    const note = link.ownerDocument.createElement("span");
    note.className = "sr-only";
    note.textContent = ` ${say("열어 본 공지")}`;
    // 지도의 링크는 한국어 제목이면 통째로 한국어라고 적혀 있다. 이 말은 화면의 언어라서 따로 적는다.
    const screen = link.ownerDocument.documentElement?.getAttribute?.("lang");
    if (screen) note.setAttribute("lang", screen);
    link.append(note);
  }
  // 지도는 채팅 화면에서 문서 밖에 나가 있다가 돌아온다. 그동안에도 표시가 바뀌도록, 화면에 붙어 있는지와 상관없이 만든 링크를 모두 기억한다.
  // 다시 그려 버려진 링크는 붙잡아 두지 않는다(WeakRef). 그것이 없는 브라우저에서는 누른 링크만 바로 바뀌고 나머지는 다시 그릴 때 바뀐다.
  function track(link, url, say = source => source) {
    if (!schoolUrl(url)) return link;
    mark(link, url, say);
    if (typeof WeakRef === "function") tracked.push({ held: new WeakRef(link), url, say });
    const open = event => {
      if (event.type === "auxclick" && event.button !== 1) return;
      seen = [url, ...seenList(true).filter(each => each !== url)].slice(0, SEEN_LIMIT);
      try { root.localStorage.setItem(SEEN_KEY, JSON.stringify(seen)); } catch { /* 적어 두지 못해도 이 화면에서는 이어진다. */ }
      mark(link, url, say);
      tracked = tracked.filter(each => each.held.deref());
      for (const each of tracked) if (each.url === url) mark(each.held.deref(), url, each.say);
    };
    // 가운데 단추로 새 탭에 연 것은 click이 아니라 auxclick으로 온다.
    for (const type of ["click", "auxclick"]) link.addEventListener(type, open);
    return link;
  }
  // 다른 탭에서 연 공지도 이 탭에서 바로 보라색이 된다(storage는 다른 탭이 적었을 때만 온다).
  root.addEventListener?.("storage", event => {
    if (event.key !== SEEN_KEY) return;
    seenList(true);
    tracked = tracked.filter(each => each.held.deref());
    for (const each of tracked) mark(each.held.deref(), each.url, each.say);
  });

  function block(notices, doc, { say = source => source, lang = "ko", title = "관련 공지", most = MAX_NOTICES, marks = null } = {}) {
    const make = (tag, className, content) => {
      const node = doc.createElement(tag);
      if (className) node.className = className;
      if (content) node.textContent = content;
      return node;
    };
    // 제목과 부서 이름은 학교가 쓴 글이라 번역하지 않는다. 한국어가 아닌 화면에서는 한국어 표시를 붙여 낭독기가 맞게 읽게 한다.
    const korean = node => {
      if (lang !== "ko") node.setAttribute("lang", "ko");
      return node;
    };
    const section = make("section", "related-notices");
    const list = make("ul");
    for (const notice of clean(notices, most)) {
      const link = make("a", "source-link notice-link");
      link.setAttribute("href", notice.url);
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      const context = say(" ({context}, 새 탭에서 열림)").replace("{context}", say("학교 공지"));
      link.append(korean(make("span", null, notice.title)), make("span", "sr-only", context));
      track(link, notice.url, say);

      const facts = make("p", "notice-facts");
      if (notice.board) facts.append(make("span", null, say(notice.board)));
      if (notice.writer) facts.append(korean(make("span", null, notice.writer)));
      const posted = make("time", null, notice.posted_on);
      posted.setAttribute("datetime", notice.posted_on);
      facts.append(posted);

      const item = make("li"), tags = marks?.(notice) ?? [];
      if (tags.length) {
        const row = make("p", "notice-marks");
        row.append(...tags.map(tag => make("span", null, tag)));
        item.append(row);
      }
      item.append(link, facts);
      list.append(item);
    }
    if (title) section.append(make("h3", null, say(title)));
    section.append(list);
    return section;
  }

  root.RelatedNotices = { clean, find, block, track };
})(typeof globalThis !== "undefined" ? globalThis : this);
