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
let managedElections = new Map();
const candidateImageUrls = new Set();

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
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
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
  candidateImageUrls.forEach((url) => URL.revokeObjectURL(url));
  candidateImageUrls.clear();
  sessionStorage.removeItem(tokenKey);
  document.querySelector("#user-name").textContent = "";
  document.querySelector("#logout-button").classList.add("hidden");
  document.querySelector("#admin-button").classList.add("hidden");
  showView("login");
}

async function loadCandidateImage(image, path) {
  if (!path) return;
  if (!path.startsWith("/api/")) {
    image.src = path;
    return;
  }
  try {
    const previousUrl = image.dataset.objectUrl;
    if (previousUrl) {
      URL.revokeObjectURL(previousUrl);
      candidateImageUrls.delete(previousUrl);
      delete image.dataset.objectUrl;
    }
    const response = await fetch(path, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (response.status === 401 && accessToken) {
      signOut();
      throw new Error("Your session expired while loading a candidate image.");
    }
    if (!response.ok) throw new Error("Candidate image could not be loaded.");
    const imageUrl = URL.createObjectURL(await response.blob());
    candidateImageUrls.add(imageUrl);
    image.dataset.objectUrl = imageUrl;
    image.src = imageUrl;
  } catch (error) {
    image.classList.add("image-unavailable");
    image.alt = `${image.alt} (unavailable)`;
    image.title = error.message;
  }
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
    [
      "Closed",
      elections.filter((election) => ["closed", "published", "archived"].includes(election.status)).length,
    ],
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
  pill.className = `pill${election.status === "scheduled" ? " pill-scheduled" : ""}${["closed", "published", "archived"].includes(election.status) ? " pill-closed" : ""}`;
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
    button.textContent = ["closed", "published", "archived"].includes(election.status)
      ? "Election closed"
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

function candidateInitials(name) {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0))
    .join("")
    .toUpperCase();
}

function createCandidatePhoto(candidate, className) {
  if (candidate.profile_image) {
    const image = document.createElement("img");
    image.className = className;
    image.alt = `${candidate.full_name} photo`;
    loadCandidateImage(image, candidate.profile_image);
    return image;
  }
  const initials = document.createElement("span");
  initials.className = `${className} candidate-photo-fallback`;
  initials.setAttribute("aria-hidden", "true");
  initials.textContent = candidateInitials(candidate.full_name);
  return initials;
}

function createCandidateSymbol(candidate) {
  const symbol = document.createElement("span");
  symbol.className = "candidate-symbol";
  if (candidate.symbol_image) {
    const image = document.createElement("img");
    image.alt = candidate.symbol || "Candidate symbol";
    image.className = "candidate-symbol-image";
    loadCandidateImage(image, candidate.symbol_image);
    symbol.append(image);
  } else {
    symbol.textContent = candidate.symbol || "Symbol not assigned";
  }
  return symbol;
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
      const details = document.createElement("div");
      details.className = "candidate-summary-content";
      const name = document.createElement("strong");
      name.textContent = candidate.full_name;
      const position = document.createElement("span");
      position.className = "candidate-position";
      position.textContent = candidate.position;
      const candidateSymbol = createCandidateSymbol(candidate);
      const department = document.createElement("p");
      department.className = "candidate-academic-details";
      department.textContent = [candidate.department, candidate.class_name]
        .filter(Boolean)
        .join(" · ");
      const biography = document.createElement("p");
      biography.textContent = candidate.biography || "No biography provided.";
      const manifesto = document.createElement("p");
      manifesto.className = "candidate-manifesto";
      manifesto.textContent = `Manifesto: ${candidate.manifesto || "No manifesto provided."}`;
      details.append(name, position, department, biography, manifesto);
      item.append(
        createCandidatePhoto(candidate, "candidate-photo"),
        details,
        candidateSymbol,
      );
      candidatesSection.append(item);
    });
  } catch (error) {
    const message = document.createElement("p");
    message.className = "error";
    message.textContent = `Could not load candidates: ${error.message}`;
    candidatesSection.append(message);
  }

  const resultsPublished = ["published", "archived"].includes(election.status);
  const resultsSection = createInformationSection(
    information,
    resultsPublished ? "Published final results" : "Election results",
  );
  if (!resultsPublished) {
    const pending = document.createElement("p");
    pending.textContent = election.status === "closed"
      ? "The election is closed. Results will be shown after the election office publishes them."
      : "Results will be shown after the election closes and the election office publishes them.";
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
    const positionVotes = candidates.reduce((total, candidate) => total + candidate.votes, 0);
    const highestVotes = Math.max(...candidates.map((candidate) => candidate.votes));
    const leaders = candidates.filter((candidate) => candidate.votes === highestVotes);
    const layout = document.createElement("div");
    layout.className = "results-chart-layout";
    const rows = document.createElement("div");
    rows.className = "results-candidate-rows";
    const colors = ["#2864dc", "#e07838", "#26a37c", "#9d5bd2", "#d74c77", "#168ba5"];
    const pie = document.createElement("div");
    pie.className = "results-pie-chart";
    pie.setAttribute("role", "img");
    pie.setAttribute("aria-label", `${position} votes by candidate`);
    let percentageOffset = 0;
    const pieSegments = candidates.map((candidate, index) => {
      const percentage = positionVotes ? candidate.votes / positionVotes * 100 : 0;
      const start = percentageOffset;
      percentageOffset += percentage;
      return `${colors[index % colors.length]} ${start}% ${percentageOffset}%`;
    });
    pie.style.background = positionVotes
      ? `conic-gradient(${pieSegments.join(", ")})`
      : "conic-gradient(var(--line) 0% 100%)";
    const legend = document.createElement("div");
    legend.className = "results-legend";
    candidates.forEach((candidate) => {
      const row = document.createElement("div");
      row.className = "result-candidate";
      const candidateInfo = document.createElement("div");
      candidateInfo.className = "result-candidate-info";
      const avatar = candidate.profile_image
        ? (() => {
            const image = document.createElement("img");
            image.className = "result-candidate-photo";
            image.alt = `${candidate.candidate_name} photo`;
            loadCandidateImage(image, candidate.profile_image);
            return image;
          })()
        : (() => {
            const fallback = document.createElement("span");
            fallback.className = "result-candidate-photo candidate-photo-fallback";
            fallback.setAttribute("aria-hidden", "true");
            fallback.textContent = candidateInitials(candidate.candidate_name);
            return fallback;
          })();
      const name = document.createElement("strong");
      name.textContent = candidate.candidate_name;
      if (positionVotes > 0 && candidate.votes === highestVotes) {
        const winner = document.createElement("span");
        winner.className = "winner-badge";
        winner.textContent = leaders.length > 1 ? "Tie" : "Winner";
        name.append(" ", winner);
      }
      const symbol = document.createElement("span");
      symbol.className = "result-candidate-symbol";
      if (candidate.symbol_image) {
        const symbolImage = document.createElement("img");
        symbolImage.className = "candidate-symbol-image";
        symbolImage.alt = candidate.symbol || "Candidate symbol";
        loadCandidateImage(symbolImage, candidate.symbol_image);
        symbol.append(symbolImage);
      } else {
        symbol.textContent = candidate.symbol || "No symbol";
      }
      const count = document.createElement("span");
      const share = positionVotes ? candidate.votes / positionVotes * 100 : 0;
      count.textContent = `${candidate.votes} ${candidate.votes === 1 ? "vote" : "votes"} · ${share.toFixed(1)}%`;
      candidateInfo.append(avatar);
      const candidateCopy = document.createElement("div");
      candidateCopy.className = "result-candidate-copy";
      candidateCopy.append(name, symbol);
      candidateInfo.append(candidateCopy);
      const meter = document.createElement("div");
      meter.className = "vote-meter";
      meter.setAttribute("role", "progressbar");
      meter.setAttribute("aria-label", `${candidate.candidate_name} vote share`);
      meter.setAttribute("aria-valuemin", "0");
      meter.setAttribute("aria-valuemax", "100");
      meter.setAttribute("aria-valuenow", String(Math.round(share)));
      const fill = document.createElement("span");
      fill.className = "vote-meter-fill";
      fill.style.width = `${share}%`;
      meter.append(fill);
      const resultDetails = document.createElement("div");
      resultDetails.className = "result-candidate-details";
      resultDetails.append(count, meter);
      row.append(candidateInfo, resultDetails);
      rows.append(row);

      const legendItem = document.createElement("div");
      legendItem.className = "results-legend-item";
      const swatch = document.createElement("span");
      swatch.className = "results-legend-swatch";
      swatch.style.backgroundColor = colors[candidates.indexOf(candidate) % colors.length];
      const legendName = document.createElement("span");
      legendName.textContent = `${candidate.symbol ? `${candidate.symbol} · ` : ""}${candidate.candidate_name}`;
      const legendPercent = document.createElement("strong");
      legendPercent.textContent = `${share.toFixed(1)}%`;
      legendItem.append(swatch, legendName, legendPercent);
      legend.append(legendItem);
    });
    const piePanel = document.createElement("div");
    piePanel.className = "results-pie-panel";
    const pieTitle = document.createElement("strong");
    pieTitle.textContent = "Vote share";
    piePanel.append(pieTitle, pie, legend);
    layout.append(rows, piePanel);
    group.append(layout);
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
    const content = document.createElement("span");
    content.className = "candidate-copy";
    const name = document.createElement("span");
    name.className = "candidate-name";
    name.textContent = candidate.full_name;
    const details = document.createElement("span");
    details.className = "candidate-details";
    details.textContent = candidate.biography || "No biography provided.";
    const academicDetails = document.createElement("span");
    academicDetails.className = "candidate-details candidate-academic-details";
    academicDetails.textContent = [candidate.department, candidate.class_name]
      .filter(Boolean)
      .join(" · ");
    const manifesto = document.createElement("span");
    manifesto.className = "candidate-details candidate-manifesto";
    manifesto.textContent = `Manifesto: ${candidate.manifesto || "No manifesto provided."}`;
    content.append(name, createCandidateSymbol(candidate), academicDetails, details, manifesto);
    label.append(input, createCandidatePhoto(candidate, "candidate-avatar"), content);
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
  document.querySelector("#officer-back-admin").classList.toggle(
    "hidden",
    currentUser?.role !== "super_admin",
  );
  const message = document.querySelector("#officer-message");
  setMessage(message, "");
  try {
    const elections = await api("/api/elections");
    const list = document.querySelector("#officer-election-list");
    const electionSelect = document.querySelector("#candidate-election-select");
    list.replaceChildren();
    electionSelect.replaceChildren(new Option("Select an election", ""));
    managedElections = new Map(elections.map((election) => [election.id, election]));
    if (!elections.length) {
      list.textContent = "No elections have been created.";
      document.querySelector("#candidate-management-list").textContent =
        "Create an election before adding candidates.";
      document.querySelector("#candidate-form").classList.add("hidden");
      return;
    }
    elections.forEach((election) => {
      const row = document.createElement("div");
      row.className = "admin-row";
      const title = document.createElement("strong");
      title.textContent = election.title;
      const actions = document.createElement("div");
      actions.className = "admin-row-actions";
      const status = document.createElement("small");
      status.textContent = election.status;
      const lifecycleActions = {
        draft: ["review", "Send to review"],
        review: ["scheduled", "Schedule"],
        scheduled: ["active", "Start voting"],
        active: ["closed", "Close voting"],
        closed: ["result_review", "Review results"],
        result_review: ["published", "Publish results"],
        published: ["archived", "Archive"],
      };
      const lifecycleAction = lifecycleActions[election.status];
      if (lifecycleAction) {
        const [nextStatus, actionLabel] = lifecycleAction;
        const lifecycleButton = document.createElement("button");
        lifecycleButton.className = "text-button";
        lifecycleButton.type = "button";
        lifecycleButton.textContent = actionLabel;
        lifecycleButton.addEventListener("click", async () => {
          if (
            ["closed", "published", "archived"].includes(nextStatus)
            && !window.confirm(`${actionLabel} for "${election.title}"?`)
          ) return;
          try {
            await api(
              `/api/elections/${encodeURIComponent(election.id)}/lifecycle`,
              {
                method: "POST",
                body: JSON.stringify({ status: nextStatus }),
              },
            );
            await loadOfficerDashboard();
          } catch (error) {
            setMessage(message, error.message, true);
          }
        });
        actions.append(lifecycleButton);
      }
      const manageButton = document.createElement("button");
      manageButton.className = "text-button";
      manageButton.type = "button";
      manageButton.textContent = "Candidates";
      manageButton.addEventListener("click", async () => {
        electionSelect.value = election.id;
        if (!preserveForm) clearCandidateForm();
        await loadManagedCandidates(election.id);
      });
      actions.append(status, manageButton);
      row.append(title, actions);
      list.append(row);
      electionSelect.add(new Option(`${election.title} · ${election.status}`, election.id));
    });
    const selectedElectionId = managedElections.has(electionSelect.value)
      ? electionSelect.value
      : elections[0].id;
    electionSelect.value = selectedElectionId;
    await loadManagedCandidates(selectedElectionId);
  } catch (error) {
    setMessage(message, error.message, true);
  }
}

function setCandidatePreview(image, path) {
  const previousUrl = image.dataset.objectUrl;
  if (previousUrl) {
    URL.revokeObjectURL(previousUrl);
    candidateImageUrls.delete(previousUrl);
    delete image.dataset.objectUrl;
  }
  image.classList.toggle("hidden", !path);
  image.removeAttribute("src");
  if (path) loadCandidateImage(image, path);
}

function previewCandidateFile(input, preview, message) {
  const file = input.files[0];
  if (!file) return;
  const allowedTypes = ["image/jpeg", "image/png", "image/webp"];
  if (!allowedTypes.includes(file.type) || file.size > 2 * 1024 * 1024) {
    input.value = "";
    setMessage(
      message,
      "Choose a JPEG, PNG, or WebP image no larger than 2 MB.",
      true,
    );
    return;
  }
  setMessage(message, "");
  const previousUrl = preview.dataset.objectUrl;
  if (previousUrl) {
    URL.revokeObjectURL(previousUrl);
    candidateImageUrls.delete(previousUrl);
  }
  const previewUrl = URL.createObjectURL(file);
  preview.dataset.objectUrl = previewUrl;
  candidateImageUrls.add(previewUrl);
  preview.src = previewUrl;
  preview.classList.remove("hidden");
}

function clearCandidateForm() {
  const form = document.querySelector("#candidate-form");
  form.reset();
  form.querySelector("#candidate-edit-id").value = "";
  document.querySelector("#candidate-form-title").textContent = "Add a candidate";
  document.querySelector("#candidate-photo-file").value = "";
  document.querySelector("#candidate-symbol-file").value = "";
  setCandidatePreview(document.querySelector("#candidate-photo-preview"), "");
  setCandidatePreview(document.querySelector("#candidate-symbol-preview"), "");
  document.querySelector("#remove-candidate-photo").classList.add("hidden");
  document.querySelector("#remove-candidate-symbol").classList.add("hidden");
}

async function loadManagedCandidates(electionId, preserveForm = false) {
  const list = document.querySelector("#candidate-management-list");
  const form = document.querySelector("#candidate-form");
  const message = document.querySelector("#candidate-management-message");
  const election = managedElections.get(electionId);
  list.replaceChildren();
  clearCandidateForm();
  if (!election) {
    form.classList.add("hidden");
    setMessage(message, "");
    return;
  }
  const editable = ["draft", "review", "scheduled"].includes(election.status);
  form.classList.toggle("hidden", !editable);
  setMessage(
    message,
    editable
      ? "Candidates can be changed until voting starts. New candidates require approval."
      : "Candidate details are locked after voting starts to protect recorded ballots.",
  );
  try {
    const candidates = await api(
      `/api/elections/${encodeURIComponent(electionId)}/candidates/manage`,
    );
    if (!candidates.length) {
      const empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "No candidates have been added to this election.";
      list.append(empty);
      return;
    }
    candidates.forEach((candidate) => {
      const card = document.createElement("article");
      card.className = "candidate-admin-card";
      const details = document.createElement("div");
      details.className = "candidate-admin-details";
      const name = document.createElement("strong");
      name.textContent = candidate.full_name;
      const position = document.createElement("span");
      position.className = "candidate-position";
      position.textContent = candidate.position;
      const symbol = createCandidateSymbol(candidate);
      const academic = document.createElement("p");
      academic.className = "candidate-academic-details";
      academic.textContent = [candidate.department, candidate.class_name]
        .filter(Boolean)
        .join(" · ");
      const biography = document.createElement("p");
      biography.textContent = candidate.biography || "No introduction provided.";
      const manifesto = document.createElement("p");
      manifesto.textContent = candidate.manifesto || "No manifesto provided.";
      const status = document.createElement("span");
      status.className = `candidate-approval-badge${candidate.is_approved ? " approved" : ""}`;
      status.textContent = candidate.is_approved ? "Approved" : "Needs approval";
      details.append(name, position, symbol, academic, biography, manifesto, status);
      card.append(createCandidatePhoto(candidate, "candidate-photo"), details);
      if (editable) {
        const actions = document.createElement("div");
        actions.className = "candidate-admin-actions";
        const editButton = document.createElement("button");
        editButton.className = "button button-secondary";
        editButton.type = "button";
        editButton.textContent = "Edit";
        editButton.addEventListener("click", () => editCandidate(candidate));
        actions.append(editButton);
        if (!candidate.is_approved) {
          const approveButton = document.createElement("button");
          approveButton.className = "button button-primary";
          approveButton.type = "button";
          approveButton.textContent = "Approve";
          approveButton.disabled = !candidate.symbol;
          approveButton.addEventListener("click", async () => {
            try {
              await api(
                `/api/elections/${encodeURIComponent(electionId)}/candidates/${encodeURIComponent(candidate.id)}/approval`,
                { method: "POST" },
              );
              await loadManagedCandidates(electionId);
            } catch (error) {
              setMessage(message, error.message, true);
            }
          });
          actions.append(approveButton);
        }
        const deleteButton = document.createElement("button");
        deleteButton.className = "button button-danger";
        deleteButton.type = "button";
        deleteButton.textContent = "Delete";
        deleteButton.addEventListener("click", async () => {
          if (!window.confirm(`Delete candidate "${candidate.full_name}"?`)) return;
          try {
            await api(
              `/api/elections/${encodeURIComponent(electionId)}/candidates/${encodeURIComponent(candidate.id)}`,
              { method: "DELETE" },
            );
            if (document.querySelector("#candidate-edit-id").value === candidate.id) {
              clearCandidateForm();
            }
            await loadManagedCandidates(electionId);
          } catch (error) {
            setMessage(message, error.message, true);
          }
        });
        actions.append(deleteButton);
        card.append(actions);
      }
      list.append(card);
    });
  } catch (error) {
    setMessage(message, error.message, true);
  }
}

function editCandidate(candidate) {
  const form = document.querySelector("#candidate-form");
  form.classList.remove("hidden");
  form.elements.full_name.value = candidate.full_name;
  form.elements.position.value = candidate.position;
  form.elements.symbol.value = candidate.symbol || "";
  form.elements.department.value = candidate.department || "";
  form.elements.class_name.value = candidate.class_name || "";
  form.elements.biography.value = candidate.biography || "";
  form.elements.manifesto.value = candidate.manifesto || "";
  form.querySelector("#candidate-edit-id").value = candidate.id;
  document.querySelector("#candidate-form-title").textContent = "Edit candidate";
  document.querySelector("#remove-candidate-photo").classList.toggle(
    "hidden",
    !candidate.profile_image,
  );
  document.querySelector("#remove-candidate-symbol").classList.toggle(
    "hidden",
    !candidate.symbol_image,
  );
  setCandidatePreview(
    document.querySelector("#candidate-photo-preview"),
    candidate.profile_image,
  );
  setCandidatePreview(
    document.querySelector("#candidate-symbol-preview"),
    candidate.symbol_image,
  );
  form.scrollIntoView({ behavior: "smooth", block: "start" });
}

document.querySelector("#candidate-election-select").addEventListener("change", async (event) => {
  clearCandidateForm();
  await loadManagedCandidates(event.currentTarget.value);
});

document.querySelector("#candidate-photo-file").addEventListener("change", (event) => {
  previewCandidateFile(
    event.currentTarget,
    document.querySelector("#candidate-photo-preview"),
    document.querySelector("#candidate-management-message"),
  );
});

document.querySelector("#candidate-symbol-file").addEventListener("change", (event) => {
  previewCandidateFile(
    event.currentTarget,
    document.querySelector("#candidate-symbol-preview"),
    document.querySelector("#candidate-management-message"),
  );
});

document.querySelector("#cancel-candidate-edit").addEventListener("click", clearCandidateForm);

document.querySelector("#candidate-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const electionId = document.querySelector("#candidate-election-select").value;
  const candidateId = document.querySelector("#candidate-edit-id").value;
  const message = document.querySelector("#candidate-management-message");
  const form = event.currentTarget;
  const formData = new FormData(form);
  const payload = {};
  for (const [key, value] of formData.entries()) {
    if (key !== "candidate_id" && key !== "photo" && key !== "symbol_image") {
      payload[key] = value;
    }
  }
  const photo = document.querySelector("#candidate-photo-file").files[0];
  const symbolImage = document.querySelector("#candidate-symbol-file").files[0];
  let savedCandidate = null;
  try {
    savedCandidate = await api(
      candidateId
        ? `/api/elections/${encodeURIComponent(electionId)}/candidates/${encodeURIComponent(candidateId)}`
        : `/api/elections/${encodeURIComponent(electionId)}/candidates`,
      {
        method: candidateId ? "PATCH" : "POST",
        body: JSON.stringify(payload),
      },
    );
    if (photo) {
      const upload = new FormData();
      upload.append("file", photo);
      savedCandidate = await api(
        `/api/elections/${encodeURIComponent(electionId)}/candidates/${encodeURIComponent(savedCandidate.id)}/photo`,
        { method: "POST", body: upload },
      );
    }
    if (symbolImage) {
      const upload = new FormData();
      upload.append("file", symbolImage);
      savedCandidate = await api(
        `/api/elections/${encodeURIComponent(electionId)}/candidates/${encodeURIComponent(savedCandidate.id)}/symbol-image`,
        { method: "POST", body: upload },
      );
    }
    clearCandidateForm();
    await loadManagedCandidates(electionId);
    setMessage(message, "Candidate saved. Review the details and approve when ready.");
  } catch (error) {
    setMessage(
      message,
      savedCandidate
        ? `Candidate details were saved, but an image upload failed: ${error.message}`
        : error.message,
      true,
    );
    if (savedCandidate) {
      document.querySelector("#candidate-edit-id").value = savedCandidate.id;
      await loadManagedCandidates(electionId, true);
    }
  }
});

async function removeCandidateImage(asset) {
  const electionId = document.querySelector("#candidate-election-select").value;
  const candidateId = document.querySelector("#candidate-edit-id").value;
  if (!candidateId) return;
  try {
    await api(
      `/api/elections/${encodeURIComponent(electionId)}/candidates/${encodeURIComponent(candidateId)}/${asset}`,
      { method: "DELETE" },
    );
    const isPhoto = asset === "photo";
    const preview = document.querySelector(
      isPhoto ? "#candidate-photo-preview" : "#candidate-symbol-preview",
    );
    setCandidatePreview(preview, "");
    document.querySelector(isPhoto ? "#candidate-photo-file" : "#candidate-symbol-file").value = "";
    document.querySelector(
      isPhoto ? "#remove-candidate-photo" : "#remove-candidate-symbol",
    ).classList.add("hidden");
    await loadManagedCandidates(electionId, true);
  } catch (error) {
    setMessage(document.querySelector("#candidate-management-message"), error.message, true);
  }
}

document.querySelector("#remove-candidate-photo").addEventListener("click", () => {
  removeCandidateImage("photo");
});

document.querySelector("#remove-candidate-symbol").addEventListener("click", () => {
  removeCandidateImage("symbol-image");
});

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
  const form = event.currentTarget;
  const message = document.querySelector("#officer-message");
  setMessage(message, "");
  const formData = Object.fromEntries(new FormData(form));
  try {
    formData.start_time = new Date(formData.start_time).toISOString();
    formData.end_time = new Date(formData.end_time).toISOString();
    await api("/api/elections", { method: "POST", body: JSON.stringify(formData) });
    form.reset();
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
document.querySelector("#manage-elections-button").addEventListener("click", loadOfficerDashboard);
document.querySelector("#admin-back-button").addEventListener("click", () => showView("dashboard"));
document.querySelector("#officer-back-admin").addEventListener("click", loadAdministration);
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
