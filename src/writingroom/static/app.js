(() => {
  let authToken = "";
  let pendingInviteToken = "";
  let activeInviteToken = "";
  let readStartedAt = 0;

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

  function fillProjectIds(projectId) {
    for (const id of ["draft-project-id", "invite-project-id", "devlog-project-id"]) {
      const el = document.getElementById(id);
      if (el) el.value = projectId;
    }
  }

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

    if (activeInviteToken && data.scenes.length > 0) {
      const elapsed = Math.max(1, Math.round((Date.now() - readStartedAt) / 1000));
      fetch(`/api/v1/reader/invite/${encodeURIComponent(activeInviteToken)}/telemetry`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          max_scene_reached: data.scenes.length,
          duration_seconds: elapsed,
        }),
      }).catch(() => {});
    }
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
    activeInviteToken = "";
    if (mode === "invite") {
      url = `/api/v1/reader/invite/${encodeURIComponent(key)}`;
      activeInviteToken = key;
      readStartedAt = Date.now();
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

  // Account Auth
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

  document.getElementById("register-btn").addEventListener("click", async () => {
    const email = document.getElementById("auth-email").value;
    const password = document.getElementById("auth-password").value;
    const display_name = document.getElementById("auth-name").value || "User";
    const handle = document.getElementById("auth-handle").value;
    const role = document.getElementById("auth-role").value;
    const statusEl = document.getElementById("auth-status");
    const resp = await fetch("/api/v1/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, display_name, handle, role }),
    });
    const data = await resp.json();
    statusEl.textContent = resp.ok
      ? `Registered ${data.handle} (${data.role}). Now click Login.`
      : data.detail || "Registration failed.";
  });

  // Projects & Drafts
  document.getElementById("project-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const statusEl = document.getElementById("studio-status");
    const resp = await fetch("/api/v1/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
      body: JSON.stringify({
        title: document.getElementById("proj-title").value,
        logline: document.getElementById("proj-logline").value,
        genre: document.getElementById("proj-genre").value,
        teaser_scene_count: 1,
      }),
    });
    const data = await resp.json();
    if (resp.ok) {
      fillProjectIds(data.id);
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

  document.getElementById("refresh-projects-btn").addEventListener("click", async () => {
    const list = document.getElementById("projects-list");
    list.innerHTML = "";
    const resp = await fetch("/api/v1/projects/mine", {
      headers: { Authorization: `Bearer ${authToken}` },
    });
    if (!resp.ok) return;
    for (const p of await resp.json()) {
      const li = document.createElement("li");
      li.textContent = `${p.title} (${p.genre}) — ${p.id}`;
      li.style.cursor = "pointer";
      li.addEventListener("click", () => fillProjectIds(p.id));
      list.appendChild(li);
    }
  });

  // Producer Invites & Telemetry
  document.getElementById("invite-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const pid = document.getElementById("invite-project-id").value.trim();
    const statusEl = document.getElementById("invite-status");
    const resp = await fetch(`/api/v1/projects/${encodeURIComponent(pid)}/invites`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
      body: JSON.stringify({
        recipient_email: document.getElementById("invite-email").value,
        recipient_name: document.getElementById("invite-name").value,
        require_nda: document.getElementById("invite-nda").checked,
      }),
    });
    const data = await resp.json();
    statusEl.textContent = resp.ok
      ? `Magic Token: ${data.token}`
      : data.detail || "Failed to create invite.";
  });

  document.getElementById("load-invites-btn").addEventListener("click", async () => {
    const pid = document.getElementById("invite-project-id").value.trim();
    const list = document.getElementById("invites-list");
    list.innerHTML = "";
    const resp = await fetch(`/api/v1/projects/${encodeURIComponent(pid)}/invites`, {
      headers: { Authorization: `Bearer ${authToken}` },
    });
    if (!resp.ok) return;
    for (const inv of await resp.json()) {
      const li = document.createElement("li");
      li.textContent = `${inv.recipient_name} (${inv.recipient_email}) — ${inv.is_revoked ? "REVOKED" : "ACTIVE"}`;
      list.appendChild(li);
    }
  });

  document.getElementById("load-telemetry-btn").addEventListener("click", async () => {
    const pid = document.getElementById("invite-project-id").value.trim();
    const list = document.getElementById("invites-list");
    list.innerHTML = "";
    const resp = await fetch(`/api/v1/projects/${encodeURIComponent(pid)}/telemetry`, {
      headers: { Authorization: `Bearer ${authToken}` },
    });
    if (!resp.ok) return;
    for (const ev of await resp.json()) {
      const li = document.createElement("li");
      li.textContent = `${ev.recipient_email || "Reader"} — Scene ${ev.max_scene_reached}, ${ev.duration_seconds}s`;
      list.appendChild(li);
    }
  });

  // Tiers & DevLogs
  document.getElementById("tier-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const limitVal = document.getElementById("tier-scene-limit").value;
    const resp = await fetch("/api/v1/subscriptions/tiers", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
      body: JSON.stringify({
        name: document.getElementById("tier-name").value,
        price_cents: Number(document.getElementById("tier-price").value),
        scene_limit: limitVal ? Number(limitVal) : null,
        description: document.getElementById("tier-desc").value || null,
      }),
    });
    const data = await resp.json();
    document.getElementById("tier-status").textContent = resp.ok
      ? `Tier created: ${data.name}`
      : data.detail || "Failed to create tier.";
  });

  document.getElementById("devlog-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const pid = document.getElementById("devlog-project-id").value.trim();
    const resp = await fetch(`/api/v1/projects/${encodeURIComponent(pid)}/devlogs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
      body: JSON.stringify({
        title: document.getElementById("devlog-title").value,
        body: document.getElementById("devlog-body").value,
      }),
    });
    const data = await resp.json();
    document.getElementById("devlog-status").textContent = resp.ok
      ? `Published: ${data.title}`
      : data.detail || "Failed to publish dev log.";
  });

  // Community & Notifications
  document.getElementById("discover-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const handle = document.getElementById("discover-handle").value.trim();
    const profileResp = await fetch(`/api/v1/writers/${encodeURIComponent(handle)}`);
    const tiersResp = await fetch(`/api/v1/writers/${encodeURIComponent(handle)}/tiers`);
    const card = document.getElementById("writer-card");
    const list = document.getElementById("tiers-list");
    const statusEl = document.getElementById("community-status");
    card.innerHTML = "";
    list.innerHTML = "";
    if (!profileResp.ok) {
      statusEl.textContent = "Writer not found.";
      return;
    }
    const profile = await profileResp.json();
    card.textContent = `${profile.display_name} (@${profile.handle}) — ${profile.bio || "Screenwriter"}`;
    if (tiersResp.ok) {
      for (const tier of await tiersResp.json()) {
        const li = document.createElement("li");
        li.textContent = `${tier.name} ($${(tier.price_cents / 100).toFixed(2)}/mo) `;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = "Subscribe";
        btn.addEventListener("click", async () => {
          const ck = await fetch("/api/v1/subscriptions/checkout", {
            method: "POST",
            headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
            body: JSON.stringify({ tier_id: tier.id }),
          });
          const ckData = await ck.json();
          statusEl.textContent = ck.ok
            ? `Checkout created (${ckData.status}): ${ckData.checkout_url}`
            : ckData.detail || "Login first to subscribe.";
        });
        li.appendChild(btn);
        list.appendChild(li);
      }
    }
  });

  document.getElementById("load-notifications-btn").addEventListener("click", async () => {
    const list = document.getElementById("notifications-list");
    list.innerHTML = "";
    const resp = await fetch("/api/v1/notifications/mine", {
      headers: { Authorization: `Bearer ${authToken}` },
    });
    if (!resp.ok) return;
    for (const n of await resp.json()) {
      const li = document.createElement("li");
      li.textContent = n.message;
      list.appendChild(li);
    }
  });
})();
