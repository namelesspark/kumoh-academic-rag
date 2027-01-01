// 캠퍼스 지도. 첫 화면의 기능 카드 아래에 금오공대 양호동 캠퍼스를 3D로 그리고, 캠퍼스 안내에 있는 장소를
// 그 장소가 있는 건물 위 말풍선으로 보여 준다. chat.js 다음에 불리며, 외부 라이브러리 없이 WebGL 1로 그린다.
//
// 무엇이 실제 자료인가. 건물·길·녹지 윤곽은 OpenStreetMap, 땅 높이와 등고선은 SRTM 30 m다. 건물 높이와 지붕 모양,
// 벽의 창은 공개 자료에 없어 가정한 값이다(청운대만 기와지붕으로 그린다. 창은 가정한 높이를 한 층 3.6 m로 나눠 그린다). 말풍선의 장소와 출처는 서버(/api/v1/campus-map)가
// 캠퍼스 안내 목록에서 건물 이름이 글자까지 맞는 것만 골라 준 것이다. 이 파일은 장소를 만들거나 짐작하지 않는다.
//
// 화면 언어(#116). 장소·공지는 ?lang=으로 화면 언어로 받고, 언어를 바꾸면 그 언어로 다시 받는다. 건물 이름은 지도 자료
// (campus-map-data.json)의 names 한 곳에서 읽는다(한국어 이름 → [영어, 중국어]). 서버도 같은 파일로 이름을 바꿔 주므로,
// 받은 이름은 어느 언어든 한국어 이름으로 되돌려 건물을 찾고, 보일 때는 지금 화면 언어의 이름을 쓴다.
//
// 학교 공지(/api/v1/campus-map/notices)도 같은 말풍선에 올린다. 공지가 건물에 붙는다는 것은 그 공지를 올린 부서가
// 그 건물에 있다는 뜻이다(부서 위치는 서버가 공식 페이지에서 확인한 것이고 근거를 함께 준다). 행사가 그 건물에서
// 열린다는 뜻이 아니므로 화면 문구도 그렇게 읽히지 않게 쓴다. 부서 위치를 확인하지 못한 공지는 건물에 올리지 않고
// 지도 아래에 따로 적는다. 공지는 지도·장소와 따로 받아서, 늦거나 받지 못해도 지도와 장소는 그대로 보인다.
// 공지 제목·글쓴이·분류는 학교가 쓴 한국어 그대로 둔다(게시판·부서 이름은 서버가 화면 언어로 준다).
//
// 지도 자료(약 52KB)와 그리기 준비는 지도가 화면 가까이 올 때까지 미룬다. 그림은 바뀔 때만 한 장씩 그리고,
// 지도가 화면 밖에 있거나 탭이 가려지면 멈춘다. WebGL을 쓸 수 없으면 같은 지도를 CPU로 계산해 그리고(campus-map-soft.js),
// 그것도 할 수 없을 때만 같은 장소를 글 목록으로 보여 준다.
// 방향키·더하기·빼기·0 키는 지도에 초점이 있을 때만 받는다. 휠은 마우스가 지도 상자(말풍선과 확대 버튼도 포함) 위에 있을 때 지도를 키우고 줄인다.
// 페이지를 내리다가 지도가 마우스 밑으로 들어온 때의 휠과 세로로 미는 손가락은 페이지 스크롤로 남긴다(아래 aim).
// 처음 한 번 도는 움직임은 동작 줄이기 설정에서 하지 않는다.
// 말풍선이 있는 건물은 지도에서 건물을 직접 눌러도 같은 안내가 열린다. 마우스를 올리면 그 건물이 옅게 강조된다.
// 그래픽 가속 없이 CPU로 그리는 브라우저(원격·가상 PC, 가속을 끈 브라우저)에서는 화소를 줄이고 처음 도는 움직임을 하지 않는다.
(() => {
  "use strict";
  const doc = document;
  const find = id => doc.querySelector(`#${id}`);
  const root = find("campus-map");
  if (!root) return;
  const stage = find("campus-map-stage"), canvas = find("campus-map-canvas"), labelsBox = find("campus-map-labels");
  const controls = find("campus-map-controls"), zoomIn = find("campus-map-zoom-in"), zoomOut = find("campus-map-zoom-out"), resetView = find("campus-map-reset");
  const notice = find("campus-map-notice"), statusLine = find("campus-map-status"), retryButton = find("campus-map-retry");
  const sheet = find("campus-map-sheet"), sheetTitle = find("campus-map-sheet-title"), sheetBody = find("campus-map-sheet-body"), sheetClose = find("campus-map-sheet-close");
  const listBox = find("campus-map-list"), title = find("campus-map-title"), newsBox = find("campus-map-news");
  if ([stage, canvas, labelsBox, controls, zoomIn, zoomOut, resetView, notice, statusLine, retryButton, sheet, sheetTitle, sheetBody, sheetClose, listBox, title, newsBox].some(node => !node)) return;

  const mapSrc = root.getAttribute("data-map-src") || "/chat-assets/campus-map-data.json";
  const placesSrc = "/api/v1/campus-map", noticesSrc = "/api/v1/campus-map/notices";
  // 공지와 게시판 링크는 학교 누리집 주소만 받는다. 공지를 받지 못했을 때 대신 보일 공식 게시판 주소는
  // index.html(#campus-map-news의 data-board-src)에 있고, 이 파일에는 주소를 적지 않는다.
  const SCHOOL_HOST = "www.kumoh.ac.kr";

  // ----- 문구 -----
  // 화면 문구는 chat.js의 사전(t)을 쓴다. 장소 이름과 설명은 서버가 화면 언어로 준 글 그대로 둔다.
  const fill = (text, values) => (values ? text.replace(/\{(\w+)\}/g, (match, name) => (Object.hasOwn(values, name) ? String(values[name]) : match)) : text);
  const say = (source, values) => (typeof t === "function" ? t(source, values) : fill(source, values));
  // 화면 언어는 chat.js가 <html lang>에 적는다(ko · en · zh-Hans · hi).
  const screenLang = () => {
    const tag = String(doc.documentElement?.getAttribute?.("lang") || "ko").toLowerCase();
    return tag.startsWith("en") ? "en" : tag.startsWith("zh") ? "zh" : tag === "hi" ? "hi" : "ko";
  };
  const koreanScreen = () => screenLang() === "ko";
  const withLang = (url, lang) => (lang === "ko" ? url : `${url}?lang=${lang}`);
  const hangul = /[\uac00-\ud7a3]/;
  const filled = value => typeof value === "string" && value.trim() !== "";
  const make = (tag, className, text) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  // 서버가 준 글. 다른 언어 화면에서 한글이 든 글(학교가 쓴 공지 글 따위)은 낭독기가 한국어로 읽도록 lang을 붙인다.
  const koreanText = text => !koreanScreen() && hangul.test(String(text ?? ""));
  const dataNode = (tag, className, text) => {
    const node = make(tag, className, text);
    if (koreanText(text)) node.setAttribute("lang", "ko");
    return node;
  };

  // ----- 건물 이름 -----
  // 건물 이름표는 지도 자료의 names 하나다({ 한국어 이름: { en, zh, hi } }). 말풍선·이름표·건물 안내 제목·글 목록·낭독 이름이
  // 모두 여기서 이름을 얻는다. buildingKey는 받은 이름(네 언어 가운데 하나)을 한국어 이름으로 되돌리고, buildingName은
  // 그 이름을 지금 화면 언어로 적는다. 표에 없는 이름과 모양이 어긋난 줄은 받은 글자 그대로 쓴다.
  const nameTable = new Map(), nameKeys = new Map();
  function learnNames(data) {
    const names = data?.names;
    if (!names || typeof names !== "object") return;
    for (const [ko, entry] of Object.entries(names)) {
      if (![ko, entry?.en, entry?.zh, entry?.hi].every(filled)) continue;
      nameTable.set(ko, { ko, en: entry.en, zh: entry.zh, hi: entry.hi });
      for (const name of [ko, entry.en, entry.zh, entry.hi]) if (!nameKeys.has(name)) nameKeys.set(name, ko);
    }
  }
  const buildingKey = name => nameKeys.get(name) ?? name;
  const buildingName = key => nameTable.get(key)?.[screenLang()] ?? key;

  // ----- 장소 카드와 출처 -----
  // 주소 검사는 chat.js의 출처 링크와 같은 규칙이다. https이고, 공백·제어 문자·사용자 정보가 없어야 링크가 된다.
  function safeUrl(value) {
    if (typeof value !== "string" || /[\p{Z}\p{C}]/u.test(value) || !value.toLowerCase().startsWith("https://")) return false;
    const authority = value.slice(8).split(/[/?#]/, 1)[0];
    if (!authority || /[@\\]/.test(authority)) return false;
    try {
      const url = new URL(value);
      return url.protocol === "https:" && /[^.]/.test(url.hostname) && !url.username && !url.password;
    } catch {
      return false;
    }
  }
  const schoolUrl = value => safeUrl(value) && value.startsWith(`https://${SCHOOL_HOST}/`);
  function isDate(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const date = new Date(`${value}T00:00:00Z`);
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
  }
  function dateLabel(value) {
    const date = new Date(`${value}T00:00:00Z`);
    const month = say("1월 2월 3월 4월 5월 6월 7월 8월 9월 10월 11월 12월").split(" ")[date.getUTCMonth()];
    return say("{year}년 {month}", { year: date.getUTCFullYear(), month: say("{month} {day}일", { month, day: date.getUTCDate() }) });
  }
  // 받은 시각(시간대가 붙은 ISO 8601)을 읽는다. 공지 날짜가 한국 날짜이므로 보는 곳이 어디든 한국 시간(UTC+9)으로 적는다.
  function readTime(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}.*(?:Z|[+-]\d{2}:?\d{2})$/.test(value)) return null;
    const time = new Date(value.replace(/(\.\d{3})\d+/, "$1")).getTime();
    if (!Number.isFinite(time)) return null;
    const korea = new Date(time + 9 * 3600000).toISOString();
    return { iso: value, date: korea.slice(0, 10), clock: korea.slice(11, 16) };
  }
  // 새 탭으로 여는 링크. 낭독기에는 무엇의 링크인지와 새 탭에서 열린다는 것을 함께 읽어 준다.
  function outLink(link, url, context) {
    link.setAttribute("href", url);
    link.setAttribute("target", "_blank");
    link.setAttribute("rel", "noopener noreferrer");
    // 한국어 제목의 링크는 통째로 한국어라고 적혀 있다. 덧붙인 말은 화면의 언어라서 따로 적는다.
    const note = make("span", "sr-only", say(" ({context}, 새 탭에서 열림)", { context })), screen = doc.documentElement?.getAttribute?.("lang");
    if (screen && link.getAttribute("lang")) note.setAttribute("lang", screen);
    link.append(note);
    return link;
  }
  // 캠퍼스 안내 패널과 같은 모양이다. 출처 제목이 링크이고 그 뒤에 확인일이 붙는다. 확인일이 없는 출처는 링크로 만들지 않는다.
  function sourcesBox(sources) {
    const box = make("div", "sources");
    for (const source of Array.isArray(sources) ? sources : []) {
      if (!source || !filled(source.title)) continue;
      const line = make("p", "hint");
      const checked = isDate(source.checked_on);
      if (checked && safeUrl(source.url)) line.append(outLink(dataNode("a", "source-link", source.title), source.url, say("출처")));
      else line.append(dataNode("span", null, source.title));
      if (checked) {
        const time = make("time", null, dateLabel(source.checked_on));
        time.setAttribute("datetime", source.checked_on);
        line.append(make("span", null, say(" · 확인일 ")), time);
      }
      box.append(line);
    }
    return box;
  }
  const placeFields = [["location", "위치"], ["map_number", "지도 번호"], ["hours", "운영 시간"], ["audience", "이용 대상"], ["cost", "비용"], ["directions", "찾아가는 길"], ["valid_period", "적용 기간"]];
  function placeCard(place, headingTag) {
    const card = make("article", "campus-map-place");
    card.append(dataNode(headingTag, "campus-map-place-name", place.name), dataNode("p", "campus-map-place-purpose", place.purpose));
    for (const [key, label] of placeFields) {
      if (!filled(place[key])) continue;
      const line = make("p", "campus-map-place-field");
      line.append(make("span", "campus-map-place-label", say(label)), make("span", null, " · "), dataNode("span", null, place[key]));
      card.append(line);
    }
    card.append(sourcesBox(place.sources));
    return card;
  }

  // 학생회관과 생활관 식당의 식단(campus-map-menus.js). 그 파일을 받지 못했으면 식단만 빠지고 지도는 그대로다.
  const menuBoard = typeof createMenuBoard === "function"
    ? createMenuBoard({ doc, make, dataNode, say, outLink, safeUrl, filled, isDate, readTime, dateLabel, screenLang, withLang, loadJson }) : null;
  const hasMenu = building => menuBoard?.has(building) === true;

  // ----- 공지 -----
  // 공지 한 건: 제목이 학교 공지 글로 가는 링크이고, 그 아래에 게시판 · 분류 · 글쓴이 · 올린 날이 온다.
  // 게시판 맨 위에 고정된 공지는 표시를 붙인다. brief는 건물을 확인하지 못한 공지의 짧은 줄이다(게시판 · 글쓴이 · 올린 날).
  function noticeItem(item, brief = false) {
    const row = make("li", "campus-map-post"), meta = make("p", "campus-map-post-meta");
    if (item.sticky && !brief) meta.append(make("span", "campus-map-post-sticky", say("상단 고정")));
    const posted = make("time", null, dateLabel(item.posted_on));
    posted.setAttribute("datetime", item.posted_on);
    const parts = [item.board, brief ? null : item.category, item.writer].filter(filled).map(text => dataNode("span", null, text));
    [...parts, posted].forEach((part, index) => meta.append(...(index ? [make("span", null, " · "), part] : [part])));
    const rank = freshNotices.get(item.id);
    if (rank) row.setAttribute("data-fresh", String(rank));
    const link = outLink(dataNode("a", "campus-map-post-link", item.title), item.url, say("학교 공지"));
    window.RelatedNotices?.track?.(link, item.url, say); // 열어 본 공지는 보라색이다(related-notices.js).
    row.append(link, starButton(item), meta);
    return row;
  }

  // ----- 즐겨찾기 -----
  // 별을 누른 공지는 이 브라우저에만 적어 둔다(서버로 보내지 않는다). 게시판 첫 쪽에서 내려간 뒤에도 열 수 있게 제목과 주소를 함께 적는다.
  // 적어 둔 것도 받은 공지와 같은 규칙으로 읽는다. 학교 누리집 주소가 아니거나 모양이 다른 줄은 버린다.
  const STAR_KEY = "kumoh-notice-stars:v1", STAR_LIMIT = 100;
  const starNodes = [];
  function readStars() {
    try {
      const saved = JSON.parse(window.localStorage?.getItem(STAR_KEY) ?? "[]");
      return (Array.isArray(saved) ? saved : []).filter(item => item && ["id", "title", "board"].every(key => filled(item[key])) && typeof item.writer === "string" && schoolUrl(item.url) && isDate(item.posted_on))
        .slice(0, STAR_LIMIT).map(({ id, title, url, board, writer, posted_on }) => ({ id, title, url, board, category: null, writer, posted_on, sticky: false }));
    } catch { return []; }
  }
  let stars = readStars();
  const starred = id => stars.some(item => item.id === id);
  function starButton(item) {
    const button = make("button", "campus-map-star");
    button.type = "button";
    button.setAttribute("aria-label", `${say("즐겨찾기")}: ${item.title}`);
    button.setAttribute("aria-pressed", String(starred(item.id)));
    button.append(make("span", "campus-map-star-shape"), make("span", "campus-map-star-name", say("즐겨찾기")));
    button.addEventListener("click", () => toggleStar(item, button));
    starNodes.push({ id: item.id, button });
    return button;
  }
  function toggleStar(item, pressed) {
    const inStars = starredBox?.stars.some(({ button }) => button === pressed);
    stars = starred(item.id) ? stars.filter(each => each.id !== item.id) : [{ ...item, office: undefined }, ...stars].slice(0, STAR_LIMIT);
    try { window.localStorage?.setItem(STAR_KEY, JSON.stringify(stars.map(({ id, title, url, board, writer, posted_on }) => ({ id, title, url, board, writer, posted_on })))); } catch { /* 적어 두지 못해도 이 화면에서는 이어진다. */ }
    drawNews(); markStars();
    // 지도 아래의 묶음은 다시 그린다. 누른 별이 「건물을 확인하지 못한 공지」에 있었으면 새로 그린 같은 별로, 「즐겨찾기한 공지」에 있다가
    // 빠졌으면 묶음의 제목으로 초점을 옮긴다. 접힌 묶음 안의 별은 초점을 받지 못하므로 다른 묶음의 별로는 옮기지 않는다.
    if (pressed.isConnected === false) ((inStars ? null : unpinnedBox?.stars.find(({ id }) => id === item.id)?.button) ?? starredBox?.head ?? unpinnedBox?.head)?.focus();
  }
  // 화면에 남아 있는 별과 말풍선의 별 표시를 지금 즐겨찾기에 맞춘다.
  function markStars() {
    for (let i = starNodes.length - 1; i >= 0; i--) {
      const { id, button } = starNodes[i];
      if (button.isConnected === false) starNodes.splice(i, 1); else button.setAttribute("aria-pressed", String(starred(id)));
    }
    for (const label of labels) if (label.kind === "bubble") label.el.classList.toggle("starred", label.pin.notices.some(item => starred(item.id)));
  }
  // 공지를 올린 부서마다 한 칸이다. 칸의 제목이 부서 이름이고, 그 부서의 공지, 부서 위치, 위치를 확인한 출처가 차례로 온다.
  // 칸의 순서는 그 부서의 가장 새 공지 순서이고, 칸 안의 공지 순서는 서버가 준 그대로(새 공지가 먼저)다.
  function officeCards(building, notices, headingTag) {
    const groups = new Map();
    for (const item of notices) {
      const key = JSON.stringify([item.office.label, item.office.room]);
      (groups.get(key) ?? groups.set(key, { office: item.office, items: [] }).get(key)).items.push(item);
    }
    return [...groups.values()].map(({ office, items }) => {
      const card = make("article", "campus-map-office"), list = make("ul", "campus-map-posts"), where = make("p", "campus-map-place-field");
      list.append(...items.map(item => noticeItem(item)));
      where.append(make("span", "campus-map-place-label", say("부서 위치")), make("span", null, " · "), dataNode("span", null, filled(office.room) ? office.room : building));
      card.append(dataNode(headingTag, "campus-map-office-name", office.label), list, where, sourcesBox(office.sources));
      return card;
    });
  }
  // 건물 하나에 붙은 것. 「공지」, 「식단」(식당이 있는 건물), 「장소 안내」 묶음이 차례로 온다. 장소만 있는 건물은 장소 칸만 놓는다.
  function spotParts(spot, headingTag, cardTag) {
    const parts = [], titled = (name, ...rest) => { const part = make("section", "campus-map-part"); part.append(make(headingTag, "campus-map-part-name", say(name)), ...rest); parts.push(part); };
    if (spot.notices.length) titled("공지", ...newsParts(spot, cardTag));
    if (hasMenu(spot.building)) titled("식단", menuBoard.part(spot.building));
    if (!parts.length) return spot.places.map(place => placeCard(place, headingTag));
    if (spot.places.length) parts.push(make(headingTag, "campus-map-part-name", say("장소 안내")), ...spot.places.map(place => placeCard(place, cardTag)));
    return parts;
  }
  function newsParts(spot, cardTag) {
    const cards = make("div", "campus-map-offices");
    cards.append(...officeCards(buildingName(spot.building), spot.notices, cardTag));
    return [make("p", "hint", say("이 건물에 있는 부서가 올린 공지예요. 행사나 접수 장소는 공지 글에서 확인해 주세요.")), cards];
  }
  // 말풍선을 누르면 열리는 건물 안내. 식당이 있는 건물은 내용이 길어, 공지·식단·장소 안내 가운데 하나만 보이고 위의 단추로 고른다.
  // 처음에는 공지가 있으면 공지, 없으면 식단이다. 말풍선의 「식단」을 눌러 열면 식단이 먼저 보인다.
  function sheetParts(spot) {
    if (!hasMenu(spot.building)) return spotParts(spot, "h5", "h6");
    const views = [
      ["news", spot.notices.length, "공지", () => newsParts(spot, "h5")],
      ["menu", 1, "식단", () => [menuBoard.part(spot.building)]],
      ["places", spot.places.length, "장소 안내", () => spot.places.map(place => placeCard(place, "h5"))],
    ].filter(([, count]) => count > 0), open = views.find(([key]) => key === sheetView) ?? views[0];
    sheetView = open[0];
    if (views.length < 2) return open[3](); // 고를 것이 하나뿐이면 단추 줄을 두지 않는다.
    const row = make("div", "campus-map-views");
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", buildingName(spot.building));
    for (const [key, count, name] of views) {
      const button = make("button", null, say(name));
      button.type = "button";
      if (key === "news") button.append(make("span", "campus-map-views-n", String(count)));
      button.setAttribute("aria-pressed", String(key === sheetView));
      button.addEventListener("click", () => { sheetView = key; drawSheet(); sheetBody.children[0].children[views.findIndex(view => view[0] === key)]?.focus({ preventScroll: true }); });
      row.append(button);
    }
    return [row, ...open[3]()];
  }

  // 서버 응답에서 말풍선에 쓸 것만 확인해 꺼낸다. 모양이 다르면 그리지 않고 실패로 다룬다.
  function readPins(result) {
    if (!result || !Array.isArray(result.pins)) throw new Error("format");
    return result.pins.map(pin => {
      if (!pin || !filled(pin.building) || !Array.isArray(pin.places) || !pin.places.length) throw new Error("format");
      for (const place of pin.places) {
        if (!place || !["id", "name", "purpose", "location"].every(key => filled(place[key])) || !Array.isArray(place.sources)) throw new Error("format");
      }
      return { building: pin.building, places: pin.places };
    });
  }
  // 학교 공지 응답에서 화면에 쓸 것만 확인해 꺼낸다. 모양이 다르거나 공지·게시판 주소 하나라도 학교 누리집 주소가 아니면
  // 그 응답에서는 아무것도 그리지 않고 받지 못한 것으로 다룬다. 건물에 붙은 공지에는 올린 부서와 그 위치의 출처 목록이 있어야 한다.
  function readNotices(result) {
    if (!["ok", "stale", "unavailable"].includes(result?.status) || ![result.boards, result.pins, result.unpinned].every(Array.isArray) || !result.boards.length) throw new Error("format");
    const boards = result.boards.map(board => {
      if (!board || !filled(board.key) || !filled(board.title) || !schoolUrl(board.url)) throw new Error("format");
      return { key: board.key, title: board.title, url: board.url };
    });
    if (result.status === "unavailable") return { status: "unavailable", at: null, boards, pins: [], unpinned: [] };
    const at = readTime(result.fetched_at), boardTitle = new Map(boards.map(board => [board.key, board.title]));
    if (!at) throw new Error("format");
    const read = item => {
      if (!item || !filled(item.id) || !filled(item.title) || !schoolUrl(item.url) || !boardTitle.has(item.board) || !isDate(item.posted_on) ||
          typeof item.writer !== "string" || !(item.category == null || typeof item.category === "string") || typeof item.sticky !== "boolean") throw new Error("format");
      return { id: item.id, title: item.title, url: item.url, board: boardTitle.get(item.board), category: item.category ?? null, writer: item.writer, posted_on: item.posted_on, sticky: item.sticky };
    };
    const byBuilding = new Map();
    for (const pin of result.pins) {
      if (!pin || !filled(pin.building) || !Array.isArray(pin.notices) || !pin.notices.length) throw new Error("format");
      const list = byBuilding.get(pin.building) ?? byBuilding.set(pin.building, []).get(pin.building);
      for (const item of pin.notices) {
        const office = item?.office;
        if (!office || !filled(office.label) || !(office.room == null || typeof office.room === "string") || !Array.isArray(office.sources)) throw new Error("format");
        list.push({ ...read(item), office: { label: office.label, room: office.room ?? null, sources: office.sources } });
      }
    }
    return { status: result.status, at, boards, pins: [...byBuilding].map(([building, notices]) => ({ building, notices })), unpinned: result.unpinned.map(read) };
  }
  function readMap(result) {
    const e = result?.elev;
    const rings = list => Array.isArray(list) && list.every(item => Array.isArray(item?.ring) && item.ring.length >= 3);
    if (!e || !Array.isArray(e.z) || !(e.nx > 1) || !(e.ny > 1) || e.z.length !== e.nx * e.ny || !Array.isArray(result.boundary) || result.boundary.length < 3 ||
        !rings(result.buildings) || !rings(result.greens) || !rings(result.water) || !Array.isArray(result.roads)) throw new Error("format");
    return result;
  }

  // ----- 행렬과 셰이더 -----
  function perspective(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  }
  function lookAt(eye, c, up) {
    let zx = eye[0] - c[0], zy = eye[1] - c[1], zz = eye[2] - c[2];
    let l = Math.hypot(zx, zy, zz); zx /= l; zy /= l; zz /= l;
    let xx = up[1] * zz - up[2] * zy, xy = up[2] * zx - up[0] * zz, xz = up[0] * zy - up[1] * zx;
    l = Math.hypot(xx, xy, xz); xx /= l; xy /= l; xz /= l;
    const yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
    return new Float32Array([xx, yx, zx, 0, xy, yy, zy, 0, xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]), -(yx * eye[0] + yy * eye[1] + yz * eye[2]), -(zx * eye[0] + zy * eye[1] + zz * eye[2]), 1]);
  }
  // 열 우선(column-major) 4x4 곱: a * b
  function multiply(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    return o;
  }
  const toClip = (m, x, y, z) => [m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13], m[2] * x + m[6] * y + m[10] * z + m[14], m[3] * x + m[7] * y + m[11] * z + m[15]];
  function createProgram(gl, vertexSource, fragmentSource) {
    const compile = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source); gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error("shader");
      return shader;
    };
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, vertexSource));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, fragmentSource));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("program");
    return program;
  }
  const TERRAIN_VS = `
attribute vec3 a_pos; attribute vec3 a_nrm; attribute vec2 a_uv;
uniform mat4 u_mvp; uniform vec3 u_light; uniform float u_ambient; uniform float u_norm;
varying vec2 v_uv; varying float v_lit;
void main() {
  v_uv = a_uv;
  v_lit = min((u_ambient + (1.0 - u_ambient) * max(dot(normalize(a_nrm), u_light), 0.0)) * u_norm, 1.1);
  gl_Position = u_mvp * vec4(a_pos, 1.0);
}`;
  const TERRAIN_FS = `
precision mediump float;
uniform sampler2D u_tex; varying vec2 v_uv; varying float v_lit;
void main() { gl_FragColor = vec4(texture2D(u_tex, v_uv).rgb * v_lit, 1.0); }`;
  const SOLID_VS = `
attribute vec3 a_pos; attribute vec3 a_nrm; attribute vec3 a_col; attribute float a_id; attribute vec2 a_uv;
uniform mat4 u_mvp; uniform vec3 u_light; uniform float u_ambient; uniform float u_norm;
uniform float u_flat; uniform float u_sel; uniform float u_hover; uniform vec3 u_selCol;
varying vec3 v_col; varying vec2 v_uv; varying float v_lit; varying float v_id;
void main() {
  float lit = mix(min((u_ambient + (1.0 - u_ambient) * max(dot(a_nrm, u_light), 0.0)) * u_norm, 1.1), 1.0, u_flat);
  vec3 c = a_col;
  if (abs(a_id - u_sel) < 0.5) c = mix(c, u_selCol, 0.5);
  else if (abs(a_id - u_hover) < 0.5) c = mix(c, u_selCol, 0.24);
  v_col = c * lit; v_uv = a_uv; v_lit = lit; v_id = a_id;
  gl_Position = u_mvp * vec4(a_pos, 1.0);
}`;
  // 벽(v_uv.x >= 0)만 손본다. 땅에 닿는 쪽을 조금 어둡게 하고, 가까이 봤을 때(u_win > 0) 층마다 창을 낸다.
  // 다크 테마에서는 창 가운데 일부(u_lamp.a)에 불을 켠다. 어느 창인지는 칸 번호와 건물 번호로 정해져 장마다 바뀌지 않는다.
  const SOLID_FS = `
precision mediump float;
uniform vec3 u_glass; uniform vec4 u_lamp; uniform float u_win;
varying vec3 v_col; varying vec2 v_uv; varying float v_lit; varying float v_id;
void main() {
  vec3 c = v_col;
  if (v_uv.x >= 0.0) {
    c *= mix(0.8, 1.0, clamp(v_uv.y / 2.5, 0.0, 1.0));
    if (u_win > 0.0 && v_uv.y > 0.0) {
      vec2 cell = fract(v_uv), at = floor(v_uv);
      float pane = step(0.2, cell.x) * step(cell.x, 0.8) * step(0.3, cell.y) * step(cell.y, 0.78);
      float pick = fract(sin(at.x * 1.7 + at.y * 5.3 + v_id * 2.9) * 43.7585);
      c = mix(c, mix(u_glass * v_lit, u_lamp.rgb, step(1.0 - u_lamp.a, pick)), pane * u_win);
    }
  }
  gl_FragColor = vec4(c, 1.0);
}`;

  // ----- 지도 자료 → 그릴 도형. 좌표: X = 동쪽, Y = 위, Z = -북쪽 (단위 m) -----
  const EXAGGERATION = 1.5; // 땅 높낮이 세로 과장
  // 창: 한 층의 높이와 창 한 칸의 폭(m). 층수는 가정한 건물 높이를 FLOOR로 나눈 것이다. 창 한 칸이 화면에서 WINDOWS_FROM 화소보다
  // 작으면 그리지 않고 WINDOWS_FULL 화소부터 다 그린다. LAMP_SHARE는 다크 테마에서 불 켠 창의 비율이다.
  const FLOOR = 3.6, BAY = 3.2, WINDOWS_FROM = 2.2, WINDOWS_FULL = 4.8, LAMP_SHARE = 0.3;
  // 등고선: 실제 높이(세로 과장 전)로 긋는 간격(m), 굵게 긋는 간격(m), 표고 격자를 다시 뽑는 칸 수.
  const CONTOUR_STEP = 5, CONTOUR_BOLD = 25, CONTOUR_GRID = 128;
  // 캔버스 안의 색은 CSS 변수를 읽을 수 없어 여기에 둔다. 라이트는 밝은 청회색 땅과 학교 파랑, 다크는 화면과 같은 남색 바탕이다.
  // cast는 건물 그림자, halo는 건물 둘레에 번지는 그늘의 짙기다. glass는 창, lamp는 불 켠 창의 색이다(라이트는 불을 켜지 않는다).
  const THEMES = {
    light: {
      clear: "#E9EFF7", outside: "#D3DBE8", campus: "#F6F9FD", edge: "#BFCBDC", park: "#D3EBDB", pitch: "#BCE2CA", water: "#BFE0F0",
      road: "#C6D0DF", path: "#D9E0EB", shadow: "60,80,115", cast: 0.3, halo: 0.3, contour: "rgba(84,108,150,.15)", contourBold: "rgba(84,108,150,.3)", glass: "#8CA6C9", lamp: null, foot: "#C9D4E3", skirt: "#C5D0DF", line: "#8FA3BF", sel: "#005B96",
      study: { roof: "#EAF2FC", wall: "#B4C9E6" }, dorm: { roof: "#FDEFDC", wall: "#EBC596" }, etc: { roof: "#E3F4EA", wall: "#ADD8BD" },
      giwa: { a: "#4A5568", b: "#3B4555", wall: "#EFE3CF", ridge: "#D5DBE5" },
    },
    dark: {
      clear: "#0F1D31", outside: "#0B1626", campus: "#1B2D47", edge: "#3D5878", park: "#1E4A40", pitch: "#286150", water: "#1B4D6E",
      road: "#3C5372", path: "#2B3F5B", shadow: "0,0,0", cast: 0.42, halo: 0.5, contour: "rgba(150,186,232,.09)", contourBold: "rgba(150,186,232,.19)", glass: "#1C2D45", lamp: "#FFD98A", foot: "#101E32", skirt: "#081120", line: "#0A1424", sel: "#FFD100",
      study: { roof: "#86AEDD", wall: "#4F78A8" }, dorm: { roof: "#D6A970", wall: "#9D7746" }, etc: { roof: "#72BA97", wall: "#478466" },
      giwa: { a: "#465166", b: "#364052", wall: "#DCCDB2", ridge: "#B4BCC9" },
    },
  };
  const rgb = hex => [parseInt(hex.slice(1, 3), 16) / 255, parseInt(hex.slice(3, 5), 16) / 255, parseInt(hex.slice(5, 7), 16) / 255];

  function makeHeight(data) {
    const e = data.elev;
    const rawAt = (x, y) => {
      const fx = Math.max(0, Math.min(e.nx - 1.0001, (x - e.x0) / e.dx)), fy = Math.max(0, Math.min(e.ny - 1.0001, (y - e.y0) / e.dy));
      const i = Math.floor(fx), j = Math.floor(fy), tx = fx - i, ty = fy - j, g = (a, b) => e.z[b * e.nx + a];
      return (g(i, j) * (1 - tx) + g(i + 1, j) * tx) * (1 - ty) + (g(i, j + 1) * (1 - tx) + g(i + 1, j + 1) * tx) * ty;
    };
    const base = Math.min(...data.boundary.map(([x, y]) => rawAt(x, y)));
    return { rawAt, heightAt: (x, y) => (rawAt(x, y) - base) * EXAGGERATION };
  }
  // 반시계 방향 다각형을 삼각형으로 나눈다 (귀 자르기).
  function triangulate(ring) {
    const idx = ring.map((_, i) => i), out = [];
    const cross = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    const inTri = (p, a, b, c) => cross(a, b, p) >= 0 && cross(b, c, p) >= 0 && cross(c, a, p) >= 0;
    let guard = 0;
    while (idx.length > 3 && guard++ < 4000) {
      let cut = false;
      for (let i = 0; i < idx.length; i++) {
        const ia = idx[(i + idx.length - 1) % idx.length], ib = idx[i], ic = idx[(i + 1) % idx.length];
        const a = ring[ia], b = ring[ib], c = ring[ic];
        if (cross(a, b, c) <= 1e-9) continue;
        let ear = true;
        for (const j of idx) { if (j !== ia && j !== ib && j !== ic && inTri(ring[j], a, b, c)) { ear = false; break; } }
        if (!ear) continue;
        out.push(ia, ib, ic); idx.splice(i, 1); cut = true; break;
      }
      if (!cut) idx.splice(0, 1); // 일직선 꼭짓점 따위로 막히면 하나 버린다
    }
    if (idx.length === 3) out.push(idx[0], idx[1], idx[2]);
    return out;
  }
  const centroid = ring => [ring.reduce((s, p) => s + p[0], 0) / ring.length, ring.reduce((s, p) => s + p[1], 0) / ring.length];

  function buildScene(data, themeName) {
    const T = THEMES[themeName];
    const { heightAt } = makeHeight(data);
    const e = data.elev, W = e.dx * (e.nx - 1), H = e.dy * (e.ny - 1);

    // 땅: 표고 격자를 촘촘히 다시 뽑은 그물
    const N = 112;
    const tPos = new Float32Array(N * N * 3), tNrm = new Float32Array(N * N * 3), tUv = new Float32Array(N * N * 2), tIdx = new Uint16Array((N - 1) * (N - 1) * 6);
    let minY = Infinity;
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
      const x = e.x0 + W * i / (N - 1), y = e.y0 + H * j / (N - 1), h = heightAt(x, y), k = j * N + i, d = 6;
      tPos.set([x, h, -y], k * 3); tUv.set([i / (N - 1), j / (N - 1)], k * 2);
      const sx = (heightAt(x + d, y) - heightAt(x - d, y)) / (2 * d), sy = (heightAt(x, y + d) - heightAt(x, y - d)) / (2 * d), l = Math.hypot(sx, 1, sy);
      tNrm.set([-sx / l, 1 / l, sy / l], k * 3);
      if (h < minY) minY = h;
    }
    let q = 0;
    for (let j = 0; j < N - 1; j++) for (let i = 0; i < N - 1; i++) { const a = j * N + i, b = a + 1, c = a + N, d = c + 1; tIdx.set([a, b, d, a, d, c], q); q += 6; }

    // 건물·옆면: 꼭짓점마다 위치3 + 법선3 + 색3 + 건물번호1 + 벽 좌표2.
    // 벽 좌표는 (가로로 몇째 창 칸, 땅에서 몇째 층)이다. 벽이 아닌 면(지붕, 땅 옆면, 선)은 가로 값을 -1로 둔다.
    const solid = [], lines = [], NO_WALL = [-1, 0];
    const tri = (a, b, c, n, col, id, uv) => { [a, b, c].forEach((p, i) => { const w = uv ? uv[i] : NO_WALL; solid.push(p[0], p[1], p[2], n[0], n[1], n[2], col[0], col[1], col[2], id, w[0], w[1]); }); };
    const quad = (a, b, c, d, n, col, id, uv) => { tri(a, b, c, n, col, id, uv && [uv[0], uv[1], uv[2]]); tri(a, c, d, n, col, id, uv && [uv[0], uv[2], uv[3]]); };
    const seg = (a, b, col) => { for (const p of [a, b]) lines.push(p[0], p[1], p[2], 0, 1, 0, col[0], col[1], col[2], -1, -1, 0); };
    const faceNormal = (a, b, c) => {
      const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
      const l = Math.hypot(...n) || 1; n = n.map(x => x / l);
      return n[1] < 0 ? n.map(x => -x) : n;
    };

    // 땅 덩어리의 네 옆면. 빛을 받지 않는 쪽이 검게 죽지 않도록 법선을 위로 두어 정해 둔 색 그대로 칠한다.
    const floor = minY - 14, skirt = rgb(T.skirt), up = [0, 1, 0];
    for (let i = 0; i < N - 1; i++) {
      const at = (ii, jj) => { const k = (jj * N + ii) * 3; return [tPos[k], tPos[k + 1], tPos[k + 2]]; };
      for (const [p, r] of [[at(i, 0), at(i + 1, 0)], [at(i, N - 1), at(i + 1, N - 1)], [at(0, i), at(0, i + 1)], [at(N - 1, i), at(N - 1, i + 1)]]) {
        quad([p[0], floor, p[2]], [r[0], floor, r[2]], r, p, up, skirt, -1);
      }
    }

    const anchors = [], prisms = [], lineCol = rgb(T.line);
    data.buildings.forEach((b, id) => {
      const hs = b.ring.map(([x, y]) => heightAt(x, y)), base = Math.min(...hs) - 1.5, top = Math.max(...hs) + b.h;
      // 층은 건물 둘레에서 가장 높은 땅(top - b.h)부터 센다. 비탈 아래로 내려간 벽은 0층 아래라서 창이 없다.
      const floors = Math.max(1, Math.round(b.h / FLOOR)), v0 = (base - (top - b.h)) / b.h * floors;
      const giwa = b.roof === "giwa" && b.ring.length >= 4;
      const pal = giwa ? { roof: T.giwa.a, wall: T.giwa.wall } : T[b.kind] ?? T.study;
      const wallCol = rgb(pal.wall), roofCol = rgb(pal.roof);
      const P = ([x, y], h) => [x, h, -y];
      for (let i = 0; i < b.ring.length; i++) {
        const p = b.ring[i], r = b.ring[(i + 1) % b.ring.length], dx = r[0] - p[0], dy = r[1] - p[1], l = Math.hypot(dx, dy) || 1;
        const bays = Math.max(1, Math.round(l / BAY));
        quad(P(p, base), P(r, base), P(r, top), P(p, top), [dy / l, 0, dx / l], wallCol, id, giwa ? null : [[0, v0], [bays, v0], [bays, floors], [0, floors]]);
        if (!giwa) seg(P(p, top + 0.08), P(r, top + 0.08), lineCol);
      }
      const c = centroid(b.ring);
      let labelY = top;
      if (!giwa) {
        const cut = triangulate(b.ring);
        for (let i = 0; i < cut.length; i += 3) tri(P(b.ring[cut[i]], top), P(b.ring[cut[i + 1]], top), P(b.ring[cut[i + 2]], top), [0, 1, 0], roofCol, id);
      } else {
        // 기와지붕: 처마가 벽 밖으로 나오고, 모서리로 갈수록 처마가 들리는 우진각 모양. 기왓골은 색을 번갈아 칠해 나타낸다.
        const r = b.ring.slice(0, 4), e1 = [r[1][0] - r[0][0], r[1][1] - r[0][1]], e2 = [r[2][0] - r[1][0], r[2][1] - r[1][1]];
        const l1 = Math.hypot(...e1), l2 = Math.hypot(...e2), long = (l1 >= l2 ? e1 : e2).map(v => v / Math.max(l1, l2)), short = (l1 >= l2 ? e2 : e1).map(v => v / Math.min(l1, l2));
        const Lh = Math.max(l1, l2) / 2 + 2.4, Wh = Math.min(l1, l2) / 2 + 2.4, rise = Wh * 0.72, Rl = Math.max(Lh - Wh * 0.85, 1.5), eave = top + 0.25;
        const at = (a, s, h) => [c[0] + long[0] * a + short[0] * s, h, -(c[1] + long[1] * a + short[1] * s)];
        const lift = k => 1.5 * Math.pow(Math.abs(2 * k - 1), 2.6);
        const A = rgb(T.giwa.a), B = rgb(T.giwa.b), ridge = rgb(T.giwa.ridge);
        for (const side of [-1, 1]) {
          const cols = 22;
          for (let i = 0; i < cols; i++) {
            const t0 = i / cols, t1 = (i + 1) / cols;
            const a0 = at(-Lh + 2 * Lh * t0, side * Wh, eave + lift(t0)), a1 = at(-Lh + 2 * Lh * t1, side * Wh, eave + lift(t1));
            const r0 = at(-Rl + 2 * Rl * t0, 0, eave + rise), r1 = at(-Rl + 2 * Rl * t1, 0, eave + rise);
            quad(a0, a1, r1, r0, faceNormal(a0, a1, r0), i % 2 ? A : B, id);
          }
          const hips = 10, apex = at(side * Rl, 0, eave + rise);
          for (let i = 0; i < hips; i++) {
            const t0 = i / hips, t1 = (i + 1) / hips;
            const a0 = at(side * Lh, -Wh + 2 * Wh * t0, eave + lift(t0)), a1 = at(side * Lh, -Wh + 2 * Wh * t1, eave + lift(t1));
            tri(a0, a1, apex, faceNormal(a0, a1, apex), i % 2 ? A : B, id);
          }
          for (const s of [-1, 1]) seg(at(side * Rl, 0, eave + rise + 0.1), at(side * Lh, s * Wh, eave + lift(0) + 0.1), ridge); // 추녀마루
        }
        // 용마루: 지붕 꼭대기를 따라 놓인 얇은 띠
        const w = 0.45, y0 = eave + rise, y1 = y0 + 0.5;
        quad(at(-Rl, -w, y1), at(Rl, -w, y1), at(Rl, w, y1), at(-Rl, w, y1), [0, 1, 0], ridge, id);
        for (const s of [-1, 1]) quad(at(-Rl, s * w, y0 - 0.2), at(Rl, s * w, y0 - 0.2), at(Rl, s * w, y1), at(-Rl, s * w, y1), [short[0] * s, 0, -short[1] * s], ridge, id);
        labelY = y1;
      }
      if (filled(b.name)) anchors.push({ id, name: b.name, small: Boolean(b.small), pos: [c[0], labelY + 3, -c[1]] });
      prisms.push({ id, ring: b.ring, base, top: labelY });
    });

    const xs = data.boundary.map(p => p[0]), ys = data.boundary.map(p => p[1]);
    return {
      terrain: { pos: tPos, nrm: tNrm, uv: tUv, idx: tIdx },
      solid: new Float32Array(solid), lines: new Float32Array(lines), anchors, prisms, heightAt,
      extent: { x0: e.x0, y0: e.y0, w: W, h: H },
      centre: [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2],
    };
  }

  // 땅에 입힐 그림(캠퍼스 면, 잔디, 등고선, 길, 건물 그림자)을 2D 캔버스에 그린다. 북쪽이 위.
  function drawGround(ctx, size, data, themeName) {
    const T = THEMES[themeName], e = data.elev, W = e.dx * (e.nx - 1), H = e.dy * (e.ny - 1);
    const X = x => (x - e.x0) / W * size, Y = y => (1 - (y - e.y0) / H) * size, k = size / W;
    const trace = (target, ring, close = true) => { target.beginPath(); ring.forEach(([x, y], i) => (i ? target.lineTo(X(x), Y(y)) : target.moveTo(X(x), Y(y)))); if (close) target.closePath(); };
    const path = (ring, close) => trace(ctx, ring, close);
    ctx.fillStyle = T.outside; ctx.fillRect(0, 0, size, size);
    path(data.boundary); ctx.fillStyle = T.campus; ctx.fill();
    ctx.save(); path(data.boundary); ctx.clip();
    for (const g of data.greens) { path(g.ring); ctx.fillStyle = g.t === "pitch" ? T.pitch : T.park; ctx.fill(); }
    for (const w of data.water) { path(w.ring); ctx.fillStyle = T.water; ctx.fill(); }
    ctx.restore();
    // 등고선은 캠퍼스 밖의 산자락에도 긋는다. 길과 건물은 그 위에 그려서 선이 길과 건물을 가로지르지 않는다.
    drawContours(ctx, size, data, T);
    ctx.save(); path(data.boundary); ctx.clip();
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    for (const major of [false, true]) for (const r of data.roads) {
      if (Boolean(r.major) !== major || !Array.isArray(r.pts) || r.pts.length < 2) continue;
      path(r.pts, false); ctx.strokeStyle = major ? T.road : T.path; ctx.lineWidth = Math.max(1.4, r.w * k); ctx.stroke();
    }
    // 그림자는 해가 있는 쪽(LIGHT)의 반대편 땅에 건물 높이만큼 드리운다. 벽이 밝은 쪽과 그림자가 지는 쪽이 서로 맞는다.
    // 지붕 윤곽을 땅으로 옮긴 것과 벽이 쓸고 간 자리를 따로 둔 캔버스에 한 색으로 칠한 뒤 한 번에 옅게 얹는다.
    // 그래야 그림자끼리 겹친 곳이 더 어두워지지 않는다. 땅의 기울기는 따지지 않는다.
    const layer = doc.createElement("canvas");
    layer.width = layer.height = size;
    const shade = typeof layer.getContext === "function" ? layer.getContext("2d") : null;
    if (shade) {
      const east = -LIGHT[0] / LIGHT[1], north = LIGHT[2] / LIGHT[1];
      shade.fillStyle = `rgb(${T.shadow})`;
      for (const b of data.buildings) {
        const far = b.ring.map(([x, y]) => [x + east * b.h, y + north * b.h]);
        trace(shade, far); shade.fill();
        b.ring.forEach((p, i) => { const n = (i + 1) % b.ring.length; trace(shade, [p, b.ring[n], far[n], far[i]]); shade.fill(); });
      }
      ctx.globalAlpha = T.cast;
      // 가장자리를 조금 흐린다. 흐림을 모르는 브라우저에서는 또렷한 그림자로 남는다.
      if ("filter" in ctx) ctx.filter = `blur(${(1.6 * k).toFixed(1)}px)`;
      ctx.drawImage(layer, 0, 0);
      if ("filter" in ctx) ctx.filter = "none";
      ctx.globalAlpha = 1;
    }
    // 건물 자리. 둘레에 옅은 그늘을 번지게 해서 건물이 땅에 닿아 보이게 한다.
    ctx.shadowColor = `rgba(${T.shadow},${T.halo})`; ctx.shadowBlur = 7 * k;
    for (const b of data.buildings) { path(b.ring); ctx.fillStyle = T.foot; ctx.fill(); }
    ctx.shadowColor = "transparent"; ctx.shadowBlur = 0;
    ctx.restore();
    path(data.boundary); ctx.strokeStyle = T.edge; ctx.lineWidth = 3; ctx.stroke();
  }
  // 등고선. 표고 격자(SRTM 30 m)를 잘게 다시 뽑고, 칸마다 선이 지나는 두 점을 이어 긋는다.
  // 높이는 세로 과장을 하기 전의 실제 값이다. CONTOUR_STEP마다 한 줄, CONTOUR_BOLD마다 굵은 줄이다.
  function drawContours(ctx, size, data, T) {
    const e = data.elev, G = CONTOUR_GRID, { rawAt } = makeHeight(data), z = new Float32Array((G + 1) * (G + 1)), cell = size / G;
    for (let j = 0; j <= G; j++) for (let i = 0; i <= G; i++) z[j * (G + 1) + i] = rawAt(e.x0 + e.dx * (e.nx - 1) * i / G, e.y0 + e.dy * (e.ny - 1) * j / G);
    for (const bold of [false, true]) {
      ctx.beginPath();
      for (let j = 0; j < G; j++) for (let i = 0; i < G; i++) {
        const a = z[j * (G + 1) + i], b = z[j * (G + 1) + i + 1], c = z[(j + 1) * (G + 1) + i + 1], d = z[(j + 1) * (G + 1) + i];
        const low = Math.min(a, b, c, d), high = Math.max(a, b, c, d);
        for (let level = Math.ceil(low / CONTOUR_STEP) * CONTOUR_STEP; level < high; level += CONTOUR_STEP) {
          if ((level % CONTOUR_BOLD === 0) !== bold) continue;
          const pts = [];
          const cross = (z0, z1, x0, y0, x1, y1) => { if ((z0 < level) !== (z1 < level)) { const s = (level - z0) / (z1 - z0); pts.push((x0 + (x1 - x0) * s) * cell, size - (y0 + (y1 - y0) * s) * cell); } };
          cross(a, b, i, j, i + 1, j); cross(b, c, i + 1, j, i + 1, j + 1); cross(c, d, i + 1, j + 1, i, j + 1); cross(d, a, i, j + 1, i, j);
          for (let n = 0; n + 3 < pts.length; n += 4) { ctx.moveTo(pts[n], pts[n + 1]); ctx.lineTo(pts[n + 2], pts[n + 3]); }
        }
      }
      ctx.strokeStyle = bold ? T.contourBold : T.contour; ctx.lineWidth = (bold ? 1.5 : 1) * Math.max(1, size / 1024); ctx.stroke();
    }
  }

  // ----- 상태 -----
  // mode: idle(아직 안 불러옴) → loading → map(지도) | list(글 목록) | failed(둘 다 못 불러옴)
  let mode = "idle", mapData = null, pins = null, loading = false, mapFailed = false, waitingForSize = false;
  let gl = null, glParts = null, scene = null, theme = "light", contextLost = false;
  // dirty: 지도와 말풍선을 다시 그릴 차례인가. repaint: 달라진 것은 없고 지도 그림만 한 장 다시 그릴 차례인가(resize).
  let onScreen = false, frame = null, dirty = false, repaint = false, lastTime = null, cssW = 1, cssH = 1, mvp = null;
  let home = null, intro = null, tween = null, selected = -1, openLabel = null, sheetView = null, labelsStale = true;
  let statusNow = null, obstacles = [], covered = null, frameSeconds = 0, labelsMoving = false;
  // homeSpots: 처음 보기에서 말풍선이 앉는 자리. 처음 보기에 서 있을 때와 그리로 가는 동안 쓴다. 말풍선을 다시 잴 때 버린다(measureLabels).
  // 처음 보기를 다시 맞추는 때(지도 크기가 바뀔 때)에도 말풍선을 다시 재므로 거기서 함께 버려진다.
  let homeSpots = null;
  // seatedAt: 지도가 움직이는 동안 말풍선을 마지막으로 다시 앉힌 시각. restDue: 지도가 멈추면 한 번 고르게 다시 앉힐 차례인가. movedAt: 카메라가 마지막으로 움직인 시각.
  // drawnAt: 지금 그리는 장의 시각. 모두 requestAnimationFrame이 준 값(ms)이다.
  let seatedAt = -Infinity, restDue = false, movedAt = 0, drawnAt = 0;
  // anew: 다음 배치가 앞의 배치와 통째로 다른가(말풍선을 새로 만들었거나 지도 크기가 바뀌었다). 그때는 새 자리로 미끄러져 가지 않고 거기서 나타난다(layoutLabels).
  let anew = false;
  // 가장 최근 공지의 차례(1 · 2 · 3). 건물 이름 → 차례, 공지 id → 차례(rankFresh).
  let freshBuildings = new Map(), freshNotices = new Map();
  // hover: 마우스가 올라가 있는 건물(말풍선이 있는 건물만). press: 누르고 아직 떼지 않은 자리. frugal: 그래픽 가속 없이 CPU로 그리는 중.
  let hover = -1, press = null, frugal = false;
  // WebGL 없이 그리는 중이면 그 도구들이다(openSoft). lostTimer는 잃은 그리기 장치를 되찾기를 기다리는 시계다.
  let soft = null, lostTimer = null;
  // 학교 공지. newsState: idle(아직 안 받음) → loading → ready(news에 받은 것이 있다) | failed(받지 못했거나 모양이 다름)
  let news = null, newsState = "idle", labelsFrom = null, unpinnedBox = null, starredBox = null;
  // 장소(pins)와 공지(news)를 받은 화면 언어, 그리고 지금 그 언어로 다시 받는 중인 언어.
  let pinsLang = null, newsLang = null, pinsAsking = null, newsAsking = null;
  const camera = { az: 0.5, pol: 0.82, dist: 1500, target: [0, 0, 0] };
  const labels = [];

  const LIGHT = (() => { const v = [-0.45, 0.8, 0.4], l = Math.hypot(...v); return v.map(x => x / l); })();
  const AMBIENT = 0.62, NORM = 1 / (AMBIENT + (1 - AMBIENT) * LIGHT[1]);
  const FOV = 34 * Math.PI / 180, POL_MIN = 0.2, POL_MAX = 1.36;
  // 처음 보기의 방향과 기울기. 저장소 소유자가 고른 각도다(2026-12-22): 정문 쪽에서 캠퍼스를 비스듬히 내려다본다.
  // 그 화면(지도 칸 1032×478)의 말풍선 아홉 개 자리에 맞춰 찾은 값이다(평균 오차 약 2px).
  // 거리는 화면 크기마다 캠퍼스 경계가 다 들어오는 거리를 먼저 찾고 HOME_ZOOM만큼 당긴다. 고른 화면은 경계가 다 들어오는 거리의 0.74배였다
  // (경계의 남쪽 끝 연못과 북쪽 산자락은 조금 잘리고, 건물은 크게 보인다).
  const HOME_AZ = 0.37, HOME_POL = 1.0, HOME_ZOOM = 0.74;
  // 처음 한 번만 도는 움직임. 5초를 넘지 않게 해서 따로 멈춤 버튼이 없어도 된다.
  const INTRO_SECONDS = 4.4, INTRO_TURN = 0.38, INTRO_PULL = 0.1;
  // 말풍선 사이에 두고 싶은 간격(px. 지도가 좁으면 GAP_SHORT)과, 말풍선의 글을 줄이는 지도 폭.
  // 이 폭보다 좁은 지도에서는 지도가 도는 동안 말풍선이 건물을 따라다니지 않고 화면의 제자리에 서 있다. 줄기만 건물을 따라간다.
  // 건물들이 한데 몰려 있어, 말풍선이 저마다 건물을 따라다니면 도는 내내 서로 겹친다.
  const GAP = 28, GAP_SHORT = 11, SHORT_BELOW = 560, holding = () => cssW < SHORT_BELOW;
  // 지도가 움직이는 동안에는 RESEAT(ms)에 한 번만 말풍선을 다시 앉힌다. 이때 건물이 지금 빠르기로 AHEAD(초) 뒤에 가 있을 자리를 보고 앉힌다.
  // 말풍선이 새 자리에 닿는 데 그만큼 걸리기 때문이다. 지도가 멈추고 REST(ms)가 지나면 한 번 고르게 다시 앉힌다.
  const RESEAT = 240, AHEAD = 0.2, REST = 180;
  // 말풍선이 새 자리로 옮겨 가는 빠르기. LABEL_SPEED는 스프링의 각속도(5면 1초 안에 거의 닿는다), LABEL_TOP은 건물에 대해 옮겨 가는 가장 빠른 빠르기(px/초)다.
  // 옮겨 가는 말풍선끼리 LABEL_ROOM(px)보다 가까워지면 LABEL_PUSH(1/초)의 빠르기로 서로 밀어낸다. 미는 힘은 지도가 멈추고 PUSH_HOLD(ms) 뒤부터 PUSH_FADE(ms) 동안 풀린다.
  const LABEL_SPEED = 5, LABEL_TOP = 260, LABEL_ROOM = 10, LABEL_PUSH = 40, PUSH_HOLD = 900, PUSH_FADE = 500;
  // 밀어내도 겹치는 둘은 하나가 비킨다(giveWay): 겹침이 YIELD_AFTER(ms) 넘게 이어지거나 YIELD_DEEP(px)보다 깊으면 옅어져 사라졌다가, AWAY(ms)가 지나고 제자리가 비면 거기서 나타난다.
  // FADE_IN(ms)은 나타나는 데 걸리는 시간이다(campus-map.css의 opacity와 같다). STAY(px)보다 가까운 새 자리로는 배치가 통째로 바뀐 때에도 그냥 옮겨 간다.
  const YIELD_AFTER = 300, YIELD_DEEP = 6, AWAY = 180, FADE_IN = 350, STAY = 4;
  // 카메라가 건물이나 처음 보기로 옮겨 가는 시간, 단추와 키 한 번에 움직이는 시간(초).
  const GLIDE_SECONDS = 0.9, HOME_SECONDS = 1.1, STEP_SECONDS = 0.35;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  // 말풍선과 이름표는 지도 가장자리에서 EDGE(아래쪽은 EDGE_BELOW)만큼 안쪽에만 놓인다. tucked는 그 안쪽으로 당긴 자리(왼쪽 위)다.
  const EDGE = 4, EDGE_BELOW = 2;
  const tucked = (x, y, w, h) => [clamp(x, EDGE, cssW - EDGE - w), clamp(y, EDGE, cssH - EDGE_BELOW - h)];
  const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches === true;
  const themeNow = () => {
    const value = doc.documentElement?.getAttribute?.("data-theme");
    if (value === "dark" || value === "light") return value;
    return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches === true ? "dark" : "light";
  };

  // ----- 알림 줄 -----
  // 문구는 원문으로 기억해 두었다가 언어가 바뀌면 다시 쓴다. retry가 있으면 다시 시도 버튼을 보인다.
  function showStatus(message, retry = null) {
    statusNow = message ? { message, retry } : null;
    statusLine.textContent = message ? say(message) : "";
    retryButton.hidden = !retry;
    notice.hidden = !message;
    labelsStale = true;
  }
  retryButton.addEventListener("click", () => { const retry = statusNow?.retry; if (retry) retry(); });
  const setMode = next => { mode = next; root.setAttribute("data-mode", next); };

  // ----- 그리기 준비 -----
  function createContext() {
    const options = { antialias: true, alpha: false };
    try { return canvas.getContext("webgl", options) || canvas.getContext("experimental-webgl", options) || null; } catch { return null; }
  }
  // 그래픽 가속 없이 CPU로 그리는 브라우저인지 그리기 장치 이름으로 가린다(원격·가상 PC, 가속을 끈 브라우저, 드라이버가 막힌 PC).
  // 이름을 알려 주지 않는 브라우저에서는 아니라고 본다.
  function softwareRenderer(context) {
    try {
      const info = context.getExtension("WEBGL_debug_renderer_info");
      const name = String((info && context.getParameter(info.UNMASKED_RENDERER_WEBGL)) || context.getParameter(context.RENDERER) || "");
      return /swiftshader|llvmpipe|softpipe|software|basic render/i.test(name);
    } catch { return false; }
  }
  // 땅 그림 한 변의 화소 수. 넓은 화면에서는 확대했을 때 길과 등고선이 뭉개지지 않게 두 배로 그린다. width는 지도의 가로 화소 수다.
  const groundSize = width => (width > 1100 ? 2048 : 1024);
  function setupGl() {
    const terrain = createProgram(gl, TERRAIN_VS, TERRAIN_FS), solid = createProgram(gl, SOLID_VS, SOLID_FS);
    const locate = (program, attributes, uniforms) => ({
      a: Object.fromEntries(attributes.map(name => [name, gl.getAttribLocation(program, name)])),
      u: Object.fromEntries(uniforms.map(name => [name, gl.getUniformLocation(program, name)])),
    });
    const ground = doc.createElement("canvas"), max = Number(gl.getParameter(gl.MAX_TEXTURE_SIZE)) || 1024;
    const size = Math.min(groundSize(canvas.width), max);
    ground.width = ground.height = size;
    const ctx = ground.getContext("2d");
    if (!ctx) throw new Error("2d");
    glParts = {
      terrain, solid, ground, ctx, size,
      TP: locate(terrain, ["a_pos", "a_nrm", "a_uv"], ["u_mvp", "u_light", "u_ambient", "u_norm", "u_tex"]),
      SP: locate(solid, ["a_pos", "a_nrm", "a_col", "a_id", "a_uv"], ["u_mvp", "u_light", "u_ambient", "u_norm", "u_flat", "u_sel", "u_hover", "u_selCol", "u_glass", "u_lamp", "u_win"]),
      buffer: { tPos: gl.createBuffer(), tNrm: gl.createBuffer(), tUv: gl.createBuffer(), tIdx: gl.createBuffer(), solid: gl.createBuffer(), lines: gl.createBuffer() },
      texture: gl.createTexture(), anisotropy: gl.getExtension("EXT_texture_filter_anisotropic"),
    };
  }
  // 테마 하나의 색으로 도형과 땅 그림을 다시 만들어 올린다.
  function paint(name) {
    theme = name; scene = buildScene(mapData, name);
    if (soft) { soft.painter.load(scene, softGround(name), { light: LIGHT, ambient: AMBIENT, norm: NORM }); dirty = true; return; }
    const { buffer, texture, ground, ctx, size, anisotropy } = glParts;
    const put = (target, buf, arr) => { gl.bindBuffer(target, buf); gl.bufferData(target, arr, gl.STATIC_DRAW); };
    put(gl.ARRAY_BUFFER, buffer.tPos, scene.terrain.pos); put(gl.ARRAY_BUFFER, buffer.tNrm, scene.terrain.nrm); put(gl.ARRAY_BUFFER, buffer.tUv, scene.terrain.uv);
    put(gl.ELEMENT_ARRAY_BUFFER, buffer.tIdx, scene.terrain.idx); put(gl.ARRAY_BUFFER, buffer.solid, scene.solid); put(gl.ARRAY_BUFFER, buffer.lines, scene.lines);
    drawGround(ctx, size, mapData, name);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, ground);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (anisotropy) gl.texParameterf(gl.TEXTURE_2D, anisotropy.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(anisotropy.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    dirty = true;
  }

  // ----- WebGL 없이 그리기 -----
  // WebGL을 쓸 수 없는 브라우저(그래픽 기능이 막히거나 꺼진 PC, 원격·가상 PC, iPhone의 잠금 모드)에서는 같은 도형과 땅 그림을 CPU로
  // 계산해(campus-map-soft.js) 2D 캔버스에 옮긴다. 새 캔버스는 원래 캔버스 바로 위에 얹고 누름과 초점은 원래 캔버스가 그대로 받는다.
  // 움직이는 동안에는 한 장이 SOFT_FRAME(ms) 안에 끝나도록 화소를 줄이고(최소 SOFT_COARSE배), SOFT_REST(ms) 동안 쉬면
  // SOFT_STILL(ms) 안에 끝나는 만큼 곱게(최대 두 배) 다시 그린다.
  const SOFT_FRAME = 20, SOFT_STILL = 240, SOFT_REST = 160, SOFT_COARSE = 0.3;
  function openSoft() {
    const sheet = make("canvas", "campus-map-soft"), ctx = sheet.getContext("2d", { alpha: false });
    const ground = doc.createElement("canvas"), brush = ground.getContext("2d", { willReadFrequently: true });
    if (!ctx || !brush) throw new Error("2d");
    ground.width = ground.height = groundSize(cssW * 2);
    // 그린 색을 그대로 읽을 수 있는지 먼저 본다. 추적을 막으려고 엉뚱한 값을 돌려주는 브라우저에서는 땅 그림을 읽을 수 없다.
    brush.fillStyle = "#3366CC"; brush.fillRect(0, 0, 4, 4);
    if (brush.getImageData(0, 0, 4, 4).data.some((value, i) => Math.abs(value - [51, 102, 204, 255][i % 4]) > 8)) throw new Error("readback");
    sheet.setAttribute("aria-hidden", "true");
    soft = { sheet, ctx, ground, brush, painter: createMapPainter(), seen: null, last: -Infinity, cost: Infinity, moving: 0, best: 1, timer: null };
    canvas.after(sheet);
  }
  function closeSoft() {
    if (!soft) return;
    window.clearTimeout(soft.timer);
    soft.sheet.remove();
    soft = null;
  }
  // 땅 그림에 햇빛을 입히고, 반씩 줄인 장들과 함께 화소 값으로 읽는다. 색을 곱하고 줄이는 일은 브라우저의 2D 그리기에 맡긴다.
  // 빛의 밝기는 1.1까지 오르는데 곱하기로는 밝게 할 수 없어, 1.1로 나눈 밝기를 곱한 뒤 같은 그림을 0.1만큼 더한다.
  function softGround(name) {
    const { ground, brush } = soft, full = ground.width, { nrm } = scene.terrain, n = Math.round(Math.sqrt(nrm.length / 3)), step = full / (n - 1);
    drawGround(brush, full, mapData, name);
    const shade = doc.createElement("canvas"), pen = shade.getContext("2d");
    shade.width = shade.height = n;
    const tones = pen.createImageData(n, n);
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const k = ((n - 1 - j) * n + i) * 3, sun = Math.max(nrm[k] * LIGHT[0] + nrm[k + 1] * LIGHT[1] + nrm[k + 2] * LIGHT[2], 0);
      tones.data.fill(Math.min((AMBIENT + (1 - AMBIENT) * sun) * NORM / 1.1, 1) * 255, (j * n + i) * 4, (j * n + i) * 4 + 3); tones.data[(j * n + i) * 4 + 3] = 255;
    }
    pen.putImageData(tones, 0, 0);
    brush.save();
    brush.globalCompositeOperation = "multiply"; brush.drawImage(shade, -step / 2, -step / 2, full + step, full + step);
    brush.globalCompositeOperation = "lighter"; brush.globalAlpha = 0.1; brush.drawImage(ground, 0, 0);
    brush.restore();
    const levels = [];
    for (let size = full, from = ground, pen = brush; size >= 64; size /= 2) {
      if (size < full) {
        const half = doc.createElement("canvas");
        half.width = half.height = size;
        pen = half.getContext("2d", { willReadFrequently: true }); pen.drawImage(from, 0, 0, size, size); from = half;
      }
      levels.push({ size, data: new Uint32Array(pen.getImageData(0, 0, size, size).data.buffer) });
    }
    return levels;
  }
  function renderSoft() {
    // 카메라가 그대로면(쉰 뒤 다시 그리거나, 건물에 올리거나 고르기만 하면) 처음부터 곱게 그린다.
    const started = performance.now(), tone = THEMES[theme], turned = mvp.some((v, i) => v !== soft.seen?.[i]);
    const busy = turned && Boolean(tween || pointers.size || started - soft.last < SOFT_REST);
    const ratio = busy ? soft.moving || 1 : !turned || soft.cost * soft.best ** 2 < 100 ? soft.best : 1;
    const width = Math.max(1, Math.round(cssW * ratio)), height = Math.max(1, Math.round(cssH * ratio));
    const picture = soft.painter.draw({
      width, height, mvp, near: nearest(camera.dist), clear: rgb(tone.clear), selected: selected < 0 ? -99 : selected, hover: hover < 0 || hover === selected ? -99 : hover,
      accent: rgb(tone.sel), glass: rgb(tone.glass), lamp: tone.lamp && rgb(tone.lamp), lampShare: LAMP_SHARE, windows: windowsSeen(height), stroke: ratio,
    });
    if (soft.sheet.width !== width || soft.sheet.height !== height) { soft.sheet.width = width; soft.sheet.height = height; }
    soft.ctx.putImageData(new ImageData(picture, width, height), 0, 0);
    // 걸린 시간으로 다음 장의 화소 수를 정한다. 움직이는 동안의 화소 수는 조금씩(한 장에 0.6~1.15배) 바꾼다.
    const now = performance.now(), spent = Math.max(now - started, 0.5);
    soft.cost = spent / ratio ** 2;
    if (!soft.moving || busy) soft.moving = Math.round(clamp((soft.moving || 1) * clamp(Math.sqrt(SOFT_FRAME / spent), soft.moving ? 0.6 : 0, 1.15), SOFT_COARSE, 1) * 20) / 20;
    soft.best = [2, 1.5].find(each => soft.cost * each ** 2 <= SOFT_STILL) ?? 1;
    soft.seen = mvp;
    if (turned) soft.last = now;
    window.clearTimeout(soft.timer);
    if (soft.best > ratio) soft.timer = window.setTimeout(invalidate, SOFT_REST);
  }

  // ----- 카메라 -----
  // 카메라에 이보다 가까운 것은 그리지 않는다(m).
  const nearest = dist => Math.max(4, dist * 0.03);
  function matrix(cam = camera) {
    const sp = Math.sin(cam.pol), c = cam.target;
    const eye = [c[0] + cam.dist * sp * Math.sin(cam.az), c[1] + cam.dist * Math.cos(cam.pol), c[2] + cam.dist * sp * Math.cos(cam.az)];
    return multiply(perspective(FOV, cssW / cssH, nearest(cam.dist), cam.dist * 4 + 4000), lookAt(eye, c, [0, 1, 0]));
  }
  // 처음 보기(HOME_AZ·HOME_POL)에서 캠퍼스 경계가 화면에 다 들어오는 가장 가까운 거리를 찾아 HOME_ZOOM만큼 당긴다.
  // 위쪽은 건물 위 말풍선이 설 자리를 남긴다.
  function fitHome() {
    const target = [scene.centre[0], scene.heightAt(scene.centre[0], scene.centre[1]), -scene.centre[1]];
    const pts = mapData.boundary.map(([x, y]) => [x, scene.heightAt(x, y), -y]);
    const fits = dist => {
      const m = matrix({ az: HOME_AZ, pol: HOME_POL, dist, target });
      return pts.every(p => { const c = toClip(m, ...p); return c[3] > 0 && Math.abs(c[0] / c[3]) < 0.94 && c[1] / c[3] < 0.72 && c[1] / c[3] > -0.9; });
    };
    let lo = 200, hi = 14000;
    for (let i = 0; i < 26; i++) { const mid = (lo + hi) / 2; if (fits(mid)) hi = mid; else lo = mid; }
    home = { az: HOME_AZ, pol: HOME_POL, dist: hi * HOME_ZOOM, target };
  }
  function goHome() { Object.assign(camera, { az: home.az, pol: home.pol, dist: home.dist, target: [...home.target] }); dirty = true; }
  // 카메라가 처음 보기에 서 있거나 그리로 가는 중인가(처음 도는 움직임, 처음 보기 버튼·0 키, 건물 안내 닫기). 서 있는지는 카메라 값이 처음 보기와 같은지로 가린다.
  // 키로 확대했다가 같은 만큼 축소해 돌아온 값은 계산 끝자리가 어긋날 수 있어, 10억분의 1까지는 같다고 본다(화면에서는 1만분의 1px도 안 되는 차이다).
  // 손을 댔는지로는 가리지 않는다: 미끄러져 돌아가는 길(처음 보기 버튼·0 키, 건물 안내 닫기)에 누른 키는 카메라를 붙잡지 못해 카메라는 그대로 처음 보기에 닿고, 처음 보기에 선 지도를 톡 누르기만 해서는 카메라가 움직이지 않는다.
  // 방향은 한 바퀴의 배수만큼 달라도 같다. 처음 보기로 가는 길에 확대 단추를 눌렀다가 축소해 돌아온 지도가 그렇다(glide는 가까운 쪽으로 돈다).
  const same = (a, b) => Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b));
  const homing = () => Boolean(intro || (tween ? tween.home : same(Math.sin((camera.az - home.az) / 2), 0) && same(camera.pol, home.pol) && same(camera.dist, home.dist) && camera.target.every((v, i) => same(v, home.target[i]))));
  // 카메라를 to(방향·기울기·거리·보는 점)까지 부드럽게 옮긴다. 방향은 가까운 쪽으로 돈다. 동작 줄이기에서는 바로 옮긴다(돌 것이 없으니 방향은 to의 값 그대로다).
  // 처음 보기로 가는 길(home)은 다 가면 처음 보기의 값 그대로 놓는다(tick). 섞어서 얻은 끝 값은 끝자리가 다를 수 있고, 가까운 쪽으로 도느라 방향이 한 바퀴의 배수만큼 다를 수 있다.
  // 먼 길은 천천히 떠나 천천히 멈춘다. 단추나 키의 한 걸음(quick)은 누르자마자 움직이기 시작한다.
  function glide(to, seconds = GLIDE_SECONDS, quick = false) {
    const turn = to.az - camera.az, az = camera.az + turn - 2 * Math.PI * Math.round(turn / (2 * Math.PI));
    const goal = { az, pol: to.pol, dist: to.dist, target: [...to.target] };
    if (reduced()) { Object.assign(camera, goal, { az: to.az }); tween = null; dirty = true; return; }
    tween = { t: 0, seconds, quick, home: to === home, from: { az: camera.az, pol: camera.pol, dist: camera.dist, target: [...camera.target] }, to: goal };
  }
  // 가는 길의 얼마를 왔는가(0~1).
  const eased = ({ t, quick }) => quick ? 1 - Math.pow(1 - t, 3) : t * t * (3 - 2 * t);
  function introPose(k) { Object.assign(camera, { az: home.az - INTRO_TURN * (1 - k), pol: home.pol, dist: home.dist * (1 + INTRO_PULL * (1 - k)), target: [...home.target] }); dirty = true; }
  // again이 참이면 크기가 그대로인지 먼저 본다. 졸업 요건 진단이나 채팅에서 돌아오면 지도는 문서에서 빠졌다가 같은 크기로 다시 붙는다.
  // 그때 말풍선을 다시 재고 앉히면 느린 기기에서 0.1초쯤 걸려, 화면이 바뀌는 움직임이 멈춘다. 말풍선은 그대로 두고 지도 그림만 한 장 다시 그린다.
  // CPU로 그린 그림은 빠져 있던 동안에도 남아 있어 다시 그리지 않는다.
  function resize(again = false) {
    const rect = canvas.getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) return false; // 채팅 화면으로 바뀌어 문서에서 빠졌거나 숨은 동안
    const ratio = Math.min(window.devicePixelRatio || 1, frugal ? 1 : 2), same = rect.width === cssW && rect.height === cssH;
    cssW = rect.width; cssH = rect.height;
    const w = Math.round(cssW * ratio), h = Math.round(cssH * ratio);
    if (again && scene && same && (!gl || (canvas.width === w && canvas.height === h))) { repaint = Boolean(gl); return true; }
    if (gl && (canvas.width !== w || canvas.height !== h)) { canvas.width = w; canvas.height = h; }
    if (!scene) return true;
    // 처음 보기에 서 있던 지도는 새 크기의 처음 보기로 다시 맞춘다. 돌리거나 확대해 둔 지도는 보던 시점을 지킨다.
    // 서 있었는지는 카메라 값으로 가린다(homing). 끌지 않고 누르기만 했거나 돌아오는 길에 키를 누른 지도도 처음 보기에 서 있는 지도다.
    const rested = homing();
    fitHome();
    // 처음 보기로 가던 길이면 새 크기의 처음 보기로 마저 간다. 처음 보기에서 지도 크기에 따라 달라지는 것은 거리뿐이다.
    if (intro) introPose(1 - Math.pow(1 - intro.t, 3)); else if (tween?.home) tween.to.dist = home.dist; else if (rested) goHome();
    else {
      // 지도가 넓어지면 물러날 수 있는 끝이 가까워진다. 그 끝까지 당겨 놓는다. 그러지 않으면 흐려진 축소 단추를 눌렀을 때 지도가 거꾸로 커진다.
      const most = home.dist * FARTHEST;
      camera.dist = Math.min(camera.dist, most);
      if (tween) tween.to.dist = Math.min(tween.to.dist, most);
    }
    labelsStale = true; anew = true; dirty = true;
    return true;
  }

  // ----- 한 장 그리기 -----
  function bind(spec) {
    for (let i = 0; i < 5; i++) gl.disableVertexAttribArray(i);
    for (const [location, buf, size, stride, offset] of spec) {
      if (location < 0) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.enableVertexAttribArray(location); gl.vertexAttribPointer(location, size, gl.FLOAT, false, stride, offset);
    }
  }
  // 창 한 칸이 화면에서 몇 화소인지에 따라 창을 켠다(0~1). 멀리서는 어른거리기만 하므로 그리지 않고, 가까이 갈수록 또렷해진다.
  // height는 그림의 세로 화소 수다.
  const windowsSeen = height => {
    const bayPx = BAY * height / (2 * camera.dist * Math.tan(FOV / 2));
    return clamp((bayPx - WINDOWS_FROM) / (WINDOWS_FULL - WINDOWS_FROM), 0, 1);
  };
  function render(now) {
    mvp = matrix();
    if (soft) renderSoft(); else renderGl();
    layoutLabels(now);
  }
  function renderGl() {
    const { terrain, solid, TP, SP, buffer, texture } = glParts;
    gl.viewport(0, 0, canvas.width, canvas.height);
    const clear = rgb(THEMES[theme].clear);
    gl.clearColor(clear[0], clear[1], clear[2], 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE);

    gl.useProgram(terrain);
    bind([[TP.a.a_pos, buffer.tPos, 3, 0, 0], [TP.a.a_nrm, buffer.tNrm, 3, 0, 0], [TP.a.a_uv, buffer.tUv, 2, 0, 0]]);
    gl.uniformMatrix4fv(TP.u.u_mvp, false, mvp); gl.uniform3fv(TP.u.u_light, LIGHT); gl.uniform1f(TP.u.u_ambient, AMBIENT); gl.uniform1f(TP.u.u_norm, NORM);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, texture); gl.uniform1i(TP.u.u_tex, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffer.tIdx);
    gl.drawElements(gl.TRIANGLES, scene.terrain.idx.length, gl.UNSIGNED_SHORT, 0);

    gl.useProgram(solid);
    gl.uniformMatrix4fv(SP.u.u_mvp, false, mvp); gl.uniform3fv(SP.u.u_light, LIGHT); gl.uniform1f(SP.u.u_ambient, AMBIENT); gl.uniform1f(SP.u.u_norm, NORM);
    gl.uniform1f(SP.u.u_sel, selected < 0 ? -99 : selected); gl.uniform3fv(SP.u.u_selCol, rgb(THEMES[theme].sel));
    gl.uniform1f(SP.u.u_hover, hover < 0 || hover === selected ? -99 : hover);
    gl.uniform1f(SP.u.u_win, windowsSeen(canvas.height));
    gl.uniform3fv(SP.u.u_glass, rgb(THEMES[theme].glass));
    gl.uniform4fv(SP.u.u_lamp, THEMES[theme].lamp ? [...rgb(THEMES[theme].lamp), LAMP_SHARE] : [0, 0, 0, 0]);
    const layout = buf => [[SP.a.a_pos, buf, 3, 48, 0], [SP.a.a_nrm, buf, 3, 48, 12], [SP.a.a_col, buf, 3, 48, 24], [SP.a.a_id, buf, 1, 48, 36], [SP.a.a_uv, buf, 2, 48, 40]];
    bind(layout(buffer.solid));
    gl.uniform1f(SP.u.u_flat, 0);
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
    gl.drawArrays(gl.TRIANGLES, 0, scene.solid.length / 12);
    gl.disable(gl.POLYGON_OFFSET_FILL);
    bind(layout(buffer.lines));
    gl.uniform1f(SP.u.u_flat, 1);
    gl.drawArrays(gl.LINES, 0, scene.lines.length / 12);
  }
  const active = () => mode === "map" && onScreen && !contextLost && doc.hidden !== true && canvas.isConnected !== false;
  function schedule() {
    if (frame !== null || !active() || !(dirty || repaint || intro || tween || labelsMoving || restDue)) return;
    frame = window.requestAnimationFrame(tick);
  }
  function invalidate() { dirty = true; schedule(); }
  function pause() {
    if (frame !== null) window.cancelAnimationFrame?.(frame);
    frame = null; lastTime = null;
  }
  function tick(now) {
    frame = null;
    if (!active()) { lastTime = null; return; }
    const dt = lastTime === null ? 0 : clamp((now - lastTime) / 1000, 0, 0.1);
    lastTime = now;
    if (intro) {
      intro.t = Math.min(1, intro.t + dt / INTRO_SECONDS);
      introPose(1 - Math.pow(1 - intro.t, 3));
      if (intro.t >= 1) intro = null;
    }
    if (tween) {
      tween.t = Math.min(1, tween.t + dt / tween.seconds);
      const k = eased(tween), mix = (a, b) => a + (b - a) * k;
      camera.target = tween.from.target.map((v, i) => mix(v, tween.to.target[i]));
      camera.dist = mix(tween.from.dist, tween.to.dist);
      camera.az = mix(tween.from.az, tween.to.az); camera.pol = mix(tween.from.pol, tween.to.pol);
      if (tween.t >= 1) { if (tween.home) goHome(); tween = null; }
      dirty = true;
    }
    frameSeconds = dt; drawnAt = now;
    // 카메라가 멈춘 뒤에도 말풍선이 새 자리에 닿을 때까지는 말풍선만 옮긴다(지도는 다시 그리지 않는다).
    if (repaint && !dirty) renderGl();
    repaint = false;
    if (dirty) { dirty = false; markEnds(); render(now); } else if (restDue && now - movedAt >= REST) layoutLabels(now, true); else if (labelsMoving) placeLabels();
    if (intro || tween || dirty || labelsMoving || restDue) schedule(); else lastTime = null;
  }

  // ----- 건물 위 말풍선과 이름표 -----
  // 건물마다 붙일 것을 모은다. 공지가 붙은 건물이 서버가 준 순서로 먼저 오고, 그 뒤에 장소만 있는 건물이 온다.
  // spot.building은 한국어 이름(건물 열쇠)이다. 장소와 공지를 다른 언어로 받은 사이에도 같은 건물로 모인다.
  function spots() {
    const byName = new Map();
    const spot = name => {
      const building = buildingKey(name);
      return byName.get(building) ?? byName.set(building, { building, notices: [], places: [] }).get(building);
    };
    for (const pin of news?.pins ?? []) spot(pin.building).notices = pin.notices;
    for (const pin of pins ?? []) spot(pin.building).places = pin.places;
    // 식당이 있는 건물은 공지나 장소가 없어도 식단을 볼 수 있게 말풍선을 세운다.
    if (pins && menuBoard) for (const building of MENU_BUILDINGS) spot(building);
    return [...byName.values()];
  }
  // 가장 최근 공지가 올라온 건물 셋에 차례(1 · 2 · 3)를 매긴다. 건물마다 가장 새 공지로 견주고, 올린 날이 같으면 글 번호가 큰 쪽이 새 공지다.
  // 건물의 말풍선과, 그 차례를 만든 공지 한 건이 같은 차례를 갖는다(campus-map.css의 [data-fresh]). 1이 가장 진하다.
  function rankFresh(shown) {
    const number = item => Number(/(\d+)$/.exec(item.id)?.[1] ?? 0);
    const newer = (a, b) => (a.posted_on === b.posted_on ? number(b) - number(a) : a.posted_on < b.posted_on ? 1 : -1);
    const tops = shown.filter(spot => spot.notices.length).map(spot => ({ building: spot.building, item: [...spot.notices].sort(newer)[0] })).sort((a, b) => newer(a.item, b.item)).slice(0, 3);
    freshBuildings = new Map(tops.map(({ building }, i) => [building, i + 1])); freshNotices = new Map(tops.map(({ item }, i) => [item.id, i + 1]));
  }
  // 말풍선은 공지나 장소가 붙은 건물에만 뜨는 버튼이다. 이름표는 가까이 봤을 때 나머지 건물 이름을 보여 주는 글자이고 낭독기에는 숨긴다.
  // 다시 만들 때(공지가 늦게 왔거나 언어를 바꿨을 때) 같은 건물의 말풍선은 앞의 것이 서 있던 자리를 이어받는다. 새 배치에서도 그 자리면 사라졌다가 나타나지 않고,
  // 자리가 달라지면 새 자리에서 짙어진다(layoutLabels).
  // 말풍선의 줄기와 건물 위의 점은 모든 말풍선 아래의 한 층(linesBox)에 모아 둔다. 줄기가 남의 말풍선 자리를 지나더라도 글자를 가리지 않는다.
  const linesBox = make("div", "campus-map-lines");
  // 말풍선과 그 줄기를 함께 감추거나 보인다. 옅어지고 짙어지는 일은 campus-map.css가 맡는다(.off).
  const veil = (label, off) => { for (const el of [label.el, label.line]) el?.classList.toggle("off", off); };
  function buildLabels() {
    const before = new Map(labels.map(label => [label.anchor.id, label]));
    linesBox.replaceChildren();
    labelsBox.replaceChildren(linesBox);
    labels.length = 0;
    labelsFrom = pins;
    const byName = new Map(scene.anchors.map(anchor => [anchor.name, anchor]));
    // 지도 자료에 없는 건물 이름이면 말풍선을 만들지 않는다.
    const shown = spots().filter(spot => byName.has(spot.building));
    rankFresh(shown);
    // 공지가 지도에 하나라도 있으면, 장소만 있는 건물의 말풍선은 점을 테두리만 그려(quiet) 공지가 있는 건물과 구별한다.
    const noticeMap = shown.some(spot => spot.notices.length);
    const place = label => {
      const old = before.get(label.anchor.id);
      Object.assign(label, { state: "off", seat: null, shown: null, at: null, from: null, run: [0, 0], since: -Infinity, away: null, hit: null, w: 0, h: 0, z: 0 });
      if (old?.kind === label.kind && old.state === "on" && old.away === null) for (const name of ["state", "seat", "shown", "from", "run", "since"]) label[name] = old[name]; else veil(label, true);
      labelsBox.append(label.el);
      labels.push(label);
    };
    for (const pin of shown) {
      const anchor = byName.get(pin.building), el = make("button", noticeMap && !pin.notices.length ? "campus-map-bubble quiet" : "campus-map-bubble");
      el.type = "button";
      el.setAttribute("aria-expanded", "false");
      el.setAttribute("aria-controls", "campus-map-sheet");
      const rank = freshBuildings.get(pin.building);
      if (rank) el.setAttribute("data-fresh", String(rank));
      const posts = pin.notices.length ? make("span", "campus-map-bubble-news") : null;
      // 건물 안 시설 하나만 안내하는 건물은 그 시설의 이름을 둘째 줄에 적는다(공동실험실습관의 공학교육혁신센터처럼 시설 이름으로 찾는 곳).
      const only = pin.places.length === 1 && pin.places[0].category === "facility" && !pin.notices.length ? pin.places[0].name : null;
      // 식당이 있는 건물에는 「식단」 표시가 붙고, 그 표시를 누르면 식단이 먼저 열린다.
      const menuTag = hasMenu(pin.building) ? make("span", "campus-map-bubble-menu") : null;
      const words = make("span", "campus-map-bubble-words"), line = make("span", "campus-map-line"), stem = make("span", "campus-map-line-stem");
      line.append(stem, make("span", "campus-map-line-point"));
      if (rank) line.setAttribute("data-fresh", String(rank));
      linesBox.append(line);
      words.append(dataNode("span", "campus-map-bubble-name", buildingName(pin.building)), ...(only ? [dataNode("span", "campus-map-bubble-only", only)] : []));
      // 지도가 좁으면 "공지 N건" 대신 숫자(-n)만 이름 옆에 남는다.
      el.append(make("span", "campus-map-bubble-dot"), words, ...(posts ? [posts, make("span", "campus-map-bubble-n", String(pin.notices.length))] : []), ...(menuTag ? [menuTag] : []), make("span", "campus-map-bubble-star"));
      const label = { kind: "bubble", anchor, pin, el, posts, menuTag, line, stem, rank };
      el.addEventListener("click", event => {
        const view = menuTag && event?.target === menuTag ? "menu" : null;
        if (openLabel !== label) openSheet(label, view);
        else if (view && sheetView !== view) { sheetView = view; drawSheet(); }
        else closeSheet(true);
      });
      place(label);
    }
    const pinned = new Set(shown.map(spot => spot.building));
    for (const anchor of scene.anchors) {
      if (pinned.has(anchor.name) || anchor.small) continue;
      const el = dataNode("span", "campus-map-name", buildingName(anchor.name));
      el.setAttribute("aria-hidden", "true");
      place({ kind: "name", anchor, el });
    }
    anew = true;
    wordLabels(); markStars();
  }
  function wordLabels() {
    const fresh = [null, "{label}, 가장 새 공지", "{label}, 두 번째로 새 공지", "{label}, 세 번째로 새 공지"];
    for (const label of labels) {
      if (label.kind !== "bubble") continue;
      const values = { building: buildingName(label.pin.building), notices: label.pin.notices.length, count: label.pin.places.length };
      if (label.posts) label.posts.textContent = say("공지 {notices}건", values);
      let text = label.posts ? (values.count ? say("{building}, 공지 {notices}건, 장소 안내 {count}곳", values) : say("{building}, 공지 {notices}건", values)) : values.count ? say("{building}, 장소 안내 {count}곳", values) : values.building;
      if (label.menuTag) { label.menuTag.textContent = say("식단"); text = say("{label}, 식단", { label: text }); }
      label.el.setAttribute("aria-label", label.rank ? say(fresh[label.rank], { label: text }) : text);
    }
    labelsStale = true;
  }
  function measureLabels() {
    // 지도 자리가 좁으면 말풍선의 글을 줄인다(campus-map.css의 .short). 이름은 줄이지 않는다.
    labelsBox.classList.toggle("short", cssW < SHORT_BELOW);
    for (const label of labels) { label.w = label.el.offsetWidth; label.h = label.el.offsetHeight; }
    // 말풍선이 덮으면 안 되는 자리: 확대·축소 버튼 묶음, 떠 있는 알림 줄, 지도 위에 열린 건물 안내 판.
    const base = stage.getBoundingClientRect();
    const boxOf = node => {
      const rect = node.getBoundingClientRect(), box = [rect.left - base.left, rect.top - base.top, rect.width, rect.height];
      return !node.hidden && box[2] > 0 && box[3] > 0 && box[1] < cssH ? box : null;
    };
    covered = boxOf(sheet);
    // 안내 판은 왼쪽에서 밀려 들어온다(campus-map.css). 막 열려 아직 왼쪽에 있는 판으로 재면 다 들어온 판 밑에 말풍선 끝이 앉는다. 다 들어온 자리(offsetLeft)로 잰다.
    if (covered) covered[0] = sheet.offsetLeft - stage.offsetLeft;
    obstacles = [boxOf(controls), boxOf(notice), covered].filter(Boolean);
    labelsStale = false; homeSpots = null; seatedAt = -Infinity;
  }
  // 말풍선은 건물 위의 점에서 가는 줄기로 이어지고, 어느 때나 이름을 다 보인다. 어디에 앉을지는 campus-map-seats.js가 고른다.
  // 고른 자리(seat)는 점에서 말풍선 한가운데까지의 거리다. 카메라가 움직이면 점이 움직이고 말풍선은 그 거리만큼 떨어져 함께 간다.
  // 그래서 지도를 돌려도 말풍선은 제 건물에 붙어 다니고, 서로 겹친 것만 천천히 비켜 앉는다(저장소 소유자 요청, 2026-12-27:
  // 휙휙 지나가지 않게, 숫자만 남지 않게, 사이를 더 멀리). 휴대전화처럼 좁은 지도에서는 말풍선이 화면에 서 있다(holding).
  const PLANS = {
    // 처음 보기의 배치. 한 번 골라 두고 쓰므로 여러 번 골라 본다. 지나온 길을 보지 않아 늘 같은 배치가 나온다.
    home: { gap: 1, tries: 60, most: 120, calm: 0, reach: 0, way: 0 },
    // 지도가 움직이는 동안. 지금 자리를 지키고 겹칠 것만 가까운 자리로 비킨다.
    moving: { gap: 0.6, tries: 4, most: 4, calm: 7, reach: 110, way: 25 },
    // 지도가 멈춘 뒤 한 번. 간격을 고르고 멀리 밀려난 말풍선을 제 건물 가까이로 데려온다.
    rest: { gap: 1, tries: 12, most: 60, calm: 0.6, reach: 0, way: 12 },
  };
  function arrange(items, plan) {
    const bubbles = items.filter(item => item.inView && item.label.kind === "bubble"), ahead = plan === PLANS.moving ? AHEAD : 0;
    // 점이 곧 가 있을 자리를 보고 앉힌다. held는 화면에 서 있는 말풍선(holding)에게 그동안 점이 옮겨 갈 거리다. 그만큼 빼고 더해 화면의 자리로 맞춘다.
    const spots = bubbles.map(({ label, x, y }) => {
      const at = [clamp(x + label.run[0] * ahead, 0, cssW), clamp(y + label.run[1] * ahead, 0, cssH)], held = holding() ? [at[0] - x, at[1] - y] : [0, 0];
      return { x: at[0], y: at[1], w: label.w, h: label.h, now: plan.calm && label.seat && label.away === null ? { dx: label.seat.dx - held[0], dy: label.seat.dy - held[1] } : null, held };
    });
    const found = seatBubbles(spots, { w: cssW, h: cssH, edge: [EDGE, EDGE, EDGE, EDGE_BELOW], blocks: obstacles }, { ...plan, gap: (cssW < SHORT_BELOW ? GAP_SHORT : GAP) * plan.gap })
      .map(({ dx, dy }, i) => ({ dx: dx + spots[i].held[0], dy: dy + spots[i].held[1] }));
    const chosen = new Map(bubbles.map(({ label }, i) => [label, found[i]]));
    const boxes = bubbles.map(({ label, x, y }, i) => [x + found[i].dx - label.w / 2, y + found[i].dy - label.h / 2, label.w, label.h]);
    // 건물 안내 판이 지도 위에 열려 자리가 모자랄 때가 있다. 판 말고는 앉을 데가 없는 말풍선은 세우지 않는다. 판에 가려 보이지 않는 단추에 초점이 가면 안 된다.
    // 멈춘 지도에서는 먼저 고른 말풍선에 겹친 말풍선도 세우지 않는다. 겹치면 둘 다 읽기 어렵다. 판을 닫으면 모두 다시 나온다.
    if (covered) {
      const kept = [covered];
      boxes.forEach((box, i) => {
        if (kept.some(other => box[0] < other[0] + other[2] && box[0] + box[2] > other[0] && box[1] < other[1] + other[3] && box[1] + box[3] > other[1])) chosen.delete(bubbles[i].label);
        else if (plan !== PLANS.moving) kept.push(box);
      });
    }
    if (plan === PLANS.home || !(camera.dist < home.dist * 0.72)) return chosen;
    // 가까이 봤을 때의 이름표는 말풍선이 자리를 잡은 뒤 남는 곳에만 놓는다.
    const taken = [...obstacles, ...boxes.filter((_, i) => chosen.has(bubbles[i].label))];
    for (const { label, x, y, inView } of items) {
      if (label.kind !== "name" || !inView) continue;
      const rect = [x - label.w / 2, y - label.h / 2, label.w, label.h];
      if (rect[0] < EDGE || rect[0] + rect[2] > cssW - EDGE || rect[1] < EDGE || rect[1] + rect[3] > cssH - EDGE_BELOW) continue;
      if (taken.some(p => rect[0] < p[0] + p[2] + 4 && rect[0] + rect[2] + 4 > p[0] && rect[1] < p[1] + p[3] + 4 && rect[1] + rect[3] + 4 > p[1])) continue;
      chosen.set(label, { dx: 0, dy: 0 }); taken.push(rect);
    }
    return chosen;
  }
  // now는 그리는 장의 시각(ms)이다. rest가 참이면 지도가 멈춘 뒤 한 번 고르게 다시 앉히는 때다.
  function layoutLabels(now, rest = false) {
    if (labelsStale) measureLabels();
    // 자리를 고르는 순서: 고른 건물, 최근 공지가 있는 건물, 공지가 많은 건물, 장소가 많은 건물, 가까운 건물.
    const posts = label => label.pin?.notices.length ?? 0, places = label => label.pin?.places.length ?? 0, rank = label => label.rank ?? 9;
    const seen = view => labels.map(label => {
      const c = toClip(view, ...label.anchor.pos);
      const x = (c[0] / c[3] * 0.5 + 0.5) * cssW, y = (1 - (c[1] / c[3] * 0.5 + 0.5)) * cssH;
      return { label, depth: c[3], x, y, inView: c[3] > 0 && x > 8 && x < cssW - 8 && y > 8 && y < cssH + 24 };
    }).sort((p, q) => (q.label.anchor.id === selected) - (p.label.anchor.id === selected) || rank(p.label) - rank(q.label) || posts(q.label) - posts(p.label) || places(q.label) - places(p.label) || p.depth - q.depth);
    // 처음 보기에 서 있거나 그리로 가는 동안에는 처음 보기에서 고른 배치(homeSpots)를 그대로 쓴다. 그 배치는 처음 보기의 화면(크기·말풍선·가리는 것)만으로
    // 정해지므로, 어떻게 돌리다 돌아왔는지·처음에 돌았는지·공지가 언제 왔는지와 상관없이 처음 보기의 말풍선은 늘 같은 자리에 선다.
    // 가는 동안 말풍선은 건물을 따라가며 그 자리로 미끄러져, 카메라가 설 때에는 제자리에 거의 닿아 있고 곧 멈춘다(가는 길의 화면에서 자리를 다시 고르지 않는다).
    const items = seen(mvp), blend = 1 - Math.exp(-frameSeconds / 0.08);
    // run은 건물 위의 점이 화면에서 움직이는 빠르기(px/초)다. 몇 장에 걸쳐 고르게 잰다. 쉬었다가 다시 그리는 첫 장에서는 0부터 잰다.
    for (const { label, x, y } of items) {
      const [px, py] = label.from ?? [x, y];
      if (frameSeconds > 0 && label.from) label.run = [x - px, y - py].map((v, i) => label.run[i] + (v / frameSeconds - label.run[i]) * blend); else label.run = [0, 0];
      // 자리는 점에서 잰 거리라서, 점이 옮겨 간 만큼 되돌려 놓으면 말풍선은 화면에 그대로 서 있다.
      if (holding() && label.kind === "bubble") {
        if (label.seat) label.seat = { dx: label.seat.dx + px - x, dy: label.seat.dy + py - y };
        if (label.shown) { label.shown.dx += px - x; label.shown.dy += py - y; }
      }
      label.from = [x, y];
    }
    const fresh = anew, stood = fresh ? new Map(labels.map(label => [label, label.seat])) : null;
    anew = false;
    if (homing()) {
      if (!homeSpots) { const atHome = seen(matrix(home)), chosen = arrange(atHome, PLANS.home); homeSpots = new Map(atHome.filter(({ label }) => chosen.has(label)).map(({ label, x, y }) => [label, { x, y, ...chosen.get(label) }])); }
      // 화면에 서 있는 말풍선은 처음 보기에서 설 화면의 자리로 바로 간다.
      for (const { label, x, y } of items) { const spot = homeSpots.get(label); label.seat = !spot ? null : holding() ? { dx: spot.x + spot.dx - x, dy: spot.y + spot.dy - y } : spot; }
      restDue = false;
    } else {
      for (const { label, inView } of items) if (!inView) label.seat = null;
      // 동작 줄이기에서 단추나 키로 움직인 지도는 한 장 만에 새 시점에 선다. 그때는 멈춘 지도의 자리를 바로 고른다(두 번 옮겨 앉지 않게).
      const stopped = rest || fresh || (reduced() && !pointers.size);
      // 새로 화면에 들어온 말풍선은 기다리지 않고 자리를 준다.
      if (stopped || now - seatedAt >= RESEAT || items.some(({ label, inView }) => inView && label.kind === "bubble" && !label.seat)) {
        const chosen = arrange(items, stopped ? PLANS.rest : PLANS.moving);
        for (const label of labels) label.seat = chosen.get(label) ?? null;
        seatedAt = now;
      }
      restDue = !stopped;
    }
    if (!rest) movedAt = now;
    // 배치가 통째로 바뀌면(공지가 늦게 왔거나, 언어를 바꿨거나, 휴대전화를 돌린 때) 말풍선이 한꺼번에 새 자리를 받는다. 모두 그리로 미끄러지면 서로 지나가다
    // 겹치고 길을 막으므로, 제자리를 지키는 말풍선만 그대로 두고 나머지는 새 자리에서 짙어진다. 아직 짙어지던 말풍선은 처음부터 다시 짙어진다.
    for (const [label, was] of stood ?? []) if (label.state === "on" && was && label.seat && (Math.hypot(label.seat.dx - was.dx, label.seat.dy - was.dy) > STAY || now - label.since < FADE_IN)) {
      label.shown = null; label.since = now;
      if (!reduced()) for (const el of [label.el, label.line]) el?.animate?.([{ opacity: 0 }, { opacity: 1 }], { duration: FADE_IN, easing: "ease" });
    }
    for (const { label, x, y, inView } of items) {
      const seat = inView ? label.seat : null, state = seat ? "on" : "off";
      // 숨어 있다가 나타나는 말풍선은 미끄러지지 않고 제자리에서 나타난다.
      if (label.state === "off") label.shown = null;
      if (state !== label.state) { veil(label, state === "off"); Object.assign(label, { state, since: now, away: null, hit: null }); }
      label.at = seat ? { x, y, w: label.w, h: label.h, dx: seat.dx, dy: seat.dy } : null;
      if (label.kind === "bubble") label.el.classList.toggle("selected", label.anchor.id === selected);
    }
    // 돌리는 동안 잠깐 겹치면 앞 건물의 말풍선이 위에 온다.
    items.filter(item => item.label.kind === "bubble").sort((p, q) => q.depth - p.depth).forEach(({ label }, i) => {
      if (label.z !== i + 1) { label.z = i + 1; label.el.style.setProperty(`--map-z`, String(label.z)); }
    });
    placeLabels(fresh);
  }
  // 옮겨 가는 말풍선끼리 가까워지면 서로 밀어낸다. 두 말풍선이 자리에 앉았을 때의 틈보다 넓게는 밀지 않으므로, 제자리에 앉은 말풍선은 밀리지 않는다.
  // 지도가 멈추면 미는 힘이 차츰 풀려, 서로 길을 막고 있던 말풍선도 끝내 제자리에 닿는다.
  function pushApart(moved, dt, strength) {
    const part = strength * (1 - Math.exp(-LABEL_PUSH * dt)) / 2;
    for (let turn = 0; turn < 2; turn++) for (let i = 0; i < moved.length; i++) for (let j = i + 1; j < moved.length; j++) {
      const a = moved[i], b = moved[j], w = (a.at.w + b.at.w) / 2, h = (a.at.h + b.at.h) / 2;
      const between = (p, q) => [a.at.x + p.dx - b.at.x - q.dx, a.at.y + p.dy - b.at.y - q.dy];
      const [sx, sy] = between(a.at, b.at), room = clamp(Math.max(Math.abs(sx) - w, Math.abs(sy) - h), 0, LABEL_ROOM);
      const [x, y] = between(a.shown, b.shown), ox = w + room - Math.abs(x), oy = h + room - Math.abs(y);
      if (ox <= 0 || oy <= 0) continue;
      // 좌우로 자리를 맞바꾸는 둘은 위아래로, 위아래로 맞바꾸는 둘은 옆으로 비켜 지나간다. 그 밖에는 덜 겹친 쪽으로 비킨다. 둘이 반씩 움직인다.
      const across = x * sx < 0 && Math.abs(sx) > w / 2, along = y * sy < 0 && Math.abs(sy) > h / 2, upright = across === along ? oy <= ox : across;
      const [d, by] = upright ? ["dy", (y < 0 ? -oy : oy) * part] : ["dx", (x < 0 ? -ox : ox) * part];
      a.shown[d] += by; b.shown[d] -= by;
    }
  }
  // 밀어내도 겹치는 둘 가운데 제자리까지 더 남은 쪽이 비킨다. 옅어져 사라졌다가, 제자리가 비면 거기서 짙어진다. 고른 건물의 말풍선과, 초점이나 마우스가 올라가 있는 말풍선은 비키지 않는다.
  // 앉을 자리부터 겹치는 둘(건물이 한데 몰린 아주 좁은 지도)은 지도가 멈추면 겹친 채 보인다. 이름이 없는 것보다 낫다.
  function giveWay(bubbles) {
    const resting = !restDue && drawnAt - movedAt >= REST, boxAt = ({ at }, { dx, dy }) => [...tucked(at.x + dx - at.w / 2, at.y + dy - at.h / 2, at.w, at.h), at.w, at.h];
    // 두 네모가 겹친 깊이(px). 겹치지 않으면 0보다 작다.
    const depth = (a, b) => Math.min(a[0] + a[2] - b[0], b[0] + b[2] - a[0], a[1] + a[3] - b[1], b[1] + b[3] - a[1]);
    const stays = label => label.anchor.id === selected || label.el === doc.activeElement || label.el.matches?.(":hover"), left = ({ at, shown }) => Math.hypot(shown.dx - at.dx, shown.dy - at.dy);
    const seats = new Map(bubbles.map(label => [label, boxAt(label, label.at)])), settled = (a, b) => resting && depth(seats.get(a), seats.get(b)) > 0;
    const out = bubbles.filter(label => label.away !== null), seen = bubbles.filter(label => label.away === null), hit = new Set();
    seen.forEach((a, i) => seen.slice(i + 1).forEach(b => {
      if (a.away !== null || b.away !== null) return;
      const deep = depth(boxAt(a, a.shown), boxAt(b, b.shown));
      if (deep <= 2 || settled(a, b) || (stays(a) && stays(b))) return;
      const one = stays(a) ? b : stays(b) || left(a) > left(b) + 1 ? a : b;
      hit.add(one); one.hit ??= drawnAt;
      if (deep > YIELD_DEEP || drawnAt - one.hit >= YIELD_AFTER) { one.away = drawnAt; veil(one, true); }
    }));
    for (const label of seen) if (!hit.has(label)) label.hit = null;
    for (const label of out) {
      if (drawnAt - label.away < AWAY && label.anchor.id !== selected) continue;
      Object.assign(label.shown, { dx: label.at.dx, dy: label.at.dy, vx: 0, vy: 0 });
      if (stays(label) || seen.every(other => other.away !== null || depth(seats.get(label), boxAt(other, other.shown)) <= 0 || settled(label, other))) { Object.assign(label, { away: null, hit: null, since: drawnAt }); veil(label, false); seen.push(label); }
    }
    if (bubbles.some(label => label.away !== null)) labelsMoving = true;
  }
  // 말풍선을 가야 할 자리 쪽으로 한 걸음 옮긴다. 천천히 떠나 천천히 멈춰서(임계 감쇠 스프링) 눈으로 따라갈 수 있다. 가던 길에 자리가 또 바뀌어도
  // 빠르기가 이어진다. 줄기는 건물 위의 점에서 말풍선 가장자리까지 긋는다. 말풍선이 옆으로 비켜 앉으면 줄기는 비스듬하다.
  // 자리는 CSS 변수로만 넘긴다(--map-x, --map-y, --map-w, --map-a). 모양은 campus-map.css가 정한다.
  // fresh가 참이면 배치가 통째로 바뀐 장이다. 지도가 도는 도중에는 제자리끼리도 닿을 수 있으므로, 새로 나타나는 말풍선은 처음부터 떼어 놓고 시작한다.
  function placeLabels(fresh = false) {
    const put = (node, values) => { for (const [name, value] of Object.entries(values)) node.style.setProperty(`--map-${name}`, `${value.toFixed(1)}px`); };
    // 쉬다가 다시 그리는 첫 장은 지난 시간을 모른다. 그때는 한 장(1/60초)만큼만 옮긴다.
    const dt = frameSeconds > 0 ? frameSeconds : 1 / 60, fade = Math.exp(-LABEL_SPEED * dt), still = reduced();
    labelsMoving = false;
    const placed = labels.filter(label => label.at), bubbles = placed.filter(label => label.kind === "bubble"), seen = bubbles.filter(label => label.away === null);
    for (const label of placed) label.shown ??= { dx: label.at.dx, dy: label.at.dy, vx: 0, vy: 0 };
    if (fresh && !still) for (let turn = 0; turn < 4; turn++) pushApart(seen, 1, 1);
    for (const label of placed) {
      const { at, shown } = label;
      label.was = [shown.dx, shown.dy];
      if (label.away === null) for (const [d, v] of [["dx", "vx"], ["dy", "vy"]]) {
        const gap = shown[d] - at[d], push = (shown[v] + LABEL_SPEED * gap) * dt;
        shown[d] = at[d] + (gap + push) * fade; shown[v] = (shown[v] - LABEL_SPEED * push) * fade;
      }
    }
    const strength = clamp((PUSH_HOLD + PUSH_FADE - (drawnAt - movedAt)) / PUSH_FADE, 0, 1);
    if (!still && strength > 0) pushApart(seen, dt, strength);
    for (const label of placed) {
      if (label.away !== null && !still) continue;
      const { at, shown, was } = label, step = Math.hypot(shown.dx - was[0], shown.dy - was[1]), cut = step > LABEL_TOP * dt ? LABEL_TOP * dt / step : 1;
      if (cut < 1) Object.assign(shown, { dx: was[0] + (shown.dx - was[0]) * cut, dy: was[1] + (shown.dy - was[1]) * cut, vx: shown.vx * cut, vy: shown.vy * cut });
      if (still || (Math.hypot(shown.dx - at.dx, shown.dy - at.dy) < 0.3 && Math.hypot(shown.vx, shown.vy) < 4)) Object.assign(shown, { dx: at.dx, dy: at.dy, vx: 0, vy: 0 }); else labelsMoving = true;
    }
    if (!still) giveWay(bubbles); else for (const label of bubbles) if (label.away !== null) { Object.assign(label, { away: null, hit: null }); veil(label, false); }
    for (const label of placed) {
      const { at, shown } = label;
      // 말풍선은 건물을 따라가며 새 자리로 미끄러진다. 그 도중에(처음 보기로 가는 길이든 손으로 돌리는 동안이든) 지도 가장자리를 넘으면 가장자리 안쪽에 붙여 그려, 잘려 보이지 않게 한다.
      const [left, top] = tucked(at.x + shown.dx - at.w / 2, at.y + shown.dy - at.h / 2, at.w, at.h);
      put(label.el, { x: left, y: top });
      if (label.kind !== "bubble") continue;
      const [px, py] = bubbleStemEnd(at.x, at.y, left, top, at.w, at.h);
      put(label.line, { x: at.x, y: at.y });
      put(label.stem, { w: Math.hypot(px - at.x, py - at.y) });
      label.stem.style.setProperty(`--map-a`, `${Math.atan2(py - at.y, px - at.x).toFixed(3)}rad`);
    }
  }

  // ----- 건물 안내 (말풍선을 누르면 지도 아래에 열린다. 공지가 먼저, 그 다음이 장소 안내다) -----
  function drawSheet() {
    const { pin } = openLabel;
    const name = buildingName(pin.building);
    sheetTitle.textContent = name;
    if (koreanText(name)) sheetTitle.setAttribute("lang", "ko"); else sheetTitle.removeAttribute("lang");
    sheetBody.replaceChildren(...sheetParts(pin));
  }
  // 넓은 화면에서는 건물 안내가 지도 왼쪽 위에 판으로 뜬다(campus-map.css). 그때 판이 지도를 가린 폭을 돌려준다. 지도 아래에 놓일 때는 0이다.
  function sheetCover() {
    if (sheet.hidden) return 0;
    const box = sheet.getBoundingClientRect(), base = stage.getBoundingClientRect();
    const over = box.width > 0 && box.top < base.bottom && box.bottom > base.top && box.left < base.right && box.right > base.left;
    return over ? clamp(box.right - base.left, 0, cssW * 0.6) : 0;
  }
  function openSheet(label, view = null) {
    stopIntro();
    sheetView = view;
    openLabel?.el.setAttribute("aria-expanded", "false");
    openLabel = label; selected = label.anchor.id;
    label.el.setAttribute("aria-expanded", "true");
    drawSheet();
    sheet.hidden = false;
    labelsStale = true;
    // 고른 건물을 지도에서 판이 가리지 않은 쪽의 가운데로 가져온다. 방향과 기울기는 그대로 둔다. 동작 줄이기에서는 바로 옮긴다.
    const dist = Math.min(camera.dist, home.dist * 0.62), aside = sheetCover() / 2 * (2 * dist * Math.tan(FOV / 2) / cssH);
    glide({ az: camera.az, pol: camera.pol, dist, target: [label.anchor.pos[0] - Math.cos(camera.az) * aside, label.anchor.pos[1] - 3, label.anchor.pos[2] + Math.sin(camera.az) * aside] });
    // 제목이 초점을 받아 낭독기가 건물 이름부터 읽는다. 페이지는 스크롤하지 않는다(저장소 소유자 결정, 2026-12-10: 눌렀을 때 화면이 아래로 끌려가면 불편하다).
    sheetTitle.focus({ preventScroll: true });
    invalidate();
  }
  // 닫으면 지도가 처음 보기로 돌아간다. 열린 말풍선을 다시 눌러도, 닫기 버튼이나 Esc로 닫아도 같다(저장소 소유자 결정, 2026-12-10).
  function closeSheet(restoreFocus) {
    if (!openLabel) return;
    const label = openLabel;
    openLabel = null; selected = -1;
    label.el.setAttribute("aria-expanded", "false");
    sheet.hidden = true;
    sheetBody.replaceChildren();
    labelsStale = true;
    if (ready()) glide(home, HOME_SECONDS);
    if (restoreFocus) (label.state === "off" ? canvas : label.el).focus({ preventScroll: true });
    invalidate();
  }
  sheetClose.addEventListener("click", () => closeSheet(true));
  // Esc는 초점이 지도 묶음 안에 있고 장소 안내가 열려 있을 때만 받는다.
  root.addEventListener("keydown", event => {
    if (event.key !== "Escape" || !openLabel || event.defaultPrevented) return;
    event.preventDefault(); event.stopPropagation();
    closeSheet(true);
  });

  // ----- 글 목록 (지도를 그릴 수 없거나 지도 자료를 받지 못했을 때) -----
  // 건물 하나가 한 묶음이고, 그 안에 말풍선을 눌렀을 때와 같은 내용(공지, 장소 안내)이 놓인다. 적을 것이 없으면 자리를 숨긴다.
  function drawList() {
    rankFresh(spots());
    const groups = spots().map(spot => {
      const group = make("section", "campus-map-group");
      group.append(dataNode("h4", "campus-map-group-name", buildingName(spot.building)), ...spotParts(spot, "h5", "h6"));
      return group;
    });
    listBox.replaceChildren(...groups);
    listBox.hidden = !groups.length;
  }
  // 지도 자료를 받지 못한 것은 기기 탓이 아니다. 그때는 그렇게 적고 다시 시도 버튼을 둔다.
  function showList() {
    pause();
    closeSheet(false);
    setMode("list");
    stage.hidden = true;
    drawList();
    if (mapData) showStatus("이 기기에서는 3D 지도를 그릴 수 없어 목록으로 보여 드려요."); else showStatus("지도를 불러오지 못해 목록으로 보여 드려요.", load);
  }

  // ----- 지도 아래의 공지 줄 -----
  // 지도에서는 지도에 있는 건물의 공지만, 글 목록에서는 건물에 붙은 공지 모두를 표시한 것으로 센다. 지도에 건물이 없어
  // 말풍선을 세우지 못한 공지는 건물을 확인하지 못한 공지와 함께 아래 목록(rest)에 적어, 받은 공지가 말없이 빠지지 않게 한다.
  function newsView() {
    const onMap = mode === "map" && scene ? new Set(scene.anchors.map(anchor => anchor.name)) : null;
    const shown = [], rest = [];
    for (const pin of news?.pins ?? []) (onMap && !onMap.has(buildingKey(pin.building)) ? rest : shown).push(...pin.notices);
    rest.push(...(news?.unpinned ?? []));
    const count = list => new Set(list.map(item => item.id)).size;
    return { pinned: count(shown), total: count([...shown, ...rest]), rest };
  }
  // 공식 게시판 링크 한 줄. 앞에 놓을 글(lead)과 링크들이 한 줄에 놓이고, 좁으면 다음 줄로 넘어간다.
  function boardRow(lead, boards) {
    const row = make("p", "campus-map-news-row");
    row.append(lead);
    if (boards) row.append(...boards.map(board => outLink(dataNode("a", "source-link", board.title), board.url, say("학교 공지 게시판"))));
    else {
      // 응답을 받지 못해 게시판 목록이 없으면 index.html에 적어 둔 공식 공지 게시판 하나만 잇는다.
      const url = newsBox.getAttribute("data-board-src");
      if (schoolUrl(url)) row.append(outLink(make("a", "source-link", say("학교 공지 게시판")), url, say("학교 홈페이지")));
    }
    return row;
  }
  // 지도 아래의 접힌 묶음(즐겨찾기한 공지, 건물을 확인하지 못한 공지). 가리키면 커지면서 어느 부서의 공지가 몇 건인지 펼쳐 보이고
  // (campus-map.css), 누르면 목록이 열린다. 부서 이름은 학교가 쓴 글이라 옮기지 않는다.
  function drawer(kind, name, items, open) {
    const box = make("details", `campus-map-drawer ${kind}`), head = make("summary", "campus-map-drawer-head"), list = make("ul", "campus-map-posts");
    const writers = new Map();
    for (const { writer } of items) if (filled(writer)) writers.set(writer, (writers.get(writer) ?? 0) + 1);
    const peek = [...writers].sort((a, b) => b[1] - a[1]).slice(0, 4).map(([writer, count]) => `${writer} ${count}`).join(" · ");
    head.append(make("span", "campus-map-drawer-mark"), make("span", "campus-map-drawer-name", name), dataNode("span", "campus-map-drawer-peek", peek));
    const from = starNodes.length;
    list.append(...items.map(item => noticeItem(item, true)));
    box.append(head, list);
    box.open = open;
    return { box, head, stars: starNodes.slice(from) };
  }
  function drawNews() {
    const view = newsView();
    // 건물에 붙은 공지가 하나라도 있을 때만 「공지 지도」라고 부른다.
    title.textContent = view.pinned > 0 ? say("공지 지도") : say("캠퍼스 지도");
    if (newsState === "idle") { newsBox.replaceChildren(); newsBox.hidden = true; return; }
    // 받는 중에는 앞서 보이던 줄을 그대로 둔다(다시 시도하는 동안의 "불러오지 못했어요" 줄).
    if (newsState === "loading") return;
    // 접어 둔 목록을 펼쳐 둔 채 언어를 바꾸거나 다시 그려도 펼친 상태를 지킨다.
    const restOpen = unpinnedBox?.box.open === true, starsOpen = starredBox?.box.open === true;
    unpinnedBox = null;
    // 즐겨찾기한 공지가 지금 받은 목록에도 있으면 받은 것으로 적는다(학교가 고친 제목, 지금 화면 언어의 게시판 이름).
    const live = new Map([...(news?.pins ?? []).flatMap(pin => pin.notices), ...(news?.unpinned ?? [])].map(item => [item.id, item]));
    starredBox = stars.length ? drawer("starred", say("즐겨찾기한 공지 {count}건", { count: stars.length }), stars.map(item => live.get(item.id) ?? item), starsOpen) : null;
    if (!news || news.status === "unavailable" || view.total === 0) {
      const lead = news && news.status !== "unavailable" ? say("지금 지도에 표시할 학교 공지가 없어요.") : say("학교 공지를 불러오지 못했어요.");
      newsBox.replaceChildren(boardRow(make("span", "campus-map-news-lead", lead), news?.boards ?? null), ...(starredBox ? [starredBox.box] : []));
      newsBox.hidden = false;
      return;
    }
    const line = make("p", "campus-map-news-line"), [before, after] = say("{time} 기준").split("{time}");
    const fetched = make("time", null, `${dateLabel(news.at.date)} ${news.at.clock}`);
    fetched.setAttribute("datetime", news.at.iso);
    line.append(make("span", null, view.pinned > 0
      ? say("학교 공지 {total}건 중 {pinned}건 표시", view)
      : say("학교 공지 {total}건은 올린 부서의 건물을 확인하지 못해 지도에 표시하지 않았어요", view)),
    make("span", null, ` · ${before ?? ""}`), fetched, make("span", null, after ?? ""));
    const parts = [line];
    if (news.status === "stale") parts.push(make("p", "hint", say("학교 홈페이지에 연결하지 못해 앞서 받아 둔 목록을 보여 드려요.")));
    parts.push(boardRow(make("span", "campus-map-place-label", say("출처")), news.boards));
    if (starredBox) parts.push(starredBox.box);
    if (view.rest.length) {
      unpinnedBox = drawer("unpinned", say("건물을 확인하지 못한 공지 {count}건", { count: view.rest.length }), view.rest, restOpen);
      parts.push(unpinnedBox.box);
    }
    newsBox.replaceChildren(...parts);
    newsBox.hidden = false;
  }

  // ----- 조작 -----
  function stopIntro() { intro = null; }
  // 단추와 더하기·빼기 키의 한 걸음은 같다(ZOOM). 처음 보기에서는 두 걸음(1.25배, 1.5배) 물러날 수 있다. 전에는 단추의 한 걸음이 더 커서(1.33배)
  // 두 번째 걸음이 끝에 걸려 거의 움직이지 않았다. 그래서 단추가 고장 난 것처럼 보였다(2027-01-01). 더 멀리 물러나게 하면 말풍선이 앉을 자리가 모자라다.
  const ZOOM = 0.8, NEAREST = 140, FARTHEST = 1.5;
  const near = dist => clamp(dist, NEAREST, home.dist * FARTHEST);
  function zoom(factor) { camera.dist = near(camera.dist * factor); invalidate(); }
  // 더 다가가거나 물러날 수 없으면 그 단추를 흐리게 하고, 낭독기에도 쓸 수 없다고 알린다. 초점을 잃지 않게 disabled 대신 aria-disabled를 쓴다.
  function markEnds() {
    const dist = tween?.to.dist ?? camera.dist;
    for (const [button, reached] of [[zoomIn, dist <= NEAREST * 1.001], [zoomOut, dist >= home.dist * FARTHEST * 0.999]]) {
      const end = String(reached);
      if (button.getAttribute("aria-disabled") !== end) button.setAttribute("aria-disabled", end);
    }
  }
  // 단추·방향키·휠의 한 걸음. 건너뛰지 않고 STEP_SECONDS 동안 간다. 이어서 누르면 가던 곳에서 한 걸음 더 간다.
  // 처음 보기로 돌아가는 길에는 키와 휠을 받지 않는다(누르고 있던 키나 구르던 휠이 그 길을 끊지 않게 한다). 단추는 받는다(zoomStep).
  function step(change) {
    if (tween?.home || tween?.onward) return;
    const from = tween?.to ?? camera, to = { az: from.az, pol: from.pol, dist: from.dist, target: [...from.target] };
    change(to);
    glide(to, STEP_SECONDS, true);
    invalidate();
  }
  // 확대·축소 단추. 처음 보기로 돌아가는 길에 눌러도 버리지 않는다: 남은 시간 동안 처음 보기에서 한 걸음 더 간 곳으로 이어서 간다(onward).
  // 돌던 빠르기는 그대로 두고 닿을 거리만 바꾼다. 거리도 지금 있는 데서 이어지도록 떠난 거리를 맞춰 고친다. 남은 길이 아주 짧으면 한 걸음의 시간만큼 간다.
  // 축소는 확대의 역수다. 그래야 확대했다가 축소하면(또는 그 반대로) 보던 거리로 돌아온다. 처음 보기에서 그랬다면 다시 처음 보기다(homing).
  function zoomStep(factor) {
    if (!ready()) return;
    stopIntro();
    if (!tween?.home && !tween?.onward) { step(to => { to.dist = near(to.dist * factor); }); return; }
    const dist = near(tween.to.dist * factor);
    if (tween.seconds * (1 - tween.t) < STEP_SECONDS) glide({ ...tween.to, dist }, STEP_SECONDS, true);
    else { tween.from.dist = dist + (camera.dist - dist) / (1 - eased(tween)); tween.to.dist = dist; }
    if (tween) Object.assign(tween, { home: false, onward: true });
    invalidate();
  }
  function pan(dx, dy) {
    const s = 2 * camera.dist * Math.tan(FOV / 2) / cssH, c = camera.target, e = scene.extent;
    const right = [Math.cos(camera.az), -Math.sin(camera.az)], forward = [-Math.sin(camera.az), -Math.cos(camera.az)], depth = s / Math.max(Math.cos(camera.pol), 0.3);
    c[0] = clamp(c[0] - right[0] * dx * s + forward[0] * dy * depth, e.x0, e.x0 + e.w);
    c[2] = clamp(c[2] - right[1] * dx * s + forward[1] * dy * depth, -(e.y0 + e.h), -e.y0);
    c[1] = scene.heightAt(c[0], -c[2]);
    invalidate();
  }
  const pointers = new Map();
  const spread = () => { const [a, b] = [...pointers.values()]; return { d: Math.hypot(a.x - b.x, a.y - b.y), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; };
  const ready = () => mode === "map" && scene && home;
  // 화면의 한 점(지도 자리 기준 px)에 보이는 건물의 번호. 지붕과 벽을 마지막으로 그린 장의 화면 자리로 옮겨, 점이 그 안에 드는지 본다.
  // 여럿이 겹치면 가장 앞의 건물이다. 없으면 -1.
  function buildingAt(px, py) {
    if (!scene || !mvp) return -1;
    const seen = (x, h, z) => { const c = toClip(mvp, x, h, z); return c[3] > 0 ? [(c[0] / c[3] * 0.5 + 0.5) * cssW, (1 - (c[1] / c[3] * 0.5 + 0.5)) * cssH, c[3]] : null; };
    const inside = shape => {
      let hit = false;
      for (let i = 0, j = shape.length - 1; i < shape.length; j = i++) {
        const a = shape[i], b = shape[j];
        if ((a[1] > py) !== (b[1] > py) && px < (b[0] - a[0]) * (py - a[1]) / (b[1] - a[1]) + a[0]) hit = !hit;
      }
      return hit;
    };
    let found = -1, nearest = Infinity;
    for (const prism of scene.prisms) {
      const roof = prism.ring.map(([x, y]) => seen(x, prism.top, -y)), foot = prism.ring.map(([x, y]) => seen(x, prism.base, -y));
      if (roof.includes(null) || foot.includes(null)) continue;
      let hit = inside(roof);
      for (let i = 0; !hit && i < roof.length; i++) { const n = (i + 1) % roof.length; hit = inside([foot[i], foot[n], roof[n], roof[i]]); }
      const depth = roof.reduce((sum, point) => sum + point[2], 0) / roof.length;
      if (hit && depth < nearest) { nearest = depth; found = prism.id; }
    }
    return found;
  }
  // 건물을 직접 누르기. 말풍선이 있는 건물만 받는다. 마우스·펜을 올리면 그 건물을 옅게 강조하고 손 모양 커서를 보인다(.on-building, campus-map.css).
  // 누른 자리에서 거의 움직이지 않고 뗐을 때만 누른 것으로 치고(끌기와 구별한다), 말풍선을 누른 것과 똑같이 안내를 열거나 닫는다.
  const TAP_SLOP = 5;
  const bubbleAt = event => {
    const box = canvas.getBoundingClientRect(), id = buildingAt(event.clientX - box.left, event.clientY - box.top);
    return id < 0 ? null : labels.find(label => label.kind === "bubble" && label.anchor.id === id) ?? null;
  };
  const point = id => {
    if (id === hover) return;
    hover = id; canvas.classList.toggle("on-building", id >= 0);
    invalidate();
  };
  canvas.addEventListener("pointerdown", event => {
    if (!ready()) return;
    try { canvas.setPointerCapture?.(event.pointerId); } catch { /* 잡지 못해도 끌기는 캔버스 안에서 이어진다. */ }
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    press = pointers.size === 1 ? { id: event.pointerId, x: event.clientX, y: event.clientY, label: bubbleAt(event) } : null;
    // 스스로 움직이던 카메라(처음 도는 움직임, 처음 보기나 건물로 가던 길)를 붙잡으면 한 장을 다시 그린다. 처음 보기의 자리로 가던 말풍선이 선 화면에 맞는 자리로 옮겨 앉는다.
    if (intro || tween) invalidate();
    stopIntro(); tween = null;
  });
  canvas.addEventListener("pointermove", event => {
    const p = pointers.get(event.pointerId);
    if (!ready()) return;
    if (!p) { if (pointers.size === 0 && event.pointerType !== "touch") point(bubbleAt(event)?.anchor.id ?? -1); return; }
    if (press && Math.hypot(event.clientX - press.x, event.clientY - press.y) > TAP_SLOP) { press = null; point(-1); }
    if (pointers.size === 1) {
      const dx = event.clientX - p.x, dy = event.clientY - p.y;
      if (event.shiftKey || event.buttons === 2) pan(dx, dy);
      else {
        // 손가락이나 마우스를 민 만큼 땅이 따라오는 빠르기다. 더 빠르면 건물과 말풍선이 휙휙 지나간다.
        camera.az -= dx * 0.0045;
        // 손가락을 세로로 밀면 페이지가 스크롤된다(touch-action: pan-y). 기울이기는 마우스·펜과 방향키로 한다.
        if (event.pointerType !== "touch") camera.pol = clamp(camera.pol - dy * 0.004, POL_MIN, POL_MAX);
      }
      p.x = event.clientX; p.y = event.clientY;
    } else if (pointers.size === 2) {
      const before = spread(); p.x = event.clientX; p.y = event.clientY; const after = spread();
      if (before.d > 0 && after.d > 0) zoom(before.d / after.d);
      pan(after.x - before.x, after.y - before.y);
    }
    invalidate();
  });
  canvas.addEventListener("pointerup", event => {
    const label = press && press.id === event.pointerId ? press.label : null;
    press = null;
    if (!label || !ready() || !labels.includes(label)) return;
    if (openLabel === label) closeSheet(false); else openSheet(label);
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) canvas.addEventListener(type, event => { pointers.delete(event.pointerId); if (type !== "pointerup") press = null; });
  canvas.addEventListener("pointerleave", () => { if (pointers.size === 0) point(-1); });
  canvas.addEventListener("contextmenu", event => event.preventDefault());
  // 휠은 지도 어디에서 굴려도(말풍선과 단추 위도) 확대·축소다(저장소 소유자 요청, 2026-12-28. 전에는 말풍선 위의 휠이 페이지를 움직였다).
  // 페이지를 내리는 중에 마우스 밑으로 들어온 지도까지 휠을 받으면 페이지가 지도에 걸린다. 그래서 마우스를 지도에 직접 댄 뒤의 휠만 받는다(aim.on).
  // 페이지가 밀려서 생긴 이동은 마우스의 화면 좌표가 그대로이고, 굴리는 손에 떨린 이동은 짧다. 둘 다 댄 것으로 치지 않는다.
  // 더 다가가거나 물러날 수 없는 끝에서는, 잠깐 쉬었다가 다시 굴린 휠부터 페이지에 넘긴다. Ctrl(맥은 Command)을 누른 휠과 트랙패드 오므리기는 늘 받는다.
  const WHEEL_REST = 350, AIM_SLACK = 8;
  const aim = { on: false, x: null, y: null, moved: 0, page: -Infinity, map: -Infinity };
  const aimAt = event => {
    if (event.pointerType === "touch") return;
    const moved = aim.x === null ? 0 : Math.hypot(event.screenX - aim.x, event.screenY - aim.y);
    aim.x = event.screenX; aim.y = event.screenY;
    aim.moved = event.timeStamp - aim.page < WHEEL_REST ? 0 : aim.moved + moved;
    if (event.type === "pointerdown" || aim.moved > AIM_SLACK) aim.on = true;
  };
  for (const type of ["pointermove", "pointerdown"]) stage.addEventListener(type, aimAt);
  stage.addEventListener("pointerleave", () => { aim.on = false; aim.x = null; aim.moved = 0; });
  stage.addEventListener("wheel", event => {
    if (!ready() || !event.deltaY) return;
    if (!event.ctrlKey && !event.metaKey) {
      const dist = tween?.to?.dist ?? camera.dist, atEnd = near(dist * (event.deltaY > 0 ? 1.01 : 0.99)) === dist;
      if (!aim.on || (atEnd && event.timeStamp - aim.map > WHEEL_REST)) { aim.on = false; aim.moved = 0; aim.page = event.timeStamp; return; }
      aim.map = event.timeStamp;
    }
    event.preventDefault(); stopIntro();
    step(to => { to.dist = near(to.dist * Math.exp(event.deltaY * 0.0012)); });
  }, { passive: false });
  // 키는 캔버스가 초점을 가진 동안에만 온다. 다른 곳에 초점이 있을 때의 방향키·숫자 키는 건드리지 않는다.
  canvas.addEventListener("keydown", event => {
    if (!ready() || event.ctrlKey || event.metaKey || event.altKey) return;
    const closer = to => { to.dist = near(to.dist * ZOOM); };
    const change = {
      ArrowLeft: to => { to.az += 0.12; }, ArrowRight: to => { to.az -= 0.12; },
      ArrowUp: to => { to.pol = clamp(to.pol - 0.07, POL_MIN, POL_MAX); }, ArrowDown: to => { to.pol = clamp(to.pol + 0.07, POL_MIN, POL_MAX); },
      "+": closer, "=": closer, "-": to => { to.dist = near(to.dist / ZOOM); },
    }[event.key];
    if (!change && event.key !== "0") return;
    event.preventDefault(); stopIntro();
    if (change) step(change); else backHome();
  });
  zoomIn.addEventListener("click", () => zoomStep(ZOOM));
  zoomOut.addEventListener("click", () => zoomStep(1 / ZOOM));
  // 처음 보기 버튼과 0 키는 지도를 처음 자리로 부드럽게 되돌린다. 건물 안내가 열려 있으면 닫는다(닫으면 처음 보기로 돌아간다).
  // 되돌린 지도는 처음 보기에 서 있으므로, 창 크기가 바뀌면 그 크기의 처음 보기로 다시 맞춘다(resize).
  function backHome() {
    stopIntro();
    if (openLabel) closeSheet(false); else glide(home, HOME_SECONDS);
    invalidate();
  }
  resetView.addEventListener("click", () => { if (ready()) backHome(); });

  // ----- 시작 -----
  // CPU로 그리는 브라우저라는 표시를 남긴다. 그리기 장치를 잠깐 잃었을 때(takeOver)는 되찾을 수 있으므로 남기지 않는다. 움직임 줄이기에서는 배경이 그리기 장치를 열지 않아 표시를 남기지 못하므로 여기서도 남긴다(chat.js의 배경과 같은 표시).
  function goFrugal() { frugal = true; doc.documentElement?.setAttribute?.("data-render", "software"); }
  function startMap() {
    gl = createContext();
    if (!gl || softwareRenderer(gl)) goFrugal();
    if (!resize()) throw new Error("size");
    if (gl) try { setupGl(); paint(themeNow()); } catch { gl = null; glParts = null; }
    if (!gl) { goFrugal(); openSoft(); paint(themeNow()); }
    fitHome();
    buildLabels();
    setMode("map");
    // 지도를 그리기 전에 적어 둔 글 목록(지도와 장소를 둘 다 받지 못했을 때의 공지 목록)은 치운다.
    listBox.replaceChildren(); listBox.hidden = true;
    // 처음 한 번, 살짝 돌면서 자리를 잡는다. 동작 줄이기에서와, CPU로 그리는 브라우저에서는 바로 제자리에 놓는다.
    if (reduced() || frugal) { intro = null; goHome(); } else { intro = { t: 0 }; introPose(0); }
    invalidate();
  }
  async function loadJson(url) {
    const response = await window.fetch(url, { headers: { Accept: "application/json" }, signal: typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(30000) : undefined });
    if (!response.ok) throw new Error("status");
    return response.json();
  }
  // 연결이 잠깐 끊긴 것이면 잠시 뒤 한 번 더 받아 본다. 오래 기다리다 만 것은 다시 하지 않는다(같은 시간을 또 기다리게 된다).
  const AGAIN_AFTER = 1200, AGAIN_WITHIN = 8000;
  async function loadTwice(url, read) {
    const started = Date.now();
    try { return read(await loadJson(url)); } catch (error) {
      if (Date.now() - started > AGAIN_WITHIN) throw error;
      await new Promise(resolve => window.setTimeout(resolve, AGAIN_AFTER));
      return read(await loadJson(url));
    }
  }
  // 지도 자료와 장소를 함께 받는다. 이미 받은 쪽은 다시 받지 않는다(다시 시도는 실패한 쪽만 받는다).
  // 학교 공지도 같은 때에 받기 시작하지만 기다리지 않는다. 공지가 늦거나 실패해도 지도와 장소는 제때 보인다.
  // 글 목록에서 다시 시도하는 동안에는 목록을 그대로 두고 알림 줄만 바꾼다.
  async function load() {
    if (loading) return;
    loading = true;
    if (mode === "idle") setMode("loading");
    showStatus("지도를 불러오는 중이에요…");
    const lang = screenLang(), hadPins = pins !== null;
    const both = Promise.allSettled([
      mapData ?? loadTwice(mapSrc, readMap),
      pins ?? loadTwice(withLang(placesSrc, lang), readPins),
    ]);
    void loadNotices();
    const [mapResult, pinResult] = await both;
    if (mapResult.status === "fulfilled") { mapData = mapResult.value; learnNames(mapData); }
    if (pinResult.status === "fulfilled") { pins = pinResult.value; if (!hadPins) pinsLang = lang; }
    loading = false;
    settle();
    // 받는 사이 화면 언어를 바꿨으면 장소를 그 언어로 한 번 더 받는다.
    void followPins();
  }
  // 학교 공지를 한 번 받는다. 받지 못했으면 다음 다시 시도 때 함께 다시 받는다.
  async function loadNotices() {
    if (newsState === "loading" || newsState === "ready") return;
    newsState = "loading";
    const lang = screenLang();
    try { news = await loadTwice(withLang(noticesSrc, lang), readNotices); newsLang = lang; newsState = "ready"; } catch { news = null; newsState = "failed"; }
    // 건물에 붙일 공지가 있을 때만 말풍선과 글 목록을 다시 만든다. 없으면 지도는 받기 전 그대로다.
    if (news?.pins.length) redraw();
    drawNews();
    void followNews();
  }
  // 장소나 공지를 새로 받으면 말풍선(지도)이나 글 목록을 다시 만든다.
  function redraw() {
    if (mode === "map") relabel();
    else if (mode === "list" || mode === "failed") drawList();
  }
  // 받아 둔 장소·공지를 지금 화면 언어로 다시 받는다(#116). 이미 그 언어이거나 그 언어로 받는 중이면 하지 않는다.
  // 다시 받는 동안과 받지 못했을 때는 앞서 받은 글을 그대로 보이고, 받는 사이 언어가 또 바뀌었으면 받은 것을 버린다.
  async function followPins() {
    const lang = screenLang();
    if (!pins || loading || pinsLang === lang || pinsAsking === lang) return;
    pinsAsking = lang;
    try {
      const fresh = readPins(await loadJson(withLang(placesSrc, lang)));
      if (screenLang() !== lang) return;
      pins = fresh; pinsLang = lang;
      redraw();
      drawNews();
    } catch { /* 앞서 받은 장소를 그대로 둔다. */ } finally { if (pinsAsking === lang) pinsAsking = null; }
  }
  async function followNews() {
    const lang = screenLang();
    if (newsState !== "ready" || newsLang === lang || newsAsking === lang) return;
    newsAsking = lang;
    try {
      const fresh = readNotices(await loadJson(withLang(noticesSrc, lang)));
      if (screenLang() !== lang || newsState !== "ready") return;
      news = fresh; newsLang = lang;
      redraw();
      drawNews();
    } catch { /* 앞서 받은 공지를 그대로 둔다. */ } finally { if (newsAsking === lang) newsAsking = null; }
  }
  // 받은 것으로 무엇을 보일지 정한다. 지도를 그릴 수 있으면 지도, 못 그리면 같은 내용의 글 목록이다.
  function settle() {
    if (mode !== "map" && mapData && !mapFailed) {
      // 글 목록만 보이던 화면에서는 지도 자리가 숨어 있다. 크기를 재려면 먼저 보여야 한다.
      stage.hidden = false; setMode("loading");
      const rect = canvas.getBoundingClientRect();
      // 받는 사이 채팅 화면으로 바뀌어 지도가 문서에서 빠져 있으면, 첫 화면으로 돌아왔을 때 이어서 시작한다.
      if (!(rect.width > 0 && rect.height > 0)) { waitingForSize = true; return; }
      try { startMap(); } catch { mapFailed = true; gl = null; glParts = null; closeSoft(); scene = null; }
    } else if (mode === "map" && pins !== labelsFrom) relabel(); // 다시 시도로 장소를 새로 받았다
    waitingForSize = false;
    if (mode === "map") {
      if (pins) showStatus(null); else showStatus("장소 안내를 불러오지 못했어요.", load);
      invalidate();
    } else if (pins) showList();
    else { setMode("failed"); showStatus("지도를 불러오지 못했어요.", load); drawList(); }
    drawNews();
  }

  // 색 테마와 화면 언어가 바뀌면 다시 그린다. 테마는 chat.js가 <html data-theme>에 적는다.
  if (typeof MutationObserver === "function" && doc.documentElement) {
    new MutationObserver(() => {
      if (mode !== "map" || contextLost) return;
      const next = themeNow();
      if (next === theme) return;
      try { paint(next); invalidate(); } catch { takeOver(); }
    }).observe(doc.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  }
  // 그리던 중에 그리기 장치가 더는 말을 듣지 않으면 보던 자리 그대로 CPU로 이어 그리고, 그것도 안 되면 글 목록으로 바꾼다.
  function takeOver() {
    const again = !soft;
    pause(); contextLost = false; gl = null; glParts = null;
    try {
      if (!again) throw new Error("soft");
      frugal = true; openSoft(); paint(themeNow()); invalidate();
    } catch { showFallback(); }
  }
  function showFallback() {
    pause(); closeSoft();
    mapFailed = true; gl = null; glParts = null; scene = null;
    if (pins) showList(); else { closeSheet(false); setMode("failed"); stage.hidden = true; showStatus("지도를 불러오지 못했어요."); drawList(); }
    drawNews();
  }
  // 화면 문구와 건물 이름은 바로 바꾸고, 서버가 쓴 장소·공지 글은 그 언어로 다시 받아 온 뒤에 바꾼다.
  function reword() {
    if (statusNow) statusLine.textContent = say(statusNow.message);
    redraw();
    drawNews();
    void followPins();
    void followNews();
  }
  // 언어가 바뀌거나 장소·공지를 새로 받으면 말풍선을 새로 만들고, 열려 있던 건물 안내도 다시 쓴다.
  function relabel() {
    buildLabelsKeepingOpen();
    if (openLabel) drawSheet();
    invalidate();
  }
  // 열려 있던 건물 안내는 같은 건물의 새 말풍선에 다시 잇고, 말풍선에 있던 초점도 새 말풍선으로 옮긴다.
  function buildLabelsKeepingOpen() {
    const bubbleOf = name => (name === null ? null : labels.find(label => label.kind === "bubble" && label.pin.building === name) ?? null);
    const openName = openLabel?.pin.building ?? null;
    const focusName = labels.find(label => label.kind === "bubble" && label.el === doc.activeElement)?.pin.building ?? null;
    buildLabels();
    openLabel = bubbleOf(openName);
    if (openLabel) openLabel.el.setAttribute("aria-expanded", "true");
    else if (openName !== null) { selected = -1; sheet.hidden = true; sheetBody.replaceChildren(); }
    bubbleOf(focusName)?.el.focus();
  }
  if (typeof onLangChange === "function") onLangChange(reword);

  // 동작 줄이기를 켜는 순간: 도는 중이면 바로 제자리에 놓고, 건물로 다가가던 중이면 바로 도착시킨다.
  {
    const media = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    const changed = event => {
      if (!event.matches || mode !== "map") return;
      if (intro) { intro = null; goHome(); }
      if (tween) { if (tween.home) goHome(); else Object.assign(camera, tween.to, { target: [...tween.to.target] }); tween = null; }
      invalidate();
    };
    if (typeof media?.addEventListener === "function") media.addEventListener("change", changed);
    else media?.addListener?.(changed);
  }

  // 그리기 장치를 잃으면 멈추고, 되찾으면 다시 준비한다. 곧 되찾는 일이 많아 LOST_WAIT(ms) 동안 기다렸다가, 그래도 없으면 CPU로
  // 이어 그린다. 기다리기만 하면 빈 지도 위에 말풍선만 남는다. CPU로 그리다가 되찾으면 다시 WebGL로 그린다.
  const LOST_WAIT = 700;
  canvas.addEventListener("webglcontextlost", event => {
    event.preventDefault();
    if (soft) return;
    contextLost = true; pause();
    window.clearTimeout(lostTimer);
    lostTimer = window.setTimeout(() => { if (contextLost && mode === "map") takeOver(); }, LOST_WAIT);
  });
  canvas.addEventListener("webglcontextrestored", () => {
    contextLost = false;
    window.clearTimeout(lostTimer);
    if (mode !== "map") return;
    try { closeSoft(); gl = createContext(); frugal = softwareRenderer(gl); resize(); setupGl(); paint(themeNow()); invalidate(); } catch { takeOver(); }
  });
  // 연결이 돌아오면 받지 못한 것을 스스로 다시 받는다.
  window.addEventListener?.("online", () => { if (mode !== "idle" && (!mapData || !pins)) void load(); });

  // 보일 때만 그린다. 화면 밖으로 나가거나 탭이 가려지면 예약한 그리기를 버린다.
  doc.addEventListener?.("visibilitychange", () => { if (doc.hidden) pause(); else schedule(); });
  const resized = () => {
    if (waitingForSize) settle();
    else if (mode === "map" && resize(true)) schedule();
  };
  if (typeof ResizeObserver === "function") new ResizeObserver(resized).observe(canvas);
  else window.addEventListener?.("resize", resized);

  // 지도 묶음은 숨긴 채 시작한다(index.html). 이 스크립트가 돌아야 보인다.
  root.hidden = false;
  setMode("idle");
  drawNews(); // 제목을 지금 언어로 적는다. 공지를 받기 전이라 「캠퍼스 지도」다.
  const seen = showing => {
    onScreen = showing;
    if (!showing) { pause(); return; }
    if (mode === "idle") void load();
    else if (waitingForSize) settle();
    else schedule();
  };
  if (typeof IntersectionObserver === "function") {
    // 화면에 닿기 조금 전에 불러오기 시작한다. 여러 신호가 한꺼번에 오면 마지막 것이 지금 상태다.
    new IntersectionObserver(entries => seen(entries[entries.length - 1].isIntersecting === true), { rootMargin: "320px 0px" }).observe(root);
  } else seen(true);
})();
