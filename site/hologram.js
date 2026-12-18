(function () {
  const canvas = document.getElementById("holo-canvas");
  const statusEl = document.getElementById("holo-status");
  if (!canvas) return;

  const state = {
    yaw: 0.35,
    pitch: 0.14,
    velYaw: 0.0,
    velPitch: 0.0,
    zoom: 3.25,
    autoSpin: true,
    mode: "wire", // "wire" | "holo"
    dragging: false,
    lastX: 0,
    lastY: 0,
    mesh: null
  };

  function setStatus(text) {
    if (statusEl) statusEl.textContent = text;
  }

  function parseBinaryMesh(arrayBuffer) {
    const view = new DataView(arrayBuffer);
    const vCount = view.getUint32(0, true);
    const iCount = view.getUint32(4, true);

    let offset = 8;
    const posBytes = vCount * 6;
    const rawPos = new Int16Array(arrayBuffer.slice(offset, offset + posBytes));
    offset += posBytes;

    const normBytes = vCount * 3;
    const rawNorm = new Int8Array(arrayBuffer.slice(offset, offset + normBytes));
    offset += normBytes;

    const idxBytes = iCount * 2;
    const indices = new Uint16Array(arrayBuffer.slice(offset, offset + idxBytes));

    const positions = new Float32Array(vCount * 3);
    const normals = new Float32Array(vCount * 3);
    for (let i = 0; i < vCount * 3; i++) {
      positions[i] = rawPos[i] / 32000.0;
      normals[i] = rawNorm[i] / 127.0;
    }

    return { vCount, iCount, positions, normals, indices };
  }

  function buildWireframeIndices(triIndices) {
    // Sample every 2nd triangle edge set to keep CRT wireframe crisp and readable
    const edges = [];
    const seen = new Set();
    for (let i = 0; i < triIndices.length; i += 3) {
      const a = triIndices[i];
      const b = triIndices[i + 1];
      const c = triIndices[i + 2];
      const pairs = [
        a < b ? [a, b] : [b, a],
        b < c ? [b, c] : [c, b],
        a < c ? [a, c] : [c, a]
      ];
      for (let k = 0; k < 3; k++) {
        const u = pairs[k][0];
        const v = pairs[k][1];
        const key = u * 65536 + v;
        if (!seen.has(key)) {
          seen.add(key);
          edges.push(u, v);
        }
      }
    }
    return new Uint16Array(edges);
  }

  function perspectiveMatrix(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad * 0.5);
    const nf = 1.0 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0
    ]);
  }

  function modelViewMatrix(yaw, pitch, zoom) {
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    const cp = Math.cos(pitch), sp = Math.sin(pitch);

    // M = T(0, 0, -zoom) * Rx(pitch) * Ry(yaw) (column-major for WebGL)
    return new Float32Array([
      cy, sy * sp, -sy * cp, 0,
      0, cp, sp, 0,
      sy, -cy * sp, cy * cp, 0,
      0, -0.02, -zoom, 1
    ]);
  }

  function createShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(sh) || "Shader compile error");
    }
    return sh;
  }

  function createProgram(gl, vsSrc, fsSrc) {
    const prog = gl.createProgram();
    gl.attachShader(prog, createShader(gl, gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(prog, createShader(gl, gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(prog) || "Program link error");
    }
    return prog;
  }

  function initWebGL(mesh) {
    const gl = canvas.getContext("webgl", { alpha: true, antialias: true });
    if (!gl) return false;

    const vsSrc = `
      attribute vec3 aPos;
      attribute vec3 aNorm;
      uniform mat4 uProj;
      uniform mat4 uMV;
      varying vec3 vObjPos;
      varying vec3 vViewPos;
      varying vec3 vViewNorm;
      void main() {
        vec4 mvPos = uMV * vec4(aPos, 1.0);
        vObjPos = aPos;
        vViewPos = mvPos.xyz;
        vViewNorm = mat3(uMV) * aNorm;
        gl_Position = uProj * mvPos;
      }
    `;

    const fsSrc = `
      precision mediump float;
      uniform float uTime;
      uniform float uWireMode;
      varying vec3 vObjPos;
      varying vec3 vViewPos;
      varying vec3 vViewNorm;
      void main() {
        if (uWireMode > 0.5) {
          float scanW = 0.72 + 0.28 * sin(vObjPos.y * 28.0 - uTime * 4.0);
          gl_FragColor = vec4(0.68 * scanW, 0.96 * scanW, 0.42 * scanW, 0.85);
          return;
        }
        vec3 N = normalize(vViewNorm);
        if (!gl_FrontFacing) N = -N;
        vec3 V = normalize(-vViewPos);
        vec3 L = normalize(vec3(0.4, 0.7, 0.9));

        float diff = abs(dot(N, L));
        float rim = pow(1.0 - abs(dot(N, V)), 2.1);

        // Moving holographic laser scanlines + fine CRT slices
        float fineLines = 0.82 + 0.18 * sin(vObjPos.y * 125.0 + uTime * 2.5);
        float sweepY = fract(uTime * 0.28) * 2.4 - 1.2;
        float sweep = exp(-pow((vObjPos.y - sweepY) * 8.5, 2.0));

        float intensity = (0.14 + diff * 0.42 + rim * 1.15 + sweep * 0.65) * fineLines;
        vec3 baseCol = vec3(0.42, 0.88, 0.26);
        vec3 hiCol = vec3(0.86, 1.0, 0.62);
        vec3 col = mix(baseCol, hiCol, clamp(rim * 0.75 + sweep * 0.55, 0.0, 1.0)) * intensity;
        float alpha = clamp(0.45 + rim * 0.52 + sweep * 0.35, 0.0, 0.96);
        gl_FragColor = vec4(col, alpha);
      }
    `;

    const ringVsSrc = `
      attribute vec3 aPos;
      uniform mat4 uProj;
      uniform mat4 uMV;
      void main() {
        gl_Position = uProj * uMV * vec4(aPos, 1.0);
      }
    `;

    const ringFsSrc = `
      precision mediump float;
      uniform float uAlpha;
      void main() {
        gl_FragColor = vec4(0.71, 0.95, 0.42, uAlpha);
      }
    `;

    const prog = createProgram(gl, vsSrc, fsSrc);
    const ringProg = createProgram(gl, ringVsSrc, ringFsSrc);

    const posBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
    gl.bufferData(gl.ARRAY_BUFFER, mesh.positions, gl.STATIC_DRAW);

    const normBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, normBuf);
    gl.bufferData(gl.ARRAY_BUFFER, mesh.normals, gl.STATIC_DRAW);

    const triBuf = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triBuf);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.STATIC_DRAW);

    const wireIdx = buildWireframeIndices(mesh.indices);
    const wireCount = wireIdx.length;
    const wireBuf = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, wireBuf);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, wireIdx, gl.STATIC_DRAW);

    // Build holographic projector rings at base y = -1.04
    const ringVerts = [];
    const segs = 64;
    for (let rIdx = 0; rIdx < 2; rIdx++) {
      const rad = rIdx === 0 ? 0.88 : 0.64;
      for (let i = 0; i < segs; i++) {
        const a0 = (i / segs) * Math.PI * 2;
        const a1 = ((i + 1) / segs) * Math.PI * 2;
        ringVerts.push(
          Math.cos(a0) * rad, -1.04, Math.sin(a0) * rad,
          Math.cos(a1) * rad, -1.04, Math.sin(a1) * rad
        );
      }
    }
    const ringBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, ringBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(ringVerts), gl.STATIC_DRAW);

    const aPos = gl.getAttribLocation(prog, "aPos");
    const aNorm = gl.getAttribLocation(prog, "aNorm");
    const uProj = gl.getUniformLocation(prog, "uProj");
    const uMV = gl.getUniformLocation(prog, "uMV");
    const uTime = gl.getUniformLocation(prog, "uTime");
    const uWireMode = gl.getUniformLocation(prog, "uWireMode");

    const rAPos = gl.getAttribLocation(ringProg, "aPos");
    const rUProj = gl.getUniformLocation(ringProg, "uProj");
    const rUMV = gl.getUniformLocation(ringProg, "uMV");
    const rUAlpha = gl.getUniformLocation(ringProg, "uAlpha");

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(200, Math.floor(canvas.clientWidth * dpr));
      const h = Math.max(200, Math.floor(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      gl.viewport(0, 0, canvas.width, canvas.height);
    }

    function render(nowMs) {
      resize();
      const t = nowMs * 0.001;

      if (!state.dragging) {
        if (state.autoSpin && Math.abs(state.velYaw) < 0.002) {
          state.yaw += 0.0085;
        } else {
          state.yaw += state.velYaw;
          state.pitch += state.velPitch;
          state.velYaw *= 0.94;
          state.velPitch *= 0.94;
        }
        state.pitch = Math.max(-0.95, Math.min(0.95, state.pitch));
      }

      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

      const proj = perspectiveMatrix((40 * Math.PI) / 180, canvas.width / canvas.height, 0.1, 20.0);
      const mv = modelViewMatrix(state.yaw, state.pitch, state.zoom);

      // Draw projector pedestal rings
      gl.useProgram(ringProg);
      gl.uniformMatrix4fv(rUProj, false, proj);
      gl.uniformMatrix4fv(rUMV, false, mv);
      gl.uniform1f(rUAlpha, 0.48);
      gl.bindBuffer(gl.ARRAY_BUFFER, ringBuf);
      gl.enableVertexAttribArray(rAPos);
      gl.vertexAttribPointer(rAPos, 3, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.LINES, 0, ringVerts.length / 3);

      // Draw hologram t-shirt
      gl.useProgram(prog);
      gl.uniformMatrix4fv(uProj, false, proj);
      gl.uniformMatrix4fv(uMV, false, mv);
      gl.uniform1f(uTime, t);

      gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, normBuf);
      gl.enableVertexAttribArray(aNorm);
      gl.vertexAttribPointer(aNorm, 3, gl.FLOAT, false, 0, 0);

      if (state.mode === "wire") {
        // Depth pre-pass hides rear mesh clutter so front wireframe reads cleanly
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triBuf);
        gl.colorMask(false, false, false, false);
        gl.drawElements(gl.TRIANGLES, mesh.iCount, gl.UNSIGNED_SHORT, 0);

        gl.colorMask(true, true, true, true);
        gl.depthMask(false);
        gl.depthFunc(gl.LEQUAL);
        gl.uniform1f(uWireMode, 1.0);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, wireBuf);
        gl.drawElements(gl.LINES, wireCount, gl.UNSIGNED_SHORT, 0);
      } else {
        // Depth pre-pass eliminates translucent strip/back-face sorting artifacts
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triBuf);
        gl.colorMask(false, false, false, false);
        gl.drawElements(gl.TRIANGLES, mesh.iCount, gl.UNSIGNED_SHORT, 0);

        gl.colorMask(true, true, true, true);
        gl.depthMask(false);
        gl.depthFunc(gl.LEQUAL);
        gl.uniform1f(uWireMode, 0.0);
        gl.drawElements(gl.TRIANGLES, mesh.iCount, gl.UNSIGNED_SHORT, 0);
      }
      gl.depthMask(true);

      requestAnimationFrame(render);
    }

    requestAnimationFrame(render);
    return true;
  }

  function init2DFallback(mesh) {
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    function frame() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(200, Math.floor(canvas.clientWidth * dpr));
      const h = Math.max(200, Math.floor(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      if (!state.dragging && state.autoSpin) {
        state.yaw += 0.01;
      }

      ctx.clearRect(0, 0, w, h);
      const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw);
      const cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
      const scale = Math.min(w, h) * 0.42 * (2.35 / state.zoom);

      ctx.fillStyle = "rgba(182, 242, 107, 0.72)";
      const step = 6;
      for (let i = 0; i < mesh.vCount; i += step) {
        const x = mesh.positions[i * 3];
        const y = mesh.positions[i * 3 + 1];
        const z = mesh.positions[i * 3 + 2];
        const rx = x * cy + z * sy;
        const rz = -x * sy + z * cy;
        const ry = y * cp - rz * sp;
        const fz = y * sp + rz * cp;
        const persp = 2.4 / (2.8 - fz);
        const px = w * 0.5 + rx * scale * persp;
        const py = h * 0.5 - ry * scale * persp;
        if (fz > -0.25) {
          ctx.fillRect(px, py, 1.8 * dpr, 1.8 * dpr);
        }
      }
      requestAnimationFrame(frame);
    }

    requestAnimationFrame(frame);
  }

  function bindControls() {
    canvas.addEventListener("pointerdown", (e) => {
      state.dragging = true;
      state.lastX = e.clientX;
      state.lastY = e.clientY;
      state.velYaw = 0;
      state.velPitch = 0;
      canvas.setPointerCapture(e.pointerId);
    });

    canvas.addEventListener("pointermove", (e) => {
      if (!state.dragging) return;
      const dx = e.clientX - state.lastX;
      const dy = e.clientY - state.lastY;
      state.lastX = e.clientX;
      state.lastY = e.clientY;
      state.velYaw = dx * 0.012;
      state.velPitch = dy * 0.009;
      state.yaw += state.velYaw;
      state.pitch = Math.max(-0.95, Math.min(0.95, state.pitch + state.velPitch));
    });

    const endDrag = () => {
      state.dragging = false;
    };
    canvas.addEventListener("pointerup", endDrag);
    canvas.addEventListener("pointercancel", endDrag);

    canvas.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        state.zoom = Math.max(1.5, Math.min(3.8, state.zoom + e.deltaY * 0.002));
      },
      { passive: false }
    );

    const modeBtn = document.getElementById("holo-mode-btn");
    const autoBtn = document.getElementById("holo-auto-btn");
    const resetBtn = document.getElementById("holo-reset-btn");

    if (modeBtn) {
      modeBtn.addEventListener("click", () => {
        state.mode = state.mode === "holo" ? "wire" : "holo";
        modeBtn.textContent = state.mode === "holo" ? "[HOLO]" : "[WIRE]";
        modeBtn.classList.toggle("is-active", state.mode === "wire");
      });
    }

    if (autoBtn) {
      autoBtn.addEventListener("click", () => {
        state.autoSpin = !state.autoSpin;
        autoBtn.textContent = state.autoSpin ? "[SPIN:ON]" : "[SPIN:OFF]";
        autoBtn.classList.toggle("is-active", state.autoSpin);
      });
    }

    if (resetBtn) {
      resetBtn.addEventListener("click", () => {
        state.yaw = 0.35;
        state.pitch = 0.14;
        state.zoom = 3.25;
        state.velYaw = 0;
        state.velPitch = 0;
      });
    }
  }

  async function boot() {
    bindControls();
    setStatus("LOADING 3D MESH...");
    try {
      const resp = await fetch("./assets/tshirt_holo.bin");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const buf = await resp.arrayBuffer();
      const mesh = parseBinaryMesh(buf);
      state.mesh = mesh;
      const ok = initWebGL(mesh);
      if (!ok) init2DFallback(mesh);
      setStatus(`${Math.round(mesh.iCount / 3).toLocaleString("uk-UA")} TRIS`);
    } catch (err) {
      setStatus("3D LOAD ERROR");
    }
  }

  boot();
})();
