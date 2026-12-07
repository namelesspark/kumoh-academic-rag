// 가이드 모드. 질문 입력 폼의 사용 안내문은 평소에 숨기고, 화면 설정 묶음의 가이드 버튼을 켰을 때만 보인다
// (저장소 소유자 결정, 2026-12-07). 처음에는 꺼져 있고 고른 값은 브라우저에 남는다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../../app/chat_web/assets/chat.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");
const key = "kumoh-chat-guide:v1";

function page({ storage = new Map(), readFails = false, writeFails = false, storageMissing = false, getterFails = false, withButton = true } = {}) {
  class Node {
    attrs = new Map(); listeners = new Map(); hidden = true;
    setAttribute(name, value) { this.attrs.set(name, String(value)); }
    getAttribute(name) { return this.attrs.get(name) ?? null; }
    addEventListener(name, callback) { this.listeners.set(name, callback); }
    click() { this.listeners.get("click")?.({ target: this }); }
  }
  const button = new Node(), hints = [new Node(), new Node()];
  const asked = [];
  const document = {
    querySelector: selector => { asked.push(selector); return withButton && selector === "#guide-button" ? button : null; },
    querySelectorAll: selector => selector === "[data-guide]" ? hints : [],
  };
  const window = {};
  const localStorage = { getItem(name) { if (readFails) throw Error("fictional read failure"); return storage.get(name) ?? null; },
    setItem(name, value) { if (writeFails) throw Error("fictional write failure"); storage.set(name, value); } };
  Object.defineProperty(window, "localStorage", { get() { if (getterFails) throw Error("fictional getter failure"); return storageMissing ? null : localStorage; } });
  const language = script.slice(0, script.indexOf("// 교내 주요 사이트 퀵링크"));
  const storageSource = script.slice(script.indexOf("function historyStorage()"), script.indexOf("function persistConversations()"));
  const start = script.indexOf("// 가이드 모드.");
  assert.ok(start >= 0, "가이드 모드 구현 시작 표식");
  const end = script.indexOf("// 가이드 모드 끝.", start);
  assert.ok(end > start, "가이드 모드 구현 끝 표식");
  const context = { document, window };
  runInNewContext(`${language}\n${storageSource}\n${script.slice(start, end)}\nsetupGuide();\nglobalThis.changeLanguage = value => { uiLang = value; for (const listener of langListeners) listener(); };`, context);
  return { button, hints, storage, asked, language: context.changeLanguage };
}
const shown = app => app.hints.map(hint => !hint.hidden);

test("가이드 버튼은 화면 설정 묶음의 테마 버튼 다음에 있고 꺼진 채 시작한다", () => {
  const group = html.match(/<div id="main-display-settings"[^>]*>([\s\S]*?)<\/div>/)?.[1] ?? "";
  assert.deepEqual([...group.matchAll(/<button\b[^>]*\bid="([^"]+)"/g)].map(match => match[1]), ["lang-button", "theme-button", "guide-button"]);
  const button = html.match(/<button\b[^>]*id="guide-button"[\s\S]*?<\/button>/)?.[0];
  assert.ok(button);
  assert.match(button, /class="lang-pill guide-pill"/);
  assert.match(button, /aria-pressed="false"/);
  assert.match(button, /aria-controls="photo-hint"/);
  assert.match(button, /aria-label="가이드 모드"/);
  // 켜고 끄는 버튼이다. 메뉴를 열지 않는다.
  assert.doesNotMatch(button, /aria-haspopup|aria-expanded/);
  assert.match(button, /^<button\b[^>]*>\s*<svg\b[^>]*stroke="currentColor"[^>]*aria-hidden="true"[^>]*>(?:(?!<svg\b)[\s\S])*<\/svg>\s*<\/button>$/);
  // 로그인 화면에는 가이드 버튼이 없다. 안내문이 질문 입력 폼에만 있어서다.
  assert.equal([...html.matchAll(/id="[^"]*guide-button"/g)].length, 1);
});

test("안내문은 숨긴 채 시작하고 클립 버튼과 파일 입력의 설명으로는 계속 이어져 있다", () => {
  const guides = [...html.matchAll(/<[a-z0-9]+\b[^>]*\bdata-guide\b[^>]*>/g)].map(match => match[0]);
  assert.deepEqual(guides.map(tag => /\bid="([^"]+)"/.exec(tag)?.[1]), ["photo-hint"]);
  for (const tag of guides) assert.match(tag, /\shidden>$/, tag);
  // 숨은 요소도 aria-describedby로는 읽힌다. 화면 낭독기 사용자는 가이드 모드를 켜지 않아도 사진·개인정보 안내를 듣는다.
  assert.match(html, /id="photo-attach" aria-label="사진 첨부" aria-describedby="photo-hint"/);
  assert.match(html, /id="photo-file" accept="image\/jpeg,image\/png" aria-describedby="photo-hint" hidden>/);
});

test("저장값이 없거나 잘못됐거나 읽지 못하면 꺼진 채 시작한다", () => {
  for (const options of [{}, { storage: new Map([[key, "invalid"]]) }, { storage: new Map([[key, "off"]]) }, { readFails: true }, { storageMissing: true }, { getterFails: true }]) {
    const app = page(options);
    assert.equal(app.button.getAttribute("aria-pressed"), "false");
    assert.deepEqual(shown(app), [false, false]);
  }
});

test("누를 때마다 켜고 끄며 안내문 전부를 함께 보이고 숨긴다", () => {
  const app = page();
  app.button.click();
  assert.equal(app.button.getAttribute("aria-pressed"), "true");
  assert.deepEqual(shown(app), [true, true]);
  assert.equal(app.storage.get(key), "on");
  app.button.click();
  assert.equal(app.button.getAttribute("aria-pressed"), "false");
  assert.deepEqual(shown(app), [false, false]);
  assert.equal(app.storage.get(key), "off");
});

test("켠 값은 같은 저장소를 쓴 새 실행에서 복원된다", () => {
  const storage = new Map();
  page({ storage }).button.click();
  const next = page({ storage });
  assert.equal(next.button.getAttribute("aria-pressed"), "true");
  assert.deepEqual(shown(next), [true, true]);
  next.button.click();
  assert.deepEqual(shown(page({ storage })), [false, false]);
});

test("저장에 실패하거나 저장소가 없어도 지금 화면의 선택은 유지한다", () => {
  for (const options of [{ writeFails: true }, { storageMissing: true }, { getterFails: true }]) {
    const app = page(options);
    app.button.click();
    assert.equal(app.button.getAttribute("aria-pressed"), "true");
    assert.deepEqual(shown(app), [true, true]);
  }
});

test("버튼 이름은 언어를 따라 바뀌고 켠 상태는 그대로다", () => {
  const app = page();
  assert.equal(app.button.getAttribute("aria-label"), "가이드 모드");
  app.button.click();
  for (const [lang, label] of [["en", "Guide mode"], ["zh", "指南模式"], ["ko", "가이드 모드"]]) {
    app.language(lang);
    assert.equal(app.button.getAttribute("aria-label"), label);
    assert.equal(app.button.getAttribute("aria-pressed"), "true");
    assert.deepEqual(shown(app), [true, true]);
  }
});

test("가이드 버튼이 없는 문서에서는 아무것도 하지 않는다", () => {
  const app = page({ withButton: false });
  assert.deepEqual(app.asked, ["#guide-button"]);
  assert.deepEqual(shown(app), [false, false]);
  assert.equal(app.storage.size, 0);
});

test("화면을 시작할 때 테마 다음에 가이드 모드를 준비한다", () => {
  assert.match(script, /renderLangButtons\(\);\s*setupTheme\(\);\s*setupGuide\(\);/);
});
