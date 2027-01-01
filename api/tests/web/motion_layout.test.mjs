// 첫 화면 모핑·전환의 구조와 모양 테스트 (#67). 브라우저와 서버를 띄우지 않고 실제 index.html·chat.css와
// 설계 문서(UI_NOTES.md)를 읽어, 스크립트(chat.js)와 함께 지키기로 한 이름과 움직임 규칙이 그대로인지 확인한다.
// chat.js는 실행하지 않는다. 카드를 눌러 패널을 여닫는 동작은 feature_panels.test.mjs가 맡는다.
// 실제 전환, 겹침, 초점 위치, 390px에서의 입력창 좌표는 브라우저에서 따로 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
const html = read("../../app/chat_web/index.html");
const styles = read("../../app/chat_web/assets/chat.css").replace(/\/\*[\s\S]*?\*\//g, "");
const notes = read("../../../web/docs/UI_NOTES.md");

// 카드 표. [식별자, 카드 이름, 준비 중 여부, 패널 여부] 순서다.
// 졸업 요건 진단·비교과 추천·사진으로 묻기·규정 질문 카드는 누르면 바로 기능을 불러 패널이 없다(저장소 소유자 요청 2026-12-21).
// 패널은 내용을 보여 주는 학사 일정·캠퍼스 안내 카드에만 있다.
const features = [
  ["graduation", "졸업 요건 진단", false, false],
  ["biskit", "비교과 추천", false, false],
  ["photo", "사진으로 묻기", false, false],
  ["ask", "규정 질문", false, false],
  ["calendar", "학사 일정", false, true],
  ["campus", "캠퍼스 안내", false, true],
];
const paneled = features.filter(([, , , panel]) => panel);
// 예전에 패널 안에 있던 시작 버튼의 글. 화면에 남아 있지 않은지 본다.
const removedStarts = ["졸업 체크 시작", "졸업 체크와 추천 보기", "사진 선택", "질문 입력하기"];

// --- index.html 읽기 -------------------------------------------------------------------------

const landing = /<div id="empty"[\s\S]*?(?=<noscript>)/.exec(html)?.[0] ?? "";
const cards = [...landing.matchAll(/<button type="button" class="card[^>]*>[\s\S]*?<\/button>/g)].map(match => match[0]);
// 패널 안에는 다른 section이 없어, 여는 태그부터 첫 닫는 태그까지가 패널 하나다.
const panels = [...landing.matchAll(/<section class="feature-panel"[^>]*>[\s\S]*?<\/section>/g)].map(match => match[0]);

test("카드 여섯 개는 아이콘과 이름만 든 버튼이고, 패널이 있는 두 카드만 패널을 가리킨다", () => {
  assert.equal(cards.length, features.length);
  features.forEach(([id, title, soon, panel], index) => {
    // 패널이 있는 카드만 aria-controls·aria-expanded를 적는다. 바로 기능을 부르는 카드는 펼칠 것이 없어 두 속성을 적지 않는다.
    const opening = `<button type="button" class="card${soon ? " soon" : ""}" data-feature="${id}"`
      + (panel ? ` aria-controls="panel-${id}" aria-expanded="false">` : ">");
    assert.ok(cards[index].startsWith(opening), id);
    const content = cards[index].slice(opening.length).trimStart();
    assert.match(content, /^<span class="card-heading"><span class="feature-badge" aria-hidden="true">/, id);
    assert.ok(content.includes(`<span class="card-title">${title}</span>`), id);
    // 카드에는 설명 글(.card-text)을 두지 않는다. 이름 뒤에는 닫는 태그뿐이다.
    assert.equal(cards[index].includes("card-text"), false, id);
    assert.match(cards[index], /<span class="card-title">[^<]+<\/span><\/span>\s*<\/button>$/, id);
    assert.equal(cards[index].includes("data-action"), false, id);
    // 서버 자료가 연결된 카드에는 준비 중 표시가 없다.
    assert.equal(cards[index].includes('<span class="soon-label">준비 중</span>'), soon, id);
  });

  // 카드 목록에는 스크립트가 찾을 이름이 하나 있고, 카드는 모두 그 목록 안에 있다.
  assert.equal(html.split('id="feature-cards"').length, 2);
  const list = /<ul class="cards" id="feature-cards">[\s\S]*?<\/ul>/.exec(landing)?.[0] ?? "";
  assert.equal(list.split("data-feature=").length - 1, features.length);
  assert.equal(html.split("data-feature=").length - 1, features.length);
  // 기능을 부르는 표시(data-action)를 가진 요소는 문서 어디에도 없다. 카드가 직접 기능을 부른다(chat.js의 runFeature).
  assert.equal(html.split("data-action=").length - 1, 0);
  assert.match(read("../../app/chat_web/assets/chat.js"), /card\.addEventListener\("click", \(\) => runFeature\(card\)\);/);
});

test("패널은 내용을 보여 주는 두 카드에만 있고, 숨긴 채 시작하며 뒤로 버튼·제목·내용 자리만 든다", () => {
  assert.equal(panels.length, paneled.length);
  // 바로 기능을 부르는 네 카드의 패널과 그 안의 시작 버튼은 없앴다.
  for (const [id, , , panel] of features) assert.equal(html.includes(`id="panel-${id}"`), panel, id);
  for (const label of removedStarts) assert.equal(html.includes(label), false, label);
  paneled.forEach(([id, title, soon], index) => {
    const panel = panels[index];
    const opening = `<section class="feature-panel" id="panel-${id}" data-panel="${id}"`
      + ` aria-labelledby="panel-${id}-title" hidden>`;
    assert.ok(panel.startsWith(opening), id);
    assert.equal(html.split(`id="panel-${id}"`).length, 2, id);

    // 제목은 열릴 때 초점을 받는다. Tab 순서에는 들지 않는다.
    const heading = new RegExp(`<h4 class="panel-title" id="panel-${id}-title" data-panel-title tabindex="-1">([\\s\\S]*?)<\\/h4>`).exec(panel)?.[1] ?? "";
    assert.match(heading, /^<span class="feature-badge" aria-hidden="true">/, id);
    assert.ok(heading.trimEnd().endsWith(title), id);
    assert.equal(panel.split("data-panel-title").length, 2, id);
    // 닫기는 제목 앞의 작은 뒤로 버튼이 맡는다(저장소 소유자 요청 2026-12-27). 화살표 그림은 장식이고 이름은 「뒤로」다.
    assert.match(panel, /<div class="panel-head">\s*<button type="button" class="screen-back" data-panel-close><svg\b[^>]*aria-hidden="true"[^>]*><path d="M19 12H5\.5M11 6l-6 6 6 6"\/><\/svg>뒤로<\/button>\s*<h4 /, id);
    assert.equal(panel.split("data-panel-close").length, 2, id);
    // 패널에는 설명 글(.panel-text)을 두지 않는다. 머리줄(뒤로 버튼·제목) 바로 뒤에 내용 자리가 온다.
    assert.equal(panel.includes("panel-text"), false, id);
    assert.match(panel.slice(opening.length), /^\s*<div class="panel-head">[\s\S]*?<\/div>\s*<div data-panel-content aria-live="polite"><\/div>\s*<\/section>$/, id);

    assert.equal(panel.split("data-action=").length - 1, 0, id);
    assert.equal(panel.includes('class="cta"'), false, id);
    assert.equal(panel.includes('<span class="soon-label">준비 중</span>'), soon, id);
    // 조회 패널은 열 때 자료를 불러오므로 시작 버튼이 없다. 버튼은 뒤로 하나다.
    assert.equal(panel.split("<button").length - 1, 1, id);
  });
});

test("패널은 #empty 안, 카드 목록 바로 뒤의 글 흐름에 있고 화면 위에 띄우는 요소를 쓰지 않는다", () => {
  const listEnd = landing.indexOf("</ul>");
  const firstPanel = landing.indexOf('<section class="feature-panel"');
  assert.ok(landing.indexOf('id="feature-cards"') < listEnd);
  assert.ok(listEnd < firstPanel);
  assert.equal(html.split('class="feature-panel"').length - 1, panels.length);
  // 카드 목록과 첫 패널 사이에는 주석 말고 다른 요소가 없다.
  assert.equal(landing.slice(listEnd + "</ul>".length, firstPanel).replace(/<!--[\s\S]*?-->/g, "").trim(), "");

  // 예시 질문 묶음은 구조가 바뀌어도 한 번만 남는다.
  assert.equal(html.includes("<dialog"), false);

  // 화면 보안 정책이 막는 방식과, 스크립트가 붙였다 떼는 표시는 처음 화면에 없다.
  for (const blocked of [/\sstyle=/, /<style\b/, /data-morph/, /view-transition/]) assert.doesNotMatch(html, blocked);
  // 다른 화면 테스트가 지키는 약속: 펫은 #empty 밖에 있고, 예전 버튼 문구는 화면에 없다.
  assert.equal(landing.includes("pet"), false);
  assert.equal(landing.includes("테크모에게 묻기"), false);
  assert.equal(html.includes("가상 학생 졸업 체크"), false);
});

// --- chat.css 읽기 ---------------------------------------------------------------------------

// "머리말 { ... }" 묶음의 안쪽 글자를 돌려준다. 중괄호 짝을 세어 @media와 @keyframes 안의 규칙까지 담는다.
// 같은 머리말의 묶음이 여럿이면 holds 글자를 담은 첫 묶음을 고른다. holds가 없으면 파일에서 가장 먼저 나온 묶음이다.
function block(header, holds) {
  for (let start = styles.indexOf(header); start !== -1; start = styles.indexOf(header, start + header.length)) {
    const open = styles.indexOf("{", start);
    let depth = 0;
    let inner = null;
    for (let index = open; index < styles.length && inner === null; index += 1) {
      if (styles[index] === "{") depth += 1;
      else if (styles[index] === "}") depth -= 1;
      if (depth === 0) inner = styles.slice(open + 1, index).replace(/\s+/g, " ").trim();
    }
    if (inner === null) throw new Error(`${header}: 닫는 중괄호가 없다`);
    if (holds === undefined || inner.includes(holds)) return inner;
  }
  assert.fail(holds === undefined ? header : `${header}: ${holds}`);
}

// [선택자, 선언 글자] 목록. 글자 묶음을 주면 그 안의 규칙만 나눈다.
const split = text => [...text.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => [
  selector.replace(/\s+/g, " ").trim(),
  body.replace(/\s+/g, " ").trim(),
]);
const rules = split(styles);
// 680px 이하 묶음은 여럿이다. 첫 화면의 그림·카드 배치를 줄이는 묶음을 고른다(과목별 진단의 묶음이 파일에서 더 앞에 있다).
const narrowRules = split(block("@media (max-width: 680px)", ".hero-art {"));
const calmRules = [...styles.matchAll(/@media \(prefers-reduced-motion: reduce\) \{([\s\S]*?)\n\}/g)].flatMap(match => split(match[1]));
// 선택자가 정확히 같은 첫 규칙의 선언. 화면 너비 조건 밖의 기본 규칙이 파일에서 먼저 온다.
const first = (selector, list = rules) => list.find(([name]) => name === selector)?.[1] ?? "";
// 선언 글자에서 속성 하나의 값을 꺼낸다.
const value = (body, property) => new RegExp(`(?:^|; )${property}: ([^;]+);`).exec(body)?.[1];
const pixels = text => {
  assert.match(text ?? "", /^\d+px$/, `픽셀 값이 아니다: ${text}`);
  return Number.parseInt(text, 10);
};

test("모바일 로고는 높이 22px로 비율을 유지한다", () => {
  const logo = first(".brand-logo img, .login-brand img");
  assert.equal(value(logo, "height"), "22px");
  assert.equal(value(logo, "min-height"), "22px");
  assert.equal(value(logo, "width"), "auto");
});

test("학생 로그인 버튼은 좁은 화면에서도 글자를 한 줄로 유지한다", () => {
  // 로그인 버튼은 머리글 띠 위 버튼(.band-button)의 규칙을 쓴다(저장소 소유자 요청, 2026-12-20).
  assert.match(html, /<button type="button" class="login band-button" id="demo-login"/);
  assert.equal(value(first(".band-button"), "white-space"), "nowrap");
  assert.equal(value(first(".masthead-actions"), "flex-wrap"), "nowrap");
});

test("로그인 머리글과 화면 설정은 한 줄이고 메인 이동은 메인 머리글에만 연결된다", () => {
  for (const selector of [".masthead-inner", ".login-lang"]) {
    assert.equal(value(first(selector), "flex-wrap"), "nowrap");
  }
  assert.equal(value(first(".login-lang"), "position"), undefined);
  const script = read("../../app/chat_web/assets/chat.js");
  assert.match(script, /querySelector\("#main-screen \.brand"\)\?\.addEventListener\("click"/);
  // 메인 머리글을 찾는 곳은 좁은 화면의 서랍이 뒤 화면을 잠글 때 쓰는 목록(drawerBlocked) 하나다.
  assert.equal([...script.matchAll(/querySelector\("#main-screen \.masthead"\)/g)].length, 1);
  assert.match(script, /const drawerBlocked = \(\) => \[composer, transcript, chatBar, document\.querySelector\("#main-screen \.masthead"\), assistant, document\.querySelector\("#conversation-toast"\)\];/);
  assert.doesNotMatch(script, /querySelector\("\.(?:brand|masthead)"\)/);
});

test("전환 이름은 CSS가 화면이 움직이는 동안에만 주고, 패널이 열리면 카드 목록은 보이지 않는다", () => {
  const named = rules.filter(([, body]) => body.includes("view-transition-name")).map(([selector, body]) => [selector, value(body, "view-transition-name")]);
  const opened = "body[data-feature-direction] :is(.feature-panel:not([hidden]), .feature-screen)";
  const pet = "body:is([data-feature-direction], [data-chat-direction]) .pet-dock";
  // 마지막 이름은 화면 전환 로딩 화면이다. 전환 동안에도 이름을 가진 다른 조각보다 위에 그려지게 한다(screen_loader.test.mjs).
  assert.deepEqual(named, [
    [`.card[data-morph], ${opened}`, "feature-morph"],
    [`.card[data-morph] > .card-heading, ${opened} > .panel-head > .panel-title`, "feature-name"],
    ["body[data-chat-direction] .composer", "chat-composer"],
    ["body[data-chat-direction] .main-welcome", "home-title"],
    ['body[data-chat-direction][data-view="home"] .transcript', "home-body"],
    ['body[data-chat-direction][data-view="chat"] .transcript', "chat-body"],
    [`${pet} > .pet`, "pet-body"],
    [`${pet} > .pet-says`, "pet-says"],
    [".screen-loader", "screen-loader"],
  ]);
  // 로딩 화면을 뺀 이름은 모두 chat.js가 움직이는 동안에만 붙이는 표시가 있어야 생긴다. 괄호 안의 쉼표에서는 선택자를 나누지 않는다.
  for (const [selector] of named.slice(0, -1)) {
    for (const each of selector.split(/, (?![^(]*\))/)) assert.match(each, /\[data-(?:morph|feature-direction|chat-direction)\]/, each);
  }
  // 숨긴 요소는 그려지지 않아 이름을 갖지 않는다. hidden 속성이 display 선언에 지지 않아야 한다.
  assert.equal(first("[hidden]"), "display: none !important;");
  // 같은 이름이 한 화면에 둘 보이지 않게, 패널이 열려 있으면 카드 목록을 그리지 않는다.
  assert.equal(first(".features:has(> .feature-panel:not([hidden])) > .cards"), "display: none;");
});

// 화면이 움직이는 동안의 그림 조각 하나에 걸린 선언을 모은다. when은 뒤로 갈 때만 듣는 규칙을 고르는 표시다.
const partRules = (part, when = "") => rules.filter(([selector]) => selector.split(", ").includes(when ? `html:has(body[${when}])${part}` : part)).map(([, body]) => body).join(" ");
// 조각이 나타나거나 사라지기 시작하는 때와 끝나는 때(초). 한 조각에 움직임이 둘이면 첫째가 그것이다.
function span(part, when) {
  const [, length, delay = "0s"] = /^part-(?:in|out) ([\d.]+s) linear(?: ([\d.]+s))? both/.exec(value(partRules(part), "animation") ?? "") ?? [];
  const back = when ? partRules(part, when) : "";
  const start = Number.parseFloat(value(back, "animation-delay") ?? delay);
  return [start, start + Number.parseFloat(value(back, "animation-duration") ?? length)];
}

test("누른 카드는 카드와 같은 면의 판으로 커지고, 옛 글이 사라진 뒤에 새 글이 제자리에서 나타난다", () => {
  const plate = first("::view-transition-group(feature-morph)");
  assert.equal(value(plate, "background"), "var(--relief-surface)");
  assert.equal(value(plate, "border-radius"), "var(--corner)");
  assert.equal(value(plate, "box-shadow"), "var(--emboss)");
  assert.equal(value(plate, "animation-duration"), ".4s");
  // 판, 아이콘과 이름, 판 안의 그림은 같은 시간 동안 같은 빠르기로 움직인다. 하나라도 다르면 글이 판을 따라 미끄러져 보인다.
  const pace = "cubic-bezier(.3,0,.1,1)";
  const name = first("::view-transition-group(feature-name)");
  for (const group of [plate, name]) assert.deepEqual([value(group, "animation-duration"), value(group, "animation-timing-function")], [".4s", pace]);
  for (const side of ["old", "new"]) assert.ok(value(first(`::view-transition-${side}(feature-morph)`), "animation").endsWith(`, part-still .4s ${pace} both`), side);
  // 그림은 늘이지 않고 판 밖으로 나가지 않는다.
  const images = first("::view-transition-old(feature-morph), ::view-transition-new(feature-morph)");
  assert.equal(value(images, "height"), "100%");
  assert.equal(value(images, "object-fit"), "none");
  assert.equal(value(images, "object-position"), "left top");
  assert.equal(value(first("::view-transition-image-pair(feature-morph)"), "overflow"), "hidden");
  // 이름은 처음부터 새것 하나만 보인다. 배율은 왼쪽 위를 기준으로 준다(chat.js의 growCard가 자리를 적는다).
  assert.equal(value(name, "transform-origin"), "0 0");
  assert.equal(first("::view-transition-old(feature-name)"), "display: none;");
  assert.equal(first("::view-transition-new(feature-name)"), "animation: none;");

  const back = 'data-feature-direction="back"';
  for (const [way, when, whole] of [["열 때", "", .4], ["닫을 때", back, .32]]) {
    const gone = span("::view-transition-old(feature-morph)", when), shown = span("::view-transition-new(feature-morph)", when);
    assert.equal(gone[0], 0, way);
    assert.ok(gone[1] <= shown[0], `${way}: ${gone[1]} <= ${shown[0]}`);
    assert.ok(shown[1] <= whole + 1e-9, `${way}: ${shown[1]} <= ${whole}`);
  }
  // 뒤로 갈 때도 판, 이름, 그림의 시간은 같다.
  const length = part => value(partRules(part, back), "animation-duration");
  for (const part of ["::view-transition-group(feature-morph)", "::view-transition-group(feature-name)"]) assert.equal(length(part), ".32s", part);
  for (const side of ["old", "new"]) assert.match(length(`::view-transition-${side}(feature-morph)`), /, \.32s$/, side);
  // 카드 목록 전체를 흐리게 하거나 큰 판을 밀어 올리던 예전 효과는 남아 있지 않다.
  assert.doesNotMatch(styles, /feature-cards-out|feature-old-out|feature-new-in|chat-rise|chat-lower|chat-fade|chat-surface/);
  assert.equal(rules.some(([selector, body]) => selector.includes("view-transition") && /blur\(/.test(body)), false);
});

test("첫 화면과 채팅 화면 사이에서는 입력 줄 하나만 움직이고, 앞 화면의 글이 사라진 뒤 새 글이 나타난다", () => {
  const row = first("::view-transition-group(chat-composer)");
  assert.deepEqual([value(row, "animation-duration"), value(row, "animation-timing-function")], [".38s", "cubic-bezier(.3,0,.1,1)"]);
  // 두 화면에서 폭이 다른 입력 줄은 늘이거나 줄이지 않고 가운데를 맞춘다.
  const pictures = first("::view-transition-old(chat-composer), ::view-transition-new(chat-composer)");
  assert.deepEqual(["left", "width", "transform"].map(name => value(pictures, name)), ["50%", "auto", "translateX(-50%)"]);
  // 안쪽 여백이 있으면 상자의 가운데와 줄의 가운데가 어긋난다. 대화 화면의 입력 줄은 바깥 여백으로만 띄운다.
  assert.equal(value(first('body[data-view="chat"] .composer'), "padding"), "0");
  for (const [old, fresh] of [["home-title", "chat-body"], ["home-body", "chat-body"], ["chat-body", "home-title"], ["chat-body", "home-body"]]) {
    assert.ok(span(`::view-transition-old(${old})`)[1] <= span(`::view-transition-new(${fresh})`)[0], `${old} → ${fresh}`);
  }
  // 움직이는 것은 입력 줄의 자리뿐이다. 글과 판은 제자리에서 투명도만 바뀐다.
  for (const name of ["home-title", "home-body", "chat-body"]) {
    assert.equal(rules.some(([selector, body]) => selector.includes(`(${name})`) && /transform|translate/.test(body)), false, name);
  }
  // 큰 판의 층 순서는 이름이 아니라 isolation이 지킨다. 유리 판(.layout::before)이 다른 내용 위로 올라오지 않는다.
  assert.ok(rules.some(([selector, body]) => selector === ".layout" && value(body, "isolation") === "isolate"));
});

test("내용을 받는 동안 판은 화면 하나만큼 자리를 지키고, 기다린다는 글은 카드가 다 커진 뒤에 보인다", () => {
  const wait = first('.feature-panel[data-fill="wait"], .feature-screen[data-fill="wait"]');
  assert.deepEqual([value(wait, "min-height"), value(wait, "align-content")], ["100vh", "start"]);
  assert.equal(value(first('[data-fill="wait"] .hint'), "animation"), "part-in .2s linear .5s both");
  // 받은 뒤에는 높이를 붙들지 않는다. 짧은 안내 밑에 빈 자리가 남지 않는다.
  for (const [selector, body] of rules) if (selector.includes('data-fill="show"')) assert.doesNotMatch(body, /height/, selector);
});

test("패널은 자리를 차지하는 상자라 펫·말풍선·입력창 위에 뜨지 않는다", () => {
  const panelRules = rules.filter(([selector]) => /panel/.test(selector));
  assert.ok(panelRules.length > 0);
  for (const [selector, body] of panelRules) {
    assert.doesNotMatch(body, /(?:^|; )(?:position|z-index|inset|top|bottom|transform): /, selector);
  }
  assert.match(first(".feature-panel"), /^display: grid;/);
  // 고정 말풍선도 펫과 함께 화면 좌표로 배치한다. 질문 칸 위에 뜨는 고정 층은 chat.css에 없다. 손글씨 창(handwriting.css)은 입력 줄을 피해 뜬다.
  // 지난 대화 서랍(#conversation-sidebar)과 손잡이(.conversation-edge, 마우스를 올리는 자리는 ::before)는 두 화면 모두에서 화면 왼쪽 끝에 붙는다.
  // 맨 끝의 .page-scroll은 브라우저 기본 막대 대신 띄우는 얇은 스크롤 표시다(저장소 소유자 결정, 2026-12-10).
  // 사용법 버튼(#guide-button)은 2026-12-22부터 캡션처럼 화면 구석에 고정한 44px 네모다. 좁은 채팅 화면에서는 펫 줄로 내려간다.
  assert.deepEqual(rules.filter(([, body]) => body.includes("position: fixed")).map(([selector]) => selector), [".pet-dock", ".campus-backdrop", ".campus-caption", "#guide-button", 'body[data-screen="main"][data-view="chat"] #guide-button', 'body[data-view="chat"] .layout', "#conversation-sidebar", ".conversation-edge", ".conversation-edge::before", "#conversation-toast", 'body[data-view="chat"] .pet-dock', "#conversation-backdrop", '.pet-dock[data-placed="true"], body[data-view="chat"] .pet-dock[data-placed="true"]', ".pet-dock .pet-says", ".conversation-menu", ".confirm-scrim", ".choice-menu", ".guide-tour", ".guide-spot", ".guide-card", ".screen-loader", ".page-scroll"]);

  // 닫기 버튼과 다른 누르는 버튼은 손가락으로 누를 만한 높이다. 패널의 시작 버튼(.cta)과 그 줄(.panel-actions)은 없앴고 규칙도 남지 않았다.
  assert.equal(value(first(".panel-close"), "min-height"), "44px");
  // 뒤로 버튼은 작게 보이지만(34px) 누름 영역은 위아래로 6px씩 넓혀 44px를 넘는다.
  const back = first(".screen-back"), reach = first(".screen-back::after");
  assert.equal(value(back, "position"), "relative");
  assert.equal(value(reach, "position"), "absolute");
  assert.ok(pixels(value(back, "min-height")) - 2 * Number.parseFloat(value(reach, "inset")) >= 44);
  assert.equal(value(back, "min-width"), "44px");
  assert.equal(value(first(".reset, .primary, .check, .login"), "min-height"), "44px");
  assert.doesNotMatch(styles, /\.cta\b|\.panel-actions\b/);
});

test("초점을 받은 버튼과 패널 제목이 좁은 화면의 펫 줄 밑에 숨지 않게 아래쪽 여유를 둔다", () => {
  const margin = value(first(".empty button, .panel-title"), "scroll-margin-block") ?? "";
  assert.match(margin, /^12px calc\(var\(--techmo-dock-height\) \+ 12px\)$/);
  assert.match(first(":root"), /--techmo-dock-height: 184px;/);
  // 위로 벗어난 제목은 판의 위 끝까지 보이게 옮긴다. 함께 적은 규칙보다 뒤에 있어야 이 값이 이긴다.
  const titles = rules.map(([selector]) => selector);
  assert.equal(value(first(".panel-title", rules.filter(([, body]) => body.includes("scroll-margin-top"))), "scroll-margin-top"), "32px");
  assert.ok(rules.findIndex(([, body]) => body.includes("scroll-margin-top")) > titles.indexOf(".empty button, .panel-title"));
  // 부드러운 이동을 문서 전체에 걸지 않는다. 대화 칸의 overscroll-behavior는 다른 속성이다.
  assert.doesNotMatch(styles, /(?<!over)scroll-behavior/);
});

test("도형은 모서리 둥글기만 12초 주기로 바꿔 구슬 꼴과 네모꼴 사이를 오가고, 테크모 그림은 변형하지 않는다", () => {
  const shape = first(".hero-art::before");
  assert.equal(value(shape, "animation"), "shape-morph 12s ease-in-out infinite");
  const bead = value(shape, "border-radius");
  assert.notEqual(bead, undefined);

  const steps = split(block("@keyframes shape-morph"));
  assert.deepEqual(steps.map(([name]) => name), ["0%, 100%", "50%"]);
  // 바꾸는 속성은 border-radius 하나다. 크기·위치·색은 그대로다.
  for (const [name, body] of steps) assert.match(body, /^border-radius: [^;]+;$/, name);
  const [start, middle] = steps.map(([, body]) => value(body, "border-radius"));
  // 시작과 끝은 멈춰 있을 때의 구슬 꼴과 같다. 움직임을 꺼도 모양이 튀지 않는다.
  assert.equal(start, bead);
  // 구슬 꼴은 모서리마다 둥글기가 다르고, 네모꼴은 네 모서리가 같으며 구슬 꼴보다 덜 둥글다.
  const corners = text => text.split(" / ").map(side => side.split(" ").map(part => Number.parseFloat(part)));
  const [beadWide, beadTall] = corners(start);
  const [squareWide, squareTall] = corners(middle);
  for (const side of [beadWide, beadTall, squareWide, squareTall]) assert.equal(side.length, 4);
  assert.ok(new Set(beadWide).size > 1 && new Set(beadTall).size > 1);
  assert.equal(new Set(squareWide).size, 1);
  assert.equal(new Set(squareTall).size, 1);
  assert.ok(squareWide[0] < Math.min(...beadWide) && squareTall[0] < Math.min(...beadTall));

  // 그림과 그림 자리에는 움직임을 걸지 않는다.
  for (const selector of [".hero-art", ".hero-art img"]) {
    assert.doesNotMatch(first(selector), /animation|transform|transition/, selector);
  }
  assert.equal(rules.filter(([, body]) => body.includes("shape-morph")).length, 1);
});

test("390px 묶음은 그림을 120px 이하로 줄여 제목 옆에 놓고 카드의 간격·패딩을 줄인다", () => {
  const narrow = selector => first(selector, narrowRules);

  // 그림: 기본 240px 자리에서 120px 이하 고정 폭으로. 소개 글 묶음의 상자를 없애 제목과 같은 줄에 선다.
  assert.match(first(".hero-art"), /flex: 0 1 240px;/);
  assert.ok(pixels(value(narrow(".hero-art"), "width")) <= 120);
  assert.equal(value(narrow(".hero-art"), "flex"), "none");
  assert.equal(narrow(".hero-copy"), "display: contents;");
  assert.equal(value(narrow(".hero"), "flex-wrap"), "wrap");
  // 순서: 제목(0) → 그림(1) → 설명(2) → 버튼(3). 설명과 버튼은 한 줄을 다 쓴다.
  assert.equal(value(narrow(".hero h2"), "order"), undefined);
  assert.equal(value(narrow(".hero-art"), "order"), "1");
  assert.equal(value(narrow(".hero-copy p"), "order"), "2");
  assert.equal(value(narrow(".hero-actions"), "order"), "3");
  for (const selector of [".hero-copy p", ".hero-actions"]) assert.equal(value(narrow(selector), "flex"), "1 1 100%", selector);

  // 간격과 패딩은 기본 규칙보다 작다.
  assert.ok(pixels(value(narrow(".empty"), "gap")) < pixels(value(first(".empty"), "gap")));
  assert.ok(pixels(value(narrow(".cards"), "gap")) < pixels(value(first(".cards"), "gap")));
  assert.ok(pixels(value(narrow(".card"), "padding")) < pixels(value(first(".card"), "padding")));
  assert.ok(pixels(value(narrow(".card"), "gap")) < pixels(value(first(".card"), "gap")));
  assert.equal(value(narrow(".card"), "min-height"), "0");
  // 카드에는 아이콘과 이름만 있어 높이를 내용에 맡긴다. 어느 폭에서도 최소 높이를 주지 않고, 내용은 세로 가운데에 둔다.
  assert.deepEqual([...new Set(rules.filter(([selector]) => selector === ".card").map(([, body]) => value(body, "min-height") ?? "없음"))].sort(), ["0", "없음"]);
  assert.equal(value(first(".card"), "min-height"), undefined);
  assert.equal(value(first(".card"), "justify-content"), "center");
  assert.ok(pixels(value(narrow(".feature-panel"), "padding")) < 18);
  // 카드는 390px에서 두 줄, 더 좁으면 한 줄이다. 칸의 최소 폭이 화면 폭을 넘지 않는다.
  assert.equal(value(narrow(".cards"), "grid-template-columns"), "repeat(auto-fit, minmax(min(150px, 100%), 1fr))");

  // 소개 글은 자르지 않는다. 글자 크기만 조금 줄이고, 읽을 수 있는 크기를 지킨다.
  const size = selector => Number.parseFloat(`0${value(narrow(selector), "font-size")?.replace("rem", "")}`);
  assert.ok(size(".hero-copy p") >= 0.9 && size(".hero-copy p") < 1);
  // 카드와 패널의 설명 글은 화면에서 뺐다. 그 글의 규칙(.card-text·.panel-text)은 어느 폭에도 없다.
  assert.deepEqual(rules.map(([selector]) => selector).filter(selector => /\.(?:card|panel)-text\b/.test(selector)), []);
  // 상단의 긴 학생 이름만 말줄임하고 설명 글은 끝까지 보여 준다.
  for (const [selector, body] of rules) {
    if (["#demo-label", ".conversation-title"].includes(selector)) continue;
    assert.doesNotMatch(body, /line-clamp|text-overflow|max-lines/, selector);
  }
  for (const [selector, body] of narrowRules) {
    assert.doesNotMatch(body, /display: none|visibility|overflow: hidden/, selector);
  }
});

test("움직임 줄이기 설정은 도형·펫·대기 점·카드 전환의 움직임을 모두 끈다", () => {
  // 묶음은 네 곳이다: 장식과 화면 전환, 서랍·카드·가이드, 테크모 그림, 스크롤 표시.
  assert.equal(styles.split("prefers-reduced-motion").length, 5);
  assert.ok(calmRules.length >= 2);
  for (const [selector, body] of calmRules) assert.match(body, /(?:animation|transition|transform): none(?: !important)?;/, selector);

  const stopped = calmRules.flatMap(([selector]) => selector.split(", "));
  // 묶음 밖에서 움직임을 거는 요소는 모두 이 목록에 있어야 한다. 새 움직임을 넣고 끄는 것을 잊으면 여기서 걸린다.
  const moving = rules
    .filter(([, body]) => /(?:^|; )animation: (?!none)/.test(body))
    .flatMap(([selector]) => selector.split(", "));
  assert.ok(moving.includes(".hero-art::before"));
  for (const selector of moving) {
    // 화면 전환 로딩 화면의 안전장치(boot)는 움직임이 아니라 8초 뒤 층을 걷는 예약이다. 스크립트가 돌지 않는 화면에서 설정과 상관없이 남아야 한다.
    if (selector === '.screen-loader[data-state="boot"]') continue;
    // 자세·상태 조건이 붙은 선택자(.pet-dock[data-pose="quiet"] .pet-hop)는 마지막 요소 이름으로 찾는다.
    const target = selector.includes("::view-transition-") ? selector.slice(selector.indexOf("::view-transition-")) : selector.split(" ").at(-1);
    assert.ok(stopped.includes(selector) || stopped.includes(target) || (/::view-transition-(old|new|group)/.test(target) && stopped.includes(target.replace(/\([^)]*\)/, "(*)"))), `${selector}의 움직임을 끄는 규칙이 없다`);
  }
  for (const pseudo of ["::view-transition-group(*)", "::view-transition-old(*)", "::view-transition-new(*)"]) {
    assert.ok(stopped.includes(pseudo), pseudo);
  }
  // 상태를 따라가는 움직임(transition)은 이 표에 있는 것뿐이다. 표의 선택자는 모두 움직임 줄이기 묶음에서 transition: none으로 끈다.
  const transitions = new Map([
    ["button.card", ["transform .18s ease-out, background-color .18s ease-out, border-color .18s ease-out"]],
    // 지난 대화 서랍(저장소 소유자 결정, 2026-12-10). 넓은 화면에서는 손잡이 모양에서 판으로 넓어지며 미끄러져 나오고(transform과 가린 자리),
    // 좁은 화면에서는 통째로 미끄러진다. 판 안의 글은 옅어지며 나타나고, 손잡이는 옅어지며 사라진다.
    ["#conversation-sidebar", ["transform .36s cubic-bezier(.2, .8, .2, 1), clip-path .36s cubic-bezier(.2, .8, .2, 1)", "transform .35s ease"]],
    ["#conversation-sidebar > *", ["opacity .2s ease"]],
    [".conversation-edge", ["opacity .2s ease, width .2s ease"]],
    // 가이드 모드의 밝은 자리는 다음 대상으로 미끄러져 옮겨 간다. 움직임 줄이기에서는 바로 옮긴다.
    [".guide-spot", ["top .26s ease, left .26s ease, width .26s ease, height .26s ease"]],
    // 스크롤 표시는 마우스를 올리면 조금 굵어지고 또렷해진다.
    [".page-scroll-thumb", ["opacity .2s ease, width .2s ease"]],
  ]);
  for (const [selector, body] of rules) {
    if (!/(?:^|; )transition(?:-[a-z]+)?: /.test(body)) continue;
    assert.doesNotMatch(body, /(?:^|; )transition-[a-z]+: /, selector);
    const declared = value(body, "transition");
    if (declared === "none") for (const name of selector.split(", ")) assert.ok(transitions.has(name), `${name}: 표에 없는 선택자의 transition을 끈다`);
    else assert.ok(transitions.get(selector)?.includes(declared), `${selector}: ${declared}`);
  }
  for (const [name, kinds] of transitions) {
    for (const kind of kinds) assert.ok(rules.some(([selector, body]) => selector === name && value(body, "transition") === kind), `${name}: ${kind}`);
    assert.ok(calmRules.some(([selector, declarations]) => selector.split(", ").includes(name) && value(declarations, "transition") === "none"), `${name}의 transition을 끄는 규칙이 없다`);
  }
});

// --- UI_NOTES.md 읽기 ------------------------------------------------------------------------

test("설계 문서가 펫·말풍선·패널·모핑을 지금 화면대로 설명하고, 다른 테스트가 찾는 문구를 남긴다", () => {
  for (const kept of ["## 테크모 펫과 말풍선", "## 기능 카드와 패널", "## 로그인과 카드 움직임", "## 캠퍼스 사진 배경", "공식 원문 보기"]) {
    assert.ok(notes.includes(kept), kept);
  }
  // 화면과 스크립트가 함께 지키는 이름이 문서에도 같은 글자로 적혀 있다.
  for (const name of ["data-feature", "data-panel", "data-panel-title", "data-panel-close", "data-morph", "feature-morph", "login-rise", "login-float", "data-restored"]) {
    assert.ok(notes.includes(name), name);
  }
  for (const [, title] of features) assert.ok(notes.includes(title), title);
  // 없앤 왼쪽 비서와 자세 그림 세 장에 대한 설명은 남지 않는다.
  for (const gone of ["## 테크모 비서", "자세 그림 세 장", "예시 질문 아래(채팅 왼쪽)", "160×184px"]) {
    assert.equal(notes.includes(gone), false, gone);
  }
});
