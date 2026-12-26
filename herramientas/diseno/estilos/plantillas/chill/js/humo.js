// Belle Saison · velo de humo de cafe (WebGL, shader de ruido): se mueve muy despacio y sigue un poco al raton.
(() => {
  const c = document.getElementById("humo");
  if (!c || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const gl = c.getContext("webgl", { premultipliedAlpha: false, alpha: true });
  if (!gl) return;
  const vs = "attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }";
  const fs = `precision mediump float; uniform vec2 r; uniform float t; uniform vec2 m;
    float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
      return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
    float fbm(vec2 p){ float v = 0.0, a = 0.5; for (int k = 0; k < 5; k++){ v += a*n(p); p *= 2.0; a *= 0.5; } return v; }
    void main(){ vec2 uv = gl_FragCoord.xy / r; vec2 q = uv * vec2(r.x/r.y, 1.0) * 1.6;
      q += (m - 0.5) * 0.25; float s = fbm(q + vec2(0.0, -t*0.035) + fbm(q*1.4 + t*0.02));
      float luz = smoothstep(0.35, 0.95, s); gl_FragColor = vec4(vec3(1.0, 0.96, 0.9) * luz, luz * 0.55); }`;
  const sh = (tipo, src) => { const s = gl.createShader(tipo); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const pr = gl.createProgram();
  gl.attachShader(pr, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(pr); gl.useProgram(pr);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const ap = gl.getAttribLocation(pr, "p"); gl.enableVertexAttribArray(ap); gl.vertexAttribPointer(ap, 2, gl.FLOAT, false, 0, 0);
  const ur = gl.getUniformLocation(pr, "r"), ut = gl.getUniformLocation(pr, "t"), um = gl.getUniformLocation(pr, "m");
  const m = [0.5, 0.5], mm = [0.5, 0.5];
  addEventListener("pointermove", (e) => { m[0] = e.clientX / innerWidth; m[1] = 1 - e.clientY / innerHeight; });
  const medida = () => { const k = Math.min(devicePixelRatio, 1) * 0.5; c.width = innerWidth * k; c.height = innerHeight * k; gl.viewport(0, 0, c.width, c.height); };
  addEventListener("resize", medida); medida();
  const t0 = performance.now();
  (function cuadro() {
    mm[0] += (m[0] - mm[0]) * 0.02; mm[1] += (m[1] - mm[1]) * 0.02;
    gl.uniform2f(ur, c.width, c.height); gl.uniform1f(ut, (performance.now() - t0) / 1000); gl.uniform2f(um, mm[0], mm[1]);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); requestAnimationFrame(cuadro);
  })();
})();
