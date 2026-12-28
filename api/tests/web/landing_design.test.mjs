// 화면 파일과 가상 응답으로 디자인과 기존 기능을 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8");
const script = read("assets/chat.js");
const styles = read("assets/chat.css");
const html = read("index.html");
// 규칙마다 감싼 @media·@supports·@keyframes 머리말을 context로 기억한다. 예전 읽기 함수는 조건을 지워
// @supports not 안의 대체 값이나 좁은 화면 값이 기본 값을 덮어썼다.
function parse(text, context = []) {
  const found = [];
  let cursor = 0;
  while (cursor < text.length) {
    const open = text.indexOf("{", cursor);
    if (open === -1) break;
    const header = text.slice(cursor, open).trim();
    let depth = 1;
    let close = open + 1;
    while (depth && close < text.length) {
      if (text[close] === "{") depth += 1;
      else if (text[close] === "}") depth -= 1;
      close += 1;
    }
    assert.equal(depth, 0, "CSS 중괄호 짝");
    const body = text.slice(open + 1, close - 1);
    if (/^@(media|supports|keyframes)\b/.test(header)) found.push(...parse(body, [...context, header]));
    else found.push({
      context,
      selectors: header.split(",").map(part => part.trim().replace(/\s+/g, " ")),
      declarations: body.split(";").map(line => line.trim()).filter(Boolean).map(line => {
        const colon = line.indexOf(":");
        return [line.slice(0, colon).trim(), line.slice(colon + 1).trim()];
      }),
    });
    cursor = close;
  }
  return found;
}
const rules = parse(styles.replace(/\/\*[\s\S]*?\*\//g, ""));
// 기본 환경: 1280px 화면, 흐림 지원, 움직임 줄이기 꺼짐, 테마 속성 없음, 시스템 라이트.
// theme은 html의 data-theme 값이다("light"·"dark", 없으면 undefined). scheme은 시스템 설정(prefers-color-scheme)이다.
const desktop = { width: 1280, supports: true, motion: false, theme: undefined, scheme: "light" };
function applies(context, env) {
  return context.every(header => {
    if (header.startsWith("@keyframes")) return false;
    if (header.startsWith("@supports not")) return !env.supports;
    if (header.startsWith("@supports")) return env.supports;
    if (header.includes("prefers-reduced-motion")) return env.motion;
    if (header.includes("prefers-color-scheme: dark")) return env.scheme === "dark";
    const limits = [...header.matchAll(/\((min|max)-width:\s*(\d+)px\)/g)];
    return limits.length > 0 && limits.every(([, kind, pixels]) =>
      kind === "min" ? env.width >= Number(pixels) : env.width <= Number(pixels));
  });
}
// 색 이름표는 세 블록에 있다. 라이트 기본(:root), 직접 고른 다크(:root[data-theme="dark"]),
// 속성이 없을 때의 시스템 다크(@media (prefers-color-scheme: dark) 안 :root:not([data-theme])).
const rootRules = rules.filter(rule => rule.context.length === 0 && rule.selectors.includes(":root"));
const darkAttrRules = rules.filter(rule => rule.context.length === 0 && rule.selectors.includes(':root[data-theme="dark"]'));
const darkSystemRules = rules.filter(rule => rule.context.length === 1 && rule.context[0].includes("prefers-color-scheme: dark")
  && rule.selectors.includes(":root:not([data-theme])"));
const themeRules = [...rootRules, ...darkAttrRules, ...darkSystemRules];
const customProperties = list => list.flatMap(rule => rule.declarations).filter(([name]) => name.startsWith("--"));
const variables = new Map(customProperties(rootRules));
const darkAttrVariables = new Map([...variables, ...customProperties(darkAttrRules)]);
const darkSystemVariables = new Map([...variables, ...customProperties(darkSystemRules)]);
const isDark = env => env.theme === "dark" || (env.theme === undefined && env.scheme === "dark");
function variablesFor(env = {}) {
  env = { ...desktop, ...env };
  if (env.theme === "dark") return darkAttrVariables;
  if (env.theme === undefined && env.scheme === "dark") return darkSystemVariables;
  return variables;
}
// 대비 검사를 돌리는 테마 네 가지. 직접 고른 라이트는 시스템이 다크여도 라이트다.
const themes = [
  { theme: undefined, scheme: "light" }, { theme: "light", scheme: "dark" },
  { theme: "dark", scheme: "light" }, { theme: undefined, scheme: "dark" },
];
const themeName = env => env.theme === "dark" ? "dark" : isDark(env) ? "system-dark" : env.theme === "light" ? "light" : "system-light";
const lightEnv = themes[0];
const darkEnv = themes[2];
const systemDarkEnv = themes[3];
function find(selector, names, env = {}) {
  env = { ...desktop, ...env };
  let value;
  let important = false;
  for (const rule of rules) {
    if (!rule.selectors.includes(selector) || !applies(rule.context, env)) continue;
    for (const [name, candidate] of rule.declarations) {
      // 브라우저처럼 !important 선언은 뒤의 일반 선언에 지지 않는다.
      if (!names.includes(name) || (important && !candidate.endsWith("!important"))) continue;
      value = candidate;
      important = candidate.endsWith("!important");
    }
  }
  return value;
}
function declared(selector, names, fallback, env = {}) {
  const value = find(selector, names, env) ?? (fallback ? find(fallback, names, env) : undefined);
  assert.notEqual(value, undefined, selector + " 선언 없음 " + names.join("/"));
  return value;
}

test("소개 배지에는 장식 점이 없고 테마 버튼은 화면 폭과 관계없이 44px 둥근 네모다", () => {
  assert.ok(!rules.some(rule => rule.selectors.includes(".intro-badge::before")));
  // 저장소 소유자 요청(2026-12-20): 머리글 버튼의 둥근 정도를 줄였다. 테마 버튼도 원(50%)이 아니라 다른 머리글 버튼과 같은 14px 모서리다.
  for (const width of [320, 390, 680, 1440]) {
    for (const size of ["width", "height"]) {
      assert.equal(declared(".band-button.theme-pill", [size], undefined, { width }), "44px");
    }
    assert.equal(declared(".band-button", ["border-radius"], undefined, { width }), "14px");
    assert.equal(declared(".band-button.theme-pill", ["padding"], undefined, { width }), "0");
  }
  assert.ok(!rules.some(rule => rule.selectors.some(selector => selector.includes("theme-pill")) && rule.declarations.some(([name]) => name === "border-radius")));
});

test("390px에서 채팅 상태가 남아도 로그인 머리글과 푸터를 숨기거나 스크롤을 막지 않는다", () => {
  const width = 390;
  const mainChat = 'body[data-screen="main"][data-view="chat"]';
  const chatRules = rules.filter(rule => applies(rule.context, { ...desktop, width }))
    .flatMap(rule => rule.selectors)
    .filter(selector => selector.includes('[data-view="chat"]'));
  for (const target of [".brand-name", ".site-footer"]) {
    const selectors = chatRules.filter(selector => selector.endsWith(` ${target}`));
    assert.deepEqual(selectors, [`${mainChat} ${target}`]);
  }
  assert.equal(declared(mainChat, ["overflow"], undefined, { width }), "hidden");
  assert.equal(find('body[data-view="chat"]', ["overflow"], { width }), undefined);
});

test("CSS 읽기 함수는 @supports not과 화면 너비 조건을 기본 값과 구별한다", () => {
  const sample = parse(".a { color: red; } @media (max-width: 480px) { .a { color: blue; } } @supports not (x: y) { .a { color: green; } } @keyframes k { to { color: pink; } }");
  assert.deepEqual(sample.map(rule => rule.context), [[], ["@media (max-width: 480px)"], ["@supports not (x: y)"], ["@keyframes k"]]);
  assert.equal(applies(sample[1].context, { ...desktop, width: 390 }), true);
  assert.equal(applies(sample[1].context, desktop), false);
  assert.equal(applies(sample[2].context, desktop), false);
  assert.equal(applies(sample[2].context, { ...desktop, supports: false }), true);
  assert.equal(applies(sample[3].context, desktop), false);
  // 실제 파일의 흐림 대체 블록(@supports not)은 유리 판(.layout::before) 하나만 바꾼다(저장소 소유자 요청, 2026-12-20).
  // 말풍선·카드 같은 음양각 면(#264)은 불투명이라 흐림 지원 여부로 값이 갈리지 않는다. 좁은 화면 값은 예전처럼 기본 값을 덮지 않는다.
  assert.deepEqual(rules.filter(rule => rule.context.some(header => header.startsWith("@supports not"))).flatMap(rule => rule.selectors), [".layout::before"]);
  assert.equal(declared(".layout::before", ["background"]), "var(--glass-plate)");
  assert.equal(declared(".layout::before", ["background"], undefined, { supports: false }), "var(--glass-plate-solid)");
  assert.equal(declared(".reply", ["background"]), "var(--relief-surface)");
  assert.equal(declared(".reply", ["background"], undefined, { supports: false }), "var(--relief-surface)");
  assert.equal(find(".mode-pill-label", ["display"]), undefined);
  assert.equal(declared(".mode-pill-label", ["display"], undefined, { width: 480 }), "none");
});
function resolve(value, env = {}) {
  const map = variablesFor(env);
  for (let i = 0; i < 8 && /var\(/.test(value); i++) {
    value = value.replace(/var\((--[\w-]+)\)/g, (_, name) => {
      assert.ok(map.has(name), name);
      return map.get(name);
    });
  }
  return value;
}
function colors(value, env = {}) {
  value = resolve(value, env);
  if (value === "transparent" || value === "none") return [[0, 0, 0, 0]];
  return [...value.matchAll(/#[0-9a-f]{6}|rgba\([\d.,]+\)/gi)].map(([color]) => {
    if (color.startsWith("#")) return [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)).concat(1);
    return color.slice(5, -1).split(",").map(Number);
  });
}
const blend = (front, back) => front.slice(0, 3).map((channel, i) => channel * front[3] + back[i] * (1 - front[3]));
function luminance(color) {
  return color.map(channel => channel / 255)
    .map(channel => channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4)
    .reduce((sum, channel, i) => sum + channel * [.2126, .7152, .0722][i], 0);
}
function contrast(first, second) {
  const x = luminance(first);
  const y = luminance(second);
  return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
}

test("대비 계산과 반투명 합성이 알려진 값과 맞는다", () => {
  assert.equal(contrast([0, 0, 0], [255, 255, 255]), 21);
  assert.equal(contrast([255, 255, 255], [255, 255, 255]), 1);
  assert.deepEqual(blend([255, 255, 255, .5], [0, 0, 0]), [127.5, 127.5, 127.5]);
});

// 글자 뒤 면 → 그 면이 놓인 면. 사진은 맨 아래에 깐다. 큰 판은 사진이 비치는 유리 판(.layout::before, 저장소 소유자 요청 2026-12-20)이고,
// 그 위의 카드·말풍선 같은 음양각 면(#264)은 불투명이라 사진 가정이 글자 대비를 바꾸지 않는다. 채팅 화면의 대화 영역은 투명이고 같은 유리 판 위에 놓인다.
// 입력 안내 줄(.composer-meta)은 큰 판 없이 사진 바로 위로 계산한다.
const chatSurface = 'body[data-view="chat"] .chat';
const parents = {
  [chatSurface]: ".layout::before",
  ".login-safety::before":".login-safety",
  ".composer-row":".composer", ".composer textarea":".composer-row", ".mode-pill":".composer-row",
  ".status:not(:empty)":".layout::before",
  ".conversation-item":"#conversation-sidebar", '.conversation-item[aria-current="true"]':"#conversation-sidebar",
  "#conversation-sidebar > button":"#conversation-sidebar", "#conversation-sidebar button:hover":"#conversation-sidebar",
  "#conversation-sidebar .conversation-item button:hover":".conversation-item",
  ".conversation-note":"#conversation-sidebar", ".campus-site-links--compact":"#conversation-sidebar",
  ".choice-menu-item:hover":".choice-menu", '.choice-menu-item[aria-checked="true"]':".choice-menu",
  ".composer textarea:hover":".composer-row", ".attach-button":".composer-row", ".attach-button:hover":".composer-row",
  ".card.soon":".layout::before", ".fallback":".reply", ".poster-result.unconfirmed":".reply", ".graduation thead th":".graduation table", ".graduation .item th":".graduation table", ".graduation .item td":".graduation table", "[data-panel-content] > .panel-action":".feature-panel", "[data-panel-content] > .panel-action:hover":".feature-panel",
  "#login-form input":".login-card", "#login-form input:focus":".login-card", "#demo-student-list button":".login-card", "#demo-student-list button:hover":".login-card", ".login-safety":".login-card", ".login-submit":".login-card",
  ".card":".layout::before", "button.card:hover:not([data-restored])":".layout::before", ".feature-panel":".layout::before", ".chat":".layout::before", ".composer":".layout::before", "textarea":".composer", ".primary":".composer", ".primary:not(:disabled):hover":".composer", ".reply":".layout::before", ".question":".layout::before",
  ".band-button":".masthead", ".band-button:not(:disabled):hover":".masthead", ".band-button.login":".masthead", ".band-button.login:not(:disabled):hover":".masthead",
  '.band-button[aria-expanded="true"]':".masthead", ".panel-close":".feature-panel", ".panel-close:hover":".feature-panel", ".feature-screen":".layout::before", ".screen-back":".feature-screen", ".screen-back:hover":".feature-screen", ".check":".reply", ".check:not(:disabled):hover":".reply", ".evidence":".reply", ".graduation table":".reply", ".error":".reply", ".badge.met":".reply", ".badge.short":".reply", ".badge.needs-check":".reply", ".reading":".reply", ".reading textarea":".reading", ".biskit .program":".reply", ".poster-result":".reply",
};
// 채팅 화면에서는 큰 판 대신 대화 영역이 말풍선·상태 줄·안내 줄 뒤의 큰 면이다.
const chatParents = { ...parents, ".reply": chatSurface, ".question": chatSurface, ".status:not(:empty)": chatSurface, ".composer-meta": chatSurface };
// 사진 위로 면을 차례로 합성한다. 사진의 가장 밝은 부분은 흰색(#FFFFFF)으로 가정한다.
function fills(selector, photo, map = parents, env = {}) {
  const backing = map[selector] ? fills(map[selector], photo, map, env) : [photo];
  const paint = colors(declared(selector,["background","background-color"], selector === ".composer textarea:hover" ? ".composer textarea" : undefined, env), env);
  assert.ok(paint.length,selector);
  return backing.flatMap(back => paint.map(front => blend(front,back)));
}
// 테마를 정하지 않으면 네 테마를 모두 계산한다. 흐림 미지원·움직임 줄이기 같은 다른 조건은 env로 함께 넘긴다.
const looks = env => "scheme" in env ? [env] : themes.map(look => ({ ...env, ...look }));
function checkText(pairs, map = parents, env = {}) {
  const failures = [];
  for (const look of looks(env)) {
    for (const photo of [[4, 20, 38], [255, 255, 255]]) {
      for (const [inkSelector, backSelector] of pairs) {
        for (const background of fills(backSelector, photo, map, look)) {
          const foreground = colors(declared(inkSelector, ["color"], undefined, look), look)[0];
          const ratio = contrast(blend(foreground, background), background);
          if (ratio < 4.5) failures.push(`${themeName(look)} ${inkSelector} on ${backSelector} ${ratio.toFixed(2)}`);
        }
      }
    }
  }
  assert.deepEqual(failures, []);
}

test("CSS 읽기 함수는 시스템 다크 조건과 테마 속성을 구별한다", () => {
  assert.equal(applies(["@media (prefers-color-scheme: dark)"], { ...desktop, scheme: "dark" }), true);
  assert.equal(applies(["@media (prefers-color-scheme: dark)"], desktop), false);
  assert.equal(isDark({ theme: "light", scheme: "dark" }), false);
  assert.equal(isDark({ theme: "dark", scheme: "light" }), true);
  assert.equal(isDark({ theme: undefined, scheme: "dark" }), true);
  assert.equal(variablesFor({ theme: "light", scheme: "dark" }), variables);
  assert.equal(variablesFor(systemDarkEnv), darkSystemVariables);
  assert.equal(resolve("var(--ink)"), "#0A2540");
  assert.equal(resolve("var(--ink)", darkEnv), "#E8EEF6");
  assert.equal(resolve("var(--ink)", systemDarkEnv), "#E8EEF6");
});

test("모든 색은 세 이름표 블록에만 선언하고, 라이트·다크 이름표는 피드백 값과 같다", () => {
  for (const rule of rules.filter(rule => !themeRules.includes(rule))) for (const [, value] of rule.declarations) assert.doesNotMatch(value.replace(/var\(--[\w-]+\)/g, ""), /#[0-9a-f]{3,8}\b|\brgba?\(/i);
  // :root는 색 블록 말고도 배치 변수(--pet-reserve) 블록이 하나 더 있다. 그 블록에는 색이 없다.
  assert.equal(rootRules.length, 2);
  assert.ok(rootRules[1].declarations.every(([name]) => ["--pet-reserve", "--chat-header-height"].includes(name)));
  assert.equal(darkAttrRules.length, 1);
  assert.equal(darkSystemRules.length, 1);
  const light = { "--bg": "#F5F8FC", "--surface": "#FFFFFF", "--text": "#0A2540", "--text-muted": "#4A5D75", "--accent": "#005B96",
    "--sky-text": "#0071A4", "--sky": "#00A3D9", "--yellow": "#FFD100", "--coral": "#FF7A59", "--success": "#0F7A43", "--warning": "#9A5B00", "--danger": "#C62F2F" };
  const dark = { "--bg": "#0B1626", "--surface": "#13233A", "--raised": "#1A2B44", "--text": "#E8EEF6", "--text-muted": "#9DB0C7", "--accent": "#3DB8E8",
    "--yellow": "#FFD100", "--coral": "#FF8F73", "--success": "#4ADE80", "--warning": "#FBBF24", "--danger": "#F87171" };
  for (const [name, value] of Object.entries(light)) assert.equal(variables.get(name), value, `light ${name}`);
  for (const map of [darkAttrVariables, darkSystemVariables]) for (const [name, value] of Object.entries(dark)) assert.equal(map.get(name), value, `dark ${name}`);
  // 학교 색과 역할 변수의 연결. 하늘색 #00A3D9는 글자·테두리 색으로 쓰지 않는다.
  for (const [name, value] of Object.entries({ "--blue": "#005B96", "--navy": "#0A2540", "--edge-strong": "#6E8098" })) assert.equal(variables.get(name), value);
  for (const [name, target] of Object.entries({ "--ink": "--text", "--muted": "--text-muted", "--link-ink": "--sky-text", "--good": "--success", "--warn": "--warning", "--bad": "--danger" })) {
    assert.equal(variables.get(name), `var(${target})`, name);
  }
  for (const rule of rules) for (const [name, value] of rule.declarations) {
    if (["color", "border", "border-color", "outline", "outline-color", "stroke"].includes(name) || name.startsWith("border-")) assert.doesNotMatch(value, /var\(--sky\)/, rule.selectors.join(","));
  }
  // 노란 글자는 불투명 남색 면 위 준비 중 표시뿐이다. 사진 위 제목 강조는 흰 글자에 노란 밑줄이다.
  const yellowText = rules.filter(rule => rule.declarations.some(([name, value]) => name === "color" && value === "var(--yellow)")).flatMap(rule => rule.selectors);
  assert.deepEqual(yellowText, [".soon-label"]);
  for (const selector of [".login-intro em", ".main-title-fallback em"]) {
    assert.equal(declared(selector, ["color"]), "var(--white)", selector);
    assert.match(declared(selector, ["text-decoration"]), /var\(--yellow\)/, selector);
  }
  assert.equal(declared(".soon-label", ["background"]), "var(--navy)");
});

test("두 다크 블록은 같은 선언을 같은 순서로 적고, color-scheme을 테마에 맞춘다", () => {
  assert.deepEqual(darkAttrRules[0].declarations, darkSystemRules[0].declarations);
  for (const [name] of customProperties(darkAttrRules)) assert.ok(variables.has(name), `라이트에 없는 이름 ${name}`);
  const scheme = list => list.flatMap(rule => rule.declarations).filter(([name]) => name === "color-scheme").map(([, value]) => value);
  assert.deepEqual(scheme(rootRules), ["light"]);
  assert.deepEqual(scheme(darkAttrRules), ["dark"]);
  assert.deepEqual(scheme(darkSystemRules), ["dark"]);
  // 시스템 다크 조건은 이 블록 하나에만 쓴다. 말풍선도 같은 블록이 --pet-bubble을 바꾼다.
  assert.deepEqual(rules.filter(rule => rule.context.some(header => header.includes("prefers-color-scheme"))), darkSystemRules);
  assert.equal(darkAttrVariables.get("--pet-bubble"), "var(--pet-bubble-dark)");
  // 라이트 값과 다른 값은 라이트 블록에 그대로 남지 않는다. 다크는 라이트를 덮어쓰기만 한다.
  assert.ok(customProperties(darkAttrRules).every(([name, value]) => variables.get(name) !== value || name === "--yellow"));
});

test("라이트·다크와 밝고 어두운 사진 양쪽에서 글자 대비가 4.5 이상이다", () => {
  checkText([
    [":root",":root"],[".masthead",".masthead"],[".band-button",".band-button"],[".band-button:not(:disabled):hover",".band-button:not(:disabled):hover"],[".band-button.login",".band-button.login"],
    [".band-button.login:not(:disabled):hover",".band-button.login:not(:disabled):hover"],['.band-button[aria-expanded="true"]','.band-button[aria-expanded="true"]'],
    [".login-card",".login-card"],[".login-help",".login-card"],["#login-form label",".login-card"],["#login-form input","#login-form input"],["#login-form input::placeholder","#login-form input"],["#login-form input::placeholder","#login-form input:focus"],["#login-error",".login-card"],[".browse-main",".login-card"],
    [".login-safety",".login-safety"],["#demo-student-list strong","#demo-student-list button"],["#demo-student-list button","#demo-student-list button"],["#demo-student-list strong","#demo-student-list button:hover"],["#demo-student-list button","#demo-student-list button:hover"],
    [".card-title",".card"],[".card-title","button.card:hover:not([data-restored])"],[".panel-title",".feature-panel"],[".panel-close",".panel-close"],[".panel-close:hover",".panel-close:hover"],[".screen-back",".screen-back"],[".screen-back",".screen-back:hover"],[".panel-title",".feature-screen"],[".status",".status:not(:empty)"],
    [".reply",".reply"],[".evidence h3",".evidence"],[".evidence .date",".evidence"],[".evidence .source-link",".evidence"],[".graduation caption",".graduation table"],[".graduation .source",".graduation table"],[".graduation .shortfall",".graduation table"],
    [".badge.met",".badge.met"],[".badge.short",".badge.short"],[".badge.needs-check",".badge.needs-check"],[".error",".error"],[".retry",".error"],
    [".reading textarea",".reading textarea"],[".reading textarea::placeholder",".reading textarea"],[".source-link",".reply"],[".source-link",".biskit .program"],[".source-link",".feature-panel"],[".source-link",".poster-result"],
    [".composer textarea",".composer textarea"],[".composer textarea::placeholder",".composer textarea"],[".composer p",".composer-meta"],[".attach-clear",".composer-meta"],
    [".conversation-menu",".conversation-menu"],[".conversation-menu-item.danger",".conversation-menu"],[".confirm-box",".confirm-box"],[".confirm-actions .confirm-delete",".confirm-actions .confirm-delete"],
    // 글자 링크(.campus-site-link)는 대화 목록의 작은 묶음에만 있다. 두 바닥은 카드 줄(퀵링크)만 담고 같은 띠(.site-footer)를 쓴다.
    [".campus-site-link", ".campus-site-links--compact"],
    [".site-footer .campus-site-label", ".site-footer"], [".site-footer p", ".site-footer"],
    [".login-submit",".login-submit"],[".primary",".primary"],[".primary:not(:disabled):hover",".primary:not(:disabled):hover"],[".pet-says",".pet-says"],["#login-pet-line","#login-pet-line"],
  ]);
  // 손글씨 필기 패드(#134)는 2026-12-22에 없앴다. 패드의 면·글자 규칙은 CSS에 남아 있지 않다.
  assert.equal(rules.some(rule => rule.selectors.some(selector => /handwriting/.test(selector))), false);
  // 카드와 패널의 설명 글(.card-text·.panel-text)은 화면에서 뺐다(저장소 소유자 요청 2026-12-21). 그 글을 담던 요소도, 글자색을 주던 규칙도 남아 있지 않다.
  assert.equal(rules.some(rule => rule.selectors.some(selector => /\.(?:card|panel)-text\b/.test(selector))), false);
  assert.doesNotMatch(html + script, /\b(?:card|panel)-text\b/);
  for (const id of ["login-site-footer", "main-site-footer"]) {
    const footer = new RegExp(`<footer class="site-footer" id="${id}">[\\s\\S]*?</footer>`).exec(html)?.[0] ?? "";
    assert.ok(footer, id);
    assert.doesNotMatch(footer, /campus-site-link\b/, id);
  }
});

test("테두리와 초점 고리는 네 테마에서 바탕과 3 이상이고, 초점은 어디서나 2px 실선 고리 하나다", () => {
  // 선으로 경계를 그리는 면이다. 음양각 버튼·카드(.card, .feature-panel, .panel-close 등)는 평소 선이 투명이라
  // 아래 relief 목록에서 따로 본다. 그 버튼들이 hover·열림 때 채우는 선은 이 목록에서 3:1을 계산한다.
  const selectors=[".login-card","button.card:hover:not([data-restored])","#demo-student-list button:hover","#login-form input","#login-form input:focus",".band-button",".band-button:not(:disabled):hover",".panel-close:hover",".screen-back",".screen-back:hover",".login-submit",".primary",".primary:not(:disabled):hover",".login-safety",".attach-button:hover","textarea",".composer textarea",".composer textarea:hover",".composer-row",".mode-pill",'.mode-pill[aria-expanded="true"]',".choice-menu",'.choice-menu-item[aria-checked="true"]',".quicklink-nav",".pet-says","#campus-motion-toggle",
    ".quicklink-card","[data-panel-content] > .panel-action:hover"];
  const edgeParents = { ...parents, '.mode-pill[aria-expanded="true"]': ".composer-row", '.choice-menu-item[aria-checked="true"]': ".choice-menu", ".quicklink-nav": ".site-footer",
    ".quicklink-card": ".site-footer" };
  const surfaceOf = selector => selector === '.mode-pill[aria-expanded="true"]' ? ".mode-pill" : selector;
  const failures=[];
  for (const look of themes) {
    for(const photo of [[4,20,38],[255,255,255]]) for(const selector of selectors) for(const back of fills(surfaceOf(selector),photo,edgeParents,look)) {
      const edge=colors(declared(selector,["border","border-color"],undefined,look),look)[0]; const ratio=contrast(blend(edge,back),back);
      if(ratio<3) failures.push(themeName(look)+" "+selector+" "+ratio.toFixed(2));
    }
    // 머리글 띠 아래의 학교 노랑 선은 띠의 양 끝 색(남색, 파랑) 모두와 3:1을 넘는다.
    for (const photo of [[4,20,38],[255,255,255]]) {
      for (const back of fills(".masthead",photo,parents,look)) {
        const edge = colors(declared(".masthead",["border-bottom","border-bottom-color"],undefined,look),look)[0];
        const ratio = contrast(blend(edge,back),back);
        if (ratio < 3) failures.push(themeName(look)+" .masthead " + ratio.toFixed(2));
      }
    }
    // 머리글·바닥 띠 안의 초점 고리는 테마와 상관없이 흰색이다. 띠가 어두운 학교 색이라 라이트의 남색 고리는 묻힌다.
    for (const [ring, band] of [[".masthead :focus-visible", ".masthead"], [".site-footer :focus-visible", ".site-footer"]]) {
      assert.equal(declared(ring,["outline"],undefined,look),"2px solid var(--white)",ring);
      for (const back of fills(band,[255,255,255],parents,look)) {
        const ratio = contrast([255,255,255],back);
        if (ratio < 3) failures.push(`${themeName(look)} ${ring} ${ratio.toFixed(2)}`);
      }
    }
    // 그 밖의 초점 고리는 라이트 남색, 다크 흰색이다. 음양각 면은 불투명이라 결과가 같다. 카드 바깥 2px에 그리는 고리는 유리 판(.layout::before) 위에 놓이므로,
    // 유리 판과 그 위의 대화 영역은 어두운 사진·흰 사진, 흐림 지원·미지원을 모두 계산한다.
    const focus=colors(declared(":focus-visible",["outline"],undefined,look),look)[0];
    for (const env of [look, { ...look, supports: false }]) for(const photo of [[4,20,38],[255,255,255]]) {
      for(const surface of [".login-card",".choice-menu",".layout::before",".card",".reply",".question",chatSurface,"#conversation-sidebar",".conversation-item",'.conversation-item[aria-current="true"]',".composer-row",".mode-pill"]) for(const back of fills(surface,photo,parents,env)) {
        const ratio=contrast(blend(focus,back),back);
        if(ratio<3) failures.push(`${themeName(env)}${env.supports ? "" : " no-blur"} focus on ${surface} ${ratio.toFixed(2)}`);
      }
    }
  }
  assert.deepEqual(failures,[]);
  // 음양각 버튼·카드(#264)는 선 대신 그림자로 높낮이를 보인다. 선 자리는 투명하게 남겨 크기를 지키고(강제 색상 모드에서는 그 선이 보인다),
  // hover·열림은 선 색(--focus-ink, 위 목록에서 3:1 계산)과 채움으로, 누름은 오목 그림자로 알린다.
  // 글자 입력칸은 이 목록에 없다. 그림자만으로는 경계가 되지 않아 선언한 선을 그대로 둔다.
  for (const [selector, shadow] of [[".card", "var(--emboss)"], [".feature-panel", "var(--emboss)"], ["#demo-student-list button", "var(--emboss-low)"],
    [".attach-button", "var(--emboss-low)"],
    [".confirm-actions button", "var(--emboss-low)"], ["[data-panel-content] > .panel-action", "var(--emboss-low)"]]) {
    assert.equal(declared(selector, ["border"]), "1px solid transparent", selector);
    assert.equal(declared(selector, ["background"]), "var(--relief-surface)", selector);
    assert.equal(declared(selector, ["box-shadow"]), shadow, selector);
  }
  for (const selector of [".check", ".panel-close"]) {
    assert.equal(declared(selector, ["border-color"]), "transparent", selector);
    assert.equal(declared(selector, ["background"]), "var(--relief-surface)", selector);
    assert.equal(declared(selector, ["box-shadow"]), "var(--emboss-low)", selector);
  }
  for (const selector of ["button.card:hover:not([data-restored])", "#demo-student-list button:hover", ".attach-button:hover",
    ".confirm-actions .confirm-cancel:hover", "[data-panel-content] > .panel-action:hover", ".panel-close:hover", ".check:not(:disabled):hover"]) {
    assert.equal(declared(selector, ["border-color"]), "var(--focus-ink)", selector);
  }
  for (const look of themes) for (const surface of ["var(--relief-surface)", "var(--tint)"]) {
    assert.ok(contrast(colors("var(--focus-ink)", look)[0].slice(0, 3), colors(surface, look)[0].slice(0, 3)) >= 3, `${themeName(look)} ${surface}`);
  }
  assert.equal(declared(":focus-visible",["outline"]),"2px solid var(--focus-ring)");
  assert.equal(declared(":focus-visible",["outline-offset"]),"2px");
  // 초점 규칙을 덮는 곳은 메뉴 항목(안쪽 고리), 사진 위 버튼(흰 고리와 남색 띠), 머리글·바닥 띠(흰 고리)이고, 모두 2px 실선이다.
  const focusRules = rules.filter(rule => rule.selectors.some(selector => selector.includes(":focus")));
  for (const rule of focusRules) for (const [name, value] of rule.declarations) {
    if (name === "outline") assert.match(value, /^2px solid var\(--(focus-ring|white)\)$/, rule.selectors.join(","));
    assert.notEqual(name, "outline-color", rule.selectors.join(","));
    assert.notEqual(value, "none", rule.selectors.join(","));
  }
  assert.equal(find("#main-screen :focus-visible", ["outline-color"]), undefined);
  assert.equal(find("#login-form input:focus", ["outline", "box-shadow"]), undefined);
  // 고른 상태는 그림자만이 아니라 테두리 색으로도 보인다.
  assert.equal(declared('.mode-pill[aria-expanded="true"]', ["border-color"]), "var(--focus-ink)");
  assert.equal(declared('.choice-menu-item[aria-checked="true"]', ["border-color"]), "var(--control-line)");
});

test("음양각 면은 세 블록의 선언 값을 쓰고, 볼록·오목·판 그림자는 정해진 면에만 건다", () => {
  // 음양각 면(사용자 결정, 2026-12-05, #264). 값은 chat.css 세 이름표 블록의 선언 값이다.
  const light = {
    "--relief-surface": "#EDF1F6",
    "--emboss": "6px 6px 14px rgba(10,37,64,.22), -6px -6px 14px rgba(255,255,255,.95)",
    "--emboss-low": "3px 3px 7px rgba(10,37,64,.22), -3px -3px 7px rgba(255,255,255,.95)",
    "--deboss": "inset 3px 3px 7px rgba(10,37,64,.20), inset -3px -3px 7px rgba(255,255,255,.9)",
    "--plate": "inset 1px 1px 0 rgba(255,255,255,.9), inset -1px -1px 0 rgba(10,37,64,.10), 3px 5px 12px rgba(4,20,38,.28)",
  };
  const dark = {
    "--relief-surface": "#13233A",
    "--emboss": "6px 6px 14px rgba(1,5,12,.72), -6px -6px 14px rgba(104,146,200,.26)",
    "--emboss-low": "3px 3px 7px rgba(1,5,12,.72), -3px -3px 7px rgba(104,146,200,.26)",
    "--deboss": "inset 3px 3px 8px rgba(1,5,12,.72), inset -3px -3px 8px rgba(104,146,200,.24)",
    "--plate": "inset 1px 1px 0 rgba(140,180,230,.22), inset -1px -1px 0 rgba(0,0,0,.40), 3px 5px 12px rgba(0,0,0,.50)",
  };
  for (const [name, value] of Object.entries(light)) assert.equal(variables.get(name), value, `light ${name}`);
  for (const map of [darkAttrVariables, darkSystemVariables]) for (const [name, value] of Object.entries(dark)) assert.equal(map.get(name), value, `dark ${name}`);
  // 볼록은 오른쪽 아래 어두운 그림자와 왼쪽 위 밝은 그림자 한 쌍이고, 오목은 같은 쌍을 안쪽(inset)으로 건다.
  for (const map of [variables, darkAttrVariables]) {
    for (const name of ["--emboss", "--emboss-low"]) assert.match(map.get(name), /^\d+px \d+px \d+px rgba\([\d.,]+\), -\d+px -\d+px \d+px rgba\([\d.,]+\)$/, name);
    assert.match(map.get("--deboss"), /^inset \d+px \d+px \d+px rgba\([\d.,]+\), inset -\d+px -\d+px \d+px rgba\([\d.,]+\)$/);
  }
  // 이름이 겹치지 않게 닫는 괄호까지 본다(var(--emboss)는 var(--emboss-low)와 다르다). 순서는 파일 안 위치라 비교 전에 정렬한다.
  const users = token => [...new Set(rules.filter(rule => rule.declarations.some(([name, value]) => name === "box-shadow" && value.includes(`var(--${token})`)))
    .flatMap(rule => rule.selectors))].sort();
  // 볼록: 카드·기능 패널·카드가 여는 졸업/비교과 화면·답변 말풍선.
  assert.deepEqual(users("emboss"), [".card", ".feature-panel", ".feature-screen", ".reply"].sort());
  // 낮은 볼록: 누르는 버튼과 입력 줄.
  assert.deepEqual(users("emboss-low"), [".login-submit", ".primary", "#demo-student-list button", ".check", ".panel-close", ".attach-button",
    "[data-panel-content] > .panel-action", "#conversation-sidebar > button", ".conversation-item", "#conversation-toast button", ".confirm-actions button",
    ".mode-pill", '.mode-pill[data-mode="deep"]'].sort());
  // 오목: 글자 입력칸, 내 질문과 답 안의 상자, 고른 항목과 열린 메뉴 버튼, 누르는 동안의 버튼.
  assert.deepEqual(users("deboss"), ["textarea", "#login-form input", ".composer textarea",
    ".question", ".evidence", ".related-notices", ".biskit .program", ".poster-result", ".reading", ".fallback",
    '.conversation-item[aria-current="true"]', '.conversation-item:has(.conversation-open[aria-current="true"])', '.choice-menu-item[aria-checked="true"]',
    '.mode-pill[aria-expanded="true"]', '.mode-pill[data-mode="deep"][aria-expanded="true"]',
    "button.card:active", ".panel-close:active", ".check:not(:disabled):active", "[data-panel-content] > .panel-action:active", ".attach-button:active",
    "#demo-student-list button:active", "#conversation-sidebar > button:active", "#conversation-toast button:active", ".confirm-actions .confirm-cancel:active"].sort());
  // 판: 사진이나 학교 색 띠 위에 선 면. 밝은 그림자를 사진 위에 흘리지 않고 판 안쪽 모서리 빛으로 대신한다.
  assert.deepEqual(users("plate"), [".login-card", "#login-pet-line", ".demo-account > #demo-notice", ".quicklink-card", "#conversation-sidebar", 'body[data-conversation-drawer="open"] #conversation-sidebar', "#conversation-toast", 'body[data-view="chat"] .pet-dock',
    ".conversation-menu", ".confirm-box", ".choice-menu"].sort());
  // 귀를 사선으로 자른 면(입력 줄, 채팅 화면의 대화 영역)은 네모난 box-shadow가 잘린 귀를 따라가지 못한다(저장소 소유자 요청, 2026-12-21).
  // 그래서 면에는 안쪽 모서리 빛(--plate-bevel)만 남기고, 바깥 그림자는 같은 모양의 그림자 층이 filter: drop-shadow로 그린다.
  assert.deepEqual(users("plate-bevel"), ['body[data-view="home"] .composer-row', chatSurface].sort());
  assert.equal(find(".composer-row", ["box-shadow"]), undefined);
  assert.equal(declared(".composer::before", ["filter"]), "var(--emboss-low-cast)");
  assert.equal(declared('body[data-view="home"] .composer::before', ["filter"]), "var(--plate-cast) drop-shadow(0 8px 24px var(--shadow-panel))");
  assert.equal(declared('body[data-view="chat"] .layout::after', ["filter"]), "var(--plate-cast) drop-shadow(0 18px 40px var(--shadow-panel))");
  // 그림자 층의 수치는 box-shadow 이름표와 같다. 안쪽 빛과 바깥 그림자를 이으면 --plate이고, 낮은 볼록의 두 그림자는 --emboss-low와 같다.
  const cast = value => [...value.matchAll(/drop-shadow\(([^()]*\([^()]*\)[^()]*)\)/g)].map(match => match[1]);
  for (const map of [variables, darkAttrVariables, darkSystemVariables]) {
    assert.equal([map.get("--plate-bevel"), ...cast(map.get("--plate-cast"))].join(", "), map.get("--plate"));
    assert.equal(cast(map.get("--emboss-low-cast")).join(", "), map.get("--emboss-low"));
  }
  // filter를 쓰는 곳은 이 그림자 층들뿐이다. 글자가 있는 면에 걸면 글자 가장자리 처리가 달라진다.
  assert.deepEqual([...new Set(rules.filter(rule => rule.declarations.some(([name, value]) => name === "filter" && value.includes("-cast)"))).flatMap(rule => rule.selectors))].sort(),
    [".composer::before", 'body[data-view="home"] .composer::before', 'body[data-view="chat"] .layout::after'].sort());
  // 첫 화면 입력 줄 규칙은 실제로 걸리는 선택자다. chat.js가 시작할 때 body에 data-view="home"을 적으므로 body:not([data-view])는 걸리지 않는다.
  assert.match(script, /setAttribute\("data-view", next \? "chat" : "home"\)/);
  assert.ok(!rules.some(rule => rule.selectors.some(selector => selector.includes("body:not([data-view])"))));
  // 음양각 그림자를 쓰는 면은 불투명 단색이다. 뒤 사진이 비치면 밝은 쪽 그림자가 얼룩으로 보인다.
  // 큰 판(.layout)과 채팅 화면의 대화 영역은 이 목록에 없다. 둘은 투명이고 그 뒤에 유리 판(.layout::before)이 깔린다. 대화 영역은 판 그림자(--plate)만 쓴다.
  for (const look of themes) for (const selector of [".card", ".feature-panel", ".reply", ".question", ".login-card", "#conversation-sidebar",
    ".composer-row", ".composer textarea", ".mode-pill", ".quicklink-card"]) {
    for (const color of colors(declared(selector, ["background", "background-color"], undefined, look), look)) assert.equal(color[3], 1, `${themeName(look)} ${selector}`);
  }
  // 글자 입력칸은 그림자만으로 경계를 삼지 않는다. 선언한 선(3:1, 위 테두리 검사)을 그대로 두고 오목 그림자를 더한다.
  assert.equal(declared("textarea", ["border"]), "1px solid var(--edge)");
  assert.equal(declared("#login-form input", ["border"]), "1.5px solid var(--input-edge)");
  assert.equal(declared(".composer textarea", ["border-color"]), "var(--edge-strong)");
  assert.equal(declared(".mode-pill", ["border"]), "1.5px solid var(--edge-strong)");
  // 학교 색 띠(머리글·바닥)와 띠 안의 버튼은 음양각 면이 아니다. 띠는 색으로, 버튼은 남색 면과 흰 선으로 구분한다.
  for (const selector of [".masthead", ".site-footer", ".band-button", ".band-button.login", '.band-button[aria-expanded="true"]', ".quicklink-nav"]) {
    assert.doesNotMatch(find(selector, ["box-shadow"]) ?? "", /emboss|deboss|plate/, selector);
    assert.doesNotMatch(find(selector, ["background", "background-color"]) ?? "", /relief-surface/, selector);
  }
  assert.equal(declared(".band-button", ["box-shadow"]), "none");
  // 흐림은 유리 판(.layout::before) 한 곳에만 건다(저장소 소유자 요청, 2026-12-20). 카드·말풍선·버튼은 흐림에 기대지 않는다.
  // 둘째 선택자는 CPU로 그리는 브라우저에서 같은 유리 판의 흐림을 끄는 규칙이다.
  assert.deepEqual([...new Set(rules.filter(rule => rule.declarations.some(([name]) => name.endsWith("backdrop-filter"))).flatMap(rule => rule.selectors))], [".layout::before", 'html[data-render="software"] .layout::before']);
});

test("조작 영역은 44px 이상이다", () => {
  for (const [selector, names] of [[".quicklink-nav", ["width", "height"]], ["#conversation-sidebar .conversation-more", ["width", "min-height"]],
    [".mode-pill", ["min-width", "min-height"]], [".attach-button", ["width", "min-height"]], [".band-button", ["min-width", "min-height"]]]) {
    for (const width of [1280, 480, 390]) for (const name of names) {
      assert.ok(Number.parseFloat(declared(selector, [name], undefined, { width })) >= 44, `${selector} ${name} ${width}px`);
    }
  }
  // 두 머리글의 버튼 아홉 개는 모두 .band-button이라 폭과 상관없이 가로·세로 44px 이상이다. 이름을 감추는 폭에서는 가로가 정확히 44px다.
  // 사용법 버튼은 2026-12-22부터 머리글 밖 구석의 44px 네모다(저장소 소유자 요청). 아래에서 따로 본다.
  const bandButtons = [...html.matchAll(/<header class="masthead">[\s\S]*?<\/header>/g)].flatMap(([band]) => [...band.matchAll(/<button\b[^>]*>/g)].map(([tag]) => tag));
  assert.deepEqual(bandButtons.map(tag => /\bid="([^"]+)"/.exec(tag)?.[1]),
    ["login-lang-button", "login-theme-button", "conversation-toggle", "home-button", "reset", "lang-button", "theme-button", "demo-login", "demo-logout"]);
  for (const tag of bandButtons) assert.match(tag, /\bclass="[^"]*\bband-button\b/, tag);
  for (const width of [1440, 1280, 961, 960, 680, 390]) for (const name of ["width", "height", "min-width", "min-height"]) {
    assert.equal(declared("#guide-button", [name], undefined, { width }), "44px", `guide-button ${name} ${width}px`);
  }
  for (const id of ["reset", "home-button", "lang-button"]) {
    assert.equal(find(`#${id}`, ["width"], { width: 1280 }), undefined, id);
    for (const width of [1279, 680, 390]) assert.equal(declared(`#${id}`, ["width"], undefined, { width }), "44px", `${id} ${width}px`);
  }
  for (const id of ["demo-login", "demo-logout"]) {
    assert.equal(find(`#${id}`, ["width"], { width: 681 }), undefined, id);
    for (const width of [680, 390]) assert.equal(declared(`#${id}`, ["width"], undefined, { width }), "44px", `${id} ${width}px`);
  }
  // 680px 이하의 메인 머리글에서는 새 대화 버튼을 숨긴다. 대화 목록 서랍 안의 새 대화를 쓴다.
  assert.equal(declared('body[data-screen="main"] #reset', ["display"], undefined, { width: 680 }), "none");
  assert.equal(find('body[data-screen="main"] #reset', ["display"], { width: 681 }), undefined);
  // 390px 채팅 머리글: 대화 목록(44)·홈(44)·사용법·언어·테마·계정 버튼이 한 줄이다. 로고(약 140px)를 두면 자리가 모자라
  // 채팅 화면에서만 480px 이하에서 로고 그림을 감춘다. 첫 화면과 넓은 화면에서는 그대로 보인다.
  // 481px처럼 480px를 조금 넘는 화면에서도 영어 버튼 이름이면 로고와 버튼이 머리글을 넘는다. 그래서 기준은 680px다.
  for (const width of [390, 481, 680]) {
    assert.equal(declared('body[data-screen="main"][data-view="chat"] .brand-logo', ["display"], undefined, { width }), "none", `${width}px`);
    // 로고를 받지 못하면 대신 보이는 학교 이름 글자도 그 자리를 차지하므로 화면에서만 감춘다.
    assert.equal(declared('body[data-screen="main"][data-view="chat"] .brand-name', ["clip-path"], undefined, { width }), "inset(50%)", `${width}px`);
    assert.equal(declared('body[data-screen="main"][data-view="chat"] .brand-name', ["position"], undefined, { width }), "absolute", `${width}px`);
  }
  assert.equal(find('body[data-screen="main"][data-view="chat"] .brand-logo', ["display"], { width: 681 }), undefined);
  assert.equal(find('body[data-screen="main"][data-view="chat"] .brand-name', ["clip-path"], { width: 681 }), undefined);
  assert.equal(find(".brand-logo", ["display"], { width: 390 }), "inline-block");
  // 오른쪽 묶음은 내용 폭을 지키고 로고가 줄어 390px 첫 화면에서도 겹치지 않는다.
  for (const width of [320, 390, 480]) {
    assert.equal(declared(".brand", ["flex"], undefined, { width }), "0 1 auto");
    assert.equal(declared(".brand", ["min-width"], undefined, { width }), "0");
    assert.equal(declared(".masthead-actions", ["flex"], undefined, { width }), "0 1 auto");
    // 그림에는 받침 여백이 없어 로고 칸(100%)을 그대로 넘지 않게만 막는다.
    assert.equal(declared(".brand-logo > img", ["max-width"], undefined, { width }), "100%");
    assert.equal(find(".brand-logo > img", ["box-sizing", "padding"], { width }), undefined);
    assert.equal(declared(".brand-logo", ["max-width"], undefined, { width }), "100%");
    assert.equal(declared(".brand-logo > img", ["object-fit"], undefined, { width }), "contain");
    // 로고 칸은 넘침을 잘라 내고, 그 안의 두 갈래(로고 그림, 로고 실패 때의 학교 이름 글자)는 모두 칸 폭 아래로 줄 수 있다.
    // 첫 화면(채팅이 아닌 화면)에서도 같은 규칙이다. 예전에는 그림만 고쳐 영어 이름 글자가 언어 버튼 쪽으로 넘쳤다.
    assert.equal(declared(".brand", ["overflow"], undefined, { width }), "hidden");
    for (const child of [".brand-logo", ".brand-name"]) {
      assert.equal(declared(child, ["min-width"], undefined, { width }), "0", `${child} ${width}px`);
      assert.equal(declared(child, ["max-width"], undefined, { width }), "100%", `${child} ${width}px`);
    }
    // 대체 이름은 자르지 않고 칸 안에서 줄을 바꾼다. 말줄임은 학생 이름·대화 제목에만 쓴다(motion_layout 검사와 같은 약속).
    assert.equal(declared(".brand-name", ["white-space"], undefined, { width }), "normal");
    assert.equal(declared(".brand-name", ["overflow-wrap"], undefined, { width }), "anywhere");
    assert.equal(find(".brand-name", ["text-overflow"], { width }), undefined);
    // 버튼 묶음과 로그인 상자는 버튼들의 최소 폭 아래로 줄지 않는다.
    assert.equal(declared(".masthead-actions", ["min-width"], undefined, { width }), "min-content");
    assert.equal(declared(".demo-account", ["min-width"], undefined, { width }), "min-content");
  }
  // 로고 받침 변수는 없다(사용자 결정, 2026-12-07: 로고 뒤에 짙은 상자를 깔지 않는다).
  for (const name of ["--logo-plate", "--logo-pad", "--logo-pad-x"]) assert.equal(variables.has(name), false, name);
  assert.equal(declared(".brand", ["flex"], undefined, { width: 481 }), "none");
  // 언어·테마 버튼은 머리글 띠 위의 버튼(.band-button)이다(저장소 소유자 요청, 2026-12-20). 사용법 버튼은 2026-12-22부터 머리글 밖 구석 버튼이다.
  // 예전의 음양각 알약 규칙은 남기지 않는다.
  for (const name of [".lang-pill", ".lang-pill:hover", '.lang-pill[aria-expanded="true"]', ".guide-pill", ".login-lang .lang-pill"]) {
    assert.ok(!rules.some(rule => rule.selectors.includes(name)), name);
  }
  assert.equal(declared(".band-button", ["background"]), "var(--glass-pill)");
  assert.equal(declared(".band-button", ["border"]), "1px solid var(--band-edge)");
  // 대화 목록 아래 학교 링크는 BISKIT처럼 짧은 이름이어도 가로 44px다.
  for (const width of [1280, 390]) assert.equal(declared(".campus-site-link", ["min-width"], undefined, { width }), "44px");
  // 재시도 버튼은 두 글자(重试)여도 가로 44px다.
  for (const name of ["min-width", "min-height"]) assert.equal(declared(".retry", [name]), "44px", name);
  // 출처 링크는 답 아래 따로 놓인 조작 요소라 높이·너비 모두 44px 이상이다(제목이 한 글자여도).
  for (const selector of [".source-link", ".evidence .source-link", ".graduation .source-link", ".poster-result .source-link"]) {
    for (const name of ["min-height", "min-width"]) assert.equal(declared(selector, [name]), "44px", `${selector} ${name}`);
  }
  // 대화 목록 아래 학교 링크도 한 줄 글자보다 높은 44px 누름 영역이다.
  for (const width of [1280, 390]) assert.equal(declared(".campus-site-link", ["min-height"], undefined, { width }), "44px");
  assert.equal(declared(".thinking summary", ["min-height"]), "44px");
});

test("상태 표시와 열린 상태 테두리는 밝은 면에서도 3:1을 넘는다", () => {
  const ratioOn = (paint, surface, look) => contrast(colors(paint, look)[0].slice(0, 3), colors(surface, look)[0].slice(0, 3));
  for (const look of themes) {
    const name = themeName(look);
    // 현재 대화 선·대기 표시(라이트 파랑, 다크 노랑)는 고른 대화 바탕과 목록 면 위에서 보인다.
    assert.equal(declared('.conversation-item[aria-current="true"]', ["border-inline-start-color"]), "var(--current-mark)");
    assert.equal(declared(".conversation-pending", ["border-top-color"]), "var(--current-mark)");
    for (const surface of ["var(--relief-surface)", "var(--tint)"]) assert.ok(ratioOn("var(--current-mark)", surface, look) >= 3, `${name} 현재 대화 선`);
    // 읽지 않은 점: 다크는 코랄 채움 자체가, 라이트는 남색 테두리가 3:1 경계다.
    const ring = resolve("var(--unread-ring)", look);
    const edge = ring === "transparent" ? "var(--coral)" : "var(--unread-ring)";
    for (const surface of ["var(--relief-surface)", "var(--tint)"]) assert.ok(ratioOn(edge, surface, look) >= 3, `${name} 읽지 않은 점`);
    // 깊이 모드에서 메뉴를 열면 세 색 고리 대신 열린 상태 테두리색이 3:1 경계가 된다.
    assert.ok(ratioOn("var(--focus-ink)", "var(--relief-surface)", look) >= 3, `${name} 깊이 모드 열림`);
    // 닫힌 깊이 모드는 고리 안쪽 1px 경계선이 3:1 경계다. 고리 색(하늘·밝은 하늘·노랑)은 밝은 면과 3:1에 못 미치는 장식이다.
    assert.ok(ratioOn("var(--edge-strong)", "var(--relief-surface)", look) >= 3, `${name} 깊이 모드 닫힘`);
    if (!isDark(look)) for (const ring of ["var(--sky)", "var(--deep-sky)", "var(--deep-gold)"]) assert.ok(ratioOn(ring, "var(--relief-surface)", look) < 3, ring);
  }
  assert.match(declared(".conversation-unread", ["border"]), /^1\.5px solid var\(--unread-ring\)$/);
  assert.match(declared('.mode-pill[data-mode="deep"]', ["box-shadow"]), /^inset 0 0 0 1px var\(--edge-strong\), var\(--emboss-low\)$/);
  assert.equal(declared('.mode-pill[data-mode="deep"][aria-expanded="true"]', ["box-shadow"]), "var(--deboss)");
  assert.equal(declared('.mode-pill[data-mode="deep"][aria-expanded="true"]', ["border-color"]), "var(--focus-ink)");
  const deep = rules.findIndex(rule => rule.selectors.includes('.mode-pill[data-mode="deep"]') && rule.declarations.some(([name]) => name === "border-color"));
  const open = rules.findIndex(rule => rule.selectors.includes('.mode-pill[data-mode="deep"][aria-expanded="true"]'));
  assert.ok(open > deep, "열린 깊이 모드 규칙이 고리 규칙 뒤에 와야 덮이지 않는다");
});

test("로그인 화면 언어·테마 묶음은 hover 바탕이 없고 안의 버튼은 띠 위 버튼 모양에 흰 글자를 쓴다", () => {
  assert.equal(find(".login-lang:hover", ["background"]), undefined);
  assert.equal(find(".login-lang", ["background", "background-color"]), undefined);
  const group = html.match(/<div class="login-lang"[^>]*>([\s\S]*?)<\/div>/)?.[1] ?? "";
  assert.deepEqual([...group.matchAll(/<button\b[^>]*\bclass="([^"]+)"[^>]*\bid="([^"]+)"/g)].map(match => [match[2], /\bband-button\b/.test(match[1])]),
    [["login-lang-button", true], ["login-theme-button", true]]);
  assert.equal(declared(".band-button", ["color"]), "var(--white)");
  assert.equal(declared(".band-button", ["background"]), "var(--glass-pill)");
  assert.equal(declared(".band-button:not(:disabled):hover", ["background"]), "var(--navy)");
  // 로그인 머리글도 불투명 학교 색 띠라 두 버튼의 초점은 띠 공통 규칙의 흰 고리다. 버튼이 사진 위에 놓이던 때의 규칙은 남기지 않는다.
  assert.ok(!rules.some(rule => rule.selectors.some(selector => selector.includes(".login-lang .lang-pill"))));
  assert.equal(declared(".masthead :focus-visible", ["outline"]), "2px solid var(--white)");
  assert.equal(declared(".masthead :focus-visible", ["outline-offset"]), "2px");
  // 대화 영역과 테크모처럼 사진 위에 놓이는 초점은 흰 고리와 남색 띠다. 띠가 고리 뒤 바탕을 고정해 어느 사진·테마에서도 3:1을 넘는다.
  for (const look of themes) {
    assert.ok(contrast(colors("var(--white)", look)[0].slice(0, 3), colors("var(--navy)", look)[0].slice(0, 3)) >= 3, themeName(look));
    // 근거: 라이트 남색 고리를 어두운 사진·위쪽 막 위에 바로 두면 3:1에 못 미친다.
    if (!isDark(look)) {
      const photoTop = blend(colors("var(--overlay-top)", look)[0], [4, 20, 38]);
      assert.ok(contrast(colors("var(--focus-ring)", look)[0].slice(0, 3), photoTop) < 3);
    }
  }
  // 대화 영역 초점은 안쪽 고리다. 윗변이 큰 판의 투명 띠에 걸리므로 안쪽 6px 남색 띠 위에 흰 고리(안쪽 2~4px)를 그린다.
  assert.equal(declared(".transcript:focus-visible", ["outline"]), "2px solid var(--white)");
  assert.equal(declared(".transcript:focus-visible", ["outline-offset"]), "-4px");
  assert.equal(declared(".transcript:focus-visible", ["box-shadow"]), "inset 0 0 0 6px var(--navy)");
  assert.ok(Math.abs(Number.parseFloat(declared(".transcript:focus-visible", ["outline-offset"]))) <= 6 - 2);
  // 저장 대화를 다시 열면 출처 링크가 말풍선 밖(.turn 바로 아래)에 붙는다. 그 자리에도 말풍선 보강 면을 깐다.
  const restoredParents = { ...chatParents, ".turn > .source-link": chatSurface };
  checkText([[".source-link", ".turn > .source-link"]], restoredParents);
  checkText([[".source-link", ".turn > .source-link"]], { ...parents, ".turn > .source-link": ".layout::before" });
  // 답한 쪽의 이름(.reply-author)은 화면에 적지 않고 읽기 도구만 읽는 글(.sr-only)로 만든다. 보이지 않으므로 면과 글자색을 주던 규칙은 없다.
  assert.equal(rules.some(rule => rule.selectors.some(selector => selector.includes("reply-author"))), false);
  assert.deepEqual(script.match(/element\("small", "reply-author[^"]*"/g), Array(2).fill('element("small", "reply-author sr-only"'));
  for (const [name, value] of [["position", "absolute"], ["width", "1px"], ["height", "1px"], ["overflow", "hidden"]]) assert.equal(declared(".sr-only", [name]), value, name);
  // 테크모도 옮기면 판 없이 사진 위에 놓이므로 같은 흰 고리와 남색 띠를 쓴다.
  assert.equal(declared(".pet:focus-visible", ["outline"]), "2px solid var(--white)");
  assert.equal(declared(".pet:focus-visible", ["box-shadow"]), "0 0 0 6px var(--navy)");
  // 아래쪽 사진 이름은 남색 받침 위 흰 글자다. 라이트 아래쪽 막은 밝아서 받침 없이는 흰 사진에서 묻힌다.
  checkText([[".campus-caption", ".campus-caption-text"]]);
  // 사진 위 본문 크기 글자(소개 문구·인사말)도 남색 받침 위 불투명 흰 글자다. 사진 위 막은 빼고 계산해 더 엄격하게 본다.
  checkText([[".intro-description", ".intro-description"], [".main-welcome #main-greeting", ".main-welcome #main-greeting"]]);
  // 대체 제목은 화면 높이 25% 안팎, 막이 옅어지는 자리에 놓인다. 막에 기대지 않고 남색 받침 위 흰 글자로 계산한다.
  checkText([[".main-title-fallback", ".main-title-fallback"], [".login-intro", ".title-fallback"]]);
  // 근거: 막 맨 위(.50)보다 옅은 25% 지점(약 .30)에서는 흰 사진 위 흰 글자가 큰 글자 기준 3:1에도 못 미친다.
  const mid = colors("var(--overlay-top)", lightEnv)[0][3] - (colors("var(--overlay-top)", lightEnv)[0][3] - colors("var(--overlay-mid)", lightEnv)[0][3]) * 25 / 42;
  assert.ok(contrast([255, 255, 255], blend([10, 37, 64, mid], [255, 255, 255])) < 3);
  for (const look of themes) {
    const top = blend(colors("var(--overlay-top)", look)[0], [255, 255, 255]);
    if (!isDark(look)) assert.ok(contrast(colors("var(--yellow)", look)[0].slice(0, 3), top) < 3);
  }
  // 사진 위 남색 받침(--glass-pill)은 흰 사진에서도 면이 바깥과 3:1을 넘는다. 언어·테마 버튼은 이제 사진이 아니라 머리글 띠 위에 있다.
  for (const look of themes) {
    const pillOnWhite = blend(colors("var(--glass-pill)", look)[0], [255, 255, 255]);
    assert.ok(contrast([255, 255, 255], pillOnWhite) >= 3, `${themeName(look)} 흰 사진 위 알약 면`);
    assert.ok(contrast([255, 255, 255], [4, 20, 38]) >= 3);
  }
  // 근거: 받침 없이 흰 .88 글자를 라이트 위쪽 막(.50)과 흰 사진 위에 두면 4.5:1에 못 미친다.
  const washed = blend(colors("var(--overlay-top)", lightEnv)[0], [255, 255, 255]);
  assert.ok(contrast(blend(colors("var(--intro-ink)")[0], washed), washed) < 4.5);
  // 흰 글자는 남색 알약(흰 사진 가정)과 hover 남색 모두에서 4.5:1을 넘는다.
  for (const look of themes) {
    assert.ok(contrast([255, 255, 255], blend(colors("var(--glass-pill)", look)[0], [255, 255, 255])) >= 4.5);
    assert.ok(contrast([255, 255, 255], colors("var(--navy)", look)[0].slice(0, 3)) >= 4.5);
  }
});

test("글이 많은 영역과 예시 질문은 밝고 어두운 사진에서 4.5 이상이다", () => {
  checkText([
    [".question", ".question"], [".fallback", ".fallback"],
    [".evidence", ".evidence"], [".evidence .source-link", ".evidence"],
    [".graduation thead th", ".graduation thead th"],
    [".graduation .item th", ".graduation .item th"], [".graduation .item td", ".graduation .item td"],
    [".graduation caption", ".graduation table"], [".graduation .notice", ".graduation table"],
    [".biskit .program", ".biskit .program"], [".biskit .mileage", ".biskit .program"],
    [".biskit .hint", ".biskit .program"],
    [".badge.met", ".biskit .program"], [".badge.short", ".biskit .program"], [".badge.needs-check", ".biskit .program"],
    [".feature-panel", ".feature-panel"], [".source-link", ".feature-panel"],
    ["[data-panel-content] > .panel-action", "[data-panel-content] > .panel-action"],
    ["[data-panel-content] > .panel-action:hover", "[data-panel-content] > .panel-action:hover"],
    [".reading", ".reading"], [".reading .field span", ".reading"], [".reading .source", ".reading"],
    [".reading .reading-note", ".reading"], [".check", ".check"],
    [".poster-result", ".poster-result.unconfirmed"], [".poster-result .hint", ".poster-result.unconfirmed"],
    // 카드와 패널에는 설명 글이 없다. 카드는 이름(.card-title)만, 패널은 제목과 내용만 잰다.
    [".card-title", ".card.soon"],
    ["textarea", "textarea"], ["textarea::placeholder", "textarea"],
    [".composer textarea", ".composer textarea:hover"], [".composer textarea::placeholder", ".composer textarea:hover"],
    [".composer .composer-hint", ".composer-meta"], [".composer .photo-note", ".composer-meta"],
    [".attach-button", ".attach-button"], [".attach-button", ".attach-button:hover"],
  ]);
});

// 과목별 진단(2026-12-22)의 규칙들. 졸업 요건 진단 답(.graduation) 안의 제목·과목 수와 .course-·.path- 로 시작하는 이름, 「예정·선택 가능」 이름표다.
const courseRule = selector => /^\.course|^\.path-|^\.badge\.plain$|^\.graduation (?:h3|h4|\.count)$/.test(selector);

test("과목별 진단의 글자는 네 테마에서 4.5 이상이고, 색을 정한 선택자는 빠짐없이 대비 목록에 있다", () => {
  // 과목별 진단(2026-12-22)은 졸업 요건 진단 답 안에 놓인다. 과목 줄(.course)과 요건 카드(.course-path)는 면을 칠하지 않아 답변 말풍선(.reply)이 바탕이고,
  // 요약 칸(.course-tile)과 「예정·선택 가능」 이름표(.badge.plain)는 말풍선 위에 한 단계 다른 색(--tint)을 칠한다.
  const surfaces = { ".course-tile": ".reply", ".badge.plain": ".reply" };
  const pairs = [
    [".graduation h3", ".reply"], [".graduation h4", ".reply"], [".graduation .count", ".reply"], [".course-standing", ".reply"],
    [".course-tile dt", ".course-tile"], [".course-tile dd", ".course-tile"], [".course-tile.warn dd", ".course-tile"],
    [".course-name", ".reply"], [".course-code", ".reply"], [".course-meta", ".reply"], [".course-taken", ".reply"],
    [".course-pre", ".reply"], [".course-pre.unmet", ".reply"], [".badge.plain", ".badge.plain"],
    [".path-amount", ".reply"], [".path-choice", ".reply"], [".course-terms summary", ".reply"],
  ];
  checkText(pairs, { ...parents, ...surfaces });
  // 채팅 화면에서는 말풍선이 대화 영역 위에 놓인다.
  checkText(pairs, { ...chatParents, ...surfaces });
  // 과목 줄의 이수·재수강·미이수·확인 필요 이름표(.badge.met·.short·.needs-check)는 졸업 표와 같은 이름표이고, 근거 링크는 말풍선 위의 링크다.
  // 둘 다 앞의 대비 검사 목록에 이미 있다. 과목 상태가 어느 이름표를 쓰는지는 graduation_demo.test.mjs가 본다.

  // 과목별 진단의 규칙 가운데 글자색을 정한 선택자는 모두 위 목록에 있다. 새 글자색을 넣고 대비를 재지 않으면 여기서 걸린다.
  const declaring = names => [...new Set(rules.filter(rule => rule.declarations.some(([name]) => names.includes(name))).flatMap(rule => rule.selectors).filter(courseRule))].sort();
  assert.deepEqual(declaring(["color"]), pairs.map(([ink]) => ink).sort());
  // 면을 칠하는 곳은 요약 칸, 이름표, 진행 막대의 자리와 채움 넷이다. 글자가 놓이는 두 면은 불투명이다.
  assert.deepEqual(declaring(["background", "background-color"]), [".badge.plain", ".course-tile", ".path-bar", ".path-bar > span"]);
  for (const look of themes) for (const selector of Object.keys(surfaces)) {
    assert.equal(declared(selector, ["background"], undefined, look), "var(--tint)", selector);
    assert.deepEqual(colors(declared(selector, ["background"], undefined, look), look).map(color => color[3]), [1], `${themeName(look)} ${selector}`);
  }
  // 색은 세 이름표 블록의 변수만 쓴다. 묶음 안에 색 값을 직접 적지 않는다.
  for (const rule of rules.filter(rule => rule.selectors.some(courseRule))) for (const [name, value] of rule.declarations) {
    if (["color", "background", "border"].includes(name)) assert.match(value, /^(?:1px solid )?var\(--[\w-]+\)$/, `${rule.selectors.join(",")} ${name}`);
  }

  // 진행 막대는 글자가 아닌 그림이다. 채움(--link-ink)은 막대 자리(--tint)와 말풍선 면 양쪽과 3:1을 넘는다. 학점은 막대 위에 글자로도 적는다.
  assert.equal(declared(".path-bar", ["background"]), "var(--tint)");
  assert.equal(declared(".path-bar > span", ["background"]), "var(--link-ink)");
  // 길이는 chat.js가 넘기는 --path-progress다(값은 graduation_demo.test.mjs가 본다). 값을 받지 못하면 0%다.
  assert.equal(declared(".path-bar > span", ["width"]), "var(--path-progress, 0%)");
  assert.equal(script.split('"--path-progress"').length, 2);
  for (const look of themes) {
    const fill = colors("var(--link-ink)", look)[0].slice(0, 3);
    for (const surface of ["var(--tint)", "var(--relief-surface)"]) {
      assert.ok(contrast(fill, colors(surface, look)[0].slice(0, 3)) >= 3, `${themeName(look)} ${surface}`);
    }
  }
});

test("과목별 진단의 상자는 내용 구분선과 --corner를 쓰고, 낱말 가운데를 끊지 않으며, 680px 이하에서 칸과 카드를 다시 나눈다", () => {
  // 칸·과목 줄·요건 카드의 선은 내용 구분선(--content-line)이고 모서리는 다른 상자와 같은 --corner다.
  for (const selector of [".course-tile", ".course", ".course-path"]) {
    assert.equal(declared(selector, ["border"]), "1px solid var(--content-line)", selector);
    assert.equal(declared(selector, ["border-radius"]), "var(--corner)", selector);
  }
  // 답 안에 놓이는 네 묶음(요약·필수 과목·전공 이수요건·학기별 내역)은 낱말 가운데에서 줄을 바꾸지 않는다.
  // 390px에서 「1학/기」처럼 끊긴 적이 있다. 화면 폭과 관계없이 같은 값이다.
  for (const selector of [".course-summary", ".course-required", ".course-paths", ".course-terms"]) {
    for (const width of [1280, 680, 390]) assert.equal(declared(selector, ["word-break"], undefined, { width }), "keep-all", `${selector} ${width}px`);
  }
  // 묶음 안의 다른 규칙이 그 값을 되돌리지 않는다.
  for (const rule of rules.filter(rule => rule.selectors.some(courseRule))) for (const [name, value] of rule.declarations) {
    if (name === "word-break") assert.equal(value, "keep-all", rule.selectors.join(","));
  }
  // 넓은 화면에서는 칸 넷과 요건 카드 셋이 한 줄이다. 680px 이하에서는 칸이 두 줄, 카드가 한 장씩 놓이고 이수 학기를 오른쪽 끝으로 밀지 않는다.
  for (const [selector, name, wide, narrow] of [
    [".course-tiles", "grid-template-columns", "repeat(4, minmax(0, 1fr))", "repeat(2, minmax(0, 1fr))"],
    [".course-path-list", "grid-template-columns", "repeat(3, minmax(0, 1fr))", "minmax(0, 1fr)"],
    [".course-taken", "margin-left", "auto", "0"],
  ]) {
    for (const width of [1280, 681]) assert.equal(declared(selector, [name], undefined, { width }), wide, `${selector} ${width}`);
    for (const width of [680, 390]) assert.equal(declared(selector, [name], undefined, { width }), narrow, `${selector} ${width}`);
  }
});

test("시연 계정 일곱 개는 두 줄(좁은 화면은 세 줄)로 놓이고, 버튼은 줄어든 높이에서도 44px 누름 영역을 지킨다", () => {
  // 학사경고를 받은 가상 학생이 늘어 버튼은 일곱 개다(2026-12-28). 넓은 화면은 네 칸이고, 2학년 넷(20990005부터)이 둘째 줄에 모인다. 아주 좁은 화면은 세 칸이다.
  const list = /<div id="demo-student-list">([\s\S]*?)<\/div>/.exec(html)?.[1] ?? "";
  assert.equal(list.split("<button ").length - 1, 7);
  assert.equal(declared('#demo-student-list button[data-demo-account="20990005"]', ["grid-column-start"]), "1");
  for (const width of [1440, 1280, 680, 441, 440, 390]) {
    assert.equal(declared("#demo-student-list", ["grid-template-columns"], undefined, { width }), `repeat(${width > 440 ? 4 : 3},minmax(0,1fr))`, `${width}px`);
    // 두 줄이 되면서 버튼 높이를 줄였다. 손가락으로 누를 최소 높이(44px) 아래로는 줄이지 않는다.
    assert.equal(declared("#demo-student-list button", ["min-height"], undefined, { width }), "44px", `${width}px`);
    assert.equal(declared(".browse-main", ["min-height"], undefined, { width }), "44px", `${width}px`);
  }
  // 로그인 카드가 길어져 화면 스크롤이 생기지 않게 시연 계정 묶음의 위아래 여백과 둘러보기 버튼의 위 여백을 줄였다.
  assert.equal(declared("#demo-students", ["margin-top"]), "4px");
  assert.equal(declared("#demo-students", ["padding"]), "8px 0 0");
  assert.equal(declared("#demo-student-list button", ["padding"]), "4px 2px");
  assert.equal(declared("#demo-student-list button span", ["margin-top"]), "2px");
  assert.equal(declared(".browse-main", ["margin"]), "4px auto -8px");
});

test("내용 구분선과 상태색은 지정 변수를 쓰고, 글 상자는 라이트에서 밝고 다크에서 어둡다", () => {
  for (const [name, value] of Object.entries({ "--content-line": "rgba(10,37,64,.16)", "--control-line": "#6E8098" })) assert.equal(variables.get(name), value);
  for (const [name, value] of Object.entries({ "--content-line": "rgba(140,220,255,.28)", "--control-line": "rgba(140,220,255,.78)" })) assert.equal(darkAttrVariables.get(name), value);
  for (const [name, light, dark] of [["--good", "#0F7A43", "#4ADE80"], ["--bad", "#C62F2F", "#F87171"], ["--warn", "#9A5B00", "#FBBF24"]]) {
    assert.equal(resolve(`var(${name})`), light, name);
    assert.equal(resolve(`var(${name})`, darkEnv), dark, name);
  }
  for (const selector of [".evidence", ".graduation th", ".graduation td"]) {
    assert.equal(declared(selector, ["border-color"]), "var(--content-line)");
  }
  // 라이트 면은 흰색 쪽, 다크 면은 바탕색(#0B1626) 쪽이다. 다크에서 가장 밝은 면은 --tint(#1A2B44, 휘도 약 .024)다.
  const tone = (color, look) => isDark(look) ? luminance(color.slice(0, 3)) < .03 : luminance(color.slice(0, 3)) > .8;
  for (const look of themes) {
    const name = themeName(look);
    // 음양각 면(#264)은 모두 불투명이다. 말풍선·카드, 말풍선 안의 상자, 작은 상태 상자와 입력칸, 안내 줄을 같은 기준으로 본다.
    for (const selector of [".reply", ".question", ".card", ".feature-panel", ".status:not(:empty)",
      ".evidence", ".fallback", ".reading", ".biskit .program", ".poster-result", "[data-panel-content] > .panel-action", ".graduation thead th", ".graduation .item td",
      ".error", ".poster-result.unconfirmed", ".card.soon", "textarea", ".composer-meta"]) {
      for (const color of colors(declared(selector, ["background", "background-color"]), look)) {
        assert.ok(tone(color, look) && color[3] === 1, `${name} ${selector}`);
      }
    }
  }
  // 높낮이는 색이 아니라 그림자로 나눈다. 말풍선·카드는 볼록, 내 질문과 말풍선 안의 상자는 오목이다.
  for (const selector of [".reply", ".card", ".feature-panel"]) assert.equal(declared(selector, ["box-shadow"]), "var(--emboss)", selector);
  for (const selector of [".question", ".evidence", ".fallback", ".reading", ".biskit .program", ".poster-result"]) assert.equal(declared(selector, ["box-shadow"]), "var(--deboss)", selector);
  // 준비 중 카드는 누를 수 없어 볼록 그림자 없이 점선으로만 그린다.
  assert.equal(declared(".card.soon", ["box-shadow"]), "none");
  assert.equal(declared(".card.soon", ["border-style"]), "dashed");
  // 테크모 말풍선은 패널과 나눈 불투명 크림 면이고(#128), 일시정지 버튼은 불투명 남색 면이다.
  assert.equal(declared(".pet-says", ["background"]), "var(--pet-bubble)");
  assert.deepEqual(colors("var(--pet-bubble)"), [[255, 246, 214, 1]]);
  assert.deepEqual(colors("var(--pet-bubble)", darkEnv), [[243, 231, 191, 1]]);
  assert.deepEqual(colors("var(--pet-bubble)", systemDarkEnv), [[243, 231, 191, 1]]);
  assert.deepEqual(colors("var(--pet-bubble)", { theme: "light", scheme: "dark" }), [[255, 246, 214, 1]]);
  assert.equal(declared("#campus-motion-toggle", ["background"]), "var(--navy)");
});

test("말풍선 글자는 라이트·다크 크림 모두에서, 일시정지 버튼과 초점 고리는 어떤 사진 위에서도 대비를 지킨다", () => {
  const navy = colors("var(--navy)")[0];
  for (const cream of [colors("var(--pet-bubble)")[0], colors("var(--pet-bubble-dark)")[0]]) {
    assert.ok(contrast(navy.slice(0, 3), cream.slice(0, 3)) >= 4.5);
    // 남색 선과 그림자도 크림 바탕과 3:1 이상이다.
    assert.ok(contrast(navy.slice(0, 3), cream.slice(0, 3)) >= 3);
  }
  checkText([["#campus-motion-toggle", "#campus-motion-toggle"], ["#campus-motion-toggle", "#campus-motion-toggle:hover"]]);
  // 펫 줄 말풍선은 상자 자신을 투명하게 두고 자식 층(::before)이 같은 크림 판·남색 선을 그린다.
  assert.equal(declared(".pet-dock .pet-says::before", ["background"]), "var(--pet-bubble)");
  checkText([[".pet-says", ".pet-dock .pet-says::before"]]);
  const plateEdge = colors(declared(".pet-dock .pet-says::before", ["border"]))[0];
  for (const cream of [colors("var(--pet-bubble)")[0], colors("var(--pet-bubble-dark)")[0]]) {
    assert.ok(contrast(plateEdge.slice(0, 3), cream.slice(0, 3)) >= 3);
  }
  // 초점 고리는 흰 2px 실선이고 그 뒤에 남색 띠를 깔아 밝은 사진에서도 3:1을 넘는다.
  assert.equal(declared("#campus-motion-toggle:focus-visible", ["outline"]), "2px solid var(--white)");
  assert.equal(declared("#campus-motion-toggle:focus-visible", ["box-shadow"]), "0 0 0 6px var(--navy)");
  assert.ok(contrast([255, 255, 255], navy.slice(0, 3)) >= 3);
  for (const name of ["width", "height", "min-width", "min-height"]) assert.equal(declared("#campus-motion-toggle", [name]), "44px", name);
  assert.equal(declared("#campus-motion-toggle", ["pointer-events"]), "auto");
  assert.equal(declared(".campus-caption", ["pointer-events"]), "none");
  // 옮겨 놓은 테크모(20)가 버튼을 덮지 않고, 대화 메뉴(30)·확인 창(40)보다는 아래다.
  const layer = selector => Number(declared(selector, ["z-index"]));
  assert.ok(layer(".campus-caption") > layer('.pet-dock[data-placed="true"]'));
  assert.ok(layer(".campus-caption") < layer(".conversation-menu"));
  // 서랍과 답변 도착 알림이 떠 있는 동안에는 그림·초점·낭독에서 모두 빠진다.
  for (const selector of ['body[data-conversation-drawer="open"] .campus-caption', "body:has(#conversation-toast:not([hidden])) .campus-caption"]) {
    assert.equal(declared(selector, ["visibility"]), "hidden", selector);
  }
});

test("음양각 면은 흐림 없는 불투명 한 색이고 큰 판만 뒤 배경이 비치는 유리 판이다: 목록·말풍선·카드가 --relief-surface를 쓴다", () => {
  // 음양각 면(사용자 결정, 2026-12-05)으로 바꾸며 반투명 유리 변수와 흐림을 걷었다. 그 뒤 큰 판 하나만 유리 판으로 되돌렸다
  // (저장소 소유자 요청, 2026-12-20: 큰 판이 불투명이면 움직이는 뒷배경을 만든 뜻이 없다). 예전 유리 변수 이름은 다시 쓰지 않는다.
  for (const name of ["--main-surface", "--main-bubble", "--main-bubble-hover", "--main-bubble-active", "--main-backing", "--main-inset",
    "--glass-card", "--glass-panel", "--glass-feature", "--glass-dense", "--glass-composer", "--card-end", "--panel-end", "--panel-surface"]) {
    for (const map of [variables, darkAttrVariables, darkSystemVariables]) assert.equal(map.has(name), false, name);
    assert.doesNotMatch(styles.replace(/\/\*[\s\S]*?\*\//g, ""), new RegExp(`var\\(${name}\\)`), name);
  }
  // 흐림은 유리 판(.layout::before)에만 건다. 판 자체(.layout)에 걸면 안쪽 고정 서랍과 가림막의 위치 기준이 판으로 바뀐다.
  const blurred = rules.filter(rule => rule.declarations.some(([name]) => name.endsWith("backdrop-filter")));
  assert.deepEqual([...new Set(blurred.flatMap(rule => rule.selectors))], [".layout::before", 'html[data-render="software"] .layout::before']);
  // 흐림을 켜는 선언은 유리 판의 기본 규칙 하나뿐이다. 나머지는 모두 끄는 선언이다.
  assert.deepEqual(blurred.filter(rule => rule.declarations.some(([name, value]) => name === "backdrop-filter" && value !== "none")).map(rule => [rule.selectors.join(), rule.context.length]), [[".layout::before", 0]]);
  for (const name of ["backdrop-filter", "-webkit-backdrop-filter"]) assert.equal(declared(".layout::before", [name]), "var(--glass-blur)", name);
  assert.equal(variables.get("--glass-blur"), "blur(14px) saturate(1.25)");
  assert.equal(declared(".layout::before", ["background"]), "var(--glass-plate)");
  assert.equal(declared(".layout::before", ["pointer-events"]), "none");
  assert.equal(declared(".layout::before", ["z-index"]), "-1");
  // 유리 판 색은 음양각 면과 같은 색을 옅게 깐 것이다. 흐림을 쓸 수 없는 브라우저와 투명도 줄이기를 켠 기기에서는 흐림 없이 거의 불투명한 같은 색이다.
  assert.deepEqual(colors("var(--glass-plate)", lightEnv), [[237, 241, 246, .56]]);
  assert.deepEqual(colors("var(--glass-plate-solid)", lightEnv), [[237, 241, 246, .94]]);
  for (const look of [darkEnv, systemDarkEnv]) {
    assert.deepEqual(colors("var(--glass-plate)", look), [[19, 35, 58, .58]]);
    assert.deepEqual(colors("var(--glass-plate-solid)", look), [[19, 35, 58, .94]]);
  }
  const calm = rules.filter(rule => rule.context.some(header => header.includes("prefers-reduced-transparency: reduce")));
  assert.deepEqual(calm.map(rule => [rule.selectors, Object.fromEntries(rule.declarations)]),
    [[[".layout::before"], { background: "var(--glass-plate-solid)", "-webkit-backdrop-filter": "none", "backdrop-filter": "none" }]]);
  // 그래픽 가속 없이 CPU로 그리는 브라우저(<html data-render="software">)에서도 같은 값으로 바꾼다. 흐림이 CPU로는 비싸다(잰 값은 UI_NOTES).
  const software = rules.filter(rule => rule.selectors.some(selector => selector.includes('[data-render="software"]')));
  assert.deepEqual(software.map(rule => [rule.selectors, rule.context, Object.fromEntries(rule.declarations)]),
    [[['html[data-render="software"] .layout::before'], [], { background: "var(--glass-plate-solid)", "-webkit-backdrop-filter": "none", "backdrop-filter": "none" }]]);
  // 이 표시를 쓰는 규칙은 유리 판 하나뿐이다. 글자 뒤 면은 표시와 상관없이 같다.
  assert.equal([...styles.matchAll(/data-render/g)].length, 2, "주석 한 번, 규칙 한 번");
  assert.deepEqual(colors("var(--relief-surface)", lightEnv), [[237, 241, 246, 1]]);
  for (const look of [darkEnv, systemDarkEnv]) assert.deepEqual(colors("var(--relief-surface)", look), [[19, 35, 58, 1]]);
  for (const selector of ["#conversation-sidebar", ".reply", ".card", ".feature-panel"]) {
    assert.equal(declared(selector, ["background"]), "var(--relief-surface)", selector);
  }
  // 내 질문은 한 단계 다른 색(--tint)의 오목 면이라 답변 말풍선(볼록)과 색·그림자 둘 다로 나뉜다.
  assert.equal(declared(".question", ["background"]), "var(--tint)");
  // 큰 판(.layout)은 투명이고 유리 판이 그 뒤(z-index -1)에 깔린다. 유리 판은 둥근 모서리 없이 오른쪽 위 귀만 사선으로 잘렸다(저장소 소유자 요청, 2026-12-21).
  assert.equal(declared(".layout", ["background"]), "transparent");
  assert.equal(declared(".layout", ["position"]), "relative");
  assert.equal(declared(".layout::before", ["position"]), "absolute");
  assert.equal(find(".layout::before", ["border-radius"]), undefined);
  assert.equal(declared(".layout::before", ["clip-path"]), "polygon(0 0, calc(100% - var(--cut-plate)) 0, 100% var(--cut-plate), 100% 100%, 0 100%)");
});

test("큰 면은 한 지점에 한 장만 깔린다: 첫 화면은 판, 채팅 화면은 목록과 대화 영역", () => {
  // 큰 면은 사진 위에 직접 놓인다. 첫 화면의 판과 채팅 화면의 대화 영역 뒤는 유리 판(.layout::before) 한 장이고, 대화 목록은 불투명 음양각 판이다.
  assert.equal(declared("#conversation-sidebar", ["background"]), "var(--relief-surface)");
  assert.equal(declared(".layout", ["background"]), "transparent");
  // 첫 화면: 대화 영역은 투명이고 목록은 숨긴 채 시작한다.
  assert.equal(declared(".chat", ["background"]), "transparent");
  assert.match(html, /<aside class="conversation-sidebar" id="conversation-sidebar"[^>]*\bhidden>/);
  // 채팅 화면: 판은 첫 화면과 같이 투명이라(기본 규칙) 목록과 대화 영역 사이로 사진이 보인다.
  for (const width of [1280, 960, 390]) {
    assert.equal(declared('body[data-view="chat"] .layout', ["background"], ".layout", { width }), "transparent");
  }
  // 채팅 화면의 유리 판은 대화 영역과 같은 칸에 같은 폭·같은 모서리로 줄어 대화 영역 뒤에만 깔린다. 대화 영역은 투명이고 판 그림자만 건다.
  const chatGlass = 'body[data-view="chat"] .layout::before';
  assert.equal(declared(chatSurface, ["background"]), "transparent");
  for (const selector of [chatGlass, chatSurface]) assert.equal(declared(selector, ["grid-area"]), "1 / 1", selector);
  for (const [name, value] of [["position", "static"], ["justify-self", "center"], ["width", "min(760px, 100%)"], ["height", "100%"], ["box-shadow", "none"]]) {
    assert.equal(declared(chatGlass, [name]), value, name);
  }
  // 채팅 화면의 유리 판·대화 영역·그림자 층은 같은 칸에 같은 폭으로 놓이고 오른쪽 위 귀가 같은 크기로 잘린다.
  const chatShade = 'body[data-view="chat"] .layout::after';
  const panelCut = "0 0, calc(100% - var(--cut-panel)) 0, 100% var(--cut-panel), 100% 100%, 0 100%";
  for (const selector of [chatGlass, chatSurface]) assert.equal(declared(selector, ["clip-path"]), `polygon(${panelCut})`, selector);
  for (const [name, value] of [["content", '""'], ["grid-area", "1 / 1"], ["z-index", "-1"], ["justify-self", "center"], ["width", "min(760px, 100%)"], ["height", "100%"], ["pointer-events", "none"]]) {
    assert.equal(declared(chatShade, [name]), value, name);
  }
  // 그림자 층은 판 모양을 그린 뒤 그림자를 만들고, 판이 놓인 자리를 도려내 바깥 그림자만 남긴다(유리 판 뒤에 불투명 면이 비치면 안 된다).
  assert.ok(declared(chatShade, ["clip-path"]).startsWith("polygon(evenodd, -120px -120px,"));
  assert.ok(declared(chatShade, ["clip-path"]).endsWith(`${panelCut}, 0 0)`));
  // 층은 채팅 화면에만 있다. 첫 화면의 큰 판은 그림자를 쓰지 않는다.
  assert.deepEqual(rules.filter(rule => rule.selectors.some(selector => selector.includes(".layout::after"))).flatMap(rule => rule.selectors), [chatShade]);
  // 사진 위에 선 두 판은 판 그림자(--plate)와 넓은 그림자를 쓴다. 귀가 잘린 대화 영역은 그 값을 안쪽 빛(면)과 바깥 그림자(그림자 층)로 나눠 쓴다.
  // 좁은 화면의 닫힌 서랍은 화면 밖에서 그림자를 흘리지 않는다.
  const lifted = "var(--plate), 0 18px 40px var(--shadow-panel)";
  assert.equal(declared("#conversation-sidebar", ["box-shadow"]), lifted);
  assert.equal(declared(chatSurface, ["box-shadow"]), "var(--plate-bevel)");
  assert.equal(declared(chatShade, ["filter"]), "var(--plate-cast) drop-shadow(0 18px 40px var(--shadow-panel))");
  for (const width of [960, 390]) {
    assert.equal(declared("#conversation-sidebar", ["box-shadow"], undefined, { width }), "none");
    assert.equal(declared('body[data-conversation-drawer="open"] #conversation-sidebar', ["box-shadow"], undefined, { width }), lifted);
  }
  // 판 자체에는 흐림을 주지 않는다. 주면 안쪽 고정 서랍과 가림막의 위치 기준이 판으로 바뀐다.
  assert.equal(find(".layout", ["backdrop-filter", "-webkit-backdrop-filter"]), undefined);
});

test("흰 사진 가정에서 채팅 화면·대화 목록·답변 모드 메뉴의 글자도 4.5 이상이다", () => {
  // 근거 수치: 남색 .50 면 위의 흰 글자는 흰 사진 가정에서 약 3.3:1이라 글자를 바로 올리지 않는다.
  const navyHalf = blend([8, 28, 50, .5], [255, 255, 255]);
  assert.ok(contrast([255, 255, 255], navyHalf) < 4.5);
  assert.ok(contrast([255, 255, 255], blend([8, 28, 50, .68], [255, 255, 255])) > 5.5);
  checkText([
    [".reply", ".reply"], [".question", ".question"], [".status", ".status:not(:empty)"],
    [".evidence .date", ".evidence"], [".composer .composer-hint", ".composer-meta"], [".composer p", ".composer-meta"],
  ], chatParents);
  checkText([
    ["#conversation-sidebar button", ".conversation-item"], ["#conversation-sidebar button", '.conversation-item[aria-current="true"]'],
    ["#conversation-sidebar button", "#conversation-sidebar > button"], ["#conversation-sidebar button", "#conversation-sidebar button:hover"],
    ["#conversation-sidebar button", "#conversation-sidebar .conversation-item button:hover"],
    [".conversation-time", ".conversation-item"], [".conversation-time", '.conversation-item[aria-current="true"]'],
    [".conversation-time", "#conversation-sidebar .conversation-item button:hover"],
    [".conversation-note", ".conversation-note"], [".campus-site-link", ".campus-site-links--compact"],
    [".choice-menu-title", ".choice-menu"], [".choice-menu-name", ".choice-menu"], [".choice-menu-desc", ".choice-menu"],
    [".choice-menu-check", ".choice-menu"], [".choice-menu-name", ".choice-menu-item:hover"], [".choice-menu-desc", ".choice-menu-item:hover"],
    [".choice-menu-name", '.choice-menu-item[aria-checked="true"]'], [".choice-menu-desc", '.choice-menu-item[aria-checked="true"]'],
    [".choice-menu-check", '.choice-menu-item[aria-checked="true"]'],
    [".mode-pill", ".mode-pill"], [".mode-pill", ".mode-pill:hover"],
  ]);
  // 깊이 모드 버튼은 테두리만 그라데이션이고 글자 뒤는 버튼 면(--relief-surface) 한 겹이다.
  assert.match(declared('.mode-pill[data-mode="deep"]', ["background"]), /^linear-gradient\(var\(--relief-surface\), var\(--relief-surface\)\) padding-box, linear-gradient\(/);
  for (const look of themes) {
    const ink = colors(declared(".mode-pill", ["color"]), look)[0].slice(0, 3);
    assert.ok(contrast(ink, colors("var(--relief-surface)", look)[0].slice(0, 3)) >= 4.5, themeName(look));
  }
});

test("흐림을 쓸 수 없어도 글자 뒤 면은 같은 불투명 면이다: 대체 블록은 유리 판만 바꾸고 사진 색이 글자 대비를 바꾸지 않는다", () => {
  // 흐림 대체 블록(@supports not)은 유리 판을 거의 불투명한 면으로 바꾸는 선언 하나뿐이다. 글자 뒤 면은 지원 여부(old)로 달라지지 않는다.
  assert.deepEqual(rules.filter(rule => rule.context.some(header => header.startsWith("@supports not"))).map(rule => [rule.selectors.join(), rule.declarations]),
    [[".layout::before", [["background", "var(--glass-plate-solid)"]]]]);
  const old = { supports: false };
  assert.equal(declared(".layout::before", ["background"], undefined, old), "var(--glass-plate-solid)");
  for (const selector of ["#conversation-sidebar", ".reply", ".card", ".feature-panel", ".composer-meta"]) {
    assert.equal(declared(selector, ["background"], undefined, old), "var(--relief-surface)", selector);
    assert.equal(declared(selector, ["background"], undefined, old), declared(selector, ["background"]), selector);
  }
  assert.equal(declared(".question", ["background"], undefined, old), "var(--tint)");
  // 채팅 화면 판은 두 환경 모두 비운다. 목록은 불투명 판이고 대화 영역 뒤에는 유리 판이 깔린다.
  assert.equal(declared('body[data-view="chat"] .layout', ["background"], ".layout", old), "transparent");
  assert.equal(declared("button.card:hover:not([data-restored])", ["background"], undefined, old), "var(--tint)");
  // 어두운 사진과 흰 사진에서 합성 결과가 같다(사진이 비치지 않는다).
  for (const look of themes) for (const selector of [".reply", ".card", ".question", ".status:not(:empty)", ".conversation-item", ".composer-meta", ".quicklink-card"]) {
    assert.deepEqual(fills(selector, [4, 20, 38], parents, look), fills(selector, [255, 255, 255], parents, look), `${themeName(look)} ${selector}`);
  }
  // 유리 판만 사진에 따라 달라진다. 그래서 판 위에는 글자를 바로 올리지 않는다. 글자는 모두 위의 불투명 면 위에 있다.
  for (const look of themes) for (const env of [look, { ...look, ...old }]) {
    assert.notDeepEqual(fills(".layout::before", [4, 20, 38], parents, env), fills(".layout::before", [255, 255, 255], parents, env), themeName(look));
  }
  checkText([[".reply", ".reply"], [".card-title", ".card"], [".status", ".status:not(:empty)"], [".composer .composer-hint", ".composer-meta"],
    [".evidence .source-link", ".evidence"], [".graduation .shortfall", ".graduation table"], ["#conversation-sidebar button", ".conversation-item"],
    [".site-footer p", ".site-footer"]], parents, old);
  checkText([[".reply", ".reply"], [".status", ".status:not(:empty)"]], chatParents, old);
});

test("로그인 카드는 음양각 면의 판이고, 머리글과 바닥은 불투명 학교 색 띠다", () => {
  // 로그인 카드는 사진 위에 선 판이다(#264). 면은 테마의 음양각 면, 경계는 3:1 선(--plate-edge), 그림자는 판 그림자와 넓은 그림자다.
  for (const [name, light, dark] of [
    ["--relief-surface", "#EDF1F6", "#13233A"],
    ["--plate", "inset 1px 1px 0 rgba(255,255,255,.9), inset -1px -1px 0 rgba(10,37,64,.10), 3px 5px 12px rgba(4,20,38,.28)", "inset 1px 1px 0 rgba(140,180,230,.22), inset -1px -1px 0 rgba(0,0,0,.40), 3px 5px 12px rgba(0,0,0,.50)"],
    ["--shadow-card", "rgba(10,37,64,.18)", "rgba(0,0,0,.50)"],
  ]) {
    assert.equal(variables.get(name), light, name);
    assert.equal(darkAttrVariables.get(name), dark, name);
  }
  assert.equal(variables.get("--plate-edge"), "var(--control-line)");
  assert.equal(darkAttrVariables.get("--plate-edge"), "var(--control-line)");
  // 사진 위 알약(언어 버튼·소개 배지)은 두 테마 모두 남색 반투명에 흰 글자다.
  assert.equal(variables.get("--glass-pill"), "rgba(10,37,64,.62)");
  assert.equal(darkAttrVariables.get("--glass-pill"), "rgba(10,37,64,.62)");
  assert.ok(contrast([255, 255, 255], blend(colors("var(--glass-pill)")[0], [255, 255, 255])) >= 4.5);
  assert.equal(declared(".login-card", ["background"]), "var(--relief-surface)");
  assert.equal(declared(".login-card", ["border"]), "1px solid var(--plate-edge)");
  assert.equal(declared(".login-card", ["box-shadow"]), "var(--plate), 0 30px 80px var(--shadow-card)");
  // 카드 안: 입력칸은 선과 오목 그림자, 시연 계정 버튼은 낮은 볼록이다.
  assert.equal(declared("#login-form input", ["box-shadow"]), "var(--deboss)");
  assert.equal(declared("#demo-student-list button", ["box-shadow"]), "var(--emboss-low)");
  // 유리 면 변수는 남기지 않는다.
  for (const name of ["--glass-card", "--card-end", "--glass-dense", "--panel-surface"]) assert.equal(variables.has(name), false, name);
  // 머리글·바닥 띠(사용자 결정, 2026-12-07: 머리글과 바닥이 흰색 일색이면 안 된다). 흰 유리 띠 변수는 남기지 않는다.
  for (const name of ["--glass-band", "--band-end", "--glass-band-edge", "--glass-account"]) assert.equal(variables.has(name), false, name);
  for (const width of [1280, 390]) {
    assert.equal(find(".login-card", ["backdrop-filter", "-webkit-backdrop-filter"], { width }), undefined);
    // 머리글은 두 테마 모두 학교 남색 → 학교 파랑 띠이고 불투명이라 흐림이 없다. 아래에 학교 노랑 선을 긋는다.
    assert.equal(declared(".masthead", ["background"], undefined, { width }), "linear-gradient(90deg, var(--navy), var(--blue))");
    assert.equal(declared(".masthead", ["color"], undefined, { width }), "var(--white)");
    assert.equal(declared(".masthead", ["border-bottom"], undefined, { width }), "3px solid var(--yellow)");
    assert.equal(find(".masthead", ["backdrop-filter", "-webkit-backdrop-filter"], { width }), undefined);
    // 두 바닥은 같은 띠다. 로그인 바닥만 따로 칠하지 않는다.
    // 바닥 띠는 머리글 띠와 같은 남색 → 파랑 기울기다(저장소 소유자 요청, 2026-12-22).
    assert.equal(declared(".site-footer", ["background"], undefined, { width }), "linear-gradient(90deg, var(--navy), var(--blue))");
    assert.equal(declared(".site-footer", ["color"], undefined, { width }), "var(--white)");
    assert.equal(find("#login-site-footer", ["background", "background-color"], { width }), undefined);
  }
  // 바닥 띠는 머리글과 같은 기울기라 한 색 변수(--foot-band)는 없다. 띠의 흰 글자와 안내 글(--intro-ink)은 기울기의 두 끝 색 모두와 4.5:1을 넘는다.
  for (const map of [variables, darkAttrVariables, darkSystemVariables]) assert.equal(map.has("--foot-band"), false);
  assert.equal(declared(".site-footer p", ["color"]), "var(--intro-ink)");
  for (const look of themes) {
    for (const band of colors("linear-gradient(90deg, var(--navy), var(--blue))", look)) {
      assert.equal(band[3], 1, themeName(look));
      assert.ok(contrast([255, 255, 255], band.slice(0, 3)) >= 4.5, themeName(look));
      assert.ok(contrast(blend(colors("var(--intro-ink)", look)[0], band), band.slice(0, 3)) >= 4.5, themeName(look));
    }
  }
  // 띠 안의 버튼(.band-button)은 남색 반투명 면·옅은 흰 선·흰 글자이고, 올리면 불투명 남색에 흰 선이다(저장소 소유자 요청, 2026-12-20).
  // 모서리는 14px 둥근 네모다. 바닥 띠의 좌우 넘김 버튼(.quicklink-nav)은 예전 그대로 원이다.
  for (const selector of [".band-button", ".quicklink-nav"]) {
    assert.equal(declared(selector, ["background"]), "var(--glass-pill)", selector);
    assert.equal(declared(selector, ["color"]), "var(--white)", selector);
  }
  assert.equal(declared(".band-button", ["border"]), "1px solid var(--band-edge)");
  assert.equal(declared(".band-button", ["border-radius"]), "14px");
  assert.match(declared(".quicklink-nav", ["border", "border-color"]), /var\(--white\)$/);
  for (const selector of [".band-button:not(:disabled):hover", ".quicklink-nav:hover"]) {
    assert.equal(declared(selector, ["background"]), "var(--navy)", selector);
  }
  assert.equal(declared(".band-button:not(:disabled):hover", ["border-color"]), "var(--white)");
  // 로그인은 학교 노랑 면에 남색 글자, 메뉴·안내가 열린 버튼은 흰 면에 남색 글자다. 두 면은 선이 아니라 면 색으로 띠의 두 끝 색과 3:1 이상 구분된다.
  for (const [selector, face] of [[".band-button.login", "var(--yellow)"], ['.band-button[aria-expanded="true"]', "var(--white)"]]) {
    assert.equal(declared(selector, ["background"]), face, selector);
    assert.equal(declared(selector, ["color"]), "var(--navy)", selector);
    for (const look of themes) for (const band of colors("linear-gradient(90deg, var(--navy), var(--blue))", look)) {
      assert.ok(contrast(colors(face, look)[0].slice(0, 3), band.slice(0, 3)) >= 3, `${themeName(look)} ${selector}`);
    }
  }
  // 아이콘은 문서에 직접 그린 선 그림이다. 글자색 선(currentColor)에 학교 노랑 한 점을 두고, 노랑·흰 면 위에서는 그 점을 학교 파랑으로 바꾼다.
  assert.equal(declared(".band-icon", ["stroke"]), "currentColor");
  assert.equal(declared(".band-icon", ["fill"]), "none");
  assert.equal(declared(".band-icon .a", ["stroke"]), "var(--yellow)");
  assert.equal(declared(".band-icon .f", ["fill"]), "var(--yellow)");
  for (const face of [".band-button.login", '.band-button[aria-expanded="true"]']) {
    assert.equal(declared(`${face} .band-icon .a`, ["stroke"]), "var(--blue)", face);
    assert.equal(declared(`${face} .band-icon .f`, ["fill"]), "var(--blue)", face);
  }
  for (const look of themes) {
    // 노랑 점은 남색 반투명 면(띠의 두 끝 색 위)과 3:1 이상, 파랑 점은 노랑·흰 면과 3:1 이상이다.
    for (const band of colors("linear-gradient(90deg, var(--navy), var(--blue))", look)) {
      const face = blend(colors("var(--glass-pill)", look)[0], band.slice(0, 3));
      assert.ok(contrast(colors("var(--yellow)", look)[0].slice(0, 3), face) >= 3, themeName(look));
    }
    for (const face of ["var(--yellow)", "var(--white)"]) {
      assert.ok(contrast(colors("var(--blue)", look)[0].slice(0, 3), colors(face, look)[0].slice(0, 3)) >= 3, `${themeName(look)} ${face}`);
    }
  }
  // 열 개 버튼 모두 아이콘 하나를 가진다. 아이콘은 장식이라 화면 낭독기에는 숨기고 초점도 받지 않는다.
  for (const tag of [...html.matchAll(/<button\b[^>]*\bband-button\b[^>]*>([\s\S]*?)<\/button>/g)].map(match => match[1])) {
    assert.equal([...tag.matchAll(/<svg\b[^>]*\bband-icon\b[^>]*aria-hidden="true" focusable="false">/g)].length, 1, tag.slice(0, 80));
    assert.doesNotMatch(tag, /<img\b|\burl\(|href=/);
  }
});

test("답변 모드 버튼과 메뉴: 480px 이하 아이콘만, 메뉴 너비·좌표 변수·겹침 순서·체크 표시", () => {
  assert.equal(declared(".mode-pill", ["border-radius"]), "var(--corner)");
  assert.equal(declared(".mode-pill", ["min-height"]), "44px");
  assert.equal(find(".mode-pill-label", ["display"]), undefined);
  for (const width of [480, 390, 320]) {
    assert.equal(declared(".mode-pill-label", ["display"], undefined, { width }), "none", `${width}px`);
    assert.equal(declared(".choice-menu", ["width"], undefined, { width }), "min(320px, calc(100vw - 32px))");
  }
  assert.equal(find(".mode-pill-label", ["display"], { width: 481 }), undefined);
  // 언어 버튼은 머리글로 옮기며(저장소 소유자 요청, 2026-12-20) 이름을 1280px부터 보인다. 그보다 좁은 메인 머리글에서는 지구본만 남기고
  // 이름은 aria-label과 이름표가 알린다. 버튼이 둘뿐인 로그인 머리글은 폭과 상관없이 현재 언어 이름을 보인다(#116).
  for (const width of [1279, 480, 390, 360, 320]) {
    for (const part of ["lang-pill-label", "lang-pill-chevron"]) {
      assert.equal(declared(`#lang-button > .${part}`, ["display"], undefined, { width }), "none", `${part} ${width}px`);
    }
    for (const selector of [".lang-pill-label", "#login-lang-button > .lang-pill-label", ".login-lang .lang-pill-label"]) {
      assert.notEqual(find(selector, ["display"], { width }), "none", `${selector} ${width}px`);
    }
  }
  assert.equal(find("#lang-button > .lang-pill-label", ["display"], { width: 1280 }), undefined);
  // 아이콘은 data-mode에 맞는 것 하나만 보인다.
  assert.equal(declared('.mode-pill:not([data-mode="deep"]) .mode-icon[data-icon="deep"]', ["display"]), "none");
  assert.equal(declared('.mode-pill[data-mode="deep"] .mode-icon[data-icon="fast"]', ["display"]), "none");
  // 메뉴는 화면 좌표 변수로만 움직이고, 서랍(11)·테크모(20) 위, 삭제 확인 창 아래에 뜬다.
  assert.equal(declared(".choice-menu", ["position"]), "fixed");
  assert.equal(declared(".choice-menu", ["left"]), "var(--choice-menu-x, 16px)");
  assert.equal(declared(".choice-menu", ["top"]), "var(--choice-menu-y, 16px)");
  assert.match(declared(".choice-menu", ["max-height"]), /100dvh/);
  const layer = selector => Number(declared(selector, ["z-index"]));
  assert.ok(layer(".choice-menu") > layer('.pet-dock[data-placed="true"]') && layer(".choice-menu") > 11);
  assert.ok(layer(".choice-menu") < layer(".confirm-scrim"));
  assert.equal(declared(".choice-menu-check", ["visibility"]), "hidden");
  assert.equal(declared('.choice-menu-item[aria-checked="true"] .choice-menu-check', ["visibility"]), "visible");
  assert.match(declared(".choice-menu-item:focus-visible", ["outline"]), /^2px solid var\(--focus-ring\)$/);
  assert.equal(declared(".choice-menu-item", ["min-height"]), "52px");
});

test("깊이 모드: 고정 테두리는 상태만으로 그리고, 효과는 효과 클래스에만 걸며 움직임 줄이기에서 모두 끈다", () => {
  assert.equal(variables.get("--sky"), "#00A3D9");
  assert.equal(variables.get("--deep-gold"), "#F7C500");
  // 깊이 생각 반짝임은 하늘색 계열이다. 예전 보라(--deep-violet)는 남기지 않는다.
  assert.equal(variables.get("--deep-sky"), "#38BDF8");
  assert.equal(variables.get("--deep-shine"), "rgba(0,163,217,.22)");
  assert.doesNotMatch(styles, /deep-violet|#6A4BD8|106,75,216/i);
  const [red, , blue] = colors("var(--deep-sky)")[0];
  assert.ok(blue > red * 2);
  const gradient = /linear-gradient\(90deg, var\(--sky\), var\(--deep-sky\), var\(--deep-gold\)/;
  assert.match(declared('.mode-pill[data-mode="deep"]', ["background"]), gradient);
  assert.match(declared(".composer-row.is-deep::before", ["background"]), gradient);
  assert.equal(declared(".composer-row.is-deep::before", ["padding"]), "1px");
  for (const selector of ['.mode-pill[data-mode="deep"]', ".composer-row.is-deep", ".composer-row.is-deep::before", ".mode-pill", ".composer-row"]) {
    assert.equal(find(selector, ["animation"]), undefined, selector);
  }
  // 움직임을 거는 규칙 가운데 답변 모드와 생각 칸에 관한 것은 모두 효과 클래스를 거친다.
  const effects = rules.filter(rule => !rule.context.some(header => header.includes("prefers-reduced-motion")))
    .filter(rule => rule.declarations.some(([name, value]) => name === "animation" && value !== "none"))
    .flatMap(rule => rule.selectors)
    .filter(selector => /mode-|composer-row|thinking|choice-menu/.test(selector));
  // 깊이 생각 진입 효과는 빛줄기 하나뿐이다(#152). 나머지 하나는 응답 중 「생각하는 중」 글자 빛이다.
  assert.deepEqual(effects, [".mode-pill.is-flowing::before", ".thinking.is-waiting > summary"]);
  // 빛줄기는 240ms ease-out으로 한 번만 지나간다. 300ms를 넘기지 않고 되풀이하지 않는다.
  const sweep = declared(".mode-pill.is-flowing::before", ["animation"]);
  assert.equal(sweep, "mode-sweep .24s ease-out 1 both");
  const [, amount, unit] = /^mode-sweep (\d*\.?\d+)(ms|s) /.exec(sweep);
  assert.ok(Number(amount) * (unit === "s" ? 1000 : 1) < 300, sweep);
  assert.doesNotMatch(sweep, /infinite|alternate/);
  // 빛줄기 색은 하늘색(--deep-shine)이다. 노랑(--deep-gold)은 움직이지 않는 고정 테두리 고리에만 남는다.
  const shine = declared(".mode-pill.is-flowing::before", ["background"]);
  assert.match(shine, /var\(--deep-shine\)/);
  assert.doesNotMatch(shine, /deep-gold|F7C500/i);
  // 지운 효과의 선택자와 키프레임은 남기지 않는다(주석은 셈하지 않는다).
  const code = styles.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const gone of [/\.mode-spark/, /\.is-bursting/, /\.is-deep-enter/, /\.is-flowing::after/, /mode-star-spin/, /composer-deep-enter/, /mode-border-flow/, /@keyframes mode-spark\b/]) {
    assert.doesNotMatch(code, gone, String(gone));
  }
  assert.deepEqual(rules.flatMap(rule => rule.context).filter(header => /^@keyframes (?:mode-|composer-)/.test(header))
    .filter((header, index, all) => all.indexOf(header) === index), ["@keyframes mode-sweep"]);
  // 움직임 줄이기 설정에서는 효과의 움직임을 끄고 빛줄기는 그리지 않는다.
  const calm = { motion: true };
  for (const selector of effects) assert.equal(declared(selector, ["animation"], undefined, calm), "none !important", selector);
  assert.equal(declared(".mode-pill.is-flowing::before", ["display"], undefined, calm), "none");
  assert.match(declared(".composer-row.is-deep::before", ["background"], undefined, calm), gradient);
  // 버튼 자신의 배경은 효과 클래스와 움직임 설정에 상관없이 고정 표시 하나로 정해진다.
  // 실제 버튼처럼 상태 클래스를 조합해 그 요소에 걸리는 규칙을 모두 모아 계산한다. 예전 결함 두 가지를 함께 본다.
  //  · 흐름 효과 없이 깊이 모드만 켠 버튼에서 300% 배경 때문에 노랑이 잘림
  //  · 흐름 효과가 붙은 채 움직임 줄이기를 켜면 애니메이션만 멈추고 300% 배경이 남아 노랑이 잘림
  const pillParts = selector => {
    const match = /^\.mode-pill((?:\.[\w-]+|\[[^\]]+\])*)$/.exec(selector);
    return match ? [...match[1].matchAll(/\.[\w-]+|\[[^\]]+\]/g)].map(([part]) => part) : null;
  };
  const pillBackground = (state, env) => {
    const result = {};
    for (const rule of rules) {
      if (!applies(rule.context, { ...desktop, ...env })) continue;
      if (!rule.selectors.some(selector => pillParts(selector)?.every(part => state.includes(part)))) continue;
      for (const [name, value] of rule.declarations) if (name.startsWith("background")) result[name] = value;
    }
    return result;
  };
  const fixedRing = /linear-gradient\(90deg, var\(--sky\), var\(--deep-sky\), var\(--deep-gold\)\) 0 0 \/ 100% 100% border-box$/;
  for (const state of [['[data-mode="deep"]'], ['[data-mode="deep"]', ".is-flowing"]]) {
    for (const env of [{ motion: false }, { motion: true }]) {
      const paint = pillBackground(state, env);
      assert.deepEqual(Object.keys(paint), ["background"], `${state.join("")} ${env.motion}`);
      assert.match(paint.background, fixedRing, `${state.join("")} ${env.motion}`);
      assert.doesNotMatch(paint.background, /300%/);
    }
  }
  // 빛줄기는 버튼 뒤 별도 층이고 포인터 입력을 받지 않는다. 3:1 경계선(--edge-strong 안쪽 1px)은 그대로다.
  assert.equal(declared(".mode-pill.is-flowing::before", ["pointer-events"]), "none");
  assert.equal(declared(".mode-pill.is-flowing::before", ["z-index"]), "-1");
  assert.match(declared('.mode-pill[data-mode="deep"]', ["box-shadow"]), /^inset 0 0 0 1px var\(--edge-strong\)/);
  // 생각 중 글자 빛은 글자를 배경으로 칠할 수 있는 브라우저에서만 켠다.
  assert.equal(declared(".thinking.is-waiting > summary", ["background-clip"]), "text");
  assert.equal(declared(".thinking.is-waiting > summary", ["-webkit-background-clip"]), "text");
  assert.equal(find(".thinking.is-waiting > summary", ["color"], { supports: false }), undefined);
});

test("다크 테마에서 남은 밝은 바탕은 말풍선·노랑 표시·깊이 모드 장식·머리글의 노랑 로그인 버튼과 뒤집은 버튼이며 글자 대비를 확인한다", () => {
  const backgrounds = new Map();
  for (const rule of rules) {
    // 글자 모양으로 오려 칠하는 배경(background-clip: text)은 면이 아니라 글자색이다.
    if (rule.declarations.some(([name, value]) => name.endsWith("background-clip") && value === "text")) continue;
    for (const selector of rule.selectors) {
      for (const [name, value] of rule.declarations) {
        if (["background", "background-color"].includes(name)) backgrounds.set(selector, value);
      }
    }
  }
  for (const look of [darkEnv, systemDarkEnv]) {
    const lightSurfaces = [...backgrounds].filter(([, value]) =>
      colors(value, look).some(color => color[3] >= .8 && luminance(color.slice(0, 3)) > .5)
    ).map(([selector]) => selector).sort();
    assert.deepEqual(lightSurfaces, [
      // 머리글 띠 위의 로그인 버튼은 두 테마 모두 학교 노랑 면이고, 메뉴·안내가 열린 버튼은 흰 면에 남색 글자로 뒤집힌다(두 테마 같은 색).
      // 구석의 사용법 버튼도 안내가 열린 동안은 흰 면에 남색 아이콘으로 뒤집힌다(2026-12-22부터 머리글 밖).
      '#guide-button[aria-expanded="true"]', '#guide-button[aria-expanded="true"]:hover',
      ".band-button.login", ".band-button.login:not(:disabled):hover", '.band-button[aria-expanded="true"]', '.band-button[aria-expanded="true"]:not(:disabled):hover',
      ".composer-row.is-deep::before",
      // 안내 카드의 「다음」은 글자색 면이라 다크에서 밝다. 글자는 바탕색(--surface)이다.
      ".guide-actions .guide-next",
      ".login-safety::before", '.mode-pill[data-mode="deep"]', ".pet-dock .pet-says::before", ".pet-says", '[data-campus-step][data-current="true"]',
    ], themeName(look));
  }
  checkText([
    [".composer-row", ".composer-row"], [".composer textarea", ".composer textarea"],
    [".composer textarea::placeholder", ".composer textarea"], [".attach-button", ".attach-button:hover"],
    [".login-safety::before", ".login-safety::before"], [".mode-pill", ".mode-pill:hover"],
  ]);
  // 입력 줄 고정 고리와 빛줄기는 글자가 없는 장식이다. 고리는 안쪽을 가린 채 테두리만 칠한다.
  assert.equal(declared(".composer-row.is-deep::before", ["pointer-events"]), "none");
  assert.equal(declared(".composer-row.is-deep::before", ["mask-composite"]), "exclude");
  assert.equal(declared(".composer-row.is-deep::before", ["-webkit-mask-composite"]), "xor");
  assert.equal(declared(".mode-pill.is-flowing::before", ["pointer-events"]), "none");
});

test("사용법 버튼은 배경 멈춤 버튼과 같은 남색 네모로 화면 왼쪽 위 구석에 있고, 안내가 열린 동안은 흰 면에 남색 아이콘이다", () => {
  // 저장소 소유자 요청(2026-12-22): 사용법은 머리글 밖, 배경 멈춤 버튼처럼 메인 콘텐츠 영역 왼쪽 위 구석에 둔다.
  const tag = html.match(/<button\b[^>]*id="guide-button"[^>]*>/)?.[0] ?? "";
  assert.doesNotMatch(tag, /band-button|lang-pill/);
  assert.match(tag, /aria-label="사용법 안내"/);
  // 모양은 멈춤 버튼과 같다: 44px 네모, 흰 1.5px 선, 남색 면, 흰 아이콘, 올리면 파랑, 초점 고리는 흰 실선 + 남색 띠.
  for (const name of ["border", "border-radius", "background", "color", "padding"]) {
    assert.equal(declared("#guide-button", [name]), declared("#campus-motion-toggle", [name]), name);
  }
  assert.equal(declared("#guide-button:hover", ["background"]), declared("#campus-motion-toggle:hover", ["background"]));
  for (const name of ["outline", "outline-offset", "box-shadow"]) {
    assert.equal(declared("#guide-button:focus-visible", [name]), declared("#campus-motion-toggle:focus-visible", [name]), name);
  }
  checkText([["#guide-button", "#guide-button"], ["#guide-button", "#guide-button:hover"]]);
  // 961px부터는 머리글 바로 아래 왼쪽 28px에 고정한다(멈춤 버튼이 오른쪽 12px에 있는 것과 같은 높이).
  for (const width of [1440, 1280, 961]) {
    assert.equal(declared("#guide-button", ["position"], undefined, { width }), "fixed", `${width}px`);
    assert.equal(declared("#guide-button", ["top"], undefined, { width }), "calc(var(--chat-header-height) + 12px)");
    assert.equal(declared("#guide-button", ["left"], undefined, { width }), "28px");
  }
  // 960px 이하 첫 화면은 같은 자리(왼쪽 12px)에서 문서와 함께 올라간다. 스크롤한 내용 위에 떠 있지 않는다.
  for (const width of [960, 680, 390]) {
    assert.equal(declared("#guide-button", ["position"], undefined, { width }), "absolute", `${width}px`);
    assert.equal(declared("#guide-button", ["left"], undefined, { width }), "12px");
  }
  // 960px 이하 채팅 화면은 아래 펫 줄, 멈춤 버튼(왼쪽 12px) 오른쪽 옆이다. 높이는 멈춤 버튼과 같다.
  const chat = 'body[data-screen="main"][data-view="chat"] #guide-button', caption = 'body[data-screen="main"][data-view="chat"] .campus-caption';
  for (const width of [960, 680, 390]) {
    assert.equal(declared(chat, ["position"], undefined, { width }), "fixed");
    assert.equal(declared(chat, ["left"], undefined, { width }), "64px");
    assert.equal(declared(chat, ["bottom"], undefined, { width }), declared(caption, ["bottom"], undefined, { width }), `${width}px`);
  }
  // 캡션과 같은 층(21)이고, 서랍이 열렸거나 답변 도착 알림이 떠 있으면 캡션처럼 감춘다.
  assert.equal(declared("#guide-button", ["z-index"]), declared(".campus-caption", ["z-index"]));
  assert.equal(declared('body[data-conversation-drawer="open"] #guide-button', ["visibility"]), "hidden");
  assert.equal(declared('body:has(#conversation-toast:not([hidden])) #guide-button', ["visibility"]), "hidden");
  const pressed = '#guide-button[aria-expanded="true"]';
  // 올려도 열린 모습 그대로다.
  for (const selector of [pressed, `${pressed}:hover`]) {
    assert.equal(declared(selector, ["background"]), "var(--white)");
    assert.equal(declared(selector, ["color"]), "var(--navy)");
  }
  for (const look of themes) {
    const fill = colors("var(--white)", look)[0], mark = colors("var(--navy)", look)[0];
    assert.equal(fill[3], 1, themeName(look));
    assert.equal(mark[3], 1, themeName(look));
    // 아이콘·글자와 면은 4.5:1 이상이다. 닫힌 버튼의 면이 남색이라 같은 값이 연 면과 닫힌 면의 구별(3:1)도 보장한다.
    assert.ok(contrast(mark.slice(0, 3), fill.slice(0, 3)) >= 4.5, themeName(look));
  }
  // 안내문과 안내 줄에는 display를 hidden보다 앞세우는 규칙이 없다. 안내문은 hidden 속성으로 숨는다.
  assert.ok(!rules.some(rule => rule.selectors.some(selector => selector.includes("composer-hint"))
    && rule.declarations.some(([name]) => name === "display")));
  // 안내 줄은 위아래 안쪽 여백이 0이다. 안내문이 숨고 알림이 비면 줄 높이가 0이 되어 면이 보이지 않는다.
  assert.equal(declared(".composer-meta", ["padding"]), "0 12px");
  assert.equal(declared(".composer .composer-hint", ["margin"]), "0");
});

test("로그인과 보내기 gradient 양 끝은 흰 글자 대비 4.5 이상이다", () => {
  for(const selector of [".login-submit",".primary",".primary:not(:disabled):hover"]) {
    assert.match(declared(selector,["background"]),/linear-gradient\(135deg,var\(--control-start\),var\(--control-end\)\)/);
    for(const color of colors(declared(selector,["background"]))) assert.ok(contrast([255,255,255],color.slice(0,3))>=4.5,selector);
  }
});

test("로그인 카드와 큰 판에는 흐림을 걸지 않으며 로고는 여백 없이 띠 위에 놓는다", () => {
  for (const selector of [".login-card", ".masthead", ".layout"]) assert.equal(find(selector,["backdrop-filter","-webkit-backdrop-filter"]),undefined,selector);
  assert.equal(declared(".brand-logo",["padding"]),"0");
  assert.equal(declared(".login-brand",["border-radius"]),"0");
  assert.equal(declared(".chat",["background"]),"transparent");
});

test("두 로고 자리는 테두리·받침 없이 그림을 표시하고, 카드는 테마에 맞는 로고 한 장만 보인다", () => {
  for (const selector of [".brand-logo", ".login-brand"]) {
    assert.ok(["block", "inline-block"].includes(declared(selector, ["display"])), selector);
    assert.equal(declared(selector, ["padding"]), "0");
    assert.equal(declared(selector, ["background"]), "transparent");
    assert.equal(declared(selector, ["border"]), "0");
    assert.equal(declared(selector, ["box-shadow"]), "none");
  }
  // 로고 그림 뒤에는 어떤 테마에서도 받침 판을 깔지 않는다(사용자 결정, 2026-12-07). 그림 규칙에 바탕·여백·둥근 모서리가 없다.
  for (const rule of rules) {
    if (!rule.selectors.some(selector => /\.(brand-logo|login-brand)\b.*\b(img|logo-original|logo-reversed)\b/.test(selector))) continue;
    for (const [name] of rule.declarations) assert.ok(!["background", "background-color", "padding", "border-radius", "box-sizing"].includes(name), `${rule.selectors.join(",")} ${name}`);
  }
  // 머리글의 밝은 로고(흰 글자)는 띠 위에 바로 놓인다. 띠의 양 끝 색은 흰 글자와 4.5:1을 넘는다.
  for (const band of colors(declared(".masthead", ["background"]))) assert.ok(contrast([255, 255, 255], band.slice(0, 3)) >= 4.5);
  // 카드에는 바탕이 투명한 원래 로고와 밝은 로고가 함께 있고, 테마 변수가 한 장만 보인다. 라이트는 원래 로고, 다크는 밝은 로고다.
  assert.equal(declared(".login-brand > .logo-original", ["display"]), "var(--logo-original)");
  assert.equal(declared(".login-brand > .logo-reversed", ["display"]), "var(--logo-reversed)");
  for (const look of themes) {
    const dark = isDark(look);
    assert.equal(resolve("var(--logo-original)", look), dark ? "none" : "block", themeName(look));
    assert.equal(resolve("var(--logo-reversed)", look), dark ? "block" : "none", themeName(look));
    // 보이는 로고의 글자색(원래 로고는 검정, 밝은 로고는 흰색)이 카드 면과 4.5:1을 넘는다.
    for (const photo of [[4, 20, 38], [255, 255, 255]]) for (const back of fills(".login-card", photo, parents, look)) {
      assert.ok(contrast(dark ? [255, 255, 255] : [0, 0, 0], back) >= 4.5, themeName(look));
    }
  }
  // 제목 그림(흰 글자 조각)은 두 테마 모두 사진 위 남색 막과 테마별 그림자 받침 위에 놓는다.
  for (const selector of [".title-lettering > img", ".main-lettering > img"]) {
    assert.equal(declared(selector, ["filter"]), "drop-shadow(0 2px 12px var(--lettering-shadow))");
  }
  assert.notEqual(resolve("var(--lettering-shadow)", lightEnv), resolve("var(--lettering-shadow)", darkEnv));
  for (const look of themes) assert.ok(colors("var(--overlay-top)", look)[0][3] >= .5, themeName(look));
  // 사진 위 글자(소개·인사말·제목 대체 글자)는 테마와 상관없이 흰 계열이다.
  for (const selector of [".login-intro", ".main-welcome", ".main-welcome #main-greeting", ".main-title-fallback"]) {
    assert.match(declared(selector, ["color"]), /^var\(--(white|intro-ink)\)$/, selector);
  }
});

test("확정 제목 그림과 치수선·눈금·대체 제목을 제공하고 옛 그림·알약은 요청하지 않는다", () => {
  assert.match(html,/<img[^>]*src="\/chat-assets\/title-lettering.png"[^>]*alt="졸업까지, 아이오와 함께"/);
  assert.doesNotMatch(html+styles+script,/calligraphy-title|calligraphy-fallback|EastSeaDokdo|feature-pills/);
  assert.match(html,/class="drawing-dimension"[^>]*aria-hidden="true"/);
  assert.match(html,/KIT · ACADEMIC GUIDE  ⟵ 2026 ⟶/);
  assert.match(html,/class="title-ticks"[^>]*aria-hidden="true"/);
  assert.match(html,/<h1 class="title-fallback">졸업까지, <span><em>아이오<\/em>와 함께<\/span><\/h1>/);
  assert.equal(declared(".title-fallback span",["padding-left"]),"0");
  // 제목 글씨와 줄자는 같은 폭 변수를 쓴다. 390px 이하에서는 화면 폭의 78%다.
  assert.equal(declared(".title-lettering",["width"],undefined,{width:390}),"var(--title-width)");
  assert.equal(declared(".login-intro",["--title-width"],undefined,{width:1440}),"min(clamp(280px, 40vw, 507px), 100%)");
  assert.equal(declared(".login-intro",["--title-width"],undefined,{width:390}),"min(78vw, 100%)");
  assert.ok(styles.includes("clamp(280px, 40vw, 507px)"));
  // 소개 알약("국립금오공과대학교 학사 안내")은 없다. 서비스 이름 글씨는 로그인 머리글 한 곳에만 있다(저장소 소유자 결정, 2026-12-10).
  assert.doesNotMatch(html+styles+script,/intro-badge/);
  assert.equal(html.split("국립금오공과대학교 학사 안내").length,1);
  assert.equal(html.split("/chat-assets/brand-lettering.png").length,2);
  assert.match(html,/<header class="masthead">[\s\S]*?<span class="brand-lettering" data-brand-slot hidden><img src="\/chat-assets\/brand-lettering\.png" alt="금오공대 학사 안내" data-lettering-en="\/chat-assets\/brand-lettering-en\.png" data-lettering-zh="\/chat-assets\/brand-lettering-zh\.png"><\/span><span class="brand-name">금오공대 학사 안내<\/span>/);
  assert.equal(declared(".brand-lettering:not([hidden]) + .brand-name",["display"]),"none");
  assert.equal(declared(".drawing-dimension",["font-size"]),"11px");
  assert.equal(declared(".drawing-dimension",["letter-spacing"]),".22em");
  assert.equal(declared(".intro-description",["font-size"]),"17px");
  assert.equal(declared(".title-lettering:not([hidden]) + .title-fallback",["display"]),"none");
});

test("기능 배지는 42px의 금오 구슬 꼴이고 선 아이콘은 23px이다", () => {
  assert.equal(declared(".feature-badge",["width"]),"42px"); assert.equal(declared(".feature-badge",["height"]),"42px");
  assert.equal(declared(".feature-badge",["border-radius"]),"6px 50% 50% 50%");
  assert.equal(declared(".feature-badge svg",["width"]),"23px"); assert.equal(declared(".feature-badge svg",["stroke-width"]),"1.7");
  assert.equal(declared(".feature-badge .a",["stroke"]),"var(--yellow)"); assert.equal(declared(".feature-badge .f",["fill"]),"var(--yellow)");
  // 배지는 카드 여섯 장과, 내용을 보여 주는 두 패널(학사 일정·캠퍼스 안내)의 제목에 하나씩 있다.
  assert.equal([...html.matchAll(/class="feature-badge"/g)].length,8);
  assert.equal([...html.matchAll(/<button type="button" class="card"[^>]*>\s*<span class="card-heading"><span class="feature-badge"/g)].length,6);
  assert.deepEqual([...html.matchAll(/<h4 class="panel-title" id="panel-(\w+)-title"[^>]*><span class="feature-badge"/g)].map(m=>m[1]),["calendar","campus"]);
});

const landing = /<div id="empty"[\s\S]*?(?=<noscript>)/.exec(html)?.[0] ?? "";

test("기능 카드 여섯 개·패널·질문과 보안 문서 약속을 유지한다",()=>{
  assert.deepEqual([...landing.matchAll(/<span class="card-title">([^<]+)<\/span>/g)].map(m=>m[1]),["졸업 요건 진단","비교과 추천","사진으로 묻기","규정 질문","학사 일정","캠퍼스 안내"]);
  const cards=[...landing.matchAll(/<button type="button" class="card"[^>]*>[\s\S]*?<\/button>/g)]; assert.equal(cards.length,6);
  for(const [card]of cards) assert.doesNotMatch(card,/data-action/);
  // 카드에는 아이콘과 이름만 있다. 설명 글(.card-text)은 두지 않는다(저장소 소유자 요청 2026-12-21).
  for(const [card]of cards) assert.match(card,/^<button type="button" class="card"[^>]*>\s*<span class="card-heading"><span class="feature-badge" aria-hidden="true"><svg[\s\S]*?<\/svg><\/span><span class="card-title">[^<]+<\/span><\/span>\s*<\/button>$/);
  assert.doesNotMatch(landing,/card-text|panel-text/);
  assert.equal(html.split('/chat-assets/chat.css').length,2); assert.equal(html.split('/chat-assets/chat.js').length,2);
  assert.doesNotMatch(html,/\sstyle=|<style\b|<script(?![^>]*src=)/);
});

test("그림 자리는 숨긴 채 시작하며 서버가 준비하는 주소만 읽는다",()=>{
  const images=[...html.matchAll(/<img\b[^>]*>/g)].map(m=>m[0]);
  // 그림은 모두 그림 자리의 맨 앞에 이어서 놓인다. 로그인 카드의 로고 자리만 테마별 그림 두 장을 담는다.
  const slots=[...html.matchAll(/<\w+[^>]*\bdata-brand-slot\b[^>]*>\s*((?:<img\b[^>]*>\s*)+)/g)];
  const inside=slots.map(m=>[...m[1].matchAll(/<img\b[^>]*>/g)].map(image=>image[0]));
  assert.deepEqual(inside.flat(),images); for(const [slot]of slots)assert.match(slot,/data-brand-slot hidden>/);
  const pairs=slots.filter((_,index)=>inside[index].length>1);
  assert.equal(pairs.length,1); assert.match(pairs[0][0],/^<span class="login-brand" data-brand-slot hidden>/);
  assert.deepEqual(inside[slots.indexOf(pairs[0])].map(image=>[/class="([^"]+)"/.exec(image)?.[1],/src="([^"]+)"/.exec(image)[1]]),
    [["logo-original","/chat-assets/kumoh-signature.png"],["logo-reversed","/chat-assets/kumoh-signature-light.png"]]);
  const allowed = new Set(["/chat-assets/brand-lettering.png", "/chat-assets/title-lettering.png", "/chat-assets/main-lettering.png", "/chat-assets/techmo-sprite.png", "/chat-assets/kumoh-signature.png", "/chat-assets/kumoh-signature-light.png"]);
  for (const image of images) assert.ok(allowed.has(/src="([^"]+)"/.exec(image)[1]));
});


class FakeElement {
  children = [];
  listeners = new Map();
  attributes = new Map();
  dataset = {};
  textContent = "";
  className = "";
  value = "";
  parent = null;
  hidden = false;
  image = null;
  focused = 0;
  clicked = 0;

  constructor(tagName) {
    this.tagName = tagName;
  }

  set innerHTML(_value) {
    throw new Error("innerHTML must not be used");
  }

  append(...nodes) {
    for (const node of nodes) {
      if (node instanceof FakeElement) {
        node.remove();
        node.parent = this;
      }
      this.children.push(node);
    }
  }

  replaceChildren(...nodes) {
    for (const child of this.children) if (child instanceof FakeElement) child.parent = null;
    this.children = [];
    this.append(...nodes);
  }

  remove() {
    if (!this.parent) return;
    const index = this.parent.children.indexOf(this);
    if (index >= 0) this.parent.children.splice(index, 1);
    this.parent = null;
  }

  addEventListener(event, listener) {
    this.listeners.set(event, [...(this.listeners.get(event) ?? []), listener]);
  }

  fire(event) {
    for (const listener of this.listeners.get(event) ?? []) listener({ preventDefault() {} });
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  removeAttribute(name) {
    this.attributes.delete(name);
  }

  hasAttribute(name) {
    return this.attributes.has(name);
  }

  querySelectorAll(selector) {
    // 그림 자리가 자기 안의 그림을 모두 찾을 때 쓴다. 로그인 카드의 로고 자리에는 두 장이 있다.
    if (selector === "img") return descendants(this).filter(node => node.tagName === "img");
    if (!selector.startsWith(".")) return [];
    const name = selector.slice(1);
    return descendants(this).filter(node => node.className.split(" ").includes(name));
  }

  // 그림 자리가 자기 안의 그림을 찾을 때만 쓴다.
  querySelector(selector) {
    return selector === "img" ? this.image : null;
  }

  scrollIntoView() {}

  focus() {
    this.focused += 1;
  }

  click() {
    this.clicked += 1;
  }
}

function descendants(node) {
  const found = [];
  for (const child of node.children) {
    if (child instanceof FakeElement) found.push(child, ...descendants(child));
  }
  return found;
}

// 가상 그림 상태. 브라우저는 로드가 끝나면 complete를 참으로 두고, 그릴 수 있을 때만 naturalWidth를 0보다 크게 둔다.
const waiting = () => ({ complete: false, naturalWidth: 0 });
const drawn = width => ({ complete: true, naturalWidth: width });
const broken = () => ({ complete: true, naturalWidth: 0 });

// 실제 index.html에 적힌 기능 카드 여섯 장을 그대로 가짜 요소로 옮긴다. [이름, data-feature] 순서쌍이다.
// 졸업 요건 진단·비교과 추천·사진으로 묻기·규정 질문 카드는 누르면 바로 기능을 부른다(chat.js의 runFeature). 기능을 부르던 패널 안 시작 버튼(data-action)은 없다.
// 학사 일정·캠퍼스 안내 카드가 패널을 여닫는 동작은 feature_panels.test.mjs가 본다.
const cardTags = [...landing.matchAll(
  /<button type="button" class="card" data-feature="([^"]+)"([^>]*)>[\s\S]*?<span class="card-title">([^<]+)<\/span>/g,
)];
const cardsInPage = cardTags.map(match => [match[3].trim(), match[1]]);
// 카드마다 index.html에 적힌 나머지 속성(패널을 여는 두 카드의 aria-controls·aria-expanded). 가짜 카드에 그대로 옮긴다.
const cardAttributes = new Map(cardTags.map(match => [match[1], [...match[2].matchAll(/ ([\w-]+)="([^"]*)"/g)].map(([, name, value]) => [name, value])]));

const chatPath = "/api/v1/chat";
const graduationPath = "/api/v1/graduation-demo?student_id=demo-d02";

// 가짜 서버. 받은 주소를 적어 두고, 질문에는 근거 없음으로, 졸업 요건 진단에는 실패로 답한다.
function serving(requests) {
  return async path => {
    requests.push(path);
    if (path === chatPath) {
      return { ok: true, json: async () => ({ session_id: "fictional-session", answered: false, answer: null, citations: [] }) };
    }
    return { ok: false, status: 500, json: async () => ({ detail: "fictional error" }) };
  };
}

function loadLanding({ logo = waiting(), techmo = waiting(), fetch, lettering = null, lang = null, partner = null } = {}) {
  const requests = [];
  const elements = new Map();
  const slots = [logo, techmo, ...(lettering ? [lettering] : [])].map((state, index) => {
    const slot = new FakeElement("slot");
    // index.html에서 그림 자리는 hidden으로 시작한다. 세 번째 자리는 한국어 글씨가 든 제목 그림이다.
    slot.hidden = true;
    if (index === 2) slot.className = "title-lettering";
    if (state) {
      slot.image = Object.assign(new FakeElement("img"), state);
      slot.append(slot.image);
    }
    // partner를 주면 로고 자리에 두 번째 그림(다른 테마용 로고)을 더 둔다.
    if (index === 0 && partner) {
      slot.partner = Object.assign(new FakeElement("img"), partner);
      slot.append(slot.partner);
    }
    return slot;
  });
  // lang을 주면 그 언어를 저장해 둔 브라우저처럼 시작한다.
  const window = { matchMedia: () => ({ matches: false }) };
  if (lang) window.localStorage = { getItem: key => key === "kumoh-chat-lang:v1" ? lang : null, setItem() {}, removeItem() {} };
  const cards = cardsInPage.map(([label, feature]) => {
    const card = new FakeElement("button");
    card.textContent = label;
    card.dataset.feature = feature;
    for (const [name, value] of cardAttributes.get(feature)) card.setAttribute(name, value);
    return card;
  });
  const lists = { "[data-brand-slot]": slots, "[data-feature]": cards };

  runInNewContext(script, {
    document: {
      addEventListener() {},
      querySelector(selector) {
        if (!elements.has(selector)) {
          elements.set(selector, new FakeElement(selector));
          if (selector === "#demo-students") elements.get(selector).hidden = true;
        }
        return elements.get(selector);
      },
      querySelectorAll: selector => lists[selector] ?? [],
      createElement: tag => new FakeElement(tag),
      createTextNode: value => value,
    },
    window,
    URL,
    AbortSignal: { timeout: () => undefined },
    fetch: (path, options) => path === "/api/v1/demo-students"
      ? Promise.resolve({ ok: true, json: async () => ({ students: [
        { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true },
      ] }) })
      : path === "/api/v1/demo-login" ? Promise.resolve({ status: 200, json: async () => ({ student: { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true } }) })
      : (fetch ?? serving(requests))(path, options),
  }, { filename: "chat.js" });

  const shown = {
    lettering: slots[2],
    async selectStudent() {
      elements.get("#demo-login").fire("click");
      await setImmediate();
      elements.get("#student-number").value = "20990002";
      elements.get("#student-password").value = "demo-d02-pass";
      elements.get("#login-form").fire("submit");
      await setImmediate();
    },
    requests,
    logo: slots[0],
    techmo: slots[1],
    cards,
    card: label => cards.find(card => card.textContent === label),
    // 요청 중 잠금. 가짜 요소의 fire는 잠긴 버튼도 누르므로, 잠금은 이 값으로 따로 본다.
    locked: () => cards.map(card => Boolean(card.disabled)),
    // 카드마다 지금 적힌 펼침 표시(aria-expanded). 적혀 있지 않으면 null이다.
    expanded: () => cards.map(card => card.attributes.get("aria-expanded") ?? null),
    // 화면 요소를 선택자로 꺼낸다. chat.js가 이미 찾은 요소만 들어 있다.
    get: selector => elements.get(selector),
    transcript: elements.get("#transcript"),
    empty: elements.get("#empty"),
    reset: elements.get("#reset"),
    composer: elements.get("#composer"),
    input: elements.get("#question"),
    file: elements.get("#photo-file"),
  };
  shown.transcript.append(shown.empty);
  return shown;
}

function finish(slot, state, signal) {
  Object.assign(slot.image, state);
  slot.image.fire(signal);
}

test("그림 로드에 성공하면 그 자리만 보이고, 아직 받는 중인 자리는 숨긴 채 남는다", () => {
  const shown = loadLanding();
  assert.equal(shown.logo.hidden, true);
  assert.equal(shown.techmo.hidden, true);

  finish(shown.logo, drawn(782), "load");
  assert.equal(shown.logo.hidden, false);
  assert.equal(shown.techmo.hidden, true);

  finish(shown.techmo, drawn(468), "load");
  assert.equal(shown.techmo.hidden, false);
});

test("그림이 두 장인 로고 자리는 두 장을 모두 받았을 때만 보인다", () => {
  // 한 장만 받은 채로 자리를 보이면, 다른 테마에서 깨진 그림이 보인다. 그래서 둘 다 받을 때까지 글자 이름을 남긴다.
  const shown = loadLanding({ partner: waiting() });
  finish(shown.logo, drawn(782), "load");
  assert.equal(shown.logo.hidden, true);
  Object.assign(shown.logo.partner, drawn(782));
  shown.logo.partner.fire("load");
  assert.equal(shown.logo.hidden, false);

  // 둘째 그림이 깨지면 첫째가 받아져도 숨긴 채 둔다. 스크립트가 늦게 실행돼 신호를 놓쳐도 같다.
  const half = loadLanding({ logo: drawn(782), partner: waiting() });
  assert.equal(half.logo.hidden, true);
  Object.assign(half.logo.partner, broken());
  half.logo.partner.fire("error");
  assert.equal(half.logo.hidden, true);
  assert.equal(loadLanding({ logo: drawn(782), partner: broken() }).logo.hidden, true);
  assert.equal(loadLanding({ logo: broken(), partner: drawn(782) }).logo.hidden, true);
  assert.equal(loadLanding({ logo: drawn(782), partner: drawn(782) }).logo.hidden, false);
});

test("그림 로드에 실패하면 자리를 숨긴 채 두고 다른 그림으로 바꾸지 않는다", () => {
  const shown = loadLanding();
  finish(shown.logo, broken(), "error");
  finish(shown.techmo, broken(), "error");

  for (const slot of [shown.logo, shown.techmo]) {
    assert.equal(slot.hidden, true);
    assert.deepEqual(slot.children, [slot.image]);
    assert.equal(slot.image.src, undefined);
    assert.equal(slot.image.attributes.size, 0);
  }
});

test("스크립트가 늦게 실행돼 신호를 놓쳐도, 이미 끝난 성공은 보이고 이미 끝난 실패는 숨는다", () => {
  const shown = loadLanding({ logo: drawn(782), techmo: broken() });
  assert.equal(shown.logo.hidden, false);
  assert.equal(shown.techmo.hidden, true);

  const reversed = loadLanding({ logo: broken(), techmo: drawn(468) });
  assert.equal(reversed.logo.hidden, true);
  assert.equal(reversed.techmo.hidden, false);
});

// 이 가짜 화면에는 Image와 data-lettering-* 속성이 없다. 그 언어 그림을 받지 못한 경우와 같아 글자 제목이 남는다.
// 그림을 바꾸는 순서는 아래 「언어별 제목 그림」 검사들이 letteringSwitcher만 떼어 본다.
test("영어·중국어 화면은 그 언어 그림을 받기 전에는 한국어 제목 그림이 받아져도 숨긴 채 두고 다른 그림은 보인다", () => {
  for (const lang of ["en", "zh"]) {
    const shown = loadLanding({ lettering: waiting(), lang });
    finish(shown.lettering, drawn(1014), "load");
    finish(shown.logo, drawn(782), "load");
    assert.equal(shown.lettering.hidden, true, lang);
    assert.equal(shown.logo.hidden, false, lang);
    const ready = loadLanding({ lettering: drawn(1014), lang });
    assert.equal(ready.lettering.hidden, true, lang);
  }
  const korean = loadLanding({ lettering: waiting() });
  finish(korean.lettering, drawn(1014), "load");
  assert.equal(korean.lettering.hidden, false);
});

test("한 그림이 없어도 다른 그림과 화면 초기화는 그대로 진행된다", () => {
  const shown = loadLanding({ logo: null, techmo: drawn(468) });
  assert.equal(shown.logo.hidden, true);
  assert.equal(shown.techmo.hidden, false);
  assert.equal(shown.composer.listeners.has("submit"), true);
});

test("그림이 실패한 뒤에도 질문을 보낼 수 있고, 새 대화가 같은 첫 화면을 되돌린다", async () => {
  const shown = loadLanding({ logo: broken(), techmo: broken() });

  shown.input.value = "가상 별빛열람증을 누가 발급하나요?";
  shown.composer.fire("submit");
  assert.equal(shown.transcript.children.includes(shown.empty), false);
  await setImmediate();
  assert.deepEqual(shown.requests, ["/api/v1/chat/stream", chatPath]);
  assert.equal(shown.transcript.children.length, 1);

  shown.reset.fire("click");
  assert.deepEqual(shown.transcript.children, [shown.empty]);
  assert.equal(shown.logo.hidden, true);
  assert.equal(shown.techmo.hidden, true);
  assert.equal(shown.input.value, "");
});

test("첫 화면의 카드 여섯 장 가운데 넷은 화면에 이미 있는 기능을 바로 부르고, 기능을 부르는 다른 버튼은 없다", () => {
  assert.deepEqual(cardsInPage, [
    ["졸업 요건 진단", "graduation"],
    ["비교과 추천", "biskit"],
    ["사진으로 묻기", "photo"],
    ["규정 질문", "ask"],
    ["학사 일정", "calendar"],
    ["캠퍼스 안내", "campus"],
  ]);
  // 바로 부르는 카드와 그 기능의 짝이다. 비교과 추천은 졸업 요건 진단과 같은 요청이고, 학사 일정·캠퍼스 안내는 여기에 없어 패널을 연다.
  assert.match(script, /const cardActions = \{ graduation: "graduation", biskit: "graduation", photo: "photo", ask: "ask" \};/);
  assert.match(script, /card\.addEventListener\("click", \(\) => runFeature\(card\)\);/);
  // 패널 안의 시작 버튼(data-action)과 그 버튼을 모으던 코드는 없앴다. 예전 버튼 글도 화면과 사전에 남아 있지 않다.
  assert.equal(html.split("data-action=").length - 1, 0);
  assert.doesNotMatch(script, /\[data-action\]|landingControls|dataset\??\.action/);
  for (const label of ["졸업 체크 시작", "졸업 체크와 추천 보기", "사진 선택", "질문 입력하기"]) assert.equal((html + script).includes(label), false, label);
  // 바로 부르는 네 카드는 패널이 없어 aria-controls·aria-expanded를 적지 않는다. 패널을 여는 두 카드만 적는다.
  const tags = Object.fromEntries([...landing.matchAll(/<button type="button" class="card" data-feature="([^"]+)"([^>]*)>/g)].map(match => [match[1], match[2]]));
  for (const feature of ["graduation", "biskit", "photo", "ask"]) assert.equal(tags[feature], "", feature);
  for (const feature of ["calendar", "campus"]) assert.equal(tags[feature], ` aria-controls="panel-${feature}" aria-expanded="false"`, feature);
  // 「테크모에게 묻기」 글자 버튼은 없앴다(#64).
  assert.equal(landing.includes("테크모에게 묻기"), false);
  // 펫 이름은 서버 쪽 테스트에서 확인한다.
  assert.equal(styles.includes("secondary"), false);
});

for (const label of ["졸업 요건 진단", "비교과 추천"]) {
  test(`「${label}」 카드를 연달아 눌러도 졸업 요건 진단 요청은 하나만 나가고, 끝난 뒤에는 다시 부를 수 있다`, async () => {
    const shown = loadLanding();
    await shown.selectStudent();
    shown.card(label).fire("click");
    // 요청 중에는 바로 기능을 부르는 네 카드를 잠근다. 패널을 여는 두 카드는 잠그지 않는다.
    assert.deepEqual(shown.locked(), [true, true, true, true, false, false]);
    shown.card(label).fire("click");
    assert.equal(shown.transcript.children.includes(shown.empty), false);
    await setImmediate();
    assert.deepEqual(shown.requests, [graduationPath]);
    assert.deepEqual(shown.locked(), Array(6).fill(false));

    shown.reset.fire("click");
    assert.deepEqual(shown.transcript.children, [shown.empty]);
    shown.card(label).fire("click");
    await setImmediate();
    assert.deepEqual(shown.requests, [graduationPath, graduationPath]);
  });
}

test("로그인하기 전의 「졸업 요건 진단」·「비교과 추천」 카드는 요청을 보내지 않고 로그인 화면의 학번 칸으로 보낸다", async () => {
  for (const label of ["졸업 요건 진단", "비교과 추천"]) {
    const shown = loadLanding();
    shown.card(label).fire("click");
    await setImmediate();
    assert.deepEqual(shown.requests, [], label);
    assert.deepEqual(shown.transcript.children, [shown.empty], label);
    assert.equal(shown.get("#login-error").textContent, "이 기능은 로그인한 뒤 쓸 수 있어요", label);
    assert.equal(shown.get("#student-number").focused, 1, label);
    // 기능을 부르지 않았으므로 입력창으로 초점을 옮기지도, 카드를 잠그지도 않는다.
    assert.equal(shown.input.focused, 0, label);
    assert.deepEqual(shown.locked(), Array(6).fill(false), label);
  }
});

test("「사진으로 묻기」 카드는 기존 사진 선택을 열고, 「규정 질문」 카드는 입력창으로 초점을 옮긴다", () => {
  const shown = loadLanding();
  assert.deepEqual(shown.expanded(), [null, null, null, null, "false", "false"]);
  shown.card("사진으로 묻기").fire("click");
  assert.equal(shown.file.clicked, 1);
  assert.equal(shown.input.focused, 0);
  // 숨긴 파일 입력은 초점을 받지 못한다. 클립 버튼이 줄에 보이면 초점은 클립 버튼에 둔다.
  assert.equal(shown.get("#photo-attach").focused, 1);

  shown.card("규정 질문").fire("click");
  assert.equal(shown.input.focused, 1);

  // 요청은 나가지 않고 첫 화면도 그대로다. 두 카드는 패널을 열지 않아 카드 목록이 그대로 보인다.
  assert.deepEqual(shown.requests, []);
  assert.deepEqual(shown.transcript.children, [shown.empty]);
  assert.equal(shown.get("#feature-cards").hidden, false);
  assert.deepEqual(shown.locked(), Array(6).fill(false));
  // 펼침 표시는 패널을 가진 두 카드에만 남는다. 바로 기능을 부르는 카드에 적으면 읽기 도구가 펼쳐지지 않는 버튼을 「접힘」이라고 읽는다.
  assert.deepEqual(shown.expanded(), [null, null, null, null, "false", "false"]);

  // + 메뉴(quick-actions.js)가 켜진 줄에서는 클립 버튼이 줄에서 숨어 초점을 받지 못한다. 그때는 초점을 + 버튼에 둔다.
  const hidden = loadLanding();
  hidden.get("#photo-attach").getClientRects = () => [];
  hidden.card("사진으로 묻기").fire("click");
  assert.equal(hidden.file.clicked, 1);
  assert.deepEqual([hidden.get("#photo-attach").focused, hidden.get(".quick-toggle").focused], [0, 1]);
});

test("대화 요청 중에도 홈 기능의 입력 초점과 사진 선택은 사용할 수 있다", async () => {
  const requests = [];
  let release;
  const held = new Promise(resolve => {
    release = resolve;
  });
  const shown = loadLanding({
    fetch: async path => {
      requests.push(path);
      await held;
      return { ok: false, status: 500, json: async () => ({ detail: "fictional error" }) };
    },
  });

  shown.input.value = "가상 질문";
  shown.composer.fire("submit");
  // 글 답을 기다리는 동안에는 카드를 잠그지 않는다(잠금은 졸업 요건 진단·사진 요청처럼 화면 전체를 잠그는 요청에만 건다).
  assert.deepEqual(shown.locked(), Array(6).fill(false));
  for (const card of shown.cards) card.fire("click");
  assert.deepEqual(requests, ["/api/v1/chat/stream"]);
  assert.equal(shown.file.clicked, 1);
  // 로그인하지 않았으므로 졸업 요건 진단·비교과 추천 카드는 입력창이 아니라 로그인 화면으로 보낸다. 입력창 초점은 「규정 질문」 카드의 한 번이다.
  assert.equal(shown.input.focused, 1);

  release();
  await setImmediate();
  assert.deepEqual(requests, ["/api/v1/chat/stream", chatPath]);
});

// ── 언어별 제목 그림과 교내 주요 사이트 퀵링크 캐러셀(#122) ─────────────────────────
// chat.js에서 해당 함수 묶음만 떼어 가짜 그림·가짜 요소로 돌린다. 실제 학교 사이트에는 요청하지 않는다.
const langCode = script.slice(0, script.indexOf("function trimConversations("));
function scriptBetween(from, until) {
  const start = script.indexOf(from);
  const end = script.indexOf(until, start);
  assert.ok(start >= 0 && end > start, from);
  return script.slice(start, end);
}

class LetteringImage {
  constructor(attributes) {
    this.attributes = new Map(Object.entries(attributes));
    this.complete = true;
    this.naturalWidth = 1014;
  }
  getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  removeAttribute(name) { this.attributes.delete(name); }
}
const titleAttributes = {
  src: "/chat-assets/title-lettering.png", alt: "졸업까지, 아이오와 함께",
  "data-lettering-en": "/chat-assets/title-lettering-en.png?v=fictional-en",
};
// 중국어 그림 주소를 더한 그림. 중국어 그림은 2026-12-22에 글꼴(ZCOOL KuaiLe) 지문을 고정하고 더했다.
const titleWithFictionalZh = { ...titleAttributes, "data-lettering-zh": "/chat-assets/title-lettering-zh.png?v=fictional-zh" };
function letteringPage(attributes = titleAttributes, { withImage = true } = {}) {
  const probes = [];
  // 브라우저의 Image 대신 쓰는 가짜 그림. answer()를 부를 때까지 응답이 오지 않는다.
  class Image {
    constructor() { this.listeners = {}; this.naturalWidth = 0; this.naturalHeight = 0; probes.push(this); }
    addEventListener(type, listener) { this.listeners[type] = listener; }
    setAttribute(name, value) { this[name] = String(value); }
    answer(ok, width = 1200, height = 400) {
      if (ok) Object.assign(this, { naturalWidth: width, naturalHeight: height });
      this.listeners[ok ? "load" : "error"]();
    }
  }
  const image = new LetteringImage(attributes);
  const context = { image, swaps: 0, ...(withImage ? { Image } : {}) };
  runInNewContext(langCode + scriptBetween("function letteringSwitcher(", "// 퀵링크 카드 한 장") +
    "\nconst switcher = letteringSwitcher(image); switcher.onSwap = () => { swaps += 1; };", context);
  return {
    image, probes,
    swaps: () => context.swaps,
    switchTo(lang) { runInNewContext(`uiLang = ${JSON.stringify(lang)}; switcher.follow();`, context); },
    ready: () => runInNewContext("switcher.ready()", context),
  };
}

test("언어별 제목 그림: 받은 뒤에만 주소·alt를 바꾸고 이미지 비율을 사용한다", () => {
  const page = letteringPage();
  assert.equal(page.ready(), true);
  page.switchTo("ko");
  assert.equal(page.probes.length, 0);

  page.switchTo("en");
  assert.deepEqual(page.probes.map(probe => probe.src), ["/chat-assets/title-lettering-en.png?v=fictional-en"]);
  // 받는 중에는 한국어 그림을 그대로 두고 자리를 숨기게 한다.
  assert.equal(page.ready(), false);
  assert.equal(page.image.getAttribute("src"), "/chat-assets/title-lettering.png");
  page.probes[0].answer(true, 1200, 400);
  assert.equal(page.ready(), true);
  assert.equal(page.swaps(), 1);
  assert.deepEqual(Object.fromEntries(["src", "alt", "width", "height"].map(name => [name, page.image.getAttribute(name)])), {
    src: "/chat-assets/title-lettering-en.png?v=fictional-en", alt: "To graduation, with AIO", width: null, height: null,
  });

  // 한국어로 돌아오면 처음 주소·alt를 다시 쓴다.
  page.switchTo("ko");
  assert.equal(page.ready(), true);
  assert.deepEqual(Object.fromEntries(["src", "alt", "width", "height"].map(name => [name, page.image.getAttribute(name)])), {
    src: "/chat-assets/title-lettering.png", alt: "졸업까지, 아이오와 함께", width: null, height: null,
  });

  // 404나 깨진 그림이면 한국어 그림을 그대로 두고 자리를 숨긴다. 바로 뒤의 영어 글자 제목이 보인다.
  const missing = letteringPage();
  missing.switchTo("en");
  missing.probes[0].answer(false);
  assert.equal(missing.ready(), false);
  assert.equal(missing.swaps(), 0);
  assert.equal(missing.image.getAttribute("src"), "/chat-assets/title-lettering.png");

  const bare = letteringPage(titleAttributes, { withImage: false });
  assert.doesNotThrow(() => bare.switchTo("en"));
  assert.equal(bare.ready(), false);
  const unlisted = letteringPage({ src: "/chat-assets/title-lettering.png", alt: "졸업까지, 아이오와 함께" });
  unlisted.switchTo("en");
  assert.equal(unlisted.probes.length, 0);
  assert.equal(unlisted.ready(), false);
});

test("언어별 제목 그림: 중국어도 영어처럼 그림을 먼저 받아 본 뒤에만 바꾸고, 404면 글자 제목을 보인다", () => {
  const page = letteringPage(titleWithFictionalZh);
  page.switchTo("zh");
  assert.deepEqual(page.probes.map(probe => probe.src), ["/chat-assets/title-lettering-zh.png?v=fictional-zh"]);
  assert.equal(page.ready(), false);
  assert.equal(page.image.getAttribute("src"), "/chat-assets/title-lettering.png");
  page.probes[0].answer(true, 858, 373);
  assert.equal(page.ready(), true);
  assert.deepEqual([page.image.getAttribute("src"), page.image.getAttribute("alt")], ["/chat-assets/title-lettering-zh.png?v=fictional-zh", "直到毕业，与 AIO 同行"]);

  // 중국어 그림이 보이던 중에 영어로 바꾸면 영어 그림을 받아 바꾸고, 한국어로 돌아오면 처음 그림이다.
  page.switchTo("en");
  page.probes[1].answer(true);
  assert.equal(page.image.getAttribute("src"), "/chat-assets/title-lettering-en.png?v=fictional-en");
  page.switchTo("ko");
  assert.equal(page.ready(), true);
  assert.equal(page.image.getAttribute("src"), "/chat-assets/title-lettering.png");

  // 404나 깨진 그림이면(두 번 다) 자리를 숨기고 바로 뒤의 중국어 글자 제목이 보인다.
  const missing = letteringPage(titleWithFictionalZh);
  missing.switchTo("zh");
  missing.probes[0].answer(false);
  missing.probes[1].answer(false);
  assert.equal(missing.ready(), false);
  assert.equal(missing.image.getAttribute("src"), "/chat-assets/title-lettering.png");
  // 주소 속성이 없는 그림은 중국어에서 받지 않고 글자 제목이다.
  const unlisted = letteringPage(titleAttributes);
  unlisted.switchTo("zh");
  assert.equal(unlisted.probes.length, 0);
  assert.equal(unlisted.ready(), false);
});

test("언어별 제목 그림: ko→en→zh를 빠르게 바꾸면 늦게 온 영어 그림은 버리고 중국어 그림을 쓴다", () => {
  const page = letteringPage(titleWithFictionalZh);
  page.switchTo("en");
  page.switchTo("zh");
  assert.equal(page.probes.length, 2);
  page.probes[0].answer(true, 1200, 400);
  assert.equal(page.image.getAttribute("src"), "/chat-assets/title-lettering.png");
  assert.equal(page.image.getAttribute("alt"), "졸업까지, 아이오와 함께");
  assert.equal(page.swaps(), 0);
  assert.equal(page.ready(), false);
  page.probes[1].answer(true, 858, 373);
  assert.equal(page.image.getAttribute("src"), "/chat-assets/title-lettering-zh.png?v=fictional-zh");
  assert.equal(page.swaps(), 1);
  assert.equal(page.ready(), true);

  // 받는 도중 한국어로 돌아와도, 늦게 온 그림이 한국어 그림을 덮지 않는다.
  const back = letteringPage();
  back.switchTo("en");
  back.switchTo("ko");
  back.probes[0].answer(true);
  assert.equal(back.image.getAttribute("src"), "/chat-assets/title-lettering.png");
  assert.equal(back.swaps(), 0);
  assert.equal(back.ready(), true);

  // 메인 제목은 크기 속성 없이 시작하므로 바꾼 뒤에도 크기를 적지 않는다. 높이는 CSS가 정한다.
  const main = letteringPage({ src: "/chat-assets/main-lettering.png", alt: "물어봐요, 아이오",
    "data-lettering-en": "/chat-assets/main-lettering-en.png" });
  main.switchTo("en");
  main.probes[0].answer(true, 900, 200);
  assert.equal(main.image.getAttribute("src"), "/chat-assets/main-lettering-en.png");
  assert.equal(main.image.getAttribute("alt"), "Ask AIO");
  assert.equal(main.image.getAttribute("width"), null);
  assert.equal(main.image.getAttribute("height"), null);
  main.switchTo("ko");
  assert.equal(main.image.getAttribute("width"), null);
  assert.equal(main.image.getAttribute("src"), "/chat-assets/main-lettering.png");
});

for (const [kind, attributes, englishAlt] of [
  ["title", titleAttributes, "To graduation, with AIO"],
  ["main", { src: "/chat-assets/main-lettering.png", alt: "물어봐요, 아이오",
    "data-lettering-en": "/chat-assets/main-lettering-en.png" }, "Ask AIO"],
]) {
  const address = attributes["data-lettering-en"];

  test(`${kind}: 영어 그림 요청이 실패하면 같은 주소로 즉시 한 번 더 받는다`, () => {
    for (const load of [false, true]) {
      const page = letteringPage(attributes);
      page.switchTo("en");
      assert.deepEqual(page.probes.map(probe => probe.src), [address]);
      page.probes[0].answer(load, 0);
      assert.deepEqual(page.probes.map(probe => probe.src), [address, address]);
      assert.equal(page.ready(), false);
      assert.equal(page.image.getAttribute("src"), attributes.src);
      assert.equal(page.image.getAttribute("alt"), attributes.alt);
      assert.equal(page.swaps(), 0);
    }
  });

  test(`${kind}: 두 번째 영어 요청이 성공하면 주소와 대체 글을 한 번 반영한다`, () => {
    const page = letteringPage(attributes);
    page.switchTo("en");
    page.probes[0].answer(false);
    assert.equal(page.probes.length, 2);
    page.probes[0].answer(true);
    assert.equal(page.ready(), false);
    assert.equal(page.swaps(), 0);
    page.probes[1].answer(true);
    page.probes[1].answer(true);
    assert.equal(page.ready(), true);
    assert.equal(page.image.getAttribute("src"), address);
    assert.equal(page.image.getAttribute("alt"), englishAlt);
    assert.equal(page.swaps(), 1);
  });

  test(`${kind}: 두 번째 영어 요청도 실패하면 글자 제목을 유지한다`, () => {
    const page = letteringPage(attributes);
    page.switchTo("en");
    page.probes[0].answer(false);
    assert.equal(page.probes.length, 2);
    page.probes[0].answer(false);
    page.probes[1].answer(true, 0);
    page.probes[1].answer(true);
    page.switchTo("en");
    assert.equal(page.probes.length, 2);
    assert.equal(page.ready(), false);
    assert.equal(page.image.getAttribute("src"), attributes.src);
    assert.equal(page.image.getAttribute("alt"), attributes.alt);
    assert.equal(page.swaps(), 0);
  });

  test(`${kind}: 언어 전환 뒤 도착한 영어 요청의 성공과 실패를 무시한다`, () => {
    for (const lang of ["ko", "zh"]) {
      for (const retry of [false, true]) {
        for (const [success, reentered] of [
          [false, false], [false, true], [true, false], [true, true],
        ]) {
          const page = letteringPage(attributes);
          page.switchTo("en");
          if (retry) page.probes[0].answer(false);
          const count = retry ? 2 : 1;
          assert.equal(page.probes.length, count);
          const pending = page.probes[count - 1];
          page.switchTo(lang);
          assert.equal(page.ready(), lang === "ko");
          if (reentered) page.switchTo("en");
          pending.answer(success);
          assert.equal(page.probes.length, count + Number(reentered));
          assert.equal(page.ready(), !reentered && lang === "ko");
          assert.equal(page.image.getAttribute("src"), attributes.src);
          assert.equal(page.image.getAttribute("alt"), attributes.alt);
          assert.equal(page.swaps(), 0);
        }
      }
    }
  });

  test(`${kind}: 영어로 돌아올 때 이전 영어 그림을 보이지 않는다`, () => {
    const page = letteringPage(attributes);
    page.switchTo("en");
    page.probes[0].answer(true);
    assert.equal(page.ready(), true);
    page.switchTo("zh");
    page.switchTo("en");
    assert.equal(page.ready(), false);
    page.probes[1].answer(false);
    assert.equal(page.probes.length, 3);
    assert.equal(page.ready(), false);
    page.probes[2].answer(false);
    assert.equal(page.probes.length, 3);
    assert.equal(page.ready(), false);
    assert.equal(page.swaps(), 1);
    page.switchTo("ko");
    assert.equal(page.ready(), true);
    assert.equal(page.image.getAttribute("src"), attributes.src);
    assert.equal(page.image.getAttribute("alt"), attributes.alt);
  });
}

test("힌디어 화면은 제목 그림이 없어 그림을 요청하지 않고 글자 제목을 보이며, 다른 언어로 돌아오면 그 그림을 다시 쓴다", () => {
  const page = letteringPage(titleWithFictionalZh);
  page.switchTo("hi");
  assert.equal(page.probes.length, 0);
  assert.equal(page.ready(), false);
  page.switchTo("en");
  page.probes[0].answer(true);
  assert.equal(page.ready(), true);
  // 영어 그림을 받은 뒤에도 힌디어 화면에 영어 제목 그림이 남지 않는다.
  page.switchTo("hi");
  assert.equal(page.ready(), false);
  assert.equal(page.probes.length, 1);
  page.switchTo("ko");
  assert.equal(page.ready(), true);
  assert.equal(page.image.getAttribute("src"), titleWithFictionalZh.src);
});

// 서버가 두 그림을 내주는지는 test_web.py가 본다. 여기서는 화면 쪽 주소만 본다.
test("세 제목 그림은 영어·중국어 주소를 data 속성으로 갖고, 화면은 두 언어 그림을 쓴다", () => {
  for (const kind of ["title", "main", "brand"]) {
    const tag = new RegExp(`<img src="/chat-assets/${kind}-lettering\\.png"[^>]*>`).exec(html)?.[0] ?? "";
    assert.ok(tag.includes(`data-lettering-en="/chat-assets/${kind}-lettering-en.png"`), kind);
    assert.ok(tag.includes(`data-lettering-zh="/chat-assets/${kind}-lettering-zh.png"`), kind);
    assert.doesNotMatch(tag, /\s(?:width|height)=/);
  }
  assert.match(script, /const letteringLangs = \["en", "zh"\];/);
});

// 운영자가 2026-11-17 학교 누리집에서 확인한 주소다. chat.js의 목록과 따로 적어 서로 견준다.
// 카드에는 아이콘과 이름만 적는다. 이름 아래의 설명 글은 뺐다(저장소 소유자 요청 2026-12-21).
// 순서는 제 로고가 있는 사이트 넷이 앞이다(같은 요청: 로고가 위주가 되어 한눈에 들어오게). 그 뒤는 예전 순서 그대로다.
// 「식당 메뉴」 한 장은 2026-12-28에 학생식당과 기숙사 두 장으로 나눴다. 두 곳의 식단이 다르다는 저장소 소유자의 지적(2026-12-27)이다.
const campusQuickLinks = [
  ["학교 홈페이지", "https://www.kumoh.ac.kr/ko/index.do"],
  ["포털(Onekit)", "https://onekit.kumoh.ac.kr/"],
  ["BISKIT", "https://biskit.kumoh.ac.kr/"],
  ["도서관", "https://library.kumoh.ac.kr/"],
  ["학습관리시스템(LMS)", "https://lms.kumoh.ac.kr/"],
  ["생활관(기숙사)", "https://dorm.kumoh.ac.kr/"],
  ["학사일정", "https://www.kumoh.ac.kr/ko/schedule.do"],
  ["학생식당 식단", "https://www.kumoh.ac.kr/ko/restaurant02.do"],
  ["기숙사 식단", "https://dorm.kumoh.ac.kr/dorm/restaurant_menu01.do"],
  ["웹메일", "https://mail.kumoh.ac.kr/"],
  ["학생상담센터", "https://consult.kumoh.ac.kr/"],
  ["국제교류·어학교육", "https://iplec.kumoh.ac.kr/"],
  ["교내 전화번호", "https://www.kumoh.ac.kr/ko/campusTel.do"],
  ["에브리타임", "https://everytime.kr/"],
];
// 예전에 카드마다 적던 설명 글. 카드에도, 목록에도, 사전에도 남아 있지 않은지 본다.
const removedQuickLinkDescriptions = ["공지와 학교 소식", "수강신청·성적·학적", "비교과·마일리지", "강의 자료와 과제", "자료 검색·열람실", "입사 신청과 생활 안내",
  "학기 주요 날짜", "오늘의 학식", "학교 메일", "심리·진로 상담", "교환학생·한국어 과정", "부서 연락처", "학생 커뮤니티·시간표"];

class CarouselNode {
  constructor(tag) {
    Object.assign(this, { tag, children: [], attributes: new Map(), listeners: new Map(), className: "", textContent: "", hidden: false });
  }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
  addEventListener(type, listener) { this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]); }
  fire(type) { for (const listener of this.listeners.get(type) ?? []) listener({}); }
  classes() { return (this.getAttribute("class") ?? this.className).split(/\s+/); }
  all(name) { return this.children.filter(child => child instanceof CarouselNode).flatMap(child => [...(child.classes().includes(name) ? [child] : []), ...child.all(name)]); }
  querySelector(selector) { return this.all(selector.slice(1))[0] ?? null; }
  get text() { return this.children.length ? this.children.map(child => child.text).join("") : this.textContent; }
}
function carouselPage({ clientWidth = 600, scrollWidth = 2800, reduced = false, observer = true,
  legacyMotion = false, scrollEnd = true } = {}) {
  const observers = [], resizes = [];
  const motionListeners = [];
  const registerMotion = listener => motionListeners.push(listener);
  const motionPreference = {
    matches: reduced,
    addListener: registerMotion,
    ...(legacyMotion ? {} : {
      addEventListener(type, listener) {
        assert.equal(type, "change");
        registerMotion(listener);
      },
      addListener() { assert.fail("addEventListener가 있으면 addListener를 쓰지 않는다"); },
    }),
  };
  const timers = new Map();
  let now = 0, timerId = 0;
  function setTimeout(callback, delay) {
    timers.set(++timerId, { callback, due: now + delay });
    return timerId;
  }
  function clearTimeout(id) { timers.delete(id); }
  const roots = ["login", "main"].map(() => {
    const root = new CarouselNode("nav");
    const button = name => Object.assign(new CarouselNode("button"), { className: `quicklink-nav ${name}`, hidden: true });
    const prev = button("quicklink-prev"), next = button("quicklink-next");
    prev.setAttribute("aria-disabled", "true");
    next.setAttribute("aria-disabled", "true");
    const track = Object.assign(new CarouselNode("ul"), { className: "quicklink-track", clientWidth, scrollWidth, scrollLeft: 0, moves: [] });
    if (scrollEnd) track.onscrollend = null;
    function scrollTo(left, behavior) {
      const target = Math.min(Math.max(0, left), track.scrollWidth - track.clientWidth);
      if (behavior === "smooth") track.destination = target;
      else {
        track.destination = undefined;
        track.scrollLeft = target;
      }
    }
    track.scrollBy = function (options) {
      // vm 안에서 만든 객체는 프로토타입이 달라 deepEqual이 어긋난다. 이 테스트 쪽 객체로 옮겨 적는다.
      this.moves.push({ left: options.left, behavior: options.behavior });
      scrollTo(this.scrollLeft + options.left, options.behavior);
    };
    track.scrollTo = function ({ left, behavior }) {
      this.moves.push({ left, behavior, absolute: true });
      scrollTo(left, behavior);
    };
    track.advance = function (left) {
      this.scrollLeft = left;
      this.fire("scroll");
    };
    track.finish = function (left = this.destination) {
      this.destination = undefined;
      this.advance(left);
      if (scrollEnd) this.fire("scrollend");
    };
    const viewport = Object.assign(new CarouselNode("div"), { className: "quicklink-viewport" });
    viewport.append(track);
    root.append(prev, viewport, next);
    return { root, prev, next, track };
  });
  const context = {
    document: {
      querySelectorAll: selector => selector === "[data-quicklink-carousel]" ? roots.map(({ root }) => root) : [],
      createElement: tag => new CarouselNode(tag),
      createElementNS: (namespace, tag) => Object.assign(new CarouselNode(tag), { namespace }),
    },
    window: { addEventListener: (type, listener) => { if (type === "resize") resizes.push(listener); }, setTimeout, clearTimeout },
    motionPreference: () => motionPreference, setTimeout, clearTimeout,
    reducedMotion: () => motionPreference.matches,
    element(tag, className, text) {
      const node = new CarouselNode(tag);
      if (className) node.className = className;
      if (text !== undefined) node.textContent = text;
      // 그림은 주소(src)를 처음 적는 순간 받기 시작한다. 그때 이미 듣고 있던 신호를 적어 둔다.
      if (tag === "img") {
        const set = node.setAttribute.bind(node);
        node.setAttribute = (name, value) => {
          if (name === "src") node.listenersAtSrc ??= [...node.listeners.keys()].sort();
          set(name, value);
        };
      }
      return node;
    },
    ResizeObserver: observer ? class { constructor(callback) { this.callback = callback; observers.push(this); } observe(node) { this.node = node; } } : undefined,
  };
  runInNewContext(langCode + scriptBetween("const svgNamespace =", "setupQuickLinks();") + "\nsetupQuickLinks();", context);
  return {
    roots, observers, resizes,
    motionListeners,
    changeMotion(matches) {
      motionPreference.matches = matches;
      for (const listener of motionListeners) listener({ matches });
    },
    tick(milliseconds) {
      now += milliseconds;
      for (const [id, { callback, due }] of timers) {
        if (due > now) continue;
        timers.delete(id);
        callback();
      }
    },
    switchTo(lang) { runInNewContext(`uiLang = ${JSON.stringify(lang)}; for (const listener of langListeners) listener();`, context); },
    measure() { runInNewContext("measureQuickLinks();", context); },
  };
}
const cardsOf = ({ track }) => track.children.map(item => item.children[0]);
const cardPart = (card, name) => card.all(name)[0]?.text;

function assertCarouselEdges({ root, prev, next }, start, end) {
  assert.deepEqual([prev.getAttribute("aria-disabled"), next.getAttribute("aria-disabled")], [start, end]);
  assert.deepEqual([root.getAttribute("data-at-start"), root.getAttribute("data-at-end")], [start, end]);
}

for (const legacyMotion of [false, true]) {
  const registration = legacyMotion ? "addListener" : "addEventListener";
  for (const [index, screen] of ["로그인", "메인"].entries()) {
    for (const backward of [false, true]) {
      test(`퀵링크 캐러셀: ${registration}에서 ${screen} ${backward ? "이전" : "다음"} 이동을 즉시 한 번 끝낸다`, () => {
        const page = carouselPage({ legacyMotion });
        const carousel = page.roots[index];
        const { prev, next, track } = carousel;
        const other = page.roots[1 - index];
        const initial = backward ? 300 : 1900;
        const target = backward ? 0 : 2200;

        assert.equal(page.motionListeners.length, 1);
        track.advance(initial);
        (backward ? prev : next).fire("click");
        assert.equal(track.scrollLeft, initial);
        assert.deepEqual(track.moves, [{ left: backward ? -600 : 600, behavior: "smooth" }]);
        track.advance(backward ? 120 : 2070);
        assertCarouselEdges(carousel, "false", "false");

        page.changeMotion(true);
        assert.equal(track.scrollLeft, target);
        assert.equal(track.moves.length, 2);
        assert.deepEqual(track.moves[1], { left: target, behavior: "instant", absolute: true });
        assertCarouselEdges(carousel, String(backward), String(!backward));
        assert.deepEqual(other.track.moves, []);
        assertCarouselEdges(other, "true", "false");

        track.fire("scroll");
        page.changeMotion(false);
        page.changeMotion(true);
        assert.equal(track.moves.length, 2);
        track.fire("scrollend");
        assertCarouselEdges(carousel, String(backward), String(!backward));
      });
    }
  }
}

test("퀵링크 캐러셀: 처음부터 동작 줄이기가 켜져 있으면 한 번만 즉시 옮긴다", () => {
  const page = carouselPage({ reduced: true });
  const carousel = page.roots[1];
  carousel.track.advance(1900);
  carousel.next.fire("click");
  assert.equal(carousel.track.scrollLeft, 2200);
  assertCarouselEdges(carousel, "false", "true");
  page.changeMotion(false);
  page.changeMotion(true);
  assert.deepEqual(carousel.track.moves, [{ left: 600, behavior: "auto" }]);
});

test("퀵링크 캐러셀: 연속 클릭은 두 번째 클릭 위치에서 계산한 목적지를 쓴다", () => {
  const page = carouselPage({ scrollEnd: false });
  const { next, track } = page.roots[0];
  next.fire("click");
  track.advance(250);
  page.tick(100);
  next.fire("click");
  track.advance(400);
  page.tick(100);
  track.advance(500);
  page.tick(100);
  page.changeMotion(true);
  assert.equal(track.scrollLeft, 850);
  assert.deepEqual(track.moves, [
    { left: 600, behavior: "smooth" }, { left: 600, behavior: "smooth" },
    { left: 850, behavior: "instant", absolute: true },
  ]);
});

for (const scrollEnd of [true, false]) {
  test(`퀵링크 캐러셀: ${scrollEnd ? "scrollend" : "스크롤 신호 중단"} 뒤 보정된 위치를 유지한다`, () => {
    const page = carouselPage({ scrollEnd });
    const carousel = page.roots[0];
    const { next, track } = carousel;
    next.fire("click");
    track.advance(300);
    track.finish(560);
    if (!scrollEnd) page.tick(1000);
    page.changeMotion(true);
    assert.equal(track.moves.length, 1);
    assert.equal(track.scrollLeft, 560);
    track.advance(2200);
    assertCarouselEdges(carousel, "false", "true");
  });
}

for (const gesture of ["pointerdown", "touchstart", "wheel"]) {
  test(`퀵링크 캐러셀: ${gesture} 뒤 수동 스크롤 위치를 유지한다`, () => {
    const page = carouselPage();
    const carousel = page.roots[1];
    const { next, track } = carousel;
    next.fire("click");
    track.advance(300);
    track.fire(gesture);
    track.advance(2200);
    page.changeMotion(true);
    assert.equal(track.moves.length, 1);
    assert.equal(track.scrollLeft, 2200);
    assertCarouselEdges(carousel, "false", "true");
    track.advance(0);
    assertCarouselEdges(carousel, "true", "false");
  });
}

test("퀵링크 캐러셀: 두 바닥이 같은 목록으로 카드 14장을 순서대로 그리고 새 창·외부 서비스 표시를 붙인다", () => {
  const page = carouselPage();
  for (const carousel of page.roots) {
    const cards = cardsOf(carousel);
    assert.equal(carousel.track.children.length, 14);
    assert.ok(carousel.track.children.every(item => item.tag === "li" && item.className === "quicklink-item"));
    assert.deepEqual(cards.map(card => [cardPart(card, "quicklink-name"), card.getAttribute("href")]), campusQuickLinks);
    // 글 묶음에는 이름만 있다(에브리타임만 외부 서비스 표시가 더 붙는다). 설명 글(.quicklink-desc)은 만들지 않는다.
    assert.deepEqual(cards.map(card => card.all("quicklink-text")[0].children.map(child => child.className)),
      [...Array(13).fill(["quicklink-name"]), ["quicklink-name", "quicklink-badge"]]);
    assert.equal(carousel.root.all("quicklink-desc").length, 0);
    for (const gone of removedQuickLinkDescriptions) assert.equal(carousel.root.text.includes(gone), false, gone);
    for (const card of cards) {
      assert.equal(card.tag, "a");
      assert.equal(card.className, "quicklink-card");
      assert.equal(card.getAttribute("target"), "_blank");
      assert.equal(card.getAttribute("rel"), "noopener noreferrer");
      assert.ok(card.getAttribute("href").startsWith("https://"));
      assert.equal(cardPart(card, "sr-only"), " (새 창)");
      // 선 아이콘 두 개(사이트 아이콘·새 창 표시)는 읽지 않고, 채운 도형 없이 선으로만 그린다.
      const icons = card.children.filter(child => child.tag === "svg");
      assert.deepEqual(icons.map(icon => icon.getAttribute("class")), ["quicklink-icon", "external-link-icon"]);
      for (const icon of icons) {
        assert.equal(icon.namespace, "http://www.w3.org/2000/svg");
        assert.deepEqual([icon.getAttribute("aria-hidden"), icon.getAttribute("focusable"), icon.getAttribute("fill"), icon.getAttribute("stroke")],
          ["true", "false", "none", "currentColor"]);
        assert.ok(icon.children.length > 0 && icon.children.every(path => path.tag === "path" && path.getAttribute("d")));
      }
    }
    // 학교 공식 사이트가 아닌 에브리타임에만 외부 서비스 표시가 붙는다.
    assert.deepEqual(cards.map(card => cardPart(card, "quicklink-badge") ?? null),
      [...Array(13).fill(null), "외부 서비스"]);
  }
  // 두 바닥은 같은 카드를 그리지만 요소는 따로다.
  assert.notEqual(page.roots[0].track.children[0], page.roots[1].track.children[0]);
});

test("퀵링크 캐러셀: 언어를 바꾸면 이름·표시·(새 창)을 사전으로 다시 그리고, 한국어로 돌아온다", () => {
  const page = carouselPage();
  page.switchTo("en");
  let cards = cardsOf(page.roots[1]);
  assert.deepEqual([cardPart(cards[0], "quicklink-name"), cardPart(cards[0], "sr-only")], ["University website", " (new window)"]);
  assert.equal(cards[0].text, "University website (new window)");
  assert.equal(cardPart(cards[2], "quicklink-name"), "BISKIT");
  assert.equal(cardPart(cards[13], "quicklink-badge"), "External service");
  page.switchTo("zh");
  cards = cardsOf(page.roots[0]);
  assert.equal(cardPart(cards[3], "quicklink-name"), "图书馆");
  assert.equal(cards[3].text, "图书馆 （新窗口）");
  assert.equal(cardPart(cards[13], "quicklink-badge"), "外部服务");
  assert.equal(cardPart(cards[13], "sr-only"), " （新窗口）");
  page.switchTo("ko");
  assert.deepEqual(cardsOf(page.roots[0]).map(card => cardPart(card, "quicklink-name")), campusQuickLinks.map(([name]) => name));
  // 모든 이름·버튼 이름·표시는 영어·중국어 사전에 있다. BISKIT은 고유 이름이라 그대로 쓴다.
  const { en, zh } = runInNewContext(langCode + "\nuiText", {});
  for (const key of [...campusQuickLinks.map(([name]) => name), "외부 서비스", "이전 사이트 보기", "다음 사이트 보기"]) {
    if (key === "BISKIT") continue;
    assert.ok(Object.hasOwn(en, key) && Object.hasOwn(zh, key), key);
  }
  // 뺀 설명 글은 목록(quickLinks)에도 두 사전에도 남기지 않는다.
  const list = scriptBetween("const quickLinks = [", "];");
  assert.equal(list.split("{ name:").length - 1, campusQuickLinks.length);
  assert.doesNotMatch(list, /description/);
  assert.doesNotMatch(scriptBetween("function quickLinkCard(", "function setupQuickLinks("), /quicklink-desc|description/);
  for (const gone of removedQuickLinkDescriptions) {
    assert.equal(Object.hasOwn(en, gone) || Object.hasOwn(zh, gone), false, gone);
    assert.equal(script.includes(`"${gone}"`), false, gone);
  }
});

// ── 로고 카드(저장소 소유자 요청 2026-12-21: 로고가 위주가 되어 한눈에 들어오게) ───────────────
// 제 로고가 있는 네 사이트. (이름, 원래 로고 주소, 밝은 판 주소, 원본 폭, 원본 높이) 순서이고 카드 순서와 같다.
// chat.js의 목록과 따로 적어 서로 견준다. 그림 파일은 읽지 않고, 받았다·받지 못했다는 가짜 신호로만 흉내 낸다.
const logoSites = [
  ["학교 홈페이지", "/chat-assets/kumoh-signature.png", "/chat-assets/kumoh-signature-light.png", 782, 113],
  ["포털(Onekit)", "/chat-assets/site-onekit.png", "/chat-assets/site-onekit-light.png", 160, 40],
  ["BISKIT", "/chat-assets/site-biskit.png", "/chat-assets/site-biskit-light.png", 268, 60],
  ["도서관", "/chat-assets/site-library.svg", "/chat-assets/site-library-light.svg", 298, 40],
];
// 다른 로고보다 크게 그리는 사이트(2026-12-22, 브라우저에서 본 뒤 정함). BISKIT 그림에는 표어와 시스템 이름이 함께 들어 있어
// 같은 높이로 그리면 이름 글자가 작다. 목록에는 logo.tall로, 그림 자리에는 data-size="tall"로 적는다.
const tallLogoSites = ["BISKIT"];
const tallMarks = logoSites.map(([name]) => tallLogoSites.includes(name) ? "tall" : null);
const logoSlot = card => card.children.find(child => child.className === "quicklink-logo") ?? null;
const logoImages = carousel => cardsOf(carousel).flatMap(card => logoSlot(card)?.children ?? []);
const cardParts = card => card.children.map(child => child.tag === "svg" ? child.getAttribute("class") : child.className);
// 카드가 지금 보이는 모양. 로고 카드면 "logo", 아이콘과 이름 카드면 "name"이다. 두 모양이 섞인 카드는 실패다.
function cardLook(card) {
  const slot = logoSlot(card);
  const text = card.children.find(child => child.classes().includes("quicklink-text"));
  if (card.getAttribute("data-logo") === null) {
    assert.equal(text.className, "quicklink-text");
    if (slot) assert.equal(slot.hidden, true);
    return "name";
  }
  assert.equal(card.getAttribute("data-logo"), "shown");
  assert.equal(slot.hidden, false);
  assert.equal(text.className, "quicklink-text sr-only");
  return "logo";
}
const looksOf = carousel => cardsOf(carousel).map(cardLook);
const allNameCards = Array(14).fill("name");
const fourLogoCards = [...Array(4).fill("logo"), ...Array(10).fill("name")];

test("퀵링크 로고 카드: 제 로고가 있는 네 사이트가 맨 앞에 순서대로 오고, 나머지는 LMS부터 예전 순서 그대로다", () => {
  const links = JSON.parse(runInNewContext(langCode + "\nJSON.stringify(quickLinks)", {}));
  assert.deepEqual(links.map(link => [link.name, link.href]), campusQuickLinks);
  assert.deepEqual(links.slice(0, 4).map(({ name, logo }) => [name, logo.original, logo.reversed, logo.width, logo.height]), logoSites);
  // 로고 항목에는 그림 두 장과 원본 크기를 적는다. 크게 그리라는 표시(tall: true)는 BISKIT 한 곳에만 있고, 다른 항목에는 그 열쇠가 없다.
  assert.deepEqual(tallMarks, [null, null, "tall", null]);
  assert.deepEqual(links.slice(0, 4).map(link => Object.keys(link.logo)),
    tallMarks.map(mark => ["original", "reversed", "width", "height", ...(mark ? ["tall"] : [])]));
  assert.deepEqual(links.filter(link => link.logo && "tall" in link.logo).map(link => [link.name, link.logo.tall]), [["BISKIT", true]]);
  // 나머지 열 장에는 로고가 없다. 학습관리시스템(LMS)은 제 로고가 없어 그 가운데 맨 앞이다.
  assert.deepEqual(links.slice(4).map(link => "logo" in link), Array(10).fill(false));
  assert.equal(links[4].name, "학습관리시스템(LMS)");
  // 로고 카드를 앞으로 옮기기 전의 순서(2026-11-17). 옮긴 것은 도서관 한 장이고, 로고가 없는 카드끼리의 앞뒤는 그대로다.
  const before = ["학교 홈페이지", "포털(Onekit)", "BISKIT", "학습관리시스템(LMS)", "도서관", "생활관(기숙사)", "학사일정", "학생식당 식단", "기숙사 식단", "웹메일",
    "학생상담센터", "국제교류·어학교육", "교내 전화번호", "에브리타임"];
  const withLogo = logoSites.map(([name]) => name);
  const names = links.map(link => link.name);
  assert.deepEqual(names.filter(name => !withLogo.includes(name)), before.filter(name => !withLogo.includes(name)));
  assert.deepEqual([...names].sort(), [...before].sort());
  // 화면이 요청하는 사이트 로고 주소는 목록의 여섯 개뿐이고 스크립트에 한 번씩만 적혀 있다. 학교 로고 두 장은 로그인 카드와 같은 파일이다.
  assert.deepEqual((script.match(/\/chat-assets\/site-[\w.-]*\w/g) ?? []).sort(),
    logoSites.slice(1).flatMap(([, original, reversed]) => [original, reversed]).sort());
  assert.deepEqual(logoSites[0].slice(1, 3), ["/chat-assets/kumoh-signature.png", "/chat-assets/kumoh-signature-light.png"]);
});

test("퀵링크 로고 카드: 그림을 받기 전에는 열네 장 모두 아이콘과 이름 카드이고, 로고 자리는 숨긴 그림 두 장을 담는다", () => {
  const page = carouselPage();
  for (const carousel of page.roots) {
    assert.deepEqual(looksOf(carousel), allNameCards);
    for (const [index, card] of cardsOf(carousel).entries()) {
      assert.equal(card.className, "quicklink-card");
      if (index >= 4) {
        // 로고가 없는 카드는 예전 구조 그대로다. 그림 자리도 그림도 없다.
        assert.deepEqual(cardParts(card), ["quicklink-icon", "quicklink-text", "sr-only", "external-link-icon"]);
        assert.equal(card.all("quicklink-logo").length, 0);
        continue;
      }
      // 그림 자리는 이름 글자와 「(새 창)」 사이에 숨긴 채 놓인다. 읽는 순서는 「이름 (새 창)」 그대로다.
      assert.deepEqual(cardParts(card), ["quicklink-icon", "quicklink-text", "quicklink-logo", "sr-only", "external-link-icon"]);
      const slot = logoSlot(card);
      const [name, original, reversed, width, height] = logoSites[index];
      assert.equal(slot.tag, "span");
      assert.equal(slot.hidden, true);
      assert.equal(cardPart(card, "quicklink-name"), name);
      // 크게 그리라는 표시(data-size="tall")는 BISKIT의 그림 자리에만 있다. 그림 자리에 다른 속성은 없다.
      assert.deepEqual([...slot.attributes], tallLogoSites.includes(name) ? [["data-size", "tall"]] : [], name);
      assert.equal(card.getAttribute("data-size"), null);
      // 테마별 두 장이다. 그림은 이름을 대신하지 않아 대체 글이 비어 있고, 원본 크기 말고 다른 속성은 없다.
      assert.deepEqual(slot.children.map(image => [image.tag, image.className, image.getAttribute("src"), image.getAttribute("alt"),
        image.getAttribute("width"), image.getAttribute("height")]),
      [["img", "logo-original", original, "", String(width), String(height)], ["img", "logo-reversed", reversed, "", String(width), String(height)]]);
      for (const image of slot.children) {
        assert.deepEqual([...image.attributes.keys()].sort(), ["alt", "height", "src", "width"]);
        // 신호를 놓치지 않게 load·error를 듣기 시작한 뒤에 주소를 적는다.
        assert.deepEqual(image.listenersAtSrc, ["error", "load"]);
      }
    }
  }
  // 두 바닥은 그림 요소도 따로다(줄마다 여덟 장).
  const [login, main] = page.roots.map(logoImages);
  assert.deepEqual([login.length, main.length], [8, 8]);
  assert.ok(login.every(image => !main.includes(image)));
  // 표시는 그림 자리를 만들 때 한 번 적는다. 스크립트에서 data-size를 적는 곳은 그 한 줄뿐이다.
  assert.match(scriptBetween("function quickLinkLogo(", "function showQuickLinkLogo("), /\n  if \(link\.logo\.tall\) slot\.setAttribute\("data-size", "tall"\);\n/);
  assert.equal(script.split('setAttribute("data-size"').length - 1, 1);
});

test("퀵링크 로고 카드: 한 줄의 그림 여덟 장이 모두 끝난 뒤에 네 카드를 한 번에 로고 카드로 바꾸고 버튼 상태를 다시 잰다", () => {
  const page = carouselPage();
  const [login, main] = page.roots;
  const images = logoImages(login);
  const names = cardsOf(login).map(card => card.text);
  assert.deepEqual(names.slice(0, 5), ["학교 홈페이지 (새 창)", "포털(Onekit) (새 창)", "BISKIT (새 창)", "도서관 (새 창)", "학습관리시스템(LMS) (새 창)"]);
  assert.deepEqual([login.prev.hidden, login.next.hidden], [false, false]);
  // 카드 폭이 바뀌면 넘치는 폭도 바뀐다. 바꾸는 그때에만 다시 재는지 보려고, 넘침이 없는 값으로 미리 바꿔 둔다.
  login.track.scrollWidth = 600;
  for (const image of images.slice(0, 7)) {
    image.fire("load");
    // 일곱 장을 받아도 아무 카드도 바뀌지 않는다. 카드마다 따로 바꾸면 옆 카드가 그때마다 밀린다.
    assert.deepEqual(looksOf(login), allNameCards);
    assert.deepEqual([login.prev.hidden, login.next.hidden], [false, false]);
  }
  images[7].fire("load");
  assert.deepEqual(looksOf(login), fourLogoCards);
  assert.deepEqual([login.prev.hidden, login.next.hidden], [true, true]);
  // 읽기 이름은 바뀌지 않는다. 이름 글자는 화면에서만 감춘 채(.sr-only) 남고, 그림의 대체 글은 비어 있다.
  assert.deepEqual(cardsOf(login).map(card => card.text), names);
  for (const card of cardsOf(login).slice(0, 4)) {
    // 카드의 클래스와 링크 속성은 그대로다. 아이콘 요소도 남아 있고, 감추는 일은 CSS가 data-logo를 보고 한다.
    assert.equal(card.className, "quicklink-card");
    assert.deepEqual([card.getAttribute("target"), card.getAttribute("rel")], ["_blank", "noopener noreferrer"]);
    assert.deepEqual(cardParts(card), ["quicklink-icon", "quicklink-text sr-only", "quicklink-logo", "sr-only", "external-link-icon"]);
    assert.deepEqual(logoSlot(card).children.map(image => image.getAttribute("alt")), ["", ""]);
  }
  // 다른 바닥의 줄은 제 그림이 끝날 때까지 그대로다.
  assert.deepEqual(looksOf(main), allNameCards);
  // 이미 끝난 그림에서 신호가 또 와도 다시 바꾸거나 다시 재지 않는다.
  login.track.scrollWidth = 2800;
  images[0].fire("load");
  images[3].fire("error");
  assert.deepEqual(looksOf(login), fourLogoCards);
  assert.deepEqual([login.prev.hidden, login.next.hidden], [true, true]);
});

test("퀵링크 로고 카드: 두 장 가운데 한 장이라도 받지 못한 사이트는 아이콘과 이름 카드로 남고, 그림이 모두 없으면 예전 화면 그대로다", () => {
  // BISKIT의 원래 로고(4)나 밝은 판(5) 한 장만 받지 못한 경우. 한 장만 받은 채 로고 카드가 되면 다른 테마에서 카드가 빈다.
  for (const failedAt of [4, 5]) {
    const page = carouselPage();
    const [login] = page.roots;
    const images = logoImages(login);
    images[failedAt].fire("error");
    for (const [index, image] of images.entries()) if (index !== failedAt && index !== 7) image.fire("load");
    // 실패가 먼저 와도 마지막 그림이 끝나기 전에는 아무 카드도 바꾸지 않는다.
    assert.deepEqual(looksOf(login), allNameCards);
    images[7].fire("load");
    assert.deepEqual(looksOf(login), ["logo", "logo", "name", "logo", ...Array(10).fill("name")]);
    // 남은 카드는 그림을 받기 전과 같다: 숨긴 그림 자리, 아이콘, 보이는 이름.
    const biskit = cardsOf(login)[2];
    assert.deepEqual(cardParts(biskit), ["quicklink-icon", "quicklink-text", "quicklink-logo", "sr-only", "external-link-icon"]);
    assert.equal(biskit.text, "BISKIT (새 창)");
    // 받지 못한 그림에 늦게 load가 와도 결과를 뒤집지 않는다.
    images[failedAt].fire("load");
    assert.deepEqual(looksOf(login), ["logo", "logo", "name", "logo", ...Array(10).fill("name")]);
  }
  // 그림을 준비하지 않은 체크아웃처럼 모두 없으면(404) 두 바닥의 열네 장이 모두 아이콘과 이름 카드다.
  const none = carouselPage();
  const untouched = carouselPage();
  for (const [index, carousel] of none.roots.entries()) {
    for (const image of logoImages(carousel)) image.fire("error");
    assert.deepEqual(looksOf(carousel), allNameCards);
    // 그림을 받기 전의 카드와 구조·글자·속성이 같다.
    const before = cardsOf(untouched.roots[index]);
    for (const [at, card] of cardsOf(carousel).entries()) {
      assert.deepEqual(cardParts(card), cardParts(before[at]));
      assert.equal(card.text, before[at].text);
      assert.deepEqual([...card.attributes], [...before[at].attributes]);
    }
  }
  // 응답이 멈춰 끝나지 않는 그림이 한 장이라도 있으면, 기다리는 동안 모두 아이콘과 이름 카드다.
  const stalled = carouselPage();
  for (const image of logoImages(stalled.roots[1]).slice(1)) image.fire("load");
  assert.deepEqual(looksOf(stalled.roots[1]), allNameCards);
});

test("퀵링크 로고 카드: 언어를 바꿔 다시 그려도 같은 그림을 옮겨 달아 곧바로 로고 카드이고, 읽기 이름은 그 언어의 이름과 (새 창)이다", () => {
  const page = carouselPage();
  const [login, main] = page.roots;
  const images = logoImages(main);
  for (const image of images) image.fire("load");
  assert.deepEqual(looksOf(main), fourLogoCards);
  const spoken = carousel => cardsOf(carousel).slice(0, 5).map(card => card.text);
  assert.deepEqual(spoken(main), ["학교 홈페이지 (새 창)", "포털(Onekit) (새 창)", "BISKIT (새 창)", "도서관 (새 창)", "학습관리시스템(LMS) (새 창)"]);
  for (const [lang, expected] of [
    ["en", ["University website (new window)", "Portal (Onekit) (new window)", "BISKIT (new window)", "Library (new window)", "LMS (new window)"]],
    ["zh", ["学校主页 （新窗口）", "门户（Onekit） （新窗口）", "BISKIT （新窗口）", "图书馆 （新窗口）", "学习管理系统（LMS） （新窗口）"]],
    ["ko", ["학교 홈페이지 (새 창)", "포털(Onekit) (새 창)", "BISKIT (새 창)", "도서관 (새 창)", "학습관리시스템(LMS) (새 창)"]],
  ]) {
    const previous = cardsOf(main);
    page.switchTo(lang);
    // 카드는 새로 만들지만, 다시 그린 그 자리에서 이미 로고 카드다. 아이콘과 이름 카드를 거치지 않는다.
    assert.ok(cardsOf(main).every((card, index) => card !== previous[index]), lang);
    assert.deepEqual(looksOf(main), fourLogoCards, lang);
    assert.deepEqual(spoken(main), expected, lang);
    // 이름 글자는 그 언어로 바뀌어 화면에서만 감춘 글로 남는다.
    assert.deepEqual(cardsOf(main).slice(0, 4).map(card => `${cardPart(card, "quicklink-name")}${card.all("sr-only").at(-1).text}`), expected.slice(0, 4), lang);
    // 그림 요소는 처음 만든 것 그대로라 다시 받지 않는다.
    const now = logoImages(main);
    assert.equal(now.length, 8);
    assert.ok(now.every((image, index) => image === images[index]), lang);
    // 크게 그리라는 표시도 그림 자리와 함께 옮겨 와 BISKIT 카드에만 남는다.
    assert.deepEqual(cardsOf(main).slice(0, 4).map(card => logoSlot(card).getAttribute("data-size")), tallMarks, lang);
    // 아직 그림이 끝나지 않은 로그인 바닥은 어느 언어에서도 아이콘과 이름 카드다.
    assert.deepEqual(looksOf(login), allNameCards, lang);
  }
  // 그림을 받는 도중에 언어를 바꿨으면, 다 받았을 때 지금 화면에 있는 카드가 로고 카드가 된다.
  const waiting = logoImages(login);
  for (const image of waiting.slice(0, 5)) image.fire("load");
  page.switchTo("en");
  assert.deepEqual(looksOf(login), allNameCards);
  for (const image of waiting.slice(5)) image.fire("load");
  assert.deepEqual(looksOf(login), fourLogoCards);
  assert.deepEqual(spoken(login).slice(0, 2), ["University website (new window)", "Portal (Onekit) (new window)"]);
});

test("퀵링크 로고 카드의 CSS: 로고는 높이 26px(BISKIT 36px)에 폭은 비율대로, 테마에 맞는 한 장만 보이고, 받침이 없으며 카드 높이는 다른 카드와 같다", () => {
  // 높이만 정하고 폭은 그림 비율을 따른다. 480px 이하에서는 카드가 줄어드는 만큼 22px로 줄인다.
  // 크게 그리는 그림 자리(data-size="tall", BISKIT)는 36px이고 480px 이하에서 30px이다. 이 규칙은 높이만 다시 정한다.
  const usual = ".quicklink-logo > img", tall = '.quicklink-logo[data-size="tall"] > img';
  assert.equal(declared(usual, ["width"]), "auto");
  assert.equal(find(tall, ["width"]), undefined);
  const drawn = [[1440, 26, 36], [961, 26, 36], [481, 26, 36], [480, 22, 30], [320, 22, 30]];
  for (const [width, height, tallHeight] of drawn) {
    assert.equal(declared(usual, ["height"], undefined, { width }), `${height}px`, String(width));
    assert.equal(declared(tall, ["height"], undefined, { width }), `${tallHeight}px`, String(width));
  }
  assert.deepEqual(rules.filter(rule => rule.selectors.includes(tall)).map(rule => [rule.context.join(" "), ...rule.declarations.flat()]),
    [["", "height", "36px"], ["@media (max-width: 480px)", "height", "30px"]]);
  // 늘려 그리지 않는다. 로고마다 화면에 그리는 높이가 PNG 원본의 높이를 넘지 않는다(SVG는 크기와 상관없이 또렷하다).
  // 큰 높이를 쓰는 것은 원본이 60px인 BISKIT뿐이다. 원본이 40px인 Onekit은 보통 높이를 쓴다.
  const pngSites = logoSites.filter(([, original]) => original.endsWith(".png"));
  assert.deepEqual(pngSites.map(([name, , , , height]) => [name, height, tallLogoSites.includes(name)]),
    [["학교 홈페이지", 113, false], ["포털(Onekit)", 40, false], ["BISKIT", 60, true]]);
  for (const [name, , , , natural] of pngSites) for (const [width, height, tallHeight] of drawn) {
    assert.ok((tallLogoSites.includes(name) ? tallHeight : height) <= natural, `${name} ${width}`);
  }
  // 두 장 가운데 한 장만 보인다. 로그인 카드의 로고와 같은 테마 변수를 쓴다: 라이트는 원래 로고, 다크는 밝은 판.
  assert.equal(declared(".quicklink-logo > .logo-original", ["display"]), "var(--logo-original)");
  assert.equal(declared(".quicklink-logo > .logo-reversed", ["display"]), "var(--logo-reversed)");
  const footParents = { ...parents, ".quicklink-card": ".site-footer", ".quicklink-card:hover": ".site-footer" };
  // 원래 로고의 어두운 글자색: 학교 로고의 검정·회색, Onekit, BISKIT 두 가지, 도서관 두 가지(#231815, #4D4D4D).
  const darkInks = [[0, 0, 0], [89, 86, 86], [17, 17, 17], [35, 24, 22], [34, 34, 34], [35, 24, 21], [77, 77, 77]];
  for (const look of themes) {
    const dark = isDark(look);
    assert.equal(resolve("var(--logo-original)", look), dark ? "none" : "block", themeName(look));
    assert.equal(resolve("var(--logo-reversed)", look), dark ? "block" : "none", themeName(look));
    // 보이는 로고의 글자색이 카드 면(평소와 올렸을 때)과 4.5:1을 넘는다. 밝은 판의 글자는 흰색이고,
    // 학교 로고의 회색 글자만 흰색 75%(밝은 로고 규칙의 알파)다.
    for (const face of [".quicklink-card", ".quicklink-card:hover"]) for (const photo of [[4, 20, 38], [255, 255, 255]]) {
      for (const back of fills(face, photo, footParents, look)) {
        const inks = dark ? [[255, 255, 255], blend([255, 255, 255, .75], back)] : darkInks;
        for (const ink of inks) assert.ok(contrast(ink, back) >= 4.5, `${themeName(look)} ${face} ${ink}`);
      }
    }
  }
  // 로고 카드는 폭만 로고에 맞춘다. 높이·여백·면·테두리는 따로 정하지 않아 다른 카드와 같고, 줄에서 함께 늘어난다.
  assert.deepEqual(rules.filter(rule => rule.selectors.includes(".quicklink-card[data-logo]")).flatMap(rule => rule.declarations),
    [["grid-template-columns", "minmax(0, 1fr) auto"], ["width", "auto"], ["min-width", "120px"]]);
  assert.equal(declared(".quicklink-card", ["height"]), "100%");
  assert.equal(declared(".quicklink-card", ["min-height"]), "56px");
  // 카드 높이를 숫자로 본다. 카드가 내용 때문에 필요한 높이는 내용 높이 + 안쪽 여백 위아래(12px씩) + 테두리 위아래(1px씩)다.
  const px = value => Number(/^([\d.]+)px$/.exec(value)[1]);
  const rem = value => Number(/^([\d.]*\.?\d+)rem$/.exec(value)[1]) * 16;
  const cardPadding = px(declared(".quicklink-card", ["padding"]));
  const cardBorder = px(declared(".quicklink-card", ["border"]).split(" ")[0]);
  const minHeight = px(declared(".quicklink-card", ["min-height"]));
  const needs = content => content + 2 * cardPadding + 2 * cardBorder;
  assert.deepEqual([cardPadding, cardBorder, minHeight], [12, 1, 56]);
  // 26px 로고(52px)와 좁은 화면의 22px 로고(48px)는 최소 높이 안에 들어가 카드가 최소 높이 그대로다. 좁은 화면의 30px 로고는 56px로 꼭 맞는다.
  assert.deepEqual([needs(26), needs(22), needs(30)], [52, 48, 56]);
  assert.ok(needs(26) <= minHeight && needs(22) <= minHeight && needs(30) <= minHeight);
  // 36px 로고의 BISKIT 카드는 혼자서는 62px가 필요해 최소 높이보다 6px 높다.
  assert.equal(needs(36), 62);
  assert.equal(needs(36) - minHeight, 6);
  // 그래도 줄의 카드 높이는 모두 같다. 카드 줄은 줄바꿈 없는 flex 한 줄이고 세로 맞춤을 따로 정하지 않아(기본값 stretch),
  // 칸(li)이 가장 높은 카드에 맞춰 늘어나고 카드는 그 칸을 채운다(height: 100%).
  assert.equal(declared(".quicklink-track", ["display"]), "flex");
  assert.equal(find(".quicklink-track", ["align-items", "flex-wrap", "flex-flow"]), undefined);
  assert.equal(find(".quicklink-item", ["align-self", "height", "max-height"]), undefined);
  for (const selector of [".quicklink-card[data-logo]", ".quicklink-logo", tall]) {
    assert.equal(find(selector, ["align-self", "min-height", "max-height", "padding", "margin"]), undefined, selector);
  }
  // 줄에서 가장 높은 카드는 이름 아래에 「외부 서비스」 표시가 붙는 에브리타임 카드다. 표시의 글자 줄 높이를 가장 작게(글자 크기와 같게) 잡아도
  // 65px를 넘는다(기본 글자 크기 16px 기준): 이름 한 줄 + 글 묶음 간격 + 표시의 위 여백·안쪽 여백·테두리·글자.
  // 그래서 36px 로고는 줄을 더 높이지 않고, BISKIT 카드는 다른 카드와 함께 그 높이로 늘어난다.
  const nameLine = rem(declared(".quicklink-name", ["font-size"])) * Number(declared(".quicklink-name", ["line-height"]));
  const badge = px(declared(".quicklink-badge", ["margin-top"])) + 2 * px(declared(".quicklink-badge", ["padding"]).split(" ")[0])
    + 2 * px(declared(".quicklink-badge", ["border"]).split(" ")[0]) + rem(declared(".quicklink-badge", ["font-size"]));
  const badgeCard = needs(nameLine + px(declared(".quicklink-text", ["gap"])) + badge);
  assert.ok(Math.abs(badgeCard - 65.456) < 1e-6, String(badgeCard));
  assert.ok(badgeCard > needs(36));
  // 보통 카드의 폭은 그대로다(200px, 480px 이하 168px). 로고 카드는 어느 폭에서도 로고에 맞춘다.
  assert.equal(declared(".quicklink-card", ["width"]), "200px");
  assert.equal(declared(".quicklink-card", ["width"], undefined, { width: 480 }), "168px");
  // 로고 카드에서는 아이콘을 감춘다. 이름 글자는 chat.js가 .sr-only로 바꿔 감춘다.
  assert.equal(declared(".quicklink-card[data-logo] > .quicklink-icon", ["display"]), "none");
  assert.match(scriptBetween("function showQuickLinkLogo(", "function quickLinkCard("), /logo\.text\.className = "quicklink-text sr-only";/);
  // 그림 자리와 그림에는 크기와 보임 말고 아무것도 주지 않는다: 받침·여백·둥근 모서리·그림자·필터·움직임이 없다.
  const logoRules = rules.filter(rule => rule.selectors.some(selector => selector.includes("quicklink-logo")));
  assert.deepEqual(logoRules.map(rule => rule.selectors.join(", ")),
    [usual, tall, ".quicklink-logo > .logo-original", ".quicklink-logo > .logo-reversed", usual, tall]);
  for (const rule of logoRules) for (const [name] of rule.declarations) assert.ok(["width", "height", "display"].includes(name), name);
  // data-size를 보는 규칙은 큰 높이 둘뿐이다. 카드가 아니라 그림 자리에 걸려, 그림을 받지 못해 숨은 자리에서는 아무 일도 하지 않는다.
  assert.deepEqual(rules.filter(rule => rule.selectors.some(selector => selector.includes("data-size"))).map(rule => rule.selectors.join(", ")), [tall, tall]);
  // data-logo를 보는 규칙은 위의 둘뿐이다. 숨긴 그림 자리는 [hidden] 규칙이 감춘다.
  assert.deepEqual(rules.filter(rule => rule.selectors.some(selector => selector.includes("[data-logo]"))).map(rule => rule.selectors.join(", ")),
    [".quicklink-card[data-logo]", ".quicklink-card[data-logo] > .quicklink-icon"]);
  assert.equal(declared("[hidden]", ["display"]), "none !important");
});

test("퀵링크 캐러셀: ‹ ›는 보이는 폭만큼 부드럽게 넘기고 끝에서는 그쪽 버튼을 aria-disabled로 둔다", () => {
  const page = carouselPage();
  const { root, prev, next, track } = page.roots[0];
  assert.deepEqual([prev.hidden, next.hidden], [false, false]);
  assert.deepEqual([prev.getAttribute("aria-disabled"), next.getAttribute("aria-disabled")], ["true", "false"]);
  assert.deepEqual([root.getAttribute("data-at-start"), root.getAttribute("data-at-end")], ["true", "false"]);
  // 처음 자리에서 ‹는 움직이지 않는다.
  prev.fire("click");
  assert.deepEqual(track.moves, []);

  next.fire("click");
  assert.deepEqual(track.moves, [{ left: 600, behavior: "smooth" }]);
  track.finish();
  assert.deepEqual([prev.getAttribute("aria-disabled"), next.getAttribute("aria-disabled")], ["false", "false"]);
  prev.fire("click");
  assert.deepEqual(track.moves.at(-1), { left: -600, behavior: "smooth" });

  // 손가락·트랙패드로 끝까지 밀면 scroll 신호로 다시 잰다. 끝 판정에는 1px 오차를 허용한다.
  track.scrollLeft = 2199.5;
  track.fire("scroll");
  assert.deepEqual([prev.getAttribute("aria-disabled"), next.getAttribute("aria-disabled")], ["false", "true"]);
  assert.equal(root.getAttribute("data-at-end"), "true");
  const moves = track.moves.length;
  next.fire("click");
  assert.equal(track.moves.length, moves);

  // 움직임 줄이기 설정이면 즉시 옮긴다.
  const calm = carouselPage({ reduced: true });
  calm.roots[1].next.fire("click");
  assert.deepEqual(calm.roots[1].track.moves, [{ left: 600, behavior: "auto" }]);
});

test("퀵링크 캐러셀: 카드가 다 보이면 버튼을 숨기고, 폭이 0인 숨은 화면은 판정을 미뤘다가 크기 변화에 다시 잰다", () => {
  const fits = carouselPage({ clientWidth: 2800, scrollWidth: 2801 });
  for (const { root, prev, next } of fits.roots) {
    assert.deepEqual([prev.hidden, next.hidden], [true, true]);
    assert.deepEqual([root.getAttribute("data-at-start"), root.getAttribute("data-at-end")], ["true", "true"]);
  }

  const hidden = carouselPage({ clientWidth: 0, scrollWidth: 0 });
  const [login] = hidden.roots;
  assert.deepEqual([login.prev.hidden, login.next.hidden], [true, true]);
  assert.equal(login.root.getAttribute("data-at-start"), null);
  // 화면이 보이면 ResizeObserver가 track을 다시 잰다.
  assert.deepEqual(hidden.observers.map(observer => observer.node), hidden.roots.map(({ track }) => track));
  Object.assign(login.track, { clientWidth: 600, scrollWidth: 2800 });
  hidden.observers[0].callback();
  assert.deepEqual([login.prev.hidden, login.next.hidden], [false, false]);
  assert.equal(login.next.getAttribute("aria-disabled"), "false");

  // ResizeObserver가 없는 브라우저에서도 멈추지 않고, 창 크기 신호로 다시 잰다.
  // 창 크기 신호는 테크모 resize 처리기 하나가 받아 measureQuickLinks를 부른다. 처리기를 따로 늘리지 않는다.
  const old = carouselPage({ clientWidth: 0, scrollWidth: 0, observer: false });
  assert.equal(old.observers.length, 0);
  assert.equal(old.resizes.length, 0);
  Object.assign(old.roots[1].track, { clientWidth: 600, scrollWidth: 2800 });
  old.measure();
  assert.equal(old.roots[1].next.hidden, false);
  const resizeHandler = /window\.addEventListener\?\.\("resize", \(\) => \{[\s\S]*?\n\}\);/.exec(script)?.[0] ?? "";
  assert.match(resizeHandler, /refreshTechmoBubbleVisibility\(\)[\s\S]*measureQuickLinks\(\)/);
});

test("퀵링크 캐러셀의 마크업과 CSS: 빈 카드 줄·숨은 버튼·scroll-snap·클릭을 막지 않는 양 끝 흐림", () => {
  for (const id of ["login-campus-site-links", "main-campus-site-links"]) {
    const nav = new RegExp(`<nav class="quicklink-carousel" id="${id}" aria-label="교내 주요 사이트" data-quicklink-carousel>[\\s\\S]*?</nav>`).exec(html)?.[0] ?? "";
    assert.match(nav, /<button type="button" class="quicklink-nav quicklink-prev" aria-label="이전 사이트 보기" aria-disabled="true" hidden>/, id);
    assert.match(nav, /<div class="quicklink-viewport"><ul class="quicklink-track"><\/ul><\/div>/, id);
    assert.match(nav, /<button type="button" class="quicklink-nav quicklink-next" aria-label="다음 사이트 보기" aria-disabled="true" hidden>/, id);
    assert.doesNotMatch(nav, /<a\b/, id);
  }
  assert.equal(declared(".quicklink-track", ["scroll-snap-type"]), "x mandatory");
  assert.equal(declared(".quicklink-track", ["overflow-x"]), "auto");
  assert.equal(declared(".quicklink-item", ["scroll-snap-align"]), "start");
  assert.equal(declared(".quicklink-nav", ["border-radius"]), "var(--corner)");
  assert.equal(declared(".site-footer", ["background"]), "linear-gradient(90deg, var(--navy), var(--blue))");
  // 양 끝 흐림은 띠 색을 덮지 않고 카드 줄을 양 끝에서 투명하게 가린다(mask). 띠가 기울기라 한 색으로 덮으면 이음매가 보인다.
  // 두 바닥이 같은 띠라 로그인 바닥용 규칙은 따로 없고, 예전의 덮개(::before·::after)도 없다.
  // 가림 그림은 투명도만 쓰므로 색 이름표가 아닌 black을 쓴다(색 이름표 블록 밖에 16진 색을 두지 않는다).
  const fadeMask = "linear-gradient(90deg, transparent, black var(--fade-start), black calc(100% - var(--fade-end)), transparent)";
  assert.equal(declared(".quicklink-viewport", ["mask-image"]), fadeMask);
  assert.equal(declared(".quicklink-viewport", ["-webkit-mask-image"]), fadeMask);
  assert.equal(declared(".quicklink-viewport", ["--fade-start"]), "32px");
  assert.equal(declared(".quicklink-viewport", ["--fade-end"]), "32px");
  for (const edge of ["before", "after"]) {
    assert.equal(find(`.quicklink-viewport::${edge}`, ["background", "content"]), undefined);
    assert.equal(find(`#login-site-footer .quicklink-viewport::${edge}`, ["background"]), undefined);
  }
  // 카드는 띠 위에 선 음양각 판이다(#264). 불투명 면이라 띠 색이 비치지 않고, 3:1 선과 판 그림자를 함께 쓴다.
  assert.equal(declared(".quicklink-card", ["background"]), "var(--relief-surface)");
  assert.equal(declared(".quicklink-card", ["border"]), "1px solid var(--control-line)");
  assert.equal(declared(".quicklink-card", ["box-shadow"]), "var(--plate)");
  // 판 그림자가 잘리지 않게 카드 줄 아래에 여백을 둔다. 그 가운데 12px은 예전 캐러셀 아래 여백을 옮긴 값이고,
  // 양옆 버튼은 같은 12px 아래 여백으로 카드와 가운데를 맞춘다.
  assert.equal(declared(".quicklink-track", ["padding"]), "6px 6px 18px");
  assert.equal(declared(".quicklink-carousel", ["margin"]), "8px auto 0");
  assert.equal(declared(".quicklink-nav", ["margin-bottom"]), "12px");
  // 끝에 닿아 꺼진 버튼은 아이콘과 선만 흐리게 한다. 버튼 전체를 흐리면(opacity) 흰 초점 고리까지 흐려져 3:1에 못 미친다.
  assert.equal(find('.quicklink-nav[aria-disabled="true"]', ["opacity"]), undefined);
  assert.equal(declared('.quicklink-nav[aria-disabled="true"] svg', ["opacity"]), ".4");
  assert.equal(declared('.quicklink-nav[aria-disabled="true"]', ["border-color"]), "var(--glass-edge)");
  assert.equal(declared(".quicklink-card:hover", ["background"]), "var(--tint)");
  // 끝에 닿은 쪽은 흐림 폭이 0이다. 가림은 누름을 막지 않는다(덮개가 없어 pointer-events를 따로 둘 것이 없다).
  assert.equal(declared('.quicklink-carousel[data-at-start="true"] .quicklink-viewport', ["--fade-start"]), "0px");
  assert.equal(declared('.quicklink-carousel[data-at-end="true"] .quicklink-viewport', ["--fade-end"]), "0px");
  // 카드에는 transition을 걸지 않는다. 움직임은 scrollBy 넘김 하나이고 움직임 줄이기 설정은 chat.js가 따른다.
  assert.equal(find(".quicklink-card", ["transition", "transform"]), undefined);
  assert.equal(find(".quicklink-card:hover", ["transition", "transform"]), undefined);
  // 카드에는 아이콘과 이름만 있어 한 줄 높이(56px)로 낮추고, 아이콘·이름·새 창 표시를 세로 가운데에 맞춘다. 설명 글의 규칙은 없다.
  assert.equal(declared(".quicklink-card", ["align-items"]), "center");
  assert.equal(declared(".quicklink-card", ["min-height"]), "56px");
  assert.equal(rules.some(rule => rule.selectors.some(selector => selector.includes("quicklink-desc"))), false);
  // 카드 글자는 두 바닥이 함께 쓰는 띠 위에서 4.5 이상이다.
  checkText([
    [".quicklink-name", ".quicklink-card"], [".quicklink-badge", ".quicklink-card"],
    [".quicklink-name", ".quicklink-card:hover"],
  ], { ...parents, ".quicklink-card": ".site-footer", ".quicklink-card:hover": ".site-footer" });
});
