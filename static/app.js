const TOKEN_KEY = "smart_campus_token";

const state = {
  user: null,
  requests: [],
  announcements: [],
  summary: { Total: 0, Pending: 0, "In Progress": 0, Resolved: 0 },
  pendingImageData: null,
};

const els = {
  authView: document.getElementById("auth-view"),
  dashboardView: document.getElementById("dashboard-view"),
  userControls: document.getElementById("user-controls"),
  userBadge: document.getElementById("user-badge"),
  userName: document.getElementById("user-name"),
  toast: document.getElementById("toast-banner"),

  tabLogin: document.getElementById("tab-login"),
  tabRegister: document.getElementById("tab-register"),
  loginForm: document.getElementById("login-form"),
  registerForm: document.getElementById("register-form"),
  loginError: document.getElementById("login-error"),
  registerError: document.getElementById("register-error"),

  studentCreateCard: document.getElementById("student-create-card"),
  adminAnnouncementCard: document.getElementById("admin-announcement-card"),
  createRequestForm: document.getElementById("create-request-form"),
  createRequestError: document.getElementById("create-request-error"),
  createAnnForm: document.getElementById("create-announcement-form"),
  createAnnError: document.getElementById("create-ann-error"),

  reqImageInput: document.getElementById("req-image"),
  imagePreviewWrap: document.getElementById("image-preview-wrap"),
  imagePreview: document.getElementById("image-preview"),
  clearImageBtn: document.getElementById("clear-image-btn"),

  statTotal: document.getElementById("stat-total"),
  statPending: document.getElementById("stat-pending"),
  statProgress: document.getElementById("stat-progress"),
  statResolved: document.getElementById("stat-resolved"),

  requestsHeading: document.getElementById("requests-heading"),
  requestsSubheading: document.getElementById("requests-subheading"),
  requestsList: document.getElementById("requests-list"),
  announcementsList: document.getElementById("announcements-list"),

  filterSearch: document.getElementById("filter-search"),
  filterStatus: document.getElementById("filter-status"),
  filterCategory: document.getElementById("filter-category"),

  imageModal: document.getElementById("image-modal"),
  modalImg: document.getElementById("modal-img"),
  closeModalBtn: document.getElementById("close-modal-btn"),
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(message, type = "success") {
  els.toast.textContent = message;
  els.toast.className = `toast ${type}`;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    els.toast.classList.add("hidden");
  }, 4000);
}

function setInlineError(el, message) {
  if (!message) {
    el.textContent = "";
    el.classList.add("hidden");
  } else {
    el.textContent = message;
    el.classList.remove("hidden");
  }
}

async function apiFetch(path, options = {}) {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, { ...options, headers });
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    let message = "Something went wrong. Please try again.";
    if (typeof data.detail === "string") {
      message = data.detail;
    } else if (Array.isArray(data.detail) && data.detail.length > 0) {
      message = data.detail.map((item) => item.msg).join(" ");
    }
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  return data;
}

function switchAuthTab(tabName) {
  const isLogin = tabName === "login";
  els.tabLogin.classList.toggle("active", isLogin);
  els.tabRegister.classList.toggle("active", !isLogin);
  els.loginForm.classList.toggle("hidden", !isLogin);
  els.registerForm.classList.toggle("hidden", isLogin);
  setInlineError(els.loginError, "");
  setInlineError(els.registerError, "");
}

function renderSummary() {
  els.statTotal.textContent = state.summary.Total ?? 0;
  els.statPending.textContent = state.summary.Pending ?? 0;
  els.statProgress.textContent = state.summary["In Progress"] ?? 0;
  els.statResolved.textContent = state.summary.Resolved ?? 0;
}

function statusClass(status) {
  if (status === "In Progress") return "in-progress";
  if (status === "Resolved") return "resolved";
  return "pending";
}

function formatTimestamp(ts) {
  if (!ts) return "";
  return ts.replace("T", " ").slice(0, 16);
}

function renderRequests() {
  if (!state.requests.length) {
    els.requestsList.innerHTML = `
      <div class="empty-state">
        No requests match your current view.
      </div>
    `;
    return;
  }

  const isAdmin = state.user?.role === "admin";
  els.requestsList.innerHTML = state.requests
    .map((req) => {
      const thumbHtml = req.image_url
        ? `<img class="request-thumb" src="${escapeHtml(req.image_url)}" alt="Attached evidence" data-preview-src="${escapeHtml(req.image_url)}" />`
        : "";

      const remarkHtml = req.admin_remark
        ? `<div class="remark-box"><strong>Admin Remark:</strong> ${escapeHtml(req.admin_remark)}</div>`
        : "";

      const adminControls = isAdmin
        ? `
          <div class="admin-actions-row" data-request-id="${req.id}">
            <select class="admin-status-select" aria-label="Status for request ${req.id}">
              <option value="Pending" ${req.status === "Pending" ? "selected" : ""}>Pending</option>
              <option value="In Progress" ${req.status === "In Progress" ? "selected" : ""}>In Progress</option>
              <option value="Resolved" ${req.status === "Resolved" ? "selected" : ""}>Resolved</option>
            </select>
            <input class="admin-remark-input" type="text" placeholder="Add resolution note or remark..." value="${escapeHtml(req.admin_remark || "")}" />
            <button class="btn btn-primary btn-sm save-status-btn" type="button">Save Update</button>
          </div>
        `
        : "";

      const withdrawBtn =
        !isAdmin && req.status === "Pending"
          ? `<button class="btn btn-danger-outline btn-xs withdraw-req-btn" type="button" data-id="${req.id}">Withdraw</button>`
          : "";

      const studentMeta = isAdmin
        ? `<span>Submitted by: <strong>${escapeHtml(req.student_name)}</strong> (${escapeHtml(req.student_department)})</span>`
        : "";

      return `
        <article class="request-item">
          <div class="request-top">
            <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
              <span class="tag-pill">${escapeHtml(req.category)}</span>
              <span class="status-badge ${statusClass(req.status)}">${escapeHtml(req.status)}</span>
            </div>
            ${withdrawBtn}
          </div>
          <h3 class="request-title">${escapeHtml(req.title)}</h3>
          <div class="request-meta">
            <span>Location: ${escapeHtml(req.location)}</span>
            <span>Updated: ${escapeHtml(formatTimestamp(req.updated_at))}</span>
            ${studentMeta}
          </div>
          <p class="request-desc">${escapeHtml(req.description)}</p>
          ${thumbHtml}
          ${remarkHtml}
          ${adminControls}
        </article>
      `;
    })
    .join("");
}

function renderAnnouncements() {
  if (!state.announcements.length) {
    els.announcementsList.innerHTML = `<div class="empty-state">No announcements published yet.</div>`;
    return;
  }

  const isAdmin = state.user?.role === "admin";
  els.announcementsList.innerHTML = state.announcements
    .map((ann) => {
      const dateStr = ann.event_date ? `<span>Date: ${escapeHtml(ann.event_date)}</span>` : "";
      const deleteBtn = isAdmin
        ? `<button class="btn btn-danger-outline btn-xs delete-ann-btn" type="button" data-id="${ann.id}">Delete</button>`
        : "";

      return `
        <article class="announcement-item">
          <div class="request-top">
            <span class="tag-pill">${escapeHtml(ann.kind)}</span>
            ${deleteBtn}
          </div>
          <h3>${escapeHtml(ann.title)}</h3>
          <div class="request-meta">
            ${dateStr}
            <span>Posted by: ${escapeHtml(ann.author_name)}</span>
          </div>
          <p>${escapeHtml(ann.content)}</p>
        </article>
      `;
    })
    .join("");
}

async function loadDashboardData() {
  const params = new URLSearchParams();
  if (els.filterStatus.value !== "All") params.set("status", els.filterStatus.value);
  if (els.filterCategory.value !== "All") params.set("category", els.filterCategory.value);
  if (els.filterSearch.value.trim()) params.set("search", els.filterSearch.value.trim());

  const queryString = params.toString() ? `?${params.toString()}` : "";

  const [reqData, annData] = await Promise.all([
    apiFetch(`/api/requests${queryString}`),
    apiFetch("/api/announcements"),
  ]);

  state.requests = reqData.requests;
  state.summary = reqData.summary;
  state.announcements = annData.announcements;

  renderSummary();
  renderRequests();
  renderAnnouncements();
}

function renderAuthState() {
  const loggedIn = Boolean(state.user);
  els.authView.classList.toggle("hidden", loggedIn);
  els.dashboardView.classList.toggle("hidden", !loggedIn);
  els.userControls.classList.toggle("hidden", !loggedIn);

  if (!loggedIn) return;

  const isAdmin = state.user.role === "admin";
  els.userName.textContent = `${state.user.name} (${state.user.department})`;
  els.userBadge.textContent = isAdmin ? "Administrator" : "Student";
  els.userBadge.className = `role-pill ${state.user.role}`;

  els.studentCreateCard.classList.toggle("hidden", isAdmin);
  els.adminAnnouncementCard.classList.toggle("hidden", !isAdmin);

  els.requestsHeading.textContent = isAdmin ? "All Campus Requests" : "My Submitted Requests";
  els.requestsSubheading.textContent = isAdmin
    ? "Review incoming complaints, update status, and add remarks"
    : "Track your submitted requests and admin updates";
}

function clearPendingImage() {
  state.pendingImageData = null;
  els.reqImageInput.value = "";
  els.imagePreview.src = "";
  els.imagePreviewWrap.classList.add("hidden");
}

function logout() {
  localStorage.removeItem(TOKEN_KEY);
  state.user = null;
  state.requests = [];
  state.announcements = [];
  clearPendingImage();
  renderAuthState();
}

async function restoreSession() {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    renderAuthState();
    return;
  }

  try {
    const data = await apiFetch("/api/auth/me");
    state.user = data.user;
    renderAuthState();
    await loadDashboardData();
  } catch {
    logout();
  }
}

// Event Listeners
els.tabLogin.addEventListener("click", () => switchAuthTab("login"));
els.tabRegister.addEventListener("click", () => switchAuthTab("register"));

document.getElementById("fill-student-btn").addEventListener("click", () => {
  switchAuthTab("login");
  document.getElementById("login-email").value = "student@campus.edu";
  document.getElementById("login-password").value = "Student@123";
});

document.getElementById("fill-admin-btn").addEventListener("click", () => {
  switchAuthTab("login");
  document.getElementById("login-email").value = "admin@campus.edu";
  document.getElementById("login-password").value = "Admin@123";
});

els.loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  setInlineError(els.loginError, "");
  const email = document.getElementById("login-email").value.trim();
  const password = document.getElementById("login-password").value;

  if (!email || !password) {
    setInlineError(els.loginError, "Email and password are required.");
    return;
  }

  try {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    localStorage.setItem(TOKEN_KEY, data.token);
    state.user = data.user;
    renderAuthState();
    await loadDashboardData();
    showToast(`Welcome back, ${data.user.name}!`);
  } catch (err) {
    setInlineError(els.loginError, err.message);
  }
});

els.registerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  setInlineError(els.registerError, "");
  const name = document.getElementById("reg-name").value.trim();
  const email = document.getElementById("reg-email").value.trim();
  const department = document.getElementById("reg-department").value.trim();
  const password = document.getElementById("reg-password").value;

  if (name.length < 2 || !email || password.length < 6) {
    setInlineError(
      els.registerError,
      "Provide a valid name, email, and password (at least 6 characters)."
    );
    return;
  }

  try {
    const data = await apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ name, email, department, password }),
    });
    localStorage.setItem(TOKEN_KEY, data.token);
    state.user = data.user;
    els.registerForm.reset();
    renderAuthState();
    await loadDashboardData();
    showToast("Student account created!");
  } catch (err) {
    setInlineError(els.registerError, err.message);
  }
});

els.reqImageInput.addEventListener("change", () => {
  const file = els.reqImageInput.files?.[0];
  if (!file) {
    clearPendingImage();
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    setInlineError(els.createRequestError, "Image must be 5 MB or smaller.");
    clearPendingImage();
    return;
  }
  setInlineError(els.createRequestError, "");
  const reader = new FileReader();
  reader.onload = () => {
    state.pendingImageData = String(reader.result);
    els.imagePreview.src = state.pendingImageData;
    els.imagePreviewWrap.classList.remove("hidden");
  };
  reader.readAsDataURL(file);
});

els.clearImageBtn.addEventListener("click", clearPendingImage);

els.createRequestForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  setInlineError(els.createRequestError, "");

  const category = document.getElementById("req-category").value;
  const title = document.getElementById("req-title").value.trim();
  const location = document.getElementById("req-location").value.trim();
  const description = document.getElementById("req-description").value.trim();

  if (title.length < 4 || location.length < 2 || description.length < 10) {
    setInlineError(
      els.createRequestError,
      "Please enter a title (4+ chars), location, and detailed description (10+ chars)."
    );
    return;
  }

  try {
    await apiFetch("/api/requests", {
      method: "POST",
      body: JSON.stringify({
        category,
        title,
        location,
        description,
        image_data: state.pendingImageData,
      }),
    });
    els.createRequestForm.reset();
    clearPendingImage();
    await loadDashboardData();
    showToast("Request submitted successfully!");
  } catch (err) {
    setInlineError(els.createRequestError, err.message);
  }
});

els.createAnnForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  setInlineError(els.createAnnError, "");

  const kind = document.getElementById("ann-kind").value;
  const title = document.getElementById("ann-title").value.trim();
  const event_date = document.getElementById("ann-date").value || null;
  const content = document.getElementById("ann-content").value.trim();

  if (title.length < 4 || content.length < 8) {
    setInlineError(
      els.createAnnError,
      "Please enter a title (4+ chars) and details (8+ chars)."
    );
    return;
  }

  try {
    await apiFetch("/api/announcements", {
      method: "POST",
      body: JSON.stringify({ kind, title, event_date, content }),
    });
    els.createAnnForm.reset();
    await loadDashboardData();
    showToast("Announcement published!");
  } catch (err) {
    setInlineError(els.createAnnError, err.message);
  }
});

els.requestsList.addEventListener("click", async (e) => {
  const previewImg = e.target.closest("[data-preview-src]");
  if (previewImg) {
    els.modalImg.src = previewImg.dataset.previewSrc;
    els.imageModal.classList.remove("hidden");
    return;
  }

  const saveBtn = e.target.closest(".save-status-btn");
  if (saveBtn) {
    const row = saveBtn.closest(".admin-actions-row");
    const requestId = row.dataset.requestId;
    const statusValue = row.querySelector(".admin-status-select").value;
    const remarkValue = row.querySelector(".admin-remark-input").value.trim();

    saveBtn.disabled = true;
    try {
      await apiFetch(`/api/requests/${requestId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: statusValue, admin_remark: remarkValue }),
      });
      await loadDashboardData();
      showToast(`Request #${requestId} updated to ${statusValue}.`);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      saveBtn.disabled = false;
    }
    return;
  }

  const withdrawBtn = e.target.closest(".withdraw-req-btn");
  if (withdrawBtn) {
    const requestId = withdrawBtn.dataset.id;
    withdrawBtn.disabled = true;
    try {
      await apiFetch(`/api/requests/${requestId}`, { method: "DELETE" });
      await loadDashboardData();
      showToast("Pending request withdrawn.");
    } catch (err) {
      showToast(err.message, "error");
      withdrawBtn.disabled = false;
    }
  }
});

els.announcementsList.addEventListener("click", async (e) => {
  const deleteBtn = e.target.closest(".delete-ann-btn");
  if (!deleteBtn) return;

  const annId = deleteBtn.dataset.id;
  deleteBtn.disabled = true;
  try {
    await apiFetch(`/api/announcements/${annId}`, { method: "DELETE" });
    await loadDashboardData();
    showToast("Announcement deleted.");
  } catch (err) {
    showToast(err.message, "error");
    deleteBtn.disabled = false;
  }
});

let searchTimer;
els.filterSearch.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    loadDashboardData().catch((err) => showToast(err.message, "error"));
  }, 200);
});

els.filterStatus.addEventListener("change", () => {
  loadDashboardData().catch((err) => showToast(err.message, "error"));
});

els.filterCategory.addEventListener("change", () => {
  loadDashboardData().catch((err) => showToast(err.message, "error"));
});

document.getElementById("refresh-btn").addEventListener("click", () => {
  loadDashboardData()
    .then(() => showToast("Data refreshed."))
    .catch((err) => showToast(err.message, "error"));
});

document.getElementById("logout-btn").addEventListener("click", () => {
  logout();
  showToast("Signed out.");
});

els.closeModalBtn.addEventListener("click", () => {
  els.imageModal.classList.add("hidden");
});
els.imageModal.querySelector(".modal-backdrop").addEventListener("click", () => {
  els.imageModal.classList.add("hidden");
});

restoreSession();
