// Booking page: hours, open slots, booking, and cancellation.

// The server accepts bookings up to 90 x 24 hours from "now", so part of day 90
// would be rejected. Offer only whole days that are fully bookable.
const BOOKABLE_DAYS_AHEAD = 89;
const STRIP_DAYS = 14;

const byId = (id) => document.getElementById(id);
const dateInput = byId("appointment-date");
const slotsList = byId("slots-list");
const bookingStatus = byId("booking-status");
const cancelStatus = byId("cancel-status");
const confirmBar = byId("confirm-bar");
const confirmButton = byId("confirm-booking");
const cancelDialog = byId("cancel-dialog");

let user = null;
let closedDays = new Set(); // 0 = Monday ... 6 = Sunday, matching the API order
let selectedSlot = null;
let slotRequest = 0;

// ---------- Dates ----------

function toDateString(date) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}

function fromDateString(value) {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function addDays(date, count) {
  const next = new Date(date);
  next.setDate(next.getDate() + count);
  return next;
}

const weekdayIndex = (date) => (date.getDay() + 6) % 7;
const formatDate = (date, options) => date.toLocaleDateString([], options);
const longDate = (date) => formatDate(date, { weekday: "long", month: "long", day: "numeric" });
const formatClock = (date) => date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

function formatTime(time) {
  const [hour, minute] = time.split(":").map(Number);
  const date = new Date();
  date.setHours(hour, minute, 0, 0);
  return formatClock(date);
}

// ---------- Requests ----------

// Any 401 means the session ended, so go back to the login page.
async function authedRequest(url, options) {
  try {
    return await apiRequest(url, options);
  } catch (error) {
    if (error.status === 401) window.location.replace("index.html");
    throw error;
  }
}

function showLoadError(container, text, retry) {
  const button = el("button", "button secondary", "Try again");
  button.type = "button";
  button.addEventListener("click", retry);
  container.replaceChildren(el("p", "empty error-text", text), button);
}

// ---------- Business hours ----------

async function loadBusinessHours() {
  const container = byId("hours-list");
  try {
    const hours = await authedRequest("/api/business-hours");
    closedDays = new Set(hours.flatMap((day, index) => (day.is_closed ? [index] : [])));
    const list = el("ul", "hours-table");
    hours.forEach((day, index) => {
      const row = el("li", "hours-row");
      if (index === weekdayIndex(new Date())) {
        row.classList.add("today");
        row.setAttribute("aria-current", "date");
      }
      row.append(
        el("span", "", day.day),
        el("span", "", day.is_closed ? "Closed" : `${formatTime(day.open_time)} – ${formatTime(day.close_time)}`)
      );
      list.append(row);
    });
    container.replaceChildren(list);
  } catch {
    showLoadError(container, "Unable to load business hours.", async () => {
      await loadBusinessHours();
      renderDayStrip();
    });
  }
}

// ---------- Day picker ----------

function renderDayStrip() {
  const today = new Date();
  const buttons = Array.from({ length: STRIP_DAYS }, (_, offset) => {
    const date = addDays(today, offset);
    const value = toDateString(date);
    const closed = closedDays.has(weekdayIndex(date));
    const button = el("button", "day");
    button.type = "button";
    button.dataset.date = value;
    button.classList.toggle("closed", closed);
    button.setAttribute("aria-pressed", String(value === dateInput.value));
    button.setAttribute("aria-label", `${longDate(date)}${closed ? ", closed" : ""}`);
    button.append(
      el("span", "day-name", offset === 0 ? "Today" : formatDate(date, { weekday: "short" })),
      el("span", "day-number", String(date.getDate())),
      el("span", "day-note", closed ? "Closed" : formatDate(date, { month: "short" }))
    );
    button.addEventListener("click", () => selectDate(value));
    return button;
  });
  byId("day-strip").replaceChildren(...buttons);
}

function selectDate(value) {
  dateInput.value = value;
  for (const button of document.querySelectorAll(".day")) {
    button.setAttribute("aria-pressed", String(button.dataset.date === value));
  }
  setStatus(bookingStatus, "");
  loadAvailableSlots();
}

// ---------- Slots and booking ----------

function clearSelection() {
  selectedSlot = null;
  confirmBar.hidden = true;
  for (const button of slotsList.querySelectorAll(".slot")) {
    button.setAttribute("aria-pressed", "false");
  }
}

function selectSlot(slot, button) {
  clearSelection();
  setStatus(bookingStatus, "");
  selectedSlot = slot;
  button.setAttribute("aria-pressed", "true");
  byId("confirm-text").textContent = `${longDate(new Date(slot.start_at))} at ${slot.display}`;
  confirmBar.hidden = false;
}

function renderSlots(slots) {
  const periods = [
    ["Morning", (hour) => hour < 12],
    ["Afternoon", (hour) => hour >= 12 && hour < 17],
    ["Evening", (hour) => hour >= 17],
  ];
  const groups = periods.flatMap(([name, includes]) => {
    const matching = slots.filter((slot) => includes(new Date(slot.start_at).getHours()));
    if (!matching.length) return [];
    const grid = el("div", "slot-grid");
    for (const slot of matching) {
      const button = el("button", "slot", slot.display);
      button.type = "button";
      button.dataset.start = slot.start_at;
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => selectSlot(slot, button));
      grid.append(button);
    }
    const group = el("div", "slot-group");
    group.append(el("h4", "", name), grid);
    return [group];
  });
  slotsList.replaceChildren(...groups);
}

async function loadAvailableSlots() {
  const value = dateInput.value;
  const request = ++slotRequest;
  clearSelection();

  if (!value || value < dateInput.min || value > dateInput.max) {
    byId("selected-day").textContent = "";
    slotsList.replaceChildren(el("p", "empty", value
      ? `Choose a date between today and ${longDate(fromDateString(dateInput.max))}.`
      : "Please select a date."));
    return;
  }

  const date = fromDateString(value);
  byId("selected-day").textContent = longDate(date);
  slotsList.setAttribute("aria-busy", "true");
  slotsList.replaceChildren(el("p", "empty", "Loading available times…"));
  try {
    const data = await authedRequest(`/api/available-slots?selected_date=${encodeURIComponent(value)}`);
    // Ignore an older response if the customer has since picked another day.
    if (request !== slotRequest) return;
    if (data.slots.length) {
      renderSlots(data.slots);
    } else {
      slotsList.replaceChildren(el("p", "empty", closedDays.has(weekdayIndex(date))
        ? "We're closed that day. Please pick another date."
        : "No available appointments for this date."));
    }
  } catch (error) {
    if (request !== slotRequest) return;
    showLoadError(slotsList, "Unable to load available times.", loadAvailableSlots);
  } finally {
    if (request === slotRequest) slotsList.removeAttribute("aria-busy");
  }
}

async function bookSelectedSlot() {
  if (!selectedSlot) return;
  const slot = selectedSlot;
  const when = `${longDate(new Date(slot.start_at))} at ${slot.display}`;
  confirmButton.disabled = true;
  setStatus(bookingStatus, "Booking your appointment…");
  try {
    await authedRequest("/api/appointments", jsonOptions("POST", { start_at: slot.start_at }));
    setStatus(bookingStatus, `Appointment booked for ${when}.`);
    setStatus(cancelStatus, "");
    await Promise.all([loadAvailableSlots(), loadUpcomingAppointments()]);
  } catch (error) {
    setStatus(bookingStatus, error.message, true);
    // Someone else may have taken the time, so show what is open now.
    await loadAvailableSlots();
  } finally {
    confirmButton.disabled = false;
    // The confirm bar is gone now; bring the result into view and move focus to it.
    bookingStatus.focus();
  }
}

// ---------- Upcoming appointments and cancellation ----------

function askToCancel(detail) {
  byId("cancel-detail").textContent = detail;
  cancelDialog.returnValue = "";
  cancelDialog.showModal();
  return new Promise((resolve) => {
    cancelDialog.addEventListener("close", () => resolve(cancelDialog.returnValue === "cancel"), { once: true });
  });
}

function appointmentItem(appointment) {
  const start = new Date(appointment.start_at);
  const when = `${longDate(start)} at ${formatClock(start)}`;

  const badge = el("div", "date-badge");
  badge.setAttribute("aria-hidden", "true");
  badge.append(el("span", "", formatDate(start, { month: "short" })), el("strong", "", String(start.getDate())));

  const details = el("div", "appointment-details");
  details.append(
    el("strong", "", formatDate(start, { weekday: "short", month: "short", day: "numeric" })),
    el("span", "", `${formatClock(start)} – ${formatTime(appointment.end_at.slice(11, 16))}`)
  );

  const button = el("button", "button secondary", "Cancel");
  button.type = "button";
  button.setAttribute("aria-label", `Cancel appointment on ${when}`);
  button.addEventListener("click", async () => {
    if (!(await askToCancel(when))) return;
    button.disabled = true;
    setStatus(cancelStatus, "Cancelling your appointment…");
    try {
      await authedRequest(`/api/appointments/${appointment.id}`, { method: "DELETE" });
      setStatus(cancelStatus, "Appointment cancelled.");
      setStatus(bookingStatus, "");
      await Promise.all([loadAvailableSlots(), loadUpcomingAppointments()]);
      cancelStatus.focus();
    } catch (error) {
      setStatus(cancelStatus, error.message, true);
      button.disabled = false;
    }
  });

  const item = el("li", "appointment");
  item.append(badge, details, button);
  return item;
}

async function loadUpcomingAppointments() {
  const container = byId("upcoming-list");
  try {
    const appointments = await authedRequest(
      `/api/appointments/upcoming?user_id=${encodeURIComponent(user.id)}`
    );
    if (!appointments.length) {
      container.replaceChildren(el("p", "empty", "You have no upcoming appointments."));
      return;
    }
    const list = el("ul", "appointment-list");
    list.append(...appointments.map(appointmentItem));
    container.replaceChildren(list);
  } catch {
    showLoadError(container, "Unable to load upcoming appointments.", loadUpcomingAppointments);
  }
}

// ---------- Startup ----------

bookingStatus.tabIndex = -1;
cancelStatus.tabIndex = -1;
confirmButton.addEventListener("click", bookSelectedSlot);
byId("clear-slot").addEventListener("click", () => {
  const button = slotsList.querySelector('.slot[aria-pressed="true"]');
  clearSelection();
  button?.focus();
});
dateInput.addEventListener("change", () => selectDate(dateInput.value));

byId("logout").addEventListener("click", async () => {
  try {
    await apiRequest("/api/logout", { method: "POST" });
    localStorage.removeItem("user");
    window.location.replace("index.html");
  } catch (error) {
    setStatus(byId("page-status"), error.message, true);
  }
});

async function start() {
  try {
    // Identity comes from the server-side session, never from browser storage.
    user = await authedRequest("/api/me");
  } catch (error) {
    setStatus(byId("page-status"), error.message, true);
    return;
  }
  byId("who").textContent = user.email;
  byId("who").title = user.email;

  await loadBusinessHours();
  const today = new Date();
  dateInput.min = toDateString(today);
  dateInput.max = toDateString(addDays(today, BOOKABLE_DAYS_AHEAD));
  // Start on today, or on the next open day if the shop is closed today.
  const offset = Array.from({ length: 7 }, (_, i) => i)
    .find((i) => !closedDays.has(weekdayIndex(addDays(today, i)))) ?? 0;
  dateInput.value = toDateString(addDays(today, offset));
  renderDayStrip();
  await Promise.all([loadAvailableSlots(), loadUpcomingAppointments()]);
}

start();
