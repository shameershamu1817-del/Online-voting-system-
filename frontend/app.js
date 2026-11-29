const views = {
  login: document.querySelector("#login-view"),
  register: document.querySelector("#register-view"),
  dashboard: document.querySelector("#dashboard-view"),
  admin: document.querySelector("#admin-view"),
  officer: document.querySelector("#officer-view"),
  candidate: document.querySelector("#candidate-view"),
  ballot: document.querySelector("#ballot-view"),
  receipt: document.querySelector("#receipt-view"),
};
const tokenKey = "votex_access_token";
const themeKey = "votex_theme";
let accessToken = sessionStorage.getItem(tokenKey);
let currentElection = null;
let currentUser = null;
let countdownTimer = null;

function showView(name) {
  Object.entries(views).forEach(([key, element]) => {
    element.classList.toggle("hidden", key !== name);
  });
}

function setMessage(element, message, isError = false) {
  element.textContent = message;
  element.classList.toggle("error", isError);
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && accessToken) {
    signOut();
    throw new Error("Your session expired. Please sign in again.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "The request could not be completed.");
  return data;
}

function signOut() {
  accessToken = null;
  currentUser = null;
  if (countdownTimer !== null) {
    window.clearInterval(countdownTimer);
    countdownTimer = null;
  }
  closeVoteConfirmation();
  sessionStorage.removeItem(tokenKey);
  document.querySelector("#user-name").textContent = "";
  document.querySelector("#logout-button").classList.add("hidden");
  document.querySelector("#admin-button").classList.add("hidden");
  showView("login");
}

function formatDate(value) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function setTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.dataset.theme = isDark ? "dark" : "light";
  const button = document.querySelector("#theme-toggle");
  button.textContent = isDark ? "Light mode" : "Dark mode";
  button.setAttribute("aria-label", `Switch to ${isDark ? "light" : "dark"} mode`);
  button.setAttribute("aria-pressed", String(isDark));
}

function initializeTheme() {
  const savedTheme = localStorage.getItem(themeKey);
  const prefersDark = window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  setTheme(savedTheme || (prefersDark ? "dark" : "light"));
}

function formatCountdown(milliseconds) {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000));
  const days = Math.floor(totalSeconds / 86400);
  const hours = Math.floor((totalSeconds % 86400) / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const parts = [];
  if (days) parts.push(`${days}d`);
  if (hours || days) parts.push(`${hours}h`);
  if (minutes || hours || days) parts.push(`${minutes}m`);
  parts.push(`${seconds}s`);
  return parts.join(" ");
}

function updateElectionCountdowns() {
  document.querySelectorAll(".election-countdown").forEach((element) => {
    const status = element.dataset.status;
    const startTime = Date.parse(element.dataset.startTime);
    const endTime = Date.parse(element.dataset.endTime);
    if (status === "scheduled" && Number.isFinite(startTime)) {
      const remaining = startTime - Date.now();
      element.textContent = remaining > 0
        ? `Opens in ${formatCountdown(remaining)}`
        : "Starting soon · waiting for the election office";
    } else if (status === "active" && Number.isFinite(endTime)) {
      const remaining = endTime - Date.now();
      element.textContent = remaining > 0
        ? `Voting closes in ${formatCountdown(remaining)}`
        : "Voting window ended · awaiting official closure";
    } else if (status === "closed") {
      element.textContent = "Election closed · final results below";
    } else {
      element.textContent = "Election schedule unavailable";
    }
  });
}

async function loadElections() {
  const list = document.querySelector("#election-list");
  const message = document.querySelector("#dashboard-message");
  list.replaceChildren();
  setMessage(message, "");
  try {
    const elections = await api("/api/elections");
    renderElectionSummary(elections);
    if (countdownTimer !== null) window.clearInterval(countdownTimer);
    updateElectionCountdowns();
    countdownTimer = window.setInterval(updateElectionCountdowns, 1000);
    if (!elections.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "There are no elections available for your organization yet.";
      list.append(empty);
      return;
    }
    elections.forEach((election) => {
      const card = createElectionCard(election);
      list.append(card);
      loadElectionDetails(card, election);
    });
  } catch (error) {
    setMessage(message, error.message, true);
  }
}

function renderElectionSummary(elections) {
  const summary = document.querySelector("#election-summary");
  summary.replaceChildren();
  const counts = [
    ["All elections", elections.length],
    ["Voting open", elections.filter((election) => election.status === "active").length],
    ["Upcoming", elections.filter((election) => election.status === "scheduled").length],
    ["Closed", elections.filter((election) => election.status === "closed").length],
  ];
  counts.forEach(([label, count]) => {
    const card = document.createElement("article");
    card.className = "election-summary-card";
    const strong = document.createElement("strong");
    strong.textContent = count;
    const caption = document.createElement("span");
    caption.textContent = label;
    card.append(strong, caption);
    summary.append(card);
  });
}

function createElectionCard(election) {
  const card = document.createElement("article");
  card.className = "election-card";
  const top = document.createElement("div");
  top.className = "election-card-top";
  const pill = document.createElement("span");
  pill.className = `pill${election.status === "scheduled" ? " pill-scheduled" : ""}${election.status === "closed" ? " pill-closed" : ""}`;
  pill.textContent = election.status;
  top.append(pill);

  const title = document.createElement("h2");
  title.textContent = election.title;
  const description = document.createElement("p");
  description.textContent = election.description || "No election description provided.";
  const dates = document.createElement("div");
  dates.className = "election-meta";
  dates.textContent = `Voting: ${formatDate(election.start_time)} – ${formatDate(election.end_time)}`;
  const countdown = document.createElement("p");
  countdown.className = "election-countdown";
  countdown.dataset.status = election.status;
  countdown.dataset.startTime = election.start_time;
  countdown.dataset.endTime = election.end_time;
  countdown.setAttribute("aria-live", "off");
  const button = document.createElement("button");
  button.className = "button button-primary card-action";
  button.type = "button";
  const startTime = Date.parse(election.start_time);
  const endTime = Date.parse(election.end_time);
  if (election.has_voted) {
    button.textContent = "Ballot submitted";
    button.disabled = true;
  } else if (
    election.status !== "active"
    || Date.now() < startTime
    || Date.now() > endTime
  ) {
    button.textContent = election.status === "closed"
      ? "Voting closed"
      : Date.now() > endTime
        ? "Voting window ended"
        : "Not open yet";
    button.disabled = true;
  } else {
    button.textContent = "View ballot  →";
    button.addEventListener("click", () => openBallot(election));
  }
  card.append(top, title, description, dates, countdown, button);
  const information = document.createElement("div");
  information.className = "election-information";
  information.setAttribute("aria-live", "polite");
  card.append(information);
  return card;
}

function createInformationSection(parent, title) {
  const section = document.createElement("section");
  section.className = "election-information-section";
  const heading = document.createElement("h3");
  heading.textContent = title;
  section.append(heading);
  parent.append(section);
  return section;
}

async function loadElectionDetails(card, election) {
  const information = card.querySelector(".election-information");
  const candidatesSection = createInformationSection(information, "Candidates and manifestos");
  try {
    const candidates = await api(
      `/api/elections/${encodeURIComponent(election.id)}/candidates`,
    );
    if (!candidates.length) {
      const empty = document.createElement("p");
      empty.textContent = "No approved candidates are available yet.";
      candidatesSection.append(empty);
    }
    candidates.forEach((candidate) => {
      const item = document.createElement("article");
      item.className = "candidate-summary";
      const name = document.createElement("strong");
      name.textContent = `${candidate.full_name} · ${candidate.position}`;
      const biography = document.createElement("p");
      biography.textContent = candidate.biography || "No biography provided.";
      const manifesto = document.createElement("p");
      manifesto.className = "candidate-manifesto";
      manifesto.textContent = `Manifesto: ${candidate.manifesto || "No manifesto provided."}`;
      item.append(name, biography, manifesto);
      candidatesSection.append(item);
    });
  } catch (error) {
    const message = document.createElement("p");
    message.className = "error";
    message.textContent = `Could not load candidates: ${error.message}`;
    candidatesSection.append(message);
  }

  const resultsSection = createInformationSection(
    information,
    election.status === "closed" ? "Final results" : "Results",
  );
  if (election.status !== "closed") {
    const pending = document.createElement("p");
    pending.textContent = "Final results will be available after the election closes.";
    resultsSection.append(pending);
    return;
  }

  try {
    const results = await api(
      `/api/elections/${encodeURIComponent(election.id)}/results`,
    );
    renderElectionResults(resultsSection, results);
  } catch (error) {
    const message = document.createElement("p");
    message.className = "error";
    message.textContent = `Could not load results: ${error.message}`;
    resultsSection.append(message);
  }
}

function renderElectionResults(container, results) {
  const turnout = document.createElement("p");
  turnout.className = "results-turnout";
  turnout.textContent = results.turnout_percentage === null
    ? `${results.total_ballots} ballots accepted. Turnout is unavailable because no eligible-voter list is recorded.`
    : `Turnout: ${results.total_ballots} of ${results.eligible_voters} eligible voters (${results.turnout_percentage}%).`;
  container.append(turnout);

  const positions = new Map();
  results.results.forEach((candidate) => {
    if (!positions.has(candidate.position)) positions.set(candidate.position, []);
    positions.get(candidate.position).push(candidate);
  });
  if (!positions.size) {
    const empty = document.createElement("p");
    empty.textContent = "No approved candidates were recorded for this election.";
    container.append(empty);
    return;
  }

  positions.forEach((candidates, position) => {
    const group = document.createElement("section");
    group.className = "results-position";
    const heading = document.createElement("h4");
    heading.textContent = position;
    group.append(heading);
    const highestVotes = Math.max(...candidates.map((candidate) => candidate.votes));
    const positionVotes = candidates.reduce((total, candidate) => total + candidate.votes, 0);
    const leaders = candidates.filter((candidate) => candidate.votes === highestVotes);
    candidates.forEach((candidate) => {
      const row = document.createElement("div");
      row.className = "result-candidate";
      const name = document.createElement("strong");
      name.textContent = candidate.candidate_name;
      if (results.total_ballots > 0 && candidate.votes === highestVotes) {
        const winner = document.createElement("span");
        winner.className = "winner-badge";
        winner.textContent = leaders.length > 1 ? "Tie" : "Winner";
        name.append(" ", winner);
      }
      const count = document.createElement("span");
      count.textContent = `${candidate.votes} ${candidate.votes === 1 ? "vote" : "votes"}`;
      const summary = document.createElement("div");
      summary.className = "result-candidate-summary";
      summary.append(name, count);
      const meter = document.createElement("div");
      meter.className = "vote-meter";
      meter.setAttribute("role", "progressbar");
      meter.setAttribute("aria-label", `${candidate.candidate_name} vote share`);
      meter.setAttribute("aria-valuemin", "0");
      meter.setAttribute("aria-valuemax", "100");
      const share = positionVotes ? candidate.votes / positionVotes * 100 : 0;
      meter.setAttribute("aria-valuenow", String(Math.round(share)));
      const fill = document.createElement("span");
      fill.className = "vote-meter-fill";
      fill.style.width = `${share}%`;
      meter.append(fill);
      row.append(summary, meter);
      group.append(row);
    });
    container.append(group);
  });
}

async function openBallot(election) {
  currentElection = election;
  document.querySelector("#ballot-title").textContent = election.title;
  document.querySelector("#ballot-description").textContent = election.description || "";
  const positions = document.querySelector("#position-list");
  positions.replaceChildren();
  setMessage(document.querySelector("#ballot-error"), "");
  showView("ballot");
  try {
    const candidates = await api(`/api/elections/${encodeURIComponent(election.id)}/candidates`);
    const grouped = new Map();
    candidates.forEach((candidate) => {
      if (!grouped.has(candidate.position)) grouped.set(candidate.position, []);
      grouped.get(candidate.position).push(candidate);
    });
    if (!grouped.size) {
      positions.textContent = "No approved candidates are available for this election.";
      document.querySelector("#submit-ballot").disabled = true;
      return;
    }
    document.querySelector("#submit-ballot").disabled = false;
    for (const [position, nominees] of grouped) {
      positions.append(createPositionCard(position, nominees));
    }
  } catch (error) {
    setMessage(document.querySelector("#ballot-error"), error.message, true);
  }
}

function createPositionCard(position, nominees) {
  const section = document.createElement("section");
  section.className = "position-card";
  const heading = document.createElement("h2");
  heading.className = "position-title";
  heading.textContent = position;
  section.append(heading);
  nominees.forEach((candidate) => {
    const label = document.createElement("label");
    label.className = "candidate-option";
    const input = document.createElement("input");
    input.type = "radio";
    input.name = `position-${position}`;
    input.value = candidate.id;
    input.required = true;
    input.addEventListener("change", () => {
      section.querySelectorAll(".candidate-option").forEach((option) => {
        option.classList.toggle("selected", option.contains(input) && input.checked);
      });
    });
    const avatar = document.createElement("span");
    avatar.className = "candidate-avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = candidate.full_name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part.charAt(0))
      .join("")
      .toUpperCase();
    const content = document.createElement("span");
    content.className = "candidate-copy";
    const name = document.createElement("span");
    name.className = "candidate-name";
    name.textContent = candidate.full_name;
    const details = document.createElement("span");
    details.className = "candidate-details";
    details.textContent = candidate.biography || "No biography provided.";
    const manifesto = document.createElement("span");
    manifesto.className = "candidate-details candidate-manifesto";
    manifesto.textContent = `Manifesto: ${candidate.manifesto || "No manifesto provided."}`;
    content.append(name, details, manifesto);
    label.append(input, avatar, content);
    section.append(label);
  });
  return section;
}

function collectBallotSelections() {
  const selections = {};
  document.querySelectorAll("#position-list .position-card").forEach((section) => {
    const position = section.querySelector(".position-title").textContent;
    const selected = section.querySelector("input:checked");
    if (selected) selections[position] = selected.value;
  });
  return selections;
}

function showVoteConfirmation() {
  const summary = document.querySelector("#vote-confirmation-list");
  summary.replaceChildren();
  document.querySelectorAll("#position-list .position-card").forEach((section) => {
    const selected = section.querySelector("input:checked");
    if (!selected) return;
    const item = document.createElement("li");
    const position = document.createElement("span");
    position.textContent = section.querySelector(".position-title").textContent;
    const candidate = document.createElement("strong");
    candidate.textContent = selected.closest(".candidate-option")
      .querySelector(".candidate-name").textContent;
    item.append(position, candidate);
    summary.append(item);
  });
  document.querySelector("#vote-confirmation").showModal();
}

function closeVoteConfirmation() {
  const dialog = document.querySelector("#vote-confirmation");
  if (dialog.open) dialog.close();
}

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = document.querySelector("#login-error");
  setMessage(error, "");
  const button = event.currentTarget.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    const credentials = Object.fromEntries(new FormData(event.currentTarget));
    const result = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(credentials),
    });
    accessToken = result.access_token;
    sessionStorage.setItem(tokenKey, accessToken);
    await startSession();
  } catch (requestError) {
    setMessage(error, requestError.message, true);
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#ballot-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentElection) return;
  showVoteConfirmation();
});

document.querySelector("#cancel-vote").addEventListener("click", closeVoteConfirmation);

document.querySelector("#confirm-vote").addEventListener("click", async () => {
  if (!currentElection) return;
  const error = document.querySelector("#ballot-error");
  const button = document.querySelector("#submit-ballot");
  const confirmationButton = document.querySelector("#confirm-vote");
  setMessage(error, "");
  button.disabled = true;
  confirmationButton.disabled = true;
  confirmationButton.textContent = "Submitting…";
  try {
    const receipt = await api(`/api/elections/${encodeURIComponent(currentElection.id)}/ballots`, {
      method: "POST",
      body: JSON.stringify({ selections: collectBallotSelections() }),
    });
    closeVoteConfirmation();
    document.querySelector("#receipt-reference").textContent = receipt.reference;
    showView("receipt");
  } catch (requestError) {
    closeVoteConfirmation();
    setMessage(error, requestError.message, true);
  } finally {
    button.disabled = false;
    confirmationButton.disabled = false;
    confirmationButton.textContent = "Confirm and submit";
  }
});

async function startSession() {
  currentUser = await api("/api/me");
  document.querySelector("#user-name").textContent = currentUser.full_name;
  document.querySelector("#logout-button").classList.remove("hidden");
  const adminButton = document.querySelector("#admin-button");
  if (currentUser.role === "super_admin") {
    adminButton.classList.remove("hidden");
    await loadAdministration();
  } else if (currentUser.role === "election_officer") {
    adminButton.classList.add("hidden");
    await loadOfficerDashboard();
  } else if (currentUser.role === "candidate") {
    adminButton.classList.add("hidden");
    showView("candidate");
  } else {
    adminButton.classList.add("hidden");
    showView("dashboard");
    await loadElections();
  }
}

async function loadAdministration() {
  showView("admin");
  const message = document.querySelector("#admin-message");
  setMessage(message, "");
  try {
    const [stats, organizations, users] = await Promise.all([
      api("/api/admin/stats"),
      api("/api/admin/organizations"),
      api("/api/admin/users"),
    ]);
    const statGrid = document.querySelector("#admin-stats");
    statGrid.replaceChildren();
    Object.entries(stats).forEach(([key, value]) => {
      const card = document.createElement("article");
      card.className = "admin-stat";
      const label = document.createElement("span");
      label.textContent = key.replaceAll("_", " ");
      const strong = document.createElement("strong");
      strong.textContent = value;
      card.append(label, strong);
      statGrid.append(card);
    });
    const organizationList = document.querySelector("#organization-list");
    organizationList.replaceChildren();
    organizations.forEach((organization) => {
      const row = document.createElement("div");
      row.className = "admin-row";
      row.innerHTML = `<strong>${escapeHtml(organization.name)}</strong><small>${escapeHtml(organization.slug)}</small>`;
      organizationList.append(row);
    });
    const userList = document.querySelector("#admin-user-list");
    userList.replaceChildren();
    users.slice(0, 20).forEach((item) => {
      const row = document.createElement("div");
      row.className = "admin-row";
      row.innerHTML = `<strong>${escapeHtml(item.full_name)}</strong><small>${escapeHtml(item.role)}</small>`;
      userList.append(row);
    });
  } catch (error) {
    setMessage(message, error.message, true);
  }
}

function escapeHtml(value) {
  const element = document.createElement("span");
  element.textContent = value ?? "";
  return element.innerHTML;
}

async function loadOfficerDashboard() {
  showView("officer");
  if (currentUser?.organization_id) {
    document.querySelector("#officer-org-id").value = currentUser.organization_id;
  }
  const message = document.querySelector("#officer-message");
  setMessage(message, "");
  try {
    const elections = await api("/api/elections");
    const list = document.querySelector("#officer-election-list");
    list.replaceChildren();
    if (!elections.length) {
      list.textContent = "No elections have been created.";
      return;
    }
    elections.forEach((election) => {
      const row = document.createElement("div");
      row.className = "admin-row";
      row.innerHTML = `<strong>${escapeHtml(election.title)}</strong><small>${escapeHtml(election.status)}</small>`;
      list.append(row);
    });
  } catch (error) {
    setMessage(message, error.message, true);
  }
}

document.querySelector("#show-register").addEventListener("click", () => showView("register"));
document.querySelector("#show-login").addEventListener("click", () => showView("login"));

document.querySelector("#register-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = document.querySelector("#register-error");
  setMessage(error, "");
  const button = event.currentTarget.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    const payload = Object.fromEntries(new FormData(event.currentTarget));
    await api("/api/auth/register", { method: "POST", body: JSON.stringify(payload) });
    setMessage(error, "Account created. Sign in to continue.");
    event.currentTarget.reset();
  } catch (requestError) {
    setMessage(error, requestError.message, true);
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#officer-election-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = document.querySelector("#officer-message");
  setMessage(message, "");
  const formData = Object.fromEntries(new FormData(event.currentTarget));
  try {
    formData.start_time = new Date(formData.start_time).toISOString();
    formData.end_time = new Date(formData.end_time).toISOString();
    await api("/api/elections", { method: "POST", body: JSON.stringify(formData) });
    event.currentTarget.reset();
    await loadOfficerDashboard();
  } catch (error) {
    setMessage(message, error.message, true);
  }
});

document.querySelector("#logout-button").addEventListener("click", signOut);
document.querySelector("#theme-toggle").addEventListener("click", () => {
  const nextTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem(themeKey, nextTheme);
  setTheme(nextTheme);
});
document.querySelector("#admin-button").addEventListener("click", loadAdministration);
document.querySelector("#admin-back-button").addEventListener("click", () => showView("dashboard"));
document.querySelector("#organization-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = document.querySelector("#admin-message");
  const formData = Object.fromEntries(new FormData(event.currentTarget));
  try {
    await api("/api/admin/organizations", { method: "POST", body: JSON.stringify(formData) });
    event.currentTarget.reset();
    await loadAdministration();
  } catch (error) {
    setMessage(message, error.message, true);
  }
});
document.querySelector("#back-button").addEventListener("click", () => showView("dashboard"));
document.querySelector("#receipt-done").addEventListener("click", async () => {
  showView("dashboard");
  await loadElections();
});

initializeTheme();

if (accessToken) {
  startSession().catch(() => signOut());
} else {
  showView("login");
}
