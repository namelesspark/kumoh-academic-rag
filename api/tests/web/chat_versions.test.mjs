import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { setImmediate } from "node:timers/promises";
import { runInNewContext } from "node:vm";

const source = readFileSync(new URL("../../app/chat_web/assets/chat.js", import.meta.url), "utf8");
const noticesSource = readFileSync(new URL("../../app/chat_web/assets/related-notices.js", import.meta.url), "utf8");
const historyKey = "kumoh-chat-history:v1:browse";
const message = (role, text, sources = []) => ({ role, text, sources, time: 1 });
const question = "가상 첫 질문";
const answer = "가상 첫 답";
const legacy = [
  message("question", question),
  message("answer", answer),
  message("question", "가상 다음 질문"),
  message("answer", "가상 다음 답"),
];

function section(from, to) {
  const start = from ? source.indexOf(from) : 0;
  const end = source.indexOf(to, start);
  assert.ok(start >= 0 && end > start, from ?? to);
  return source.slice(start, end);
}

// 힌디어 사전은 chat.js보다 먼저 받는 파일이다. 화면과 같은 순서로 읽는다.
const hindi = readFileSync(new URL("../../app/chat_web/assets/lang-hi.js", import.meta.url), "utf8");
const controller = [
  hindi, section(null, "const transcript ="),
  section("const sidebar =", "function storedStudentId("),
  section("function updateSend(", "function setBusy("),
  section("function isSafeSourceUrl(", "function citationCard("),
  section("function noticeBlock(", "// 안전 주소 검사를 통과한 주소만"),
  section("function applyLang(", "function localizeReplyAuthors("),
  section("async function readChatStream(", 'input.addEventListener("input"'),
  section("function stopActiveAnswer(", "// 보내기 버튼에 초점을 두고"),
  // #173: 입력창 제출 처리기를 그대로 돌려 새 질문을 보낸다. 사진 첨부 분기는 쓰지 않는다.
  section('composer.addEventListener("submit"', "// 사진 버튼은"),
].join("\n");

// notices를 켜면 관련 공지 묶음(related-notices.js)을 함께 싣는다. 끄면 그 묶음을 받지 못한 화면과 같다.
function page(values = new Map([[historyKey, JSON.stringify([{ id: "fictional-chat", time: 1, messages: legacy }])]]), { notices = false } = {}) {
  let focus;
  const focusCalls = [];
  class Node {
    children = [];
    attributes = new Map();
    className = "";
    dataset = {};
    listeners = new Map();
    text = "";
    value = "";
    #disabled = false;
    classList = { contains: name => this.className.split(" ").includes(name) };
    get disabled() { return this.#disabled; }
    set disabled(value) {
      this.#disabled = Boolean(value);
      if (this.#disabled && focus === this) focus = null;
    }
    get isConnected() { return get("body").contains(this); }
    get textContent() { return this.text + this.children.map(item => item.textContent ?? item).join(""); }
    set textContent(value) { this.text = value ?? ""; this.replaceChildren(); }
    append(...children) {
      for (const child of children) {
        if (child instanceof Node) {
          child.remove();
          child.parentNode = this;
        }
        this.children.push(child);
      }
    }
    insertBefore(child, before) {
      child.remove();
      const position = this.children.indexOf(before);
      assert.notEqual(position, -1);
      this.children.splice(position, 0, child);
      child.parentNode = this;
    }
    replaceChildren(...children) {
      for (const child of this.children) if (child instanceof Node) child.remove();
      this.children = [];
      this.append(...children);
    }
    remove() {
      if (this.contains(focus)) focus = null;
      if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(child => child !== this);
      this.parentNode = null;
    }
    matches(selector) {
      const [tag, name] = selector.split(".");
      return (!tag || this.tagName === tag.toUpperCase()) && (!name || this.classList.contains(name));
    }
    querySelectorAll(selector) {
      return this.children.filter(child => child instanceof Node).flatMap(child =>
        [...(child.matches(selector) ? [child] : []), ...child.querySelectorAll(selector)]);
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
    contains(node) {
      for (let current = node; current; current = current.parentNode) if (current === this) return true;
      return false;
    }
    setAttribute(name, value) {
      this.attributes.set(name, String(value));
      if (name.startsWith("data-")) this.dataset[name.slice(5).replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())] = String(value);
    }
    getAttribute(name) { return this.attributes.get(name) ?? null; }
    removeAttribute(name) {
      this.attributes.delete(name);
      if (name === "data-version-state") delete this.dataset.versionState;
    }
    focus(options) {
      focusCalls.push({ target: this, preventScroll: options?.preventScroll });
      if (!this.disabled && this.isConnected) focus = this;
    }
    select() {}
    setSelectionRange() {}
    addEventListener(name, callback) {
      const listeners = this.listeners.get(name) ?? [];
      listeners.push(callback);
      this.listeners.set(name, listeners);
    }
    fire(name, fields = {}) {
      const event = { target: this, preventDefault() {}, stopPropagation() { this.stopped = true; }, ...fields };
      for (let node = this; node && !event.stopped; node = node.parentNode) {
        for (const callback of node.listeners.get(name) ?? []) callback(event);
      }
    }
    click() { if (!this.disabled) this.fire("click"); }
  }
  const nodes = new Map();
  function get(selector) {
    if (!nodes.has(selector)) nodes.set(selector, new Node());
    return nodes.get(selector);
  }
  const transcript = get("#transcript");
  const theme = get("#theme-button");
  const conversationList = get("#conversation-list");
  get("body").append(transcript, get("#question"), theme, conversationList);
  const requests = [], timeouts = [], noticeRequests = [];
  const context = {
    window: {
      innerWidth: 800,
      // 넓은 화면(960px 초과). 지난 대화 서랍은 바깥을 가리지 않는 판으로 열린다. 다른 물음(동작 줄이기 등)에는 전처럼 답하지 않는다.
      matchMedia: query => query === "(max-width: 960px)" ? { matches: false } : undefined,
      location: { pathname: "/chat", search: "", hash: "" },
      localStorage: {
        getItem: key => values.get(key) ?? null,
        setItem: (key, value) => values.set(key, value),
        removeItem: key => values.delete(key),
      },
    },
    document: {
      body: get("body"), title: "가상 채팅", querySelector: get,
      querySelectorAll: selector => get("body").querySelectorAll(selector),
      createTextNode: text => text,
      createElement: tag => context.element(tag),
      get activeElement() { return focus ?? this.body; },
    },
    URL, TextDecoder, AbortController,
    AbortSignal: {
      any: AbortSignal.any,
      timeout() {
        const timeout = new AbortController();
        timeouts.push(() => timeout.abort(new DOMException("가상 시간 초과", "TimeoutError")));
        return timeout.signal;
      },
    },
    transcript, empty: get("#empty"), composer: get("#composer"),
    input: get("#question"), reset: get("#reset"), assistant: get("#pet-dock"),
    photoFile: get("#photo-file"), photoNote: get("#photo-note"), photoClear: get("#photo-clear"), photoAttach: get("#photo-attach"), send: get("#send"),
    aiMode: "fast", busy: false, sessionId: null, chatRequestNumber: 0, selectedStudent: null,
    // 첫 화면으로 돌아올 때 setChatView가 열려 있는 졸업 화면을 본다. 여기에는 그 화면이 없다.
    graduationTurn: null, graduationShown: null,
    // settlePanel은 카드가 커지거나 줄어드는 움직임을 마저 끝내는 함수이고, moveRest는 화면의 움직임이 끝나기를 기다리는 함수다. 여기에는 움직임이 없다.
    setTimeout() {}, clearTimeout() {}, reducedMotion: () => true, settlePanel() {}, moveRest: async () => {}, screenTransition: null,
    // restAssistant는 찾는 중인 요청이 남지 않았을 때 테크모를 평소로 돌리는 함수다. 여기서는 테크모를 그리지 않는다.
    techmoBubble() {}, scrollToLatest() {}, showAssistant() {}, restAssistant() {}, celebrate() {}, localizeReplyAuthors() {},
    // showProgress는 상태 줄의 진행 문구를 보고 있는 대화의 것으로 맞추는 함수다. 여기에는 상태 줄이 없다.
    showProgress() {}, setProgress() {},
    showTitle() {}, resay() {}, translateStatic() {}, renderTitles() {}, renderLangButtons() {},
    sourceLink: (url, title) => context.element("a", "test-source", title),
    citationCard: () => context.element("section", "evidence"),
    element(tag, className = "", text) {
      const node = new Node();
      node.tagName = tag.toUpperCase();
      node.className = className ?? "";
      node.textContent = text;
      return node;
    },
    fetch(path, options) {
      // 관련 공지 요청은 따로 모은다. 채팅 요청의 순서를 세는 검사는 그대로 채팅 요청만 본다.
      const queue = path === "/api/v1/notices/related" ? noticeRequests : requests;
      return new Promise((resolve, reject) => queue.push({ path, options, resolve, reject }));
    },
  };
  const run = code => runInNewContext(code, context);
  run((notices ? noticesSource + "\n" : "") + controller + '\nswitchHistoryAccount("browse"); openConversation(conversations[0]);');
  return {
    run, transcript, conversationList, requests, timeouts, values, focusCalls, noticeRequests,
    body: context.document.body, input: context.input, theme,
    raw: () => values.get(historyKey), focus: () => context.document.activeElement,
  };
}

function turn(p, index = 0) {
  const node = p.transcript.querySelectorAll(".turn")[index];
  assert.ok(node, `가상 대화의 ${index + 1}번째 차례`);
  return node;
}

function find(p, selector, index = 0) {
  const node = turn(p, index).querySelector(selector);
  assert.ok(node, selector);
  return node;
}

function edit(p, text, index = 0) {
  find(p, ".turn-edit", index).click();
  const form = find(p, "form.turn-editor", index);
  const field = form.querySelector("textarea");
  field.value = text;
  form.querySelector(".turn-editor-submit").focus();
  form.fire("submit");
  return field;
}

function stream(request, { honorAbort = true } = {}) {
  const encoder = new TextEncoder();
  let output;
  const body = new ReadableStream({ start(controller) { output = controller; } });
  if (honorAbort) request.options.signal.addEventListener("abort",
    () => output.error(request.options.signal.reason), { once: true });
  request.resolve({ ok: true, body });
  const emit = (name, data) => output.enqueue(encoder.encode(
    `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`,
  ));
  return {
    emit,
    done(flags = {}) { emit("done", flags); output.close(); },
    close() { output.close(); },
  };
}

async function finish(request, text, flags = {}, citations = []) {
  assert.equal(request.path, "/api/v1/chat/stream");
  const out = stream(request);
  out.emit("meta", { answered: true, citations, session_id: "fictional-session" });
  out.emit("answer", { text });
  out.done(flags);
  await setImmediate();
}

const savedMessages = p => JSON.parse(p.raw())[0].messages;
const sentQuestion = request => JSON.parse(request.options.body).message;

test("수정 버튼은 질문 말풍선과 같은 줄에 있고, 버전을 넘겨도 같은 버튼이 그 자리에 남는다", async () => {
  const p = page();
  const second = turn(p, 1), row = second.children[0], button = find(p, ".turn-edit", 1);
  assert.equal(row.className, "turn-question");
  assert.deepEqual(row.children.map(child => child.className), ["question", "turn-actions turn-question-actions"]);
  assert.equal(button.parentNode, row.children[1]);
  assert.equal(second.querySelectorAll(".turn-edit").length, 1);
  // 답 아래 조작 줄에는 수정 버튼이 없다.
  const lower = second.children.filter(child => child.className === "turn-actions");
  assert.equal(lower.length, 1);
  assert.equal(lower[0].querySelector(".turn-edit"), null);
  assert.ok(lower[0].querySelector(".turn-regenerate"));
  // 편집하는 동안에는 질문 줄을 통째로 숨기고, 편집 폼이 그 앞에 온다.
  button.click();
  assert.equal(row.hidden, true);
  assert.equal(second.children[0].className, "turn-editor");
  assert.equal(second.children[1], row);
  find(p, ".turn-editor-cancel", 1).click();
  assert.equal(row.hidden, false);
  assert.equal(second.children[0], row);
  assert.equal(p.focus(), button);
  // 고쳐 물어 버전이 생겨도, 버전을 넘겨도 버튼은 같은 요소이고 말풍선만 바뀐다.
  edit(p, "가상 슬쩍 고친 질문", 1);
  await finish(p.requests[0], "가상 안내 답");
  assert.equal(second.children[0], row);
  assert.equal(find(p, ".turn-edit", 1), button);
  assert.deepEqual(row.children.map(child => child.className), ["question", "turn-actions turn-question-actions"]);
  assert.equal(row.children[0].textContent, "가상 슬쩍 고친 질문");
  find(p, ".version-prev", 1).click();
  assert.equal(row.children[0].textContent, "가상 다음 질문");
  assert.equal(row.children[1].children[0], button);
  assert.equal(second.querySelectorAll(".question").length, 1);
});

test("두 번째 질문을 수정하면 같은 수정 버튼에 한 번 초점이 돌아오고 두 버전을 복원한다", async () => {
  const p = page();
  assert.equal(turn(p).querySelector(".version-picker"), null);
  const original = p.raw();
  const revised = "가상 슬쩍 고친 질문";
  const revisedAnswer = "가상 안내 답";
  const button = find(p, ".turn-edit", 1);
  const focusButton = button.focus.bind(button);
  let focusCalls = 0;
  button.focus = () => {
    focusCalls++;
    assert.equal(button.disabled, false);
    focusButton();
  };
  const field = edit(p, revised, 1);
  assert.equal(p.focus(), field);
  assert.equal(field.readOnly, true);
  assert.equal(p.requests.length, 1);
  assert.equal(sentQuestion(p.requests[0]), revised);
  assert.equal(JSON.parse(p.requests[0].options.body).answer_format, "markdown", "고친 질문도 서식 답을 청한다");
  assert.equal(turn(p, 1).dataset.versionState, "pending");
  for (const index of [0, 1]) {
    for (const selector of [".turn-edit", ".turn-regenerate"]) {
      assert.equal(turn(p, index).querySelector(selector).disabled, true);
    }
  }
  assert.match(find(p, ".question").textContent, /가상 첫 질문/);
  assert.equal(find(p, ".reply").textContent, answer);
  assert.equal(p.raw(), original);
  await finish(p.requests[0], revisedAnswer, { answered: false, guided: true });
  assert.equal(p.requests.length, 1);
  assert.equal(p.focus(), button);
  p.body.focus();
  p.run("updateSend()");
  assert.equal(p.focus(), p.body);
  assert.equal(focusCalls, 1);
  assert.equal(find(p, ".version-count", 1).textContent, "2/2");
  assert.equal(find(p, ".version-count", 1).getAttribute("aria-live"), "polite");
  assert.equal(find(p, ".version-next", 1).disabled, true);
  assert.deepEqual(savedMessages(p).map(entry => entry.text), [question, answer, revised, revisedAnswer]);
  assert.equal(savedMessages(p)[3].guided, true);
  assert.equal(Object.hasOwn(savedMessages(p)[3], "versions"), false);
  const saved = savedMessages(p)[2];
  assert.equal(saved.selected, 1);
  assert.deepEqual(saved.versions.map(version => [version.question.text, version.answer.text]),
    [["가상 다음 질문", "가상 다음 답"], [revised, revisedAnswer]]);

  const reopened = page(p.values);
  assert.equal(find(reopened, ".version-count", 1).textContent, "2/2");
  assert.equal(find(reopened, ".question", 1).textContent, revised);
  assert.equal(find(reopened, ".reply", 1).textContent, revisedAnswer);
  find(reopened, ".version-prev", 1).click();
  const older = page(p.values);
  assert.equal(find(older, ".version-count", 1).textContent, "1/2");
  assert.equal(find(older, ".question", 1).textContent, "가상 다음 질문");
  assert.equal(find(older, ".reply", 1).textContent, "가상 다음 답");
  assert.equal(find(older, ".version-prev", 1).disabled, true);
  find(older, ".version-next", 1).click();
  assert.equal(find(older, ".question", 1).textContent, revised);
  assert.equal(find(older, ".reply", 1).textContent, revisedAnswer);
  find(older, ".turn-regenerate", 1).click();
  assert.equal(sentQuestion(older.requests[0]), revised);
  assert.equal(find(older, ".version-next", 1).disabled, true);
  assert.equal(find(older, ".version-prev", 1).disabled, true);
  assert.equal(find(older, ".turn-regenerate").disabled, true);
  await finish(older.requests[0], "가상 보류 답", { answered: false });
  assert.equal(find(older, ".version-count", 1).textContent, "3/3");
  assert.equal(savedMessages(older)[3].answered, false);
  assert.equal(savedMessages(older)[2].text, revised);
});

for (const [label, target] of [["질문 입력창", "input"], ["테마 버튼", "theme"]]) {
  test(`수정 답을 기다리며 ${label}으로 옮긴 초점을 유지한다`, async () => {
    const p = page();
    edit(p, "가상 고친 질문");
    p[target].focus();
    assert.equal(p.focus(), p[target]);
    await finish(p.requests[0], "가상 고친 답");
    assert.equal(find(p, ".version-count").textContent, "2/2");
    assert.equal(p.focus(), p[target]);
  });
}

test("다른 대화에서 수정 답을 받아도 초점을 가져가지 않고 돌아와도 그대로 둔다", async () => {
  const p = page(new Map([[historyKey, JSON.stringify([
    { id: "fictional-chat", messages: legacy },
    { id: "fictional-other", messages: [message("question", "가상 다른 대화 질문")] },
  ])]]));
  edit(p, "가상 고친 질문");
  p.run('openConversation(conversations.find(record => record.id === "fictional-other"))');
  assert.equal(p.focus(), p.body);
  await finish(p.requests[0], "가상 다른 화면에서 받은 답");
  assert.equal(p.focus(), p.body);
  p.run('openConversation(conversations.find(record => record.id === "fictional-chat"))');
  assert.equal(find(p, ".version-count").textContent, "2/2");
  assert.equal(p.focus(), p.body);
});

test("옛 기록에서 답만 남은 말풍선과 답 없는 질문을 그리고 Esc는 편집 초점을 돌려준다", () => {
  const p = page(new Map([[historyKey, JSON.stringify([{ id: "fictional-chat", messages: [
    message("answer", "가상 남은 답"),
    message("question", "가상 답 없는 질문"),
  ] }])]]));
  assert.equal(turn(p, 0).querySelector(".reply").textContent, "가상 남은 답");
  assert.equal(turn(p, 0).querySelector(".turn-edit"), null);
  turn(p, 1).querySelector(".turn-edit").click();
  const form = turn(p, 1).querySelector("form.turn-editor");
  const field = form.querySelector("textarea");
  assert.equal(field.value, "가상 답 없는 질문");
  assert.equal(p.focus(), field);
  field.value = "가상 취소한 초안";
  field.fire("keydown", { key: "Escape" });
  assert.equal(turn(p, 1).querySelector(".turn-editor"), null);
  assert.equal(p.focus(), turn(p, 1).querySelector(".turn-edit"));
  assert.match(turn(p, 1).querySelector(".question").textContent, /가상 답 없는 질문/);
  assert.equal(p.requests.length, 0);
});

test("부분 답 뒤 실패하면 초안을 보존하고 다시 시도하며, 정지하면 버전을 추가하지 않는다", async () => {
  const p = page();
  edit(p, "가상 수정할 초안");
  const original = p.raw();
  const out = stream(p.requests[0]);
  out.emit("meta", { answered: true });
  out.emit("answer", { text: "가상 미완성 답" });
  await setImmediate();
  assert.equal(p.raw(), original);
  out.close();
  await setImmediate();
  assert.equal(p.requests[1].path, "/api/v1/chat");
  assert.equal(sentQuestion(p.requests[1]), "가상 수정할 초안");
  p.requests[1].resolve({ ok: false });
  await setImmediate();
  assert.equal(p.raw(), original);
  assert.equal(turn(p).dataset.versionState, "failed");
  assert.ok(find(p, ".version-error").textContent);
  const form = find(p, "form.turn-editor");
  assert.equal(p.focus(), form.querySelector("textarea"));
  assert.equal(form.querySelector("textarea").value, "가상 수정할 초안");
  assert.equal(form.querySelector(".turn-editor-submit").textContent, "다시 시도");
  form.fire("submit");
  const second = stream(p.requests[2]);
  second.emit("meta", { answered: true });
  second.emit("answer", { text: "가상 정지된 부분 답" });
  await setImmediate();
  assert.equal(p.run("stopActiveAnswer()"), true);
  await setImmediate();
  assert.equal(p.requests.length, 3);
  assert.equal(p.focus(), p.input);
  assert.equal(p.raw(), original);
  assert.equal(find(p, ".reply").textContent, answer);
  assert.equal(turn(p).querySelector(".version-picker"), null);
});

test("시간 초과가 나면 선택과 저장 기록을 유지한다", async () => {
  const p = page();
  find(p, ".turn-regenerate").click();
  const original = p.raw();
  const out = stream(p.requests[0]);
  out.emit("meta", { answered: true });
  out.emit("answer", { text: "가상 시간 초과 전 답" });
  await setImmediate();
  p.timeouts[0]();
  await setImmediate();
  const fallback = p.requests[1];
  if (fallback) {
    assert.equal(fallback.path, "/api/v1/chat");
    fallback.reject(new DOMException("가상 시간 초과", "TimeoutError"));
    await setImmediate();
  }
  assert.equal(turn(p).dataset.versionState, "failed");
  assert.equal(p.raw(), original);
  assert.equal(find(p, ".reply").textContent, answer);
});

function startRegenerate(p) {
  const button = find(p, ".turn-regenerate", 1);
  button.focus();
  assert.equal(p.focus(), button);
  button.click();
  assert.equal(button.disabled, true);
  assert.equal(p.focus(), p.body);
  assert.equal(sentQuestion(p.requests.at(-1)), legacy[2].text);
  return button;
}

function assertSecondAnswer(p, text, previousAnswers = [legacy[3].text]) {
  const messages = savedMessages(p);
  const total = previousAnswers.length + 1;
  assert.equal(find(p, ".version-count", 1).textContent, `${total}/${total}`);
  assert.equal(find(p, ".question", 1).textContent, legacy[2].text);
  assert.equal(find(p, ".reply", 1).textContent, text);
  assert.deepEqual(messages.slice(0, 2), legacy.slice(0, 2));
  assert.deepEqual(messages.slice(2).map(entry => entry.text), [legacy[2].text, text]);
  assert.equal(messages[2].selected, total - 1);
  assert.deepEqual(messages[2].versions.map(version => [version.question.text, version.answer.text]),
    [...previousAnswers, text].map(reply => [legacy[2].text, reply]));
}

test("스트림 답을 받으면 두 번째 문답의 버튼으로 한 번 돌아오고 언어를 바꿔도 초점을 다시 옮기지 않는다", async () => {
  const p = page();
  const button = startRegenerate(p);
  const focusButton = button.focus.bind(button);
  let focusCalls = 0;
  button.focus = () => {
    focusCalls++;
    assert.equal(button.disabled, false);
    focusButton();
  };
  await finish(p.requests[0], "가상 스트림 답");
  assert.equal(p.focus(), button);
  assert.equal(button.textContent, "다시 답하기");
  assertSecondAnswer(p, "가상 스트림 답");
  p.body.focus();
  p.run('applyLang("en")');
  assert.equal(button.textContent, "Answer again");
  assert.equal(p.focus(), p.body);
  assert.equal(focusCalls, 1);
});

test("JSON 대체 답 성공 뒤에도 두 번째 문답의 다시 답하기 버튼으로 초점을 돌려준다", async () => {
  const p = page();
  const button = startRegenerate(p);
  p.requests[0].resolve({ ok: false });
  await setImmediate();
  assert.equal(p.requests[1].path, "/api/v1/chat");
  p.requests[1].resolve({ ok: true, json: async () => ({
    answered: true, answer: "가상 JSON 답", citations: [], session_id: "fictional-session",
  }) });
  await setImmediate();
  assertSecondAnswer(p, "가상 JSON 답");
  assert.equal(p.focus(), button);
});

test("마지막 요청이 실패하면 같은 버튼이 다시 시도로 바뀌고 재시도 성공 뒤 같은 버튼으로 돌아온다", async () => {
  const p = page();
  startRegenerate(p);
  await finish(p.requests[0], "가상 저장된 답");
  find(p, ".version-prev", 1).click();
  const original = p.raw();
  const button = startRegenerate(p);
  p.requests[1].resolve({ ok: false });
  await setImmediate();
  assert.equal(p.focus(), p.body);
  assert.equal(p.requests[2].path, "/api/v1/chat");
  p.requests[2].resolve({ ok: false });
  await setImmediate();
  assert.equal(p.raw(), original);
  assert.equal(find(p, ".version-count", 1).textContent, "1/2");
  assert.equal(find(p, ".question", 1).textContent, legacy[2].text);
  assert.equal(find(p, ".reply", 1).textContent, legacy[3].text);
  assert.equal(turn(p, 1).dataset.versionState, "failed");
  assert.equal(p.focus(), button);
  assert.equal(button.textContent, "다시 시도");
  startRegenerate(p);
  await finish(p.requests[3], "가상 재시도 답");
  assertSecondAnswer(p, "가상 재시도 답", [legacy[3].text, "가상 저장된 답"]);
  assert.equal(p.focus(), button);
  assert.equal(button.textContent, "다시 답하기");
});

test("정지와 늦은 완료 답은 두 번째 문답의 저장 기록과 선택을 유지하고 버튼에 초점을 돌려주지 않는다", async () => {
  const p = page();
  startRegenerate(p);
  await finish(p.requests[0], "가상 저장된 답");
  find(p, ".version-prev", 1).click();
  const original = p.raw();
  startRegenerate(p);
  const out = stream(p.requests[1], { honorAbort: false });
  out.emit("meta", { answered: true });
  out.emit("answer", { text: "가상 정지할 답" });
  await setImmediate();
  assert.equal(p.run("stopActiveAnswer()"), true);
  assert.equal(p.focus(), p.input);
  p.body.focus();
  out.done();
  await setImmediate();
  assert.equal(p.raw(), original);
  assert.equal(find(p, ".version-count", 1).textContent, "1/2");
  assert.equal(find(p, ".question", 1).textContent, legacy[2].text);
  assert.equal(find(p, ".reply", 1).textContent, legacy[3].text);
  assert.equal(p.focus(), p.body);
});

test("다시 답하기 전에 버튼에 초점이 없으면 답을 받아도 초점을 옮기지 않는다", async () => {
  const p = page();
  find(p, ".turn-regenerate", 1).click();
  await finish(p.requests[0], "가상 새 답");
  assertSecondAnswer(p, "가상 새 답");
  assert.equal(p.focus(), p.body);
});

test("다시 답하기를 기다리며 질문 입력창으로 옮긴 초점을 유지한다", async () => {
  const p = page();
  startRegenerate(p);
  p.input.focus();
  await finish(p.requests[0], "가상 새 답");
  assertSecondAnswer(p, "가상 새 답");
  assert.equal(p.focus(), p.input);
});

// #200·#203: 질문 수정 뒤 초점 복원과 다시 답하기 뒤 초점 복원을 같은 대화에서 이어 써도 서로 섞이지 않아야 한다.
test("두 번째 질문 수정 뒤 첫 번째 문답을 다시 답하면 각자의 버튼으로 한 번씩만 초점이 간다", async () => {
  const p = page();
  const countFocus = button => {
    const focusButton = button.focus.bind(button);
    const calls = { count: 0 };
    button.focus = () => {
      calls.count++;
      assert.equal(button.disabled, false);
      focusButton();
    };
    return calls;
  };
  const editButton = find(p, ".turn-edit", 1);
  const editCalls = countFocus(editButton);
  edit(p, "가상 이어서 고친 질문", 1);
  await finish(p.requests[0], "가상 이어서 고친 답");
  assert.equal(p.focus(), editButton);
  assert.equal(editCalls.count, 1);

  const regenerateButton = find(p, ".turn-regenerate");
  regenerateButton.focus();
  assert.equal(p.focus(), regenerateButton);
  const regenerateCalls = countFocus(regenerateButton);
  regenerateButton.click();
  assert.equal(p.focus(), p.body);
  assert.equal(p.requests.length, 2);
  assert.equal(sentQuestion(p.requests[1]), question);
  await finish(p.requests[1], "가상 첫 문답 새 답");
  assert.equal(p.focus(), regenerateButton);
  assert.equal(regenerateCalls.count, 1);
  assert.equal(editCalls.count, 1);
  assert.equal(find(p, ".version-count").textContent, "2/2");
  assert.equal(find(p, ".reply").textContent, "가상 첫 문답 새 답");
  assert.equal(find(p, ".version-count", 1).textContent, "2/2");
  assert.equal(find(p, ".question", 1).textContent, "가상 이어서 고친 질문");
  const messages = savedMessages(p);
  assert.deepEqual(messages[0].versions.map(version => [version.question.text, version.answer.text]),
    [[question, answer], [question, "가상 첫 문답 새 답"]]);
  assert.deepEqual(messages[2].versions.map(version => [version.question.text, version.answer.text]),
    [[legacy[2].text, legacy[3].text], ["가상 이어서 고친 질문", "가상 이어서 고친 답"]]);

  p.body.focus();
  p.run("updateSend()");
  p.run('applyLang("en")');
  assert.equal(regenerateButton.textContent, "Answer again");
  assert.equal(p.focus(), p.body);
  assert.equal(regenerateCalls.count, 1);
  assert.equal(editCalls.count, 1);
});

test("다시 답하기로 이전 출처 링크가 사라지면 초점이 본문에 남는다", async () => {
  const messages = [...legacy.slice(0, 3), message("answer", legacy[3].text, [
    { url: "https://example.invalid/fictional", title: "가상 출처" },
  ])];
  const p = page(new Map([[historyKey, JSON.stringify([{ id: "fictional-chat", time: 1, messages }])]]));
  startRegenerate(p);
  const target = find(p, ".test-source", 1);
  target.focus();
  assert.equal(p.focus(), target);
  await finish(p.requests[0], "가상 새 답");
  assertSecondAnswer(p, "가상 새 답");
  assert.equal(target.isConnected, false);
  assert.equal(p.focus(), p.body);
});

test("질문 수정으로 이전 출처 링크가 사라지면 초점은 본문에 남는다", async () => {
  const messages = [legacy[0], message("answer", answer, [
    { url: "https://example.invalid/fictional", title: "가상 출처" },
  ])];
  const p = page(new Map([[historyKey, JSON.stringify([{ id: "fictional-chat", time: 1, messages }])]]));
  edit(p, "가상 고친 질문");
  const target = find(p, ".test-source");
  target.focus();
  const focusStart = p.focusCalls.length;
  await finish(p.requests[0], "가상 고친 답");
  assert.equal(target.isConnected, false);
  assert.equal(p.focus(), p.body);
  assert.deepEqual(p.focusCalls.slice(focusStart), []);
});

const sidebarButtons = p => p.conversationList.querySelectorAll(".conversation-open");
// 지난 대화 목록은 왼쪽 끝의 서랍 안에 있다. 닫힌 서랍은 inert라 목록 버튼이 초점을 받지 못한다.
// 그래서 목록에 초점을 두는 검사는 학생이 손잡이를 눌러 서랍을 열어 둔(고정) 상태에서 시작한다.
function focusInList(p, target) {
  p.run("openDrawer()");
  assert.equal(p.body.getAttribute("data-conversation-drawer"), "open");
  assert.equal(p.run("sidebar.inert"), false);
  target.focus();
}
const conversationId = button => button.parentNode.dataset.conversationId;

const revisionCompletions = ["스트림 성공", "JSON 대체 성공", "최종 실패"];
const sidebarCases = ["다시 답하기", "질문 수정"].flatMap(action =>
  [false, true].flatMap(archived => revisionCompletions.map(label => ({ action, archived, label }))));
for (const { action, archived, label } of sidebarCases) {
  const editing = action === "질문 수정";
  const fallback = label !== "스트림 성공";
  const failed = label === "최종 실패";
  const listName = archived ? "펼친 보관함" : "일반 목록";
  test(`${action} ${label} 뒤 ${listName} 순서가 바뀌어도 같은 대화에 초점이 남는다`, async () => {
    const selectedId = "fictional-selected";
    const otherId = "fictional-other";
    const otherRecords = [
      { id: otherId, time: 2, archived, messages: [message("question", "가상 다른 질문")] },
      { id: selectedId, time: 1, archived, messages: [message("question", "가상 선택 대화 질문")] },
    ];
    const p = page(new Map([[historyKey, JSON.stringify([
      { id: "fictional-chat", time: 4, messages: legacy },
      ...otherRecords,
    ])]]));
    const archiveToggle = () => p.conversationList.querySelector(".conversation-archive-toggle");
    const archiveList = () => p.conversationList.querySelector(".conversation-archive-list");
    if (archived) {
      assert.equal(archiveToggle().getAttribute("aria-expanded"), "false");
      assert.equal(archiveList().hidden, true);
      archiveToggle().click();
    }
    const buttonsInList = () => {
      if (!archived) return sidebarButtons(p);
      assert.equal(archiveToggle().getAttribute("aria-expanded"), "true");
      const list = archiveList();
      assert.equal(list.hidden, false);
      return list.querySelectorAll(".conversation-open");
    };
    if (failed) {
      startRegenerate(p);
      await finish(p.requests[0], "가상 앞선 새 답");
      find(p, ".version-prev", 1).click();
    }
    const revisedQuestion = "가상 고친 두 번째 질문";
    const field = editing ? edit(p, revisedQuestion, 1) : null;
    if (!editing) startRegenerate(p);
    const original = p.raw();
    const buttons = buttonsInList();
    const regularIds = archived ? [] : ["fictional-chat"];
    assert.deepEqual(buttons.map(conversationId), [...regularIds, otherId, selectedId]);
    const target = buttons.find(button => conversationId(button) === selectedId);
    focusInList(p, target);
    assert.equal(p.focus(), target);
    const focusStart = p.focusCalls.length;
    // 다음 목록 갱신에서 두 가상 대화의 위치를 뒤집는다.
    p.run('conversations.find(record => record.id === "fictional-selected").time = 3');
    const newAnswer = "가상 새 답";
    if (fallback) {
      p.requests.at(-1).resolve({ ok: false });
      await setImmediate();
      assert.equal(p.requests.at(-1).path, "/api/v1/chat");
      p.requests.at(-1).resolve(failed ? { ok: false } : { ok: true, json: async () => ({
        answered: true, answer: newAnswer, citations: [], session_id: "fictional-session",
      }) });
      await setImmediate();
    } else {
      await finish(p.requests[0], newAnswer);
    }
    if (failed) {
      assert.equal(turn(p, 1).dataset.versionState, "failed");
      assert.equal(find(p, ".version-count", 1).textContent, "1/2");
      assert.equal(find(p, ".question", 1).textContent, legacy[2].text);
      assert.equal(find(p, ".reply", 1).textContent, legacy[3].text);
      assert.equal(p.raw(), original);
      if (editing) {
        assert.equal(find(p, ".turn-editor", 1).querySelector("textarea"), field);
        assert.equal(field.value, revisedQuestion);
      }
    } else {
      if (editing) {
        assert.equal(find(p, ".version-count", 1).textContent, "2/2");
        assert.equal(find(p, ".question", 1).textContent, revisedQuestion);
        assert.equal(find(p, ".reply", 1).textContent, newAnswer);
        assert.deepEqual(savedMessages(p)[2].versions.map(({ question, answer }) => [question.text, answer.text]), [
          [legacy[2].text, legacy[3].text],
          [revisedQuestion, newAnswer],
        ]);
      } else {
        assertSecondAnswer(p, newAnswer);
      }
      const records = JSON.parse(p.raw());
      for (const { id, messages } of otherRecords) {
        assert.deepEqual(records.find(record => record.id === id).messages, messages);
      }
    }
    assert.equal(target.isConnected, false);
    const updatedButtons = buttonsInList();
    assert.deepEqual(updatedButtons.map(conversationId), [...regularIds, selectedId, otherId]);
    const replacement = updatedButtons.find(button => conversationId(button) === selectedId);
    assert.equal(p.focus(), replacement);
    assert.deepEqual(p.focusCalls.slice(focusStart), [{ target: replacement, preventScroll: true }]);
  });
}

test("질문 수정 중 옮긴 사이드바 초점은 수정 완료 뒤 같은 대화의 새 버튼에 남는다", async () => {
  const p = page();
  edit(p, "가상 수정 질문");
  const [target] = sidebarButtons(p);
  focusInList(p, target);
  assert.equal(p.focus(), target);
  await finish(p.requests[0], "가상 수정 답");
  assert.equal(find(p, ".version-count").textContent, "2/2");
  assert.equal(target.isConnected, false);
  const [replacement] = sidebarButtons(p);
  assert.equal(conversationId(replacement), conversationId(target));
  assert.equal(p.focus(), replacement);
});

for (const [label, beforeFocus, afterFocus] of [
  ["다른 대화로 이동", 'openConversation(conversations.find(record => record.id === "fictional-other"))'],
  ["같은 대화 다시 열기", "openConversation(activeConversation)"],
  ["접힌 보관함", "", "archiveOpen = false"],
  ["숨은 사이드바", "", "sidebar.hidden = true"],
  ["같은 ID 없음", "", 'conversations = conversations.filter(record => record.id !== "fictional-other")'],
  ["늦게 도착해 버리는 응답", "", "activeConversation.requestNumber++"],
]) {
  test(`질문 수정 응답 직전 ${label} 조건에서는 사이드바 초점을 복원하지 않는다`, async () => {
    const archived = label === "접힌 보관함";
    const p = page(new Map([[historyKey, JSON.stringify([
      { id: "fictional-chat", time: 2, messages: legacy },
      { id: "fictional-other", time: 1, archived, messages: [message("question", "가상 다른 질문")] },
    ])]]));
    edit(p, "가상 고친 질문");
    if (archived) p.run("archiveToggle.click()");
    if (beforeFocus) p.run(beforeFocus);
    const target = sidebarButtons(p).find(button => conversationId(button) === "fictional-other");
    focusInList(p, target);
    assert.equal(p.focus(), target);
    if (afterFocus) p.run(afterFocus);
    const focusStart = p.focusCalls.length;
    const original = p.raw();
    await finish(p.requests[0], "가상 고친 답");
    assert.deepEqual(p.focusCalls.slice(focusStart), []);
    if (label === "늦게 도착해 버리는 응답") {
      assert.equal(p.focus(), target);
      assert.equal(p.raw(), original);
    } else {
      assert.equal(target.isConnected, false);
      assert.equal(p.focus(), p.body);
      if (archived) assert.equal(p.conversationList.querySelector(".conversation-archive-list").hidden, true);
    }
  });
}

test("질문 수정 응답을 정지한 뒤 늦은 완료가 사이드바 초점을 복원하지 않는다", async () => {
  const p = page();
  edit(p, "가상 고친 질문");
  const original = p.raw();
  const out = stream(p.requests[0], { honorAbort: false });
  out.emit("meta", { answered: true });
  await setImmediate();
  const [target] = sidebarButtons(p);
  focusInList(p, target);
  assert.equal(p.focus(), target);
  assert.equal(p.run("stopActiveAnswer()"), true);
  assert.equal(p.focus(), p.input);
  focusInList(p, target);
  const focusStart = p.focusCalls.length;
  out.emit("answer", { text: "가상 정지된 답" });
  out.done();
  await setImmediate();
  assert.deepEqual(p.focusCalls.slice(focusStart), []);
  assert.equal(target.isConnected, false);
  assert.equal(p.focus(), p.body);
  assert.equal(p.raw(), original);
});

for (const [when, reopenBeforeAnswer] of [["답을 받기 전에", true], ["답을 받은 뒤에", false]]) {
  test(`다른 대화로 이동했다가 ${when} 돌아와도 초점을 가져가지 않는다`, async () => {
    const p = page(new Map([[historyKey, JSON.stringify([
      { id: "fictional-chat", time: 1, messages: legacy },
      { id: "fictional-other", time: 1, messages: [message("question", "가상 다른 대화 질문")] },
    ])]]));
    const reopen = () => p.run('openConversation(conversations.find(record => record.id === "fictional-chat"))');
    const button = startRegenerate(p);
    p.run('openConversation(conversations.find(record => record.id === "fictional-other"))');
    assert.equal(button.isConnected, false);
    if (reopenBeforeAnswer) reopen();
    await finish(p.requests[0], "가상 다른 화면에서 받은 답");
    assert.equal(p.focus(), p.body);
    if (!reopenBeforeAnswer) reopen();
    assertSecondAnswer(p, "가상 다른 화면에서 받은 답");
    assert.equal(p.focus(), p.body);
  });
}

for (const [name, action] of [
  ["삭제", "removeConversation(activeConversation)"],
  ["계정 전환", 'switchHistoryAccount("demo-d02")'],
]) {
  test(`${name} 뒤에 도착한 완료 답은 기록에 반영하지 않는다`, async () => {
    const p = page();
    find(p, ".turn-regenerate").click();
    const out = stream(p.requests[0], { honorAbort: false });
    out.emit("meta", { answered: true });
    await setImmediate();
    p.run(action);
    const original = p.raw();
    out.emit("answer", { text: "가상 늦은 답" });
    out.done();
    await setImmediate();
    assert.equal(p.raw(), original);
    assert.equal(p.values.has("kumoh-chat-history:v1:demo-d02"), false);
  });
}

test("계속 다시 물어도 최근 다섯 쌍만 남기고 버전마다 안전한 출처만 복원한다", async () => {
  const p = page();
  const citations = [
    { document: "가상 안전 출처", article_path: "가상 조항", source_url: "https://example.invalid/rules" },
    { document: "가상 금지 출처", article_path: "가상 조항", source_url: "javascript:alert(1)" },
  ];
  for (let index = 1; index <= 6; index++) {
    find(p, ".turn-regenerate").click();
    await finish(p.requests.at(-1), `가상 새 답 ${index}`, {}, citations);
  }
  assert.equal(find(p, ".version-count").textContent, "5/5");
  assert.equal(savedMessages(p)[0].versions.length, 5);
  assert.equal(p.raw().includes("가상 첫 답"), false);
  assert.equal(p.raw().includes("가상 새 답 1"), false);
  assert.equal(p.raw().includes("javascript:"), false);
  find(p, ".version-prev").click();
  assert.equal(savedMessages(p)[1].text, "가상 새 답 5");
  assert.equal(savedMessages(p)[1].sources[0].url, "https://example.invalid/rules");
});

test("숫자가 포함된 버전만 기록에서 빼고 남은 버전으로 선택 번호를 보정한다", async () => {
  const p = page();
  find(p, ".turn-regenerate").click();
  await finish(p.requests[0], "가상 안전한 새 답");
  edit(p, "가상 일련번호 99999999");
  await finish(p.requests[1], "가상 번호를 포함한 답");
  assert.equal(p.raw().includes("99999999"), false);
  const records = JSON.parse(p.raw());
  const [question, answer] = records[0].messages;
  const rejectedQuestion = { role: "question", text: "가상 일련번호 99999999" };
  const rejectedAnswer = { ...answer, text: "가상 번호를 포함한 답" };
  records[0].messages.splice(0, 2, {
    ...question, ...rejectedQuestion, selected: 2,
    versions: [...question.versions, { question: rejectedQuestion, answer: rejectedAnswer }],
  }, rejectedAnswer);
  const restored = page(new Map([[historyKey, JSON.stringify(records)]]));
  assert.equal(find(restored, ".version-count").textContent, "2/2");
  assert.equal(savedMessages(restored)[0].versions.length, 2);
  assert.equal(restored.transcript.textContent.includes("가상 번호를 포함한 답"), false);
  assert.equal(savedMessages(p).at(-1).text, "가상 다음 답");
});

// #170: 답 없는 첫 질문, 문답 19쌍, 답 없는 마지막 질문으로 말풍선 40개를 채운 가상 기록이다.
const fullFirst = "가상 한도 첫 질문";
const fullLast = "가상 한도 마지막 질문";
const fullHistory = [
  message("question", fullFirst),
  ...Array.from({ length: 19 }, (_, index) => [
    message("question", `가상 한도 질문 ${index + 1}`),
    message("answer", `가상 한도 답 ${index + 1}`),
  ]).flat(),
  message("question", fullLast),
];
const fullPage = (values = new Map([[historyKey, JSON.stringify([{ id: "fictional-full-chat", time: 1, messages: fullHistory }])]])) =>
  page(values);
const replyText = (p, index = 0) => turn(p, index).querySelector(".reply")?.textContent ?? null;

// 저장 기록을 문답 차례로 읽어, 맨 앞이 질문이고 답마다 바로 앞에 질문이 있는지 본다.
function assertTurnAligned(messages) {
  assert.ok(messages.length <= 40, `저장한 말풍선 ${messages.length}개`);
  assert.equal(messages[0]?.role, "question", "맨 앞에 질문 없는 답이 남았다");
  for (const [index, entry] of messages.entries()) {
    if (entry.role === "answer") assert.equal(messages[index - 1]?.role, "question", `${index}번째 답 앞에 질문이 없다`);
  }
}

// 작업한 차례를 뺀 나머지는 원래 기록의 문답 경계에서 시작하는 뒷부분이어야 한다.
function assertOldestTurnsDropped(rest) {
  const tail = fullHistory.slice(1).map(entry => entry.text);
  const kept = rest.map(entry => entry.text);
  assert.deepEqual(kept, tail.slice(tail.length - kept.length));
  assert.equal(kept.at(-1), fullLast);
}

for (const [name, work, workedQuestion] of [
  ["수정", p => edit(p, "가상 한도 고친 질문"), "가상 한도 고친 질문"],
  ["다시 답하기", p => find(p, ".turn-regenerate").click(), fullFirst],
]) {
  test(`40개 기록에서 첫 질문을 ${name}해도 그 차례를 보존하고 새로고침 뒤 고른 버전을 오간다`, async () => {
    const p = fullPage();
    assert.equal(savedMessages(p).length, 40);
    const newAnswer = `가상 한도 ${name} 답`;
    work(p);
    assert.equal(p.requests.length, 1);
    assert.equal(sentQuestion(p.requests[0]), workedQuestion);
    await finish(p.requests[0], newAnswer);
    assert.equal(find(p, ".version-count").textContent, "2/2");

    const saved = savedMessages(p);
    assertTurnAligned(saved);
    const worked = saved.find(entry => Array.isArray(entry.versions));
    assert.ok(worked, "작업한 질문의 버전 기록이 잘렸다");
    assert.equal(worked.text, workedQuestion);
    assert.equal(worked.versions.length, 2);
    assert.equal(worked.selected, 1);
    const position = saved.indexOf(worked);
    assert.equal(saved[position + 1]?.text, newAnswer);
    assertOldestTurnsDropped(saved.slice(position + 2));
    // 이번 화면에서 이미 그린 말풍선은 그대로 둔다.
    assert.match(turn(p, 1).querySelector(".question").textContent, /가상 한도 질문 1(?!\d)/);
    const requested = p.requests.length;

    const reopened = fullPage(p.values);
    assert.equal(find(reopened, ".version-count").textContent, "2/2");
    assert.match(find(reopened, ".question").textContent, new RegExp(workedQuestion));
    assert.equal(replyText(reopened), newAnswer);
    assert.equal(find(reopened, ".version-next").disabled, true);
    find(reopened, ".version-prev").click();
    assert.equal(find(reopened, ".version-count").textContent, "1/2");
    assertTurnAligned(savedMessages(reopened));

    const older = fullPage(reopened.values);
    assert.equal(find(older, ".version-count").textContent, "1/2");
    assert.equal(find(older, ".version-prev").disabled, true);
    assert.match(find(older, ".question").textContent, new RegExp(fullFirst));
    assert.equal(replyText(older), null);
    assert.equal(savedMessages(older).find(entry => Array.isArray(entry.versions))?.selected, 0);
    find(older, ".version-next").click();
    assert.equal(find(older, ".version-count").textContent, "2/2");
    assert.match(find(older, ".question").textContent, new RegExp(workedQuestion));
    assert.equal(replyText(older), newAnswer);
    const back = savedMessages(older);
    assertTurnAligned(back);
    const restored = back.find(entry => Array.isArray(entry.versions));
    assert.equal(restored.selected, 1);
    assert.equal(back[back.indexOf(restored) + 1]?.text, newAnswer);

    const latest = fullPage(older.values);
    assert.equal(find(latest, ".version-count").textContent, "2/2");
    assert.equal(replyText(latest), newAnswer);
    for (const view of [p, reopened, older, latest]) assert.equal(view.requests.length, view === p ? requested : 0);
  });
}

// #173: #170의 fullHistory를 그대로 쓰되, 답 없는 첫 질문에 답을 붙이고 답 없는 마지막 질문을 빼 문답 20쌍(말풍선 40개)으로 만든다.
// 두 번째 질문(fullHistory의 「가상 한도 질문 1」)은 버전 두 개 가운데 첫 버전(1/2)을 고른 상태다.
const pairTitle = "가상 한도 대화 제목";
const pairFirstAnswer = message("answer", "가상 한도 첫 답");
const pairVersions = [
  { question: fullHistory[1], answer: fullHistory[2] },
  { question: message("question", "가상 한도 고친 질문 1"), answer: message("answer", "가상 한도 고친 답 1") },
];
const pairHistory = [
  fullHistory[0], pairFirstAnswer,
  { ...fullHistory[1], versions: pairVersions, selected: 0 }, fullHistory[2],
  ...fullHistory.slice(3, -1),
];
const pairPage = (values = new Map([[historyKey, JSON.stringify([
  { id: "fictional-pair-chat", time: 1, title: pairTitle, messages: pairHistory },
])]])) => page(values);

test("40개 기록에서 새 질문 전송이 실패해도 저장 기록을 화면과 같은 차례에서 자르고 다시 시도는 한 차례만 더한다", async () => {
  assert.equal(pairHistory.length, 40);
  assert.equal(pairHistory[0], fullHistory[0]);
  assert.equal(pairHistory.at(-1), fullHistory.at(-2));
  const p = pairPage();
  assert.equal(savedMessages(p).length, 40);
  const newQuestion = "가상 한도 새 질문";
  p.run(`input.value = ${JSON.stringify(newQuestion)}; composer.fire("submit");`);
  assert.equal(p.requests.length, 1);
  assert.equal(sentQuestion(p.requests[0]), newQuestion);
  assert.equal(p.run("activeConversation.messages.length"), 39);
  // 스트림과 JSON 응답이 모두 실패한 일반 실패다.
  p.requests[0].resolve({ ok: false });
  await setImmediate();
  assert.equal(p.requests[1].path, "/api/v1/chat");
  p.requests[1].resolve({ ok: false });
  await setImmediate();
  const retry = p.transcript.querySelector("button.retry");
  assert.ok(retry, "실패한 질문에 다시 시도 버튼이 없다");

  // 가장 오래된 한 쌍만 빠지고 나머지 순서·제목·버전 선택은 그대로 저장한다. 실패한 질문은 저장하지 않는다.
  const expected = pairHistory.slice(2).map(entry => entry.text);
  const saved = savedMessages(p);
  assertTurnAligned(saved);
  assert.deepEqual(saved.map(entry => entry.text), expected);
  assert.equal(JSON.parse(p.raw())[0].title, pairTitle);
  assert.deepEqual(saved[0].versions, pairVersions);
  assert.equal(saved[0].selected, 0);

  // 저장소 복사본으로 연 새 화면은 남은 19쌍만 그리고 고른 첫 버전을 보여 준다.
  const reopened = pairPage(new Map(p.values));
  assert.equal(reopened.transcript.querySelectorAll(".turn").length, 19);
  assert.equal(reopened.transcript.textContent.includes(fullFirst), false);
  assert.equal(reopened.transcript.textContent.includes(pairFirstAnswer.text), false);
  assert.equal(reopened.transcript.textContent.includes(newQuestion), false);
  assert.equal(find(reopened, ".version-count").textContent, "1/2");
  assert.match(find(reopened, ".question").textContent, /가상 한도 질문 1(?!\d)/);
  assert.equal(replyText(reopened), "가상 한도 답 1");
  assert.deepEqual(savedMessages(reopened).map(entry => entry.text), expected);
  assert.equal(reopened.requests.length, 0);

  // 원래 화면에서 다시 시도가 성공하면 새 질문과 답이 한 번만 붙는다.
  retry.click();
  assert.equal(p.requests.length, 3);
  assert.equal(sentQuestion(p.requests[2]), newQuestion);
  await finish(p.requests[2], "가상 한도 새 답");
  const after = savedMessages(p);
  assert.equal(after.length, 40);
  assertTurnAligned(after);
  assert.deepEqual(after.map(entry => entry.text), [...expected, newQuestion, "가상 한도 새 답"]);
  assert.equal(after.filter(entry => entry.text === newQuestion).length, 1);
  assert.equal(after[0].selected, 0);
  assert.equal(p.run("activeConversation.messages.length"), 40);
});

test("저장할 수 없는 여섯 번째 후보 때문에 기존 다섯 버전을 버리지 않는다", async () => {
  const p = page();
  for (let index = 1; index <= 4; index++) {
    find(p, ".turn-regenerate").click();
    await finish(p.requests.at(-1), `가상 유효 답 ${index}`);
  }
  const originalVersions = savedMessages(p)[0].versions;
  assert.equal(originalVersions.length, 5);
  edit(p, "가상 번호 99999999");
  await finish(p.requests.at(-1), "가상 정리 대상 답");
  assert.deepEqual(savedMessages(p)[0].versions, originalVersions);
  const restored = page(p.values);
  assert.equal(find(restored, ".version-count").textContent, "5/5");
  assert.equal(find(restored, ".reply").textContent, "가상 유효 답 4");
  assert.equal(turn(restored, 1).querySelector(".reply").textContent, "가상 다음 답");
});

// 이어 묻기: 서버는 대화를 기억하지 않으므로 화면이 앞 질문을 함께 보내고, 서버가 이해한 질문을 답 위에 보인다.
const understoodText = "가상 다음 질문을 온전하게 쓴 글";
const sentPrevious = request => JSON.parse(request.options.body).previous_questions;
const understoodLines = (p, index) => turn(p, index).querySelectorAll(".understood").map(node => node.textContent);
function submitQuestion(p, text) {
  p.run(`input.value = ${JSON.stringify(text)}; composer.fire("submit");`);
  return p.requests.at(-1);
}
async function finishUnderstood(request, text, understood_question) {
  const out = stream(request);
  out.emit("meta", { answered: true, citations: [], session_id: "fictional-session", understood_question });
  out.emit("answer", { text });
  out.done();
  await setImmediate();
}

test("새 질문은 앞 질문을 오래된 것부터 셋까지 보내고 답은 보내지 않는다", async () => {
  const p = page();
  const first = submitQuestion(p, "가상 셋째 질문");
  assert.deepEqual(sentPrevious(first), [question, "가상 다음 질문"]);
  assert.equal(first.options.body.includes(answer), false);
  await finish(first, "가상 셋째 답");
  const second = submitQuestion(p, "가상 넷째 질문");
  await finish(second, "가상 넷째 답");
  assert.deepEqual(sentPrevious(second), [question, "가상 다음 질문", "가상 셋째 질문"]);
  assert.deepEqual(sentPrevious(submitQuestion(p, "가상 다섯째 질문")), ["가상 다음 질문", "가상 셋째 질문", "가상 넷째 질문"]);
});

test("학번 같은 긴 번호가 든 앞 질문은 보내지 않는다", () => {
  const messages = [message("question", "가상 번호 99999999 질문"), message("answer", "가상 답"), ...legacy];
  const p = page();
  p.run(`activeConversation.messages = ${JSON.stringify(messages)}`);
  const request = submitQuestion(p, "가상 새 질문");
  assert.deepEqual(sentPrevious(request), [question, "가상 다음 질문"]);
  assert.equal(request.options.body.includes("99999999"), false);
});

test("서버가 이해한 질문을 질문과 답 사이에 한 줄로 보이고, 저장하고, 다음 질문에는 그 글을 보낸다", async () => {
  const p = page();
  const request = submitQuestion(p, "가상 그건요?");
  const out = stream(request);
  out.emit("meta", { answered: true, citations: [], session_id: "fictional-session", understood_question: understoodText });
  await setImmediate();
  // 답이 오기 전에 먼저 보인다.
  assert.deepEqual(understoodLines(p, 2), [`이렇게 이해했어요: ${understoodText}`]);
  out.emit("answer", { text: "가상 이어진 답" });
  out.done();
  await setImmediate();
  const shown = turn(p, 2);
  assert.deepEqual(shown.children.slice(0, 3).map(child => child.className.split(" ")[0]), ["turn-question", "understood", "reply"]);
  assert.deepEqual(understoodLines(p, 2), [`이렇게 이해했어요: ${understoodText}`]);
  assert.equal(savedMessages(p).at(-2).text, "가상 그건요?", "학생이 쓴 질문은 고치지 않는다");
  assert.equal(savedMessages(p).at(-1).understood, understoodText);
  assert.equal(Object.hasOwn(savedMessages(p)[1], "understood"), false);

  const restored = page(p.values);
  assert.deepEqual(understoodLines(restored, 2), [`이렇게 이해했어요: ${understoodText}`]);
  assert.deepEqual([understoodLines(restored, 0), understoodLines(restored, 1)], [[], []]);
  assert.deepEqual(sentPrevious(submitQuestion(p, "가상 또 그건요?")), [question, "가상 다음 질문", understoodText]);
});

test("이해한 질문이 없거나 글이 아니거나 긴 번호가 들어 있으면 줄을 만들지 않는다", async () => {
  for (const value of [undefined, null, 3, "", "  ", "가상 번호 99999999 질문"]) {
    const p = page();
    await finishUnderstood(submitQuestion(p, "가상 그건요?"), "가상 답", value);
    assert.deepEqual(understoodLines(p, 2), [], String(value));
    assert.equal(Object.hasOwn(savedMessages(p).at(-1), "understood"), false, String(value));
  }
});

test("스트림이 끊겨 JSON으로 다시 물으면 앞 줄을 지우고 JSON 답의 이해한 질문을 보인다", async () => {
  const p = page();
  const first = submitQuestion(p, "가상 그건요?");
  const out = stream(first);
  out.emit("meta", { answered: true, citations: [], session_id: "fictional-session", understood_question: "가상 먼저 이해한 글" });
  await setImmediate();
  assert.equal(understoodLines(p, 2).length, 1);
  out.close();
  await setImmediate();
  assert.deepEqual(understoodLines(p, 2), []);
  const again = p.requests.at(-1);
  assert.equal(again.path, "/api/v1/chat");
  assert.equal(again.options.body, first.options.body);
  again.resolve({ ok: true, json: async () => ({ session_id: "fictional-session", answered: true,
    answer: "가상 JSON 답", citations: [], understood_question: understoodText }) });
  await setImmediate();
  assert.deepEqual(understoodLines(p, 2), [`이렇게 이해했어요: ${understoodText}`]);
  assert.equal(savedMessages(p).at(-1).understood, understoodText);
});

test("수정과 다시 답하기는 그 질문보다 앞선 질문만 보낸다", async () => {
  const p = page();
  find(p, ".turn-regenerate", 0).click();
  assert.equal(sentPrevious(p.requests.at(-1)), undefined, "첫 질문에는 앞 질문이 없다");
  await finish(p.requests.at(-1), "가상 새 첫 답");
  find(p, ".turn-regenerate", 1).click();
  assert.deepEqual(sentPrevious(p.requests.at(-1)), [question]);
  await finish(p.requests.at(-1), "가상 새 다음 답");
  edit(p, "가상 고친 다음 질문", 1);
  assert.deepEqual(sentPrevious(p.requests.at(-1)), [question]);
});

test("버전을 넘기면 그 답의 이해한 질문이 함께 바뀐다", async () => {
  const p = page();
  edit(p, "가상 그건요?", 1);
  await finishUnderstood(p.requests.at(-1), "가상 이어진 답", understoodText);
  assert.deepEqual(understoodLines(p, 1), [`이렇게 이해했어요: ${understoodText}`]);
  assert.equal(replyText(p, 1), "가상 이어진 답");
  const arrows = turn(p, 1).querySelectorAll("button").filter(button => /버전/.test(button.getAttribute("aria-label") ?? ""));
  assert.equal(arrows.length, 2);
  arrows[0].click();
  assert.equal(replyText(p, 1), legacy[3].text);
  assert.deepEqual(understoodLines(p, 1), []);
  arrows[1].click();
  assert.deepEqual(understoodLines(p, 1), [`이렇게 이해했어요: ${understoodText}`]);
  assert.deepEqual(understoodLines(page(p.values), 1), [`이렇게 이해했어요: ${understoodText}`]);
});

// --- 관련 공지(related-notices.js). 제목·부서·주소는 모두 지어낸 것이다.
const noticePage = values => page(values, { notices: true });
const fictionalNotice = (number, title = "가상 휴학 신청 안내") => ({
  id: `academic-${number}`, title, url: `https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo=${number}`,
  board: "학사안내", writer: "가상 학사팀", posted_on: "2099-01-04",
});
const storedNotice = number => { const { id, ...rest } = fictionalNotice(number); return rest; };
const noticeList = (...notices) => ({ ok: true, json: async () => ({ status: "ok", fetched_at: "2099-01-01T03:00:00Z", notices }) });
const noticeBlocks = (p, index) => turn(p, index).querySelectorAll("section.related-notices");
const noticeTitles = (p, index) => noticeBlocks(p, index).flatMap(block => block.querySelectorAll("a.notice-link")).map(link => link.children[0].textContent);
const replyParts = (p, index) => find(p, ".reply", index).children.map(child => child.className || child.tagName);
async function answerStream(request, text, { understood_question, citations = [] } = {}) {
  const out = stream(request);
  out.emit("meta", { answered: true, citations, session_id: "fictional-session", understood_question });
  await setImmediate();
  return { out, async end() { out.emit("answer", { text }); out.done(); await setImmediate(); } };
}
const fictionalCitation = { document: "가상 규정", article_path: "제1조", effective_date: "2099-01-01", snippet: "가상 조문", source_url: "https://example.invalid/rule" };

test("이어 묻는 질문은 서버가 이해한 글로 공지를 찾고, 받은 공지를 답 글과 근거 상자 사이에 그리고 저장한다", async () => {
  const p = noticePage();
  const request = submitQuestion(p, "가상 그건요?");
  assert.equal(p.noticeRequests.length, 0, "이해한 글이 오기 전에는 찾지 않는다");
  const answering = await answerStream(request, "가상 이어진 답", { understood_question: understoodText, citations: [fictionalCitation, fictionalCitation] });
  assert.equal(p.noticeRequests.length, 1);
  const [lookup] = p.noticeRequests;
  assert.equal(lookup.options.method, "POST");
  assert.equal(lookup.options.headers["Content-Type"], "application/json");
  // 질문은 본문에만 싣는다. 학생이 쓴 글이 아니라 서버가 이해한 글이고, 대화 번호나 앞 질문은 보내지 않는다.
  assert.deepEqual(JSON.parse(lookup.options.body), { question: understoodText });
  assert.equal(request.options.body.includes("notices"), false, "채팅 요청은 달라지지 않는다");
  lookup.resolve(noticeList(fictionalNotice(11), { ...fictionalNotice(12), url: "https://example.invalid/notice" }));
  await setImmediate();
  assert.equal(noticeBlocks(p, 2).length, 0, "답이 끝나기 전에는 그리지 않는다");
  await answering.end();
  assert.deepEqual(replyParts(p, 2), ["P", "related-notices", "evidence", "evidence"]);
  assert.deepEqual(noticeTitles(p, 2), ["가상 휴학 신청 안내"]);
  const link = noticeBlocks(p, 2)[0].querySelector("a.notice-link");
  assert.equal(link.getAttribute("href"), fictionalNotice(11).url);
  assert.deepEqual([link.target, link.rel], ["_blank", "noopener noreferrer"]);
  assert.equal(noticeBlocks(p, 2)[0].querySelector("p.notice-facts").textContent, "학사안내가상 학사팀2099-01-04");
  // 저장하는 것은 제목·주소·게시판·부서·날짜뿐이고, 학교 공지 주소가 아닌 항목은 버린다.
  assert.deepEqual(savedMessages(p).at(-1).notices, [storedNotice(11)]);
  assert.equal(Object.hasOwn(savedMessages(p)[1], "notices"), false);

  const restored = noticePage(p.values);
  assert.deepEqual(noticeTitles(restored, 2), ["가상 휴학 신청 안내"]);
  assert.deepEqual(turn(restored, 2).children.map(child => child.className.split(" ")[0]).slice(0, 5),
    ["turn-question", "understood", "reply", "reply-author", "related-notices"]);
  assert.deepEqual([noticeBlocks(restored, 0).length, noticeBlocks(restored, 1).length], [0, 0]);
  // 관련 공지 묶음을 받지 못한 화면은 공지 없이 답만 보인다.
  const bare = page(p.values);
  assert.equal(noticeBlocks(bare, 2).length, 0);
  assert.equal(replyText(bare, 2), "가상 이어진 답");
});

test("앞 질문이 없으면 보내자마자 공지를 찾고, 서버가 질문을 고쳐 이해하면 그 글로 다시 찾아 나중 것만 쓴다", async () => {
  // 답만 남은 옛 기록 뒤에 묻는다. 앞 질문이 없으므로 새 질문은 둘째 차례다.
  const fresh = () => noticePage(new Map([[historyKey, JSON.stringify([{ id: "fictional-chat", time: 1, messages: [message("answer", "가상 첫인사")] }])]]));
  const p = fresh();
  const request = submitQuestion(p, "가상 휴학 질문");
  assert.equal(sentPrevious(request), undefined);
  assert.deepEqual(p.noticeRequests.map(lookup => JSON.parse(lookup.options.body)), [{ question: "가상 휴학 질문" }]);
  const answering = await answerStream(request, "가상 답");
  assert.equal(p.noticeRequests.length, 1, "같은 글로는 다시 찾지 않는다");
  p.noticeRequests[0].resolve(noticeList(fictionalNotice(11)));
  await answering.end();
  assert.deepEqual(noticeTitles(p, 1), ["가상 휴학 신청 안내"]);

  const changed = fresh();
  const again = await answerStream(submitQuestion(changed, "가상 휴학 질문"), "가상 답", { understood_question: understoodText });
  assert.deepEqual(changed.noticeRequests.map(lookup => JSON.parse(lookup.options.body).question), ["가상 휴학 질문", understoodText]);
  changed.noticeRequests[1].resolve(noticeList(fictionalNotice(21, "가상 나중 공지")));
  changed.noticeRequests[0].resolve(noticeList(fictionalNotice(22, "가상 먼저 찾은 공지")));
  await again.end();
  assert.deepEqual(noticeTitles(changed, 1), ["가상 나중 공지"]);
  assert.deepEqual(savedMessages(changed).at(-1).notices, [{ ...storedNotice(21), title: "가상 나중 공지" }]);
});

test("공지가 답보다 늦게 오면 답을 먼저 보이고, 받는 대로 근거 상자 앞에 끼워 저장한다", async () => {
  const p = noticePage();
  const answering = await answerStream(submitQuestion(p, "가상 그건요?"), "가상 이어진 답", { citations: [fictionalCitation] });
  await answering.end();
  assert.deepEqual(replyParts(p, 2), ["P", "evidence"]);
  assert.equal(Object.hasOwn(savedMessages(p).at(-1), "notices"), false);
  assert.equal(p.run("activeConversation.pending"), false, "공지를 기다리느라 답을 붙잡지 않는다");
  p.noticeRequests[0].resolve(noticeList(fictionalNotice(11)));
  await setImmediate();
  assert.deepEqual(replyParts(p, 2), ["P", "related-notices", "evidence"]);
  assert.deepEqual(savedMessages(p).at(-1).notices, [storedNotice(11)]);
});

test("공지 요청이 실패하거나 맞는 공지가 없으면 답만 보이고 아무것도 저장하지 않는다", async () => {
  const failures = [
    ["연결 실패", lookup => lookup.reject(new Error("가상 연결 실패"))],
    ["서버 오류", lookup => lookup.resolve({ ok: false, json: async () => ({}) })],
    ["깨진 본문", lookup => lookup.resolve({ ok: true, json: async () => { throw new Error("가상 깨진 본문"); } })],
    ["맞는 공지 없음", lookup => lookup.resolve(noticeList())],
    ["목록 없음", lookup => lookup.resolve({ ok: true, json: async () => ({ status: "unavailable", fetched_at: null, notices: [] }) })],
    ["모르는 상태", lookup => lookup.resolve({ ok: true, json: async () => ({ status: "fresh", notices: [fictionalNotice(11)] }) })],
    ["모양이 다른 목록", lookup => lookup.resolve({ ok: true, json: async () => ({ status: "ok", notices: { 0: fictionalNotice(11) } }) })],
    ["쓸 수 없는 항목뿐", lookup => lookup.resolve(noticeList(null, "가상", { ...fictionalNotice(11), url: "http://www.kumoh.ac.kr/ko/a.do" },
      { ...fictionalNotice(12), posted_on: "어제" }, { ...fictionalNotice(13), title: "  " }))],
  ];
  for (const [name, respond] of failures) {
    for (const early of [true, false]) {
      const p = noticePage();
      const answering = await answerStream(submitQuestion(p, "가상 그건요?"), "가상 이어진 답", { citations: [fictionalCitation] });
      if (early) { respond(p.noticeRequests[0]); await setImmediate(); }
      await answering.end();
      if (!early) { respond(p.noticeRequests[0]); await setImmediate(); }
      assert.deepEqual(replyParts(p, 2), ["P", "evidence"], name);
      assert.equal(find(p, ".reply", 2).children[0].textContent, "가상 이어진 답", name);
      assert.equal(Object.hasOwn(savedMessages(p).at(-1), "notices"), false, name);
      assert.equal(p.run("activeConversation.pending"), false, name);
    }
  }
});

test("공지는 셋까지만 그리고, 학번처럼 보이는 숫자가 든 질문으로는 찾지 않는다", async () => {
  const p = noticePage();
  const answering = await answerStream(submitQuestion(p, "가상 그건요?"), "가상 이어진 답");
  p.noticeRequests[0].resolve(noticeList(...[1, 2, 3, 4, 5].map(number => fictionalNotice(number, `가상 공지 ${number}`))));
  await answering.end();
  assert.deepEqual(noticeTitles(p, 2), ["가상 공지 1", "가상 공지 2", "가상 공지 3"]);
  assert.equal(savedMessages(p).at(-1).notices.length, 3);

  const numbered = noticePage();
  const held = await answerStream(submitQuestion(numbered, "가상 20990002 휴학 질문"), "가상 답");
  await held.end();
  assert.equal(numbered.noticeRequests.length, 0);
});

test("답을 멈추면 공지 요청도 끊고, 늦게 온 공지를 붙이지 않는다", async () => {
  const p = noticePage();
  const request = submitQuestion(p, "가상 그건요?");
  const out = stream(request);
  out.emit("meta", { answered: true, citations: [], session_id: "fictional-session" });
  out.emit("answer", { text: "가상 받다 만 답" });
  await setImmediate();
  const [lookup] = p.noticeRequests;
  assert.equal(lookup.options.signal.aborted, false);
  assert.equal(p.run("stopActiveAnswer()"), true);
  await setImmediate();
  assert.equal(lookup.options.signal.aborted, true);
  lookup.resolve(noticeList(fictionalNotice(11)));
  await setImmediate();
  assert.equal(noticeBlocks(p, 2).length, 0);
  assert.equal(replyText(p, 2), "가상 받다 만 답");
  assert.equal(Object.hasOwn(savedMessages(p).at(-1), "notices"), false);
});

test("질문을 고쳐 물으면 고친 질문으로 공지를 찾아 답과 함께 그리고, 버전을 넘기면 그 답의 공지가 함께 바뀐다", async () => {
  const p = noticePage();
  edit(p, "가상 고친 휴학 질문", 1);
  await finish(p.requests.at(-1), "가상 고친 답");
  assert.deepEqual(p.noticeRequests.map(lookup => JSON.parse(lookup.options.body)), [{ question: "가상 고친 휴학 질문" }]);
  assert.equal(turn(p, 1).dataset.versionState, "pending", "공지를 받을 때까지는 고친 답을 그리지 않는다");
  p.noticeRequests[0].resolve(noticeList(fictionalNotice(11)));
  await setImmediate();
  assert.equal(turn(p, 1).dataset.versionState, undefined);
  assert.equal(replyText(p, 1), "가상 고친 답");
  assert.deepEqual(noticeTitles(p, 1), ["가상 휴학 신청 안내"]);
  const arrows = turn(p, 1).querySelectorAll("button").filter(button => /버전/.test(button.getAttribute("aria-label") ?? ""));
  arrows[0].click();
  assert.equal(replyText(p, 1), legacy[3].text);
  assert.deepEqual(noticeTitles(p, 1), []);
  arrows[1].click();
  assert.deepEqual(noticeTitles(p, 1), ["가상 휴학 신청 안내"]);
  assert.deepEqual(noticeTitles(noticePage(p.values), 1), ["가상 휴학 신청 안내"]);
  assert.deepEqual(savedMessages(p)[2].versions.map(version => version.answer.notices), [undefined, [storedNotice(11)]]);
});

test("고친 질문의 공지를 기다리는 동안 멈추면 버전을 더하지 않는다", async () => {
  const p = noticePage();
  const original = p.raw();
  edit(p, "가상 고친 휴학 질문", 1);
  await finish(p.requests.at(-1), "가상 고친 답");
  assert.equal(p.noticeRequests.length, 1);
  assert.equal(p.run("stopActiveAnswer()"), true);
  p.noticeRequests[0].reject(new DOMException("가상 중단", "AbortError"));
  await setImmediate();
  assert.equal(p.raw(), original);
  assert.equal(replyText(p, 1), legacy[3].text);
  assert.equal(p.run("activeConversation.pending"), false);
});

// --- 보류한 답이 관련 공지를 가리킨다(저장소 소유자 요청, 2026-12-20). 서버 보류 문구도 지어낸 것이다.
const pointerText = {
  ko: "해당 내용은 보유한 규정 문서에서 확인할 수 없습니다. 아래 관련 공지를 먼저 확인해 보시고, 더 필요한 내용은 담당 부서에 문의해 주세요.",
  en: "This information could not be found in the available regulations. Please check the related notices below first, and contact the responsible office if you need more.",
  zh: "现有规章文件中未找到相关内容。请先查看下方的相关公告，如需了解更多，请咨询负责部门。",
  hi: "यह जानकारी उपलब्ध नियमों में नहीं मिली। कृपया पहले नीचे दिए गए संबंधित नोटिस देखें, और ज़्यादा जानकारी के लिए संबंधित कार्यालय से पूछें।",
};
const serverHeld = "가상 보류 문구입니다. 가상 부서에 문의해 주세요.";
// meta는 답함이라고 하고 done이 보류로 뒤집는 흐름이다. text가 null이면 서버가 글을 보내지 않은 보류다.
async function heldStream(request, text = serverHeld, flags = { answered: false }) {
  const out = stream(request);
  out.emit("meta", { answered: true, citations: [fictionalCitation], session_id: "fictional-session" });
  await setImmediate();
  return { async end() { if (text !== null) out.emit("answer", { text, replace: true }); out.done(flags); await setImmediate(); } };
}
const answerText = (p, index) => find(p, ".reply", index).children[0].textContent;

test("보류한 답에 관련 공지가 있으면 보류 문구 대신 아래 공지를 가리키는 글을 보이고, 기록에는 서버 글을 둔다", async () => {
  const p = noticePage();
  const answering = await heldStream(submitQuestion(p, "가상 그건요?"));
  p.noticeRequests[0].resolve(noticeList(fictionalNotice(11)));
  await setImmediate();
  await answering.end();
  // 보류 모양은 그대로이고 근거 상자는 붙지 않는다. 가리키는 글 바로 아래가 공지 칸이다.
  assert.deepEqual(replyParts(p, 2), ["fallback", "related-notices"]);
  assert.equal(answerText(p, 2), pointerText.ko);
  const saved = savedMessages(p).at(-1);
  assert.deepEqual([saved.text, saved.answered, saved.notices], [serverHeld, false, [storedNotice(11)]]);

  const restored = noticePage(p.values);
  assert.deepEqual([find(restored, ".reply", 2).className, replyText(restored, 2)], ["reply fallback", pointerText.ko]);
  assert.deepEqual(noticeTitles(restored, 2), ["가상 휴학 신청 안내"]);
  // 관련 공지 묶음을 받지 못한 화면은 공지 칸을 그리지 못한다. 그때는 서버가 준 글을 그대로 보인다.
  const bare = page(p.values);
  assert.deepEqual([noticeBlocks(bare, 2).length, replyText(bare, 2)], [0, serverHeld]);
});

test("보류한 답보다 공지가 늦게 오면 서버 글을 먼저 보이고, 공지를 받는 대로 가리키는 글로 바꾼다", async () => {
  const p = noticePage();
  const answering = await heldStream(submitQuestion(p, "가상 그건요?"));
  await answering.end();
  assert.deepEqual([replyParts(p, 2), answerText(p, 2)], [["fallback"], serverHeld]);
  assert.equal(p.run("activeConversation.pending"), false, "공지를 기다리느라 답을 붙잡지 않는다");
  p.noticeRequests[0].resolve(noticeList(fictionalNotice(11)));
  await setImmediate();
  assert.deepEqual([replyParts(p, 2), answerText(p, 2)], [["fallback", "related-notices"], pointerText.ko]);
  assert.deepEqual([savedMessages(p).at(-1).text, savedMessages(p).at(-1).notices], [serverHeld, [storedNotice(11)]]);
});

test("보류한 답에 맞는 공지가 없거나 공지 요청이 실패하면 서버가 준 보류 문구가 그대로 남는다", async () => {
  const outcomes = [
    ["맞는 공지 없음", lookup => lookup.resolve(noticeList())],
    ["연결 실패", lookup => lookup.reject(new Error("가상 연결 실패"))],
    ["서버 오류", lookup => lookup.resolve({ ok: false, json: async () => ({}) })],
    ["쓸 수 없는 항목뿐", lookup => lookup.resolve(noticeList({ ...fictionalNotice(11), url: "https://example.invalid/notice" }))],
  ];
  for (const [name, respond] of outcomes) {
    for (const early of [true, false]) {
      const p = noticePage();
      const answering = await heldStream(submitQuestion(p, "가상 그건요?"));
      if (early) { respond(p.noticeRequests[0]); await setImmediate(); }
      await answering.end();
      if (!early) { respond(p.noticeRequests[0]); await setImmediate(); }
      assert.deepEqual([replyParts(p, 2), answerText(p, 2)], [["fallback"], serverHeld], name);
      assert.equal(replyText(noticePage(p.values), 2), serverHeld, name);
    }
  }
  // 학번처럼 보이는 숫자가 든 질문은 공지를 찾지 않으므로 보류 문구도 바뀌지 않는다.
  const numbered = noticePage();
  const held = await heldStream(submitQuestion(numbered, "가상 20990002 기숙사 질문"));
  await held.end();
  assert.equal(numbered.noticeRequests.length, 0);
  assert.equal(numbered.transcript.querySelectorAll(".fallback").at(-1).textContent, serverHeld);
});

test("규정으로 답했거나 안내한 답은 관련 공지가 있어도 글을 바꾸지 않는다", async () => {
  for (const early of [true, false]) {
    const answered = noticePage();
    const answering = await answerStream(submitQuestion(answered, "가상 그건요?"), "가상 이어진 답");
    if (early) { answered.noticeRequests[0].resolve(noticeList(fictionalNotice(11))); await setImmediate(); }
    await answering.end();
    if (!early) { answered.noticeRequests[0].resolve(noticeList(fictionalNotice(11))); await setImmediate(); }
    assert.deepEqual([replyParts(answered, 2), answerText(answered, 2)], [["P", "related-notices"], "가상 이어진 답"]);
    assert.equal(replyText(noticePage(answered.values), 2), "가상 이어진 답");

    const guided = noticePage();
    const guiding = await heldStream(submitQuestion(guided, "가상 그건요?"), "가상 안내 답", { answered: false, guided: true });
    if (early) { guided.noticeRequests[0].resolve(noticeList(fictionalNotice(11))); await setImmediate(); }
    await guiding.end();
    if (!early) { guided.noticeRequests[0].resolve(noticeList(fictionalNotice(11))); await setImmediate(); }
    assert.deepEqual([replyParts(guided, 2), answerText(guided, 2)], [["P", "related-notices"], "가상 안내 답"]);
    const restored = noticePage(guided.values);
    assert.deepEqual([find(restored, ".reply", 2).className, replyText(restored, 2)], ["reply", "가상 안내 답"]);
  }
});

test("서버가 글을 보내지 않은 보류와 다른 언어 화면에서도 공지가 있으면 그 화면 언어로 공지를 가리킨다", async () => {
  const fixed = { ko: "이 질문은 규정에서 근거를 찾지 못했어요.", en: "No basis for this question was found in the regulations.", zh: "在规定中未找到此问题的依据。", hi: "इस सवाल के जवाब का आधार नियमों में नहीं मिला।" };
  for (const lang of ["ko", "en", "zh", "hi"]) {
    const p = noticePage();
    p.run(`applyLang(${JSON.stringify(lang)})`);
    const answering = await heldStream(submitQuestion(p, "가상 그건요?"), null);
    p.noticeRequests[0].resolve(noticeList(fictionalNotice(11)));
    await setImmediate();
    await answering.end();
    assert.equal(answerText(p, 2), pointerText[lang], lang);
    assert.equal(savedMessages(p).at(-1).text, fixed[lang], lang);

    const alone = noticePage();
    alone.run(`applyLang(${JSON.stringify(lang)})`);
    const without = await heldStream(submitQuestion(alone, "가상 그건요?"), null);
    alone.noticeRequests[0].resolve(noticeList());
    await setImmediate();
    await without.end();
    assert.equal(answerText(alone, 2), fixed[lang], lang);
  }
});

test("고쳐 물은 질문의 답이 보류이고 공지가 있으면 그 버전에서만 공지를 가리키는 글을 보인다", async () => {
  const p = noticePage();
  edit(p, "가상 고친 기숙사 질문", 1);
  await finish(p.requests.at(-1), serverHeld, { answered: false });
  p.noticeRequests[0].resolve(noticeList(fictionalNotice(11)));
  await setImmediate();
  assert.deepEqual([find(p, ".reply", 1).className, replyText(p, 1)], ["reply fallback", pointerText.ko]);
  assert.deepEqual(noticeTitles(p, 1), ["가상 휴학 신청 안내"]);
  const arrows = turn(p, 1).querySelectorAll("button").filter(button => /버전/.test(button.getAttribute("aria-label") ?? ""));
  arrows[0].click();
  assert.deepEqual([replyText(p, 1), noticeTitles(p, 1)], [legacy[3].text, []]);
  arrows[1].click();
  assert.equal(replyText(p, 1), pointerText.ko);
  assert.deepEqual(savedMessages(p)[2].versions.map(version => version.answer.text), [legacy[3].text, serverHeld]);

  // 고친 질문에 맞는 공지가 없으면 서버 글이 그대로 보인다.
  const plain = noticePage();
  edit(plain, "가상 고친 기숙사 질문", 1);
  await finish(plain.requests.at(-1), serverHeld, { answered: false });
  plain.noticeRequests[0].resolve(noticeList());
  await setImmediate();
  assert.deepEqual([find(plain, ".reply", 1).className, replyText(plain, 1)], ["reply fallback", serverHeld]);
});
