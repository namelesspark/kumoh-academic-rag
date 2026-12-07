// 캠퍼스 지도. 첫 화면의 기능 카드 아래에 금오공대 양호동 캠퍼스를 3D로 그리고, 캠퍼스 안내에 있는 장소를
// 그 장소가 있는 건물 위 말풍선으로 보여 준다. chat.js 다음에 불리며, 외부 라이브러리 없이 WebGL 1로 그린다.
//
// 무엇이 실제 자료인가. 건물·길·녹지 윤곽은 OpenStreetMap, 땅 높이는 SRTM 30 m다. 건물 높이와 지붕 모양은
// 공개 자료에 없어 가정한 값이다(청운대만 기와지붕으로 그린다). 말풍선의 장소와 출처는 서버(/api/v1/campus-map)가
// 캠퍼스 안내 목록에서 건물 이름이 글자까지 맞는 것만 골라 준 것이다. 이 파일은 장소를 만들거나 짐작하지 않고,
// 건물 이름도 번역하지 않는다.
//
// 지도 자료(약 52KB)와 그리기 준비는 지도가 화면 가까이 올 때까지 미룬다. 그림은 바뀔 때만 한 장씩 그리고,
// 지도가 화면 밖에 있거나 탭이 가려지면 멈춘다. WebGL을 쓸 수 없으면 같은 장소를 글 목록으로 보여 준다.
// 방향키·더하기·빼기·0 키는 지도에 초점이 있을 때만 받고, 휠 확대는 지도에 초점이 있거나 Ctrl을 누른 때만 한다.
// 그 밖의 휠과 세로로 미는 손가락은 페이지 스크롤로 남긴다. 처음 한 번 도는 움직임은 동작 줄이기 설정에서 하지 않는다.
(() => {
  "use strict";
  const doc = document;
  const find = id => doc.querySelector(`#${id}`);
  const root = find("campus-map");
  if (!root) return;
  const stage = find("campus-map-stage"), canvas = find("campus-map-canvas"), labelsBox = find("campus-map-labels");
  const controls = find("campus-map-controls"), zoomIn = find("campus-map-zoom-in"), zoomOut = find("campus-map-zoom-out"), resetView = find("campus-map-reset");
  const notice = find("campus-map-notice"), statusLine = find("campus-map-status"), retryButton = find("campus-map-retry");
  const sheet = find("campus-map-sheet"), sheetTitle = find("campus-map-sheet-title"), sheetBody = find("campus-map-sheet-body"), sheetClose = find("campus-map-sheet-close");
  const listBox = find("campus-map-list");
  if ([stage, canvas, labelsBox, controls, zoomIn, zoomOut, resetView, notice, statusLine, retryButton, sheet, sheetTitle, sheetBody, sheetClose, listBox].some(node => !node)) return;

  const mapSrc = root.getAttribute("data-map-src") || "/chat-assets/campus-map-data.json";
  const placesSrc = "/api/v1/campus-map";

  // ----- 문구 -----
  // 화면 문구는 chat.js의 사전(t)을 쓴다. 건물·장소 이름과 설명은 서버가 준 한국어 그대로 둔다.
  const fill = (text, values) => (values ? text.replace(/\{(\w+)\}/g, (match, name) => (Object.hasOwn(values, name) ? String(values[name]) : match)) : text);
  const say = (source, values) => (typeof t === "function" ? t(source, values) : fill(source, values));
  const koreanScreen = () => !/^(en|zh)/i.test(String(doc.documentElement?.getAttribute?.("lang") || "ko"));
  const filled = value => typeof value === "string" && value.trim() !== "";
  const make = (tag, className, text) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  // 서버가 준 한국어 글. 다른 언어 화면에서는 낭독기가 한국어로 읽도록 lang을 붙인다.
  const dataNode = (tag, className, text) => {
    const node = make(tag, className, text);
    if (!koreanScreen()) node.setAttribute("lang", "ko");
    return node;
  };

  // ----- 장소 카드와 출처 -----
  // 주소 검사는 chat.js의 출처 링크와 같은 규칙이다. https이고, 공백·제어 문자·사용자 정보가 없어야 링크가 된다.
  function safeUrl(value) {
    if (typeof value !== "string" || /[\p{Z}\p{C}]/u.test(value) || !value.toLowerCase().startsWith("https://")) return false;
    const authority = value.slice(8).split(/[/?#]/, 1)[0];
    if (!authority || /[@\\]/.test(authority)) return false;
    try {
      const url = new URL(value);
      return url.protocol === "https:" && /[^.]/.test(url.hostname) && !url.username && !url.password;
    } catch {
      return false;
    }
  }
  function isDate(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const date = new Date(`${value}T00:00:00Z`);
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
  }
  function dateLabel(value) {
    const date = new Date(`${value}T00:00:00Z`);
    const month = say("1월 2월 3월 4월 5월 6월 7월 8월 9월 10월 11월 12월").split(" ")[date.getUTCMonth()];
    return say("{year}년 {month}", { year: date.getUTCFullYear(), month: say("{month} {day}일", { month, day: date.getUTCDate() }) });
  }
  // 캠퍼스 안내 패널과 같은 모양이다. 출처 제목이 링크이고 그 뒤에 확인일이 붙는다. 확인일이 없는 출처는 링크로 만들지 않는다.
  function sourcesBox(sources) {
    const box = make("div", "sources");
    for (const source of Array.isArray(sources) ? sources : []) {
      if (!source || !filled(source.title)) continue;
      const line = make("p", "hint");
      const checked = isDate(source.checked_on);
      if (checked && safeUrl(source.url)) {
        const link = dataNode("a", "source-link", source.title);
        link.setAttribute("href", source.url);
        link.setAttribute("target", "_blank");
        link.setAttribute("rel", "noopener noreferrer");
        link.append(make("span", "sr-only", say(" ({context}, 새 탭에서 열림)", { context: say("출처") })));
        line.append(link);
      } else line.append(dataNode("span", null, source.title));
      if (checked) {
        const time = make("time", null, dateLabel(source.checked_on));
        time.setAttribute("datetime", source.checked_on);
        line.append(make("span", null, say(" · 확인일 ")), time);
      }
      box.append(line);
    }
    return box;
  }
  const placeFields = [["location", "위치"], ["map_number", "지도 번호"], ["hours", "운영 시간"], ["audience", "이용 대상"], ["cost", "비용"], ["directions", "찾아가는 길"], ["valid_period", "적용 기간"]];
  function placeCard(place, headingTag) {
    const card = make("article", "campus-map-place");
    card.append(dataNode(headingTag, "campus-map-place-name", place.name), dataNode("p", "campus-map-place-purpose", place.purpose));
    for (const [key, label] of placeFields) {
      if (!filled(place[key])) continue;
      const line = make("p", "campus-map-place-field");
      line.append(make("span", "campus-map-place-label", say(label)), make("span", null, " · "), dataNode("span", null, place[key]));
      card.append(line);
    }
    card.append(sourcesBox(place.sources));
    return card;
  }
  const recheckLine = () => make("p", "hint", say("공식 페이지에서 다시 확인해 주세요."));

  // 서버 응답에서 말풍선에 쓸 것만 확인해 꺼낸다. 모양이 다르면 그리지 않고 실패로 다룬다.
  function readPins(result) {
    if (!result || !Array.isArray(result.pins)) throw new Error("format");
    return result.pins.map(pin => {
      if (!pin || !filled(pin.building) || !Array.isArray(pin.places) || !pin.places.length) throw new Error("format");
      for (const place of pin.places) {
        if (!place || !["id", "name", "purpose", "location"].every(key => filled(place[key])) || !Array.isArray(place.sources)) throw new Error("format");
      }
      return { building: pin.building, places: pin.places };
    });
  }
  function readMap(result) {
    const e = result?.elev;
    const rings = list => Array.isArray(list) && list.every(item => Array.isArray(item?.ring) && item.ring.length >= 3);
    if (!e || !Array.isArray(e.z) || !(e.nx > 1) || !(e.ny > 1) || e.z.length !== e.nx * e.ny || !Array.isArray(result.boundary) || result.boundary.length < 3 ||
        !rings(result.buildings) || !rings(result.greens) || !rings(result.water) || !Array.isArray(result.roads)) throw new Error("format");
    return result;
  }

  // ----- 행렬과 셰이더 -----
  function perspective(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  }
  function lookAt(eye, c, up) {
    let zx = eye[0] - c[0], zy = eye[1] - c[1], zz = eye[2] - c[2];
    let l = Math.hypot(zx, zy, zz); zx /= l; zy /= l; zz /= l;
    let xx = up[1] * zz - up[2] * zy, xy = up[2] * zx - up[0] * zz, xz = up[0] * zy - up[1] * zx;
    l = Math.hypot(xx, xy, xz); xx /= l; xy /= l; xz /= l;
    const yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
    return new Float32Array([xx, yx, zx, 0, xy, yy, zy, 0, xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]), -(yx * eye[0] + yy * eye[1] + yz * eye[2]), -(zx * eye[0] + zy * eye[1] + zz * eye[2]), 1]);
  }
  // 열 우선(column-major) 4x4 곱: a * b
  function multiply(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    return o;
  }
  const toClip = (m, x, y, z) => [m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13], m[2] * x + m[6] * y + m[10] * z + m[14], m[3] * x + m[7] * y + m[11] * z + m[15]];
  function createProgram(gl, vertexSource, fragmentSource) {
    const compile = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source); gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error("shader");
      return shader;
    };
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, vertexSource));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, fragmentSource));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("program");
    return program;
  }
  const TERRAIN_VS = `
attribute vec3 a_pos; attribute vec3 a_nrm; attribute vec2 a_uv;
uniform mat4 u_mvp; uniform vec3 u_light; uniform float u_ambient; uniform float u_norm;
varying vec2 v_uv; varying float v_lit;
void main() {
  v_uv = a_uv;
  v_lit = min((u_ambient + (1.0 - u_ambient) * max(dot(normalize(a_nrm), u_light), 0.0)) * u_norm, 1.1);
  gl_Position = u_mvp * vec4(a_pos, 1.0);
}`;
  const TERRAIN_FS = `
precision mediump float;
uniform sampler2D u_tex; varying vec2 v_uv; varying float v_lit;
void main() { gl_FragColor = vec4(texture2D(u_tex, v_uv).rgb * v_lit, 1.0); }`;
  const SOLID_VS = `
attribute vec3 a_pos; attribute vec3 a_nrm; attribute vec3 a_col; attribute float a_id;
uniform mat4 u_mvp; uniform vec3 u_light; uniform float u_ambient; uniform float u_norm;
uniform float u_flat; uniform float u_sel; uniform vec3 u_selCol;
varying vec3 v_col;
void main() {
  float lit = mix(min((u_ambient + (1.0 - u_ambient) * max(dot(a_nrm, u_light), 0.0)) * u_norm, 1.1), 1.0, u_flat);
  vec3 c = a_col;
  if (abs(a_id - u_sel) < 0.5) c = mix(c, u_selCol, 0.5);
  v_col = c * lit;
  gl_Position = u_mvp * vec4(a_pos, 1.0);
}`;
  const SOLID_FS = `
precision mediump float;
varying vec3 v_col;
void main() { gl_FragColor = vec4(v_col, 1.0); }`;

  // ----- 지도 자료 → 그릴 도형. 좌표: X = 동쪽, Y = 위, Z = -북쪽 (단위 m) -----
  const EXAGGERATION = 1.5; // 땅 높낮이 세로 과장
  // 캔버스 안의 색은 CSS 변수를 읽을 수 없어 여기에 둔다. 라이트는 밝은 청회색 땅과 학교 파랑, 다크는 화면과 같은 남색 바탕이다.
  const THEMES = {
    light: {
      clear: "#E9EFF7", outside: "#D3DBE8", campus: "#F6F9FD", edge: "#BFCBDC", park: "#D3EBDB", pitch: "#BCE2CA", water: "#BFE0F0",
      road: "#C6D0DF", path: "#D9E0EB", shadow: "60,80,115", shade: 0.045, foot: "#C9D4E3", skirt: "#C5D0DF", line: "#8FA3BF", sel: "#005B96",
      study: { roof: "#EAF2FC", wall: "#B4C9E6" }, dorm: { roof: "#FDEFDC", wall: "#EBC596" }, etc: { roof: "#E3F4EA", wall: "#ADD8BD" },
      giwa: { a: "#4A5568", b: "#3B4555", wall: "#EFE3CF", ridge: "#D5DBE5" },
    },
    dark: {
      clear: "#0F1D31", outside: "#0B1626", campus: "#1B2D47", edge: "#3D5878", park: "#1E4A40", pitch: "#286150", water: "#1B4D6E",
      road: "#3C5372", path: "#2B3F5B", shadow: "0,0,0", shade: 0.1, foot: "#101E32", skirt: "#081120", line: "#0A1424", sel: "#FFD100",
      study: { roof: "#86AEDD", wall: "#4F78A8" }, dorm: { roof: "#D6A970", wall: "#9D7746" }, etc: { roof: "#72BA97", wall: "#478466" },
      giwa: { a: "#465166", b: "#364052", wall: "#DCCDB2", ridge: "#B4BCC9" },
    },
  };
  const rgb = hex => [parseInt(hex.slice(1, 3), 16) / 255, parseInt(hex.slice(3, 5), 16) / 255, parseInt(hex.slice(5, 7), 16) / 255];

  function makeHeight(data) {
    const e = data.elev;
    const rawAt = (x, y) => {
      const fx = Math.max(0, Math.min(e.nx - 1.0001, (x - e.x0) / e.dx)), fy = Math.max(0, Math.min(e.ny - 1.0001, (y - e.y0) / e.dy));
      const i = Math.floor(fx), j = Math.floor(fy), tx = fx - i, ty = fy - j, g = (a, b) => e.z[b * e.nx + a];
      return (g(i, j) * (1 - tx) + g(i + 1, j) * tx) * (1 - ty) + (g(i, j + 1) * (1 - tx) + g(i + 1, j + 1) * tx) * ty;
    };
    const base = Math.min(...data.boundary.map(([x, y]) => rawAt(x, y)));
    return { rawAt, heightAt: (x, y) => (rawAt(x, y) - base) * EXAGGERATION };
  }
  // 반시계 방향 다각형을 삼각형으로 나눈다 (귀 자르기).
  function triangulate(ring) {
    const idx = ring.map((_, i) => i), out = [];
    const cross = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    const inTri = (p, a, b, c) => cross(a, b, p) >= 0 && cross(b, c, p) >= 0 && cross(c, a, p) >= 0;
    let guard = 0;
    while (idx.length > 3 && guard++ < 4000) {
      let cut = false;
      for (let i = 0; i < idx.length; i++) {
        const ia = idx[(i + idx.length - 1) % idx.length], ib = idx[i], ic = idx[(i + 1) % idx.length];
        const a = ring[ia], b = ring[ib], c = ring[ic];
        if (cross(a, b, c) <= 1e-9) continue;
        let ear = true;
        for (const j of idx) { if (j !== ia && j !== ib && j !== ic && inTri(ring[j], a, b, c)) { ear = false; break; } }
        if (!ear) continue;
        out.push(ia, ib, ic); idx.splice(i, 1); cut = true; break;
      }
      if (!cut) idx.splice(0, 1); // 일직선 꼭짓점 따위로 막히면 하나 버린다
    }
    if (idx.length === 3) out.push(idx[0], idx[1], idx[2]);
    return out;
  }
  const centroid = ring => [ring.reduce((s, p) => s + p[0], 0) / ring.length, ring.reduce((s, p) => s + p[1], 0) / ring.length];

  function buildScene(data, themeName) {
    const T = THEMES[themeName];
    const { heightAt } = makeHeight(data);
    const e = data.elev, W = e.dx * (e.nx - 1), H = e.dy * (e.ny - 1);

    // 땅: 표고 격자를 촘촘히 다시 뽑은 그물
    const N = 112;
    const tPos = new Float32Array(N * N * 3), tNrm = new Float32Array(N * N * 3), tUv = new Float32Array(N * N * 2), tIdx = new Uint16Array((N - 1) * (N - 1) * 6);
    let minY = Infinity;
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
      const x = e.x0 + W * i / (N - 1), y = e.y0 + H * j / (N - 1), h = heightAt(x, y), k = j * N + i, d = 6;
      tPos.set([x, h, -y], k * 3); tUv.set([i / (N - 1), j / (N - 1)], k * 2);
      const sx = (heightAt(x + d, y) - heightAt(x - d, y)) / (2 * d), sy = (heightAt(x, y + d) - heightAt(x, y - d)) / (2 * d), l = Math.hypot(sx, 1, sy);
      tNrm.set([-sx / l, 1 / l, sy / l], k * 3);
      if (h < minY) minY = h;
    }
    let q = 0;
    for (let j = 0; j < N - 1; j++) for (let i = 0; i < N - 1; i++) { const a = j * N + i, b = a + 1, c = a + N, d = c + 1; tIdx.set([a, b, d, a, d, c], q); q += 6; }

    // 건물·옆면: 꼭짓점마다 위치3 + 법선3 + 색3 + 건물번호1
    const solid = [], lines = [];
    const tri = (a, b, c, n, col, id) => { for (const p of [a, b, c]) solid.push(p[0], p[1], p[2], n[0], n[1], n[2], col[0], col[1], col[2], id); };
    const quad = (a, b, c, d, n, col, id) => { tri(a, b, c, n, col, id); tri(a, c, d, n, col, id); };
    const seg = (a, b, col) => { for (const p of [a, b]) lines.push(p[0], p[1], p[2], 0, 1, 0, col[0], col[1], col[2], -1); };
    const faceNormal = (a, b, c) => {
      const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
      const l = Math.hypot(...n) || 1; n = n.map(x => x / l);
      return n[1] < 0 ? n.map(x => -x) : n;
    };

    // 땅 덩어리의 네 옆면. 빛을 받지 않는 쪽이 검게 죽지 않도록 법선을 위로 두어 정해 둔 색 그대로 칠한다.
    const floor = minY - 14, skirt = rgb(T.skirt), up = [0, 1, 0];
    for (let i = 0; i < N - 1; i++) {
      const at = (ii, jj) => { const k = (jj * N + ii) * 3; return [tPos[k], tPos[k + 1], tPos[k + 2]]; };
      for (const [p, r] of [[at(i, 0), at(i + 1, 0)], [at(i, N - 1), at(i + 1, N - 1)], [at(0, i), at(0, i + 1)], [at(N - 1, i), at(N - 1, i + 1)]]) {
        quad([p[0], floor, p[2]], [r[0], floor, r[2]], r, p, up, skirt, -1);
      }
    }

    const anchors = [], lineCol = rgb(T.line);
    data.buildings.forEach((b, id) => {
      const hs = b.ring.map(([x, y]) => heightAt(x, y)), base = Math.min(...hs) - 1.5, top = Math.max(...hs) + b.h;
      const giwa = b.roof === "giwa" && b.ring.length >= 4;
      const pal = giwa ? { roof: T.giwa.a, wall: T.giwa.wall } : T[b.kind] ?? T.study;
      const wallCol = rgb(pal.wall), roofCol = rgb(pal.roof);
      const P = ([x, y], h) => [x, h, -y];
      for (let i = 0; i < b.ring.length; i++) {
        const p = b.ring[i], r = b.ring[(i + 1) % b.ring.length], dx = r[0] - p[0], dy = r[1] - p[1], l = Math.hypot(dx, dy) || 1;
        quad(P(p, base), P(r, base), P(r, top), P(p, top), [dy / l, 0, dx / l], wallCol, id);
        if (!giwa) seg(P(p, top + 0.08), P(r, top + 0.08), lineCol);
      }
      const c = centroid(b.ring);
      let labelY = top;
      if (!giwa) {
        const cut = triangulate(b.ring);
        for (let i = 0; i < cut.length; i += 3) tri(P(b.ring[cut[i]], top), P(b.ring[cut[i + 1]], top), P(b.ring[cut[i + 2]], top), [0, 1, 0], roofCol, id);
      } else {
        // 기와지붕: 처마가 벽 밖으로 나오고, 모서리로 갈수록 처마가 들리는 우진각 모양. 기왓골은 색을 번갈아 칠해 나타낸다.
        const r = b.ring.slice(0, 4), e1 = [r[1][0] - r[0][0], r[1][1] - r[0][1]], e2 = [r[2][0] - r[1][0], r[2][1] - r[1][1]];
        const l1 = Math.hypot(...e1), l2 = Math.hypot(...e2), long = (l1 >= l2 ? e1 : e2).map(v => v / Math.max(l1, l2)), short = (l1 >= l2 ? e2 : e1).map(v => v / Math.min(l1, l2));
        const Lh = Math.max(l1, l2) / 2 + 2.4, Wh = Math.min(l1, l2) / 2 + 2.4, rise = Wh * 0.72, Rl = Math.max(Lh - Wh * 0.85, 1.5), eave = top + 0.25;
        const at = (a, s, h) => [c[0] + long[0] * a + short[0] * s, h, -(c[1] + long[1] * a + short[1] * s)];
        const lift = k => 1.5 * Math.pow(Math.abs(2 * k - 1), 2.6);
        const A = rgb(T.giwa.a), B = rgb(T.giwa.b), ridge = rgb(T.giwa.ridge);
        for (const side of [-1, 1]) {
          const cols = 22;
          for (let i = 0; i < cols; i++) {
            const t0 = i / cols, t1 = (i + 1) / cols;
            const a0 = at(-Lh + 2 * Lh * t0, side * Wh, eave + lift(t0)), a1 = at(-Lh + 2 * Lh * t1, side * Wh, eave + lift(t1));
            const r0 = at(-Rl + 2 * Rl * t0, 0, eave + rise), r1 = at(-Rl + 2 * Rl * t1, 0, eave + rise);
            quad(a0, a1, r1, r0, faceNormal(a0, a1, r0), i % 2 ? A : B, id);
          }
          const hips = 10, apex = at(side * Rl, 0, eave + rise);
          for (let i = 0; i < hips; i++) {
            const t0 = i / hips, t1 = (i + 1) / hips;
            const a0 = at(side * Lh, -Wh + 2 * Wh * t0, eave + lift(t0)), a1 = at(side * Lh, -Wh + 2 * Wh * t1, eave + lift(t1));
            tri(a0, a1, apex, faceNormal(a0, a1, apex), i % 2 ? A : B, id);
          }
          for (const s of [-1, 1]) seg(at(side * Rl, 0, eave + rise + 0.1), at(side * Lh, s * Wh, eave + lift(0) + 0.1), ridge); // 추녀마루
        }
        // 용마루: 지붕 꼭대기를 따라 놓인 얇은 띠
        const w = 0.45, y0 = eave + rise, y1 = y0 + 0.5;
        quad(at(-Rl, -w, y1), at(Rl, -w, y1), at(Rl, w, y1), at(-Rl, w, y1), [0, 1, 0], ridge, id);
        for (const s of [-1, 1]) quad(at(-Rl, s * w, y0 - 0.2), at(Rl, s * w, y0 - 0.2), at(Rl, s * w, y1), at(-Rl, s * w, y1), [short[0] * s, 0, -short[1] * s], ridge, id);
        labelY = y1;
      }
      if (filled(b.name)) anchors.push({ id, name: b.name, small: Boolean(b.small), pos: [c[0], labelY + 3, -c[1]] });
    });

    const xs = data.boundary.map(p => p[0]), ys = data.boundary.map(p => p[1]);
    return {
      terrain: { pos: tPos, nrm: tNrm, uv: tUv, idx: tIdx },
      solid: new Float32Array(solid), lines: new Float32Array(lines), anchors, heightAt,
      extent: { x0: e.x0, y0: e.y0, w: W, h: H },
      centre: [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2],
    };
  }

  // 땅에 입힐 그림(캠퍼스 면, 잔디, 길, 건물 그림자)을 2D 캔버스에 그린다. 북쪽이 위.
  function drawGround(ctx, size, data, themeName) {
    const T = THEMES[themeName], e = data.elev, W = e.dx * (e.nx - 1), H = e.dy * (e.ny - 1);
    const X = x => (x - e.x0) / W * size, Y = y => (1 - (y - e.y0) / H) * size, k = size / W;
    const path = (ring, close = true) => { ctx.beginPath(); ring.forEach(([x, y], i) => (i ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y)))); if (close) ctx.closePath(); };
    ctx.fillStyle = T.outside; ctx.fillRect(0, 0, size, size);
    path(data.boundary); ctx.fillStyle = T.campus; ctx.fill();
    ctx.save(); path(data.boundary); ctx.clip();
    for (const g of data.greens) { path(g.ring); ctx.fillStyle = g.t === "pitch" ? T.pitch : T.park; ctx.fill(); }
    for (const w of data.water) { path(w.ring); ctx.fillStyle = T.water; ctx.fill(); }
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    for (const major of [false, true]) for (const r of data.roads) {
      if (Boolean(r.major) !== major || !Array.isArray(r.pts) || r.pts.length < 2) continue;
      path(r.pts, false); ctx.strokeStyle = major ? T.road : T.path; ctx.lineWidth = Math.max(1.4, r.w * k); ctx.stroke();
    }
    for (const b of data.buildings) {
      for (let s = 1; s <= 5; s++) { const d = b.h * 0.14 * s; path(b.ring.map(([x, y]) => [x + d, y - d * 0.55])); ctx.fillStyle = `rgba(${T.shadow},${T.shade})`; ctx.fill(); }
    }
    for (const b of data.buildings) { path(b.ring); ctx.fillStyle = T.foot; ctx.fill(); }
    ctx.restore();
    path(data.boundary); ctx.strokeStyle = T.edge; ctx.lineWidth = 3; ctx.stroke();
  }

  // ----- 상태 -----
  // mode: idle(아직 안 불러옴) → loading → map(지도) | list(글 목록) | failed(둘 다 못 불러옴)
  let mode = "idle", mapData = null, pins = null, loading = false, mapFailed = false, waitingForSize = false;
  let gl = null, glParts = null, scene = null, theme = "light", contextLost = false;
  let onScreen = false, frame = null, dirty = false, lastTime = null, cssW = 1, cssH = 1, mvp = null;
  let home = null, touched = false, intro = null, tween = null, selected = -1, openLabel = null, labelsStale = true;
  let statusNow = null, obstacles = [];
  const camera = { az: 0.5, pol: 0.82, dist: 1500, target: [0, 0, 0] };
  const labels = [];

  const LIGHT = (() => { const v = [-0.45, 0.8, 0.4], l = Math.hypot(...v); return v.map(x => x / l); })();
  const AMBIENT = 0.62, NORM = 1 / (AMBIENT + (1 - AMBIENT) * LIGHT[1]);
  const FOV = 34 * Math.PI / 180, POL_MIN = 0.2, POL_MAX = 1.36, HOME_POL = 0.82;
  // 처음 한 번만 도는 움직임. 5초를 넘지 않게 해서 따로 멈춤 버튼이 없어도 된다.
  const INTRO_SECONDS = 3.6, INTRO_TURN = 0.55, INTRO_PULL = 0.14;
  // 말풍선 자리: 건물 위 점에서 띄우는 높이(px), 옆으로 미는 정도(말풍선 폭의 비율), 건물 옆에 둘 때의 거리, 핀 지름, 글자를 줄이는 지도 폭, 자리를 찾아보는 횟수의 한도.
  const LIFTS = [12, 42, 72, 102, 132], SHIFTS = [0, -0.3, 0.3, -0.45, 0.45], REACH = 16, PIN = 32, SHORT_BELOW = 560, SEARCH_BUDGET = 600;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches === true;
  const themeNow = () => {
    const value = doc.documentElement?.getAttribute?.("data-theme");
    if (value === "dark" || value === "light") return value;
    return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches === true ? "dark" : "light";
  };

  // ----- 알림 줄 -----
  // 문구는 원문으로 기억해 두었다가 언어가 바뀌면 다시 쓴다. retry가 있으면 다시 시도 버튼을 보인다.
  function showStatus(message, retry = null) {
    statusNow = message ? { message, retry } : null;
    statusLine.textContent = message ? say(message) : "";
    retryButton.hidden = !retry;
    notice.hidden = !message;
    labelsStale = true;
  }
  retryButton.addEventListener("click", () => { const retry = statusNow?.retry; if (retry) retry(); });
  const setMode = next => { mode = next; root.setAttribute("data-mode", next); };

  // ----- 그리기 준비 -----
  function createContext() {
    const options = { antialias: true, alpha: false };
    try { return canvas.getContext("webgl", options) || canvas.getContext("experimental-webgl", options) || null; } catch { return null; }
  }
  function setupGl() {
    const terrain = createProgram(gl, TERRAIN_VS, TERRAIN_FS), solid = createProgram(gl, SOLID_VS, SOLID_FS);
    const locate = (program, attributes, uniforms) => ({
      a: Object.fromEntries(attributes.map(name => [name, gl.getAttribLocation(program, name)])),
      u: Object.fromEntries(uniforms.map(name => [name, gl.getUniformLocation(program, name)])),
    });
    const ground = doc.createElement("canvas"), max = Number(gl.getParameter(gl.MAX_TEXTURE_SIZE)) || 1024;
    const size = Math.min(canvas.width > 1100 ? 2048 : 1024, max);
    ground.width = ground.height = size;
    const ctx = ground.getContext("2d");
    if (!ctx) throw new Error("2d");
    glParts = {
      terrain, solid, ground, ctx, size,
      TP: locate(terrain, ["a_pos", "a_nrm", "a_uv"], ["u_mvp", "u_light", "u_ambient", "u_norm", "u_tex"]),
      SP: locate(solid, ["a_pos", "a_nrm", "a_col", "a_id"], ["u_mvp", "u_light", "u_ambient", "u_norm", "u_flat", "u_sel", "u_selCol"]),
      buffer: { tPos: gl.createBuffer(), tNrm: gl.createBuffer(), tUv: gl.createBuffer(), tIdx: gl.createBuffer(), solid: gl.createBuffer(), lines: gl.createBuffer() },
      texture: gl.createTexture(), anisotropy: gl.getExtension("EXT_texture_filter_anisotropic"),
    };
  }
  // 테마 하나의 색으로 도형과 땅 그림을 다시 만들어 올린다.
  function paint(name) {
    theme = name; scene = buildScene(mapData, name);
    const { buffer, texture, ground, ctx, size, anisotropy } = glParts;
    const put = (target, buf, arr) => { gl.bindBuffer(target, buf); gl.bufferData(target, arr, gl.STATIC_DRAW); };
    put(gl.ARRAY_BUFFER, buffer.tPos, scene.terrain.pos); put(gl.ARRAY_BUFFER, buffer.tNrm, scene.terrain.nrm); put(gl.ARRAY_BUFFER, buffer.tUv, scene.terrain.uv);
    put(gl.ELEMENT_ARRAY_BUFFER, buffer.tIdx, scene.terrain.idx); put(gl.ARRAY_BUFFER, buffer.solid, scene.solid); put(gl.ARRAY_BUFFER, buffer.lines, scene.lines);
    drawGround(ctx, size, mapData, name);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, ground);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (anisotropy) gl.texParameterf(gl.TEXTURE_2D, anisotropy.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(anisotropy.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    dirty = true;
  }

  // ----- 카메라 -----
  function matrix(cam = camera) {
    const sp = Math.sin(cam.pol), c = cam.target;
    const eye = [c[0] + cam.dist * sp * Math.sin(cam.az), c[1] + cam.dist * Math.cos(cam.pol), c[2] + cam.dist * sp * Math.cos(cam.az)];
    return multiply(perspective(FOV, cssW / cssH, Math.max(4, cam.dist * 0.03), cam.dist * 4 + 4000), lookAt(eye, c, [0, 1, 0]));
  }
  // 캠퍼스 경계가 화면에 다 들어오는 가장 가까운 거리와, 그때 캠퍼스가 가장 크게 보이는 방향을 찾는다.
  // 위쪽은 건물 위 말풍선이 설 자리를 남긴다.
  function fitHome() {
    const target = [scene.centre[0], scene.heightAt(scene.centre[0], scene.centre[1]), -scene.centre[1]];
    const pts = mapData.boundary.map(([x, y]) => [x, scene.heightAt(x, y), -y]);
    const fits = (az, dist) => {
      const m = matrix({ az, pol: HOME_POL, dist, target });
      return pts.every(p => { const c = toClip(m, ...p); return c[3] > 0 && Math.abs(c[0] / c[3]) < 0.94 && c[1] / c[3] < 0.72 && c[1] / c[3] > -0.9; });
    };
    let best = null;
    for (let step = 0; step < 24; step++) {
      const az = step * Math.PI / 12;
      let lo = 200, hi = 14000;
      for (let i = 0; i < 26; i++) { const mid = (lo + hi) / 2; if (fits(az, mid)) hi = mid; else lo = mid; }
      if (!best || hi < best.dist - 1) best = { az, dist: hi };
    }
    home = { az: best.az, pol: HOME_POL, dist: best.dist, target };
  }
  function goHome() { Object.assign(camera, { az: home.az, pol: home.pol, dist: home.dist, target: [...home.target] }); dirty = true; }
  function introPose(k) { Object.assign(camera, { az: home.az - INTRO_TURN * (1 - k), pol: home.pol, dist: home.dist * (1 + INTRO_PULL * (1 - k)), target: [...home.target] }); dirty = true; }
  function resize() {
    const rect = canvas.getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) return false; // 채팅 화면으로 바뀌어 문서에서 빠졌거나 숨은 동안
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    cssW = rect.width; cssH = rect.height;
    const w = Math.round(cssW * ratio), h = Math.round(cssH * ratio);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    if (!scene) return true;
    fitHome();
    if (intro) introPose(1 - Math.pow(1 - intro.t, 3)); else if (!touched) goHome();
    labelsStale = true; dirty = true;
    return true;
  }

  // ----- 한 장 그리기 -----
  function bind(spec) {
    for (let i = 0; i < 4; i++) gl.disableVertexAttribArray(i);
    for (const [location, buf, size, stride, offset] of spec) {
      if (location < 0) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.enableVertexAttribArray(location); gl.vertexAttribPointer(location, size, gl.FLOAT, false, stride, offset);
    }
  }
  function render() {
    const { terrain, solid, TP, SP, buffer, texture } = glParts;
    mvp = matrix();
    gl.viewport(0, 0, canvas.width, canvas.height);
    const clear = rgb(THEMES[theme].clear);
    gl.clearColor(clear[0], clear[1], clear[2], 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE);

    gl.useProgram(terrain);
    bind([[TP.a.a_pos, buffer.tPos, 3, 0, 0], [TP.a.a_nrm, buffer.tNrm, 3, 0, 0], [TP.a.a_uv, buffer.tUv, 2, 0, 0]]);
    gl.uniformMatrix4fv(TP.u.u_mvp, false, mvp); gl.uniform3fv(TP.u.u_light, LIGHT); gl.uniform1f(TP.u.u_ambient, AMBIENT); gl.uniform1f(TP.u.u_norm, NORM);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, texture); gl.uniform1i(TP.u.u_tex, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffer.tIdx);
    gl.drawElements(gl.TRIANGLES, scene.terrain.idx.length, gl.UNSIGNED_SHORT, 0);

    gl.useProgram(solid);
    gl.uniformMatrix4fv(SP.u.u_mvp, false, mvp); gl.uniform3fv(SP.u.u_light, LIGHT); gl.uniform1f(SP.u.u_ambient, AMBIENT); gl.uniform1f(SP.u.u_norm, NORM);
    gl.uniform1f(SP.u.u_sel, selected < 0 ? -99 : selected); gl.uniform3fv(SP.u.u_selCol, rgb(THEMES[theme].sel));
    const layout = buf => [[SP.a.a_pos, buf, 3, 40, 0], [SP.a.a_nrm, buf, 3, 40, 12], [SP.a.a_col, buf, 3, 40, 24], [SP.a.a_id, buf, 1, 40, 36]];
    bind(layout(buffer.solid));
    gl.uniform1f(SP.u.u_flat, 0);
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
    gl.drawArrays(gl.TRIANGLES, 0, scene.solid.length / 10);
    gl.disable(gl.POLYGON_OFFSET_FILL);
    bind(layout(buffer.lines));
    gl.uniform1f(SP.u.u_flat, 1);
    gl.drawArrays(gl.LINES, 0, scene.lines.length / 10);

    layoutLabels();
  }
  const active = () => mode === "map" && onScreen && !contextLost && doc.hidden !== true && canvas.isConnected !== false;
  function schedule() {
    if (frame !== null || !active() || !(dirty || intro || tween)) return;
    frame = window.requestAnimationFrame(tick);
  }
  function invalidate() { dirty = true; schedule(); }
  function pause() {
    if (frame !== null) window.cancelAnimationFrame?.(frame);
    frame = null; lastTime = null;
  }
  function tick(now) {
    frame = null;
    if (!active()) { lastTime = null; return; }
    const dt = lastTime === null ? 0 : clamp((now - lastTime) / 1000, 0, 0.1);
    lastTime = now;
    if (intro) {
      intro.t = Math.min(1, intro.t + dt / INTRO_SECONDS);
      introPose(1 - Math.pow(1 - intro.t, 3));
      if (intro.t >= 1) intro = null;
    }
    if (tween) {
      tween.t = Math.min(1, tween.t + dt / 0.45);
      const k = 1 - Math.pow(1 - tween.t, 3);
      camera.target = tween.from.target.map((v, i) => v + (tween.to.target[i] - v) * k);
      camera.dist = tween.from.dist + (tween.to.dist - tween.from.dist) * k;
      if (tween.t >= 1) tween = null;
      dirty = true;
    }
    if (dirty) { dirty = false; render(); }
    if (intro || tween || dirty) schedule(); else lastTime = null;
  }

  // ----- 건물 위 말풍선과 이름표 -----
  // 말풍선은 장소가 붙은 건물에만 뜨는 버튼이다. 이름표는 가까이 봤을 때 나머지 건물 이름을 보여 주는 글자이고 낭독기에는 숨긴다.
  function buildLabels() {
    labelsBox.replaceChildren();
    labels.length = 0;
    const byName = new Map(scene.anchors.map(anchor => [anchor.name, anchor]));
    const pinned = new Set();
    for (const pin of pins ?? []) {
      const anchor = byName.get(pin.building);
      if (!anchor) continue; // 지도 자료에 없는 건물 이름이면 말풍선을 만들지 않는다
      pinned.add(anchor.name);
      const el = make("button", "campus-map-bubble off");
      el.type = "button";
      el.setAttribute("aria-expanded", "false");
      el.setAttribute("aria-controls", "campus-map-sheet");
      const count = make("span", "campus-map-bubble-count"), stem = make("span", "campus-map-bubble-stem"), point = make("span", "campus-map-bubble-point");
      el.append(make("span", "campus-map-bubble-dot"), dataNode("span", "campus-map-bubble-name", pin.building), count, make("span", "campus-map-bubble-n", String(pin.places.length)), stem, point);
      const label = { kind: "bubble", anchor, pin, el, count, stem, point, state: "off", w: 0, h: 0 };
      el.addEventListener("click", () => (openLabel === label ? closeSheet(true) : openSheet(label)));
      labelsBox.append(el);
      labels.push(label);
    }
    for (const anchor of scene.anchors) {
      if (pinned.has(anchor.name) || anchor.small) continue;
      const el = dataNode("span", "campus-map-name off", anchor.name);
      el.setAttribute("aria-hidden", "true");
      labelsBox.append(el);
      labels.push({ kind: "name", anchor, el, state: "off", w: 0, h: 0 });
    }
    wordLabels();
  }
  function wordLabels() {
    for (const label of labels) {
      if (label.kind !== "bubble") continue;
      const values = { building: label.pin.building, count: label.pin.places.length };
      label.count.textContent = say("안내 {count}곳", values);
      label.el.setAttribute("aria-label", say("{building}, 장소 안내 {count}곳", values));
    }
    labelsStale = true;
  }
  function measureLabels() {
    // 지도 자리가 좁으면 말풍선에서 "안내 N곳" 글자를 빼고 숫자만 남긴다.
    labelsBox.classList.toggle("short", cssW < SHORT_BELOW);
    // 줄어든 말풍선은 이름이 숨어 폭이 다르다. 재는 동안만 펼친다.
    for (const label of labels) label.el.classList.remove("compact");
    for (const label of labels) { label.w = label.el.offsetWidth; label.h = label.el.offsetHeight; }
    for (const label of labels) label.el.classList.toggle("compact", label.state === "compact");
    // 말풍선이 덮으면 안 되는 자리: 확대·축소 버튼 묶음과, 떠 있는 알림 줄.
    const base = stage.getBoundingClientRect();
    obstacles = [controls, notice].filter(node => !node.hidden).map(node => {
      const rect = node.getBoundingClientRect();
      return [rect.left - base.left, rect.top - base.top, rect.width, rect.height];
    }).filter(rect => rect[2] > 0 && rect[3] > 0);
    labelsStale = false;
  }
  // 말풍선은 건물 위의 점에서 가는 줄기로 이어진다. 이름이 든 말풍선은 건물 바로 위에 놓되, 다른 말풍선·줄기와 겹치면
  // 옆으로 밀거나, 건물 옆에 놓거나, 더 높이 올린다. 어디에도 자리가 없는 건물은 숫자만 든 핀으로 줄여 건물 위에 세운다.
  // 장소가 많은 건물과 가까운 건물부터 자리를 고르고, 뒤의 건물이 핀조차 세울 수 없게 되면 앞의 건물이 다른 자리로
  // 물러난다(되돌아가며 찾기). 이름 든 말풍선이 가장 많은 배치를 고르되, 찾는 횟수에 한도를 두어 한 장 그리는 시간을 넘기지 않는다.
  const above = (x, y, w, h, lift, shift) => ({ state: "full", rect: [x - w / 2 + shift * w, y - lift - h, w, h], stem: [x - 1, y - lift, 2, lift] });
  const beside = (x, y, w, h, side, reach) => ({ state: "full", rect: [side < 0 ? x - reach - w : x + reach, y - h / 2, w, h], stem: [side < 0 ? x - reach : x, y - 1, reach, 2] });
  function seats(x, y, w, h) {
    const rows = lifts => lifts.flatMap(lift => SHIFTS.map(shift => above(x, y, w, h, lift, shift)));
    return [...rows(LIFTS.slice(0, 2)), beside(x, y, w, h, -1, REACH), beside(x, y, w, h, 1, REACH), ...rows(LIFTS.slice(2))];
  }
  function arrange(items) {
    // placed의 한 칸은 [x, y, 폭, 높이, 주인, 핀인가]이다. 주인이 같은 칸끼리는 겹쳐도 된다. 말풍선끼리는 4px 띄우고, 줄기는 닿지만 않으면 된다.
    const placed = obstacles.map(rect => [...rect, null, false]);
    const hit = (r, owner, gap, pinsToo) => placed.some(p => p[4] !== owner && (pinsToo || !p[5]) && r[0] < p[0] + p[2] + gap && r[0] + r[2] + gap > p[0] && r[1] < p[1] + p[3] + gap && r[1] + r[3] + gap > p[1]);
    const inside = r => r[0] >= 4 && r[0] + r[2] <= cssW - 4 && r[1] >= 4 && r[1] + r[3] <= cssH - 2;
    const bubbles = [];
    for (const item of items) {
      if (!item.inView || item.label.kind !== "bubble") continue;
      const { x, y, label } = item;
      // 핀은 줄기 없이 건물 위의 점 자리에 바로 선다. 위로 띄우면 뒤 건물의 점과 줄기가 앞 건물 핀의 숫자를 가린다.
      const pin = { state: "compact", rect: [clamp(x - PIN / 2, 4, cssW - 4 - PIN), clamp(y - PIN / 2, 4, cssH - 2 - PIN), PIN, PIN], stem: [x, y, 0, 0] };
      // 지도 단추 아래에 깔리는 핀은 누를 수 없으니 세우지 않는다.
      if (hit(pin.rect, label, 4, true)) continue;
      bubbles.push({ label, x, y, pin, options: [...seats(x, y, label.w, label.h).filter(seat => inside(seat.rect)), pin] });
    }
    // 말풍선이 가리키는 점은 다른 말풍선이 덮지 않게 먼저 잡아 둔다. 핀끼리는 겹쳐도 되므로 핀으로 친다.
    for (const { label, x, y } of bubbles) placed.push([x - 6, y - 6, 12, 12, label, true]);
    const fixed = placed.length;
    // 핀은 이름 든 말풍선과 그 줄기만 피한다(핀끼리, 남의 점과는 겹칠 수 있다). 이름 든 말풍선은 모두 피한다.
    const free = (option, owner) => (option.state === "full"
      ? !hit(option.rect, owner, 4, true) && !hit(option.stem, owner, 0, true)
      : !hit(option.rect, owner, 4, false));
    let best = null, bestScore = -1, budget = SEARCH_BUDGET;
    const chosen = [];
    const walk = (index, score) => {
      if (index === bubbles.length) { if (score > bestScore) { bestScore = score; best = [...chosen]; } return; }
      if (score + bubbles.length - index <= bestScore) return; // 남은 것이 모두 이름을 얻어도 지금까지의 최선을 넘지 못한다
      const { label, options } = bubbles[index];
      for (const option of options) {
        if (budget <= 0 || bestScore === bubbles.length) return;
        if (!free(option, label)) continue;
        budget--;
        const pinned = option.state !== "full";
        placed.push([...option.rect, label, pinned], [...option.stem, label, pinned]); chosen.push(option);
        walk(index + 1, score + (pinned ? 0 : 1));
        chosen.pop(); placed.length -= 2;
      }
    };
    walk(0, 0);
    // 한도 안에 배치를 찾지 못하면 모두 핀으로 둔다. 핀끼리는 겹칠 수 있어 언제나 놓을 수 있다.
    best ??= bubbles.map(bubble => bubble.pin);
    const spots = new Map(bubbles.map((bubble, index) => [bubble.label, best[index]]));
    placed.length = fixed;
    for (const [label, spot] of spots) placed.push([...spot.rect, label, false], [...spot.stem, label, false]);
    // 이름표는 말풍선이 자리를 잡은 뒤 남는 곳에만 놓는다.
    for (const { label, x, y, inView } of items) {
      if (label.kind !== "name" || !inView || !(camera.dist < home.dist * 0.72)) continue;
      const rect = [x - label.w / 2, y - label.h / 2, label.w, label.h];
      if (inside(rect) && !hit(rect, label, 4, true)) { spots.set(label, { state: "full", rect }); placed.push([...rect, label, false]); }
    }
    return spots;
  }
  function layoutLabels() {
    if (labelsStale) measureLabels();
    const items = labels.map(label => {
      const c = toClip(mvp, ...label.anchor.pos);
      const x = (c[0] / c[3] * 0.5 + 0.5) * cssW, y = (1 - (c[1] / c[3] * 0.5 + 0.5)) * cssH;
      return { label, depth: c[3], x, y, inView: c[3] > 0 && x > 8 && x < cssW - 8 && y > 8 && y < cssH + 24 };
    });
    // 자리를 고르는 순서: 고른 건물, 장소가 많은 건물, 가까운 건물.
    const places = label => label.pin?.places.length ?? 0;
    items.sort((p, q) => (q.label.anchor.id === selected) - (p.label.anchor.id === selected) || places(q.label) - places(p.label) || p.depth - q.depth);
    const spots = arrange(items);
    // 자리는 CSS 변수로만 넘긴다(--map-x, --map-y, --map-w, --map-h). 모양은 campus-map.css가 정한다.
    const put = (node, values) => { for (const [name, value] of Object.entries(values)) node.style.setProperty(`--map-${name}`, `${value.toFixed(1)}px`); };
    for (const { label, x, y } of items) {
      const spot = spots.get(label), state = spot?.state ?? "off";
      if (state !== label.state) {
        label.el.classList.toggle("off", state === "off"); label.el.classList.toggle("compact", state === "compact");
        label.state = state;
      }
      if (spot) put(label.el, { x: spot.rect[0], y: spot.rect[1] });
      if (spot?.stem) {
        // 줄기와 점은 말풍선 테두리(1px) 안쪽을 기준으로 놓인다.
        const left = spot.rect[0] + 1, top = spot.rect[1] + 1;
        put(label.stem, { x: spot.stem[0] - left, y: spot.stem[1] - top, w: spot.stem[2], h: spot.stem[3] });
        put(label.point, { x: x - 4 - left, y: y - 4 - top });
      }
      if (label.kind === "bubble") label.el.classList.toggle("selected", label.anchor.id === selected);
    }
  }

  // ----- 장소 안내 (말풍선을 누르면 지도 아래에 열린다) -----
  function drawSheet() {
    const { pin } = openLabel;
    sheetTitle.textContent = pin.building;
    if (koreanScreen()) sheetTitle.removeAttribute("lang"); else sheetTitle.setAttribute("lang", "ko");
    sheetBody.replaceChildren(...pin.places.map(place => placeCard(place, "h5")), recheckLine());
  }
  function openSheet(label) {
    stopIntro();
    openLabel?.el.setAttribute("aria-expanded", "false");
    openLabel = label; selected = label.anchor.id;
    label.el.setAttribute("aria-expanded", "true");
    drawSheet();
    sheet.hidden = false;
    // 고른 건물을 가운데로 가져온다. 동작 줄이기에서는 움직이지 않고 바로 옮긴다.
    const to = { target: [label.anchor.pos[0], label.anchor.pos[1] - 3, label.anchor.pos[2]], dist: Math.min(camera.dist, home.dist * 0.62) };
    if (reduced()) { camera.target = to.target; camera.dist = to.dist; tween = null; } else tween = { t: 0, from: { target: [...camera.target], dist: camera.dist }, to };
    // 제목이 초점을 받아 낭독기가 건물 이름부터 읽는다.
    sheetTitle.focus();
    sheet.scrollIntoView?.({ block: "nearest" });
    invalidate();
  }
  function closeSheet(restoreFocus) {
    if (!openLabel) return;
    const label = openLabel;
    openLabel = null; selected = -1;
    label.el.setAttribute("aria-expanded", "false");
    sheet.hidden = true;
    sheetBody.replaceChildren();
    if (restoreFocus) (label.state === "off" ? canvas : label.el).focus();
    invalidate();
  }
  sheetClose.addEventListener("click", () => closeSheet(true));
  // Esc는 초점이 지도 묶음 안에 있고 장소 안내가 열려 있을 때만 받는다.
  root.addEventListener("keydown", event => {
    if (event.key !== "Escape" || !openLabel || event.defaultPrevented) return;
    event.preventDefault(); event.stopPropagation();
    closeSheet(true);
  });

  // ----- 글 목록 (WebGL을 쓸 수 없을 때) -----
  function drawList() {
    listBox.replaceChildren(...pins.map(pin => {
      const group = make("section", "campus-map-group");
      group.append(dataNode("h4", "campus-map-group-name", pin.building), ...pin.places.map(place => placeCard(place, "h5")));
      return group;
    }), recheckLine());
  }
  function showList() {
    pause();
    closeSheet(false);
    setMode("list");
    stage.hidden = true;
    drawList();
    listBox.hidden = false;
    showStatus("이 기기에서는 3D 지도를 그릴 수 없어 목록으로 보여 드려요.");
  }

  // ----- 조작 -----
  function stopIntro() {
    touched = true;
    if (!intro) return;
    intro = null;
  }
  function zoom(factor) { camera.dist = clamp(camera.dist * factor, 140, home.dist * 1.5); invalidate(); }
  function pan(dx, dy) {
    const s = 2 * camera.dist * Math.tan(FOV / 2) / cssH, c = camera.target, e = scene.extent;
    const right = [Math.cos(camera.az), -Math.sin(camera.az)], forward = [-Math.sin(camera.az), -Math.cos(camera.az)], depth = s / Math.max(Math.cos(camera.pol), 0.3);
    c[0] = clamp(c[0] - right[0] * dx * s + forward[0] * dy * depth, e.x0, e.x0 + e.w);
    c[2] = clamp(c[2] - right[1] * dx * s + forward[1] * dy * depth, -(e.y0 + e.h), -e.y0);
    c[1] = scene.heightAt(c[0], -c[2]);
    invalidate();
  }
  const pointers = new Map();
  const spread = () => { const [a, b] = [...pointers.values()]; return { d: Math.hypot(a.x - b.x, a.y - b.y), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; };
  const ready = () => mode === "map" && scene && home;
  canvas.addEventListener("pointerdown", event => {
    if (!ready()) return;
    try { canvas.setPointerCapture?.(event.pointerId); } catch { /* 잡지 못해도 끌기는 캔버스 안에서 이어진다. */ }
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    stopIntro(); tween = null;
  });
  canvas.addEventListener("pointermove", event => {
    const p = pointers.get(event.pointerId);
    if (!p || !ready()) return;
    if (pointers.size === 1) {
      const dx = event.clientX - p.x, dy = event.clientY - p.y;
      if (event.shiftKey || event.buttons === 2) pan(dx, dy);
      else {
        camera.az -= dx * 0.006;
        // 손가락을 세로로 밀면 페이지가 스크롤된다(touch-action: pan-y). 기울이기는 마우스·펜과 방향키로 한다.
        if (event.pointerType !== "touch") camera.pol = clamp(camera.pol - dy * 0.005, POL_MIN, POL_MAX);
      }
      p.x = event.clientX; p.y = event.clientY;
    } else if (pointers.size === 2) {
      const before = spread(); p.x = event.clientX; p.y = event.clientY; const after = spread();
      if (before.d > 0 && after.d > 0) zoom(before.d / after.d);
      pan(after.x - before.x, after.y - before.y);
    }
    invalidate();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) canvas.addEventListener(type, event => pointers.delete(event.pointerId));
  canvas.addEventListener("contextmenu", event => event.preventDefault());
  // 휠은 지도에 초점이 있거나 Ctrl(맥은 Command)을 누른 때만 확대로 쓴다. 그 밖에는 손대지 않아 페이지가 스크롤된다.
  canvas.addEventListener("wheel", event => {
    if (!ready() || !(event.ctrlKey || event.metaKey || doc.activeElement === canvas)) return;
    event.preventDefault(); stopIntro();
    zoom(Math.exp(event.deltaY * 0.0012));
  }, { passive: false });
  // 키는 캔버스가 초점을 가진 동안에만 온다. 다른 곳에 초점이 있을 때의 방향키·숫자 키는 건드리지 않는다.
  canvas.addEventListener("keydown", event => {
    if (!ready() || event.ctrlKey || event.metaKey || event.altKey) return;
    const act = {
      ArrowLeft: () => { camera.az += 0.12; }, ArrowRight: () => { camera.az -= 0.12; },
      ArrowUp: () => { camera.pol = clamp(camera.pol - 0.07, POL_MIN, POL_MAX); }, ArrowDown: () => { camera.pol = clamp(camera.pol + 0.07, POL_MIN, POL_MAX); },
      "+": () => zoom(0.8), "=": () => zoom(0.8), "-": () => zoom(1.25), 0: () => { tween = null; goHome(); },
    }[event.key];
    if (!act) return;
    event.preventDefault(); stopIntro(); act(); invalidate();
  });
  zoomIn.addEventListener("click", () => { if (ready()) { stopIntro(); zoom(0.75); } });
  zoomOut.addEventListener("click", () => { if (ready()) { stopIntro(); zoom(1.33); } });
  resetView.addEventListener("click", () => { if (ready()) { stopIntro(); tween = null; goHome(); invalidate(); } });

  // ----- 시작 -----
  function startMap() {
    gl = createContext();
    if (!gl) throw new Error("webgl");
    if (!resize()) throw new Error("size");
    setupGl();
    paint(themeNow());
    fitHome();
    buildLabels();
    setMode("map");
    // 처음 한 번, 살짝 돌면서 자리를 잡는다. 동작 줄이기에서는 바로 제자리에 놓는다.
    if (reduced()) { intro = null; goHome(); } else { intro = { t: 0 }; introPose(0); }
    invalidate();
  }
  async function loadJson(url) {
    const response = await window.fetch(url, { headers: { Accept: "application/json" }, signal: typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(30000) : undefined });
    if (!response.ok) throw new Error("status");
    return response.json();
  }
  // 지도 자료와 장소를 함께 받는다. 이미 받은 쪽은 다시 받지 않는다(다시 시도는 실패한 쪽만 받는다).
  async function load() {
    if (loading) return;
    loading = true;
    if (mode !== "map") setMode("loading");
    showStatus("지도를 불러오는 중이에요…");
    const [mapResult, pinResult] = await Promise.allSettled([
      mapData ?? loadJson(mapSrc).then(readMap),
      pins ?? loadJson(placesSrc).then(readPins),
    ]);
    if (mapResult.status === "fulfilled") mapData = mapResult.value;
    if (pinResult.status === "fulfilled") pins = pinResult.value;
    loading = false;
    settle();
  }
  // 받은 것으로 무엇을 보일지 정한다. 지도를 그릴 수 있으면 지도, 못 그리면 같은 장소의 글 목록이다.
  function settle() {
    if (mode !== "map" && mapData && !mapFailed) {
      const rect = canvas.getBoundingClientRect();
      // 받는 사이 채팅 화면으로 바뀌어 지도가 문서에서 빠져 있으면, 첫 화면으로 돌아왔을 때 이어서 시작한다.
      if (!(rect.width > 0 && rect.height > 0)) { waitingForSize = true; return; }
      try { startMap(); } catch { mapFailed = true; gl = null; glParts = null; scene = null; }
    } else if (mode === "map" && pins && !labels.some(label => label.kind === "bubble")) buildLabels();
    waitingForSize = false;
    if (mode === "map") {
      if (pins) showStatus(null); else showStatus("장소 안내를 불러오지 못했어요.", load);
      invalidate();
    } else if (pins) showList();
    else { setMode("failed"); showStatus("지도를 불러오지 못했어요.", load); }
  }

  // 색 테마와 화면 언어가 바뀌면 다시 그린다. 테마는 chat.js가 <html data-theme>에 적는다.
  if (typeof MutationObserver === "function" && doc.documentElement) {
    new MutationObserver(() => {
      if (mode !== "map" || contextLost) return;
      const next = themeNow();
      if (next === theme) return;
      try { paint(next); invalidate(); } catch { showFallback(); }
    }).observe(doc.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  }
  // 그리던 중에 그리기 장치가 더는 말을 듣지 않으면 글 목록으로 바꾼다.
  function showFallback() {
    pause();
    mapFailed = true; gl = null; glParts = null; scene = null;
    if (pins) showList(); else { closeSheet(false); setMode("failed"); stage.hidden = true; showStatus("지도를 불러오지 못했어요."); }
  }
  function reword() {
    if (statusNow) statusLine.textContent = say(statusNow.message);
    if (mode === "map") {
      buildLabelsKeepingOpen();
      if (openLabel) drawSheet();
      invalidate();
    } else if (mode === "list") drawList();
  }
  // 언어가 바뀌면 말풍선을 새로 만든다. 열려 있던 장소 안내는 같은 건물의 새 말풍선에 다시 잇는다.
  function buildLabelsKeepingOpen() {
    const openName = openLabel?.pin.building ?? null;
    buildLabels();
    openLabel = openName === null ? null : labels.find(label => label.kind === "bubble" && label.pin.building === openName) ?? null;
    if (openLabel) openLabel.el.setAttribute("aria-expanded", "true");
    else if (openName !== null) { selected = -1; sheet.hidden = true; sheetBody.replaceChildren(); }
  }
  if (typeof onLangChange === "function") onLangChange(reword);

  // 동작 줄이기를 켜는 순간: 도는 중이면 바로 제자리에 놓고, 건물로 다가가던 중이면 바로 도착시킨다.
  {
    const media = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    const changed = event => {
      if (!event.matches || mode !== "map") return;
      if (intro) { intro = null; goHome(); }
      if (tween) { camera.target = [...tween.to.target]; camera.dist = tween.to.dist; tween = null; }
      invalidate();
    };
    if (typeof media?.addEventListener === "function") media.addEventListener("change", changed);
    else media?.addListener?.(changed);
  }

  // 그리기 장치를 잃으면 멈추고, 되찾으면 다시 준비한다.
  canvas.addEventListener("webglcontextlost", event => { event.preventDefault(); contextLost = true; pause(); });
  canvas.addEventListener("webglcontextrestored", () => {
    contextLost = false;
    if (mode !== "map") return;
    try { setupGl(); paint(theme); invalidate(); } catch { showFallback(); }
  });

  // 보일 때만 그린다. 화면 밖으로 나가거나 탭이 가려지면 예약한 그리기를 버린다.
  doc.addEventListener?.("visibilitychange", () => { if (doc.hidden) pause(); else schedule(); });
  const resized = () => {
    if (waitingForSize) settle();
    else if (mode === "map" && resize()) schedule();
  };
  if (typeof ResizeObserver === "function") new ResizeObserver(resized).observe(canvas);
  else window.addEventListener?.("resize", resized);

  // 지도 묶음은 숨긴 채 시작한다(index.html). 이 스크립트가 돌아야 보인다.
  root.hidden = false;
  setMode("idle");
  const seen = showing => {
    onScreen = showing;
    if (!showing) { pause(); return; }
    if (mode === "idle") void load();
    else if (waitingForSize) settle();
    else schedule();
  };
  if (typeof IntersectionObserver === "function") {
    // 화면에 닿기 조금 전에 불러오기 시작한다. 여러 신호가 한꺼번에 오면 마지막 것이 지금 상태다.
    new IntersectionObserver(entries => seen(entries[entries.length - 1].isIntersecting === true), { rootMargin: "320px 0px" }).observe(root);
  } else seen(true);
})();
