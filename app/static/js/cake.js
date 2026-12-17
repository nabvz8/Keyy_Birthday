/* ==========================================================================
   Dearly — Make A Wish Candle Extinguish, Smoke & Confetti (Phase 3)
   ========================================================================== */
document.addEventListener("DOMContentLoaded", () => {
  const cakeWrap = document.getElementById("wish-cake-wrap");
  const blowBtn = document.getElementById("blow-candle-btn");
  const relightBtn = document.getElementById("relight-candle-btn");
  const finalCard = document.getElementById("wish-final-card");

  if (!cakeWrap || !blowBtn) return;

  const flames = cakeWrap.querySelectorAll(".candle-flame");
  const glows = cakeWrap.querySelectorAll(".flame-glow");
  const smokes = cakeWrap.querySelectorAll(".candle-smoke");

  let isBlown = false;

  const showFinalMessage = () => {
    blowBtn.hidden = true;
    if (!finalCard) return;
    finalCard.hidden = false;

    if (
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion()
    ) {
      window.gsap.fromTo(
        finalCard,
        { y: 18, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.72, ease: "power3.out", clearProps: "transform" }
      );
    }
  };

  blowBtn.addEventListener("click", () => {
    if (isBlown) return;
    isBlown = true;
    blowBtn.disabled = true;
    cakeWrap.classList.add("is-blown");

    const canAnimate =
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion();

    if (!canAnimate) {
      showFinalMessage();
      if (window.Dearly) window.Dearly.launchConfetti("wish");
      return;
    }

    const gsap = window.gsap;
    const tl = gsap.timeline();

    // 1. Brief gust-of-wind sway before extinguishing
    tl.to(flames, {
      rotation: 16,
      scaleX: 0.72,
      scaleY: 1.15,
      duration: 0.16,
      stagger: 0.06,
      ease: "power1.in",
    })
      // 2. Flames shrink & go out
      .to(flames, {
        scale: 0.05,
        opacity: 0,
        duration: 0.28,
        stagger: 0.1,
        ease: "power2.in",
      })
      .to(
        glows,
        {
          scale: 0.2,
          opacity: 0,
          duration: 0.35,
          stagger: 0.08,
          ease: "power2.out",
        },
        "<"
      )
      // 3. Soft smoke curls drift upward & fade
      .fromTo(
        smokes,
        { opacity: 0, y: 4, scaleY: 0.6 },
        {
          opacity: 0.75,
          y: -14,
          scaleY: 1.15,
          duration: 0.75,
          stagger: 0.1,
          ease: "power1.out",
        },
        "-=0.14"
      )
      .to(
        smokes,
        {
          opacity: 0,
          y: -28,
          duration: 1.1,
          stagger: 0.1,
          ease: "power1.out",
        },
        "-=0.1"
      );

    // 4. Pastel confetti & final wish message
    tl.call(
      () => {
        if (window.Dearly) window.Dearly.launchConfetti("wish");
        showFinalMessage();
      },
      null,
      0.48
    );
  });

  if (relightBtn) {
    relightBtn.addEventListener("click", () => {
      isBlown = false;
      blowBtn.disabled = false;
      blowBtn.hidden = false;
      if (finalCard) finalCard.hidden = true;
      cakeWrap.classList.remove("is-blown");

      if (
        window.Dearly &&
        window.Dearly.hasGsap() &&
        !window.Dearly.prefersReducedMotion()
      ) {
        const gsap = window.gsap;
        gsap.set(smokes, { opacity: 0, y: 0, scaleY: 1 });
        gsap.fromTo(
          flames,
          { scale: 0.2, opacity: 0, rotation: 0 },
          {
            scale: 1,
            opacity: 1,
            duration: 0.45,
            stagger: 0.1,
            ease: "back.out(1.7)",
            clearProps: "transform,opacity",
          }
        );
        gsap.fromTo(
          glows,
          { scale: 0.3, opacity: 0 },
          {
            scale: 1,
            opacity: 0.8,
            duration: 0.5,
            stagger: 0.1,
            ease: "power2.out",
            clearProps: "transform,opacity",
          }
        );
      }
    });
  }
});
