/* ==========================================================================
   Dearly Studio — Interactive Photo Cropper (1:1 & 4:5), Audio Segment Picker,
   Multi-Photo Queue, Reordering, Previews & Clipboard
   ========================================================================== */
document.addEventListener("DOMContentLoaded", () => {
  /* ---------- Helpers ---------- */
  const formatTimeMMSS = (seconds) => {
    if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return "";
    const clamped = Math.max(0, seconds);
    const mins = Math.floor(clamped / 60);
    const secs = Math.floor(clamped % 60);
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  };

  const parseTimeInput = (raw) => {
    const text = String(raw || "").trim();
    if (!text) return null;
    if (text.includes(":")) {
      const parts = text.split(":");
      if (parts.length !== 2) return null;
      const mins = Number(parts[0]);
      const secs = Number(parts[1]);
      if (!Number.isFinite(mins) || !Number.isFinite(secs) || mins < 0 || secs < 0 || secs >= 60) {
        return null;
      }
      return Math.round((mins * 60 + secs) * 100) / 100;
    }
    const num = Number(text);
    if (!Number.isFinite(num) || num < 0) return null;
    return Math.round(num * 100) / 100;
  };

  /* ---------- Copy Unique Link Buttons ---------- */
  document.querySelectorAll("[data-copy-link]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const url = btn.getAttribute("data-copy-link") || "";
      if (!url) return;
      try {
        await navigator.clipboard.writeText(url);
      } catch (_err) {
        const temp = document.createElement("input");
        temp.value = url;
        document.body.appendChild(temp);
        temp.select();
        document.execCommand("copy");
        document.body.removeChild(temp);
      }
      const label = btn.querySelector("[data-copy-label]") || btn;
      const original = label.textContent;
      label.textContent = "Link Tersalin!";
      window.setTimeout(() => {
        label.textContent = original;
      }, 1800);
    });
  });

  /* ---------- Delete Confirmation on Gift Cards ---------- */
  document.querySelectorAll("[data-confirm-delete]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      const name = form.getAttribute("data-confirm-delete") || "halaman ini";
      if (!window.confirm(`Hapus permanen halaman ulang tahun "${name}" beserta semua fotonya?`)) {
        event.preventDefault();
      }
    });
  });

  /* ==========================================================================
     INTERACTIVE POLAROID (1:1) & COVER (4:5) CROP MODAL
     ========================================================================== */
  const cropModal = document.getElementById("studio-crop-modal");
  const cropTitle = document.getElementById("crop-modal-title");
  const cropShell = document.getElementById("crop-polaroid-shell");
  const cropViewport = document.getElementById("crop-viewport");
  const cropImg = document.getElementById("crop-image");
  const cropZoomSlider = document.getElementById("crop-zoom-slider");
  const cropZoomValue = document.getElementById("crop-zoom-value");
  const cropResetBtn = document.getElementById("crop-reset-btn");
  const cropCancelBtn = document.getElementById("crop-cancel-btn");
  const cropCloseBtn = document.getElementById("crop-close-btn");
  const cropApplyBtn = document.getElementById("crop-apply-btn");

  const cropState = {
    isOpen: false,
    mode: "polaroid", // "polaroid" (1:1) | "cover" (4:5)
    natW: 0,
    natH: 0,
    frameW: 260,
    frameH: 260,
    baseScale: 1,
    zoom: 1,
    offsetX: 0,
    offsetY: 0,
    dragging: false,
    dragStartX: 0,
    dragStartY: 0,
    startOffsetX: 0,
    startOffsetY: 0,
    onApply: null,
  };

  const clampOffsets = () => {
    const dispW = cropState.natW * cropState.baseScale * cropState.zoom;
    const dispH = cropState.natH * cropState.baseScale * cropState.zoom;
    const maxX = Math.max(0, (dispW - cropState.frameW) / 2);
    const maxY = Math.max(0, (dispH - cropState.frameH) / 2);
    cropState.offsetX = Math.max(-maxX, Math.min(maxX, cropState.offsetX));
    cropState.offsetY = Math.max(-maxY, Math.min(maxY, cropState.offsetY));
  };

  const renderCropImage = () => {
    if (!cropImg || !cropState.natW || !cropState.natH) return;
    clampOffsets();
    const dispW = cropState.natW * cropState.baseScale * cropState.zoom;
    const dispH = cropState.natH * cropState.baseScale * cropState.zoom;
    const left = (cropState.frameW - dispW) / 2 + cropState.offsetX;
    const top = (cropState.frameH - dispH) / 2 + cropState.offsetY;

    cropImg.style.width = `${dispW}px`;
    cropImg.style.height = `${dispH}px`;
    cropImg.style.transform = `translate3d(${left}px, ${top}px, 0)`;

    if (cropZoomSlider) cropZoomSlider.value = String(cropState.zoom);
    if (cropZoomValue) cropZoomValue.textContent = `${cropState.zoom.toFixed(1)}×`;
  };

  const computeNormalizedCrop = () => {
    const dispW = cropState.natW * cropState.baseScale * cropState.zoom;
    const dispH = cropState.natH * cropState.baseScale * cropState.zoom;
    const left = (cropState.frameW - dispW) / 2 + cropState.offsetX;
    const top = (cropState.frameH - dispH) / 2 + cropState.offsetY;

    const x = Math.max(0, Math.min(1, -left / dispW));
    const y = Math.max(0, Math.min(1, -top / dispH));
    const width = Math.max(0.02, Math.min(1 - x, cropState.frameW / dispW));
    const height = Math.max(0.02, Math.min(1 - y, cropState.frameH / dispH));

    return {
      x: Number(x.toFixed(5)),
      y: Number(y.toFixed(5)),
      width: Number(width.toFixed(5)),
      height: Number(height.toFixed(5)),
    };
  };

  const renderCroppedPreviewDataUrl = (cropBox) => {
    const outW = cropState.mode === "cover" ? 280 : 300;
    const outH = cropState.mode === "cover" ? 350 : 300;
    const canvas = document.createElement("canvas");
    canvas.width = outW;
    canvas.height = outH;
    const ctx = canvas.getContext("2d");
    if (!ctx || !cropImg) return null;

    const sx = cropBox.x * cropState.natW;
    const sy = cropBox.y * cropState.natH;
    const sw = cropBox.width * cropState.natW;
    const sh = cropBox.height * cropState.natH;

    try {
      ctx.drawImage(cropImg, sx, sy, sw, sh, 0, 0, outW, outH);
      return canvas.toDataURL("image/jpeg", 0.88);
    } catch (_err) {
      return null;
    }
  };

  const closeCropModal = () => {
    if (!cropModal) return;
    cropState.isOpen = false;
    cropState.dragging = false;
    cropModal.classList.remove("is-open");
    cropModal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-locked");
  };

  const openCropModal = ({ src, mode = "polaroid", initialCrop = null, onApply }) => {
    if (!cropModal || !cropViewport || !cropImg || !src) return;

    cropState.mode = mode;
    cropState.onApply = onApply;
    cropState.zoom = 1;
    cropState.offsetX = 0;
    cropState.offsetY = 0;

    if (cropShell) {
      cropShell.classList.toggle("is-cover-mode", mode === "cover");
    }
    if (cropTitle) {
      cropTitle.textContent =
        mode === "cover" ? "Atur Crop Foto Cover (4:5)" : "Atur Crop Polaroid (1:1)";
    }

    cropModal.classList.add("is-open");
    cropModal.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-locked");
    cropState.isOpen = true;

    const initLayout = () => {
      const rect = cropViewport.getBoundingClientRect();
      cropState.frameW = rect.width || (mode === "cover" ? 240 : 276);
      cropState.frameH = rect.height || (mode === "cover" ? 300 : 276);
      cropState.natW = cropImg.naturalWidth || 1;
      cropState.natH = cropImg.naturalHeight || 1;
      cropState.baseScale = Math.max(
        cropState.frameW / cropState.natW,
        cropState.frameH / cropState.natH
      );

      // Restore previous crop if provided
      if (initialCrop && initialCrop.width > 0 && initialCrop.height > 0) {
        const dispWFromCrop = cropState.frameW / initialCrop.width;
        const restoredZoom = dispWFromCrop / (cropState.natW * cropState.baseScale);
        cropState.zoom = Math.max(1, Math.min(3, restoredZoom));
        const dispW = cropState.natW * cropState.baseScale * cropState.zoom;
        const dispH = cropState.natH * cropState.baseScale * cropState.zoom;
        const left = -initialCrop.x * dispW;
        const top = -initialCrop.y * dispH;
        cropState.offsetX = left - (cropState.frameW - dispW) / 2;
        cropState.offsetY = top - (cropState.frameH - dispH) / 2;
      } else {
        cropState.zoom = 1;
        cropState.offsetX = 0;
        cropState.offsetY = 0;
      }

      renderCropImage();
    };

    cropImg.onload = initLayout;
    cropImg.src = src;
    if (cropImg.complete && cropImg.naturalWidth > 0) {
      window.requestAnimationFrame(initLayout);
    }
  };

  if (cropViewport) {
    cropViewport.addEventListener("pointerdown", (event) => {
      if (!cropState.isOpen) return;
      cropState.dragging = true;
      cropState.dragStartX = event.clientX;
      cropState.dragStartY = event.clientY;
      cropState.startOffsetX = cropState.offsetX;
      cropState.startOffsetY = cropState.offsetY;
      cropViewport.classList.add("is-dragging");
      cropViewport.setPointerCapture(event.pointerId);
    });

    cropViewport.addEventListener("pointermove", (event) => {
      if (!cropState.dragging) return;
      cropState.offsetX = cropState.startOffsetX + (event.clientX - cropState.dragStartX);
      cropState.offsetY = cropState.startOffsetY + (event.clientY - cropState.dragStartY);
      renderCropImage();
    });

    const stopDrag = (event) => {
      if (!cropState.dragging) return;
      cropState.dragging = false;
      cropViewport.classList.remove("is-dragging");
      try {
        cropViewport.releasePointerCapture(event.pointerId);
      } catch (_err) {
        // Ignore
      }
    };

    cropViewport.addEventListener("pointerup", stopDrag);
    cropViewport.addEventListener("pointercancel", stopDrag);
  }

  if (cropZoomSlider) {
    cropZoomSlider.addEventListener("input", () => {
      cropState.zoom = Number(cropZoomSlider.value) || 1;
      renderCropImage();
    });
  }

  if (cropResetBtn) {
    cropResetBtn.addEventListener("click", () => {
      cropState.zoom = 1;
      cropState.offsetX = 0;
      cropState.offsetY = 0;
      renderCropImage();
    });
  }

  if (cropCancelBtn) cropCancelBtn.addEventListener("click", closeCropModal);
  if (cropCloseBtn) cropCloseBtn.addEventListener("click", closeCropModal);
  if (cropModal) {
    cropModal.addEventListener("click", (event) => {
      if (event.target === cropModal) closeCropModal();
    });
  }

  if (cropApplyBtn) {
    cropApplyBtn.addEventListener("click", () => {
      const box = computeNormalizedCrop();
      const previewUrl = renderCroppedPreviewDataUrl(box);
      if (typeof cropState.onApply === "function") {
        cropState.onApply(box, previewUrl);
      }
      closeCropModal();
    });
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && cropState.isOpen) {
      closeCropModal();
    }
  });

  /* ---------- Cover Image Live Preview & Crop Trigger ---------- */
  const coverInput = document.getElementById("cover_image");
  const coverCropInput = document.getElementById("cover_crop");
  const coverPreview = document.getElementById("cover-preview-img");
  const coverPlaceholder = document.getElementById("cover-preview-placeholder");
  const cropCoverBtn = document.getElementById("crop-cover-btn");
  const removeCoverCheckbox = document.getElementById("remove_cover");

  if (coverInput) {
    coverInput.addEventListener("change", () => {
      const file = coverInput.files && coverInput.files[0];
      if (!file) return;
      const objectUrl = URL.createObjectURL(file);
      if (coverPreview) {
        coverPreview.src = objectUrl;
        coverPreview.dataset.originalSrc = objectUrl;
        coverPreview.hidden = false;
      }
      if (coverPlaceholder) coverPlaceholder.hidden = true;
      if (cropCoverBtn) cropCoverBtn.hidden = false;
      if (coverCropInput) coverCropInput.value = "";
      if (removeCoverCheckbox) removeCoverCheckbox.checked = false;
    });
  }

  if (cropCoverBtn && coverPreview) {
    cropCoverBtn.addEventListener("click", () => {
      const src = coverPreview.dataset.originalSrc || coverPreview.src;
      if (!src) return;
      let existingBox = null;
      if (coverCropInput && coverCropInput.value) {
        try {
          existingBox = JSON.parse(coverCropInput.value);
        } catch (_err) {
          existingBox = null;
        }
      }
      openCropModal({
        src,
        mode: "cover",
        initialCrop: existingBox,
        onApply: (box, previewDataUrl) => {
          if (coverCropInput) coverCropInput.value = JSON.stringify(box);
          if (previewDataUrl) coverPreview.src = previewDataUrl;
        },
      });
    });
  }

  /* ==========================================================================
     BACKGROUND MUSIC PREVIEW & SEGMENT PICKER
     ========================================================================== */
  const musicInput = document.getElementById("music_file");
  const musicPlayer = document.getElementById("music-preview-player");
  const musicFilename = document.getElementById("music-preview-name");
  const removeMusicCheckbox = document.getElementById("remove_music");

  const segmentBox = document.getElementById("music-segment-box");
  const durationLabel = document.getElementById("music-duration-label");
  const timelineSelection = document.getElementById("music-timeline-selection");
  const timelinePlayhead = document.getElementById("music-timeline-playhead");
  const startHidden = document.getElementById("music_start_sec");
  const endHidden = document.getElementById("music_end_sec");
  const startDisplay = document.getElementById("music-start-display");
  const endDisplay = document.getElementById("music-end-display");
  const setStartBtn = document.getElementById("music-set-start-btn");
  const setEndBtn = document.getElementById("music-set-end-btn");
  const testSegmentBtn = document.getElementById("music-test-segment-btn");
  const resetSegmentBtn = document.getElementById("music-reset-segment-btn");

  let isTestingSegment = false;

  const getStartSec = () => {
    if (!startHidden || !startHidden.value.trim()) return null;
    const n = Number(startHidden.value);
    return Number.isFinite(n) && n >= 0 ? n : null;
  };

  const getEndSec = () => {
    if (!endHidden || !endHidden.value.trim()) return null;
    const n = Number(endHidden.value);
    return Number.isFinite(n) && n > 0 ? n : null;
  };

  const updateSegmentTimeline = () => {
    const dur = musicPlayer && Number.isFinite(musicPlayer.duration) ? musicPlayer.duration : 0;
    if (durationLabel) {
      durationLabel.textContent = dur > 0 ? `Durasi: ${formatTimeMMSS(dur)}` : "Durasi: --:--";
    }
    if (!timelineSelection || dur <= 0) return;

    const s = Math.max(0, Math.min(dur, getStartSec() || 0));
    const e = Math.max(s, Math.min(dur, getEndSec() || dur));
    const leftPct = (s / dur) * 100;
    const widthPct = Math.max(1.5, ((e - s) / dur) * 100);
    timelineSelection.style.left = `${leftPct}%`;
    timelineSelection.style.width = `${widthPct}%`;
  };

  const syncDisplayFromHidden = () => {
    const s = getStartSec();
    const e = getEndSec();
    if (startDisplay) startDisplay.value = s !== null ? formatTimeMMSS(s) : "";
    if (endDisplay) endDisplay.value = e !== null ? formatTimeMMSS(e) : "";
    updateSegmentTimeline();
  };

  const setSegmentValues = (startVal, endVal) => {
    if (startHidden) startHidden.value = startVal !== null ? String(Math.round(startVal * 100) / 100) : "";
    if (endHidden) endHidden.value = endVal !== null ? String(Math.round(endVal * 100) / 100) : "";
    syncDisplayFromHidden();
  };

  if (startDisplay && endDisplay) {
    syncDisplayFromHidden();

    startDisplay.addEventListener("change", () => {
      const parsed = parseTimeInput(startDisplay.value);
      setSegmentValues(parsed, getEndSec());
    });
    endDisplay.addEventListener("change", () => {
      const parsed = parseTimeInput(endDisplay.value);
      setSegmentValues(getStartSec(), parsed);
    });
  }

  if (musicPlayer) {
    musicPlayer.addEventListener("loadedmetadata", updateSegmentTimeline);

    musicPlayer.addEventListener("timeupdate", () => {
      const dur = Number.isFinite(musicPlayer.duration) ? musicPlayer.duration : 0;
      if (timelinePlayhead && dur > 0) {
        const pct = Math.max(0, Math.min(100, (musicPlayer.currentTime / dur) * 100));
        timelinePlayhead.style.left = `${pct}%`;
      }

      if (isTestingSegment && !musicPlayer.paused) {
        const s = getStartSec() || 0;
        const e = getEndSec();
        if (e !== null && musicPlayer.currentTime >= e) {
          musicPlayer.currentTime = s;
        }
      }
    });

    musicPlayer.addEventListener("pause", () => {
      isTestingSegment = false;
    });
  }

  if (setStartBtn && musicPlayer) {
    setStartBtn.addEventListener("click", () => {
      const current = musicPlayer.currentTime || 0;
      const existingEnd = getEndSec();
      const nextEnd = existingEnd !== null && existingEnd <= current + 1 ? null : existingEnd;
      setSegmentValues(current, nextEnd);
    });
  }

  if (setEndBtn && musicPlayer) {
    setEndBtn.addEventListener("click", () => {
      const current = musicPlayer.currentTime || 0;
      const existingStart = getStartSec() || 0;
      if (current <= existingStart + 0.5) {
        window.alert("Posisi selesai harus lebih besar dari posisi mulai.");
        return;
      }
      setSegmentValues(getStartSec(), current);
    });
  }

  if (testSegmentBtn && musicPlayer) {
    testSegmentBtn.addEventListener("click", () => {
      const start = getStartSec() || 0;
      isTestingSegment = true;
      try {
        musicPlayer.currentTime = start;
      } catch (_err) {
        // Ignore if not loaded yet
      }
      musicPlayer.play().catch(() => {});
    });
  }

  if (resetSegmentBtn) {
    resetSegmentBtn.addEventListener("click", () => {
      isTestingSegment = false;
      setSegmentValues(null, null);
    });
  }

  if (musicInput) {
    musicInput.addEventListener("change", () => {
      const file = musicInput.files && musicInput.files[0];
      if (!file) return;
      const objectUrl = URL.createObjectURL(file);
      if (musicPlayer) {
        musicPlayer.src = objectUrl;
        musicPlayer.hidden = false;
        musicPlayer.load();
      }
      if (segmentBox) segmentBox.hidden = false;
      setSegmentValues(null, null);
      if (musicFilename) {
        musicFilename.textContent = `File baru dipilih: ${file.name}`;
      }
      if (removeMusicCheckbox) removeMusicCheckbox.checked = false;
    });
  }

  /* ==========================================================================
     EXISTING PHOTOS REORDER, CROP & SOFT DELETE TOGGLE
     ========================================================================== */
  const existingList = document.getElementById("existing-photo-list");

  const renumberExistingPhotos = () => {
    if (!existingList) return;
    existingList.querySelectorAll(".studio-photo-item").forEach((item, idx) => {
      const badge = item.querySelector(".studio-photo-order-badge");
      if (badge) {
        badge.textContent = `Foto #${idx + 1}`;
      }
    });
  };

  if (existingList) {
    existingList.addEventListener("click", (event) => {
      const upBtn = event.target.closest("[data-move-up]");
      const downBtn = event.target.closest("[data-move-down]");
      const delBtn = event.target.closest("[data-toggle-delete]");
      const cropBtn = event.target.closest("[data-open-crop='existing']");

      if (upBtn) {
        const card = upBtn.closest(".studio-photo-item");
        if (card && card.previousElementSibling) {
          existingList.insertBefore(card, card.previousElementSibling);
          renumberExistingPhotos();
        }
        return;
      }

      if (downBtn) {
        const card = downBtn.closest(".studio-photo-item");
        if (card && card.nextElementSibling) {
          existingList.insertBefore(card.nextElementSibling, card);
          renumberExistingPhotos();
        }
        return;
      }

      if (cropBtn) {
        const card = cropBtn.closest(".studio-photo-item");
        if (!card) return;
        const thumb = card.querySelector(".studio-photo-thumb");
        const cropInput = card.querySelector("[data-crop-input]");
        if (!thumb) return;
        const src = thumb.dataset.originalSrc || thumb.src;
        let existingBox = null;
        if (cropInput && cropInput.value) {
          try {
            existingBox = JSON.parse(cropInput.value);
          } catch (_err) {
            existingBox = null;
          }
        }
        openCropModal({
          src,
          mode: "polaroid",
          initialCrop: existingBox,
          onApply: (box, previewDataUrl) => {
            if (cropInput) cropInput.value = JSON.stringify(box);
            if (previewDataUrl) thumb.src = previewDataUrl;
            cropBtn.textContent = "Crop Siap";
          },
        });
        return;
      }

      if (delBtn) {
        const card = delBtn.closest(".studio-photo-item");
        if (!card) return;
        const hiddenInput = card.querySelector("[data-delete-input]");
        const marked = card.classList.toggle("is-marked-delete");
        if (hiddenInput) hiddenInput.value = marked ? "1" : "0";
        delBtn.textContent = marked ? "Batal" : "Hapus";
      }
    });
  }

  /* ==========================================================================
     NEW GALLERY PHOTOS DRAG & DROP QUEUE (WITH PER-PHOTO POLAROID CROP)
     ========================================================================== */
  const dropzone = document.getElementById("photo-dropzone");
  const newPhotosInput = document.getElementById("new_photos");
  const queuedList = document.getElementById("queued-photo-list");

  if (dropzone && newPhotosInput && queuedList) {
    /** @type {{ file: File, originalUrl: string, displayUrl: string, caption: string, crop: object | null }[]} */
    const queuedItems = [];

    const syncFileInput = () => {
      if (typeof DataTransfer === "undefined") return;
      const dt = new DataTransfer();
      queuedItems.forEach((item) => dt.items.add(item.file));
      newPhotosInput.files = dt.files;
    };

    const renderQueuedItems = () => {
      queuedList.innerHTML = "";
      queuedItems.forEach((item, idx) => {
        const card = document.createElement("div");
        card.className = "studio-photo-item";

        const img = document.createElement("img");
        img.className = "studio-photo-thumb";
        img.src = item.displayUrl;
        img.alt = item.file.name;

        const controls = document.createElement("div");
        controls.className = "studio-photo-controls";

        const toolbar = document.createElement("div");
        toolbar.className = "studio-photo-toolbar";

        const badge = document.createElement("span");
        badge.className = "studio-photo-order-badge";
        badge.textContent = `Foto Baru #${idx + 1}`;

        const btnGroup = document.createElement("div");
        btnGroup.className = "studio-photo-btns";

        const cropBtn = document.createElement("button");
        cropBtn.type = "button";
        cropBtn.className = "studio-btn studio-btn--soft studio-btn--xs";
        cropBtn.textContent = item.crop ? "Crop Siap" : "Atur Crop";
        cropBtn.addEventListener("click", () => {
          openCropModal({
            src: item.originalUrl,
            mode: "polaroid",
            initialCrop: item.crop,
            onApply: (box, previewDataUrl) => {
              item.crop = box;
              if (previewDataUrl) item.displayUrl = previewDataUrl;
              renderQueuedItems();
            },
          });
        });

        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className = "studio-btn studio-btn--danger studio-btn--xs";
        removeBtn.textContent = "Batal";
        removeBtn.addEventListener("click", () => {
          URL.revokeObjectURL(item.originalUrl);
          queuedItems.splice(idx, 1);
          syncFileInput();
          renderQueuedItems();
        });

        btnGroup.appendChild(cropBtn);
        btnGroup.appendChild(removeBtn);

        toolbar.appendChild(badge);
        toolbar.appendChild(btnGroup);

        const cropHidden = document.createElement("input");
        cropHidden.type = "hidden";
        cropHidden.name = "new_photo_crops";
        cropHidden.value = item.crop ? JSON.stringify(item.crop) : "";

        const captionInput = document.createElement("input");
        captionInput.type = "text";
        captionInput.name = "new_photo_captions";
        captionInput.className = "studio-input";
        captionInput.placeholder = `Caption untuk ${item.file.name} (opsional)`;
        captionInput.value = item.caption;
        captionInput.addEventListener("input", () => {
          item.caption = captionInput.value;
        });

        controls.appendChild(toolbar);
        controls.appendChild(cropHidden);
        controls.appendChild(captionInput);

        card.appendChild(img);
        card.appendChild(controls);
        queuedList.appendChild(card);
      });
    };

    const addFilesToQueue = (fileList) => {
      Array.from(fileList || []).forEach((file) => {
        if (!file.type || file.type.startsWith("image/")) {
          const url = URL.createObjectURL(file);
          queuedItems.push({
            file,
            originalUrl: url,
            displayUrl: url,
            caption: "",
            crop: null,
          });
        }
      });
      syncFileInput();
      renderQueuedItems();
    };

    newPhotosInput.addEventListener("change", () => {
      if (newPhotosInput.files && newPhotosInput.files.length > 0) {
        addFilesToQueue(newPhotosInput.files);
      }
    });

    ["dragenter", "dragover"].forEach((evt) => {
      dropzone.addEventListener(evt, (event) => {
        event.preventDefault();
        dropzone.classList.add("is-dragover");
      });
    });

    ["dragleave", "drop"].forEach((evt) => {
      dropzone.addEventListener(evt, (event) => {
        event.preventDefault();
        dropzone.classList.remove("is-dragover");
      });
    });

    dropzone.addEventListener("drop", (event) => {
      const files = event.dataTransfer && event.dataTransfer.files;
      if (files && files.length > 0) {
        addFilesToQueue(files);
      }
    });
  }

  /* ---------- Saving Feedback State ---------- */
  const studioForm = document.getElementById("studio-editor-form");
  const submitBtn = document.getElementById("studio-submit-btn");
  if (studioForm && submitBtn) {
    studioForm.addEventListener("submit", () => {
      submitBtn.disabled = true;
      submitBtn.textContent = "Menyimpan & memproses crop foto...";
    });
  }
});
