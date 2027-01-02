import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const asset = name => readFileSync(new URL(`../../app/chat_web/assets/${name}`, import.meta.url), "utf8");
// 화면과 같은 순서로 읽는다. 힌디어 사전(lang-hi.js)이 chat.js보다 먼저다.
const script = `${asset("lang-hi.js")}\n${asset("chat.js")}`;
const event = (audience, starts_on, ends_on = starts_on, sources = []) => ({ audience, starts_on, ends_on, sources });
const all = (node, match) => typeof node === "string" ? [] :
  [...(match(node) ? [node] : []), ...node.children.flatMap(child => all(child, match))];
const byClass = (node, name) => all(node, child => child.className === name);
const attr = (node, key) => node.attributes.get(key);
const visibleText = node => typeof node === "string" ? node :
  [node.textContent, ...node.children.map(visibleText)].join(" ");

// 화면 언어를 바꾸면 달력은 같은 주소에 ?lang=을 붙여 한 번 더 받는다(#116). responses에 그 언어의 일정을 주면 그것으로,
// 주지 않으면 처음과 같은 일정으로 답한다. 언어마다 받은 주소는 asked()로 적는다.
const CALENDAR = "/api/v1/academic-calendar/2027/1";
const asked = (...langs) => [CALENDAR, ...langs.map(lang => `${CALENDAR}?lang=${lang}`)];

async function openCalendar(events, today = "2028-02-27", responses = {}) {
  let activeElement;
  const requests = [];
  const focusCalls = [];
  class Element {
    children = [];
    attributes = new Map();
    dataset = {};
    handlers = new Map();
    textContent = "";
    value = "";
    style = { setProperty() {} };
    setAttribute(name, value) { this.attributes.set(name, String(value)); }
    removeAttribute(name) { this.attributes.delete(name); }
    addEventListener(type, handler) { this.handlers.set(type, handler); }
    querySelector() { return null; }
    querySelectorAll(tag) { return this.children.flatMap(child => all(child, node => node.tag === tag)); }
    replaceChildren(...nodes) {
      for (const child of [...this.children]) {
        if (typeof child !== "string") child.remove();
      }
      this.children = [];
      this.append(...nodes);
    }
    append(...nodes) {
      for (const node of nodes) {
        if (typeof node !== "string") node.parentNode = this;
        this.children.push(node);
      }
    }
    remove() {
      if (!this.parentNode) return;
      if (all(this, node => node === activeElement).length) activeElement = body;
      const siblings = this.parentNode.children;
      siblings.splice(siblings.indexOf(this), 1);
      this.parentNode = null;
    }
    getBoundingClientRect() { return { top: 20, bottom: 64, right: 140, width: 120, height: 44 }; }
    focus() {
      focusCalls.push(this);
      activeElement = this;
    }
    click() { this.handlers.get("click")?.({}); }
    press(key) {
      let prevented = false;
      this.handlers.get("keydown")?.({ key, preventDefault() { prevented = true; } });
      // 버튼은 기본 키 동작으로 클릭도 일으킨다.
      if (!prevented && ["Enter", " "].includes(key)) this.click();
      return prevented;
    }
  }
  const body = new Element();
  activeElement = body;
  const card = new Element();
  card.dataset.feature = "calendar";
  const panel = new Element();
  panel.dataset.panel = "calendar";
  const content = new Element();
  panel.append(content);
  panel.querySelector = selector => selector === "[data-panel-content]" ? content : null;
  const featureList = new Element();
  const elements = new Map([["#feature-cards", featureList]]);
  const context = {
    document: {
      body,
      get activeElement() { return activeElement; },
      addEventListener() {},
      querySelector(selector) {
        if (selector === "#ai-mode-button") return null;
        if (!elements.has(selector)) elements.set(selector, new Element());
        return elements.get(selector);
      },
      querySelectorAll: selector => ({ "[data-feature]": [card], "[data-panel]": [panel] })[selector] ?? [],
      createElement: tag => Object.assign(new Element(), { tag }),
      createTextNode: text => text,
    },
    window: { localStorage: { getItem: () => null, setItem() {} } },
    Date: class extends Date {
      static now() { return Date.parse(today + "T00:00:00Z"); }
    },
    fetch: async path => {
      requests.push(path);
      const [base, lang] = path.split("?lang=");
      assert.equal(base, CALENDAR);
      const answer = lang ? responses[lang] ?? { events } : { events };
      if (answer instanceof Error) throw answer;
      return { ok: true, json: async () => answer };
    },
    setTimeout() {},
    clearTimeout() {},
    AbortSignal,
    URL,
  };
  runInNewContext(script, context);
  card.click();
  await setImmediate();
  const root = content.children[0];
  assert.equal(root.className, "acal");
  const day = number => byClass(root, "acal-day").find(button =>
    byClass(button, "acal-day-number")[0].textContent === String(number));
  const tabStop = () => {
    const stops = byClass(root, "acal-day").filter(button => button.tabIndex === 0);
    assert.equal(stops.length, 1);
    return stops[0];
  };
  return {
    root, day, tabStop, requests, body, focusCalls,
    tabHeader() {
      const controls = byClass(root, "acal-header")[0].children.filter(node =>
        node.tag === "button" && !node.hidden && node.tabIndex !== -1);
      const next = controls[controls.indexOf(activeElement) + 1];
      next?.focus();
      return next;
    },
    active: () => activeElement,
    title: () => byClass(root, "acal-title")[0].textContent,
    list: () => byClass(root, "acal-day-list")[0],
    nav: direction => all(root, node => node.dataset.acalNav === direction)[0],
    toggle: all(root, node => Object.hasOwn(node.dataset, "acalViewToggle"))[0],
    language: lang => runInNewContext(`applyLang(${JSON.stringify(lang)})`, context),
    openLanguageMenu() {
      const button = elements.get("#lang-button");
      body.append(button);
      runInNewContext('openLangMenu(document.querySelector("#lang-button"))', context);
      return { button, menu: byClass(body, "choice-menu")[0] };
    },
  };
}

test("고른 달을 벗어나면 날짜 목록을 비우고 돌아오면 기존 선택을 복원한다", async () => {
  const date = "2028-03-31";
  const source = { title: "가상 출처", url: "https://example.invalid/march", checked_on: "2028-03-01" };
  const page = await openCalendar([event("가상 3월 일정", date, date, [source])], date);
  const selectedCells = () => all(page.root, node => attr(node, "aria-selected") === "true");
  const assertHidden = () => {
    assert.equal(page.list().hidden, true);
    assert.deepEqual(page.list().children, []);
    assert.deepEqual(all(page.root, node => node.tag === "a"), []);
    assert.deepEqual(selectedCells(), []);
  };
  const assertMarchSelection = () => {
    assert.equal(page.list().hidden, false);
    assert.match(visibleText(page.list()), /가상 3월 일정/);
    assert.deepEqual(all(page.list(), node => node.tag === "a").map(link => attr(link, "href")), [source.url]);
    assert.deepEqual(selectedCells().map(cell => cell.children[0]), [page.day(31)]);
  };
  const move = (key, target) => {
    assert.equal(page.tabStop().press(key), true);
    assert.equal(page.tabStop(), page.day(target));
    assert.equal(page.active(), page.day(target));
  };

  page.day(31).click();
  assertMarchSelection();
  move("PageUp", 29);
  assertHidden();

  page.toggle.focus();
  page.toggle.click();
  assert.equal(page.root.dataset.view, "list");
  for (const language of ["en", "zh", "ko"]) {
    page.language(language);
    assertHidden();
    assert.equal(page.active(), page.toggle);
  }
  page.toggle.click();
  assertHidden();
  move("PageDown", 29);
  assertMarchSelection();

  page.toggle.focus();
  page.toggle.click();
  assert.equal(page.list().hidden, true);
  assert.deepEqual(page.list().children, []);
  page.language("en");
  assert.equal(page.list().hidden, true);
  assert.deepEqual(page.list().children, []);
  page.toggle.click();
  assertMarchSelection();

  const previous = page.nav("prev");
  previous.focus();
  previous.click();
  assert.equal(page.active(), previous);
  assert.equal(page.tabStop(), page.day(29));
  assertHidden();
  move("ArrowRight", 1);
  assertMarchSelection();
  move("ArrowLeft", 29);
  assertHidden();
  const next = page.nav("next");
  next.focus();
  next.click();
  assert.equal(page.active(), next);
  assert.equal(page.tabStop(), page.day(29));
  assertMarchSelection();
  // 달 이동·보기 전환은 다시 받지 않는다. 언어를 바꿀 때만 그 언어로 받고, 앞서 보이던 언어(ko)로 돌아갈 때는 받지 않는다.
  assert.deepEqual(page.requests, asked("en", "zh", "en"));
});

test("다른 달에서 클릭·Enter·Space로 고르면 새 날짜를 기준으로 목록을 표시한다", async () => {
  const page = await openCalendar([
    event("가상 3월 일정", "2028-03-31"),
    event("가상 2월 일정", "2028-02-29"),
  ], "2028-03-31");

  for (const key of [null, "Enter", " "]) {
    page.day(31).click();
    assert.match(visibleText(page.list()), /가상 3월 일정/);
    page.tabStop().press("PageUp");
    assert.equal(page.tabStop(), page.day(29));
    assert.equal(page.active(), page.day(29));
    assert.equal(page.list().hidden, true);

    if (key === null) page.day(29).click();
    else page.day(29).press(key);
    assert.equal(page.list().hidden, false);
    assert.match(visibleText(page.list()), /가상 2월 일정/);
    assert.deepEqual(all(page.root, node => attr(node, "aria-selected") === "true")
      .map(cell => cell.children[0]), [page.day(29)]);

    page.tabStop().press("PageDown");
    assert.equal(page.tabStop(), page.day(29));
    assert.equal(page.active(), page.day(29));
    assert.equal(page.list().hidden, true);
    assert.deepEqual(page.list().children, []);
    assert.deepEqual(all(page.root, node => attr(node, "aria-selected") === "true"), []);
  }
  assert.deepEqual(page.requests, ["/api/v1/academic-calendar/2027/1"]);
});

test("겹친 기간은 주마다 빈 줄을 채우고 날짜별로 넘친 일정과 점을 그린다", async () => {
  const page = await openCalendar([
    event("가상 수강 신청·시험", "2028-02-24", "2028-02-29"),
    event("가상 시험", "2028-02-25", "2028-02-28"),
    event("가상 휴일", "2028-02-26", "2028-02-27"),
    event("가상 등록", "2028-02-27"),
    event("가상 설명회", "2028-02-29", "2028-02-29",
      [{ title: "가상 시험 출처", url: "https://example.invalid/calendar", checked_on: "2028-02-01" }]),
  ]);
  const weeks = byClass(page.root, "acal-week");
  assert.equal(attr(byClass(page.root, "acal-grid")[0], "role"), "grid");
  assert.equal(byClass(page.root, "acal-weekdays")[0].children.length, 7);
  for (const week of weeks) {
    assert.equal(attr(week, "role"), "row");
    assert.equal(byClass(week, "acal-cell").length, 7);
  }
  const bars = byClass(page.root, "acal-bar");
  assert.deepEqual(bars.filter(bar => bar.dataset.kind === "enroll").map(bar => ({ ...bar.dataset })),
    [{ col: "5", span: "3", lane: "0", kind: "enroll" }, { col: "1", span: "3", lane: "0", kind: "enroll" }]);
  assert.ok(bars.every(bar => attr(bar, "aria-hidden") === "true"));
  assert.equal(bars.find(bar => bar.dataset.kind === "neutral").dataset.lane, "1");
  assert.equal(page.day(26).dataset.more, "1");
  assert.equal(page.day(27).dataset.more, "2");
  assert.match(visibleText(page.day(27)), /\+2개/);
  assert.equal(page.day(28).dataset.more, undefined);
  assert.equal(attr(page.day(27), "aria-current"), "date");
  assert.deepEqual(byClass(page.day(27), "acal-dot").map(dot => dot.dataset.kind), ["enroll", "exam", "holiday"]);
  assert.equal(byClass(page.day(29), "acal-dot")[1].dataset.kind, "neutral");
  assert.ok(all(page.root, node => Object.hasOwn(node.dataset, "outside")).every(cell => !cell.children.length));
  page.day(29).click();
  assert.match(visibleText(page.list()), /가상 수강 신청·시험.*가상 설명회.*가상 시험 출처/);
  assert.doesNotMatch(visibleText(page.list()), /가상 휴일/);
  assert.equal(all(page.list(), node => attr(node, "href") === "https://example.invalid/calendar").length, 1);
});

test("열흘을 넘는 긴 일정은 짧은 일정 뒤에 줄을 받고, 자리가 없으면 빈 날에만 나눠 그린다", async () => {
  // 2028년 3월 둘째 주(5일 일요일 ~ 11일 토요일). 긴 신청 기간이 먼저 시작했어도 하루·며칠짜리 일정이 막대로 보인다.
  const page = await openCalendar([
    event("가상 긴 신청 기간", "2028-02-10", "2028-03-24"),
    event("가상 긴 심사 기간", "2028-03-09", "2028-03-31"),
    event("가상 개시일", "2028-03-06"),
    event("가상 개강", "2028-03-07"),
    event("가상 확인 기간", "2028-03-07", "2028-03-13"),
  ], "2028-03-05");
  const drawn = week => byClass(week, "acal-bar").map(bar => [bar.textContent, bar.dataset.col, bar.dataset.span, bar.dataset.lane]);
  const week = byClass(page.root, "acal-week").find(row => byClass(row, "acal-bar").some(bar => bar.textContent === "가상 개강"));
  // 긴 신청 기간은 한 주 내내 빈 줄이 없다. 일·월요일은 줄 1이, 수요일부터는 줄 0이 비어 두 토막으로 그린다.
  // 화요일은 두 줄이 다 차 그날만 「+1개」다. 긴 심사 기간(목 ~ 토)은 두 줄이 다 차 사흘 모두 「+1개」다.
  assert.deepEqual(drawn(week), [
    ["가상 개시일", "2", "1", "0"],
    ["가상 개강", "3", "1", "0"],
    ["가상 확인 기간", "3", "5", "1"],
    ["가상 긴 신청 기간", "1", "2", "1"],
    ["가상 긴 신청 기간", "4", "4", "0"],
  ]);
  assert.deepEqual([5, 6, 7, 8, 9, 10, 11].map(day => page.day(day).dataset.more), [undefined, undefined, "1", undefined, "1", "1", "1"]);
  // 날짜 버튼의 이름은 숨은 것까지 그날 일정을 모두 센다.
  assert.match(attr(page.day(7), "aria-label"), /일정 3건/);
  // 다음 주(12일 ~ 18일)는 줄 1이 한 주 내내 비어 먼저 시작한 긴 신청 기간이 통째로 받는다.
  // 긴 심사 기간은 확인 기간이 끝난 화요일부터 줄 0에 그리고, 일·월요일만 「+1개」다.
  const next = byClass(page.root, "acal-week").find(row => byClass(row, "acal-bar").some(bar => bar.textContent === "가상 확인 기간" && bar.dataset.col === "1"));
  assert.deepEqual(drawn(next), [
    ["가상 확인 기간", "1", "2", "0"],
    ["가상 긴 신청 기간", "1", "7", "1"],
    ["가상 긴 심사 기간", "3", "5", "0"],
  ]);
  assert.deepEqual([12, 13, 14, 15].map(day => page.day(day).dataset.more), ["1", "1", undefined, undefined]);
});

test("시작과 끝이 열흘 떨어진 일정부터 긴 일정이고, 아흐레 떨어진 일정은 짧은 일정이다", async () => {
  // 2028년 3월 둘째 주(5일 ~ 11일). 두 기간이 같은 날 시작한다. 먼저 적은 「열하루」는 1일 ~ 11일, 「열흘」은 1일 ~ 10일이다.
  const page = await openCalendar([
    event("가상 열하루 기간", "2028-03-01", "2028-03-11"),
    event("가상 열흘 기간", "2028-03-01", "2028-03-10"),
    event("가상 행사", "2028-03-07"),
  ], "2028-03-05");
  const week = byClass(page.root, "acal-week").find(row => byClass(row, "acal-bar").some(bar => bar.textContent === "가상 행사"));
  // 짧은 「열흘」(일 ~ 금)과 하루짜리 행사가 먼저 줄을 받는다. 긴 「열하루」는 먼저 적혔어도 그 뒤라, 행사가 있는 화요일을 비우고 두 토막이 된다.
  // 기준이 하루 어긋나 「열하루」도 짧은 일정이면 두 기간이 두 줄을 다 차지해 행사가 막대로 보이지 않는다.
  assert.deepEqual(byClass(week, "acal-bar").map(bar => [bar.textContent, bar.dataset.col, bar.dataset.span, bar.dataset.lane]), [
    ["가상 열흘 기간", "1", "6", "0"],
    ["가상 행사", "3", "1", "1"],
    ["가상 열하루 기간", "1", "2", "1"],
    ["가상 열하루 기간", "4", "4", "1"],
  ]);
  assert.deepEqual([5, 6, 7, 8, 9, 10, 11].map(day => page.day(day).dataset.more), [undefined, undefined, "1", undefined, undefined, undefined, undefined]);
});

test("짧은 일정도 통째로 들어갈 줄이 없으면 빈 날에만 나눠 그리고, 두 줄이 똑같이 비면 윗줄에 그린다", async () => {
  const drawn = (page, name) => {
    const week = byClass(page.root, "acal-week").find(row => byClass(row, "acal-bar").some(bar => bar.textContent === name));
    return byClass(week, "acal-bar").map(bar => [bar.textContent, bar.dataset.col, bar.dataset.span, bar.dataset.lane]);
  };
  // 2028년 3월 둘째 주(5일 ~ 11일). 짧은 일정 셋이 월요일에 함께 시작한다. 셋째(월 ~ 목)는 월·화요일에 줄이 없어 수·목요일에만 그린다.
  // 나눠 그리기가 긴 일정에만 되면 셋째가 통째로 숨어, 수요일은 막대 하나에 「+1개」, 목요일은 막대 없이 「+1개」가 된다.
  const short = await openCalendar([
    event("가상 사흘 접수", "2028-03-06", "2028-03-08"),
    event("가상 이틀 접수", "2028-03-06", "2028-03-07"),
    event("가상 나흘 접수", "2028-03-06", "2028-03-09"),
  ], "2028-03-05");
  assert.deepEqual(drawn(short, "가상 사흘 접수"), [
    ["가상 사흘 접수", "2", "3", "0"],
    ["가상 이틀 접수", "2", "2", "1"],
    ["가상 나흘 접수", "4", "2", "1"],
  ]);
  assert.deepEqual([5, 6, 7, 8, 9, 10, 11].map(day => short.day(day).dataset.more), [undefined, "1", "1", undefined, undefined, undefined, undefined]);
  // 화요일에 하루짜리 일정 둘이 두 줄을 차지한다. 긴 기간은 화요일 앞뒤로 두 줄이 똑같이 비어 있어, 두 토막 모두 윗줄(줄 0)에 그린다.
  const tie = await openCalendar([
    event("가상 한 달 기간", "2028-02-20", "2028-03-20"),
    event("가상 설명회", "2028-03-07"),
    event("가상 발표회", "2028-03-07"),
  ], "2028-03-05");
  assert.deepEqual(drawn(tie, "가상 설명회").filter(bar => bar[0] === "가상 한 달 기간"), [
    ["가상 한 달 기간", "1", "2", "0"],
    ["가상 한 달 기간", "4", "4", "0"],
  ]);
});

test("긴 일정만 있는 주에는 긴 일정이 시작한 순서대로 줄을 받는다", async () => {
  const page = await openCalendar([
    event("가상 긴 평가 기간", "2028-02-14", "2028-03-24"),
    event("가상 긴 신청 기간", "2028-02-10", "2028-03-24"),
    event("가상 긴 심사 기간", "2028-02-12", "2028-03-24"),
  ], "2028-02-20");
  const lanesOf = name => [...new Set(byClass(page.root, "acal-bar").filter(bar => bar.textContent === name).map(bar => bar.dataset.lane))];
  assert.deepEqual(lanesOf("가상 긴 신청 기간"), ["0"]);
  assert.deepEqual(lanesOf("가상 긴 심사 기간"), ["1"]);
  assert.deepEqual(lanesOf("가상 긴 평가 기간"), []);
  assert.equal(page.day(23).dataset.more, "1");
  assert.equal(page.day(13).dataset.more, undefined);
});

test("서버가 알려 준 갈래가 있으면 글의 낱말보다 먼저 그 색을 쓴다", async () => {
  const kindOf = async (audience, kind) => {
    const page = await openCalendar([{ ...event(audience, "2028-02-28"), kind }]);
    return byClass(page.root, "acal-bar")[0].dataset.kind;
  };
  // 낱말만 보면 시험·수강신청·등록 색이 될 글이다. 서버가 적은 갈래를 따른다.
  assert.equal(await kindOf("가상 시험 성적 확정", "neutral"), "neutral");
  assert.equal(await kindOf("가상 수강신청 지도", "holiday"), "holiday");
  assert.equal(await kindOf("가상 개강", "enroll"), "enroll");
  assert.equal(await kindOf("가상 시험 접수", "register"), "register");
  // 모르는 갈래나 갈래가 없는 응답(옛 서버)은 전처럼 글의 낱말로 고른다.
  assert.equal(await kindOf("가상 시험", "festival"), "exam");
  assert.equal(await kindOf("가상 시험", undefined), "exam");
  assert.equal(await kindOf("가상 시험", 3), "exam");
});

test("실제 2027학년도 1학기 일정으로 그려도 색이 있는 일정은 날마다 막대로 보이고, 「+N개」 칸에는 막대가 두 개 있다", async () => {
  // 서버 코드에 적힌 일정 줄을 그대로 읽는다(이름, 시작일, 끝나는 날, 갈래). 사본을 따로 두지 않아 일정을 고치면 이 검사도 새 일정으로 돈다.
  const source = readFileSync(new URL("../../app/services/academic_calendar.py", import.meta.url), "utf8");
  const rows = [...source.matchAll(/^ {8}_event\("([^"]+)", "(\d{4}-\d{2}-\d{2})"(?:, "(\d{4}-\d{2}-\d{2})")?(?:, (?:kind=)?"([a-z]+)")?\),$/gm)];
  assert.equal(rows.length, source.split("\n").filter(line => line.startsWith("        _event(")).length);
  assert.ok(rows.length > 40);
  const real = rows.map(([, audience, starts_on, ends_on = starts_on, kind = "neutral"]) => ({ audience, starts_on, ends_on, kind, sources: [] }));
  const page = await openCalendar(real, "2026-12-22");
  const shown = new Map(real.map(item => [item.audience, new Set()]));
  const badges = [];
  for (const month of ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06"]) {
    for (const week of byClass(page.root, "acal-week")) {
      const cells = byClass(week, "acal-cell");
      const bars = byClass(week, "acal-bar");
      cells.forEach((cell, index) => {
        const button = byClass(cell, "acal-day")[0];
        if (!button) return;
        const date = `${month}-${byClass(button, "acal-day-number")[0].textContent.padStart(2, "0")}`;
        const here = bars.filter(bar => +bar.dataset.col <= index + 1 && index + 1 < +bar.dataset.col + +bar.dataset.span);
        // 한 칸의 한 줄에는 막대가 하나뿐이다.
        assert.equal(new Set(here.map(bar => bar.dataset.lane)).size, here.length, date);
        for (const bar of here) shown.get(bar.textContent).add(date);
        const onDay = real.filter(item => item.starts_on <= date && date <= item.ends_on).length;
        // 막대와 「+N개」를 더하면 그날 일정 수다. 「+N개」가 있으면 두 줄이 다 찼다.
        assert.equal(here.length + Number(button.dataset.more ?? 0), onDay, date);
        if (button.dataset.more) {
          assert.equal(here.length, 2, date);
          badges.push(date);
        }
      });
    }
    page.nav("next").click();
  }
  const days = item => {
    const list = [];
    for (let day = Date.parse(item.starts_on); day <= Date.parse(item.ends_on); day += 86400000) list.push(new Date(day).toISOString().slice(0, 10));
    return list;
  };
  // 수강신청·시험·등록금·방학처럼 색이 있는 일정과 개강은 기간 내내 막대로 보인다.
  for (const item of real.filter(item => item.kind !== "neutral" || item.audience === "개강")) {
    assert.deepEqual([...shown.get(item.audience)].sort(), days(item), item.audience);
  }
  // 막대로 한 번도 보이지 않는 일정은 없거나 하나다(사흘 내내 다른 세 일정과 겹치는 「졸업논문 심사결과 제출」).
  assert.ok(real.filter(item => !shown.get(item.audience).size).length <= 1);
  // 「+N개」가 붙는 날은 한 학기에 서른 날을 넘지 않는다. 이 수는 그리는 규칙이 아니라 날짜로 정해진다(하루에 일정이 셋 이상인 날).
  // 일정을 더 넣어 붐비는 날이 늘면 여기서 걸린다.
  assert.ok(badges.length <= 30, String(badges.length));
});

test("힌디어 화면에서도 서버가 옮긴 대상 글로 한국어와 같은 색을 고른다", async () => {
  // 서버의 힌디어 글(services/hindi.py)에서 읽는다. 서버 글이나 화면의 낱말 하나만 바꾸면 색이 조용히 회색이 된다.
  const server = readFileSync(new URL("../../app/services/hindi.py", import.meta.url), "utf8");
  const written = korean => new RegExp(`\\n    "${korean.replace(/[()·]/g, "\\$&")}": "([^"\\n]+)",\\n`).exec(server)[1];
  const kindOf = async audience => {
    const page = await openCalendar([event(audience, "2028-02-28")]);
    page.language("hi");
    await setImmediate();
    return byClass(page.root, "acal-bar")[0].dataset.kind;
  };
  for (const [korean, kind] of [["전체 학년 수강신청 (타학부·타학년 과목)", "enroll"], ["1·4학년 수강신청", "enroll"], ["수강신청 지도", "enroll"], ["수강신청 확인·변경", "enroll"],
    ["공휴일", "holiday"], ["대체공휴일", "holiday"], ["임시공휴일", "holiday"]]) {
    assert.equal(await kindOf(korean), kind, korean);
    assert.equal(await kindOf(written(korean)), kind, written(korean));
  }
  for (const [audience, kind] of [["काल्पनिक परीक्षा", "exam"], ["काल्पनिक पंजीकरण", "register"], ["काल्पनिक बैठक", "neutral"]]) assert.equal(await kindOf(audience), kind, audience);
});

const officialCalendarSource = {
  title: "가상 학사일정 출처",
  url: "https://www.kumoh.ac.kr/ko/schedule_reg.do",
  checked_on: "2028-02-01",
};

test("공식 출처를 단 가상 일정 네 건은 막대와 점이 모두 수강신청이며 다시 조회하지 않는다", async () => {
  const otherSource = { ...officialCalendarSource, url: "https://example.invalid/calendar" };
  const page = await openCalendar([
    event("가상 수강신청 대상", "2028-02-07", "2028-02-07", [officialCalendarSource]),
    event("가상 A반", "2028-02-08", "2028-02-08", [officialCalendarSource]),
    event("가상 B반", "2028-02-09", "2028-02-09", [officialCalendarSource]),
    event("가상 C반", "2028-02-10", "2028-02-10", [otherSource, officialCalendarSource]),
  ]);
  assert.deepEqual(byClass(page.root, "acal-bar").map(bar => bar.dataset.kind),
    ["enroll", "enroll", "enroll", "enroll"]);
  for (const date of [7, 8, 9, 10]) {
    assert.deepEqual(byClass(page.day(date), "acal-dot").map(dot => dot.dataset.kind), ["enroll"], `2월 ${date}일`);
  }

  page.nav("prev").click();
  assert.equal(page.title(), "2028년 1월");
  page.nav("next").click();
  assert.equal(page.title(), "2028년 2월");
  page.toggle.click();
  assert.equal(page.root.dataset.view, "list");
  assert.deepEqual(page.requests, ["/api/v1/academic-calendar/2027/1"]);
});

test("공식 출처는 주소가 정확히 같을 때만 쓰고 대상 문구의 분류를 우선한다", async () => {
  const officialUrl = officialCalendarSource.url;
  const similarUrls = [
    officialUrl.replace("https:", "http:"),
    `${officialUrl}/`,
    `${officialUrl}?view=month`,
    officialUrl.replace("www.kumoh.ac.kr", "example.invalid"),
  ];
  const page = await openCalendar([
    ...similarUrls.map((url, index) => {
      const date = `2028-02-1${index}`;
      return event("가상 설명회", date, date, [{ ...officialCalendarSource, url }]);
    }),
    event("가상 설명회", "2028-02-14"),
    { audience: "가상 설명회", starts_on: "2028-02-15", ends_on: "2028-02-15" },
    event("가상 설명회", "2028-02-16", "2028-02-16", officialCalendarSource),
    event("가상 시험", "2028-02-17", "2028-02-17", [officialCalendarSource]),
  ]);
  for (const date of [10, 11, 12, 13, 14, 15, 16, 17]) {
    const kinds = [date === 17 ? "exam" : "neutral"];
    const day = page.day(date);
    assert.deepEqual(byClass(day, "acal-dot").map(dot => dot.dataset.kind), kinds, `2월 ${date}일 점`);

    const week = byClass(page.root, "acal-week").find(row => byClass(row, "acal-day").includes(day));
    const column = String(byClass(week, "acal-day").indexOf(day) + 1);
    const bars = byClass(week, "acal-bar").filter(bar => bar.dataset.col === column);
    assert.deepEqual(bars.map(bar => bar.dataset.kind), kinds, `2월 ${date}일 막대`);
  }
});

test("2월 27일에 겹친 가상 일정 세 건의 점·막대·초과 표시와 출처, 세 언어의 날짜 버튼 이름을 확인한다", async () => {
  const entries = [
    { title: "가상 수강신청", start: "2028-02-25", end: "2028-02-27", kind: "enroll" },
    { title: "가상 시험", start: "2028-02-26", end: "2028-02-28", kind: "exam" },
    { title: "가상 등록", start: "2028-02-27", end: "2028-02-27", kind: "register" },
  ].map(entry => ({
    ...entry,
    source: {
      title: `${entry.title} 출처`,
      url: `https://example.invalid/calendar/${entry.kind}`,
      checked_on: "2028-02-01",
    },
  }));
  const page = await openCalendar(entries.map(({ title, start, end, source }) =>
    event(title, start, end, [source])), "2028-02-26");
  const day = page.day(27);
  assert.deepEqual(byClass(day, "acal-dot").map(dot => dot.dataset.kind), ["enroll", "exam", "register"]);

  const week = byClass(page.root, "acal-week").find(row => byClass(row, "acal-day").includes(day));
  assert.deepEqual(byClass(week, "acal-bar").map(bar => ({ ...bar.dataset })), [
    { col: "1", span: "1", lane: "0", kind: "enroll" },
    { col: "1", span: "2", lane: "1", kind: "exam" },
  ]);
  assert.equal(day.dataset.more, "1");
  const badges = byClass(day, "acal-more");
  assert.deepEqual(badges.map(badge => [badge.tag, attr(badge, "aria-hidden"), badge.textContent]),
    [["span", "true", "+1개"]]);

  day.click();
  const rows = byClass(page.list(), "evidence");
  assert.deepEqual(rows.map(row => all(row, node => node.tag === "h5").map(heading => heading.textContent)),
    entries.map(({ title }) => [title]));
  const linksByRow = rows.map(row => all(row, node => node.tag === "a")
    .map(link => [link.textContent, attr(link, "href")]));
  assert.deepEqual(linksByRow, entries.map(({ source }) => [[source.title, source.url]]));

  const labelsByLanguage = {
    ko: ["2028년 2월 27일 일요일 · 일정 3건", "2028년 2월 28일 월요일 · 일정 1건", "2028년 2월 29일 화요일 · 일정 0건"],
    en: ["February 27 2028 Sunday · 3 events", "February 28 2028 Monday · 1 event", "February 29 2028 Tuesday · 0 events"],
    zh: ["2028年2月27日 星期日 · 3项日程", "2028年2月28日 星期一 · 1项日程", "2028年2月29日 星期二 · 0项日程"],
    hi: ["27 फ़रवरी 2028, रविवार · 3 कार्यक्रम", "28 फ़रवरी 2028, सोमवार · 1 कार्यक्रम", "29 फ़रवरी 2028, मंगलवार · 0 कार्यक्रम"],
  };
  for (const [language, expected] of Object.entries(labelsByLanguage)) {
    page.language(language);
    const labels = [27, 28, 29].map(date => attr(page.day(date), "aria-label"));
    assert.deepEqual(labels, expected, language);
    for (const label of labels) assert.doesNotMatch(label, /\+1/);
  }
});

test("고른 날 목록은 요일과 날짜가 가로로 밀리는 상자 밖에 있다", async () => {
  const page = await openCalendar([event("가상 일정", "2028-02-27")]);
  const body = byClass(page.root, "acal-body")[0];
  const dayList = page.list();
  assert.ok(page.root.children.includes(dayList));
  assert.deepEqual(body.children.map(node => node.className), ["acal-weekdays", "acal-grid"]);
  assert.match(visibleText(dayList), /가상 일정/);

  page.toggle.click();
  assert.equal(dayList.hidden, true);
  page.toggle.click();
  assert.equal(dayList.hidden, false);
  assert.deepEqual(body.children.map(node => node.className), ["acal-weekdays", "acal-grid"]);
  assert.equal(page.list(), dayList);
});

test("키로 날짜를 넘기고 윤년 말일을 맞추며 Enter와 Space로 고른다", async () => {
  const page = await openCalendar([event("가상 일정", "2028-03-31")]);
  page.toggle.press("Enter");
  assert.equal(page.root.dataset.view, "list");
  page.toggle.press(" ");
  assert.equal(page.root.dataset.view, "month");
  assert.equal(page.tabStop(), page.day(31));
  assert.equal(page.title(), "2028년 3월");
  const key = (name, target) => {
    assert.equal(page.tabStop().press(name), true);
    assert.equal(page.tabStop(), page.day(target));
    assert.equal(page.active(), page.day(target));
  };
  for (const [language, february, februaryLabel, march, marchLabel] of [
    ["ko", "2028년 2월", "2028년 2월 29일 화요일 · 일정 0건", "2028년 3월", "2028년 3월 1일 수요일 · 일정 0건"],
    ["en", "February 2028", "February 29 2028 Tuesday · 0 events", "March 2028", "March 1 2028 Wednesday · 0 events"],
    ["zh", "2028年2月", "2028年2月29日 星期二 · 0项日程", "2028年3月", "2028年3月1日 星期三 · 0项日程"],
    ["hi", "फ़रवरी 2028", "29 फ़रवरी 2028, मंगलवार · 0 कार्यक्रम", "मार्च 2028", "1 मार्च 2028, बुधवार · 0 कार्यक्रम"],
  ]) {
    page.language(language);
    page.day(31).click();
    assert.equal(page.tabStop(), page.day(31));
    page.tabStop().focus();
    assert.equal(page.title(), march);
    key("PageUp", 29);
    assert.equal(page.title(), february);
    assert.equal(attr(page.active(), "aria-label"), februaryLabel);
    key("ArrowRight", 1);
    assert.equal(page.title(), march);
    assert.equal(attr(page.active(), "aria-label"), marchLabel);
  }
  page.language("ko");
  key("Home", 27);
  assert.equal(page.title(), "2028년 2월");
  key("End", 4);
  key("ArrowDown", 11);
  key("ArrowUp", 4);
  key("ArrowLeft", 3);
  assert.match(visibleText(page.list()), /3월 31일 일정/);
  page.tabStop().press("Enter");
  assert.match(visibleText(page.list()), /3월 3일 일정/);
  key("PageDown", 3);
  page.tabStop().press(" ");
  assert.match(visibleText(page.list()), /4월 3일 일정/);
  assert.equal(all(page.root, node => attr(node, "aria-selected") === "true")[0].children[0], page.day(3));
});

test("연도를 넘겨도 목록과 언어 전환은 달, 선택과 초점을 유지하고, 달 이동과 보기 전환으로는 다시 조회하지 않는다", async () => {
  const page = await openCalendar([event("가상 등록", "2028-12-31", "2029-01-02")], "2028-12-31");
  page.nav("next").click();
  assert.equal(page.title(), "2029년 1월");
  assert.equal(byClass(page.root, "acal-bar")[0].dataset.kind, "register");
  page.nav("prev").click();
  assert.equal(page.title(), "2028년 12월");
  page.day(31).press("ArrowRight");
  page.day(1).press("Enter");
  const oldDay = page.day(1);
  page.language("en");
  assert.equal(page.title(), "January 2029");
  assert.equal(page.active(), page.day(1));
  assert.notEqual(page.active(), oldDay);
  assert.match(visibleText(page.list()), /Events for January 1.*가상 등록.*December 31.*January 2/);
  page.toggle.focus();
  page.toggle.click();
  assert.equal(page.root.dataset.view, "list");
  assert.equal(page.title(), "January 2029");
  assert.equal(attr(page.toggle, "aria-pressed"), "true");
  page.language("zh");
  assert.equal(page.active(), page.toggle);
  assert.equal(page.toggle.textContent, "月历视图");
  assert.equal(page.title(), "2029年1月");
  page.language("ko");
  assert.equal(page.title(), "2029년 1월");
  assert.equal(page.toggle.textContent, "월 보기");
  page.language("zh");
  page.toggle.click();
  assert.equal(page.root.dataset.view, "month");
  assert.equal(attr(page.toggle, "aria-pressed"), "false");
  assert.equal(page.toggle.textContent, "列表视图");
  assert.equal(page.title(), "2029年1月");
  assert.match(visibleText(page.list()), /1月1日的日程/);
  assert.equal(page.tabStop(), page.day(1));
  // 달 이동·보기 전환은 다시 받지 않는다. 언어를 바꿀 때만 그 언어로 받는다(아직 ko 글이 보이는 동안 ko로 돌아가면 받지 않는다).
  assert.deepEqual(page.requests, asked("en", "zh", "zh"));
});

for (const [view, label] of [["month", "월 보기의 고른 날 목록"], ["list", "목록 보기"]]) {
  test(`${label}에서 언어를 바꿔도 같은 일정의 같은 출처 링크로 초점이 돌아간다`, async () => {
    const date = "2028-02-27";
    const source = { title: "가상 공통 출처", url: "https://example.invalid/shared", checked_on: "2028-02-01" };
    const undated = { ...source, checked_on: undefined };
    const target = { ...source };
    const page = await openCalendar([
      event("가상 일정 A", date, date, [source, source, source]),
      event("가상 일정 B", date, date, [source, undated, target, source]),
    ]);
    if (view === "list") page.toggle.click();
    assert.equal(page.root.dataset.view, view);
    const rows = () => byClass(view === "list" ? byClass(page.root, "acal-body")[0] : page.list(), "evidence");
    const sourceLines = () => byClass(rows()[1], "sources")[0].children;
    const link = () => sourceLines()[2].children[0];

    assert.deepEqual(rows().map(row => row.children[0].textContent), ["가상 일정 A", "가상 일정 B"]);
    assert.deepEqual(sourceLines().slice(0, 4).map(line => line.children[0].tag), ["a", "span", "a", "a"]);
    assert.deepEqual(all(page.root, node => node.tag === "a").map(node => [node.textContent, attr(node, "href")]),
      Array.from({ length: 6 }, () => [source.title, source.url]));
    assert.equal(page.title(), "2028년 2월");
    link().focus();
    for (const [language, title] of [["en", "February 2028"], ["zh", "2028年2月"], ["ko", "2028년 2월"]]) {
      const previousLink = link();
      page.language(language);
      assert.equal(page.title(), title);
      assert.notEqual(link(), previousLink);
      assert.equal(page.active(), link(), language);
    }

    // 응답을 흉내 낸 객체의 확인일을 지워 다음 렌더링에서 같은 순번의 링크를 없앤다.
    delete target.checked_on;
    const focusCount = page.focusCalls.length;
    page.language("en");
    assert.equal(link().tag, "span");
    assert.equal(sourceLines()[3].children[0].tag, "a");
    assert.equal(page.active(), page.body);
    assert.equal(page.focusCalls.length, focusCount);
    assert.deepEqual(page.requests, asked("en", "zh", "en"));
  });
}

test("언어 메뉴에서 고르면 달력에 초점을 주지 않고 언어 버튼으로 돌아간다", async () => {
  const source = { title: "가상 출처", url: "https://example.invalid/calendar", checked_on: "2028-02-01" };
  const page = await openCalendar([event("가상 일정", "2028-02-27", "2028-02-27", [source])]);
  page.nav("next").click();
  page.nav("prev").click();
  page.toggle.click();
  const link = () => all(page.root, node => node.tag === "a")[0];
  const previousLink = link();
  previousLink.focus();
  const { button, menu } = page.openLanguageMenu();
  assert.equal(attr(button, "aria-expanded"), "true");
  const item = byClass(menu, "choice-menu-item").find(node => node.dataset.choiceValue === "en");
  item.focus();
  assert.equal(page.active(), item);

  const focusCount = page.focusCalls.length;
  item.click();
  assert.equal(page.title(), "February 2028");
  assert.notEqual(link(), previousLink);
  assert.deepEqual(page.focusCalls.slice(focusCount), [button]);
  assert.equal(page.active(), button);
  assert.equal(attr(button, "aria-expanded"), "false");
  assert.deepEqual(byClass(page.body, "choice-menu"), []);
  assert.deepEqual(page.requests, asked("en"));
});

test("언어를 바꾸면 같은 일정을 그 언어로 다시 받아 대상·출처 글만 바꾸고, 달·선택·분류·초점은 그대로 둔다", async () => {
  const date = "2028-02-27";
  const korean = [event("가상 신입생 일정", date, date, [{ title: "가상 학사일정", url: "https://example.invalid/ko", checked_on: "2028-02-01" }])];
  const english = [event("Fictional freshman schedule", date, date, [{ title: "Fictional academic calendar", url: "https://example.invalid/ko", checked_on: "2028-02-01" }])];
  const page = await openCalendar(korean, date, {
    en: { events: english },
    // 일정 수가 다른 응답과 받지 못한 응답은 버리고 앞서 받은 글을 그대로 둔다.
    zh: { events: [...english, event("Fictional extra", date)] },
  });
  page.day(27).click();
  const link = () => all(page.list(), node => node.tag === "a")[0];
  link().focus();
  const bar = () => byClass(page.root, "acal-bar")[0];
  assert.equal(bar().textContent, "가상 신입생 일정");
  const kind = bar().dataset.kind;

  page.language("en");
  // 받기 전에는 화면 문구만 바뀌고 서버 글은 앞서 받은 한국어다.
  assert.equal(page.title(), "February 2028");
  assert.match(visibleText(page.list()), /가상 신입생 일정/);
  await setImmediate();
  await setImmediate();
  assert.equal(page.title(), "February 2028");
  assert.equal(bar().textContent, "Fictional freshman schedule");
  assert.equal(bar().dataset.kind, kind, "분류는 처음 받은 그대로다");
  assert.match(visibleText(page.list()), /Events for February 27.*Fictional freshman schedule/);
  assert.equal(link().textContent.startsWith("Fictional academic calendar"), true);
  assert.equal(page.active(), link(), "다시 그린 같은 출처 링크로 초점이 돌아온다");
  assert.equal(attr(page.day(27).parentNode, "aria-selected"), "true");

  page.language("zh");
  await setImmediate();
  await setImmediate();
  assert.equal(page.title(), "2028年2月");
  assert.equal(bar().textContent, "Fictional freshman schedule");

  page.language("ko");
  await setImmediate();
  await setImmediate();
  assert.equal(bar().textContent, "가상 신입생 일정");
  assert.deepEqual(page.requests, [...asked("en", "zh"), CALENDAR]);
});

test("목록에서 연말 일정의 원래 기간과 출처를 두 달에 한 번씩 표시하고 빈 달을 탐색한다", async () => {
  const source = { title: "가상 일정 출처", url: "https://example.invalid/year-end", checked_on: "2028-12-01" };
  const page = await openCalendar([
    event("가상 1월 일정", "2029-01-03"),
    event("가상 연말 일정", "2028-12-31", "2029-01-02", [source]),
    event("가상 지난 12월 일정", "2028-12-01"),
    event("가상 11월 일정", "2028-11-30"),
  ], "2028-12-31");
  const title = byClass(page.root, "acal-title")[0];
  const body = byClass(page.root, "acal-body")[0];
  const rows = () => byClass(body, "evidence");
  const headings = () => rows().map(row => row.children[0].textContent);
  const assertBoundaryRow = index => {
    const row = rows()[index];
    assert.equal(row.tag, "section");
    assert.deepEqual(all(row.children[1], node => node.tag === "time").map(node => node.dateTime),
      ["2028-12-31", "2029-01-02"]);
    assert.deepEqual(all(row, node => node.tag === "a").map(link => [link.textContent, attr(link, "href")]),
      [[source.title, source.url]]);
  };
  const previous = page.nav("prev");
  const next = page.nav("next");
  const activate = (button, key) => {
    button.press(key);
    assert.equal(page.active(), button);
  };

  assert.equal(page.toggle.textContent, "목록 보기");
  assert.equal(page.tabHeader(), previous);
  assert.equal(page.tabHeader(), next);
  assert.equal(page.tabHeader(), page.toggle);
  activate(page.toggle, "Enter");
  assert.equal(page.title(), "2028년 12월");
  assert.equal(attr(title, "aria-live"), "polite");
  assert.ok(!title.hidden);
  assert.ok(!previous.hidden);
  assert.ok(!next.hidden);
  assert.deepEqual(headings(), ["가상 지난 12월 일정", "가상 연말 일정"]);
  assertBoundaryRow(1);

  previous.focus();
  assert.equal(page.tabHeader(), next);
  activate(next, " ");
  assert.equal(page.title(), "2029년 1월");
  assert.deepEqual(headings(), ["가상 연말 일정", "가상 1월 일정"]);
  assertBoundaryRow(0);
  activate(next, "Enter");
  assert.deepEqual(rows(), []);

  for (const [language, expectedTitle, expectedHint] of [
    ["ko", "2029년 2월", "2029년 2월에는 일정이 없어요."],
    ["en", "February 2029", "No events in February 2029."],
    ["zh", "2029年2月", "2029年2月没有日程。"],
    ["hi", "फ़रवरी 2029", "फ़रवरी 2029 में कोई कार्यक्रम नहीं है।"],
  ]) {
    page.language(language);
    assert.equal(page.title(), expectedTitle);
    assert.deepEqual(byClass(body, "hint").map(hint => hint.textContent), [expectedHint]);
    assert.equal(page.active(), next);
  }
  previous.focus();
  activate(previous, "Enter");
  assert.equal(page.title(), "जनवरी 2029");
  assertBoundaryRow(0);
  page.language("ko");
  assert.equal(page.title(), "2029년 1월");
  assert.equal(page.active(), previous);
  assert.deepEqual(page.requests, asked("en", "zh", "hi"));
});

test("첫 달은 오늘과 겹치는 달, 첫 남은 일정, 마지막 종료일, 빈 응답 순으로 정한다", async () => {
  for (const [events, title] of [
    [[event("가상 지난 일정", "2028-01-30", "2028-02-02"), event("가상 다음 일정", "2028-03-10")], "2028년 2월"],
    [[event("가상 다음 일정", "2028-04-10"), event("가상 먼저 오는 일정", "2028-03-10")], "2028년 3월"],
    [[event("가상 긴 과거 일정", "2027-12-30", "2028-01-03"), event("가상 짧은 과거 일정", "2027-12-31")], "2028년 1월"],
    [[], "2028년 2월"],
  ]) {
    const page = await openCalendar(events);
    assert.equal(page.title(), title);
  }
});
