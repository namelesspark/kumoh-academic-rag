// 학생 기록 화면의 검사(student_record.test.mjs, student_panel.test.mjs)가 함께 쓰는 가짜 화면. 이 파일에는 검사가 없다.
// 브라우저가 하는 일 가운데 두 화면이 기대는 것만 흉내 낸다.
// - 요소: 글, 자식, 속성, class, dataset, style의 CSS 변수. 서버 글을 HTML로 넣는 길(innerHTML)을 쓰면 바로 실패한다.
// - 초점: 숨었거나 막힌(inert) 요소는 초점을 받지 않고, 초점을 가진 요소가 사라지거나 숨으면 초점은 body로 떨어진다.
// - 신호: 문서의 캡처 처리기가 먼저 받고 누른 곳에서 위로 올라간다. pointerenter·pointerleave·focus·blur는 올라가지 않는다.
// - 시간: setTimeout은 tick()을 부를 때, 속성 변화 감시와 requestAnimationFrame은 flush()를 부를 때 움직인다.
const QUIET = new Set(["pointerenter", "pointerleave", "focus", "blur"]);

export function fakePage({ width = 1440, height = 900, reduced = false } = {}) {
  const state = { active: null, now: 0 };
  const timers = new Map(), frames = [], observers = [], windowListeners = [], documentListeners = [];
  let nextId = 0;

  const changed = (target, name) => {
    for (const each of observers) if (each.watching.some(watch => watch.target === target && (!watch.names || watch.names.includes(name)))) each.waiting = true;
  };
  const data = node => new Proxy({}, {
    get: (_, key) => node.getAttribute(`data-${String(key).replace(/[A-Z]/g, letter => `-${letter.toLowerCase()}`)}`) ?? undefined,
    set: (_, key, value) => { node.setAttribute(`data-${String(key).replace(/[A-Z]/g, letter => `-${letter.toLowerCase()}`)}`, value); return true; },
  });

  class El {
    constructor(tag, ns = null) {
      Object.assign(this, { tagName: tag, namespace: ns, children: [], parent: null, attributes: new Map(), listeners: [], rect: null, scrollTop: 0, scrolls: 0, clicks: 0, value: "" });
      this.dataset = data(this);
      const values = new Map();
      this.style = { values, setProperty: (name, value) => values.set(name, String(value)), getPropertyValue: name => values.get(name) ?? "", removeProperty: name => values.delete(name) };
      this.classList = {
        contains: name => this.className.split(/\s+/).includes(name),
        toggle: (name, on) => { const names = new Set(this.className.split(/\s+/).filter(Boolean)); if (on ?? !names.has(name)) names.add(name); else names.delete(name); this.className = [...names].join(" "); },
        add: name => this.classList.toggle(name, true), remove: name => this.classList.toggle(name, false),
      };
    }
    set innerHTML(_) { throw new Error("innerHTML must not be used"); }
    set outerHTML(_) { throw new Error("outerHTML must not be used"); }
    insertAdjacentHTML() { throw new Error("insertAdjacentHTML must not be used"); }
    get className() { return this.getAttribute("class") ?? ""; }
    set className(value) { this.setAttribute("class", value); }
    get id() { return this.getAttribute("id") ?? ""; }
    set id(value) { this.setAttribute("id", value); }
    get hidden() { return this.attributes.has("hidden"); }
    set hidden(value) { this.flag("hidden", value); }
    get inert() { return this.attributes.has("inert"); }
    set inert(value) { this.flag("inert", value); }
    get open() { return this.attributes.has("open"); }
    set open(value) { this.flag("open", value); }
    flag(name, value) { if (value) this.setAttribute(name, ""); else this.removeAttribute(name); if (value) settle(); }
    get tabIndex() { return Number(this.getAttribute("tabindex") ?? (["button", "a", "input", "textarea", "summary"].includes(this.tagName) ? 0 : -1)); }
    set tabIndex(value) { this.setAttribute("tabindex", value); }
    get textContent() { return this.children.map(child => (child instanceof El ? child.textContent : child)).join(""); }
    set textContent(value) { this.replaceChildren(...(String(value) ? [String(value)] : [])); }
    get offsetWidth() { return this.getBoundingClientRect().width; }
    get clientWidth() { return this.getBoundingClientRect().width; }
    get isConnected() { for (let node = this; node; node = node.parent) if (node === html) return true; return false; }
    get reachable() { for (let node = this; node; node = node.parent) if (node.hidden || node.inert) return false; return this.isConnected; }
    append(...nodes) { for (const node of nodes) this.insertBefore(node, null); }
    insertBefore(node, before) {
      if (node instanceof El) { node.remove(); node.parent = this; }
      const at = before ? this.children.indexOf(before) : this.children.length;
      this.children.splice(at < 0 ? this.children.length : at, 0, node instanceof El ? node : String(node));
    }
    replaceChildren(...nodes) {
      for (const child of this.children) if (child instanceof El) child.parent = null;
      this.children = [];
      this.append(...nodes);
      settle();
    }
    remove() {
      if (!this.parent) return;
      this.parent.children = this.parent.children.filter(child => child !== this);
      this.parent = null;
      settle();
    }
    setAttribute(name, value) { this.attributes.set(name, String(value)); changed(this, name); }
    getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
    hasAttribute(name) { return this.attributes.has(name); }
    removeAttribute(name) { if (this.attributes.delete(name)) changed(this, name); }
    addEventListener(type, listener, capture) { this.listeners.push({ type, listener, capture: capture === true }); }
    contains(node) { for (let each = node; each; each = each.parent) if (each === this) return true; return false; }
    all() { return this.children.flatMap(child => (child instanceof El ? [child, ...child.all()] : [])); }
    querySelectorAll(selector) { return this.all().filter(node => matches(node, selector)); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
    cloneNode() {
      const copy = new El(this.tagName, this.namespace);
      for (const [name, value] of this.attributes) copy.setAttribute(name, value);
      copy.append(...this.children.map(child => (child instanceof El ? child.cloneNode() : child)));
      return copy;
    }
    focus() {
      if (!this.reachable || state.active === this) return;
      const before = state.active;
      state.active = this;
      if (before) send(before, "blur");
      send(this, "focus");
    }
    scrollIntoView() { this.scrolls++; }
    click() { this.clicks++; send(this, "click"); }
    getBoundingClientRect() {
      const box = (typeof this.rect === "function" ? this.rect() : this.rect) ?? { left: 0, top: 0, width: 0, height: 0 };
      return { ...box, right: box.left + box.width, bottom: box.top + box.height };
    }
  }
  // 초점을 가진 요소가 사라지거나 숨거나 막히면 브라우저처럼 초점이 body로 떨어진다.
  function settle() { if (state.active && !state.active.reachable) state.active = null; }

  // 이름 하나(#id, .class, tag, [attr])를 이어 붙인 것과, 그 사이의 빈칸·「>」만 안다.
  function matches(node, selector) {
    return selector.split(",").some(part => {
      const steps = part.trim().replace(/\s*>\s*/g, " > ").split(/\s+/);
      const fits = (each, text) => (text.match(/[#.]?[\w-]+|\[[^\]]+\]/g) ?? []).every(name => (name[0] === "#" ? each.id === name.slice(1)
        : name[0] === "." ? each.classList.contains(name.slice(1))
          : name[0] === "[" ? (([key, value]) => (value === undefined ? each.hasAttribute(key) : each.getAttribute(key) === value.replace(/"/g, "")))(name.slice(1, -1).split("="))
            : each.tagName === name));
      const climb = (each, index) => {
        if (index < 0) return true;
        if (steps[index] === ">") return Boolean(each.parent) && fits(each.parent, steps[index - 1]) && climb(each.parent, index - 2);
        for (let up = each.parent; up; up = up.parent) if (fits(up, steps[index]) && climb(up, index - 1)) return true;
        return false;
      };
      return fits(node, steps.at(-1)) && climb(node, steps.length - 2);
    });
  }
  function send(target, type, values = {}) {
    const event = { type, target, defaultPrevented: false, stopped: false, repeat: false,
      preventDefault() { event.defaultPrevented = true; }, stopPropagation() { event.stopped = true; }, ...values };
    const call = (list, capture) => { for (const each of [...list]) if (each.type === type && each.capture === capture) each.listener(event); };
    call(documentListeners, true);
    const path = [];
    for (let node = target; node instanceof El; node = node.parent) path.push(node);
    for (const node of [...path].reverse()) { if (event.stopped) return event; call(node.listeners, true); }
    for (const node of QUIET.has(type) ? path.slice(0, 1) : path) { if (event.stopped) return event; call(node.listeners, false); }
    if (!QUIET.has(type) && !event.stopped) call(documentListeners, false);
    return event;
  }

  const html = new El("html"), body = new El("body");
  html.append(body);
  const document = {
    documentElement: html, body,
    get activeElement() { return state.active ?? body; },
    createElement: tag => new El(tag), createElementNS: (ns, tag) => new El(tag, ns),
    querySelector: selector => html.querySelector(selector), querySelectorAll: selector => html.querySelectorAll(selector),
    addEventListener: (type, listener, capture) => documentListeners.push({ type, listener, capture: capture === true }),
  };
  const window = {
    innerWidth: width, innerHeight: height,
    matchMedia: query => ({ matches: query.includes("prefers-reduced-motion") ? reduced : window.innerWidth <= Number(/max-width: (\d+)px/.exec(query)?.[1] ?? -1) }),
    addEventListener: (type, listener) => windowListeners.push({ type, listener }),
  };
  class MutationObserver {
    constructor(callback) { Object.assign(this, { callback, watching: [], waiting: false }); observers.push(this); }
    observe(target, options = {}) { this.watching.push({ target, names: options.attributeFilter ?? null }); }
    disconnect() { this.watching = []; this.waiting = false; }
  }
  return {
    El, document, window, body, MutationObserver, send,
    globals: {
      document, window, MutationObserver, URL,
      setTimeout: (callback, delay) => { timers.set(++nextId, { callback, at: state.now + delay }); return nextId; },
      clearTimeout: id => timers.delete(id),
      requestAnimationFrame: callback => { frames.push(callback); return frames.length; },
    },
    make: (tag, values = {}, ...children) => {
      const node = new El(tag);
      for (const [name, value] of Object.entries(values)) node[name] = value;
      node.append(...children);
      return node;
    },
    // 화면이 다시 그려질 때 일어나는 일: 모아 둔 속성 변화를 알리고 다음 장면에 하기로 한 일을 한다.
    flush() {
      for (const each of observers) if (each.waiting) { each.waiting = false; each.callback([]); }
      for (const callback of frames.splice(0)) callback(state.now);
    },
    tick(ms) {
      state.now += ms;
      for (const [id, timer] of [...timers]) if (timer.at <= state.now) { timers.delete(id); timer.callback(); }
    },
    resize(nextWidth, nextHeight = window.innerHeight) {
      Object.assign(window, { innerWidth: nextWidth, innerHeight: nextHeight });
      for (const each of windowListeners) if (each.type === "resize") each.listener({ type: "resize" });
    },
    emit(type) { for (const each of windowListeners) if (each.type === type) each.listener({ type }); },
    scroll(target) { for (const each of documentListeners) if (each.type === "scroll") each.listener({ type: "scroll", target }); },
  };
}

// 약속(Promise)으로 이어지는 일이 모두 끝나기를 기다린다.
export const settled = () => new Promise(resolve => setImmediate(resolve));

const REASON = "가상 사유입니다.";
const axis = (key, label, earned, required, unit) => ({
  key, label, earned, required, unit, required_text: `${required}${unit}`, progress_text: `${earned}/${required}${unit}`,
  ratio: Math.min(earned / required, 1), short: earned < required,
});
const course = (code, name, grade, changes = {}) => ({ code, name, kind: "major_required", kind_label: "전공필수", credits: 3, grade, retake: false, replaced: false, ...changes });

// 서버의 학생 기록 답(GET /api/v1/student-record)과 같은 꼴의 가상 기록. 숫자와 이름은 모두 이 검사를 위해 지어낸 것이다.
// 요건 여섯 가운데 셋(전공필수, 비교과, 평점평균)이 모자라고, 지금 학사경고 상태다.
export function fakeRecord(changes = {}) {
  return {
    profile: { id: "demo-d08", label: "가상 학생 T08", scenario: "가상 상황", department: "가상 전공", admission_year: 2099, admission_type: "가상 입학", track: "가상 과정", standing: "2학년 2학기까지 이수", next_term: "2101학년도 1학기", is_fictional: true },
    headline: "가상 요약입니다.",
    summary: { earned_credits: 58, required_credits: 130, gpa: "1.87", required_gpa: "2.00", gpa_scale: "4.50" },
    axes: [
      axis("total_credits", "총학점", 130, 130, "학점"), axis("major", "전공", 75, 75, "학점"), axis("major_required", "전공필수", 4, 6, "과목"),
      axis("general", "교양", 39, 39, "학점"), axis("extracurricular", "비교과 마일리지", 880, 1000, "점"), axis("gpa", "평점평균", 1.87, 2, ""),
    ],
    shortages: [
      { key: "major_required", label: "전공필수", progress_text: "4/6과목", missing_text: "2과목", how: "아래 과목을 들으면 됩니다.",
        parts: [
          { key: "done", label: "가상 채운 항목", progress_text: "3/3과목", ratio: 1, missing_text: null },
          { key: "left", label: "가상 남은 항목", progress_text: "1/3과목", ratio: 0.333, missing_text: "2과목" },
        ],
        courses: [{ name: "가상 자료구조", code: "XX0001", next_term: true }, { name: "가상 운영체제", code: "XX0002", next_term: false }],
        action: "department_notices" },
      { key: "extracurricular", label: "비교과 마일리지", progress_text: "880/1000점", missing_text: "120점", how: "BISKIT에서 프로그램을 찾아 신청하면 됩니다.", parts: [], courses: [], action: "biskit" },
      { key: "gpa", label: "평점평균", progress_text: "1.87/2.00", missing_text: null, how: "성적이 낮은 과목을 다시 들으면 됩니다.", parts: [], courses: [], action: null },
    ],
    met: ["총학점", "전공", "교양"],
    unchecked: [{ key: "thesis", label: "졸업논문", reason: REASON }, { key: "career", label: "취업진로교육", reason: REASON }],
    warning: { status: "current", headline: "지금 학사경고 상태입니다.", total: 2, consecutive: 2, terms: [{ id: "2100-1", label: "2100학년도 1학기", gpa: "1.50" }],
      threshold: "1.75", dismissal_total: 4, credit_cap: 15, steps: ["가상 상담을 받아야 합니다.", "가상 수강신청이 제한됩니다."], basis: [] },
    terms: [
      { id: "2099-1", label: "2099학년도 1학기", credits_taken: 6, credits_earned: 6, gpa: "3.00", warned: false,
        courses: [course("XX0010", "가상 기초", "B+"), course(null, "가상 교양", "A0", { kind_label: "교양" })] },
      { id: "2099-2", label: "2099학년도 2학기", credits_taken: 6, credits_earned: 3, gpa: "1.90", warned: false,
        courses: [course("XX0011", "가상 실험", "F", { replaced: true }), course("XX0012", "가상 응용", "C0")] },
      { id: "2100-1", label: "2100학년도 1학기", credits_taken: 6, credits_earned: 6, gpa: "1.50", warned: true,
        courses: [course("XX0011", "가상 실험", "D0", { retake: true }), course("XX0013", "가상 설계", "D+")] },
    ],
    actions: [
      { key: "department_notices", label: "가상 전공 공지 보기", url: "https://cs.kumoh.ac.kr/ce/sub0501.do" },
      { key: "biskit", label: "BISKIT에서 비교과 찾기", url: "https://biskit.kumoh.ac.kr/" },
      { key: "counseling_center", label: "학생상담센터 열기", url: "https://consult.kumoh.ac.kr/" },
    ],
    basis: [],
    ...changes,
  };
}
