(() => {
'use strict';
/* Adapted from owner-authorized KAUSHIK at 593139c: goldenCometSimulation.ts and goldenCometAnimation.ts. */
const cometStyle = {
    core: "#D99B32",
    trail: "#E9B64E",
    head: "#FFF0CC",
    edge: "#B77919",
};
const cometLimits = { pool: 18, pixels: 2400000, dimension: 4096, dpr: 1.5, step: 0.05, edgePadding: 10 };
function cometPopulation(width, height) {
    const area = width * height;
    if (width < 600 || height < 480)
        return Math.min(7, Math.max(4, Math.round(area / 56000)));
    if (width < 1100)
        return Math.min(12, Math.max(7, Math.round(area / 86000)));
    return Math.min(cometLimits.pool, Math.max(11, Math.round(area / 92000)));
}
function cometBuffer(width, height, dpr) {
    const scale = Math.min(dpr || 1, cometLimits.dpr, cometLimits.dimension / Math.max(width, height), Math.sqrt(cometLimits.pixels / (width * height)));
    return { width: Math.max(1, Math.floor(width * scale)), height: Math.max(1, Math.floor(height * scale)) };
}
function spawn(comet, view, random, initial) {
    const angle = (25 + random() * 10) * Math.PI / 180;
    const speed = 105 + random() * 115;
    const length = 96 + random() * 86;
    const across = Math.sin(angle);
    const down = Math.cos(angle);
    comet.vx = -speed * across;
    comet.vy = speed * down;
    comet.tailX = length * across;
    comet.tailY = -length * down;
    comet.length = length;
    comet.radius = 1.9 + random() * 0.8;
    comet.width = 1.55 + random() * 0.85;
    comet.opacity = 0.64 + random() * 0.24;
    if (initial) {
        comet.x = random() * view.width;
        comet.y = random() * view.height;
        return;
    }
    const depth = 12 + random() * 75;
    if (random() * (view.width * down + view.height * across) < view.width * down) {
        comet.x = random() * view.width;
        comet.y = -depth;
    }
    else {
        comet.x = view.width + depth;
        comet.y = random() * view.height;
    }
}
function createCometSimulation(random = Math.random) {
    const view = { width: 0, height: 0 };
    const comets = Array.from({ length: cometLimits.pool }, () => ({ x: 0, y: 0, vx: 0, vy: 0, tailX: 0, tailY: 0, length: 0, radius: 0, width: 0, opacity: 0 }));
    let active = 0;
    return {
        comets,
        get active() { return active; },
        resize(width, height) {
            if (width === view.width && height === view.height)
                return;
            const next = cometPopulation(width, height);
            for (let i = 0; i < Math.min(active, next); i++) {
                comets[i].x *= width / view.width;
                comets[i].y *= height / view.height;
            }
            view.width = width;
            view.height = height;
            for (let i = active; i < next; i++)
                spawn(comets[i], view, random, true);
            active = next;
        },
        advance(seconds) {
            const delta = Math.max(0, Math.min(seconds, cometLimits.step));
            for (let i = 0; i < active; i++) {
                const comet = comets[i];
                comet.x += comet.vx * delta;
                comet.y += comet.vy * delta;
                if (comet.x + comet.tailX < -cometLimits.edgePadding || comet.y + comet.tailY > view.height + cometLimits.edgePadding) {
                    spawn(comet, view, random, false);
                }
            }
        },
    };
}
const frameInterval = 1000 / 60;
const trailPixels = 296;
const trailHeight = 14;
const headPixels = 32;
// Cache one tail and one halo/head in a detached bitmap. Draws only scale and rotate them.
function makeSprites() {
    const atlas = document.createElement("canvas");
    atlas.width = trailPixels + headPixels;
    atlas.height = headPixels;
    const context = atlas.getContext("2d");
    if (!context)
        throw new Error("Canvas 2D sprite buffer is unavailable");
    const center = trailHeight / 2;
    const trail = context.createLinearGradient(0, 0, trailPixels, 0);
    trail.addColorStop(0, cometStyle.edge);
    trail.addColorStop(0.17, cometStyle.core);
    trail.addColorStop(0.47, cometStyle.trail + "D8");
    trail.addColorStop(0.75, cometStyle.trail + "55");
    trail.addColorStop(1, cometStyle.trail + "00");
    context.fillStyle = trail;
    context.beginPath();
    context.moveTo(0, 0);
    context.quadraticCurveTo(trailPixels * .35, center * .31, trailPixels, center);
    context.quadraticCurveTo(trailPixels * .35, center * 1.69, 0, trailHeight);
    context.closePath();
    context.fill();
    const midpoint = headPixels / 2;
    const headX = trailPixels + midpoint;
    const halo = context.createRadialGradient(headX, midpoint, 2.1, headX, midpoint, midpoint);
    halo.addColorStop(0, cometStyle.trail + "72");
    halo.addColorStop(0.55, cometStyle.trail + "36");
    halo.addColorStop(1, cometStyle.trail + "00");
    context.fillStyle = halo;
    context.fillRect(trailPixels, 0, headPixels, headPixels);
    context.fillStyle = cometStyle.edge;
    context.beginPath();
    context.arc(headX, midpoint, 6.4, 0, Math.PI * 2);
    context.fill();
    context.fillStyle = cometStyle.head;
    context.beginPath();
    context.arc(headX, midpoint, 4.3, 0, Math.PI * 2);
    context.fill();
    return atlas;
}
function createCometAnimation(canvas, onUnavailable) {
    const context = canvas.getContext("2d", { alpha: true });
    if (!context)
        throw new Error("Canvas 2D is unavailable");
    const atlas = makeSprites();
    const simulation = createCometSimulation();
    let width = 0;
    let height = 0;
    let scaleX = 1;
    let scaleY = 1;
    let frame;
    let previous;
    let next = 0;
    let enabled = false;
    let pageActive = true;
    let dirty = true;
    let disposed = false;
    let resolution;
    const invalidate = () => { dirty = true; };
    const fit = () => {
        width = Math.max(1, canvas.clientWidth);
        height = Math.max(1, canvas.clientHeight);
        const buffer = cometBuffer(width, height, window.devicePixelRatio);
        if (canvas.width !== buffer.width)
            canvas.width = buffer.width;
        if (canvas.height !== buffer.height)
            canvas.height = buffer.height;
        scaleX = buffer.width / width;
        scaleY = buffer.height / height;
        context.globalCompositeOperation = "source-over";
        simulation.resize(width, height);
        dirty = false;
    };
    const clear = () => {
        context.resetTransform();
        context.clearRect(0, 0, canvas.width, canvas.height);
    };
    const draw = ({ x, y, tailX, tailY, radius, width: coreWidth, length, opacity }) => {
        const padding = cometLimits.edgePadding;
        if (x > width + padding || y < -padding || x + tailX < -padding || y + tailY > height + padding)
            return;
        const u = tailX / length;
        const v = tailY / length;
        context.setTransform(u * scaleX, v * scaleY, -v * scaleX, u * scaleY, x * scaleX, y * scaleY);
        context.globalAlpha = opacity;
        context.drawImage(atlas, 0, 0, trailPixels, trailHeight, 0, -coreWidth, length, coreWidth * 2);
        const halo = radius * 3.2;
        if (x < -halo || y > height + halo)
            return;
        context.drawImage(atlas, trailPixels, 0, headPixels, headPixels, -halo, -halo, halo * 2, halo * 2);
    };
    const watchResolution = () => {
        resolution?.removeEventListener("change", watchResolution);
        resolution = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
        resolution.addEventListener("change", watchResolution);
        invalidate();
    };
    const stop = () => {
        if (frame !== undefined)
            window.cancelAnimationFrame(frame);
        frame = previous = undefined;
        next = 0;
    };
    const canRun = () => enabled && pageActive && !disposed && !document.hidden;
    const tick = (now) => {
        frame = undefined;
        if (!canRun())
            return;
        try {
            if (now + 0.5 >= next) {
                if (dirty)
                    fit();
                simulation.advance(previous === undefined ? 0 : (now - previous) / 1000);
                previous = now;
                // Retain the draw phase on fast displays, and reset it after a missed interval.
                next = (next && now - next < frameInterval ? next : now) + frameInterval;
                clear();
                for (let i = 0; i < simulation.active; i++)
                    draw(simulation.comets[i]);
            }
            frame = window.requestAnimationFrame(tick);
        }
        catch {
            fail();
        }
    };
    const sync = () => {
        if (!canRun())
            stop();
        else if (frame === undefined)
            frame = window.requestAnimationFrame(tick);
    };
    const pageHide = () => { pageActive = false; sync(); };
    const pageShow = () => { pageActive = true; invalidate(); sync(); };
    const dispose = () => {
        disposed = true;
        stop();
        resolution?.removeEventListener("change", watchResolution);
        window.removeEventListener("resize", invalidate);
        window.removeEventListener("pagehide", pageHide);
        window.removeEventListener("pageshow", pageShow);
        document.removeEventListener("visibilitychange", sync);
        canvas.removeEventListener("contextlost", fail);
        delete canvas.dataset.running;
        canvas.width = canvas.height = 1;
        atlas.width = atlas.height = 1;
    };
    const fail = () => {
        dispose();
        onUnavailable();
    };
    try {
        watchResolution();
        window.addEventListener("resize", invalidate, { passive: true });
        window.addEventListener("pagehide", pageHide);
        window.addEventListener("pageshow", pageShow);
        document.addEventListener("visibilitychange", sync);
        canvas.addEventListener("contextlost", fail);
    }
    catch (error) {
        dispose();
        throw error;
    }
    return {
        setEnabled(value) {
            enabled = value;
            if (enabled && !disposed)
                canvas.dataset.running = "";
            else
                delete canvas.dataset.running;
            sync();
            if (!enabled && !disposed && !document.hidden && width)
                clear();
        },
        dispose,
    };
}
/* Framework-free adapter: same preference, idle boot, reduced motion and page visibility as portfolio. */
function bootComets() {
    const canvas = document.querySelector(".golden-comet-background");
    const button = document.querySelector("#comet-control");
    if (!canvas || !button)
        return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    const key = "kaushik:comet-paused:v1";
    let paused = false;
    try {
        paused = localStorage.getItem(key) === "true";
    }
    catch { /* tab-local fallback */ }
    let animation;
    let unavailable = false;
    const fail = () => { unavailable = true; button.hidden = true; };
    const sync = () => {
        button.hidden = reduced.matches || unavailable;
        if (button.hidden) {
            animation?.setEnabled(false);
            return;
        }
        button.textContent = paused ? "Play comet animation" : "Pause comet animation";
        if (paused) {
            animation?.setEnabled(false);
            return;
        }
        if (!animation) {
            try {
                animation = createCometAnimation(canvas, fail);
            }
            catch {
                fail();
                return;
            }
        }
        animation.setEnabled(true);
    };
    button.addEventListener("click", async () => {
        const toggle = () => {
            try { paused = localStorage.getItem(key) === "true"; }
            catch { /* tab-local fallback */ }
            paused = !paused;
            try { localStorage.setItem(key, String(paused)); }
            catch { /* tab-local fallback */ }
            sync();
        };
        // Use the same lock name in every tab and read the current shared value.
        try {
            if (navigator.locks) {
                await navigator.locks.request(key, toggle);
                return;
            }
        } catch { /* locking unavailable */ }
        toggle();
    });
    reduced.addEventListener("change", sync);
    window.addEventListener("storage", event => {
        if (event.key !== key && event.key !== null)
            return;
        try {
            paused = localStorage.getItem(key) === "true";
        }
        catch {
            return;
        }
        sync();
    });
    if ("requestIdleCallback" in window)
        window.requestIdleCallback(sync, { timeout: 500 });
    else
        setTimeout(sync, 0);
}
if (document.readyState === "complete")
    bootComets();
else
    window.addEventListener("load", bootComets, { once: true });

})();
