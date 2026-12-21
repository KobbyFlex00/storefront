(function () {
  "use strict";
  // Confirm destructive actions.
  document.querySelectorAll("form[data-confirm]").forEach((f) => {
    f.addEventListener("submit", (e) => { if (!window.confirm(f.dataset.confirm)) e.preventDefault(); });
  });
  document.querySelectorAll("[data-confirm-btn]").forEach((b) => {
    b.addEventListener("click", (e) => { if (!window.confirm(b.dataset.confirmBtn)) e.preventDefault(); });
  });
  // Keep colour pickers and hex inputs in sync.
  document.querySelectorAll("input[type=color][data-sync]").forEach((picker) => {
    const text = document.getElementById(picker.dataset.sync);
    picker.addEventListener("input", () => { text.value = picker.value; });
    text.addEventListener("input", () => { if (/^#[0-9a-fA-F]{6}$/.test(text.value)) picker.value = text.value; });
  });
  // Uploads: shrink big photos in the browser first, so a phone photo fits the host's upload limit
  // (4 MB on Vercel). The server still re-encodes and checks every image.
  const uploadLimit = Number(document.body.dataset.uploadLimit || 0);
  const MAX_SIDE = 2400;
  function toBlob(canvas, type, quality) {
    return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
  }
  async function shrink(file) {
    if (!file.type.startsWith("image/") || !window.createImageBitmap) return file;
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
    if (scale === 1 && file.size <= 1024 * 1024) return file;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
    if (bmp.close) bmp.close();
    // WebP keeps transparency (logos). Where the browser can't write WebP, JPEG photos become JPEG
    // and everything else PNG, so a transparent logo never turns black.
    let blob = await toBlob(canvas, "image/webp", 0.9);
    if (!blob || blob.type !== "image/webp") {
      blob = await toBlob(canvas, file.type === "image/jpeg" ? "image/jpeg" : "image/png", 0.9);
    }
    if (!blob || blob.size >= file.size) return file;
    const ext = blob.type.split("/")[1].replace("jpeg", "jpg");
    return new File([blob], file.name.replace(/\.[^.]*$/, "") + "." + ext, { type: blob.type });
  }
  function uploadNote(form, text) {
    let note = form.querySelector(".upload-note");
    if (!note) {
      note = document.createElement("p");
      note.className = "flash danger upload-note";
      note.setAttribute("role", "alert");
      form.prepend(note);
    }
    note.textContent = text;
    note.hidden = !text;
  }
  document.querySelectorAll("form[enctype='multipart/form-data']").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      const inputs = Array.from(form.querySelectorAll("input[type=file]")).filter((i) => i.files.length);
      if (!inputs.length || typeof DataTransfer !== "function") return;
      e.preventDefault();
      const button = form.querySelector("[type=submit]");
      const label = button ? button.textContent : "";
      if (button) { button.disabled = true; button.textContent = "Preparing photos…"; }
      uploadNote(form, "");
      for (const input of inputs) {
        const files = new DataTransfer();
        for (const file of input.files) {
          let out = file;
          try { out = await shrink(file); } catch (err) { /* unreadable here: the server will say so */ }
          files.items.add(out);
        }
        input.files = files.files;
      }
      const total = inputs.reduce((n, i) => n + Array.from(i.files).reduce((m, f) => m + f.size, 0), 0);
      if (uploadLimit && total > uploadLimit - 64 * 1024) {
        const mb = (uploadLimit / 1024 / 1024).toFixed(0);
        uploadNote(form, "These files add up to more than " + mb + " MB. Upload fewer at a time, or use a shorter video.");
        if (button) { button.disabled = false; button.textContent = label; }
        return;
      }
      if (button) button.textContent = "Uploading…";
      form.submit();
    });
  });
  // Mobile menu.
  const burger = document.getElementById("burger");
  const side = document.getElementById("side");
  if (burger && side) {
    burger.addEventListener("click", () => {
      const open = side.classList.toggle("open");
      burger.setAttribute("aria-expanded", String(open));
    });
  }
})();
