import { api, auth } from "../api.js";
import * as ui from "../ui.js";

const ROLES = [
  ["viewer", "Viewer — read-only"],
  ["operator", "Operator — detection, maps and data"],
  ["admin", "Administrator — full access"],
];
const ROLE_LABELS = { admin: "Administrator", operator: "Operator", viewer: "Viewer" };
const ROLE_TONES = { admin: "purple", operator: "info", viewer: "neutral" };

function initials(name = "") {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

function roleBadge(role) {
  const tone = ROLE_TONES[role] || "neutral";
  const label = ROLE_LABELS[role] || ui.titleCase(role);
  return `<span class="badge badge-${tone}">${ui.esc(label)}</span>`;
}

function statusBadge(isActive) {
  return `<span class="badge badge-${isActive ? "low" : "neutral"}">${isActive ? "Active" : "Inactive"}</span>`;
}

export async function render(view, ctx) {
  let me = ctx.state.user || await api.me();
  let users = [];

  view.innerHTML = `
    <div class="section-head">
      <div><div class="eyebrow">System</div><h1>Profile & users</h1>      <p>Update your details and password. Administrators can add users and assign roles.</p></div>
      <div class="flex gap-6 flex-wrap"><button class="btn" id="refresh-profile">${ui.icon("refresh")} Refresh</button>${ctx.can("admin") ? `<button class="btn btn-primary" id="create-user">${ui.icon("plus")} New user</button>` : ""}</div>
    </div>
    <div class="grid grid-2">
      <div class="card"><div class="card-head"><div><h2>Your profile</h2><p>Visible to you and to administrators.</p></div>${ui.icon("user")}</div><div class="card-body" id="profile-card">${ui.loading("Loading profile…")}</div></div>
      <div class="card"><div class="card-head"><div><h2>Security</h2><p>Change your account password.</p></div>${ui.icon("shield")}</div><div class="card-body" id="security-card">
        <div class="alert alert-info">${ui.icon("info")}<div>Your password stays on this computer and is never shown. Use at least eight characters and a unique phrase.</div></div>
        <button class="btn mt-12" id="change-password">${ui.icon("key")} Change password</button>
      </div></div>
    </div>
    <div class="card mt-16"><div class="card-head"><div><h2>User accounts</h2><p>${ctx.can("admin") ? "Everyone with an account and their access level." : "Available to administrators only."}</p></div></div><div class="card-body tight" id="users-panel">${ui.loading("Loading users…")}</div></div>`;

  function applyUser(user) {
    me = user;
    ctx.state.user = user;
    auth.setSession(auth.token(), user);
    const name = user.full_name || user.username;
    const sideName = document.getElementById("side-name");
    const sideRole = document.getElementById("side-role");
    const avatar = document.getElementById("side-avatar");
    if (sideName) sideName.textContent = name;
    if (sideRole) sideRole.textContent = `${ROLE_LABELS[user.role] || "User"} account`;
    if (avatar) avatar.textContent = initials(name);
    ctx.refreshTopbar();
  }

  function renderProfile() {
    view.querySelector("#profile-card").innerHTML = `
      <div class="flex gap-12 align-center mb-16"><div class="avatar" style="width:52px;height:52px;font-size:1rem">${ui.esc(initials(me.full_name || me.username))}</div>
        <div><div style="font-size:1rem;font-weight:650">${ui.esc(me.full_name || me.username)}</div><div class="tiny muted">@${ui.esc(me.username)} · ${roleBadge(me.role)}</div></div></div>
      <div class="kv"><span>Email</span><strong>${ui.esc(me.email)}</strong></div>
      <div class="kv"><span>Account status</span><strong>${statusBadge(me.is_active)}</strong></div>
      <div class="kv"><span>Created</span><strong>${ui.fmtDate(me.created_at)}</strong></div>
      <div class="kv"><span>Last sign-in</span><strong>${ui.fmtDate(me.last_login)}</strong></div>
      <button class="btn btn-primary mt-12" id="edit-profile">${ui.icon("edit")} Edit profile</button>`;
    view.querySelector("#edit-profile").addEventListener("click", openSelfEdit);
  }

  function renderUsers() {
    const target = view.querySelector("#users-panel");
    if (!ctx.can("admin")) { target.innerHTML = ui.alertBox("User management requires administrator access.", "info"); return; }
    if (!users.length) { target.innerHTML = ui.empty("No users", "Create an account to add another operator.", "user"); return; }
    target.innerHTML = `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>User</th><th>Role</th><th>Status</th><th>Last sign-in</th><th aria-label="Actions"></th></tr></thead><tbody>
      ${users.map((user) => `<tr>
        <td><strong>${ui.esc(user.full_name || user.username)}</strong><div class="tiny muted">@${ui.esc(user.username)}</div><div class="tiny muted">${ui.esc(user.email)}</div></td>
        <td>${roleBadge(user.role)}</td>
        <td>${statusBadge(user.is_active)}</td>
        <td class="tiny">${ui.fmtDate(user.last_login)}</td>
        <td><div class="flex gap-6"><button class="btn btn-xs" data-edit-user="${user.id}" title="Edit user" aria-label="Edit user">${ui.icon("edit")}</button>${user.id !== me.id ? `<button class="btn btn-xs ${user.is_active ? "btn-danger" : ""}" data-toggle-user="${user.id}">${ui.icon(user.is_active ? "x" : "check")} ${user.is_active ? "Deactivate" : "Reactivate"}</button>` : ""}</div></td>
      </tr>`).join("")}
    </tbody></table></div>`;
    target.querySelectorAll("[data-edit-user]").forEach((button) => button.addEventListener("click", () => openUserEdit(users.find((user) => String(user.id) === button.dataset.editUser))));
    target.querySelectorAll("[data-toggle-user]").forEach((button) => button.addEventListener("click", () => toggleUser(users.find((user) => String(user.id) === button.dataset.toggleUser))));
  }

  async function load() {
    try {
      applyUser(await api.me());
      renderProfile();
    } catch (error) {
      view.querySelector("#profile-card").innerHTML = ui.alertBox(error.message, "danger");
      ui.notifyError(error);
    }
    if (ctx.can("admin")) {
      try { users = await api.get("/api/users"); renderUsers(); }
      catch (error) { view.querySelector("#users-panel").innerHTML = ui.alertBox(error.message, "danger"); }
    } else {
      users = [];
      renderUsers();
    }
  }

  function openSelfEdit() {
    ui.formModal({
      title: "Edit your profile",
      fields: [
        { name: "full_name", label: "Full name", value: me.full_name || "", required: true },
        { name: "email", label: "Email address", type: "email", value: me.email, required: true, span: 2 },
      ],
      submitLabel: "Save profile",
      async onSubmit(values, close) {
        const updated = await api.put("/api/auth/me", { full_name: values.full_name, email: values.email });
        applyUser(updated);
        close();
        ui.toast("Profile updated.", "success");
        renderProfile();
      },
    });
  }

  function openPassword() {
    ui.formModal({
      title: "Change password",
      subtitle: "Your current session remains signed in after the change.",
      wide: true,
      fields: [
        { name: "current_password", label: "Current password", type: "password", required: true },
        { name: "new_password", label: "New password", type: "password", minLength: 8, required: true },
        { name: "confirm_password", label: "Confirm new password", type: "password", minLength: 8, required: true },
      ],
      submitLabel: "Update password",
      async onSubmit(values, close) {
        if (values.new_password !== values.confirm_password) throw new Error("The new passwords do not match.");
        await api.post("/api/auth/me/password", { current_password: values.current_password, new_password: values.new_password });
        close();
        ui.toast("Password updated successfully.", "success");
      },
    });
  }

  function openUserEdit(user) {
    if (!user) return;
    const isSelf = user.id === me.id;
    ui.formModal({
      title: `Edit ${user.username}`,
      subtitle: "Leave the password field blank to keep the existing password.",
      wide: true,
      fields: [
        { name: "full_name", label: "Full name", value: user.full_name || "", required: true },
        { name: "email", label: "Email address", type: "email", value: user.email, required: true },
        { name: "role", label: "Role", type: "select", value: user.role, options: ROLES.map(([value, label]) => ({ value, label })), span: 2 },
        { name: "is_active", type: "checkbox", html: `<div class="field"><label class="check"><input type="checkbox" id="mf-is_active" name="is_active" ${user.is_active ? "checked" : ""}> Account active</label></div>` },
        { name: "password", label: "New password (optional)", type: "password", minLength: 8, value: "", span: 2 },
      ],
      submitLabel: "Save user",
      async onSubmit(values, close) {
        const payload = {
          full_name: values.full_name,
          email: values.email,
          role: values.role,
          is_active: values.is_active,
        };
        if (values.password) payload.password = values.password;
        const updated = await api.put(`/api/users/${user.id}`, payload);
        close();
        if (isSelf) { applyUser(updated); renderProfile(); }
        ui.toast("User updated.", "success");
        await load();
      },
    });
  }

  function openUserCreate() {
    ui.formModal({
      title: "Create a user account",
      subtitle: "The account is created active. Share the temporary password securely.",
      wide: true,
      fields: [
        { name: "username", label: "Username", value: "", required: true, placeholder: "3–40 characters" },
        { name: "full_name", label: "Full name", value: "", required: true },
        { name: "email", label: "Email address", type: "email", value: "", required: true, span: 2 },
        { name: "password", label: "Temporary password", type: "password", minLength: 8, value: "", required: true },
        { name: "role", label: "Role", type: "select", value: "viewer", options: ROLES.map(([value, label]) => ({ value, label })) },
      ],
      submitLabel: "Create user",
      async onSubmit(values, close) {
        await api.post("/api/users", {
          username: values.username,
          full_name: values.full_name,
          email: values.email,
          password: values.password,
          role: values.role,
        });
        close();
        ui.toast("User created.", "success");
        await load();
      },
    });
  }

  async function toggleUser(user) {
    if (!user) return;
    const action = user.is_active ? "deactivate" : "reactivate";
    if (!await ui.confirmDialog(`${ui.titleCase(action)} “${user.username}”? Their stored records are preserved.`, { danger: user.is_active, confirmLabel: ui.titleCase(action) })) return;
    try {
      if (user.is_active) await api.del(`/api/users/${user.id}`);
      else await api.put(`/api/users/${user.id}`, { is_active: true });
      ui.toast(`User ${action}d.`, "success");
      await load();
    } catch (error) { ui.notifyError(error); }
  }

  view.querySelector("#refresh-profile").addEventListener("click", load);
  view.querySelector("#change-password").addEventListener("click", openPassword);
  view.querySelector("#create-user")?.addEventListener("click", openUserCreate);

  await load();
  return null;
}
