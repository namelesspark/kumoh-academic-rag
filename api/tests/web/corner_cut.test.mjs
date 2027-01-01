// 모서리와 사선(저장소 소유자 요청, 2026-12-21): 머리글은 그대로 두고, 머리글 밖의 모서리는 각지게,
// 입력 줄과 유리 판은 귀를 사선으로 자르고, 기능 카드 위에는 파란 평행사변형 장식을 둔다.
// 화면 파일(CSS)만 읽어 선언을 확인한다. 실제 화면에서 잰 값은 web/docs/UI_NOTES.md에 적는다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = name => readFileSync(new URL(`../../app/chat_web/assets/${name}`, import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const files = { chat: read("chat.css"), map: read("campus-map.css"), composer: read("composer.css"), student: read("student.css"), hand: read("handwriting.css") };

// 규칙마다 감싼 @media·@supports·@container·@keyframes 머리말을 context로 기억한다.
function parse(text, context = []) {
  const found = [];
  let cursor = 0;
  while (cursor < text.length) {
    const open = text.indexOf("{", cursor);
    if (open === -1) break;
    const header = text.slice(cursor, open).trim().replace(/\s+/g, " ");
    let depth = 1;
    let close = open + 1;
    while (depth && close < text.length) {
      if (text[close] === "{") depth += 1;
      else if (text[close] === "}") depth -= 1;
      close += 1;
    }
    assert.equal(depth, 0, "CSS 중괄호 짝");
    const body = text.slice(open + 1, close - 1);
    if (/^@(media|supports|keyframes|container)\b/.test(header)) found.push(...parse(body, [...context, header]));
    else found.push({
      context,
      selector: header,
      declarations: body.split(";").map(line => line.trim()).filter(Boolean).map(line => {
        const colon = line.indexOf(":");
        return [line.slice(0, colon).trim(), line.slice(colon + 1).trim().replace(/\s+/g, " ")];
      }),
    });
    cursor = close;
  }
  return found;
}
const rules = Object.fromEntries(Object.entries(files).map(([name, text]) => [name, parse(text)]));
const all = Object.values(rules).flat();
const top = (selector, name, list = rules.chat) => {
  const values = list.filter(rule => rule.context.length === 0 && rule.selector === selector)
    .flatMap(rule => rule.declarations).filter(([key]) => key === name).map(([, value]) => value);
  return values.at(-1);
};
const within = (selector, name, media) => rules.chat.filter(rule => rule.selector === selector && rule.context.some(header => header.includes(media)))
  .flatMap(rule => rule.declarations).filter(([key]) => key === name).map(([, value]) => value).at(-1);
const px = value => Number(/^(-?[\d.]+)px$/.exec(value)?.[1]);

test("모서리 값과 사선 크기는 이름표 하나씩이다: 모서리 2px, 판 44px, 대화 영역 28px, 입력 줄 14px", () => {
  const root = rules.chat.filter(rule => rule.context.length === 0 && rule.selector === ":root").flatMap(rule => rule.declarations);
  const value = name => root.filter(([key]) => key === name).map(([, text]) => text);
  assert.deepEqual(value("--corner"), ["2px"]);
  assert.deepEqual(value("--cut-plate"), ["44px"]);
  assert.deepEqual(value("--cut-panel"), ["28px"]);
  assert.deepEqual(value("--cut-row"), ["14px"]);
  // 이 네 이름표는 테마에 따라 바뀌지 않는다. 다른 곳에서 다시 정하는 것은 680px 이하의 두 컷뿐이다:
  // 유리 판(판과 카드 사이가 좁아 44px 컷이 카드 모서리에 닿는다)과 채팅 화면의 입력 줄(안쪽 여백이 5px다).
  const again = all.flatMap(rule => rule.declarations.filter(([name]) => /^--(corner|cut-[a-z]+)$/.test(name))
    .map(([name, text]) => `${rule.context.join(" ")} | ${rule.selector} ${name}: ${text}`)).filter(line => !line.startsWith(" | :root "));
  assert.deepEqual(again, ["@media (max-width: 680px) | .layout --cut-plate: 28px", '@media (max-width: 680px) | body[data-view="chat"] .composer --cut-row: 8px']);
});

test("머리글의 언어·테마 메뉴만 둥글고, 입력 줄의 답변 모드 메뉴는 각지다", () => {
  // 세 메뉴는 같은 .choice-menu다. 스크립트가 body에 붙이고 연 버튼에 aria-expanded를 켜므로, 스타일은 연 버튼으로 가린다.
  const html = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");
  const script = readFileSync(new URL("../../app/chat_web/assets/chat.js", import.meta.url), "utf8");
  const openers = [...html.matchAll(/<button\b[^>]*aria-haspopup="menu"[^>]*>/g)].map(([tag]) => ({
    id: /\bid="([^"]+)"/.exec(tag)[1], classes: /\bclass="([^"]+)"/.exec(tag)[1].split(/\s+/),
  }));
  assert.deepEqual(openers.filter(button => button.classes.includes("lang-pill")).map(button => button.id).sort(),
    ["lang-button", "login-lang-button", "login-theme-button", "theme-button"]);
  assert.deepEqual(openers.filter(button => !button.classes.includes("lang-pill")).map(button => button.id), ["ai-mode-button"]);
  // 머리글 메뉴 버튼은 모두 머리글 버튼(.band-button)이고, 답변 모드 버튼은 아니다.
  assert.ok(openers.filter(button => button.classes.includes("lang-pill")).every(button => button.classes.includes("band-button")));
  assert.ok(!openers.find(button => button.id === "ai-mode-button").classes.includes("band-button"));
  assert.match(script, /document\.body\.append\(menu\); button\.setAttribute\("aria-expanded", "true"\);/);
  assert.match(script, /menu\.remove\(\); button\.setAttribute\("aria-expanded", "false"\);/);
  const opened = 'body:has(.lang-pill[aria-haspopup="menu"][aria-expanded="true"]) > .choice-menu';
  assert.equal(top(".choice-menu", "border-radius"), "var(--corner)");
  assert.equal(top(".choice-menu-item", "border-radius"), "var(--corner)");
  assert.equal(top(opened, "border-radius"), "14px");
  assert.equal(top(`${opened} .choice-menu-item`, "border-radius"), "10px");
});

test("머리글 밖의 둥근 모서리는 정해 둔 목록뿐이고, 나머지는 모두 --corner 또는 0이다", () => {
  // 둥글게 남긴 곳. 머리글(버튼·이름표·시연 계정 안내)은 저장소 소유자가 그대로 두라고 했고(2026-12-21),
  // 기능 카드의 둥근 금오공대 심볼 아이콘도 그대로 둔다. 나머지는 점·고리·움직이는 표시처럼 원이 뜻인 것이다.
  const kept = [
    // 머리글
    ["chat", ".band-button", "14px"],
    ["chat", ":where(.attach-button, #campus-motion-toggle, .band-button)[aria-label]::after", "8px"],
    ["chat", ".demo-account > #demo-notice", "8px"],
    // 머리글의 언어·테마 버튼이 연 메뉴(메뉴는 body 바로 아래에 붙는다)
    ["chat", 'body:has(.lang-pill[aria-haspopup="menu"][aria-expanded="true"]) > .choice-menu', "14px"],
    ["chat", 'body:has(.lang-pill[aria-haspopup="menu"][aria-expanded="true"]) > .choice-menu .choice-menu-item', "10px"],
    // 기능 카드의 심볼 아이콘
    ["chat", ".feature-badge", "6px 50% 50% 50%"],
    // 테크모 말풍선(펫 줄과 로그인 화면). 저장소 소유자가 말풍선은 각지게 하지 말라고 했다(2026-12-22).
    ["chat", ".pet-says", "12px"],
    ["chat", ".pet-dock .pet-says::before", "12px"],
    ["chat", "#login-pet-line", "14px"],
    // 점·고리·움직이는 표시
    ["chat", ".pet-dots span", "50%"],
    ["chat", ".hero-art::before", "46% 54% 42% 58% / 58% 56% 44% 42%"],
    ["chat", "@keyframes shape-morph 0%, 100%", "46% 54% 42% 58% / 58% 56% 44% 42%"],
    ["chat", "@keyframes shape-morph 50%", "18% 18% 18% 18% / 24% 24% 24% 24%"],
    ["chat", ".login-safety::before", "50%"],
    ["chat", ".conversation-more-icon", "50%"],
    ["chat", ".conversation-more-icon::before, .conversation-more-icon::after", "50%"],
    ["chat", ".conversation-unread", "50%"],
    ["chat", ".conversation-pending", "50%"],
    ["chat", ".screen-loader-mark", "3px"],
    ["chat", "@keyframes screen-loader-morph 0%, 60%, 100%", "3px"],
    ["chat", "@keyframes screen-loader-morph 30%", "50%"],
    ["chat", '.acal-day[aria-current="date"]::before', "50%"],
    ["chat", ".acal-dot", "50%"],
    ["map", ".campus-map-bubble-dot", "50%"],
    ["map", ".campus-map-line-point", "50%"],
    // 건물을 확인하지 못한 공지 줄 앞의 지도 핀 그림
    ["map", ".campus-map-drawer.unpinned .campus-map-drawer-mark", "50% 50% 50% 0"],
    // 둥근 프로필 버튼과 그 둘레의 둥근 메뉴(저장소 소유자 요청, 2026-12-27). 닿은 아이콘은 기능 카드의 심볼처럼 왼쪽 위만 각진다.
    ["student", ".profile-button", "50%"],
    ["student", ".profile-mark", "50%"],
    ["student", ".profile-ring::before", "50%"],
    ["student", ".ring-hub", "50%"],
    ["student", ".ring-item", "50%"],
    ["student", ".ring-item:is(:hover, :focus-visible)", "14px 50% 50% 50%"],
    // 오른쪽 판의 둥근 아이콘(화면 고르기 줄, 육각형의 꼭짓점). 닿거나 고른 아이콘은 같은 심볼 모양으로 바뀌며 이름이 펼쳐진다.
    ["student", ".student-tab", "22px"],
    ["student", '.student-tab[aria-pressed="true"]', "6px 22px 22px 22px"],
    ["student", ".hexa-node", "23px"],
    ["student", '.hexa-node:is(:hover, :focus-visible, .lit, [aria-pressed="true"])', "8px 27px 27px 27px"],
    ["student", ".hexa-node.lacking::after", "50%"],
    // 글머리표와, 그래프의 점을 누르는 자리
    ["student", ".record-warning li::before", "50%"],
    ["student", ".grade-spot", "50%"],
  ];
  const square = value => value === "inherit" || value.split(" ").every(part => part === "0" || part === "var(--corner)");
  const round = [];
  let squared = 0;
  for (const [file, list] of Object.entries(rules)) for (const rule of list) {
    const frames = rule.context.find(header => header.startsWith("@keyframes"));
    for (const [name, value] of rule.declarations) {
      if (!/^border(-[a-z]+){0,2}-radius$/.test(name)) continue;
      if (square(value)) squared += 1;
      else round.push([file, frames ? `${frames} ${rule.selector}` : rule.selector, value]);
    }
  }
  const sorted = list => list.map(item => item.join(" | ")).sort();
  assert.deepEqual(sorted(round), sorted(kept));
  assert.ok(squared > 90, String(squared));
  // 입력 줄(composer.css)과 손글씨 창(handwriting.css)에는 둥근 곳이 없다. 질문 추천 버튼과 목록, 그 항목은 --corner다.
  assert.deepEqual(round.filter(([file]) => file === "composer" || file === "hand"), []);
  for (const selector of [".picks-button", ".question-picks", ".question-pick"]) assert.equal(top(selector, "border-radius", rules.composer), "var(--corner)", selector);
  // clip-path의 inset(... round ...)도 같은 값을 쓴다(대화 목록 서랍).
  const rounds = all.flatMap(rule => rule.declarations).filter(([name, value]) => name === "clip-path" && value.includes(" round "))
    .map(([, value]) => / round ([^)]+(?:\)[^)]*)*)\)$/.exec(value)[1]);
  assert.ok(rounds.length >= 2);
  for (const value of rounds) assert.equal(value, "0 var(--corner) var(--corner) 0");
  // 화면 전환 동안의 카드 조각도 같은 값으로 잘린다.
  assert.equal(top("::view-transition-image-pair(feature-morph)", "border-radius"), "var(--corner)");
  // 바닥 띠의 로고 카드(2026-12-22)는 다른 사이트 카드와 같은 --corner 그대로다. 로고 카드 규칙과 로고 그림 규칙은
  // 모서리 값을 다시 정하지 않고, 그림을 둥글게 자르지도 않는다. 크게 그리는 그림 자리(data-size="tall", BISKIT)의 규칙도
  // 높이만 다시 정한다(보통 폭에서 36px, 480px 이하에서 30px).
  assert.equal(top(".quicklink-card", "border-radius"), "var(--corner)");
  const tallLogo = '.quicklink-logo[data-size="tall"] > img';
  const logoRules = rules.chat.filter(rule => /\.quicklink-logo\b|\[data-logo\]/.test(rule.selector));
  assert.deepEqual(logoRules.map(rule => rule.selector).sort(), [".quicklink-card[data-logo]", ".quicklink-card[data-logo] > .quicklink-icon",
    ".quicklink-logo > .logo-original", ".quicklink-logo > .logo-reversed", ".quicklink-logo > img", ".quicklink-logo > img", tallLogo, tallLogo]);
  assert.deepEqual(logoRules.flatMap(rule => rule.declarations).filter(([name]) => /radius|clip-path|mask/.test(name)), []);
  assert.deepEqual(logoRules.filter(rule => rule.selector === tallLogo).map(rule => rule.declarations), [[["height", "36px"]], [["height", "30px"]]]);
  assert.equal(within(tallLogo, "height", "(max-width: 480px)"), "30px");
});

test("머리글 밖 버튼의 이름표는 각지고, 머리글 버튼의 이름표는 8px 그대로다", () => {
  const hover = "(hover: hover) and (pointer: fine)";
  assert.equal(within(":where(.attach-button, #campus-motion-toggle, .band-button)[aria-label]::after", "border-radius", hover), "8px");
  assert.equal(within(":where(.attach-button, #campus-motion-toggle)[aria-label]::after", "border-radius", hover), "var(--corner)");
  // 뒤에 오는 규칙이 이긴다(둘 다 :where라 무게가 같다).
  const order = rules.chat.map(rule => rule.selector);
  assert.ok(order.indexOf(":where(.attach-button, #campus-motion-toggle)[aria-label]::after")
    > order.indexOf(":where(.attach-button, #campus-motion-toggle, .band-button)[aria-label]::after"));
});

test("유리 판은 오른쪽 위 귀를 사선으로 자르고, 채팅 화면의 대화 영역도 같은 쪽을 자른다", () => {
  assert.equal(top(".layout::before", "clip-path"), "polygon(0 0, calc(100% - var(--cut-plate)) 0, 100% var(--cut-plate), 100% 100%, 0 100%)");
  assert.equal(top(".layout::before", "border-radius"), undefined);
  const panel = "polygon(0 0, calc(100% - var(--cut-panel)) 0, 100% var(--cut-panel), 100% 100%, 0 100%)";
  assert.equal(top('body[data-view="chat"] .layout::before', "clip-path"), panel);
  assert.equal(top('body[data-view="chat"] .chat', "clip-path"), panel);
  // 대화 영역의 바깥 그림자 층: 판 모양(오른쪽 위 귀가 빈 면)을 그리고 그림자를 낸 뒤 판 자리를 도려낸다.
  const shade = 'body[data-view="chat"] .layout::after';
  assert.equal(top(shade, "background"), "linear-gradient(225deg, transparent calc(var(--cut-panel) * .7071), var(--navy) 0) content-box");
  assert.equal(top(shade, "padding"), "1px");
  assert.equal(top(shade, "clip-path"), "polygon(evenodd, -120px -120px, calc(100% + 120px) -120px, calc(100% + 120px) calc(100% + 120px), -120px calc(100% + 120px), -120px -120px, "
    + "0 0, calc(100% - var(--cut-panel)) 0, 100% var(--cut-panel), 100% 100%, 0 100%, 0 0)");
  // 그림자가 번지는 거리(18px 아래 + 40px 흐림)는 도려내지 않는 바깥 테두리(120px) 안에 든다.
  assert.ok(18 + 40 < 120);
});

test("입력 줄은 왼쪽 위와 오른쪽 아래 귀를 자른다: 줄에서 두 귀만 도려내고, 사선 테두리는 줄 위 층이, 그림자는 줄 뒤 층이 맡는다", () => {
  // 줄 자체를 줄 모양으로 자르면 줄 밖으로 뜨는 이름표와 초점 고리가 같이 잘린다. 그래서 줄보다 120px 큰 바깥 사각형에서 두 귀만 뺀다(evenodd).
  assert.equal(top(".composer-row", "clip-path"), "polygon(evenodd, -120px -120px, calc(100% + 120px) -120px, calc(100% + 120px) calc(100% + 120px), -120px calc(100% + 120px), -120px -120px, "
    + "0 0, var(--cut-row) 0, 0 var(--cut-row), 0 0, -120px -120px, "
    + "100% 100%, calc(100% - var(--cut-row)) 100%, 100% calc(100% - var(--cut-row)), 100% 100%)");
  // 바탕은 불투명 한 색이다(음양각 면). 사선 테두리는 바탕에 그리지 않는다: 줄 안 버튼의 밝은 그림자가 바탕 위에 그려져 사선 가운데를 지운다.
  assert.equal(top(".composer-row", "background"), "var(--relief-surface)");
  assert.equal(top(".composer-row", "background-image"), undefined);
  assert.equal(top(".composer-row", "border"), "1.5px solid var(--composer-edge)");
  // 줄 뒤 그림자 층과 줄 위 테두리 층은 줄과 같은 격자 칸이라 줄의 테두리 상자와 크기가 같다. 둘 다 입력 영역(.composer) 안에 갇힌다(isolation).
  assert.equal(top(".composer", "isolation"), "isolate");
  assert.equal(top(".composer", "display"), "grid");
  assert.equal(top(".composer::before, .composer::after, .composer-row", "grid-area"), "1 / 1");
  // 줄 위 층: 45도 사선까지의 거리는 컷 × 0.7071이고, 그 안쪽으로 테두리 굵기만큼만 칠한다. 귀 쪽은 투명이라 귀 밖으로 색이 남지 않는다.
  const band = (angle, name) => `linear-gradient(${angle}deg, transparent calc(var(--cut-row) * .7071), var(${name}) 0 calc(var(--cut-row) * .7071 + var(--row-edge-width)), transparent 0)`;
  assert.deepEqual(Object.fromEntries(rules.chat.filter(rule => rule.context.length === 0 && rule.selector === ".composer::after").flatMap(rule => rule.declarations)),
    { content: '""', "z-index": "1", "pointer-events": "none", "background-image": `${band(135, "--row-edge-a")}, ${band(315, "--row-edge-b")}` });
  assert.ok(Math.abs(Math.SQRT1_2 - .7071) < 1e-4);
  // 평소 띠는 테두리와 같은 색·굵기다. 깊이 모드에서는 고리의 두 끝 색(하늘·금)과 굵기(1px)를 따른다.
  for (const [name, value] of [["--row-edge-a", "var(--composer-edge)"], ["--row-edge-b", "var(--composer-edge)"], ["--row-edge-width", "1.5px"]]) assert.equal(top(".composer", name), value, name);
  const deep = ".composer:has(> .composer-row.is-deep)";
  for (const [name, value] of [["--row-edge-a", "var(--sky)"], ["--row-edge-b", "var(--deep-gold)"], ["--row-edge-width", "1px"]]) assert.equal(top(deep, name), value, name);
  assert.equal(top(".composer-row.is-deep", "border-color"), "transparent");
  // 깊이 모드의 고리도 같은 두 귀를 자른다. 테두리가 1px로 그려지는 화면에서는 고리(inset -1.5px)가 줄 밖으로 반 픽셀 나가 있어 컷을 1px 크게 잡는다.
  assert.equal(top(".composer-row.is-deep::before", "inset"), "-1.5px");
  assert.equal(top(".composer-row.is-deep::before", "clip-path"),
    "polygon(calc(var(--cut-row) + 1px) 0, 100% 0, 100% calc(100% - var(--cut-row) - 1px), calc(100% - var(--cut-row) - 1px) 100%, 0 100%, 0 calc(var(--cut-row) + 1px))");
  // 줄 뒤 층: 줄 모양의 면에 그림자를 내고 줄 자리를 도려내 바깥 그림자만 남긴다.
  for (const [name, value] of [["content", '""'], ["z-index", "-1"], ["padding", "1px"], ["pointer-events", "none"], ["filter", "var(--emboss-low-cast)"]]) assert.equal(top(".composer::before", name), value, name);
  assert.equal(top(".composer::before", "clip-path"), "polygon(evenodd, -120px -120px, calc(100% + 120px) -120px, calc(100% + 120px) calc(100% + 120px), -120px calc(100% + 120px), -120px -120px, "
    + "var(--cut-row) 0, 100% 0, 100% calc(100% - var(--cut-row)), calc(100% - var(--cut-row)) 100%, 0 100%, 0 var(--cut-row), var(--cut-row) 0)");
  // 줄 안의 버튼은 사선 테두리에서 떨어져 있다. 버튼 모서리에서 사선 테두리의 안쪽 선까지 사선에 수직으로 잰 거리는
  // ((안쪽 여백 + 테두리) × 2 − 컷) × √½ − 사선 테두리 두께(1.5px)다. 테두리는 가늘게 그려질 때(1px)로 센다.
  // 이 값이 1px보다 커야 배율 100% 화면에서도 닿아 보이지 않는다. 시안의 16px는 −0.09px라 버튼 모서리가 사선에 붙어 보였다.
  const gap = (padding, cut) => ((padding + 1) * 2 - cut) * Math.SQRT1_2 - 1.5;
  assert.ok(gap(8, 16) < 0 && gap(5, 11) < 0, "이 식은 전에 붙어 보이던 두 값을 걸러 낸다");
  assert.ok(gap(px(top(".composer-row", "padding")), px(top(":root", "--cut-row"))) > 1);
  // 좁은 채팅 화면은 안쪽 여백이 5px라 컷을 8px로 줄인다.
  const narrow = "(max-width: 680px)";
  const narrowPadding = within('body[data-view="chat"] .composer-row', "padding", narrow);
  const narrowCut = within('body[data-view="chat"] .composer', "--cut-row", narrow);
  assert.equal(narrowPadding, "5px");
  assert.equal(narrowCut, "8px");
  assert.ok(gap(px(narrowPadding), px(narrowCut)) > 1);
  // 첫 버튼의 이름표는 줄의 위쪽 선보다 위에 떠서 잘린 귀에 걸리지 않는다(버튼 위 여백 = 안쪽 여백 + 테두리보다 많이 올린다).
  const lift = /^calc\(100% \+ ([\d.]+)px\)$/.exec(top(".composer-row .attach-button[aria-label]::after", "bottom"));
  assert.ok(lift && Number(lift[1]) > px(top(".composer-row", "padding")) + 1.5, String(lift));
});

test("화면이 바뀔 때 그림으로 뜨는 조각은 상자 밖 120px 안에서만 그린다: 큰 사각형으로 자르면 화면이 멈춘다", () => {
  // 전환 이름(view-transition-name)이 붙은 조각은 브라우저가 칠하는 범위만큼 그림을 뜬다. 9999px 사각형으로 두었을 때 약 2만 픽셀 그림을 떠서 0.3~0.6초 멈췄다.
  const reach = value => [...value.matchAll(/(?<![\w.])-?(\d+(?:\.\d+)?)px/g)].map(found => Number(found[1]));
  assert.deepEqual(reach("polygon(evenodd, -9999px 0, calc(100% + 120px) 2px)"), [9999, 120, 2]);
  const cuts = Object.values(rules).flat().flatMap(rule => rule.declarations.filter(([name]) => /(^|-)(clip-path|mask|inset|top|right|bottom|left|text-indent)$/.test(name)).map(([, value]) => [rule.selector, value]));
  assert.ok(cuts.some(([selector]) => selector === ".composer-row"));
  for (const [selector, value] of cuts.filter(([, text]) => /polygon|inset\(/.test(text))) assert.ok(reach(value).every(size => size <= 120), `${selector}: ${value}`);
});

test("기능 카드는 둥근 심볼 아이콘을 그대로 두고 위에 얇은 파란 평행사변형 장식을 얹는다", () => {
  assert.equal(top(".feature-badge", "border-radius"), "6px 50% 50% 50%");
  assert.equal(top(".card", "border-radius"), "var(--corner)");
  assert.equal(top(".card", "position"), "relative");
  const mark = Object.fromEntries(rules.chat.filter(rule => rule.context.length === 0 && rule.selector === ".card::before").flatMap(rule => rule.declarations));
  assert.deepEqual(mark, { content: '""', position: "absolute", top: "0", left: "calc(50% - 27px)", width: "54px", height: "6px",
    background: "var(--card-mark)", transform: "skewX(-32deg)", "pointer-events": "none" });
  // 아이콘, 이름, 장식이 모두 카드 가운데에 선다(저장소 소유자 요청, 2026-12-28). 장식의 자리는 카드 가운데에서 제 폭의 절반만큼 왼쪽이고, 어느 폭에서도 바꾸지 않는다.
  assert.equal(px(mark.width) / 2, 27);
  assert.ok(!rules.chat.some(rule => rule.context.length > 0 && rule.selector === ".card::before"));
  // 카드의 양옆 안쪽 여백은 같다. 다르면 가운데가 어긋난다.
  for (const rule of rules.chat.filter(rule => rule.selector === ".card")) for (const [name, value] of rule.declarations) if (name === "padding") assert.ok(value.split(" ").length <= 3, value);
  // 같은 이름의 규칙이 여럿이면 뒤의 것이 이긴다. 끝까지 남는 값으로 본다.
  const last = (selector, property) => rules.chat.filter(rule => rule.context.length === 0 && rule.selector.split(",").map(name => name.trim()).includes(selector)).flatMap(rule => rule.declarations).filter(([name]) => name === property).at(-1)?.[1];
  assert.deepEqual(["align-items", "text-align"].map(name => last(".card", name)), ["center", "center"]);
  // 이름은 아이콘의 오른쪽에 온다(저장소 소유자 요청, 2026-12-29). 세로로 쌓는 규칙이 어느 폭에도 없어야 한다.
  assert.deepEqual(["display", "align-items"].map(name => last(".card-heading", name)), ["flex", "center"], "아이콘 오른쪽에 이름");
  for (const rule of rules.chat.filter(rule => rule.selector.split(",").some(name => /^\.card-heading(?::lang\(\w+\))?$/.test(name.trim())))) {
    assert.ok(!rule.declarations.some(([name, value]) => ["flex-direction", "flex-wrap", "flex-flow", "display"].includes(name) && value !== "flex"), rule.selector);
  }
  // 화살표도 묶음에 들어간다. 앞의 이음 글자가 화살표만 다음 줄로 떨어지지 않게 한다.
  assert.deepEqual(["content", "margin-left", "display", "width"].map(name => last("button.card .card-title::after", name)), ['"\\2060›"', "6px", undefined, undefined]);
  // 좁은 카드에서는 줄을 바꾸지 않고 아이콘, 사이, 글자를 카드 칸의 폭에 맞춰 줄인다. 가장 커도 42px와 1rem이고, 가장 작아도 28px와 .8125rem(13px)이다.
  assert.equal(last(".cards li", "container"), "card / inline-size");
  assert.equal(last(".card-heading .feature-badge", "width"), "clamp(28px,var(--card-icon),42px)");
  assert.equal(last(".card-heading .card-title", "font-size"), "clamp(.8125rem,var(--card-name),1rem)");
  // 휴대전화 폭의 영어만 두 줄이다. 글 상자가 가장 긴 낱말만큼 좁아져야 묶음이 가운데에 온다. 줄이 갈라질 자리는 이름마다 한 곳이다.
  const english = rules.chat.filter(rule => rule.selector === ".card-heading .card-title:lang(en)");
  assert.deepEqual(english.map(rule => [rule.context, Object.fromEntries(rule.declarations)]), [[["@container card (max-width: 207.9px)"], { width: "min-content", hyphens: "none", "overflow-wrap": "break-word" }]]);
  // 색은 라이트에서 학교 파랑, 다크에서 하늘색이다(어두운 카드 위의 파랑은 묻힌다).
  const marks = rules.chat.filter(rule => rule.declarations.some(([name]) => name === "--card-mark"))
    .map(rule => [rule.selector, rule.context.length, rule.declarations.find(([name]) => name === "--card-mark")[1]]);
  assert.deepEqual(marks, [[":root", 0, "var(--blue)"], [':root[data-theme="dark"]', 0, "var(--sky)"], [":root:not([data-theme])", 1, "var(--sky)"]]);
});
