/* ==========================================================================
   Dearly — Core Animation Helpers, Floating Particles, Scroll Reveals & Audio
   ========================================================================== */
(function () {
  const ROMANTIC_CONFETTI_COLORS = [
    "#F8E9EC",
    "#E9C5CC",
    "#C58B98",
    "#FFF9F5",
    "#F1C7A3",
    "#D9A7B3",
  ];

  const prefersReducedMotion = () =>
    Boolean(
      window.matchMedia &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );

  const hasGsap = () => typeof window.gsap !== "undefined";

  const launchConfetti = (mode = "gentle") => {
    if (prefersReducedMotion() || typeof window.confetti !== "function") {
      return;
    }

    if (mode === "wish") {
      // Celebratory twin-side pastel burst for Make A Wish
      const base = {
        particleCount: 42,
        spread: 68,
        startVelocity: 34,
        scalar: 0.92,
        ticks: 210,
        colors: ROMANTIC_CONFETTI_COLORS,
        disableForReducedMotion: true,
      };
      window.confetti({ ...base, angle: 60, origin: { x: 0.12, y: 0.72 } });
      window.confetti({ ...base, angle: 120, origin: { x: 0.88, y: 0.72 } });
      window.setTimeout(() => {
        window.confetti({
          particleCount: 36,
          spread: 95,
          startVelocity: 26,
          scalar: 0.85,
          ticks: 220,
          origin: { x: 0.5, y: 0.55 },
          colors: ROMANTIC_CONFETTI_COLORS,
          disableForReducedMotion: true,
        });
      }, 260);
      return;
    }

    // Soft celebratory shower when opening the surprise
    window.confetti({
      particleCount: 48,
      spread: 80,
      startVelocity: 28,
      scalar: 0.88,
      ticks: 200,
      origin: { x: 0.5, y: 0.42 },
      colors: ROMANTIC_CONFETTI_COLORS,
      disableForReducedMotion: true,
    });
  };

  /* ---------- Background Music Controller (Strict User-Gesture + Segment Loop) ---------- */
  const createAudioController = () => {
    const audioEl = document.getElementById("bg-music");
    const toggleBtn = document.getElementById("music-toggle-btn");
    const labelEl = document.getElementById("music-toggle-label");

    const TARGET_VOLUME = 0.52;
    let fadeFrame = null;
    let userPausedManually = false;
    let isLoopTransitioning = false;

    const parseOptionalSeconds = (raw) => {
      if (raw === undefined || raw === null || String(raw).trim() === "") return null;
      const num = Number(raw);
      return Number.isFinite(num) && num >= 0 ? num : null;
    };

    const startSec = audioEl ? parseOptionalSeconds(audioEl.dataset.startSec) : null;
    const endSec = audioEl ? parseOptionalSeconds(audioEl.dataset.endSec) : null;
    const hasCustomSegment = Boolean(
      (startSec !== null && startSec > 0) || (endSec !== null && endSec > 0)
    );

    if (audioEl && hasCustomSegment) {
      // Handle looping via JS so we loop back to startSec cleanly instead of 0:00
      audioEl.loop = false;
    }

    const cancelFade = () => {
      if (fadeFrame !== null) {
        window.cancelAnimationFrame(fadeFrame);
        fadeFrame = null;
      }
    };

    const syncUI = (playing) => {
      if (!toggleBtn) return;
      toggleBtn.classList.toggle("is-playing", playing);
      toggleBtn.setAttribute("aria-pressed", playing ? "true" : "false");
      if (labelEl) {
        labelEl.textContent = playing ? "Pause Music" : "Play Music";
      }
    };

    const rampVolume = (from, to, durationMs, onDone) => {
      cancelFade();
      if (!audioEl) return;
      const startTime = performance.now();

      const step = (now) => {
        const progress = Math.min((now - startTime) / Math.max(durationMs, 1), 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        audioEl.volume = Math.max(0, Math.min(1, from + (to - from) * eased));
        if (progress < 1) {
          fadeFrame = window.requestAnimationFrame(step);
        } else {
          fadeFrame = null;
          if (typeof onDone === "function") onDone();
        }
      };

      fadeFrame = window.requestAnimationFrame(step);
    };

    const seekToSegmentStart = () => {
      if (!audioEl || startSec === null || startSec <= 0) return;
      const applySeek = () => {
        const maxDur = Number.isFinite(audioEl.duration) ? Math.max(0, audioEl.duration - 0.5) : startSec;
        const target = Math.min(startSec, maxDur);
        if (audioEl.currentTime < target || (endSec !== null && audioEl.currentTime >= endSec)) {
          try {
            audioEl.currentTime = target;
          } catch (_err) {
            // Ignore seek before metadata ready
          }
        }
      };
      if (audioEl.readyState >= 1) {
        applySeek();
      } else {
        audioEl.addEventListener("loadedmetadata", applySeek, { once: true });
      }
    };

    const loopBackToStart = () => {
      if (!audioEl || userPausedManually || isLoopTransitioning) return;
      isLoopTransitioning = true;
      const targetStart = startSec || 0;
      const currentVol = audioEl.volume;

      rampVolume(currentVol, 0.02, 420, () => {
        if (userPausedManually) {
          isLoopTransitioning = false;
          return;
        }
        try {
          audioEl.currentTime = targetStart;
        } catch (_err) {
          // Safe fallback
        }
        const p = audioEl.play();
        if (p && typeof p.catch === "function") {
          p.catch(() => {});
        }
        rampVolume(0.02, TARGET_VOLUME, 620, () => {
          isLoopTransitioning = false;
        });
      });
    };

    const startWithFadeIn = (durationMs = 1400) => {
      if (!audioEl || userPausedManually) return Promise.resolve(false);
      cancelFade();
      audioEl.volume = 0;
      seekToSegmentStart();

      try {
        const playPromise = audioEl.play();
        if (playPromise && typeof playPromise.then === "function") {
          return playPromise
            .then(() => {
              seekToSegmentStart();
              syncUI(true);
              rampVolume(0, TARGET_VOLUME, durationMs);
              return true;
            })
            .catch(() => {
              syncUI(false);
              return false;
            });
        }
        syncUI(true);
        rampVolume(0, TARGET_VOLUME, durationMs);
        return Promise.resolve(true);
      } catch (_err) {
        syncUI(false);
        return Promise.resolve(false);
      }
    };

    const pauseWithFadeOut = (durationMs = 360) => {
      if (!audioEl) return;
      isLoopTransitioning = false;
      if (audioEl.paused) {
        syncUI(false);
        return;
      }
      const startVol = audioEl.volume;
      syncUI(false);
      rampVolume(startVol, 0, durationMs, () => {
        audioEl.pause();
      });
    };

    const toggle = () => {
      if (!audioEl) return;
      if (audioEl.paused) {
        userPausedManually = false;
        startWithFadeIn(650);
      } else {
        userPausedManually = true;
        pauseWithFadeOut(320);
      }
    };

    if (toggleBtn && audioEl) {
      toggleBtn.addEventListener("click", toggle);

      if (hasCustomSegment) {
        audioEl.addEventListener("timeupdate", () => {
          if (
            endSec !== null &&
            !audioEl.paused &&
            !isLoopTransitioning &&
            audioEl.currentTime >= endSec - 0.45
          ) {
            loopBackToStart();
          }
        });
        audioEl.addEventListener("ended", () => {
          if (!userPausedManually) {
            loopBackToStart();
          } else {
            syncUI(false);
          }
        });
      } else {
        audioEl.addEventListener("ended", () => syncUI(false));
      }
    }

    return {
      hasAudio: () => Boolean(audioEl),
      isPlaying: () => Boolean(audioEl && !audioEl.paused),
      startWithFadeIn,
      pauseWithFadeOut,
      toggle,
    };
  };

  /* ---------- Subtle Floating Hero Particles ---------- */
  const initFloatingParticles = () => {
    const container = document.getElementById("hero-particles");
    if (!container || prefersReducedMotion()) return;

    const colors = [
      "rgba(233, 197, 204, 0.58)",
      "rgba(197, 139, 152, 0.34)",
      "rgba(248, 233, 236, 0.85)",
      "rgba(241, 199, 163, 0.38)",
    ];

    const count = window.innerWidth < 640 ? 10 : 16;
    const fragment = document.createDocumentFragment();

    for (let i = 0; i < count; i += 1) {
      const el = document.createElement("span");
      const isDot = i % 3 === 0;
      el.className = isDot ? "hero-particle hero-particle--dot" : "hero-particle";

      const size = isDot ? 5 + (i % 4) * 2 : 9 + (i % 4) * 3;
      el.style.width = `${size}px`;
      el.style.height = `${isDot ? size : Math.round(size * 0.72)}px`;
      el.style.left = `${(i * 100) / count + ((i * 7) % 6)}%`;
      el.style.top = `${18 + ((i * 19) % 72)}%`;
      el.style.background = colors[i % colors.length];
      el.style.setProperty("--p-duration", `${8 + (i % 5) * 2.1}s`);
      el.style.setProperty("--p-delay", `${-(i * 1.1)}s`);
      el.style.setProperty("--p-drift-x", `${i % 2 === 0 ? 22 : -22}px`);
      el.style.setProperty("--p-opacity", isDot ? "0.52" : "0.42");

      fragment.appendChild(el);
    }

    container.appendChild(fragment);
  };

  /* ---------- Gentle ScrollTrigger Reveals (Post-Opening) ---------- */
  const initScrollAnimations = () => {
    if (!hasGsap() || prefersReducedMotion()) return;
    const gsap = window.gsap;

    if (typeof window.ScrollTrigger !== "undefined") {
      gsap.registerPlugin(window.ScrollTrigger);
    } else {
      return;
    }

    const polaroids = document.querySelectorAll(".polaroid-card");
    if (polaroids.length > 0) {
      gsap.from(polaroids, {
        y: 28,
        opacity: 0,
        duration: 0.75,
        stagger: 0.12,
        ease: "power2.out",
        clearProps: "opacity,y",
        scrollTrigger: {
          trigger: "#memory-gallery",
          start: "top 78%",
          once: true,
        },
      });
    }

    const letterStage = document.querySelector(".letter-stage");
    if (letterStage) {
      gsap.from(letterStage, {
        y: 24,
        opacity: 0,
        duration: 0.8,
        ease: "power2.out",
        clearProps: "opacity,y",
        scrollTrigger: {
          trigger: "#personal-letter",
          start: "top 80%",
          once: true,
        },
      });
    }

    const wishStage = document.querySelector(".wish-stage");
    if (wishStage) {
      gsap.from(wishStage, {
        y: 24,
        opacity: 0,
        duration: 0.85,
        ease: "power2.out",
        clearProps: "opacity,y",
        scrollTrigger: {
          trigger: "#make-a-wish",
          start: "top 80%",
          once: true,
        },
      });
    }

    window.ScrollTrigger.refresh();
  };

  /* ---------- Bootstrap ---------- */
  window.Dearly = {
    prefersReducedMotion,
    hasGsap,
    launchConfetti,
    audio: null,
  };

  document.addEventListener("DOMContentLoaded", () => {
    if (!hasGsap()) {
      document.documentElement.classList.add("no-gsap");
    }

    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }

    window.Dearly.audio = createAudioController();
    initFloatingParticles();

    document.addEventListener(
      "dearly:surprise-opened",
      () => {
        window.setTimeout(initScrollAnimations, 120);
      },
      { once: true }
    );
  });
})();
