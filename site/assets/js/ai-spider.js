/* ИИ-паук: процедуралык жөргөмүш (8 бут, чыныгы басуу) + «жиптер» жана түйүндөр.
   Canvas компоненттин үстүндө турат (pointer-events: none). Өз дизайн — AITRADING.KG стили. */
(function () {
  "use strict";

  var TAU = Math.PI * 2;
  var COLORS = { mint: "92,232,170", yellow: "255,204,21", blue: "110,160,255", pink: "255,92,170", red: "255,107,107", white: "235,242,250" };

  function lerp(a, b, t) { return a + (b - a) * t; }
  function dist(a, b) { return Math.hypot(a.x - b.x, a.y - b.y); }

  function Spider(host, opts) {
    opts = opts || {};
    var self = this;
    this.host = host;
    this.s = opts.scale || 1;
    // 06.12: көрүнүшү (skin) — neon (демейки, автор тандады) | classic | eye | tunduk.
    // Сынап көрүү үчүн гана: ?spider=eye (сакталбайт — кийинки ачууда кайра демейки)
    var qs = (location.search.match(/[?&]spider=(\w+)/) || [])[1];
    try { localStorage.removeItem("aitrading-spider"); } catch (e) { /* жеке режим */ }   // мурунку сыноолордун изи
    this.skin = opts.skin || qs || Spider.DEFAULT_SKIN;
    if (!SKINS[this.skin]) this.skin = Spider.DEFAULT_SKIN;
    this.trail = [];
    this.cv = document.createElement("canvas");
    this.cv.className = "aia-fx";
    host.appendChild(this.cv);
    this.ctx = this.cv.getContext("2d");
    // 08.12 ылдамдык: телефондо (сенсор/тар экран/аз кыймыл/алсыз түзмөк) — «жеңил» режим:
    // пикселдер аз (DPR ≤ 1.5) жана canvas'тын shadowBlur жаркыроосу жок (ал телефондо эң кымбат).
    var mq = function (q) { try { return window.matchMedia(q).matches; } catch (e) { return false; } };
    this.lite = mq("(pointer: coarse)") || mq("(max-width: 767.98px)") || mq("(prefers-reduced-motion: reduce)") ||
      (navigator.deviceMemory && navigator.deviceMemory <= 4) || !!(navigator.connection && navigator.connection.saveData);
    this.dpr = Math.min(this.lite ? 1.5 : 2, window.devicePixelRatio || 1);
    if (this.lite) {
      try { Object.defineProperty(this.ctx, "shadowBlur", { get: function () { return 0; }, set: function () {}, configurable: true }); } catch (e) { /* эски браузер */ }
    }
    this.idleGap = this.lite ? 125 : 40;     // тынч турганда кадр аралыгы, мс (8 / 25 кадр/с)
    this.lastDraw = 0;
    this.w = 0; this.h = 0;
    this.pos = { x: 60, y: -60 };
    this.target = { x: 60, y: -60 };
    this.dir = Math.PI / 2;
    this.speed = 430;
    this.talking = false;
    this.threads = [];
    this.anchor = null;          // түшүү жиби (жогорудан)
    this.onFrame = null;
    this.waiters = [];
    var L = 22 * this.s;
    this.L1 = L; this.L2 = L * 1.15;
    var angs = [40, 75, 110, 145];
    this.legs = [];
    [-1, 1].forEach(function (side) {
      angs.forEach(function (a, i) {
        self.legs.push({ a: side * a * Math.PI / 180, side: side, group: (i + (side > 0 ? 1 : 0)) % 2, foot: { x: self.pos.x, y: self.pos.y }, from: null, to: null, t: 1 });
      });
    });
    this.resize();
    if ("ResizeObserver" in window) new ResizeObserver(function () { self.resize(); }).observe(host);
    this.last = performance.now();
    this.visible = true;
    if ("IntersectionObserver" in window) new IntersectionObserver(function (e) { self.visible = e[0].isIntersecting; self.kick(); }).observe(host);
    this.lastFrame = 0;
    // 08.12 ылдамдык: кадр циклы экранда көрүнгөндө гана иштейт; тынч турганда — сейрек (idleGap).
    // Мурда rAF токтобой айланып, паук көрүнбөсө да баракты ар бир кадрда кайра эсептетчү.
    this.rafOn = false;
    var loop = function (now) { self.rafOn = false; self.lastFrame = performance.now(); self.frame(now); self.kick(); };
    this.kick = function () {
      if (self.rafOn || !self.visible || document.hidden) return;
      self.rafOn = true;
      if (self.busyNow()) requestAnimationFrame(loop);
      else setTimeout(function () { requestAnimationFrame(loop); }, self.idleGap);
    };
    document.addEventListener("visibilitychange", function () { self.kick(); });
    this.kick();
    // запас: rAF токтоп калса (фондогу вкладка, кадрлар сейрек) — логика баары бир алга жылат
    setInterval(function () { if (performance.now() - self.lastFrame > 300) self.frame(performance.now()); self.kick(); }, 100);
  }

  Spider.prototype.resize = function () {
    var w = this.host.clientWidth, h = this.host.clientHeight;
    if (w === this.w && h === this.h) return;
    this.w = w; this.h = h;
    this.cv.width = Math.round(w * this.dpr);
    this.cv.height = Math.round(h * this.dpr);
    this.cv.style.width = w + "px";
    this.cv.style.height = h + "px";
  };

  Spider.prototype.ideal = function (leg) {
    var a = this.dir + leg.a, r = (this.L1 + this.L2) * 0.78;
    return { x: this.pos.x + Math.cos(a) * r, y: this.pos.y + Math.sin(a) * r };
  };

  /* Жылуу: максаттуу чекитке жеткенде Promise чечилет */
  Spider.prototype.moveTo = function (x, y, speedMul) {
    var self = this;
    x = Math.max(16, Math.min(this.w - 16, x));
    y = Math.max(16, Math.min(this.h - 16, y));
    this.target = { x: x, y: y };
    this.curSpeed = this.speed * (speedMul || 1);
    return new Promise(function (res) { self.waiters.push(res); });
  };
  Spider.prototype.place = function (x, y) {
    var self = this;
    this.pos = { x: x, y: y }; this.target = { x: x, y: y };
    this.legs.forEach(function (l) { l.foot = self.ideal(l); l.t = 1; });
  };
  Spider.prototype.dropTo = function (x, y) {
    this.place(x, -30);
    this.anchor = { x: x, y: 0 };
    var self = this;
    return this.moveTo(x, y, 0.8).then(function () { setTimeout(function () { self.anchor = null; }, 500); });
  };

  /* Жиптер */
  Spider.prototype.thread = function (x, y, opt) {
    opt = opt || {};
    this.threads.push({ follow: opt.from ? null : true, ax: opt.from ? opt.from.x : null, ay: opt.from ? opt.from.y : null, bx: x, by: y,
      col: COLORS[opt.color || "white"], label: opt.label || "", t0: performance.now(), life: opt.life || 2600, grow: 260 });
  };
  Spider.prototype.burst = function (n, rad, color) {
    for (var i = 0; i < n; i++) {
      var a = Math.random() * TAU, r = rad * (0.45 + Math.random() * 0.55);
      this.thread(this.pos.x + Math.cos(a) * r, this.pos.y + Math.sin(a) * r, { color: color || (i % 3 ? "mint" : "yellow"), life: 1400 + Math.random() * 600 });
    }
  };
  Spider.prototype.clear = function () { this.threads = []; };

  /* ---------- Кадр ---------- */
  Spider.prototype.frame = function (now) {
    var dt = Math.max(0, Math.min(0.05, (now - this.last) / 1000));
    this.last = Math.max(this.last, now);
    if (!this.visible) return;
    this.update(dt, now);
    if (document.hidden) return;                       // фондо: логика алга жылат, чийүү жок
    // Тынч турганда (жылбайт, жип жок, сүйлөбөйт) — сейрек чийебиз: процессор жана батарея үчүн
    if (!this.busyNow() && now - this.lastDraw < this.idleGap - 30) return;
    this.lastDraw = now;
    this.draw(now);
    if (this.onFrame) this.onFrame(this.pos.x, this.pos.y);
  };
  Spider.prototype.busyNow = function () {
    if (this.talking || this.anchor || this.threads.length) return true;
    if (Math.hypot(this.target.x - this.pos.x, this.target.y - this.pos.y) > 1.5) return true;
    for (var i = 0; i < this.legs.length; i++) if (this.legs[i].t < 1) return true;
    var t0 = this.trail[0];
    return !!(t0 && Math.abs(t0.x - this.pos.x) + Math.abs(t0.y - this.pos.y) > 0.5);
  };

  Spider.prototype.update = function (dt, now) {
    var self = this;
    var dx = this.target.x - this.pos.x, dy = this.target.y - this.pos.y, d = Math.hypot(dx, dy);
    var moving = d > 1.5;
    if (moving) {
      var sp = Math.min(this.curSpeed || this.speed, d * 7 + 40);
      var k = Math.min(1, sp * dt / d);
      this.pos.x += dx * k; this.pos.y += dy * k;
      var want = Math.atan2(dy, dx), da = ((want - this.dir + Math.PI * 3) % TAU) - Math.PI;
      this.dir += da * Math.min(1, dt * 10);
    } else if (this.waiters.length) {
      var w = this.waiters; this.waiters = [];
      w.forEach(function (r) { r(); });
    }
    if (!moving) this.dir += Math.sin(now / 900) * 0.002;     // тынч дем алуу
    // Бут басуу: эки топ алмак-салмак
    var stepping = [0, 0], reach = this.L1 + this.L2;
    var stepDur = moving ? Math.max(0.055, Math.min(0.11, 0.11 * 300 / ((this.curSpeed || this.speed)))) : 0.11;
    this.legs.forEach(function (l) { if (l.t < 1) stepping[l.group]++; });
    this.legs.forEach(function (l) {
      if (l.t < 1) {
        l.t = Math.min(1, l.t + dt / stepDur);
        var e = l.t * l.t * (3 - 2 * l.t);
        l.foot = { x: lerp(l.from.x, l.to.x, e), y: lerp(l.from.y, l.to.y, e) };
        l.lift = Math.sin(l.t * Math.PI);
        return;
      }
      var ideal = self.ideal(l);
      var far = dist(l.foot, ideal);
      if (far > reach * 1.6 || (far > self.L1 * 0.85 && !stepping[1 - l.group])) {
        l.from = { x: l.foot.x, y: l.foot.y };
        l.to = { x: ideal.x + dx * 0.08, y: ideal.y + dy * 0.08 };
        l.t = 0;
        stepping[l.group]++;
      }
    });
  };

  Spider.prototype.draw = function (now) {
    var c = this.ctx;
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    c.clearRect(0, 0, this.w, this.h);
    this.trail.push({ x: this.pos.x, y: this.pos.y });
    if (this.trail.length > 26) this.trail.shift();
    c.save();
    (SKINS[this.skin] || SKINS.classic).call(this, c, now);
    c.restore();
  };

  /* Бут геометриясы: жамбаш → тизе → таман (баардык көрүнүштөргө жалпы) */
  Spider.prototype.legGeom = function (l) {
    var s = this.s, ha = this.dir + l.a, hip = { x: this.pos.x + Math.cos(ha) * 6 * s, y: this.pos.y + Math.sin(ha) * 6 * s };
    var reach = this.L1 + this.L2, f = l.foot, d0 = Math.max(1, dist(hip, f));
    if (d0 > reach * 1.15) f = { x: hip.x + (f.x - hip.x) / d0 * reach * 1.15, y: hip.y + (f.y - hip.y) / d0 * reach * 1.15 };
    var d = Math.max(1, dist(hip, f)), mx = (hip.x + f.x) / 2, my = (hip.y + f.y) / 2;
    var h = Math.sqrt(Math.max(0, (reach / 2) * (reach / 2) - (d / 2) * (d / 2))) * 0.9 + (l.lift || 0) * 6;
    var nx = -(f.y - hip.y) / d * l.side, ny = (f.x - hip.x) / d * l.side;
    return { hip: hip, knee: { x: mx + nx * h, y: my + ny * h }, foot: f, lift: l.lift || 0 };
  };

  /* Жиптер: style = { glow, pulse (жип боюнча агып бараткан маалымат), dash, node: "dot"|"diamond"|"ring" } */
  Spider.prototype.drawThreads = function (c, now, st) {
    var self = this;
    this.threads = this.threads.filter(function (t) { return now - t.t0 < t.life; });
    this.threads.forEach(function (t) {
      var age = now - t.t0, g = Math.min(1, age / t.grow), fade = 1 - Math.max(0, (age - t.life * 0.65) / (t.life * 0.35));
      var ax = t.follow ? self.pos.x : t.ax, ay = t.follow ? self.pos.y : t.ay;
      var ex = lerp(ax, t.bx, g), ey = lerp(ay, t.by, g);
      c.save();
      if (st.glow) { c.shadowColor = "rgba(" + t.col + ",0.9)"; c.shadowBlur = st.glow; }
      if (st.dash) { c.setLineDash(st.dash); c.lineDashOffset = -now / 40; }
      c.strokeStyle = "rgba(" + t.col + "," + (0.8 * fade).toFixed(3) + ")";
      c.lineWidth = st.width || 1.1;
      c.beginPath(); c.moveTo(ax, ay); c.lineTo(ex, ey); c.stroke();
      c.setLineDash([]);
      if (st.pulse && g > 0.3) {            // жип боюнча жылган жарык чекиттер
        for (var k = 0; k < 2; k++) {
          var q = ((now / 700) + k * 0.5 + (t.t0 % 1000) / 1000) % 1;
          c.fillStyle = "rgba(255,255,255," + (0.9 * fade).toFixed(3) + ")";
          c.beginPath(); c.arc(lerp(ax, ex, q), lerp(ay, ey, q), 1.6, 0, TAU); c.fill();
        }
      }
      if (g >= 1) {
        var r = 2.8, pul = 5 + 3 * Math.sin(age / 120);
        c.fillStyle = "rgba(" + t.col + "," + fade.toFixed(3) + ")";
        if (st.node === "diamond") {
          c.beginPath(); c.moveTo(t.bx, t.by - 4.5); c.lineTo(t.bx + 4.5, t.by); c.lineTo(t.bx, t.by + 4.5); c.lineTo(t.bx - 4.5, t.by); c.closePath(); c.fill();
          c.strokeStyle = "rgba(" + t.col + "," + (0.55 * fade).toFixed(3) + ")";
          c.beginPath(); c.moveTo(t.bx, t.by - pul - 3); c.lineTo(t.bx + pul + 3, t.by); c.lineTo(t.bx, t.by + pul + 3); c.lineTo(t.bx - pul - 3, t.by); c.closePath(); c.stroke();
        } else if (st.node === "ring") {
          c.strokeStyle = "rgba(" + t.col + "," + fade.toFixed(3) + ")"; c.lineWidth = 1.4;
          c.beginPath(); c.arc(t.bx, t.by, 4, 0, TAU); c.stroke();
          c.beginPath(); c.arc(t.bx, t.by, 1.6, 0, TAU); c.fill();
          c.strokeStyle = "rgba(" + t.col + "," + (0.45 * fade).toFixed(3) + ")";
          c.beginPath(); c.arc(t.bx, t.by, pul + 4, now / 260, now / 260 + 2.2); c.stroke();
          c.beginPath(); c.arc(t.bx, t.by, pul + 4, now / 260 + 3.14, now / 260 + 5.3); c.stroke();
        } else {
          c.beginPath(); c.arc(t.bx, t.by, r, 0, TAU); c.fill();
          c.strokeStyle = "rgba(" + t.col + "," + (0.5 * fade).toFixed(3) + ")";
          c.beginPath(); c.arc(t.bx, t.by, pul, 0, TAU); c.stroke();
        }
        c.shadowBlur = 0;
        if (t.label) {
          c.font = "700 10px Inter, Segoe UI, sans-serif";
          var tw = c.measureText(t.label).width, lx = Math.min(self.w - tw - 10, t.bx + 9), ly = t.by - 9;
          c.fillStyle = "rgba(7,11,18," + (0.88 * fade).toFixed(3) + ")";
          if (c.roundRect) { c.beginPath(); c.roundRect(lx - 5, ly - 11, tw + 10, 16, 5); c.fill(); } else c.fillRect(lx - 5, ly - 11, tw + 10, 16);
          c.strokeStyle = "rgba(" + t.col + "," + (0.5 * fade).toFixed(3) + ")"; c.lineWidth = 1;
          if (c.roundRect) { c.beginPath(); c.roundRect(lx - 5, ly - 11, tw + 10, 16, 5); c.stroke(); }
          c.fillStyle = "rgba(" + t.col + "," + fade.toFixed(3) + ")";
          c.fillText(t.label, lx, ly + 1);
        }
      }
      c.restore();
    });
    if (this.anchor) {
      c.strokeStyle = "rgba(235,242,250,0.55)"; c.lineWidth = 1;
      c.beginPath(); c.moveTo(this.anchor.x, 0); c.lineTo(this.pos.x, this.pos.y); c.stroke();
    }
  };

  var SKINS = {};

  /* ===== classic — мурунку паук (өзгөрүүсүз) ===== */
  SKINS.classic = function (c, now) {
    var s = this.s, self = this;

    this.drawThreads(c, now, { node: "dot" });

    // буттар (эки муун, «тизе» сыртка)
    this.legs.forEach(function (l) {
      var ha = self.dir + l.a, hip = { x: self.pos.x + Math.cos(ha) * 6 * s, y: self.pos.y + Math.sin(ha) * 6 * s };
      var reach = self.L1 + self.L2, f = l.foot, d0 = Math.max(1, dist(hip, f));
      if (d0 > reach * 1.15) f = { x: hip.x + (f.x - hip.x) / d0 * reach * 1.15, y: hip.y + (f.y - hip.y) / d0 * reach * 1.15 };
      var d = Math.max(1, dist(hip, f)), mx = (hip.x + f.x) / 2, my = (hip.y + f.y) / 2;
      var h = Math.sqrt(Math.max(0, (reach / 2) * (reach / 2) - (d / 2) * (d / 2))) * 0.9 + (l.lift || 0) * 6;
      var nx = -(f.y - hip.y) / d * l.side, ny = (f.x - hip.x) / d * l.side;
      var knee = { x: mx + nx * h, y: my + ny * h };
      c.strokeStyle = "rgba(92,232,170,0.95)"; c.lineWidth = 1.8 * s; c.lineCap = "round";
      c.beginPath(); c.moveTo(hip.x, hip.y); c.lineTo(knee.x, knee.y); c.lineTo(f.x, f.y); c.stroke();
      c.fillStyle = "#ffcc15";
      c.beginPath(); c.arc(knee.x, knee.y, 1.6 * s, 0, TAU); c.fill();
    });

    // дене
    var pulse = this.talking ? 1 + 0.18 * Math.sin(now / 70) : 1 + 0.05 * Math.sin(now / 400);
    var R = 9 * s * pulse;
    var gl = c.createRadialGradient(this.pos.x, this.pos.y, 0, this.pos.x, this.pos.y, R * 3.2);
    gl.addColorStop(0, "rgba(92,232,170,0.55)"); gl.addColorStop(1, "rgba(92,232,170,0)");
    c.fillStyle = gl; c.beginPath(); c.arc(this.pos.x, this.pos.y, R * 3.2, 0, TAU); c.fill();
    var bx = this.pos.x - Math.cos(this.dir) * R * 0.9, by = this.pos.y - Math.sin(this.dir) * R * 0.9;
    c.fillStyle = "#1b8f63"; c.beginPath(); c.arc(bx, by, R * 0.95, 0, TAU); c.fill();          // курсак
    var bg = c.createRadialGradient(this.pos.x - 2, this.pos.y - 2, 1, this.pos.x, this.pos.y, R);
    bg.addColorStop(0, "#b8ffe1"); bg.addColorStop(1, "#2fbf86");
    c.fillStyle = bg; c.beginPath(); c.arc(this.pos.x, this.pos.y, R * 0.8, 0, TAU); c.fill();   // баш
    c.strokeStyle = "rgba(255,204,21,0.9)"; c.lineWidth = 1.4;
    c.beginPath(); c.arc(this.pos.x, this.pos.y, R * 0.8 + 2.5, now / 300, now / 300 + 4.2); c.stroke();
    var ex = Math.cos(this.dir), ey = Math.sin(this.dir), px = -ey, py = ex;
    c.fillStyle = "#0a1220";
    [-1, 1].forEach(function (k) { c.beginPath(); c.arc(self.pos.x + ex * R * 0.35 + px * k * R * 0.28, self.pos.y + ey * R * 0.35 + py * k * R * 0.28, 1.7 * s, 0, TAU); c.fill(); });
  };

  function ell(c, x, y, rx, ry, rot) { c.beginPath(); c.ellipse(x, y, rx, ry, rot, 0, TAU); }
  function breath(sp, now) { return sp.talking ? 1 + 0.16 * Math.sin(now / 70) : 1 + 0.05 * Math.sin(now / 420); }

  /* ===== A. neon — неон-кристалл: жаркыраган буттар, кырдуу курсак, 8 көз, из ===== */
  SKINS.neon = function (c, now) {
    var s = this.s, self = this, P = this.pos, dir = this.dir, k = breath(this, now);
    this.drawThreads(c, now, { glow: 8, pulse: true, width: 1.3, node: "dot" });
    // из (trail)
    this.trail.forEach(function (p, i) {
      var a = i / self.trail.length;
      c.fillStyle = "rgba(92,232,170," + (a * 0.22).toFixed(3) + ")";
      c.beginPath(); c.arc(p.x, p.y, 1 + a * 3 * s, 0, TAU); c.fill();
    });
    // аура + орбитадагы бөлүкчөлөр
    var R = 12.5 * s * k;
    var gl = c.createRadialGradient(P.x, P.y, 0, P.x, P.y, R * 4);
    gl.addColorStop(0, "rgba(64,240,255,0.35)"); gl.addColorStop(0.5, "rgba(92,232,170,0.12)"); gl.addColorStop(1, "rgba(92,232,170,0)");
    c.fillStyle = gl; c.beginPath(); c.arc(P.x, P.y, R * 4, 0, TAU); c.fill();
    for (var i = 0; i < 3; i++) {
      var oa = now / 600 + i * TAU / 3, orr = R * 2.4;
      c.fillStyle = i ? "rgba(64,240,255,0.9)" : "rgba(255,204,21,0.95)";
      c.beginPath(); c.arc(P.x + Math.cos(oa) * orr, P.y + Math.sin(oa) * orr * 0.55, 1.6 * s, 0, TAU); c.fill();
    }
    // буттар: жоон → ичке, градиент, жаркыроо
    c.lineCap = "round"; c.shadowColor = "rgba(64,240,255,0.9)"; c.shadowBlur = 7;
    this.legs.forEach(function (l) {
      var g = self.legGeom(l), gr = c.createLinearGradient(g.hip.x, g.hip.y, g.foot.x, g.foot.y);
      gr.addColorStop(0, "#40f0ff"); gr.addColorStop(1, "#5ce8aa");
      c.strokeStyle = gr;
      c.lineWidth = 2.6 * s; c.beginPath(); c.moveTo(g.hip.x, g.hip.y); c.lineTo(g.knee.x, g.knee.y); c.stroke();
      c.lineWidth = 1.4 * s; c.beginPath(); c.moveTo(g.knee.x, g.knee.y); c.lineTo(g.foot.x, g.foot.y); c.stroke();
      c.fillStyle = "#eafffa"; c.beginPath(); c.arc(g.knee.x, g.knee.y, 1.7 * s, 0, TAU); c.fill();
      c.fillStyle = "rgba(64,240,255," + (0.5 + g.lift * 0.5).toFixed(2) + ")"; c.beginPath(); c.arc(g.foot.x, g.foot.y, 1.4 * s, 0, TAU); c.fill();
    });
    c.shadowBlur = 0;
    // курсак — кырдуу кристалл
    var ex = Math.cos(dir), ey = Math.sin(dir), bx = P.x - ex * R * 1.25, by = P.y - ey * R * 1.25;
    c.save(); c.translate(bx, by); c.rotate(dir);
    var ab = c.createLinearGradient(-R * 1.2, -R, R * 0.4, R);
    ab.addColorStop(0, "#127a8c"); ab.addColorStop(0.5, "#2fe0aa"); ab.addColorStop(1, "#c8fff0");
    c.fillStyle = ab; c.shadowColor = "rgba(92,232,170,0.8)"; c.shadowBlur = 10;
    c.beginPath(); c.moveTo(R * 0.6, 0); c.lineTo(R * 0.1, -R * 0.85); c.lineTo(-R * 0.95, -R * 0.6); c.lineTo(-R * 1.35, 0); c.lineTo(-R * 0.95, R * 0.6); c.lineTo(R * 0.1, R * 0.85); c.closePath(); c.fill();
    c.shadowBlur = 0;
    c.strokeStyle = "rgba(234,255,250,0.55)"; c.lineWidth = 0.8;
    c.beginPath(); c.moveTo(R * 0.1, -R * 0.85); c.lineTo(-R * 0.3, 0); c.lineTo(R * 0.1, R * 0.85); c.moveTo(-R * 0.3, 0); c.lineTo(-R * 1.35, 0); c.stroke();
    c.strokeStyle = "rgba(255,204,21," + (0.6 + 0.4 * Math.sin(now / 200)).toFixed(2) + ")"; c.lineWidth = 1.4;      // сары шеврондор
    [-0.55, -0.85].forEach(function (x) { c.beginPath(); c.moveTo(R * (x + 0.18), -R * 0.32); c.lineTo(R * x, 0); c.lineTo(R * (x + 0.18), R * 0.32); c.stroke(); });
    c.restore();
    // баш
    var hg = c.createRadialGradient(P.x - 2, P.y - 2, 1, P.x, P.y, R * 0.8);
    hg.addColorStop(0, "#d9fff3"); hg.addColorStop(1, "#22b989");
    c.fillStyle = hg; ell(c, P.x, P.y, R * 0.78, R * 0.66, dir); c.fill();
    // 8 көз
    var px = -ey, py = ex;
    [[0.42, 0.22, 1.9], [0.42, -0.22, 1.9], [0.25, 0.42, 1.2], [0.25, -0.42, 1.2], [0.58, 0.1, 1], [0.58, -0.1, 1], [0.1, 0.5, 0.9], [0.1, -0.5, 0.9]].forEach(function (e) {
      var x = P.x + ex * R * e[0] + px * R * e[1], y = P.y + ey * R * e[0] + py * R * e[1];
      c.fillStyle = "#03121a"; c.beginPath(); c.arc(x, y, e[2] * s, 0, TAU); c.fill();
      c.fillStyle = "rgba(120,255,255,0.95)"; c.beginPath(); c.arc(x - 0.4, y - 0.4, e[2] * 0.4 * s, 0, TAU); c.fill();
    });
  };

  /* ===== B. eye — «ИИ-көз»: металл дене, бир чоң сканер-көз, HUD шакектер, механикалык буттар ===== */
  SKINS.eye = function (c, now) {
    var s = this.s, self = this, P = this.pos, dir = this.dir, k = breath(this, now);
    this.drawThreads(c, now, { dash: [5, 4], width: 1.2, node: "ring", glow: 4 });
    var R = 12.5 * s * k, ex = Math.cos(dir), ey = Math.sin(dir);
    // сканер нуру (алдыга)
    var beam = c.createRadialGradient(P.x, P.y, R, P.x, P.y, R * 7);
    beam.addColorStop(0, "rgba(255,204,21,0.22)"); beam.addColorStop(1, "rgba(255,204,21,0)");
    c.fillStyle = beam; c.beginPath(); c.moveTo(P.x, P.y); c.arc(P.x, P.y, R * 7, dir - 0.38 + Math.sin(now / 500) * 0.12, dir + 0.38 + Math.sin(now / 500) * 0.12); c.closePath(); c.fill();
    // буттар: кара металл + жашыл контур, муундар — алты бурчтук
    c.lineCap = "round";
    this.legs.forEach(function (l) {
      var g = self.legGeom(l);
      c.strokeStyle = "#0b1624"; c.lineWidth = 4.2 * s;
      c.beginPath(); c.moveTo(g.hip.x, g.hip.y); c.lineTo(g.knee.x, g.knee.y); c.lineTo(g.foot.x, g.foot.y); c.stroke();
      c.strokeStyle = "rgba(92,232,170,0.95)"; c.lineWidth = 1.1 * s;
      c.beginPath(); c.moveTo(g.hip.x, g.hip.y); c.lineTo(g.knee.x, g.knee.y); c.lineTo(g.foot.x, g.foot.y); c.stroke();
      c.fillStyle = "#ffcc15"; c.beginPath();
      for (var i = 0; i < 6; i++) { var a = i * TAU / 6, r = 2.4 * s; c[i ? "lineTo" : "moveTo"](g.knee.x + Math.cos(a) * r, g.knee.y + Math.sin(a) * r); }
      c.closePath(); c.fill();
      c.fillStyle = "rgba(92,232,170,0.9)"; c.fillRect(g.foot.x - 1.3 * s, g.foot.y - 1.3 * s, 2.6 * s, 2.6 * s);
    });
    // курсак — металл капсула, микросхема сызыктары
    var bx = P.x - ex * R * 1.2, by = P.y - ey * R * 1.2;
    c.save(); c.translate(bx, by); c.rotate(dir);
    var mg = c.createLinearGradient(0, -R, 0, R);
    mg.addColorStop(0, "#3a4a5e"); mg.addColorStop(0.5, "#141d2a"); mg.addColorStop(1, "#2a3646");
    c.fillStyle = mg; ell(c, -R * 0.3, 0, R * 1.05, R * 0.78, 0); c.fill();
    c.strokeStyle = "rgba(92,232,170,0.7)"; c.lineWidth = 0.9;
    c.beginPath(); c.moveTo(-R * 1.1, -R * 0.2); c.lineTo(-R * 0.6, -R * 0.2); c.lineTo(-R * 0.4, -R * 0.45); c.moveTo(-R * 1.1, R * 0.2); c.lineTo(-R * 0.5, R * 0.2); c.lineTo(-R * 0.3, R * 0.42); c.stroke();
    c.fillStyle = "rgba(92,232,170," + (0.5 + 0.5 * Math.sin(now / 160)).toFixed(2) + ")";
    c.beginPath(); c.arc(-R * 0.4, -R * 0.45, 1.3, 0, TAU); c.arc(-R * 0.3, R * 0.42, 1.3, 0, TAU); c.fill();
    c.restore();
    // баш — көз
    c.fillStyle = "#0b1320"; c.beginPath(); c.arc(P.x, P.y, R * 0.95, 0, TAU); c.fill();
    c.strokeStyle = "rgba(92,232,170,0.9)"; c.lineWidth = 1.3; c.stroke();
    var ir = c.createRadialGradient(P.x + ex * 2, P.y + ey * 2, 0, P.x, P.y, R * 0.7);
    ir.addColorStop(0, "#fff6c2"); ir.addColorStop(0.35, "#ffcc15"); ir.addColorStop(1, "#ff7a1a");
    c.fillStyle = ir; c.shadowColor = "rgba(255,180,40,0.9)"; c.shadowBlur = 12;
    c.beginPath(); c.arc(P.x + ex * 1.5, P.y + ey * 1.5, R * 0.62, 0, TAU); c.fill(); c.shadowBlur = 0;
    c.fillStyle = "#120a02"; ell(c, P.x + ex * 3, P.y + ey * 3, R * 0.14 * (this.talking ? 1.6 : 1), R * 0.46, dir); c.fill();   // кареги (жылаңкач)
    c.fillStyle = "rgba(255,255,255,0.85)"; c.beginPath(); c.arc(P.x - R * 0.2, P.y - R * 0.25, 1.4 * s, 0, TAU); c.fill();
    // HUD шакектер (карама-каршы айланат)
    c.lineWidth = 1.2;
    c.strokeStyle = "rgba(92,232,170,0.85)"; c.setLineDash([3, 5]); c.lineDashOffset = now / 30;
    c.beginPath(); c.arc(P.x, P.y, R * 1.55, 0, TAU); c.stroke();
    c.setLineDash([]); c.strokeStyle = "rgba(255,204,21,0.8)";
    c.beginPath(); c.arc(P.x, P.y, R * 1.9, -now / 500, -now / 500 + 1.4); c.stroke();
    c.beginPath(); c.arc(P.x, P.y, R * 1.9, -now / 500 + 3.14, -now / 500 + 4.54); c.stroke();
    for (var t = 0; t < 12; t++) {
      var ta = t * TAU / 12 + now / 2000;
      c.strokeStyle = "rgba(235,242,250,0.35)"; c.beginPath();
      c.moveTo(P.x + Math.cos(ta) * R * 2.15, P.y + Math.sin(ta) * R * 2.15); c.lineTo(P.x + Math.cos(ta) * R * 2.35, P.y + Math.sin(ta) * R * 2.35); c.stroke();
    }
  };

  /* ===== C. tunduk — «Түндүк»: дене — боз үйдүн түндүгү, алтын буттар, оюу-түйүндөр ===== */
  SKINS.tunduk = function (c, now) {
    var s = this.s, self = this, P = this.pos, dir = this.dir, k = breath(this, now);
    this.drawThreads(c, now, { glow: 6, width: 1.2, node: "diamond", pulse: true });
    var R = 13 * s * k, ex = Math.cos(dir), ey = Math.sin(dir);
    var gl = c.createRadialGradient(P.x, P.y, 0, P.x, P.y, R * 3.6);
    gl.addColorStop(0, "rgba(255,204,21,0.32)"); gl.addColorStop(1, "rgba(255,204,21,0)");
    c.fillStyle = gl; c.beginPath(); c.arc(P.x, P.y, R * 3.6, 0, TAU); c.fill();
    // буттар — алтын, тизеде жашыл таш
    c.lineCap = "round";
    this.legs.forEach(function (l) {
      var g = self.legGeom(l), gr = c.createLinearGradient(g.hip.x, g.hip.y, g.foot.x, g.foot.y);
      gr.addColorStop(0, "#ffe27a"); gr.addColorStop(1, "#d89a10");
      c.strokeStyle = gr; c.shadowColor = "rgba(255,204,21,0.7)"; c.shadowBlur = 5;
      c.lineWidth = 2.4 * s; c.beginPath(); c.moveTo(g.hip.x, g.hip.y); c.lineTo(g.knee.x, g.knee.y); c.stroke();
      c.lineWidth = 1.5 * s; c.beginPath(); c.moveTo(g.knee.x, g.knee.y); c.lineTo(g.foot.x, g.foot.y); c.stroke();
      c.shadowBlur = 0;
      c.fillStyle = "#5ce8aa"; c.beginPath(); c.arc(g.knee.x, g.knee.y, 1.9 * s, 0, TAU); c.fill();
    });
    // курсак — кочкор мүйүз оюусу
    var bx = P.x - ex * R * 1.25, by = P.y - ey * R * 1.25;
    c.save(); c.translate(bx, by); c.rotate(dir);
    var ab = c.createRadialGradient(-R * 0.3, -R * 0.2, 1, -R * 0.3, 0, R * 1.1);
    ab.addColorStop(0, "#2a9a74"); ab.addColorStop(1, "#0d3a2e");
    c.fillStyle = ab; ell(c, -R * 0.35, 0, R * 1.05, R * 0.8, 0); c.fill();
    c.strokeStyle = "#ffcc15"; c.lineWidth = 1.3;
    [-1, 1].forEach(function (sd) {       // эки мүйүз-ийри
      c.beginPath(); c.moveTo(-R * 0.1, 0);
      c.bezierCurveTo(-R * 0.4, sd * R * 0.15, -R * 0.75, sd * R * 0.55, -R * 0.95, sd * R * 0.25);
      c.arc(-R * 0.8, sd * R * 0.25, R * 0.15, Math.PI, sd > 0 ? Math.PI * 2.6 : -Math.PI * 0.6, sd < 0);
      c.stroke();
    });
    c.restore();
    // баш — түндүк: шакек + кайчылашкан 3+3 кереге (жай айланат)
    c.fillStyle = "#0c1a16"; c.beginPath(); c.arc(P.x, P.y, R * 0.92, 0, TAU); c.fill();
    c.strokeStyle = "#ffcc15"; c.lineWidth = 1.8; c.beginPath(); c.arc(P.x, P.y, R * 0.92, 0, TAU); c.stroke();
    c.save(); c.translate(P.x, P.y); c.rotate(now / 4000);
    c.beginPath(); c.arc(0, 0, R * 0.92, 0, TAU); c.clip();
    c.strokeStyle = "#ffcc15"; c.lineWidth = 1.2;
    [-0.32, 0, 0.32].forEach(function (o) {
      c.beginPath(); c.moveTo(-R, o * R); c.lineTo(R, o * R); c.stroke();
      c.beginPath(); c.moveTo(o * R, -R); c.lineTo(o * R, R); c.stroke();
    });
    c.restore();
    c.strokeStyle = "rgba(92,232,170," + (0.5 + 0.5 * Math.sin(now / 300)).toFixed(2) + ")"; c.lineWidth = 1.2;
    c.beginPath(); c.arc(P.x, P.y, R * 1.25, 0, TAU); c.stroke();
    // уук-нурлар (түндүктөн тараган 8 нур)
    for (var i = 0; i < 8; i++) {
      var a = i * TAU / 8 + now / 4000;
      c.strokeStyle = "rgba(255,204,21,0.55)"; c.beginPath();
      c.moveTo(P.x + Math.cos(a) * R * 1.35, P.y + Math.sin(a) * R * 1.35); c.lineTo(P.x + Math.cos(a) * R * 1.7, P.y + Math.sin(a) * R * 1.7); c.stroke();
    }
    // көздөр
    var px = -ey, py = ex;
    [-1, 1].forEach(function (q) {
      var x = P.x + ex * R * 1.02 + px * q * R * 0.3, y = P.y + ey * R * 1.02 + py * q * R * 0.3;
      c.fillStyle = "#eafff6"; c.beginPath(); c.arc(x, y, 1.9 * s, 0, TAU); c.fill();
      c.fillStyle = "#04140f"; c.beginPath(); c.arc(x + ex * 0.6, y + ey * 0.6, 1 * s, 0, TAU); c.fill();
    });
  };

  Spider.DEFAULT_SKIN = "neon";
  Spider.SKINS = SKINS;
  window.AISpider = Spider;
})();
