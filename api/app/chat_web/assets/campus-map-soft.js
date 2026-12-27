// 캠퍼스 지도를 그래픽 기능(WebGL) 없이 그리는 계산. campus-map.js가 WebGL을 쓸 수 없을 때만 부른다.
//
// 그래픽 기능이 꺼지거나 막힌 브라우저(가속을 끈 PC, 원격·가상 PC, iPhone의 잠금 모드)에서도 같은 지도를 보이려는 것이다.
// WebGL이 하던 일을 그대로 계산한다. 도형(campus-map.js의 buildScene)과 땅 그림(drawGround)을 받아 화소마다 가장 가까운 면을
// 골라 색을 정하고, 한 장의 화소 값을 돌려준다. 빛·창·선택 강조의 식은 campus-map.js의 셰이더와 같다.
// 이 파일은 화면(DOM)을 건드리지 않는다. 언제 얼마나 곱게 그릴지는 campus-map.js가 정한다.
function createMapPainter() {
  "use strict";
  // 땅 그물(한 변 112점)에서 몇 점마다 하나를 쓸지. 표고 자료의 간격이 약 40 m라 약 29 m 간격으로 이어도 땅 모양은 거의 같다.
  const STEP = 3;
  let W = 0, H = 0, pixels = new Uint32Array(0), depth = new Float32Array(0);
  let land = null, levels = [], solid = null, lines = null, sun = null, view = null;
  // 지금 칠하는 면. kind: 0 한 색, 1 벽(창과 아래쪽 어둠), 2 땅. red·green·blue는 빛까지 곱한 색(0~255)이다.
  let kind = 0, colour = 0, red = 0, green = 0, blue = 0, lit = 1, house = -1;

  const byte = v => (v <= 0 ? 0 : v >= 255 ? 255 : v + 0.5 | 0);
  const pack = (r, g, b) => (byte(r) | byte(g) << 8 | byte(b) << 16 | 255 << 24) >>> 0;
  const sunlight = (x, y, z) => Math.min((sun.ambient + (1 - sun.ambient) * Math.max(x * sun.light[0] + y * sun.light[1] + z * sun.light[2], 0)) * sun.norm, 1.1);

  // 벽의 한 점. u는 가로로 몇째 창 칸, v는 땅에서 몇째 층이다(셰이더 SOLID_FS와 같은 식).
  function wall(u, v) {
    const dim = v >= 2.5 ? 1 : v <= 0 ? 0.8 : 0.8 + 0.08 * v;
    let r = red * dim, g = green * dim, b = blue * dim;
    if (view.windows > 0 && v > 0) {
      const bay = Math.floor(u), floor = Math.floor(v), x = u - bay, y = v - floor;
      if (x >= 0.2 && x <= 0.8 && y >= 0.3 && y <= 0.78) {
        let on = false;
        if (view.lamp) { const pick = Math.sin(bay * 1.7 + floor * 5.3 + house * 2.9) * 43.7585; on = pick - Math.floor(pick) >= 1 - view.lampShare; }
        const k = view.windows, s = on ? 255 : 255 * lit, c = on ? view.lamp : view.glass;
        r += (c[0] * s - r) * k; g += (c[1] * s - g) * k; b += (c[2] * s - b) * k;
      }
    }
    return pack(r, g, b);
  }

  // 화면에 놓인 삼각형 하나. a, b, c는 [x, y, 1/w, u/w, v/w]이고 x, y는 화소 한가운데가 정수인 자리다. 1/w가 클수록 가깝다.
  // 위에서 아래로 한 줄씩, 두 변 사이의 화소를 칠한다. 이웃한 삼각형은 함께 쓰는 변을 같은 식으로 계산해 틈이 생기지 않는다.
  function triangle(a, b, c) {
    let swap;
    if (a[1] > b[1]) { swap = a; a = b; b = swap; }
    if (b[1] > c[1]) { swap = b; b = c; c = swap; }
    if (a[1] > b[1]) { swap = a; a = b; b = swap; }
    const ax = a[0], ay = a[1], bx = b[0], by = b[1], cx = c[0], cy = c[1];
    const first = Math.max(0, Math.ceil(ay)), last = Math.min(H - 1, Math.floor(cy)), area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
    if (!(first <= last) || !area || Math.max(ax, bx, cx) < 0 || Math.min(ax, bx, cx) > W - 1) return;
    const across = i => ((b[i] - a[i]) * (cy - ay) - (c[i] - a[i]) * (by - ay)) / area, down = i => ((c[i] - a[i]) * (bx - ax) - (b[i] - a[i]) * (cx - ax)) / area;
    const kx = across(2), ky = down(2), ux = kind ? across(3) : 0, uy = kind ? down(3) : 0, vx = kind ? across(4) : 0, vy = kind ? down(4) : 0;
    const long = (cx - ax) / (cy - ay), upper = by > ay ? (bx - ax) / (by - ay) : 0, lower = cy > by ? (cx - bx) / (cy - by) : 0;
    // 땅 그림은 화면에서 줄어든 만큼 미리 줄여 둔 장에서 읽는다. 그래야 가는 길과 등고선이 어른거리지 않는다.
    const level = kind === 2 ? levels[Math.max(0, Math.min(levels.length - 1, Math.round(0.5 * Math.log2(land.texels / Math.abs(area)) - 0.2)))] : null;
    const S = level ? level.size : 0, T = level ? level.data : null, edge = S - 1.001;
    for (let y = first; y <= last; y++) {
      const x1 = ax + (y - ay) * long, x2 = y < by || cy === by ? ax + (y - ay) * upper : bx + (y - by) * lower;
      const left = Math.max(0, Math.ceil(x1 < x2 ? x1 : x2)), right = Math.min(W - 1, Math.floor(x1 < x2 ? x2 : x1));
      if (left > right) continue;
      const dx = left - ax, dy = y - ay, end = y * W + right;
      let i = y * W + left, k = a[2] + dx * kx + dy * ky;
      if (kind === 0) {
        for (; i <= end; i++, k += kx) if (k > depth[i]) { depth[i] = k; pixels[i] = colour; }
        continue;
      }
      let u = a[3] + dx * ux + dy * uy, v = a[4] + dx * vx + dy * vy;
      for (; i <= end; i++, k += kx, u += ux, v += vx) {
        if (!(k > depth[i])) continue;
        depth[i] = k;
        const w = 1 / k;
        if (kind === 1) { pixels[i] = wall(u * w, v * w); continue; }
        // 네 화소를 섞어 읽는다. 빨강·파랑과 초록을 나눠 한 번에 곱한다(무게의 합은 256).
        let fx = u * w * S - 0.5, fy = v * w * S - 0.5;
        fx = fx < 0 ? 0 : fx > edge ? edge : fx; fy = fy < 0 ? 0 : fy > edge ? edge : fy;
        const ix = fx | 0, iy = fy | 0, px = (fx - ix) * 256 | 0, py = (fy - iy) * 256 | 0, at = iy * S + ix;
        const d = px * py >> 8, n = px - d, m = py - d, o = 256 - px - py + d, p = T[at], q = T[at + 1], r = T[at + S], s = T[at + S + 1];
        pixels[i] = (4278190080
          | (Math.imul(p & 16711935, o) + Math.imul(q & 16711935, n) + Math.imul(r & 16711935, m) + Math.imul(s & 16711935, d)) >>> 8 & 16711935
          | (p >>> 8 & 255) * o + (q >>> 8 & 255) * n + (r >>> 8 & 255) * m + (s >>> 8 & 255) * d & 65280) >>> 0;
      }
    }
  }

  // 카메라 앞의 삼각형을 화면에 놓는다. corner는 꼭짓점 셋의 [x, y, w, u, v](화면으로 나누기 전)이고, 카메라에 너무 가까운 쪽은 잘라 낸다.
  const corner = [0, 1, 2].map(() => new Float64Array(5)), spot = [0, 1, 2, 3].map(() => new Float64Array(5));
  const put = (out, x, y, w, u, v) => { const k = 1 / w; out[0] = (x * k * 0.5 + 0.5) * W - 0.5; out[1] = (0.5 - y * k * 0.5) * H - 0.5; out[2] = k; out[3] = u * k; out[4] = v * k; };
  function face() {
    const near = view.near;
    let count = 0;
    for (let i = 0; i < 3; i++) {
      const p = corner[i], q = corner[(i + 1) % 3];
      if (p[2] >= near) put(spot[count++], p[0], p[1], p[2], p[3], p[4]);
      if ((p[2] >= near) !== (q[2] >= near)) {
        const t = (near - p[2]) / (q[2] - p[2]);
        put(spot[count++], p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, near, p[3] + (q[3] - p[3]) * t, p[4] + (q[4] - p[4]) * t);
      }
    }
    for (let i = 2; i < count; i++) triangle(spot[0], spot[i - 1], spot[i]);
  }
  // 세계 자리(x, h, z)를 카메라에서 본 자리로 옮긴다.
  function seen(out, x, h, z, u, v) {
    const m = view.mvp;
    out[0] = m[0] * x + m[4] * h + m[8] * z + m[12]; out[1] = m[1] * x + m[5] * h + m[9] * z + m[13]; out[2] = m[3] * x + m[7] * h + m[11] * z + m[15]; out[3] = u; out[4] = v;
  }

  function drawSolid() {
    for (let at = 0; at < solid.length; at += 36) {
      for (let i = 0; i < 3; i++) { const o = at + i * 12; seen(corner[i], solid[o], solid[o + 1], solid[o + 2], solid[o + 10], solid[o + 11]); }
      house = solid[at + 9];
      lit = sunlight(solid[at + 3], solid[at + 4], solid[at + 5]);
      const blend = house === view.selected ? 0.5 : house === view.hover ? 0.24 : 0, mix = i => (solid[at + 6 + i] + (view.accent[i] - solid[at + 6 + i]) * blend) * lit * 255;
      red = mix(0); green = mix(1); blue = mix(2);
      kind = solid[at + 10] >= 0 ? 1 : 0; colour = pack(red, green, blue);
      face();
    }
  }
  function drawLand() {
    const { side, pos, uv } = land;
    kind = 2;
    const point = (out, k) => seen(out, pos[k * 3], pos[k * 3 + 1], pos[k * 3 + 2], uv[k * 2], uv[k * 2 + 1]);
    for (let j = 0; j < side - 1; j++) for (let i = 0; i < side - 1; i++) {
      const a = j * side + i, b = a + 1, c = a + side, d = c + 1;
      point(corner[0], a); point(corner[1], b); point(corner[2], d); face();
      point(corner[0], a); point(corner[1], d); point(corner[2], c); face();
    }
  }
  // 지붕 둘레의 선. 바로 뒤의 지붕과 벽에 묻히지 않게 조금 앞에 있는 것으로 친다.
  function drawLines() {
    const thick = Math.max(1, Math.round(view.stroke)), [p, q] = corner, [s, e] = spot;
    for (let at = 0; at < lines.length; at += 24) {
      seen(p, lines[at], lines[at + 1], lines[at + 2], 0, 0); seen(q, lines[at + 12], lines[at + 13], lines[at + 14], 0, 0);
      if (p[2] < view.near || q[2] < view.near) continue;
      put(s, p[0], p[1], p[2], 0, 0); put(e, q[0], q[1], q[2], 0, 0);
      // 한 걸음이 한 화소보다 조금 짧아야 화소를 건너뛰지 않는다.
      const dx = e[0] - s[0], dy = e[1] - s[1], steps = Math.ceil(Math.max(Math.abs(dx), Math.abs(dy))) + 1;
      if (!(steps > 0)) continue;
      // 화면 안에 드는 구간만 걷는다.
      let from = 0, to = 1;
      for (const [start, move, limit] of [[s[0], dx, W], [s[1], dy, H]]) {
        if (!move) { if (start < -1 || start > limit) to = -1; continue; }
        const t0 = (-1 - start) / move, t1 = (limit - start) / move;
        from = Math.max(from, Math.min(t0, t1)); to = Math.min(to, Math.max(t0, t1));
      }
      const wide = Math.abs(dx) >= Math.abs(dy), ink = pack(lines[at + 6] * 255, lines[at + 7] * 255, lines[at + 8] * 255);
      for (let n = Math.ceil(from * steps), stop = Math.floor(to * steps); n <= stop; n++) {
        const t = n / steps, k = (s[2] + (e[2] - s[2]) * t) * 1.002, x0 = Math.round(s[0] + dx * t), y0 = Math.round(s[1] + dy * t);
        for (let w = 0; w < thick; w++) {
          const x = wide ? x0 : x0 + w, y = wide ? y0 + w : y0;
          if (x < 0 || y < 0 || x >= W || y >= H) continue;
          const i = y * W + x;
          if (k > depth[i]) pixels[i] = ink;
        }
      }
    }
  }

  return {
    // 그릴 것을 받는다. scene은 buildScene의 결과이고, ground는 땅 그림을 크기순으로 줄여 둔 장들이다
    // ([{ size, data }]. data는 화소 하나가 32비트인 Uint32Array이고 북쪽이 위, 햇빛은 이미 입힌 것이다). light는 해의 방향과 밝기다.
    load(scene, ground, light) {
      const { pos, uv } = scene.terrain, full = Math.round(Math.sqrt(pos.length / 3)), side = Math.floor((full - 1) / STEP) + 1;
      land = { side, pos: new Float32Array(side * side * 3), uv: new Float32Array(side * side * 2), texels: (ground[0].size * STEP / (full - 1)) ** 2 };
      for (let j = 0; j < side; j++) for (let i = 0; i < side; i++) {
        const from = (j * full + i) * STEP, to = j * side + i;
        for (let n = 0; n < 3; n++) land.pos[to * 3 + n] = pos[from * 3 + n];
        land.uv[to * 2] = uv[from * 2]; land.uv[to * 2 + 1] = 1 - uv[from * 2 + 1];
      }
      levels = ground; solid = scene.solid; lines = scene.lines; sun = light;
    },
    // 한 장을 그려 화소 값(RGBA)을 돌려준다. 돌려준 배열은 다음 장을 그릴 때 다시 쓴다.
    // look: { width, height, mvp, near, clear, selected, hover, accent, glass, lamp, lampShare, windows, stroke }. 색은 0~1의 세 값이다.
    draw(look) {
      view = look; W = look.width; H = look.height;
      const count = W * H;
      if (pixels.length < count) { pixels = new Uint32Array(count); depth = new Float32Array(count); }
      pixels.fill(pack(...look.clear.map(v => v * 255)), 0, count); depth.fill(0, 0, count);
      drawSolid(); drawLand(); drawLines();
      return new Uint8ClampedArray(pixels.buffer, 0, count * 4);
    },
  };
}
