// Gold compass-dust layer behind the hero. Plain WebGL: no library, 30 fps cap, DPR <= 1.5, paused when hidden.
const VS = `attribute vec3 p;attribute float s;uniform float t,a;uniform vec2 m;varying float v;
void main(){float c=cos(t*.12+p.z*.4),n=sin(t*.12+p.z*.4);vec3 q=vec3(p.x*c-p.y*n,p.x*n+p.y*c,p.z+.12*sin(t*.5+p.x*4.));
float ti=1.05+m.y*.12;q=vec3(q.x,q.y*cos(ti)-q.z*sin(ti),q.y*sin(ti)+q.z*cos(ti));q.x+=m.x*.12*(q.z+1.);
float w=2.6+q.z;gl_Position=vec4((q.x*1.75+.95)/a*1.5,q.y*1.75,0.,w);gl_PointSize=s*5.2/w;v=clamp(.95-w*.17,.12,.8);}`;
const FS = `precision mediump float;varying float v;void main(){float d=length(gl_PointCoord-.5);if(d>.5)discard;gl_FragColor=vec4(.86,.71,.26,v*smoothstep(.5,.05,d));}`;

export function start(host) {
  const cv = document.createElement('canvas'); cv.setAttribute('aria-hidden', 'true');
  const gl = cv.getContext('webgl', { alpha: true, antialias: false, powerPreference: 'low-power' }); if (!gl) return;
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr);
  if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return; gl.useProgram(pr);
  const pts = [];
  for (let i = 0; i < 900; i++) { // three rings and eight rays of a compass rose, plus loose dust
    const k = i % 9, a = Math.random() * Math.PI * 2, j = () => (Math.random() - 0.5) * 0.035;
    if (k < 4) { const r = [0.55, 0.82, 0.82, 1.08][k]; pts.push(Math.cos(a) * r + j(), Math.sin(a) * r + j(), j() * 2, 1.4 + Math.random() * 1.6); }
    else if (k < 6) { const ray = Math.floor(Math.random() * 8), r = Math.random() * (ray % 2 ? 0.55 : 1), b = (ray * Math.PI) / 4; pts.push(Math.cos(b) * r + j(), Math.sin(b) * r + j(), 0.05 + j(), 1.2 + Math.random() * 1.8); }
    else { const r = 0.4 + Math.random() * 1.5; pts.push(Math.cos(a) * r, Math.sin(a) * r, (Math.random() - 0.5) * 1.3, 0.8 + Math.random() * 1.5); }
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pts), gl.STATIC_DRAW);
  const P = gl.getAttribLocation(pr, 'p'), Z = gl.getAttribLocation(pr, 's'); gl.enableVertexAttribArray(P); gl.enableVertexAttribArray(Z);
  gl.vertexAttribPointer(P, 3, gl.FLOAT, false, 16, 0); gl.vertexAttribPointer(Z, 1, gl.FLOAT, false, 16, 12);
  gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
  const u = (n) => gl.getUniformLocation(pr, n), T = u('t'), A = u('a'), MM = u('m');
  let dpr = 1, mx = 0, my = 0, x = 0, y = 0, last = 0, raf = 0, vis = true;
  const size = () => { dpr = Math.min(devicePixelRatio || 1, 1.5); cv.width = host.clientWidth * dpr; cv.height = host.clientHeight * dpr; gl.viewport(0, 0, cv.width, cv.height); };
  const draw = (now) => {
    raf = 0; if (!cv.isConnected) return stop(); if (!vis || document.hidden) return; raf = requestAnimationFrame(draw);
    if (now - last < 33) return; last = now; x += (mx - x) * 0.05; y += (my - y) * 0.05;
    gl.uniform1f(T, now / 1000); gl.uniform1f(A, cv.width / cv.height); gl.uniform2f(MM, x, y); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.POINTS, 0, pts.length / 4);
  };
  const wake = () => { if (!raf) raf = requestAnimationFrame(draw); };
  const move = (e) => { mx = (e.clientX / innerWidth - 0.5) * 2; my = (e.clientY / innerHeight - 0.5) * 2; };
  const io = new IntersectionObserver(([e]) => { vis = e.isIntersecting; host.querySelector('.orbit')?.classList.toggle('paused', !vis); if (vis) wake(); }), ro = new ResizeObserver(size);
  const stop = () => { io.disconnect(); ro.disconnect(); removeEventListener('pointermove', move); document.removeEventListener('visibilitychange', wake); gl.getExtension('WEBGL_lose_context')?.loseContext(); };
  host.prepend(cv); size(); io.observe(host); ro.observe(host); addEventListener('pointermove', move, { passive: true }); document.addEventListener('visibilitychange', wake); wake();
}
