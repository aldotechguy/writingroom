(() => {
  let authToken = "";
  let pendingInviteToken = "";

  const tabs = document.querySelectorAll(".tab-btn");
  const panels = document.querySelectorAll(".tab-panel");
  tabs.forEach((btn) => {
    btn.addEventListener("click", () => {
      tabs.forEach((b) => b.classList.remove("active"));
      panels.forEach((p) => p.classList.add("hidden"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.remove("hidden");
    });
  });

  const scriptViewport = document.getElementById("script-viewport");
  // Deter casual copying/context-menu inside the protected screenplay viewport
  scriptViewport.addEventListener("contextmenu", (e) => e.preventDefault());
  scriptViewport.addEventListener("copy", (e) => e.preventDefault());
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === "p" || e.key.toLowerCase() === "s")) {
      if (!scriptViewport.classList.contains("hidden")) {
        e.preventDefault();
      }
    }
  });

  const ndaDialog = document.getElementById("nda-dialog");
  const ndaForm = document.getElementById("nda-form");
  document.getElementById("nda-cancel-btn").addEventListener("click", () => ndaDialog.close());

  function renderScript(data) {
    document.getElementById("script-title").textContent = data.project_title;
    document.getElementById("script-version").textContent =
      `${data.version_label} • ${data.scenes.length}/${data.total_scenes} scenes`;

    const wm = document.getElementById("watermark-layer");
    wm.innerHTML = "";
    for (let i = 0; i < 8; i += 1) {
      const span = document.createElement("span");
      span.textContent = `${data.watermark.watermark_text} [${data.watermark.fingerprint_id}]`;
      wm.appendChild(span);
    }

    const body = document.getElementById("script-body");
    body.innerHTML = "";
    for (const scene of data.scenes) {
      const h = document.createElement("div");
      h.className = "scene-heading";
      h.textContent = `${scene.scene_number}. ${scene.heading}`;
      body.appendChild(h);

      for (const el of scene.elements) {
        const p = document.createElement("p");
        p.className = `el-${el.type}${el.revised ? " el-revised" : ""}`;
        p.textContent = el.text;
        body.appendChild(p);
      }
    }
    scriptViewport.classList.remove("hidden");
  }

  async function openScript() {
    const mode = document.getElementById("reader-mode").value;
    const key = document.getElementById("reader-key").value.trim();
    const statusEl = document.getElementById("reader-status");
    if (!key) {
      statusEl.textContent = "Enter an invite token or project ID.";
      return;
    }

    let url = `/api/v1/reader/public/${encodeURIComponent(key)}`;
    const headers = {};
    if (mode === "invite") {
      url = `/api/v1/reader/invite/${encodeURIComponent(key)}`;
    } else if (mode === "subscribed") {
      url = `/api/v1/reader/subscribed/${encodeURIComponent(key)}`;
      if (authToken) headers.Authorization = `Bearer ${authToken}`;
    }

    const resp = await fetch(url, { headers });
    if (resp.status === 403 && mode === "invite") {
      const err = await resp.json();
      if (err.detail && err.detail.includes("NDA")) {
        pendingInviteToken = key;
        ndaDialog.showModal();
        return;
      }
    }
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      statusEl.textContent = err.detail || "Unable to open script.";
      return;
    }
    statusEl.textContent = "";
    renderScript(await resp.json());
  }

  document.getElementById("load-script-btn").addEventListener("click", openScript);

  ndaForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const signer = document.getElementById("nda-signer").value.trim();
    if (!signer || !pendingInviteToken) return;
    const resp = await fetch(
      `/api/v1/reader/invite/${encodeURIComponent(pendingInviteToken)}/accept-nda`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ accepted: true, signer_name: signer }),
      }
    );
    ndaDialog.close();
    if (resp.ok) {
      await openScript();
    } else {
      document.getElementById("reader-status").textContent = "Failed to record NDA acceptance.";
    }
  });

  // Studio: Auth & Uploads
  document.getElementById("auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = document.getElementById("auth-email").value;
    const password = document.getElementById("auth-password").value;
    const statusEl = document.getElementById("auth-status");
    const resp = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await resp.json();
    if (resp.ok) {
      authToken = data.access_token;
      statusEl.textContent = "Logged in.";
    } else {
      statusEl.textContent = data.detail || "Login failed.";
    }
  });

  document.getElementById("register-writer-btn").addEventListener("click", async () => {
    const email = document.getElementById("auth-email").value;
    const password = document.getElementById("auth-password").value;
    const display_name = document.getElementById("auth-name").value || "Writer";
    const handle = document.getElementById("auth-handle").value;
    const statusEl = document.getElementById("auth-status");
    const resp = await fetch("/api/v1/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, display_name, handle, role: "writer" }),
    });
    const data = await resp.json();
    statusEl.textContent = resp.ok ? `Registered ${data.handle}. Now click Login.` : data.detail;
  });

  document.getElementById("project-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const statusEl = document.getElementById("studio-status");
    const resp = await fetch("/api/v1/projects", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${authToken}`,
      },
      body: JSON.stringify({
        title: document.getElementById("proj-title").value,
        logline: document.getElementById("proj-logline").value,
        genre: document.getElementById("proj-genre").value,
        teaser_scene_count: 1,
      }),
    });
    const data = await resp.json();
    if (resp.ok) {
      document.getElementById("draft-project-id").value = data.id;
      statusEl.textContent = `Project created: ${data.id}`;
    } else {
      statusEl.textContent = data.detail || "Failed to create project.";
    }
  });

  document.getElementById("draft-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const statusEl = document.getElementById("studio-status");
    const projectId = document.getElementById("draft-project-id").value.trim();
    const formData = new FormData();
    formData.append("version_label", document.getElementById("draft-version").value);
    formData.append("file", document.getElementById("draft-file").files[0]);

    const resp = await fetch(`/api/v1/projects/${encodeURIComponent(projectId)}/drafts`, {
      method: "POST",
      headers: { Authorization: `Bearer ${authToken}` },
      body: formData,
    });
    const data = await resp.json();
    statusEl.textContent = resp.ok
      ? `Uploaded ${data.version_label} (${data.scene_count} scenes)`
      : data.detail || "Upload failed.";
  });
})();
