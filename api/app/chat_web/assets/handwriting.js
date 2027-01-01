// 손글씨 창(저장소 소유자 요청, 2027-01-01). 2026-12-22에 없앤 필기 패드를 작게 새로 만들었다.
// 입력 줄의 손글씨 버튼을 누르면 작은 창이 뜬다. 마우스·손가락·펜으로 쓰고 잠깐 멈추면 글씨를 읽어 창 아래에 보여 주고,
// 「넣기」를 누르면 질문 칸의 커서 자리에 적는다. 보내지는 않는다. 창은 화면을 덮거나 막지 않으며, 머리를 끌면 옮겨 간다.
//
// 획은 SVG 선으로 그린다. 테마가 바뀌어도 색이 저절로 따라온다. 읽을 때만 canvas에 흰 바탕·검은 선으로 옮겨 그려 PNG로 만든다.
// 읽는 일은 서버가 한다(POST /api/v1/handwriting). 서버는 그림과 글을 저장하지 않는다.
// chat.js 다음에 불린다. 질문 칸(textarea)에는 처리기도 덮개도 붙이지 않아 태블릿 펜 글씨가 그대로 들어간다.
(() => {
  "use strict";
  const doc = document, row = doc.querySelector(".composer-row"), screen = doc.querySelector("#main-screen");
  if (!row || !screen || !doc.body || typeof window.PointerEvent !== "function" || typeof doc.createElementNS !== "function") return;

  // 손을 멈춘 뒤 읽기까지 기다리는 시간과, 서버를 기다리는 한도(서버는 15초에 끊는다).
  const restMs = 1200, waitMs = 20_000;
  // 창과 화면 가장자리·입력 줄 사이의 간격, 창 너비, 종이 높이의 처음 값과 가장 낮은 값.
  const edge = 8, gap = 8, wide = 480, paperHeight = 172, paperLeast = 56;
  // 보내는 그림: 글씨 둘레 여백, 선 굵기, 가장 긴 변.
  const margin = 20, line = 3.4, longest = 1024;
  const svgNs = "http://www.w3.org/2000/svg";
  const make = (tag, className, id) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (id) node.id = id;
    return node;
  };
  const drawing = (...paths) => {
    const svg = doc.createElementNS(svgNs, "svg");
    for (const [name, value] of [["viewBox", "0 0 24 24"], ["width", "22"], ["height", "22"], ["aria-hidden", "true"], ["focusable", "false"]]) svg.setAttribute(name, value);
    for (const d of paths) {
      const path = doc.createElementNS(svgNs, "path");
      path.setAttribute("d", d);
      svg.append(path);
    }
    return svg;
  };
  const key = (className, id, ...paths) => {
    const button = make("button", className, id);
    button.type = "button";
    button.append(drawing(...paths));
    return button;
  };

  // 펜과 그 아래의 흘림 선. 펜만 그리면 「수정」으로 보인다.
  const button = key("attach-button", "handwriting-button", "m9.5 13.5.8-3.2 7.4-7.1a1.7 1.7 0 0 1 2.4 2.4l-7.4 7.1Z", "M3.5 19.2c1.6-2.6 3.3-3.4 3.7-2.2.4 1.3-1.5 3.2-.2 3.4 1.6.2 2.4-2.6 4-2.5 1.3.1.4 2 1.8 2 1.6 0 1.9-1.3 3.3-1.3 1.2 0 1.5.9 4.4.6");
  button.setAttribute("aria-haspopup", "dialog");
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", "handwriting");
  const photo = row.querySelector("#photo-attach");
  row.insertBefore(button, photo ? photo.nextSibling : row.firstChild);

  const pad = make("section", "hand", "handwriting"), face = make("div", "hand-face"), head = make("div", "hand-head"), title = make("h2", "hand-title", "handwriting-title");
  const undo = key("hand-tool", "handwriting-undo", "M8.5 5 4.5 9l4 4", "M5 9h8.5a5 5 0 0 1 0 10H9");
  const wipe = key("hand-tool", "handwriting-clear", "M4.5 7h15M9.5 7V4.5h5V7", "m6.5 7 1 12.5h9l1-12.5M10.3 10.5v5.5M13.7 10.5v5.5");
  const shut = key("hand-tool hand-close", "handwriting-close", "m6 6 12 12M18 6 6 18");
  const paper = make("div", "hand-paper", "handwriting-paper"), ink = doc.createElementNS(svgNs, "svg");
  const foot = make("div", "hand-foot"), read = make("p", "hand-read", "handwriting-read"), put = make("button", "hand-put", "handwriting-put");
  pad.hidden = true;
  pad.tabIndex = -1;
  pad.setAttribute("role", "dialog");
  pad.setAttribute("aria-labelledby", title.id);
  ink.setAttribute("class", "hand-ink");
  ink.setAttribute("aria-hidden", "true");
  read.setAttribute("role", "status");
  put.type = "button";
  head.append(title, undo, wipe, shut);
  paper.append(ink);
  foot.append(read, put);
  face.append(head, paper, foot);
  pad.append(make("div", "hand-shade"), face);
  doc.body.append(pad);

  // strokes는 획마다의 점과 선이다. text는 지금 글씨를 읽은 글이고, 글씨가 바뀌면 null이 된다. asking은 읽는 중인 요청이다.
  // drawn은 지금 글씨를 쓴 종이의 크기, shrink는 종이가 그보다 작아졌을 때 글씨를 줄여 보이는 비율이다.
  let open = false, strokes = [], drawingNow = null, text = null, note = null, asking = null, timer = 0, putAfter = false, moved = null, penSeen = false, drawn = null, shrink = 1;

  // ── 쓰기 ──
  const spot = event => {
    const box = ink.getBoundingClientRect();
    return [Math.round((event.clientX - box.left) / shrink * 10) / 10, Math.round((event.clientY - box.top) / shrink * 10) / 10];
  };
  // 점과 점의 가운데를 지나는 곡선. 점 하나는 둥근 점으로 찍힌다.
  function curve(points) {
    const [x, y] = points[0];
    if (points.length === 1) return `M${x} ${y}h.01`;
    let d = `M${x} ${y}`;
    for (let i = 1; i < points.length - 1; i++) d += `Q${points[i][0]} ${points[i][1]} ${(points[i][0] + points[i + 1][0]) / 2} ${(points[i][1] + points[i + 1][1]) / 2}`;
    const [endX, endY] = points.at(-1);
    return `${d}L${endX} ${endY}`;
  }
  // 글씨가 바뀔 때마다 부른다. 앞의 글씨를 읽던 요청과 읽은 글은 버린다.
  function changed() {
    clearTimeout(timer);
    asking?.abort();
    asking = null;
    text = note = null;
    putAfter = false;
    if (open && strokes.length && !drawingNow) timer = setTimeout(ask, restMs);
    show();
  }
  paper.addEventListener("pointerdown", event => {
    if (event.pointerType === "pen") {
      penSeen = true;
      // 펜보다 먼저 닿은 손바닥이 획을 긋고 있었으면 그 획을 버리고 펜으로 쓴다.
      if (drawingNow?.type === "touch") drop(1);
    }
    // 펜을 쓰는 동안 닿은 손바닥, 두 번째 손가락, 마우스 오른쪽 버튼은 획이 아니다.
    if (drawingNow || !event.isPrimary || event.button !== 0 || (penSeen && event.pointerType === "touch")) return;
    event.preventDefault();
    paper.setPointerCapture?.(event.pointerId);
    // 마우스로 쓸 때는 초점을 창에 둔다. 쓰고 나서 Enter를 누르면 넣기이고, Tab은 창의 버튼으로 간다.
    if (!coarse()) pad.focus({ preventScroll: true });
    if (!strokes.length) drawn = null;
    fit();
    // 줄여 보이는 동안 쓰면 그만큼 넓은 종이에 쓰는 셈이다. 소수점까지 fit과 같은 값으로 잰다. 올림한 clientWidth를 쓰면 획마다 앞 글씨가 조금씩 줄어든다.
    const sheet = ink.getBoundingClientRect();
    if (drawn) drawn = { width: Math.max(drawn.width, sheet.width / shrink), height: Math.max(drawn.height, sheet.height / shrink) };
    const path = doc.createElementNS(svgNs, "path"), points = [spot(event)];
    path.setAttribute("d", curve(points));
    ink.append(path);
    drawingNow = { id: event.pointerId, type: event.pointerType, points, path };
    strokes.push(drawingNow);
    changed();
  });
  paper.addEventListener("pointermove", event => {
    if (event.pointerId !== drawingNow?.id) return;
    const { points, path } = drawingNow, between = event.getCoalescedEvents?.() ?? [];
    for (const each of between.length ? between : [event]) {
      const point = spot(each), last = points.at(-1);
      if (Math.hypot(point[0] - last[0], point[1] - last[1]) >= 1) points.push(point);
    }
    path.setAttribute("d", curve(points));
  });
  const lift = event => {
    if (event.pointerId !== drawingNow?.id) return;
    drawingNow = null;
    changed();
  };
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) paper.addEventListener(type, lift);
  function drop(count) {
    drawingNow = null;
    for (const stroke of strokes.splice(-count, count)) stroke.path.remove();
    // 버튼이 잠기면 초점이 사라진다. 창 안에 남긴다.
    if (!strokes.length && pad.contains(doc.activeElement)) pad.focus({ preventScroll: true });
    changed();
  }
  undo.addEventListener("click", () => drop(1));
  wipe.addEventListener("click", () => drop(strokes.length));

  // 종이가 글씨를 쓴 때보다 작아지면(자판이 올라왔거나 휴대전화를 돌렸다) 글씨를 줄여 모두 보이게 한다. 보내는 그림은 달라지지 않는다.
  function fit() {
    const { width, height } = ink.getBoundingClientRect();
    if (!width || !height || drawingNow) return;
    drawn = { width: Math.max(width, drawn?.width ?? 0), height: Math.max(height, drawn?.height ?? 0) };
    shrink = strokes.length ? Math.min(1, width / drawn.width, height / drawn.height) : 1;
    ink.setAttribute("viewBox", `0 0 ${width / shrink} ${height / shrink}`);
  }

  // ── 읽기 ──
  // 글씨가 있는 자리만 잘라 흰 바탕에 검은 선으로 그린다. 종이 색과 테마는 그림에 들어가지 않는다.
  function picture() {
    const all = strokes.flatMap(stroke => stroke.points), xs = all.map(point => point[0]), ys = all.map(point => point[1]);
    const least = list => list.reduce((a, b) => Math.min(a, b)), most = list => list.reduce((a, b) => Math.max(a, b));
    const left = least(xs) - margin, top = least(ys) - margin, width = most(xs) + margin - left, height = most(ys) + margin - top;
    const scale = Math.min(2, longest / Math.max(width, height)), canvas = make("canvas");
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    const pen = canvas.getContext("2d");
    pen.fillStyle = "white";
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.setTransform(scale, 0, 0, scale, -left * scale, -top * scale);
    pen.lineWidth = line;
    pen.lineCap = pen.lineJoin = "round";
    for (const stroke of strokes) pen.stroke(new Path2D(curve(stroke.points)));
    return new Promise((resolve, reject) => canvas.toBlob(blob => (blob ? resolve(blob) : reject(new Error("no picture"))), "image/png"));
  }
  const failed = "지금은 글씨를 읽을 수 없어요", unreadable = "글씨를 알아보지 못했어요";
  async function ask() {
    clearTimeout(timer);
    if (asking || text !== null || !strokes.length || drawingNow) return;
    const turn = asking = new AbortController(), limit = setTimeout(() => turn.abort(), waitMs);
    note = null;
    show();
    let answer = null, problem = failed;
    try {
      const form = new FormData(), lang = uiLang;
      form.append("image", await picture(), "handwriting.png");
      form.append("lang", lang);
      const response = await fetch("/api/v1/handwriting", { method: "POST", headers: { Accept: "application/json" }, body: form, signal: turn.signal });
      if (response.ok) {
        const value = (await response.json())?.text;
        // 줄을 바꿔 쓴 글은 한 줄로 잇는다. 중국어는 띄어 쓰지 않는다.
        if (typeof value === "string") answer = value.trim().replace(/\s*\n\s*/g, lang === "zh" ? "" : " ");
      } else if (response.status === 422) problem = unreadable;
    } catch { /* 받지 못했거나 시간이 지났다. 아래에서 알린다. */ }
    clearTimeout(limit);
    // 그사이 글씨를 더 쓰거나 지웠으면 이 답은 버린다.
    if (asking !== turn) return;
    asking = null;
    if (answer) text = answer; else note = problem;
    const wanted = putAfter;
    putAfter = false;
    show();
    if (wanted && text) insert();
  }

  // ── 질문 칸에 적기 ──
  function insert() {
    const from = input.selectionStart ?? input.value.length, to = input.selectionEnd ?? from;
    const spaced = uiLang !== "zh" && from > 0 && !/\s/.test(input.value[from - 1]) ? " " : "";
    input.setRangeText(spaced + text, from, to, "end");
    updateSend();
    drop(strokes.length);
    // 손가락으로 쓰는 화면에서 질문 칸에 초점을 주면 자판이 올라와 창을 가린다.
    if (!coarse()) input.focus({ preventScroll: true });
  }
  pad.addEventListener("keydown", event => { if (event.key === "Enter" && event.target === pad && !event.repeat && strokes.length) { event.preventDefault(); put.click(); } });
  put.addEventListener("click", () => {
    if (text) { insert(); return; }
    putAfter = true;
    note = null;
    if (asking) show(); else void ask();
  });

  // ── 보이기 ──
  const coarse = () => Boolean(window.matchMedia?.("(pointer: coarse)").matches);
  function show() {
    undo.disabled = wipe.disabled = put.disabled = !strokes.length;
    put.toggleAttribute("data-ready", Boolean(text));
    put.setAttribute("aria-busy", String(putAfter));
    const waiting = Boolean(asking) || putAfter;
    read.toggleAttribute("data-waiting", waiting);
    read.dataset.kind = text ? "text" : "note";
    const words = text ?? (waiting ? t("읽는 중…") : note ? t(note) : "");
    if (waiting) {
      const marks = make("span", "hand-wait");
      marks.setAttribute("aria-hidden", "true");
      marks.append(make("i"), make("i"), make("i"));
      read.replaceChildren(marks, words);
    } else if (read.textContent !== words || read.firstElementChild) read.textContent = words;
  }
  function label() {
    title.textContent = t("손글씨");
    put.textContent = t("넣기");
    for (const [node, name] of [[button, "손글씨로 쓰기"], [undo, "한 획 지우기"], [wipe, "모두 지우기"], [shut, "닫기"]]) node.setAttribute("aria-label", t(name));
    show();
  }

  // ── 창 자리 ──
  // 지금 보이는 칸. 자판이 올라왔으면 남은 칸(visualViewport)을 쓴다. 두 손가락으로 확대한 화면은 원래 칸을 쓴다. 확대한 만큼 창이 좁아지면 닫기 버튼이 잘린다.
  function viewport() {
    const view = window.visualViewport;
    return view?.width > 0 && view.height > 0 && !(view.scale > 1.01) ? { left: view.offsetLeft, top: view.offsetTop, width: view.width, height: view.height } : { left: 0, top: 0, width: window.innerWidth, height: window.innerHeight };
  }
  // 줄 아래에서 창이 비켜야 할 끝. 고른 사진을 빼는 버튼이나 알림이 줄 아래에 있으면 그 아래다.
  const meta = doc.querySelector(".composer-meta");
  const under = anchor => { const box = meta?.getBoundingClientRect(); return box?.height > 0 ? Math.max(anchor.bottom, box.bottom) : anchor.bottom; };
  // 입력 줄에 왼쪽을 맞춘다. 채팅 화면에서는 들어가면 줄 위에, 첫 화면에서는 들어가면 줄 아래에, 아니면 위아래 가운데 넓은 쪽에 연다.
  // 종이의 왼쪽 끝은 줄의 첫 버튼과 같은 선이고, 창이 줄만큼 넓은 화면에서는 오른쪽 끝도 마지막 버튼과 같다. 자리가 낮으면 종이를 줄인다. 화면을 굴려 입력 줄이 화면 밖으로 나가면 창도 따라 나간다(지도를 가리지 않는다).
  // 끌어서 옮긴 창은 그 자리에 둔다. 창이 줄을 덮었으면 true를 돌려준다.
  function settle() {
    const anchor = row.getBoundingClientRect(), view = viewport(), width = Math.min(wide, view.width - 2 * edge, Math.max(anchor.width, 280));
    const bottom = under(anchor), above = anchor.top - view.top - gap - edge, below = view.top + view.height - bottom - gap - edge;
    const first = (row.firstElementChild ?? button).getBoundingClientRect(), frame = head.offsetHeight + foot.offsetHeight + 6;
    const chatting = doc.body.getAttribute("data-view") === "chat" && above >= frame + paperLeast, room = moved ? view.height - 2 * edge : chatting ? above : Math.max(above, below);
    pad.style.setProperty("--hand-inset", `${Math.max(4, first.left - anchor.left - 1.5)}px`);
    pad.style.setProperty("--hand-width", `${Math.floor(width)}px`);
    pad.style.setProperty("--hand-paper", `${Math.round(Math.max(paperLeast, Math.min(paperHeight, room - frame)))}px`);
    const height = pad.offsetHeight, up = chatting || (below < height && below < above);
    const x = moved ? moved.x : anchor.left, y = moved ? moved.y : up ? anchor.top - gap - height : bottom + gap;
    const away = !moved && (anchor.bottom <= view.top || anchor.top >= view.top + view.height);
    pad.style.setProperty("--hand-x", `${Math.round(Math.max(view.left + edge, Math.min(x, view.left + view.width - width - edge)))}px`);
    pad.style.setProperty("--hand-y", `${Math.round(away ? y : Math.max(view.top + edge, Math.min(y, view.top + view.height - height - edge)))}px`);
    fit();
    cover(moved || !up ? 0 : height + gap);
    const box = pad.getBoundingClientRect();
    return !away && box.bottom > anchor.top && box.top < bottom && box.right > anchor.left && box.left < anchor.right;
  }
  function place(clear) {
    if (!open) return;
    // 창을 열거나 입력 줄이 커진 때, 첫 화면의 위아래 어디에도 다 들어가지 않으면 모자란 만큼 화면을 굴려 줄 아래에 자리를 만든다. 옆으로 돌린 휴대전화에서 필요하다.
    if (clear === true && !moved && doc.body.getAttribute("data-view") !== "chat") {
      const anchor = row.getBoundingClientRect(), view = viewport(), full = head.offsetHeight + foot.offsetHeight + 6 + paperHeight + gap + edge;
      const lack = under(anchor) + full - view.top - view.height;
      if (lack > 0 && anchor.top - view.top < full) window.scrollBy(0, Math.max(0, Math.min(lack, anchor.top - view.top - edge)));
    }
    // 질문 칸에 글을 치는데 자판이 올라와 창 놓을 자리가 없으면 창을 닫는다. 글씨는 남는다.
    if (settle() && doc.activeElement === input && !grab && (!moved || coarse())) closePad();
  }
  // 대화의 끝을 보고 있었으면 창 위로 올려 준다. 답이 만들어지는 중이면 chat.js가 따라가므로 두고 본다.
  // chat.js는 자기가 맞춘 자리(followedScrollTop)와 지금 자리가 다르면 학생이 굴린 것으로 보고 따라가기를 멈춘다. 비운 높이가 바뀌어 옮겨진 자리는 학생이 굴린 것이 아니므로 그 값도 맞춘다.
  function cover(size) {
    if ((transcript.style.getPropertyValue("--hand-cover") || "0px") === `${size}px`) return;
    const from = transcript.scrollTop, atEnd = transcript.scrollHeight - transcript.clientHeight - from < 2;
    const followed = followedScrollTop !== null && Math.abs(from - followedScrollTop) <= 2;
    transcript.style.setProperty("--hand-cover", `${size}px`);
    if (size && atEnd && !activeConversation?.pending) transcript.scrollTop = transcript.scrollHeight;
    if (followed) followedScrollTop = transcript.scrollTop;
  }
  let grab = null;
  head.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0 || event.target.closest?.("button")) return;
    const box = pad.getBoundingClientRect();
    grab = { id: event.pointerId, x: event.clientX - box.left, y: event.clientY - box.top };
    head.setPointerCapture?.(event.pointerId);
    pad.toggleAttribute("data-moving", true);
  });
  head.addEventListener("pointermove", event => {
    if (event.pointerId !== grab?.id) return;
    moved = { x: event.clientX - grab.x, y: event.clientY - grab.y };
    place();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) head.addEventListener(type, event => {
    if (event.pointerId !== grab?.id) return;
    grab = null;
    pad.removeAttribute("data-moving");
  });
  window.addEventListener("resize", place);
  window.visualViewport?.addEventListener("resize", place);
  window.visualViewport?.addEventListener("scroll", place);
  doc.addEventListener("scroll", place, true);
  // 질문이 길어져 입력 줄이 커지거나 고른 사진의 버튼이 줄 아래에 생기면 자리를 다시 잡는다.
  const form = doc.querySelector("#composer");
  if (typeof ResizeObserver === "function") {
    const grown = new ResizeObserver(() => place(true));
    for (const node of [row, meta, form]) if (node) grown.observe(node);
  }

  // ── 열고 닫기 ──
  const drawerOpened = () => doc.body.getAttribute("data-conversation-drawer") === "open";
  function openPad(byKey) {
    if (open || drawerOpened()) return;
    open = true;
    moved = null;
    penSeen = false;
    pad.hidden = false;
    button.setAttribute("aria-expanded", "true");
    if (coarse()) input.blur();
    show();
    place(true);
    if (byKey) pad.focus({ preventScroll: true });
    if (strokes.length && text === null) timer = setTimeout(ask, restMs);
  }
  // 닫아도 쓰던 글씨는 남겨 다시 열면 이어 쓴다. forget이면 지운다.
  function closePad(forget = false) {
    drawingNow = null;
    if (forget) drop(strokes.length); else { clearTimeout(timer); asking?.abort(); asking = null; putAfter = false; }
    if (!open) return;
    open = false;
    if (pad.contains(doc.activeElement)) button.focus({ preventScroll: true });
    pad.hidden = true;
    cover(0);
    button.setAttribute("aria-expanded", "false");
  }
  button.addEventListener("click", event => (open ? closePad() : openPad(event.detail === 0)));
  shut.addEventListener("click", () => closePad());
  // 메뉴·서랍·확인 창이 먼저 닫히고, 그것들이 쓰지 않은 Esc만 창을 닫는다.
  doc.addEventListener("keydown", event => { if (open && event.key === "Escape" && !event.defaultPrevented && !event.isComposing) { event.preventDefault(); closePad(); } });
  // 질문을 보냈거나, 새 대화를 열었거나, 학생이 바뀌었으면 글씨도 지운다.
  // chat.js는 받아들인 질문과 사진만 칸에서 비운다. 보내지지 않은 질문이면 글씨도 창도 그대로 둔다.
  let sending = false;
  form?.addEventListener("submit", () => { sending = Boolean(input.value.trim() || photoFile.files?.length); }, true);
  form?.addEventListener("submit", () => { if (sending && !input.value.trim() && !photoFile.files?.length) closePad(true); });
  onNewConversation(() => closePad(true));
  // 화면 언어만 바꿔도 불린다(이름표를 새로 받는다). 학생이 그대로면 글씨를 남긴다.
  let who = selectedStudent?.id;
  onStudentChange(() => { if (selectedStudent?.id !== who) { who = selectedStudent?.id; closePad(true); } });
  for (const other of ["#question-picks-button", "#guide-button"]) doc.querySelector(other)?.addEventListener("click", () => closePad());
  // 화면 바뀜, 대화 목록 서랍, 학적 정보 판, 기능 카드.
  // 판과 카드는 열릴 때만 닫는다(새로 붙은 속성은 앞의 값이 null이다). 넓은 화면에서는 학적 정보 판 옆에 창을 띄워 두고 판만 닫을 수 있다.
  new MutationObserver(changes => { if (changes.some(({ attributeName, oldValue }) => attributeName === "data-view" || oldValue === null)) closePad(); })
    .observe(doc.body, { attributes: true, attributeOldValue: true, attributeFilter: ["data-view", "data-conversation-drawer", "data-student-panel", "data-feature-direction"] });
  new MutationObserver(() => { if (screen.hidden) closePad(true); }).observe(screen, { attributes: true, attributeFilter: ["hidden"] });
  onLangChange(() => { label(); place(); });
  label();
})();
