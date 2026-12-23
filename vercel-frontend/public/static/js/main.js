document.addEventListener("DOMContentLoaded", () => {
  // Initialize compatibility score rings
  document.querySelectorAll(".score-ring").forEach((ring) => {
    const raw = parseFloat(ring.dataset.score || "0");
    const clamped = Math.max(0, Math.min(100, raw));
    ring.style.setProperty("--pct", clamped);
    if (clamped >= 75) {
      ring.style.setProperty("--ring-color", "#16a34a");
    } else if (clamped >= 45) {
      ring.style.setProperty("--ring-color", "#2563eb");
    } else {
      ring.style.setProperty("--ring-color", "#d97706");
    }
  });

  // Animated AI processing indicator on resume upload forms
  document.querySelectorAll("form.resume-upload-form").forEach((form) => {
    form.addEventListener("submit", () => {
      const progressWrap = document.getElementById("ai-progress-container");
      const btn = form.querySelector('button[type="submit"]');
      if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Analyzing PDF Resume...';
      }
      if (progressWrap) {
        progressWrap.classList.remove("d-none");
        const bar = progressWrap.querySelector(".progress-bar");
        const statusText = document.getElementById("ai-progress-step");
        const steps = [
          [25, "Validating PDF & extracting text via PyMuPDF..."],
          [55, "Redacting personal identifiers locally..."],
          [85, "Extracting structured skills & generating profile..."],
          [95, "Ranking weighted job compatibility scores..."],
        ];
        let idx = 0;
        const timer = setInterval(() => {
          if (idx < steps.length) {
            if (bar) bar.style.width = steps[idx][0] + "%";
            if (statusText) statusText.textContent = steps[idx][1];
            idx++;
          } else {
            clearInterval(timer);
          }
        }, 650);
      }
    });
  });

  // Drag & drop highlighting for resume upload
  const dropzone = document.querySelector(".upload-dropzone");
  const fileInput = document.querySelector(".upload-dropzone input[type='file']");
  const fileLabel = document.getElementById("selected-file-name");
  if (dropzone && fileInput) {
    ["dragenter", "dragover"].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      });
    });
    dropzone.addEventListener("drop", (e) => {
      if (e.dataTransfer && e.dataTransfer.files.length > 0) {
        fileInput.files = e.dataTransfer.files;
        if (fileLabel) fileLabel.textContent = "Selected: " + e.dataTransfer.files[0].name;
      }
    });
    fileInput.addEventListener("change", () => {
      if (fileInput.files.length > 0 && fileLabel) {
        fileLabel.textContent = "Selected: " + fileInput.files[0].name;
      }
    });
  }
});
