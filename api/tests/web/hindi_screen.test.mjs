// 힌디어 화면에만 있는 규칙(저장소 소유자 요청, 2026-12-27). 언어를 고르는 메뉴와 기능마다의 힌디어 글은 각 기능의 검사가 함께 본다.
// 여기서는 힌디어 사전 파일(lang-hi.js)의 모양과, 데바나가리 글자가 잘리지 않게 한 CSS를 본다.
// 문장의 뜻이 맞는지는 이 검사로 알 수 없다. AI끼리 되옮겨 견주었을 뿐, 힌디어를 쓰는 사람의 확인은 아직 받지 않았다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const file = read("assets/lang-hi.js"), chat = read("assets/chat.js"), html = read("index.html");
const css = read("assets/chat.css"), mapCss = read("assets/campus-map.css");
const { words, uiText } = runInNewContext(`${file}\n${chat.slice(0, chat.indexOf("function trimConversations("))}\n({ words: globalThis.HindiWords, uiText })`, {});
// 데바나가리 글자가 하나도 없는 글 여덟 줄.
const LATIN = ["아이오", "국립금오공과대학교", "학습관리시스템(LMS)", "에브리타임", "{year}년 {month}", "{month} {day}일", "평점평균", "{count}가지"];
const plain = text => text.replace(/\/\*[\s\S]*?\*\//g, "");
const rule = (sheet, selector) => {
  const found = plain(sheet).split("}").map(part => part.split("{")).find(([head]) => head.trim() === selector);
  assert.ok(found, selector);
  return found[1].trim();
};

test("힌디어 사전은 영어 사전과 열쇠가 같고, 한글이 없으며, 문장은 힌디어 마침표로 끝난다", () => {
  assert.equal(uiText.hi, words);
  assert.deepEqual(Object.keys(words).sort(), Object.keys(uiText.en).sort());
  // 옮길 말이 없는 글(제품 이름, 학교의 공식 영어 이름, 숫자 자리만 있는 글)만 데바나가리 글자가 없다.
  const latin = Object.entries(words).filter(([, text]) => !/[\u0900-\u097f]/.test(text)).map(([source]) => source);
  assert.deepEqual(latin.sort(), LATIN.sort());
  for (const [source, text] of Object.entries(words)) {
    assert.doesNotMatch(text, /[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]/, source);
    assert.doesNotMatch(text, /[०-९]/, `${source}: 숫자는 0~9로 쓴다`);
    // 「उदा.」(예:)는 줄임말의 점이라 문장 끝이 아니다.
    assert.doesNotMatch(text.replace("उदा.", ""), /[\u0900-\u097f]\.(?:\s|$)/, `${source}: 문장 끝은 「।」`);
    assert.doesNotMatch(text, / {2}/, source);
  }
});

test("사전 파일은 말만 담은 표 하나이고, 같은 열쇠를 두 번 적지 않는다", () => {
  const lines = file.split("\n").filter(line => line && !line.startsWith("//"));
  assert.equal(lines[0], "globalThis.HindiWords = {");
  assert.equal(lines.at(-1), "};");
  const keys = lines.slice(1, -1).map(line => /^ {2}("(?:[^"\\]|\\.)*"): "(?:[^"\\]|\\.)*",$/.exec(line)?.[1]);
  assert.ok(keys.every(Boolean), "한 줄에 하나씩");
  assert.equal(new Set(keys).size, keys.length);
  assert.equal(keys.length, Object.keys(words).length);
  // 화면은 이 파일을 chat.js보다 먼저 받는다.
  assert.ok(html.indexOf('<script src="/chat-assets/lang-hi.js" defer></script>') > 0);
  assert.ok(html.indexOf("/chat-assets/lang-hi.js") < html.indexOf("/chat-assets/chat.js"));
});

test("힌디어 글꼴은 기기에 있는 글꼴만 쓰고, 글자가 잘리지 않게 줄 간격을 넓힌다", () => {
  const font = rule(css, "html:lang(hi)");
  assert.match(font, /^font-family: "Kohinoor Devanagari", "Nirmala UI", "Noto Sans Devanagari", /);
  // 글꼴 파일을 새로 받지 않는다.
  assert.doesNotMatch(plain(css), /@font-face[^}]*Devanagari|@font-face[^}]*Nirmala|@font-face[^}]*Kohinoor/);
  // 자간을 좁히거나 넓히면 글자 위의 가로줄(시로레카)이 끊긴다. 자간을 준 제목은 힌디어에서 기본값으로 돌린다.
  assert.equal(rule(css, ":is(.brand, .hero h2, .login-intro h1):lang(hi)"), "letter-spacing: normal;");
  assert.ok(plain(css).indexOf("html:lang(hi)") > plain(css).indexOf("html:lang(zh)"));
  // 지도 말풍선은 두 줄이 되어도 모음 기호가 테두리나 옆 줄에 닿지 않는다.
  assert.match(rule(mapCss, ".campus-map-labels .campus-map-bubble-words:lang(hi)"), /^line-height: 1\.35;$/);
  assert.match(rule(mapCss, ".campus-map-labels .campus-map-bubble:lang(hi)"), /^padding-block: 3px;$/);
});
