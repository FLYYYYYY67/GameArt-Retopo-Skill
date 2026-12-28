function decodeMesh(buf) {
  const [nv, nt] = new Uint32Array(buf, 0, 2);
  return {
    nv,
    nt,
    p: new Float32Array(buf, 8, nv * 7),
    f: new (nv > 65535 ? Uint32Array : Uint16Array)(buf, 8 + nv * 28, nt * 4),
  };
}
function drawObject(mesh, W, H, opt) {
  const { nv, nt, p, f } = mesh;
  const data = new Uint8ClampedArray(W * H * 4),
    depth = new Float32Array(W * H);
  depth.fill(-999);
  const pp = new Float32Array(nv * 7),
    ca = Math.cos(opt.yaw),
    sa = Math.sin(opt.yaw),
    cb = Math.cos(opt.elev),
    sb = Math.sin(opt.elev);
  const scale = Math.min(W, H) * opt.zoom,
    cx = W * (0.5 + opt.panX),
    cy = H * (0.5 + opt.panY);
  const lum = opt.wire ? 1 : 0;
  for (let i = 0; i < pp.length; i += 7) {
    const u = p[i] * ca + p[i + 1] * sa,
      v = p[i] * sa - p[i + 1] * ca,
      w = p[i + 2];
    pp[i] = cx + u * scale;
    pp[i + 1] = cy - (w * cb - v * sb) * scale;
    pp[i + 2] = w * sb + v * cb;
    const nx = p[i + 3] * ca + p[i + 4] * sa,
      vv = p[i + 3] * sa - p[i + 4] * ca;
    pp[i + 3] = nx;
    pp[i + 4] = p[i + 5] * cb - vv * sb;
    pp[i + 5] = p[i + 5] * sb + vv * cb;
    pp[i + 6] = p[i + 6];
  }
  const line = opt.line || 0.52,
    aa = opt.aa || 0.75;
  for (let t = 0; t < nt * 4; t += 4) {
    const a = f[t] * 7,
      b = f[t + 1] * 7,
      c = f[t + 2] * 7,
      edge = f[t + 3];
    const ax = pp[a],
      ay = pp[a + 1],
      bx = pp[b],
      by = pp[b + 1],
      cx = pp[c],
      cy = pp[c + 1];
    const x0 = Math.max(0, Math.ceil(Math.min(ax, bx, cx))),
      x1 = Math.min(W - 1, Math.floor(Math.max(ax, bx, cx)));
    const y0 = Math.max(0, Math.ceil(Math.min(ay, by, cy))),
      y1 = Math.min(H - 1, Math.floor(Math.max(ay, by, cy)));
    const det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy);
    if (Math.abs(det) < 1e-8 || x0 > x1 || y0 > y1) continue;
    const ua = (by - cy) / det,
      va = (cx - bx) / det,
      ub = (cy - ay) / det,
      vb = (ax - cx) / det;
    const da = lum && edge & 1 ? 1 / Math.hypot(ua, va) : 1e9,
      db = lum && edge & 2 ? 1 / Math.hypot(ub, vb) : 1e9,
      dc = lum && edge & 4 ? 1 / Math.hypot(ua + ub, va + vb) : 1e9;
    let fx, fy, fz;
    if (opt.flat) {
      fx = (by - ay) * (pp[c + 2] - pp[a + 2]) - (cy - ay) * (pp[b + 2] - pp[a + 2]);
      fy = (bx - ax) * (pp[c + 2] - pp[a + 2]) - (cx - ax) * (pp[b + 2] - pp[a + 2]);
      fz = det / scale;
      if (fz < 0) {
        fx = -fx;
        fy = -fy;
        fz = -fz;
      }
    }
    for (let y = y0; y <= y1; y++) {
      let A = ua * (x0 - cx) + va * (y - cy),
        B = ub * (x0 - cx) + vb * (y - cy);
      for (let x = x0; x <= x1; x++, A += ua, B += ub) {
        let C = 1 - A - B;
        if (A < -1e-6 || B < -1e-6 || C < -1e-6) continue;
        const z = pp[a + 2] * A + pp[b + 2] * B + pp[c + 2] * C,
          idx = y * W + x;
        if (z < depth[idx]) continue;
        depth[idx] = z;
        let nx = opt.flat ? fx : pp[a + 3] * A + pp[b + 3] * B + pp[c + 3] * C;
        let ny = opt.flat ? fy : pp[a + 4] * A + pp[b + 4] * B + pp[c + 4] * C;
        let nz = opt.flat ? fz : pp[a + 5] * A + pp[b + 5] * B + pp[c + 5] * C;
        const inv = 1 / Math.sqrt(nx * nx + ny * ny + nz * nz + 1e-14);
        nx *= inv;
        ny *= inv;
        nz *= inv;
        const ao = pp[a + 6] * A + pp[b + 6] * B + pp[c + 6] * C;
        const k = Math.max(0, -0.61 * nx + 0.72 * ny + 0.49 * nz + 0.15);
        const rim = Math.max(0, 0.92 * nx + 0.48 * ny - 0.34 * nz);
        let spec = Math.max(0, -0.376 * nx + 0.46 * ny + 0.805 * nz);
        const fill = Math.max(0, -0.73 * nx + 0.27 * ny - 0.54 * nz);
        spec *= spec;
        spec *= spec;
        spec *= spec;
        spec *= spec;
        let br =
          (0.155 + 0.07 * ny + 0.74 * k + 0.21 * spec + 0.52 * fill * fill * fill) * ao * ao +
          0.012;
        const edgeLight = rim * rim * rim * ao * 0.79;
        let r, g, bv;
        if (lum) {
          const lineDist = Math.min(A * da, B * db, C * dc);
          const weight = Math.max(0, Math.min(1, (line + aa * 0.5 - lineDist) / aa));
          let l = Math.sqrt(br + edgeLight);
          r = 10 + 34 * l + (96 + 63 * l) * weight;
          g = 24 + 69 * l + (112 + 51 * l) * weight;
          bv = 30 + 73 * l + (103 + 47 * l) * weight;
          if (opt.highlight && edge > 7) {
            const d = Math.min(
              edge & 8 ? A * da : 1e9,
              edge & 16 ? B * db : 1e9,
              edge & 32 ? C * dc : 1e9,
            );
            const strength = Math.max(0, Math.min(1, (line * 1.45 + aa * 0.5 - d) / aa));
            const glint = 0.85 + 0.15 * l;
            r += (255 * glint - r) * strength;
            g += (185 * glint - g) * strength;
            bv += (89 * glint - bv) * strength;
          }
        } else {
          r = 223 * Math.sqrt(br + 0.51 * edgeLight);
          g = 199 * Math.sqrt(br + 0.062 + 0.96 * edgeLight) * (0.87 + 0.13 * ao);
          bv = 169 * Math.sqrt(br + 0.142 + 1.68 * edgeLight) * (0.82 + 0.18 * ao);
        }
        const j = idx * 4;
        data[j] = r;
        data[j + 1] = g;
        data[j + 2] = bv;
        data[j + 3] = 255;
      }
    }
  }
  return data;
}
if (typeof module !== "undefined") module.exports = { decodeMesh, drawObject };
