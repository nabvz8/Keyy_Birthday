/* ==========================================================================
   Dearly — Memory Gallery Polaroid Lightbox & Touch Swipe (Phase 3)
   ========================================================================== */
document.addEventListener("DOMContentLoaded", () => {
  const lightbox = document.getElementById("gallery-lightbox");
  const triggers = Array.from(document.querySelectorAll("[data-lightbox-open]"));
  if (!lightbox || triggers.length === 0) return;

  const dialog = lightbox.querySelector(".lightbox-dialog");
  const imgEl = document.getElementById("lightbox-img");
  const captionEl = document.getElementById("lightbox-caption");
  const counterEl = document.getElementById("lightbox-counter");
  const closeBtn = document.getElementById("lightbox-close");
  const prevBtn = document.getElementById("lightbox-prev");
  const nextBtn = document.getElementById("lightbox-next");

  let currentIndex = 0;
  let lastFocusedTrigger = null;
  let touchStartX = null;

  const animatePhotoSwap = () => {
    if (
      imgEl &&
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion()
    ) {
      window.gsap.fromTo(
        imgEl,
        { opacity: 0.35, scale: 0.98 },
        { opacity: 1, scale: 1, duration: 0.3, ease: "power2.out" }
      );
    }
  };

  const renderPhoto = (index, animate = false) => {
    currentIndex = (index + triggers.length) % triggers.length;
    const item = triggers[currentIndex];
    const src = item.dataset.photoSrc || "";
    const caption = item.dataset.photoCaption || "";

    if (imgEl) {
      imgEl.src = src;
      imgEl.alt = caption || `Memory ${currentIndex + 1}`;
    }
    if (captionEl) {
      captionEl.textContent = caption;
    }
    if (counterEl) {
      counterEl.textContent = `${currentIndex + 1} / ${triggers.length}`;
    }

    if (animate) {
      animatePhotoSwap();
    }
  };

  const openLightbox = (index, triggerEl) => {
    lastFocusedTrigger = triggerEl || null;
    renderPhoto(index, false);
    lightbox.classList.add("is-open");
    lightbox.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-locked");

    if (
      dialog &&
      window.Dearly &&
      window.Dearly.hasGsap() &&
      !window.Dearly.prefersReducedMotion()
    ) {
      window.gsap.fromTo(
        dialog,
        { y: 18, scale: 0.95, opacity: 0 },
        { y: 0, scale: 1, opacity: 1, duration: 0.34, ease: "power3.out" }
      );
    }

    if (closeBtn) closeBtn.focus();
  };

  const closeLightbox = () => {
    lightbox.classList.remove("is-open");
    lightbox.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-locked");
    if (lastFocusedTrigger) {
      lastFocusedTrigger.focus();
    }
  };

  triggers.forEach((trigger, idx) => {
    trigger.addEventListener("click", () => openLightbox(idx, trigger));
  });

  if (closeBtn) closeBtn.addEventListener("click", closeLightbox);
  if (prevBtn) prevBtn.addEventListener("click", () => renderPhoto(currentIndex - 1, true));
  if (nextBtn) nextBtn.addEventListener("click", () => renderPhoto(currentIndex + 1, true));

  lightbox.addEventListener("click", (event) => {
    if (event.target === lightbox) closeLightbox();
  });

  // Mobile swipe navigation inside lightbox
  lightbox.addEventListener(
    "touchstart",
    (event) => {
      if (event.touches.length === 1) {
        touchStartX = event.touches[0].clientX;
      }
    },
    { passive: true }
  );

  lightbox.addEventListener(
    "touchend",
    (event) => {
      if (touchStartX === null || event.changedTouches.length === 0) return;
      const deltaX = event.changedTouches[0].clientX - touchStartX;
      touchStartX = null;
      if (Math.abs(deltaX) > 45 && triggers.length > 1) {
        renderPhoto(deltaX > 0 ? currentIndex - 1 : currentIndex + 1, true);
      }
    },
    { passive: true }
  );

  document.addEventListener("keydown", (event) => {
    if (!lightbox.classList.contains("is-open")) return;
    if (event.key === "Escape") closeLightbox();
    if (event.key === "ArrowLeft" && triggers.length > 1) {
      renderPhoto(currentIndex - 1, true);
    }
    if (event.key === "ArrowRight" && triggers.length > 1) {
      renderPhoto(currentIndex + 1, true);
    }
  });
});
