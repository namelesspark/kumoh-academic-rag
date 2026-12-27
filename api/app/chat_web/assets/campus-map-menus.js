// 학생회관과 생활관 식당의 한 주 식단. 캠퍼스 지도(campus-map.js)의 건물 안내 안에 놓인다(저장소 소유자 요청, 2026-12-27:
// 학생회관의 식단 안내와 기숙사 식단 안내가 필요하고, 둘은 식단이 다르다).
// 건물마다 식당 셋이 있다. 식당 하나와 날 하나를 골라 그날의 식단만 보이고, 처음에는 오늘이다.
// 식단은 서버(GET /api/v1/campus-map/menus)가 학교 식단 쪽에서 읽어 둔 것이다. 건물 안내를 열 때 받는다.
// 음식 이름은 학교가 적은 한국어 그대로다. 보여 줄 식단이 없으면 그렇다고 적고 그 식당의 학교 식단 쪽으로 잇는다.
// campus-map.js보다 먼저 실행된다. 화면을 만드는 도구(tools)는 campus-map.js가 자기 것을 건넨다.
const MENU_BUILDINGS = ["학생회관", "생활관"];
function createMenuBoard({ doc, make, dataNode, say, outLink, safeUrl, filled, isDate, readTime, dateLabel, screenLang, withLang, loadJson }) {
  const SRC = "/api/v1/campus-map/menus";
  // 식단 쪽의 주소는 학교 누리집과 생활관 누리집만 받는다.
  const HOSTS = ["www.kumoh.ac.kr", "dorm.kumoh.ac.kr"];
  // 받아 둔 식단을 다시 묻기까지의 시간(ms). 받지 못했으면 금방 다시 묻는다.
  const KEEP = 10 * 60 * 1000, KEEP_EMPTY = 60 * 1000;
  let menus = null, menusLang = null, askedAt = -Infinity, asking = null, failed = false;
  // 건물 → 지금 화면에 있는 식단 칸, 고른 식당과 날.
  const boxes = new Map(), picks = new Map();

  // ----- 응답 확인 -----
  // 화면에 쓸 것만 꺼낸다. 모양이 다르거나 주소가 학교 것이 아니면 그 응답에서는 아무것도 그리지 않는다.
  const wrong = () => { throw new Error("format"); };
  const textOrNull = value => (value == null ? null : filled(value) ? value : wrong());
  function readDays(days) {
    if (!Array.isArray(days) || ![0, 7].includes(days.length)) wrong();
    return days.map(day => {
      if (!isDate(day?.date) || !Array.isArray(day.meals)) wrong();
      return { date: day.date, meals: day.meals.map(meal => {
        if (!filled(meal?.name) || typeof meal.closed !== "boolean" || !Array.isArray(meal.items) || !meal.items.every(filled)) wrong();
        return { name: meal.name, note: textOrNull(meal.note), closed: meal.closed, items: meal.items };
      }) };
    });
  }
  function readMenus(result) {
    if (!["live", "stale", "unavailable"].includes(result?.status) || !isDate(result.today) || !Array.isArray(result.places)) wrong();
    const at = result.fetched_at == null ? null : readTime(result.fetched_at) ?? wrong();
    const places = result.places.map(place => {
      if (!place || !["id", "building", "name", "room", "hours"].every(key => filled(place[key]))) wrong();
      const url = place.source?.url;
      if (!safeUrl(url) || !HOSTS.some(host => url.startsWith(`https://${host}/`))) wrong();
      const next = place.next_week == null ? [] : readDays(place.next_week.days);
      // read가 거짓이면 식단을 받지 못한 식당이고, 참인데 날이 없으면 학교가 그 주의 식단을 올리지 않은 식당이다.
      return { id: place.id, building: place.building, name: place.name, room: place.room, hours: place.hours, url,
        read: place.week != null, weeks: [readDays(place.days), next], pork: textOrNull(place.pork_note) };
    });
    return { status: result.status, today: result.today, at, places };
  }

  // ----- 받기 -----
  async function refresh() {
    const lang = screenLang();
    if (asking === lang || (menus && menusLang === lang && Date.now() - askedAt < (menus.status === "unavailable" ? KEEP_EMPTY : KEEP))) return;
    asking = lang; failed = false;
    if (!menus) redraw();
    try {
      const fresh = readMenus(await loadJson(withLang(SRC, lang)));
      if (asking !== lang) return;
      menus = fresh; menusLang = lang; askedAt = Date.now();
    } catch { if (asking === lang) failed = true; }
    // 받는 사이 언어가 바뀌었으면 그 언어로 받고 있는 쪽이 그린다.
    if (asking !== lang) return;
    asking = null;
    redraw();
  }
  function redraw() { for (const building of boxes.keys()) draw(building); }

  // ----- 그리기 -----
  const cooked = day => day?.meals.some(meal => meal.items.length) === true;
  // 고른 식당과 날. 아직 고르지 않았으면 오늘 음식이 있는 첫 식당의 오늘이다.
  function pickOf(building, places) {
    const pick = picks.get(building) ?? picks.set(building, { place: null, date: null }).get(building);
    const place = places.find(each => each.id === pick.place) ?? places.find(each => cooked(each.weeks[0].find(day => day.date === menus.today))) ?? places[0];
    const week = place.weeks.findIndex(days => days.some(day => day.date === pick.date));
    const days = place.weeks[Math.max(week, 0)];
    return { pick, place, week: Math.max(week, 0), days, day: days.find(day => day.date === (week < 0 ? menus.today : pick.date)) ?? days[0] ?? null };
  }
  function draw(building) {
    const box = boxes.get(building);
    // 다시 그려도 초점을 잃지 않게, 초점이 있던 단추의 이름을 적어 두었다가 같은 단추에 돌려준다. 「다시 시도」를 눌러 단추가 없어진
    // 동안에는 이름을 들고 있다가 식단이 오면 첫 단추에 준다. 그 사이 다른 곳으로 옮긴 초점은 건드리지 않는다.
    const at = doc.activeElement, held = [...box.keys].find(([, node]) => node === at)?.[0] ?? (at && at !== doc.body ? null : box.held);
    box.keys.clear();
    const places = menus?.places.filter(place => place.building === building) ?? [];
    box.node.replaceChildren(...(places.length ? board(building, places, box) : [waiting(box)]));
    const next = held ? box.keys.get(held) ?? box.keys.values().next().value : null;
    box.held = next ? null : held;
    next?.focus({ preventScroll: true });
  }
  // 받는 중이거나 받지 못했을 때의 한 줄.
  function waiting(box) {
    const line = make("p", "campus-menu-line", say(failed ? "식단을 불러오지 못했어요." : "식단을 불러오는 중이에요…"));
    line.setAttribute("role", "status");
    if (!failed) return line;
    const again = make("button", "campus-map-retry", say("다시 시도"));
    again.type = "button";
    again.addEventListener("click", () => { askedAt = -Infinity; void refresh(); });
    box.keys.set("again", again);
    line.append(again);
    return line;
  }
  // 하나를 고르는 단추 줄. 고른 단추는 aria-pressed로 알린다.
  function choices(className, label, items, box) {
    const row = make("div", className);
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", label);
    for (const { key, on, parts, name, choose, className: extra } of items) {
      const button = make("button", extra ?? null);
      button.type = "button";
      button.setAttribute("aria-pressed", String(on));
      if (name) button.setAttribute("aria-label", name);
      button.append(...parts);
      button.addEventListener("click", choose);
      box.keys.set(key, button);
      row.append(button);
    }
    return row;
  }
  function board(building, places, box) {
    const { pick, place, week, days, day } = pickOf(building, places), parts = [];
    const choose = change => () => { Object.assign(pick, change); draw(building); };
    parts.push(choices("campus-menu-places", say("식당"), places.map(each => ({
      key: each.id, on: each === place, parts: [make("span", null, each.name)], choose: choose({ place: each.id }),
    })), box));
    if (days.length) {
      if (place.weeks[1].length) {
        parts.push(choices("campus-menu-weeks", say("주"), ["이번 주", "다음 주"].map((name, i) => ({
          key: `week-${i}`, on: week === i, parts: [make("span", null, say(name))], choose: choose({ date: i ? place.weeks[1][0].date : menus.today }),
        })), box));
      }
      const names = say("월 화 수 목 금 토 일").split(" ");
      parts.push(choices("campus-menu-days", say("날짜"), days.map((each, i) => {
        const today = each.date === menus.today, name = today ? say("오늘") : names[i];
        return { key: each.date, on: each === day, className: cooked(each) ? null : "empty", choose: choose({ date: each.date }),
          name: `${dateLabel(each.date)} ${name}`, parts: [make("span", null, name), make("b", null, String(Number(each.date.slice(8))))] };
      }), box));
    }
    parts.push(mealsOf(place, day), footOf(place));
    return parts;
  }
  function mealsOf(place, day) {
    const box = make("div", "campus-menu-meals"), line = text => { box.append(make("p", "campus-menu-line", say(text))); return box; };
    if (!place.read) return line("식단을 불러오지 못했어요.");
    if (!day) return line("학교가 이번 주 식단을 올리지 않았어요.");
    if (!day.meals.length) return line("이날은 식단이 없어요.");
    for (const meal of day.meals) {
      const part = make("div", "campus-menu-meal"), head = make("p", "campus-menu-meal-name");
      head.append(make("b", null, meal.name));
      const note = [meal.closed ? say("운영하지 않아요") : null, meal.note].filter(Boolean).join(" · ");
      if (note) head.append(dataNode("span", "campus-menu-note", note));
      part.append(head);
      if (meal.items.length) {
        const list = make("ul", "campus-menu-items");
        list.append(...meal.items.map(item => dataNode("li", null, item)));
        part.append(list);
      }
      box.append(part);
    }
    if (place.pork && cooked(day)) box.append(make("p", "hint", place.pork));
    return box;
  }
  // 식당 자리와 운영 시간, 학교 식단 쪽으로 가는 링크, 식단을 읽은 시각.
  function footOf(place) {
    const foot = make("div", "campus-menu-foot");
    for (const [label, value] of [["위치", place.room], ["운영 시간", place.hours]]) {
      const line = make("p", "campus-map-place-field");
      line.append(make("span", "campus-map-place-label", say(label)), make("span", null, " · "), dataNode("span", null, value));
      foot.append(line);
    }
    const line = make("p", "hint");
    line.append(outLink(make("a", "source-link", say("학교 식단 보기")), place.url, place.name));
    if (place.read && menus.at) {
      const [before, after] = say("{time} 기준").split("{time}"), time = make("time", null, `${dateLabel(menus.at.date)} ${menus.at.clock}`);
      time.setAttribute("datetime", menus.at.iso);
      line.append(make("span", null, ` · ${before ?? ""}`), time, make("span", null, after ?? ""));
    }
    foot.append(line);
    return foot;
  }

  return {
    has: building => MENU_BUILDINGS.includes(building),
    // 건물의 식단 칸을 새로 만들고, 필요하면 식단을 받기 시작한다. 받으면 그 칸을 스스로 다시 그린다.
    part(building) {
      const node = make("div", "campus-menu");
      boxes.set(building, { node, keys: new Map(), held: null });
      draw(building);
      void refresh();
      return node;
    },
  };
}
