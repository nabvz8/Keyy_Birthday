/* ==========================================================================
   Dearly — Personal Letter Envelope & Staggered GSAP Reveal (Phase 3)
   ========================================================================== */
document.addEventListener("DOMContentLoaded", () => {
  const openLetterBtn = document.getElementById("open-letter-btn");
  const envelopeCard = document.getElementById("letter-envelope-card");
  const letterPaper = document.getElementById("letter-paper");

  if (!openLetterBtn || !letterPaper) return;

  const flap = document.getElementById("letter-envelope-flap");
  const seal = document.getElementById("letter-wax-seal");
  const sheet = document.getElementById("letter-envelope-card-sheet");

  let isOpened = false;

  const revealLetterPaper = () => {
    if (envelopeCard) {
      envelopeCard.hidden = true;
    }
    letterPaper.hidden = false;

    const canAnimate =
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion();

    if (!canAnimate) {
      letterPaper.scrollIntoView({ behavior: "smooth", block: "nearest" });
      return;
    }

    const gsap = window.gsap;
    const header = letterPaper.querySelector(".letter-paper-header");
    const paragraphs = letterPaper.querySelectorAll(".dearly-letter-paragraph");
    const signature = letterPaper.querySelector(".letter-signature-block");

    const revealTl = gsap.timeline();

    revealTl.fromTo(
      letterPaper,
      { y: 26, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.65, ease: "power3.out", clearProps: "transform" }
    );

    if (header) {
      revealTl.from(
        header,
        { y: 12, opacity: 0, duration: 0.5, ease: "power2.out", clearProps: "opacity,transform" },
        "-=0.25"
      );
    }

    if (paragraphs.length > 0) {
      revealTl.from(
        paragraphs,
        {
          y: 16,
          opacity: 0,
          duration: 0.72,
          stagger: 0.28,
          ease: "power2.out",
          clearProps: "opacity,transform",
        },
        "-=0.15"
      );
    }

    if (signature) {
      revealTl.from(
        signature,
        {
          y: 12,
          opacity: 0,
          duration: 0.75,
          ease: "power2.out",
          clearProps: "opacity,transform",
        },
        "-=0.1"
      );
    }

    letterPaper.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  openLetterBtn.addEventListener("click", () => {
    if (isOpened) return;
    isOpened = true;
    openLetterBtn.disabled = true;

    const canAnimate =
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion() &&
      envelopeCard &&
      flap &&
      seal &&
      sheet;

    if (!canAnimate) {
      revealLetterPaper();
      return;
    }

    const gsap = window.gsap;
    const envTl = gsap.timeline({
      onComplete: revealLetterPaper,
    });

    envTl
      .to(seal, { scale: 0.35, opacity: 0, duration: 0.24, ease: "power2.in" })
      .to(flap, { scaleY: -0.9, duration: 0.42, ease: "power2.inOut" }, "-=0.04")
      .to(sheet, { y: -38, duration: 0.42, ease: "power3.out" }, "-=0.18")
      .to(
        envelopeCard,
        { y: -14, opacity: 0, duration: 0.36, ease: "power2.in" },
        "+=0.06"
      );
  });
});
