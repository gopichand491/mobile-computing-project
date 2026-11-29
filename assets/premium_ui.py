"""
assets/premium_ui.py – SkillMatch Futuristic 3D UI, Custom Cursor, Sound Engine & Journey Chrome
Provides:
  - CSS 3D floating geometric shapes + lightweight Canvas 3D wireframe backdrop
  - Desktop-safe custom neon cursor with particle trail and click ripples
  - Web Audio synthesized UI sound effects (ON/OFF toggle + volume slider + voice-ducking guard)
  - Sequential 8-step Student Journey Progress Bar & Previous/Continue controls
  - Unified futuristic sidebar chrome, glowing headers, glass cards, floating AI dialog & footer
"""

import html as _html
import json
import os
import streamlit as st
import streamlit.components.v1 as components


# ═══════════════════════════════════════════════════════════════════════════════
# 1. CSS 3D FLOATING GEOMETRY BACKDROP (Zero-JS GPU Accelerated)
# ═══════════════════════════════════════════════════════════════════════════════

SCENE_3D_HTML = """
<div class="sm-scene-bg" aria-hidden="true">
    <div class="sm-aurora-blob" style="top:6%;left:8%;width:340px;height:340px;background:rgba(0,212,255,0.12);animation:orbFloat1 22s ease-in-out infinite;"></div>
    <div class="sm-aurora-blob" style="bottom:8%;right:6%;width:360px;height:360px;background:rgba(255,46,147,0.10);animation:orbFloat2 26s ease-in-out infinite;"></div>
    <div class="sm-aurora-blob" style="top:42%;left:48%;width:280px;height:280px;background:rgba(123,47,255,0.11);animation:orbFloat1 19s ease-in-out infinite reverse;"></div>
    <div class="sm-geo-cube" style="top:14%;right:11%;">
        <span></span><span></span><span></span><span></span><span></span><span></span>
    </div>
    <div class="sm-geo-cube" style="bottom:16%;left:9%;width:48px;height:48px;animation-duration:28s;animation-direction:reverse;opacity:0.26;">
        <span></span><span></span><span></span><span></span><span></span><span></span>
    </div>
    <div class="sm-geo-ring" style="top:20%;left:14%;width:180px;height:180px;"></div>
    <div class="sm-geo-ring" style="bottom:14%;right:16%;width:220px;height:220px;border-color:rgba(255,46,147,0.28);animation-direction:reverse;"></div>
</div>
"""


# ═══════════════════════════════════════════════════════════════════════════════
# 2. SOUND CUE QUEUE HELPERS (Preserved across st.rerun / st.switch_page)
# ═══════════════════════════════════════════════════════════════════════════════

def queue_sound(cue: str) -> None:
    """Queue a UI sound cue ('click'|'navigate'|'success'|'achievement'|'notification'|'download'|'error')."""
    pending = st.session_state.get("_sm_pending_sounds", [])
    if cue and len(pending) < 4:
        pending.append(cue)
        st.session_state["_sm_pending_sounds"] = pending


# ═══════════════════════════════════════════════════════════════════════════════
# 3. PARENT-DOCUMENT 3D CANVAS, CURSOR & SOUND ENGINE INJECTOR
# ═══════════════════════════════════════════════════════════════════════════════

_PARENT_RUNTIME_JS = r"""
(function() {
    try {
        var W = window;
        var D = document;
        if (!D || !D.body) return;

        var ENGINE_VER = 4;
        if (W.__smEngineVer === ENGINE_VER) {
            if (W.__smEnsureUI) W.__smEnsureUI();
            return;
        }
        W.__smEngineVer = ENGINE_VER;
        W.__smFuturisticEngine = true;

        var reducedMotion = !!(W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches);
        var cores = (W.navigator && W.navigator.hardwareConcurrency) || 4;
        var mem = (W.navigator && W.navigator.deviceMemory) || 4;
        var saveData = !!(W.navigator && W.navigator.connection && W.navigator.connection.saveData);
        var lowPerf = reducedMotion || cores <= 2 || mem <= 2 || saveData;

        // Clean any legacy elements from earlier versions
        ['sm-cursor-fx', 'sm-cursor-ring', 'sm-cursor-pointer'].forEach(function(oldId) {
            var el = D.getElementById(oldId);
            if (el && el.parentNode) el.parentNode.removeChild(el);
        });

        // ── A. Lightweight 3D Wireframe Polyhedrons + Particles Canvas ──
        if (!lowPerf && !D.getElementById('sm-bg-canvas')) {
            var cvs = D.createElement('canvas');
            cvs.id = 'sm-bg-canvas';
            cvs.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:0;opacity:0.78;';
            D.body.appendChild(cvs);

            var ctx = cvs.getContext('2d');
            var width = 0, height = 0;
            function resizeCanvas() {
                width = cvs.width = W.innerWidth || 1280;
                height = cvs.height = W.innerHeight || 720;
            }
            resizeCanvas();
            W.addEventListener('resize', resizeCanvas, {passive: true});

            var phi = (1 + Math.sqrt(5)) / 2;
            var rawV = [
                [-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0],
                [0, -1, phi], [0, 1, phi], [0, -1, -phi], [0, 1, -phi],
                [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1]
            ];
            var icoEdges = [
                [0,11],[0,5],[0,1],[0,7],[0,10],[1,5],[5,11],[11,10],[10,7],[7,1],
                [3,9],[3,4],[3,2],[3,6],[3,8],[4,9],[9,8],[8,6],[6,2],[2,4],
                [1,9],[5,4],[11,2],[10,6],[7,8],[0,1],[1,8],[5,9],[11,4],[10,2],[7,6]
            ];
            var octV = [[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
            var octEdges = [[0,2],[0,3],[0,4],[0,5],[1,2],[1,3],[1,4],[1,5],[2,4],[4,3],[3,5],[5,2]];

            var pCount = (width < 768) ? 12 : 28;
            var parts = [];
            var hues = ['#00D4FF', '#7B2FFF', '#FF2E93', '#00F5D4', '#FFD166'];
            for (var i = 0; i < pCount; i++) {
                parts.push({
                    x: Math.random(),
                    y: Math.random(),
                    z: 0.3 + Math.random() * 0.9,
                    vy: -0.0004 - Math.random() * 0.0006,
                    vx: (Math.random() - 0.5) * 0.0003,
                    r: 1.2 + Math.random() * 2.2,
                    c: hues[i % hues.length]
                });
            }

            var mx = 0.5, my = 0.5, t = 0, lastBgTs = 0;
            W.addEventListener('pointermove', function(e) {
                if (e.pointerType !== 'touch') {
                    mx = e.clientX / Math.max(1, width);
                    my = e.clientY / Math.max(1, height);
                }
            }, {capture: true, passive: true});

            function projectPoly(verts, edges, cx, cy, scale, rx, ry, strokeColor, nodeColor) {
                var sinX = Math.sin(rx), cosX = Math.cos(rx);
                var sinY = Math.sin(ry), cosY = Math.cos(ry);
                var pts = [];
                for (var i = 0; i < verts.length; i++) {
                    var x = verts[i][0], y = verts[i][1], z = verts[i][2];
                    var y1 = y * cosX - z * sinX;
                    var z1 = y * sinX + z * cosX;
                    var x2 = x * cosY + z1 * sinY;
                    var z2 = -x * sinY + z1 * cosY;
                    var fov = 4.2 / (4.2 + z2);
                    pts.push([cx + x2 * scale * fov, cy + y1 * scale * fov, fov]);
                }
                ctx.lineWidth = 1.1;
                ctx.strokeStyle = strokeColor;
                ctx.beginPath();
                for (var e = 0; e < edges.length; e++) {
                    var a = pts[edges[e][0]], b = pts[edges[e][1]];
                    ctx.moveTo(a[0], a[1]);
                    ctx.lineTo(b[0], b[1]);
                }
                ctx.stroke();
                ctx.fillStyle = nodeColor;
                for (var k = 0; k < pts.length; k++) {
                    ctx.beginPath();
                    ctx.arc(pts[k][0], pts[k][1], 2.2 * pts[k][2], 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            function animLoop(ts) {
                if (!D.hidden && (!lastBgTs || ts - lastBgTs >= 32)) {
                    lastBgTs = ts;
                    t += 0.015;
                    ctx.clearRect(0, 0, width, height);
                    for (var i = 0; i < parts.length; i++) {
                        var p = parts[i];
                        p.y += p.vy;
                        p.x += p.vx;
                        if (p.y < -0.05) p.y = 1.05;
                        if (p.x < -0.05) p.x = 1.05;
                        if (p.x > 1.05) p.x = -0.05;
                        var px = p.x * width + (mx - 0.5) * 18 * p.z;
                        var py = p.y * height + (my - 0.5) * 18 * p.z;
                        ctx.globalAlpha = 0.36 * p.z;
                        ctx.fillStyle = p.c;
                        ctx.beginPath();
                        ctx.arc(px, py, p.r, 0, Math.PI * 2);
                        ctx.fill();
                    }
                    ctx.globalAlpha = 1;
                    if (width >= 768) {
                        var parX = (mx - 0.5) * 26;
                        var parY = (my - 0.5) * 26;
                        projectPoly(rawV, icoEdges, width * 0.87 - parX, height * 0.24 - parY, 44, t * 0.7, t * 0.9, 'rgba(0,212,255,0.22)', 'rgba(0,245,212,0.55)');
                        projectPoly(octV, octEdges, width * 0.14 + parX, height * 0.78 + parY, 46, -t * 0.8, t * 0.6, 'rgba(255,46,147,0.20)', 'rgba(123,47,255,0.55)');
                    }
                }
                W.requestAnimationFrame(animLoop);
            }
            W.requestAnimationFrame(animLoop);
        }

        // ── B. Persistent Top-Level Custom Futuristic Arrow + Magnetic Ring + Trail ──
        var cursorDesktopCapable = !!(W.matchMedia && W.matchMedia('(hover: hover) and (pointer: fine)').matches && !reducedMotion);
        W.__smCursorDesk = cursorDesktopCapable;

        if (cursorDesktopCapable) {
            var fxCanvas = D.createElement('canvas');
            fxCanvas.id = 'sm-cursor-fx';
            fxCanvas.style.pointerEvents = 'none';
            D.body.appendChild(fxCanvas);

            var ring = D.createElement('div');
            ring.id = 'sm-cursor-ring';
            ring.style.pointerEvents = 'none';
            D.body.appendChild(ring);

            var ptr = D.createElement('div');
            ptr.id = 'sm-cursor-pointer';
            ptr.style.pointerEvents = 'none';
            ptr.innerHTML =
                '<svg width="28" height="28" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg" style="pointer-events:none;display:block;">' +
                '<defs>' +
                '<radialGradient id="smTipHalo" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(5 5) scale(8)">' +
                '<stop offset="0%" stop-color="#00F5D4" stop-opacity="0.58"/><stop offset="100%" stop-color="#00D4FF" stop-opacity="0"/>' +
                '</radialGradient>' +
                '<linearGradient id="smPtrLeft" x1="3" y1="2" x2="14" y2="23" gradientUnits="userSpaceOnUse">' +
                '<stop offset="0%" stop-color="#00F5D4"/><stop offset="60%" stop-color="#00D4FF"/><stop offset="100%" stop-color="#4D7CFE"/>' +
                '</linearGradient>' +
                '<linearGradient id="smPtrRight" x1="3" y1="2" x2="23" y2="15" gradientUnits="userSpaceOnUse">' +
                '<stop offset="0%" stop-color="#38F9D7"/><stop offset="50%" stop-color="#7B2FFF"/><stop offset="100%" stop-color="#FF2E93"/>' +
                '</linearGradient>' +
                '</defs>' +
                '<circle cx="5" cy="5" r="7.5" fill="url(#smTipHalo)"/>' +
                '<path d="M3 2L11.6 24.5L13.5 14.5Z" fill="url(#smPtrLeft)"/>' +
                '<path d="M3 2L24.5 12.6L13.5 14.5Z" fill="url(#smPtrRight)"/>' +
                '<path d="M3 2L24.5 12.6L14.2 14.6L11.6 24.5L3 2Z" stroke="#ECFEFF" stroke-width="1.35" stroke-linejoin="round"/>' +
                '<circle cx="11.2" cy="11.2" r="1.45" fill="#FFFFFF"/>' +
                '</svg>';
            D.body.appendChild(ptr);

            var fxCtx = fxCanvas.getContext('2d');
            var fxW = 0, fxH = 0;
            function resizeFx() {
                var dpr = Math.min(1.5, W.devicePixelRatio || 1);
                fxW = W.innerWidth || 1280;
                fxH = W.innerHeight || 720;
                fxCanvas.width = Math.round(fxW * dpr);
                fxCanvas.height = Math.round(fxH * dpr);
                if (fxCtx) fxCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
            }
            resizeFx();
            W.addEventListener('resize', resizeFx, {passive: true});

            var trail = [];
            var ripples = [];
            var trailHues = ['#00F5D4', '#00D4FF', '#7B2FFF', '#FF2E93'];
            var stPtr = W.__smPtrState || { x: -200, y: -200, visible: false };
            W.__smPtrState = stPtr;

            var tx = stPtr.x, ty = stPtr.y;
            var rx = tx, ry = ty;
            var lastSpawnX = tx, lastSpawnY = ty;
            var visible = !!stPtr.visible;
            var suppressForText = false;
            var isHoverState = false;
            var downUntil = 0;
            var pendingTarget = null;
            var lastCheckedTarget = null;
            var pointerDirty = visible;
            var mainRaf = 0;
            var lastSpawn = 0;

            function ensureCursorNodesMounted() {
                if (!D.body) return;
                if (!D.body.contains(fxCanvas)) D.body.appendChild(fxCanvas);
                if (!D.body.contains(ring)) D.body.appendChild(ring);
                if (!D.body.contains(ptr)) D.body.appendChild(ptr);
            }

            function resolveElementTarget(tgt, cx, cy) {
                try {
                    if (tgt && tgt.nodeType === 1) return tgt;
                    if (tgt && tgt.parentElement) return tgt.parentElement;
                    if (cx >= 0 && cy >= 0 && D.elementFromPoint) return D.elementFromPoint(cx, cy);
                } catch(e) {}
                return null;
            }

            function applyHoverClasses(rawTgt, cx, cy) {
                var tgt = resolveElementTarget(rawTgt, cx, cy);
                if (!tgt) {
                    suppressForText = false;
                    isHoverState = false;
                    ring.classList.remove('is-hover');
                    ptr.classList.remove('is-hover');
                    lastCheckedTarget = null;
                    return;
                }
                if (tgt === lastCheckedTarget && D.contains(tgt)) return;
                lastCheckedTarget = tgt;
                if (!tgt.closest) {
                    suppressForText = false;
                    isHoverState = false;
                } else {
                    var isSelectBox = !!tgt.closest('[data-baseweb="select"], [role="combobox"], [role="listbox"]');
                    var isNativeText = !isSelectBox && !!tgt.closest('input:not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([readonly]), textarea, [contenteditable="true"]');
                    var isInter = isSelectBox || !!tgt.closest('button, a, [role="button"], [role="tab"], [role="option"], .glass-card, .workflow-card, .career-card, .sm-badge-card, [data-testid="stMetric"], summary');
                    suppressForText = isNativeText;
                    isHoverState = !isNativeText && isInter;
                }
                ring.classList.toggle('is-hover', isHoverState);
                ptr.classList.toggle('is-hover', isHoverState);
            }

            function renderImmediatePointer() {
                if (!visible) return;
                var now = (W.performance && W.performance.now) ? W.performance.now() : Date.now();
                var isDownNow = now < downUntil;
                var ptrScale = isDownNow ? 0.88 : (isHoverState ? 1.12 : 1);
                ptr.style.transform = 'translate3d(' + tx + 'px,' + ty + 'px,0) scale(' + ptrScale + ')';
                var op = suppressForText ? '0' : '1';
                if (ptr.style.opacity !== op) ptr.style.opacity = op;
                if (ring.style.opacity !== op) ring.style.opacity = op;
            }

            function scheduleCursorFrame() {
                if (!mainRaf) {
                    mainRaf = W.requestAnimationFrame(stepCursorFrame);
                }
            }

            function stepCursorFrame(now) {
                mainRaf = 0;
                try {
                    ensureCursorNodesMounted();
                    var keepRunning = false;
                    var isDownNow = now < downUntil;
                    ring.classList.toggle('is-down', isDownNow);

                    if (pointerDirty) {
                        pointerDirty = false;
                        if (!visible) {
                            rx = tx;
                            ry = ty;
                        }
                        visible = true;
                        stPtr.x = tx;
                        stPtr.y = ty;
                        stPtr.visible = true;
                        D.body.classList.add('sm-cursor-enabled');
                        applyHoverClasses(pendingTarget, tx, ty);
                        renderImmediatePointer();

                        if (!suppressForText) {
                            var moveDist = Math.hypot(tx - lastSpawnX, ty - lastSpawnY);
                            if (moveDist > 5 && now - lastSpawn > 16) {
                                lastSpawn = now;
                                lastSpawnX = tx;
                                lastSpawnY = ty;
                                if (trail.length >= 16) trail.shift();
                                trail.push({
                                    x: tx + 3,
                                    y: ty + 3,
                                    vx: (Math.random() - 0.5) * 0.55,
                                    vy: (Math.random() - 0.5) * 0.55,
                                    r: 2.0 + Math.random() * 1.4,
                                    alpha: 0.78,
                                    color: trailHues[(trail.length + Math.floor(Math.abs(tx))) % trailHues.length]
                                });
                            }
                        }
                    } else if (visible) {
                        renderImmediatePointer();
                    }

                    if (isDownNow) keepRunning = true;

                    // Fast responsive magnetic ring (GPU transform only)
                    var dx = tx - rx;
                    var dy = ty - ry;
                    if (Math.abs(dx) > 0.45 || Math.abs(dy) > 0.45) {
                        rx += dx * 0.65;
                        ry += dy * 0.65;
                        keepRunning = true;
                    } else {
                        rx = tx;
                        ry = ty;
                    }
                    var ringScale = isDownNow ? 0.78 : (isHoverState ? 1.38 : 1);
                    ring.style.transform = 'translate3d(' + rx.toFixed(1) + 'px,' + ry.toFixed(1) + 'px,0) scale(' + ringScale + ')';

                    if (fxCtx && (trail.length > 0 || ripples.length > 0)) {
                        fxCtx.clearRect(0, 0, fxW, fxH);
                        for (var i = trail.length - 1; i >= 0; i--) {
                            var p = trail[i];
                            p.x += p.vx;
                            p.y += p.vy;
                            p.alpha *= 0.84;
                            p.r *= 0.94;
                            if (p.alpha < 0.05) {
                                trail.splice(i, 1);
                                continue;
                            }
                            fxCtx.globalAlpha = p.alpha;
                            fxCtx.fillStyle = p.color;
                            fxCtx.beginPath();
                            fxCtx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
                            fxCtx.fill();
                        }
                        for (var j = ripples.length - 1; j >= 0; j--) {
                            var rp = ripples[j];
                            rp.r += 3.6;
                            rp.alpha *= 0.87;
                            if (rp.alpha < 0.04) {
                                ripples.splice(j, 1);
                                continue;
                            }
                            fxCtx.globalAlpha = rp.alpha;
                            fxCtx.strokeStyle = rp.color;
                            fxCtx.lineWidth = 2;
                            fxCtx.beginPath();
                            fxCtx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
                            fxCtx.stroke();
                        }
                        fxCtx.globalAlpha = 1;
                        if (trail.length > 0 || ripples.length > 0) keepRunning = true;
                    } else if (fxCtx) {
                        fxCtx.clearRect(0, 0, fxW, fxH);
                    }

                    if (keepRunning) scheduleCursorFrame();
                } catch(e) {}
            }

            function queueMove(cx, cy, tgt) {
                if (typeof cx !== 'number' || typeof cy !== 'number' || isNaN(cx) || isNaN(cy)) return;
                tx = cx;
                ty = cy;
                if (!visible) {
                    rx = cx;
                    ry = cy;
                }
                visible = true;
                stPtr.x = cx;
                stPtr.y = cy;
                stPtr.visible = true;
                if (tgt) pendingTarget = tgt;
                pointerDirty = true;
                D.body.classList.add('sm-cursor-enabled');
                applyHoverClasses(pendingTarget, tx, ty);
                renderImmediatePointer();
                scheduleCursorFrame();
            }

            function triggerRipple(cx, cy) {
                var now = (W.performance && W.performance.now) ? W.performance.now() : Date.now();
                downUntil = now + 130;
                ring.classList.add('is-down');
                if (ripples.length >= 6) ripples.shift();
                ripples.push({ x: cx, y: cy, r: 6, alpha: 0.90, color: '#00F5D4' });
                ripples.push({ x: cx, y: cy, r: 2, alpha: 0.70, color: '#FF2E93' });
                pointerDirty = true;
                renderImmediatePointer();
                scheduleCursorFrame();
            }

            function releasePress() {
                downUntil = 0;
                ring.classList.remove('is-down');
                pointerDirty = true;
                renderImmediatePointer();
                scheduleCursorFrame();
            }

            W.__smRelayPointer = function(px, py, tgt) { queueMove(px, py, tgt); };
            W.__smRelayClick = function(px, py) { triggerRipple(px, py); };
            W.__smRelayUp = function() { releasePress(); };

            function handleTouchAbort() {
                visible = false;
                stPtr.visible = false;
                downUntil = 0;
                D.body.classList.remove('sm-cursor-enabled');
                ptr.style.opacity = '0';
                ring.style.opacity = '0';
            }

            function onMoveEvt(e) {
                if (e.pointerType === 'touch') {
                    handleTouchAbort();
                    return;
                }
                queueMove(e.clientX, e.clientY, e.target);
            }

            function onDownEvt(e) {
                if (e.pointerType === 'touch') return;
                queueMove(e.clientX, e.clientY, e.target);
                triggerRipple(e.clientX, e.clientY);
            }

            // Capture-phase listeners on window & document so clicks/drags/React portals/scrolls never freeze cursor
            W.addEventListener('pointermove', onMoveEvt, {capture: true, passive: true});
            W.addEventListener('mousemove', onMoveEvt, {capture: true, passive: true});
            W.addEventListener('pointerdown', onDownEvt, {capture: true, passive: true});
            W.addEventListener('mousedown', onDownEvt, {capture: true, passive: true});
            W.addEventListener('pointerup', releasePress, {capture: true, passive: true});
            W.addEventListener('mouseup', releasePress, {capture: true, passive: true});
            W.addEventListener('dragend', releasePress, {capture: true, passive: true});
            W.addEventListener('dragover', onMoveEvt, {capture: true, passive: true});

            D.documentElement.addEventListener('mouseleave', function(e) {
                if (!e.relatedTarget && !e.toElement) {
                    visible = false;
                    stPtr.visible = false;
                    downUntil = 0;
                    ptr.style.opacity = '0';
                    ring.style.opacity = '0';
                }
            });

            W.addEventListener('blur', function() {
                downUntil = 0;
                ring.classList.remove('is-down');
            });

            // Forward pointer coordinates from any visible same-origin component iframes (e.g. Hardware Mic Studio)
            function bindIframe(ifr) {
                try {
                    if (!ifr || ifr.__smBoundCursor || (ifr.getAttribute('height') === '0')) return;
                    ifr.__smBoundCursor = true;
                    function hookWin() {
                        try {
                            var cw = ifr.contentWindow;
                            if (!cw || cw.__smCursorHooked) return;
                            cw.__smCursorHooked = true;
                            var fwdMove = function(e) {
                                if (e.pointerType === 'touch') return;
                                var fr = ifr.getBoundingClientRect();
                                queueMove(fr.left + e.clientX, fr.top + e.clientY, e.target);
                            };
                            var fwdDown = function(e) {
                                if (e.pointerType === 'touch') return;
                                var fr = ifr.getBoundingClientRect();
                                queueMove(fr.left + e.clientX, fr.top + e.clientY, e.target);
                                triggerRipple(fr.left + e.clientX, fr.top + e.clientY);
                            };
                            cw.addEventListener('pointermove', fwdMove, {capture: true, passive: true});
                            cw.addEventListener('mousemove', fwdMove, {capture: true, passive: true});
                            cw.addEventListener('pointerdown', fwdDown, {capture: true, passive: true});
                            cw.addEventListener('pointerup', releasePress, {capture: true, passive: true});
                        } catch(err) {}
                    }
                    hookWin();
                    ifr.addEventListener('load', hookWin, {passive: true});
                } catch(e) {}
            }
            D.querySelectorAll('iframe').forEach(bindIframe);
            if (W.MutationObserver) {
                var mo = new MutationObserver(function(muts) {
                    for (var i = 0; i < muts.length; i++) {
                        var added = muts[i].addedNodes;
                        for (var j = 0; j < added.length; j++) {
                            var node = added[j];
                            if (node && node.nodeType === 1) {
                                if (node.tagName === 'IFRAME') bindIframe(node);
                                else if (node.querySelectorAll) node.querySelectorAll('iframe').forEach(bindIframe);
                            }
                        }
                    }
                });
                mo.observe(D.body, {childList: true, subtree: true});
            }

            if (visible && tx >= 0 && ty >= 0) {
                D.body.classList.add('sm-cursor-enabled');
                renderImmediatePointer();
                scheduleCursorFrame();
            }
        }

        // ── C. Web Audio Futuristic Sound Engine + HUD ──
        var storedEnabled = W.localStorage.getItem('sm_sound_enabled');
        var enabled = (storedEnabled === null) ? true : (storedEnabled === 'true');
        var volume = parseFloat(W.localStorage.getItem('sm_sound_volume') || '0.35');
        if (isNaN(volume)) volume = 0.35;

        var audioCtx = null;
        var unlocked = false;

        function unlockAudio() {
            if (unlocked) return;
            unlocked = true;
            try {
                var AC = W.AudioContext || W.webkitAudioContext;
                if (AC && !audioCtx) audioCtx = new AC();
                if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume();
            } catch(e) {}
        }
        D.addEventListener('pointerdown', unlockAudio, {once: true, capture: true, passive: true});
        D.addEventListener('keydown', unlockAudio, {once: true, capture: true, passive: true});

        function isVoiceBusy() {
            try {
                var auds = D.querySelectorAll('audio');
                for (var i = 0; i < auds.length; i++) {
                    if (!auds[i].paused && !auds[i].ended && auds[i].currentTime > 0) return true;
                }
                if (W.speechSynthesis && W.speechSynthesis.speaking) return true;
                var stopRec = D.querySelector('[data-testid="stAudioInput"] button[aria-label*="Stop"]');
                if (stopRec) return true;
            } catch(e) {}
            return false;
        }

        function playNote(freq, dur, wave, gainScale, delaySec) {
            if (!enabled || !unlocked || volume <= 0.01 || isVoiceBusy()) return;
            try {
                if (!audioCtx) {
                    var AC = W.AudioContext || W.webkitAudioContext;
                    if (!AC) return;
                    audioCtx = new AC();
                }
                if (audioCtx.state === 'suspended') audioCtx.resume();
                var t0 = audioCtx.currentTime + (delaySec || 0);
                var osc = audioCtx.createOscillator();
                var gain = audioCtx.createGain();
                osc.type = wave || 'sine';
                osc.frequency.setValueAtTime(freq, t0);
                var amp = Math.max(0.005, Math.min(0.22, volume * (gainScale || 0.2)));
                gain.gain.setValueAtTime(0.0001, t0);
                gain.gain.linearRampToValueAtTime(amp, t0 + 0.012);
                gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
                osc.connect(gain);
                gain.connect(audioCtx.destination);
                osc.start(t0);
                osc.stop(t0 + dur + 0.02);
            } catch(e) {}
        }

        var soundAPI = {
            isEnabled: function() { return enabled; },
            getVolume: function() { return volume; },
            setEnabled: function(val) {
                enabled = !!val;
                W.localStorage.setItem('sm_sound_enabled', String(enabled));
                syncHud();
                if (enabled) {
                    unlockAudio();
                    playNote(740, 0.09, 'sine', 0.18, 0);
                }
                return enabled;
            },
            setVolume: function(v) {
                volume = Math.max(0, Math.min(1, parseFloat(v) || 0));
                W.localStorage.setItem('sm_sound_volume', String(volume));
                syncHud();
            },
            play: function(kind) {
                if (!enabled || !unlocked || volume <= 0.01 || isVoiceBusy()) return;
                switch(kind) {
                    case 'click': playNote(840, 0.055, 'sine', 0.16, 0); break;
                    case 'hover': playNote(1180, 0.035, 'sine', 0.055, 0); break;
                    case 'navigate':
                        playNote(520, 0.08, 'triangle', 0.14, 0);
                        playNote(780, 0.10, 'sine', 0.14, 0.055);
                        break;
                    case 'success':
                        playNote(523.25, 0.12, 'sine', 0.18, 0);
                        playNote(659.25, 0.12, 'sine', 0.18, 0.09);
                        playNote(783.99, 0.22, 'sine', 0.20, 0.18);
                        break;
                    case 'achievement':
                        [523.25, 659.25, 783.99, 1046.5].forEach(function(f, idx) {
                            playNote(f, 0.18, 'triangle', 0.19, idx * 0.075);
                        });
                        break;
                    case 'notification':
                        playNote(880, 0.09, 'sine', 0.16, 0);
                        playNote(1174.66, 0.16, 'sine', 0.16, 0.08);
                        break;
                    case 'download':
                        playNote(784, 0.09, 'sine', 0.16, 0);
                        playNote(587.3, 0.09, 'sine', 0.15, 0.07);
                        playNote(987.8, 0.18, 'triangle', 0.17, 0.15);
                        break;
                    case 'error':
                        playNote(320, 0.12, 'triangle', 0.16, 0);
                        playNote(240, 0.16, 'triangle', 0.15, 0.10);
                        break;
                }
            }
        };
        W.skillmatchSound = soundAPI;

        function mountHud() {
            if (D.getElementById('sm-sound-hud')) return;
            var hud = D.createElement('div');
            hud.id = 'sm-sound-hud';
            hud.innerHTML =
                '<button id="sm-hud-btn" type="button" title="Toggle Futuristic Sound Effects">🔊</button>' +
                '<input id="sm-hud-vol" type="range" min="0" max="100" value="' + Math.round(volume * 100) + '" title="UI Sound Volume" />' +
                '<span id="sm-hud-lbl" style="font-size:11px;color:#00D4FF;">SFX</span>';
            D.body.appendChild(hud);

            D.getElementById('sm-hud-btn').addEventListener('click', function(ev) {
                ev.stopPropagation();
                soundAPI.setEnabled(!soundAPI.isEnabled());
            });
            D.getElementById('sm-hud-vol').addEventListener('input', function(ev) {
                soundAPI.setVolume((parseFloat(ev.target.value) || 0) / 100);
                if (!soundAPI.isEnabled() && parseFloat(ev.target.value) > 0) {
                    soundAPI.setEnabled(true);
                }
            });
        }

        function syncHud() {
            var btn = D.getElementById('sm-hud-btn');
            var vol = D.getElementById('sm-hud-vol');
            var lbl = D.getElementById('sm-hud-lbl');
            var hud = D.getElementById('sm-sound-hud');
            if (btn) btn.textContent = enabled ? '🔊' : '🔇';
            if (vol) vol.value = String(Math.round(volume * 100));
            if (lbl) lbl.textContent = enabled ? Math.round(volume * 100) + '%' : 'OFF';
            if (hud) hud.style.borderColor = enabled ? 'rgba(0,245,212,0.48)' : 'rgba(255,46,147,0.38)';
        }

        mountHud();
        syncHud();

        D.addEventListener('click', function(e) {
            var tgt = e.target;
            if (!tgt || !tgt.closest) return;
            if (tgt.closest('#sm-sound-hud')) return;
            if (tgt.closest('[data-testid="stDownloadButton"] button')) {
                soundAPI.play('download');
            } else if (tgt.closest('[data-testid="stSidebarNav"] a, .stPageLink a')) {
                soundAPI.play('navigate');
            } else if (tgt.closest('button, [role="tab"]')) {
                var txt = (tgt.closest('button, [role="tab"]').innerText || '');
                if (!/Record|Replay|Listen|Voice/i.test(txt)) {
                    soundAPI.play('click');
                }
            }
        }, true);

        var lastHover = 0;
        D.addEventListener('mouseover', function(e) {
            if (!enabled || !unlocked) return;
            var now = Date.now();
            if (now - lastHover < 260) return;
            var tgt = e.target;
            if (tgt && tgt.closest && tgt.closest('.workflow-card, .career-card, .sm-badge-card, button[kind="primary"]')) {
                lastHover = now;
                soundAPI.play('hover');
            }
        }, {passive: true});

        W.__smEnsureUI = function() {
            if (W.__smCursorDesk) D.body.classList.add('sm-cursor-enabled');
            if (W.__smPtrState && W.__smPtrState.visible && W.__smRelayPointer) {
                W.__smRelayPointer(W.__smPtrState.x, W.__smPtrState.y, null);
            }
            D.querySelectorAll('iframe').forEach(function(ifr) {
                if (typeof bindIframe === 'function') bindIframe(ifr);
            });
            mountHud();
            syncHud();
        };
        W.__smEnsureUI();
    } catch(err) {}
})();
"""


def _inject_parent_runtime(pending_cues: list) -> None:
    """
    Inject idempotent top-level 3D canvas, persistent GPU neon cursor + trail + click ripples,
    and Web Audio SFX directly into `window.parent.document.head` so it survives all
    Streamlit SPA navigations, button reruns, modals, and iframe unmounts.
    """
    cues_json = json.dumps(pending_cues or [])
    runtime_js_json = json.dumps(_PARENT_RUNTIME_JS).replace("</", "<\\/")
    script_html = f"""
    <script>
    (function() {{
        try {{
            var W = window.parent || window;
            var D = W.document;
            if (!D || !D.head || !D.body) return;

            if (W.__smEngineVer !== 4) {{
                var oldScr = D.getElementById('sm-futuristic-runtime-v4');
                if (oldScr && oldScr.parentNode) oldScr.parentNode.removeChild(oldScr);
                var s = D.createElement('script');
                s.id = 'sm-futuristic-runtime-v4';
                s.text = {runtime_js_json};
                D.head.appendChild(s);
            }} else if (W.__smEnsureUI) {{
                W.__smEnsureUI();
            }}

            var cues = {cues_json};
            if (W.skillmatchSound && Array.isArray(cues)) {{
                cues.forEach(function(c, idx) {{
                    setTimeout(function() {{ W.skillmatchSound.play(c); }}, idx * 140);
                }});
            }}
        }} catch(err) {{}}
    }})();
    </script>
    """
    components.html(script_html, height=0)


# ═══════════════════════════════════════════════════════════════════════════════
# 4. FLOATING AI ASSISTANT MODAL DIALOG
# ═══════════════════════════════════════════════════════════════════════════════

@st.dialog("🤖 SkillMatch AI Career Assistant", width="large")
def show_ai_assistant_dialog():
    """Renders the interactive AI Career Mentor modal accessible from any page."""
    from modules.ai_chatbot import (
        get_api_credentials,
        generate_ai_response,
        is_plausible_gemini_key,
        save_gemini_api_key,
        stream_text,
        test_gemini_connection,
    )

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    student_name = st.session_state.get("student_name")
    student_id = st.session_state.get("student_id")
    raw_career = st.session_state.get("selected_career")

    s_name = _html.escape(student_name) if student_name else "Guest Student"
    t_career = _html.escape(str(raw_career)) if (raw_career and str(raw_career).strip().lower() != "none") else "Not Selected Yet"

    creds = get_api_credentials()
    if creds["is_configured"]:
        p_name = "GEMINI" if creds["provider"] == "gemini" else "OPENAI"
        badge_html = f'<span style="background:rgba(0,245,212,0.16); color:#00F5D4; padding:2px 9px; border-radius:12px; font-size:0.75rem; font-weight:700;">🟢 LIVE AI ({p_name})</span>'
    else:
        badge_html = '<span style="background:rgba(0,212,255,0.16); color:#00D4FF; padding:2px 9px; border-radius:12px; font-size:0.75rem; font-weight:700;">⚡ LOCAL AI ACTIVE</span>'

    st.markdown(f"""
    <div style="background:rgba(0,212,255,0.07); border:1px solid rgba(0,212,255,0.25);
                border-radius:12px; padding:0.65rem 1rem; margin-bottom:0.8rem; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <span style="color:#B8CBE6; font-size:0.85rem;">👤 <strong>{s_name}</strong> &nbsp;|&nbsp; 🎯 Target: <strong>{t_career}</strong></span>
        {badge_html}
    </div>
    """, unsafe_allow_html=True)

    with st.expander("⚙️ Connect Live Gemini / OpenAI API (Optional)", expanded=False):
        st.markdown("Built-in Local AI is active by default. Add a Google Gemini key below for cloud reasoning:")
        save_to_secrets = st.checkbox("💾 Save key to local `.streamlit/secrets.toml`", value=True, key="dlg_chk_secrets")
        c_k1, c_k2 = st.columns([3, 1])
        with c_k1:
            user_key = st.text_input(
                "Gemini API Key:", type="password", placeholder="AIzaSy...",
                key="dlg_quick_key", label_visibility="collapsed"
            )
        with c_k2:
            if st.button("💾 Activate", key="dlg_save_key", use_container_width=True):
                clean_k = user_key.strip().strip('"').strip("'") or (creds.get("gemini_key") or "")
                if not is_plausible_gemini_key(clean_k):
                    st.error("Enter a valid Google Gemini API key (starts with 'AIzaSy').")
                else:
                    probe = test_gemini_connection(clean_k)
                    if probe.get("ok"):
                        import hashlib
                        sig_k = hashlib.sha256(clean_k.encode("utf-8")).hexdigest()[:12]
                        st.session_state["GEMINI_API_KEY"] = clean_k
                        st.session_state["custom_gemini_key"] = clean_k
                        st.session_state["gemini_conn_status"] = {**probe, "key_sig": sig_k}
                        if save_to_secrets or not creds.get("gemini_key"):
                            save_gemini_api_key(clean_k)
                        queue_sound("success")
                        st.success(f"✅ Live AI Activated ({probe.get('model')}) & Saved!")
                        st.rerun()
                    else:
                        st.error(f"❌ Verification failed: {probe.get('error')}")

        if creds["is_configured"] and st.button("🔄 Reset to Local AI", key="dlg_reset_key", use_container_width=True):
            st.session_state.pop("GEMINI_API_KEY", None)
            st.session_state.pop("custom_gemini_key", None)
            st.rerun()

    c_q1, c_q2 = st.columns(2)
    selected_quick = None
    with c_q1:
        if st.button("🎯 Best careers for my skills?", key="dlg_q1", use_container_width=True):
            selected_quick = "What career paths best match my current skills and academic profile?"
    with c_q2:
        prompt_career_label = t_career if t_career != "Not Selected Yet" else "my target career"
        if st.button(f"📉 Skill gaps for {prompt_career_label[:22]}?", key="dlg_q2", use_container_width=True):
            selected_quick = f"What specific skill gaps do I have for {prompt_career_label}, and how can I start learning them?"

    chat_box = st.container(height=320)
    with chat_box:
        if not st.session_state.chat_messages:
            st.info("👋 Hello! Ask me anything about your career path, skills, interviews, or learning roadmap.")
        for msg in st.session_state.chat_messages:
            role = msg["role"]
            with st.chat_message(role, avatar="👤" if role == "user" else "🤖"):
                st.markdown(msg["content"])

    user_input = st.chat_input("Type your question here...", key="dlg_chat_input")
    active_prompt = selected_quick or user_input
    if active_prompt:
        with chat_box:
            with st.chat_message("user", avatar="👤"):
                st.markdown(active_prompt)
        st.session_state.chat_messages.append({"role": "user", "content": active_prompt})
        with chat_box:
            with st.chat_message("assistant", avatar="🤖"):
                with st.spinner("Analyzing profile & formulating response..."):
                    try:
                        reply = generate_ai_response(
                            user_query=active_prompt,
                            chat_history=st.session_state.chat_messages[:-1],
                            student_id=student_id,
                        )
                        st.write_stream(stream_text(reply))
                        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
                    except Exception as e:
                        st.error(f"Error: {e}")

    c_f1, c_f2 = st.columns(2)
    with c_f1:
        if st.button("🗑️ Clear Chat", key="dlg_clear_btn", use_container_width=True):
            st.session_state.chat_messages = []
            st.rerun()
    with c_f2:
        if st.button("↗️ Full-Screen Assistant", key="dlg_full_screen_btn", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/13_AI_Career_Assistant.py")


# ═══════════════════════════════════════════════════════════════════════════════
# 5. GLOBAL SIDEBAR CHROME & FLOATING TRIGGER
# ═══════════════════════════════════════════════════════════════════════════════

def render_floating_ai_assistant():
    """Render unified sidebar status/journey tracker + bottom-right floating AI launch button."""
    page_id = st.session_state.get("_page_id", "global")
    student_id = st.session_state.get("student_id")
    student_name = st.session_state.get("student_name")

    with st.sidebar:
        st.markdown("""
        <div style="text-align:center; padding: 0.4rem 0 0.6rem 0;">
            <span style="font-family:'Orbitron',sans-serif; font-size:1.1rem; font-weight:800;
                background:linear-gradient(135deg,#00D4FF,#7B2FFF,#FF2E93);
                -webkit-background-clip:text; -webkit-text-fill-color:transparent;">
                🎯 SkillMatch AI
            </span>
        </div>
        """, unsafe_allow_html=True)

        if student_id and student_name:
            try:
                from modules.student_journey import get_journey_state
                jstate = get_journey_state(student_id)
                nxt = jstate["next_step"]
                st.markdown(f"""
                <div style="background:linear-gradient(135deg,rgba(0,212,255,0.10),rgba(123,47,255,0.10));
                            border:1px solid rgba(0,245,212,0.32); border-radius:12px; padding:0.65rem 0.85rem; margin-bottom:0.6rem;">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <span style="color:#00F5D4;font-size:0.7rem;font-weight:700;letter-spacing:0.05em;">ACTIVE LEARNER</span>
                        <span style="color:#00D4FF;font-size:0.72rem;font-weight:700;">{jstate['completed_count']}/8 Steps</span>
                    </div>
                    <p style="color:#FFFFFF;margin:0.15rem 0 0.25rem 0;font-weight:700;font-size:0.9rem;">👤 {_html.escape(str(student_name))}</p>
                    <p style="color:#B8CBE6;margin:0;font-size:0.75rem;">Next: <b>{nxt['icon']} {nxt['short_title']}</b> ({jstate['progress_pct']}%)</p>
                </div>
                """, unsafe_allow_html=True)
                if st.button(f"▶️ Continue Step {nxt['step_num']}: {nxt['short_title']}", key=f"sb_resume_{page_id}", use_container_width=True):
                    queue_sound("navigate")
                    st.switch_page(nxt["page"])
            except Exception:
                pass

        if st.button("🤖 Ask AI Assistant", key=f"sidebar_ai_btn_{page_id}", use_container_width=True):
            queue_sound("notification")
            show_ai_assistant_dialog()

        # Quick Sound Preference Sync (mirrors Floating HUD)
        sfx_default = st.session_state.get("_sm_sfx_on", True)
        sfx_vol_default = st.session_state.get("_sm_sfx_vol", 35)
        with st.expander("🔊 Sound & Effects Controls", expanded=False):
            sfx_on = st.toggle("Enable UI Sound Effects", value=sfx_default, key=f"sb_sfx_toggle_{page_id}")
            sfx_vol = st.slider("UI SFX Volume (%)", 0, 100, int(sfx_vol_default), key=f"sb_sfx_vol_{page_id}")
            st.caption("Never interrupts AI Voice Assistant playback.")
            if sfx_on != sfx_default or sfx_vol != sfx_vol_default:
                st.session_state["_sm_sfx_on"] = sfx_on
                st.session_state["_sm_sfx_vol"] = sfx_vol
                components.html(
                    f"<script>if(window.parent&&window.parent.skillmatchSound){{window.parent.skillmatchSound.setEnabled({str(sfx_on).lower()});window.parent.skillmatchSound.setVolume({sfx_vol/100.0});}}</script>",
                    height=0,
                )

    c_anchor, c_btn = st.columns([12, 1])
    with c_btn:
        if st.button("🤖 AI", key=f"floating_ai_action_{page_id}", help="Ask AI Career Assistant"):
            queue_sound("notification")
            show_ai_assistant_dialog()


def inject_premium_ui(page_id: str = "global"):
    """
    Inject futuristic 3D scene backdrop, custom neon cursor, sound engine,
    floating AI assistant & unified sidebar chrome on every SkillMatch page.
    """
    st.session_state["_page_id"] = page_id

    # CSS 3D Floating Geometry Backdrop
    st.markdown(SCENE_3D_HTML, unsafe_allow_html=True)

    # Sidebar & Floating AI trigger
    render_floating_ai_assistant()

    # Drain queued sound cues & initialize 3D Canvas + Cursor + Sound HUD cleanly in parent DOM
    pending_cues = st.session_state.pop("_sm_pending_sounds", [])
    _inject_parent_runtime(pending_cues)


# ═══════════════════════════════════════════════════════════════════════════════
# 6. REUSABLE FUTURISTIC UI & JOURNEY COMPONENTS
# ═══════════════════════════════════════════════════════════════════════════════

def premium_header(title: str, subtitle: str = "", icon: str = "🎯"):
    """Render an animated holographic aurora gradient header."""
    safe_title = _html.escape(title)
    safe_sub = _html.escape(subtitle)
    st.markdown(f"""
    <div style="text-align:center; padding:1.4rem 1.2rem 1rem 1.2rem; position:relative;">
        <div style="font-size:2.9rem; margin-bottom:0.25rem; animation:float 3s ease-in-out infinite;
                    filter:drop-shadow(0 0 18px rgba(0,212,255,0.45));">{icon}</div>
        <h1 style="
            font-family:'Orbitron','Space Grotesk','Inter',sans-serif;
            font-size:2.15rem; font-weight:800; margin:0;
            background:linear-gradient(135deg, #00D4FF 0%, #7B2FFF 40%, #FF2E93 75%, #00F5D4 100%);
            background-size:200% auto;
            -webkit-background-clip:text;
            -webkit-text-fill-color:transparent;
            background-clip:text;
            animation:gradientShift 4.5s ease infinite;
        ">{safe_title}</h1>
        <p style="color:#B8CBE6; font-size:0.96rem; margin-top:0.45rem; max-width:680px; margin-left:auto; margin-right:auto; line-height:1.45;">
            {safe_sub}
        </p>
    </div>
    """, unsafe_allow_html=True)


def glass_card(content_html: str, border_color: str = "rgba(0,212,255,0.22)", extra_style: str = ""):
    """Render a 3D glassmorphism card."""
    st.markdown(f"""
    <div class="glass-card" style="border-color:{border_color};{extra_style}">
        {content_html}
    </div>
    """, unsafe_allow_html=True)


def neon_divider():
    """Render a luminous aurora divider."""
    st.markdown("""
    <div style="height:1.5px; margin:1.15rem 0;
        background:linear-gradient(90deg, transparent, rgba(0,212,255,0.45), rgba(123,47,255,0.45), rgba(255,46,147,0.35), transparent);">
    </div>
    """, unsafe_allow_html=True)


def render_journey_bar(
    current_step: int,
    student_id=None,
    show_nav_buttons: bool = True,
    key_prefix: str = "jnav",
) -> None:
    """
    Render the 8-Step Student Journey Progress Bar showing Completed, Current, and
    Upcoming steps, overall percentage, and optional Previous / Continue navigation buttons.
    """
    from modules.student_journey import get_journey_state, get_step_neighbors

    sid = student_id if student_id is not None else st.session_state.get("student_id")
    jstate = get_journey_state(sid, current_step=current_step)
    active = jstate["active_step"]
    pct = jstate["progress_pct"]

    nodes_html = []
    for s in jstate["steps"]:
        css_cls = (
            "is-current" if s["status"] == "current"
            else "is-done" if s["status"] == "completed"
            else "is-upcoming"
        )
        badge_txt = "✓ DONE" if s["completed"] else ("● NOW" if s["status"] == "current" else f"STEP {s['step_num']}")
        num_col = "#00F5D4" if s["completed"] else ("#00D4FF" if s["status"] == "current" else "#7B8FA8")
        nodes_html.append(
            f'<div class="sm-step-node {css_cls}" title="Step {s["step_num"]}: {_html.escape(s["title"])}">'
            f'  <div class="sm-step-num" style="color:{num_col};">{s["icon"]} {badge_txt}</div>'
            f'  <div class="sm-step-lbl" style="color:#FFFFFF;">{_html.escape(s["short_title"])}</div>'
            f'</div>'
        )

    st.markdown(f"""
    <div class="sm-journey-wrap">
        <div class="sm-journey-header">
            <span style="color:#FFFFFF; font-weight:700; font-size:0.95rem;">
                🚀 Guided Career Journey &nbsp;·&nbsp;
                <span style="color:#00D4FF;">Step {active['step_num']} of 8: {_html.escape(active['title'])}</span>
            </span>
            <span style="background:rgba(0,245,212,0.14); color:#00F5D4; border:1px solid rgba(0,245,212,0.35);
                         padding:3px 11px; border-radius:999px; font-size:0.78rem; font-weight:700;">
                {jstate['completed_count']}/8 Completed ({pct}%)
            </span>
        </div>
        <div class="sm-journey-track">
            <div class="sm-journey-fill" style="width:{max(pct, 6)}%;"></div>
        </div>
        <div class="sm-journey-steps">
            {''.join(nodes_html)}
        </div>
    </div>
    """, unsafe_allow_html=True)

    if show_nav_buttons:
        render_journey_nav_buttons(current_step=current_step, student_id=sid, key_prefix=key_prefix)


def render_journey_nav_buttons(
    current_step: int,
    student_id=None,
    key_prefix: str = "jfoot",
    mark_current_on_continue: bool = True,
) -> None:
    """Render Previous Step / Step Indicator / Continue to Next Step buttons."""
    from modules.student_journey import get_step_neighbors, mark_step_complete

    sid = student_id if student_id is not None else st.session_state.get("student_id")
    prev_step, next_step = get_step_neighbors(current_step)

    c_prev, c_mid, c_next = st.columns([1.3, 1.4, 1.3])
    with c_prev:
        if prev_step:
            if st.button(
                f"⬅️ Previous: {prev_step['short_title']}",
                key=f"{key_prefix}_prev_{current_step}",
                use_container_width=True,
            ):
                queue_sound("navigate")
                st.switch_page(prev_step["page"])
    with c_mid:
        if st.button(
            "🏠 Journey Dashboard",
            key=f"{key_prefix}_dash_{current_step}",
            use_container_width=True,
        ):
            queue_sound("navigate")
            st.switch_page("pages/1_Dashboard.py")
    with c_next:
        if next_step:
            if st.button(
                f"Continue to Step {next_step['step_num']}: {next_step['short_title']} ➡️",
                type="primary",
                key=f"{key_prefix}_next_{current_step}",
                use_container_width=True,
            ):
                if sid and mark_current_on_continue:
                    mark_step_complete(sid, current_step)
                queue_sound("navigate")
                st.switch_page(next_step["page"])


def render_futuristic_footer() -> None:
    """Render a consistent glassmorphism futuristic footer at the bottom of pages."""
    st.markdown("""
    <div class="sm-footer">
        <div>
            <strong style="color:#00D4FF;">🎯 SkillMatch AI Career Intelligence</strong>
            &nbsp;·&nbsp; O*NET Occupational Engine + Scikit-learn + Gemini AI
        </div>
        <div>
            <span style="color:#00F5D4;">● 18 Interactive Modules</span>
            &nbsp;|&nbsp;
            <span style="color:#B8CBE6;">8-Step Guided Student Journey</span>
        </div>
    </div>
    """, unsafe_allow_html=True)
