/* ==========================================================================
   Dearly — Opening Surprise Envelope & Hero Entrance Choreography (Phase 3)
   ========================================================================== */
document.addEventListener("DOMContentLoaded", () => {
  const opening = document.getElementById("opening-surprise");
  const openBtn = document.getElementById("open-surprise-btn");
  const envelopeWrap = document.getElementById("opening-envelope-wrap");
  const mainContent = document.getElementById("birthday-main");

  if (!opening || !openBtn) return;

  const flap = document.getElementById("opening-envelope-flap");
  const seal = document.getElementById("opening-wax-seal");
  const card = document.getElementById("opening-envelope-card");
  const stage = opening.querySelector(".opening-stage");

  let isOpening = false;

  const animateHeroEntrance = () => {
    const heroTargets = document.querySelectorAll(
      "#birthday-hero .dearly-date-stamp, #birthday-hero .dearly-eyebrow, #birthday-hero .dearly-heading, #birthday-hero .dearly-lead, #birthday-hero .hero-cover-frame, #birthday-hero .hero-cake-badge, #birthday-hero .scroll-indicator"
    );
    if (
      heroTargets.length > 0 &&
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion()
    ) {
      window.gsap.from(heroTargets, {
        y: 22,
        opacity: 0,
        duration: 0.78,
        stagger: 0.09,
        ease: "power3.out",
        clearProps: "opacity,transform",
      });
    }
  };

  const finalizeReveal = () => {
    opening.classList.add("is-opened");
    opening.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-locked");
    if (mainContent) {
      mainContent.removeAttribute("aria-hidden");
    }
    animateHeroEntrance();
    if (window.Dearly) {
      window.Dearly.launchConfetti("gentle");
    }
    document.dispatchEvent(new CustomEvent("dearly:surprise-opened"));
  };

  const revealSurprise = () => {
    if (isOpening) return;
    isOpening = true;
    openBtn.disabled = true;

    // Trigger gentle audio fade-in directly inside user click gesture
    if (window.Dearly && window.Dearly.audio) {
      window.Dearly.audio.startWithFadeIn(1500);
    }

    const canAnimate =
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion() &&
      flap &&
      seal &&
      card;

    if (!canAnimate) {
      finalizeReveal();
      return;
    }

    const gsap = window.gsap;
    if (envelopeWrap) {
      envelopeWrap.classList.remove("animate-float");
    }

    const tl = gsap.timeline({
      onComplete: finalizeReveal,
    });

    // 1. Wax seal gently pops & dissolves
    tl.to(seal, {
      scale: 1.18,
      duration: 0.16,
      ease: "power2.out",
    })
      .to(seal, {
        scale: 0.4,
        opacity: 0,
        duration: 0.24,
        ease: "power2.in",
      })
      // 2. Envelope top flap opens upwards
      .to(
        flap,
        {
          scaleY: -0.92,
          duration: 0.45,
          ease: "power2.inOut",
        },
        "-=0.06"
      )
      // 3. Ivory greeting card glides gracefully out of the envelope
      .to(
        card,
        {
          y: -44,
          duration: 0.48,
          ease: "power3.out",
        },
        "-=0.18"
      )
      // 4. Opening stage lifts softly while backdrop fades away
      .to(
        stage,
        {
          y: -18,
          opacity: 0,
          duration: 0.45,
          ease: "power2.in",
        },
        "+=0.14"
      )
      .to(
        opening,
        {
          opacity: 0,
          duration: 0.45,
          ease: "power2.out",
        },
        "-=0.3"
      );
  };

  openBtn.addEventListener("click", revealSurprise);
  if (envelopeWrap) {
    envelopeWrap.addEventListener("click", revealSurprise);
    envelopeWrap.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        revealSurprise();
      }
    });
  }
});
