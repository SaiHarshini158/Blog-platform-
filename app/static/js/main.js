(function () {
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

  // Theme toggle
  const themeToggle = document.getElementById("theme-toggle");
  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("inkwell-theme", next);
    });
  }

  // User dropdown
  const menuBtn = document.getElementById("user-menu-btn");
  const dropdown = document.getElementById("user-dropdown");
  if (menuBtn && dropdown) {
    menuBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const isHidden = dropdown.hasAttribute("hidden");
      if (isHidden) {
        dropdown.removeAttribute("hidden");
        menuBtn.setAttribute("aria-expanded", "true");
      } else {
        dropdown.setAttribute("hidden", "");
        menuBtn.setAttribute("aria-expanded", "false");
      }
    });

    document.addEventListener("click", (e) => {
      if (!dropdown.contains(e.target) && e.target !== menuBtn) {
        dropdown.setAttribute("hidden", "");
        menuBtn.setAttribute("aria-expanded", "false");
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        dropdown.setAttribute("hidden", "");
        menuBtn.setAttribute("aria-expanded", "false");
      }
    });
  }

  // Dismiss flash messages
  document.querySelectorAll(".flash-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      const flash = btn.closest(".flash");
      if (flash) flash.remove();
    });
  });

  // Live Markdown preview in editor
  const writeTab = document.getElementById("tab-write");
  const previewTab = document.getElementById("tab-preview");
  const contentInput = document.getElementById("content");
  const previewBox = document.getElementById("markdown-preview");

  if (writeTab && previewTab && contentInput && previewBox) {
    writeTab.addEventListener("click", () => {
      writeTab.classList.add("active");
      previewTab.classList.remove("active");
      contentInput.removeAttribute("hidden");
      previewBox.setAttribute("hidden", "");
    });

    previewTab.addEventListener("click", async () => {
      previewTab.classList.add("active");
      writeTab.classList.remove("active");
      contentInput.setAttribute("hidden", "");
      previewBox.removeAttribute("hidden");
      previewBox.innerHTML = '<p class="muted">Rendering preview...</p>';

      try {
        const res = await fetch("/api/preview", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({ content: contentInput.value }),
        });
        if (!res.ok) throw new Error("Preview request failed");
        const data = await res.json();
        previewBox.innerHTML = data.html || '<p class="muted">Nothing to preview yet.</p>';
      } catch (_err) {
        previewBox.innerHTML = '<p class="muted">Unable to load preview.</p>';
      }
    });
  }

  // AJAX Like & Bookmark toggles with graceful fallback
  const likeBtn = document.querySelector(".js-like-btn");
  if (likeBtn) {
    const form = likeBtn.closest("form");
    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const slug = likeBtn.dataset.slug;
        try {
          const res = await fetch(`/api/posts/${encodeURIComponent(slug)}/like`, {
            method: "POST",
            headers: { "X-CSRFToken": csrfToken },
          });
          if (!res.ok) throw new Error("Request failed");
          const data = await res.json();
          likeBtn.classList.toggle("active", Boolean(data.liked));
          likeBtn.setAttribute("aria-pressed", String(Boolean(data.liked)));
          const countEl = likeBtn.querySelector(".js-like-count");
          if (countEl) countEl.textContent = data.like_count;
        } catch (_err) {
          form.submit();
        }
      });
    }
  }

  const bookmarkBtn = document.querySelector(".js-bookmark-btn");
  if (bookmarkBtn) {
    const form = bookmarkBtn.closest("form");
    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const slug = bookmarkBtn.dataset.slug;
        try {
          const res = await fetch(`/api/posts/${encodeURIComponent(slug)}/bookmark`, {
            method: "POST",
            headers: { "X-CSRFToken": csrfToken },
          });
          if (!res.ok) throw new Error("Request failed");
          const data = await res.json();
          bookmarkBtn.classList.toggle("active", Boolean(data.bookmarked));
          bookmarkBtn.setAttribute("aria-pressed", String(Boolean(data.bookmarked)));
          const labelEl = bookmarkBtn.querySelector(".js-bookmark-label");
          if (labelEl) labelEl.textContent = data.bookmarked ? "Saved" : "Save";
        } catch (_err) {
          form.submit();
        }
      });
    }
  }
})();
