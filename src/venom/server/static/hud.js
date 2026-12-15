(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const el = {
    app: $("app"),
    stage: $("stage"),
    panel: $("panel"),
    canvas: $("orb"),
    status: $("status"),
    statusText: $("statusText"),
    stateLabel: $("stateLabel"),
    stateDetail: $("stateDetail"),
    modeMetric: $("modeMetric"),
    micState: $("micState"),
    micBar: $("micBar"),
    signalLabel: $("signalLabel"),
    energy: $("energy"),
    energyBar: $("energyBar"),
    chat: $("chat"),
    form: $("form"),
    input: $("input"),
    send: $("send"),
    chatToggle: $("chatToggle"),
    clearChat: $("clearChat"),
    fullscreen: $("fullscreen"),
    model: $("model"),
    version: $("version"),
  };

  const ctx = el.canvas.getContext("2d");
  const TAU = Math.PI * 2;
  const clamp = (value, min = 0, max = 1) => Math.max(min, Math.min(max, value));

  const MODES = {
    idle: { label: "EN VEILLE", metric: "VEILLE", color: [69, 233, 255], accent: [23, 112, 132], speed: 0.16 },
    wake: { label: "RÉVEIL", metric: "RÉVEIL", color: [255, 255, 255], accent: [255, 196, 110], speed: 0.9 },
    listening: { label: "ÉCOUTE", metric: "ÉCOUTE", color: [72, 255, 214], accent: [40, 180, 255], speed: 0.35 },
    transcribing: { label: "TRANSCRIPTION", metric: "STT", color: [130, 200, 255], accent: [69, 233, 255], speed: 0.45 },
    thinking: { label: "RÉFLEXION", metric: "LLM", color: [255, 180, 84], accent: [255, 110, 40], speed: 0.65 },
    speaking: { label: "PARLE", metric: "TTS", color: [69, 233, 255], accent: [255, 180, 84], speed: 0.4 },
    error: { label: "ERREUR", metric: "ERREUR", color: [255, 86, 108], accent: [255, 40, 60], speed: 0.22 },
  };

  const state = {
    mode: "idle",
    level: 0,
    tone: 0,
    targetLevel: 0,
    targetTone: 0,
    pulse: 0,
    tick: 0,
    last: performance.now(),
    history: new Array(120).fill(0),
    particles: [],
    width: 1,
    height: 1,
    busy: false,
  };

  const mix = (a, b, t) => {
    const k = clamp(t);
    return [
      a[0] + (b[0] - a[0]) * k,
      a[1] + (b[1] - a[1]) * k,
      a[2] + (b[2] - a[2]) * k,
    ];
  };
  const rgba = (color, alpha = 1) =>
    `rgba(${Math.round(color[0])}, ${Math.round(color[1])}, ${Math.round(color[2])}, ${alpha})`;
  const css = (color) =>
    `rgb(${Math.round(color[0])}, ${Math.round(color[1])}, ${Math.round(color[2])})`;

  function makeParticles(count) {
    return Array.from({ length: count }, () => ({
      angle: Math.random() * TAU,
      radius: 0.88 + Math.random() * 0.62,
      speed: (0.04 + Math.random() * 0.16) * (Math.random() < 0.5 ? -1 : 1),
      size: 0.6 + Math.random() * 1.7,
      alpha: 0.12 + Math.random() * 0.55,
      phase: Math.random() * TAU,
      wobble: 0.4 + Math.random() * 1.8,
      light: Math.random(),
    }));
  }

  function resize() {
    const rect = el.stage.getBoundingClientRect();
    state.width = Math.max(1, rect.width);
    state.height = Math.max(1, rect.height);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    el.canvas.width = Math.round(state.width * dpr);
    el.canvas.height = Math.round(state.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    state.particles = makeParticles(84);
  }

  function setMode(mode, detail = "") {
    const def = MODES[mode] || MODES.idle;
    state.mode = MODES[mode] ? mode : "idle";
    if (mode === "wake") state.pulse = 1;
    document.body.dataset.mode = state.mode;
    document.documentElement.style.setProperty("--mode", css(def.color));
    el.stateLabel.textContent = def.label;
    el.stateDetail.textContent = detail;
    el.statusText.textContent = def.label;
    el.modeMetric.textContent = def.metric;
    el.signalLabel.textContent = state.mode === "speaking" ? "VOIX" : "MIC";
    el.status.classList.remove("offline");
  }

  function setAudio(level, tone) {
    state.targetLevel = clamp(level);
    state.targetTone = clamp(tone);
    const percent = Math.round(state.targetLevel * 100);
    el.energy.textContent = String(percent).padStart(2, "0");
    el.energyBar.style.width = `${percent}%`;
    el.micBar.style.width = `${percent}%`;
    el.micState.textContent = state.targetLevel > 0.035 ? "ACTIF" : "SILENCE";
  }

  function addMessage(role, text) {
    if (!text) return null;
    const node = document.createElement("div");
    node.className = `msg ${role}`;
    const who = document.createElement("span");
    who.className = "who";
    who.textContent = role === "user" ? "VOUS" : "VENOM";
    const body = document.createElement("p");
    body.textContent = text;
    node.append(who, body);
    el.chat.append(node);
    while (el.chat.children.length > 80) el.chat.firstElementChild.remove();
    el.chat.scrollTop = el.chat.scrollHeight;
    if (el.app.classList.contains("panel-closed") || !panelIsOpen()) flashToggle();
    return node;
  }

  function flashToggle() {
    el.chatToggle.classList.add("notify");
    window.setTimeout(() => el.chatToggle.classList.remove("notify"), 1800);
  }

  function setPanel(open) {
    el.app.classList.toggle("panel-closed", !open);
    el.panel.classList.toggle("open", open);
    el.chatToggle.setAttribute("aria-expanded", String(open));
    window.requestAnimationFrame(resize);
    window.setTimeout(resize, 260);
  }

  function panelIsOpen() {
    if (window.matchMedia("(max-width: 1080px)").matches) {
      return el.panel.classList.contains("open");
    }
    return !el.app.classList.contains("panel-closed");
  }

  // ---------------------------------------------------------------- particles

  function drawRing(cx, cy, radius, color, alpha, width) {
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, TAU);
    ctx.strokeStyle = rgba(color, alpha);
    ctx.lineWidth = width;
    ctx.stroke();
  }

  function segmentedRing(cx, cy, radius, segments, span, rotation, color, alpha, width) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(rotation);
    ctx.strokeStyle = rgba(color, alpha);
    ctx.lineWidth = width;
    ctx.lineCap = "round";
    ctx.shadowColor = rgba(color, alpha * 0.8);
    ctx.shadowBlur = 10;
    for (let index = 0; index < segments; index += 1) {
      const start = (index * TAU) / segments;
      ctx.beginPath();
      ctx.arc(0, 0, radius, start, start + span);
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawTicks(cx, cy, radius, color, alpha) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(state.tick * 0.016);
    for (let index = 0; index < 96; index += 1) {
      const angle = (index * TAU) / 96;
      const major = index % 8 === 0;
      const inner = radius * (major ? 1.04 : 1.02);
      const outer = radius * (major ? 1.1 : 1.06);
      ctx.beginPath();
      ctx.moveTo(Math.cos(angle) * inner, Math.sin(angle) * inner);
      ctx.lineTo(Math.cos(angle) * outer, Math.sin(angle) * outer);
      ctx.strokeStyle = rgba(color, alpha * (major ? 1 : 0.45));
      ctx.lineWidth = major ? 1.2 : 0.7;
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawWave(cx, cy, radius, color, level, tick, mirrored = false) {
    const bins = state.history.length;
    ctx.beginPath();
    for (let index = 0; index <= bins; index += 1) {
      const sample = state.history[index % bins];
      const angle = (index / bins) * TAU - Math.PI / 2;
      const ripple = Math.sin(index * 0.42 + tick * 2.6) * 0.012 * (0.3 + level);
      const offset = mirrored ? -sample * 0.11 : sample * 0.25;
      const r = radius * (0.78 + offset + ripple);
      const x = cx + Math.cos(angle) * r;
      const y = cy + Math.sin(angle) * r;
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.strokeStyle = rgba(color, mirrored ? 0.22 : 0.78);
    ctx.lineWidth = mirrored ? 1 : 1.5 + level * 1.5;
    ctx.lineJoin = "round";
    ctx.shadowColor = rgba(color, 0.8);
    ctx.shadowBlur = mirrored ? 0 : 16;
    ctx.stroke();
    ctx.shadowBlur = 0;
    if (!mirrored) {
      ctx.fillStyle = rgba(color, 0.045 + level * 0.04);
      ctx.fill();
    }
  }

  function drawParticles(cx, cy, radius, color, def, dt) {
    for (const particle of state.particles) {
      particle.angle += particle.speed * dt * (0.35 + def.speed * 1.6 + state.level * 2.4);
      const r =
        radius *
        (particle.radius + Math.sin(state.tick * particle.wobble + particle.phase) * 0.025 +
          state.level * 0.05);
      const x = cx + Math.cos(particle.angle) * r;
      const y = cy + Math.sin(particle.angle) * r;
      const tint = mix(color, [255, 255, 255], particle.light * 0.7);
      const alpha = particle.alpha * (0.2 + state.level * 0.8) * (state.mode === "idle" ? 0.55 : 1);
      ctx.beginPath();
      ctx.arc(x, y, particle.size * (0.7 + state.level), 0, TAU);
      ctx.fillStyle = rgba(tint, alpha);
      ctx.fill();
    }
  }

  function draw(now) {
    const dt = Math.min(0.05, (now - state.last) / 1000 || 0.016);
    state.last = now;
    state.tick += dt;
    state.level += (state.targetLevel - state.level) * (1 - Math.exp(-dt * 12));
    state.tone += (state.targetTone - state.tone) * (1 - Math.exp(-dt * 6));
    state.pulse = Math.max(0, state.pulse - dt * 1.35);
    state.history.push(state.level);
    state.history.shift();

    const def = MODES[state.mode] || MODES.idle;
    const base = mix(def.color, def.accent, state.tone * (state.mode === "speaking" ? 0.75 : 0.25));
    const accent = mix(def.accent, [255, 255, 255], state.tone * 0.25);

    const cx = state.width / 2;
    const cy = state.height / 2;
    const radius = Math.min(state.width, state.height) * 0.255;
    const breathe = state.mode === "idle" ? 0.5 + 0.5 * Math.sin(state.tick * 0.85) : 1;

    ctx.clearRect(0, 0, state.width, state.height);

    const halo = ctx.createRadialGradient(cx, cy, radius * 0.1, cx, cy, radius * 2.2);
    halo.addColorStop(0, rgba(base, 0.08 + state.level * 0.12 + breathe * 0.02));
    halo.addColorStop(0.55, rgba(base, 0.025));
    halo.addColorStop(1, rgba(base, 0));
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 2.2, 0, TAU);
    ctx.fill();

    drawTicks(cx, cy, radius * 1.28, base, 0.3);
    drawRing(cx, cy, radius * 1.37, base, 0.09, 0.8);
    drawRing(cx, cy, radius * 1.2, base, 0.055, 0.7);
    drawRing(cx, cy, radius * 0.66, base, 0.07, 0.7);

    const spin = state.tick * (0.18 + def.speed * 0.55);
    segmentedRing(cx, cy, radius * (1.23 + state.level * 0.015), 3, 1.15, spin, base, 0.5, 1.2);
    segmentedRing(cx, cy, radius * 1.02, 5, 0.58, -spin * 1.15, accent, 0.32, 0.9);
    segmentedRing(cx, cy, radius * 0.84, 2, 1.5, spin * 0.55, base, 0.22, 0.8);

    if (state.mode === "listening") {
      drawRing(cx, cy, radius * (1.48 + state.level * 0.18), accent, 0.12 + state.level * 0.22, 1.2);
    }

    const scan = (state.tick * (0.75 + def.speed * 1.4)) % TAU;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 1.13, scan, scan + 0.6);
    ctx.strokeStyle = rgba(mix(base, [255, 255, 255], 0.55), 0.75);
    ctx.lineWidth = 2;
    ctx.shadowColor = rgba(base, 0.9);
    ctx.shadowBlur = 18;
    ctx.stroke();
    ctx.shadowBlur = 0;

    drawWave(cx, cy, radius, base, state.level, state.tick, false);
    drawWave(cx, cy, radius, accent, state.level, state.tick + 0.8, true);

    if (state.mode === "thinking") {
      for (let index = 0; index < 6; index += 1) {
        const angle = state.tick * 2.1 + (index * TAU) / 6;
        const r = radius * (1.08 + Math.sin(state.tick * 1.4 + index) * 0.02);
        ctx.beginPath();
        ctx.arc(cx + Math.cos(angle) * r, cy + Math.sin(angle) * r, 2.4, 0, TAU);
        ctx.fillStyle = rgba(accent, 0.85);
        ctx.shadowColor = rgba(accent, 0.9);
        ctx.shadowBlur = 12;
        ctx.fill();
        ctx.shadowBlur = 0;
      }
    }

    const coreRadius = radius * (0.29 + state.level * 0.09 + breathe * 0.012);
    const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, coreRadius * 2.5);
    core.addColorStop(0, rgba(mix(base, [255, 255, 255], 0.55), 0.95));
    core.addColorStop(0.38, rgba(base, 0.4));
    core.addColorStop(1, rgba(base, 0));
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(cx, cy, coreRadius * 2.5, 0, TAU);
    ctx.fill();

    ctx.beginPath();
    ctx.arc(cx, cy, coreRadius, 0, TAU);
    ctx.strokeStyle = rgba(mix(base, [255, 255, 255], 0.45), 0.65);
    ctx.lineWidth = 1.1;
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(cx - coreRadius * 0.28, cy - coreRadius * 0.1);
    ctx.lineTo(cx, cy + coreRadius * 0.32);
    ctx.lineTo(cx + coreRadius * 0.28, cy - coreRadius * 0.1);
    ctx.strokeStyle = rgba(mix(base, [255, 255, 255], 0.65), 0.55);
    ctx.lineWidth = 1.6;
    ctx.lineJoin = "round";
    ctx.stroke();

    if (state.pulse > 0) {
      const progress = 1 - state.pulse;
      for (let index = 0; index < 3; index += 1) {
        ctx.beginPath();
        ctx.arc(cx, cy, radius * (1.06 + progress * 0.65 + index * 0.11), 0, TAU);
        ctx.strokeStyle = rgba(def.accent, (state.pulse * 0.4) / (index + 1));
        ctx.lineWidth = 2 - index * 0.4;
        ctx.stroke();
      }
    }

    drawParticles(cx, cy, radius, base, def, dt);
    window.requestAnimationFrame(draw);
  }

  // ------------------------------------------------------------------- websocket

  let reconnectTimer = null;

  function scheduleReconnect() {
    if (reconnectTimer) return;
    reconnectTimer = window.setTimeout(() => {
      reconnectTimer = null;
      connectEvents();
    }, 1600);
  }

  function connectEvents() {
    const protocol = location.protocol === "https:" ? "wss" : "ws";
    let socket;
    try {
      socket = new WebSocket(`${protocol}://${location.host}/api/events`);
    } catch {
      scheduleReconnect();
      return;
    }
    socket.addEventListener("open", () => {
      el.status.classList.remove("offline");
    });
    socket.addEventListener("message", (event) => {
      let payload;
      try {
        payload = JSON.parse(event.data);
      } catch {
        return;
      }
      if (payload.type === "state") {
        setMode(payload.state, payload.detail || "");
      } else if (payload.type === "audio") {
        setAudio(payload.level || 0, payload.tone || 0);
      } else if (payload.type === "transcript") {
        addMessage("user", payload.text);
      } else if (payload.type === "answer") {
        addMessage("bot", payload.text);
      }
    });
    socket.addEventListener("close", () => {
      el.status.classList.add("offline");
      scheduleReconnect();
    });
    socket.addEventListener("error", () => socket.close());
  }

  // ----------------------------------------------------------------------- chat

  function autoGrow() {
    el.input.style.height = "auto";
    el.input.style.height = `${Math.min(el.input.scrollHeight, 120)}px`;
  }

  el.input.addEventListener("input", autoGrow);

  el.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      el.form.requestSubmit();
    }
  });

  el.form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = el.input.value.trim();
    if (!message || state.busy) return;

    state.busy = true;
    el.send.disabled = true;
    el.input.value = "";
    autoGrow();
    addMessage("user", message);
    setMode("thinking", "Réflexion…");
    const pending = addMessage("bot", "…");
    pending?.classList.add("typing");

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, session: sessionId }),
      });
      const data = await response.json();
      pending?.remove();
      if (response.ok) {
        addMessage("bot", data.answer);
        setMode("idle", "Dis « Hey Venom »");
      } else {
        addMessage("bot", `Erreur : ${data.detail || response.status}`);
        setMode("error", data.detail || "Erreur");
      }
    } catch (error) {
      pending?.remove();
      addMessage("bot", `Erreur réseau : ${error}`);
      setMode("error", "Erreur réseau");
    } finally {
      state.busy = false;
      el.send.disabled = false;
      el.input.focus();
    }
  });

  const sessionId = `web-${Math.random().toString(36).slice(2, 10)}`;

  // --------------------------------------------------------------------- panel

  el.chatToggle.addEventListener("click", () => {
    setPanel(!panelIsOpen());
  });

  el.clearChat.addEventListener("click", () => {
    el.chat.replaceChildren();
    addMessage("bot", "Journal effacé. Je suis toujours là.");
  });

  el.fullscreen.addEventListener("click", () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.();
    } else {
      document.exitFullscreen?.();
    }
  });

  document.addEventListener("fullscreenchange", () => {
    window.requestAnimationFrame(resize);
  });

  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && panelIsOpen()) {
      setPanel(false);
    }
    if (
      event.key.toLowerCase() === "f" &&
      document.activeElement !== el.input &&
      !event.metaKey &&
      !event.ctrlKey &&
      !event.altKey
    ) {
      el.fullscreen.click();
    }
  });

  // --------------------------------------------------------------------- boot

  fetch("/api/health")
    .then((response) => response.json())
    .then((data) => {
      el.model.textContent = data.model || "—";
      el.version.textContent = data.version ? `v${data.version}` : "—";
      if (!data.voice) {
        const intro = el.chat.querySelector(".msg.bot p");
        if (intro) {
          intro.textContent =
            "Mode texte. Pour la voix et le HUD réactif, lance « venom hud ».";
        }
        el.input.placeholder = "Écris à Venom…";
      } else if (data.wake_engine === "off") {
        el.stateDetail.textContent =
          "Mot de réveil désactivé — Entrée dans le terminal pour parler";
      }
    })
    .catch(() => {});

  resize();
  window.addEventListener("resize", resize);
  setMode("idle", "Dis « Hey Venom »");
  setPanel(window.innerWidth >= 1080);
  connectEvents();
  window.requestAnimationFrame(draw);
})();
