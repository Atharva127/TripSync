// Builds the pages. Text from users goes in through textContent or append(), which never
// read it as HTML, so a name like <img onerror=...> is only ever shown.

import { SIGNED_IN, api, getAll, logIn, logOut, register } from "./api.js";
import {
  decimalsOf,
  formatDay,
  formatMoney,
  fromWallClock,
  parseDecimal,
  toDecimal,
  toWallClock,
} from "./format.js";

const main = document.getElementById("main");
const dialog = document.getElementById("dialog");
let me = null; // the signed-in user

// ---------- Small helpers ----------

// A copy of a <template>, with its data-text places filled in
function copy(templateId, texts = {}) {
  const content = document.getElementById(templateId).content.cloneNode(true);
  for (const place of content.querySelectorAll("[data-text]")) {
    place.textContent = texts[place.dataset.text] ?? "";
  }
  return content;
}

function element(tag, properties, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

function button(text, onclick) {
  return element("button", { type: "button", onclick }, text);
}

function fillList(list, items, emptyText) {
  list.replaceChildren(...items);
  if (!items.length) list.append(element("li", { className: "note" }, emptyText));
}

function describe(error) {
  // The API's own texts name its fields, such as end_date
  if (error.code === "INVALID_DATES") return "The last day is before the first day.";
  if (error.code === "INVALID_TIMES") return "The end must be after the start.";
  if (error.code === "RATE_LIMITED") {
    const seconds = error.details.retry_after_seconds;
    return `Too many requests. Try again in ${seconds} seconds.`;
  }
  if (error.code === "VALIDATION_ERROR") {
    // "body.password" is the password field
    return error.details.fields
      .map(({ field, message }) => {
        const text = message.replace("Value error, ", ""); // added by Pydantic
        return `${field.split(".").at(-1)}: ${text}`;
      })
      .join("\n");
  }
  return error.message;
}

// For buttons that act at once, without a form
async function run(action) {
  try {
    await action();
  } catch (error) {
    alert(describe(error));
  }
  await showPage();
}

// The values of a form's fields by name, without spaces around them
function read(form) {
  const values = {};
  for (const field of form.elements) {
    if (!field.name) continue;
    if (field.type === "checkbox") values[field.name] = field.checked;
    else if (field.type === "password") values[field.name] = field.value;
    else values[field.name] = field.value.trim();
  }
  return values;
}

// Runs action when the form is sent, and shows its error inside the form
function onSubmit(form, action) {
  const message = form.querySelector(".error");
  const submit = form.querySelector("button:not([type=button])");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    message.textContent = "";
    submit.disabled = true; // so a double click cannot send it twice
    try {
      await action(read(form));
    } catch (error) {
      message.textContent = describe(error);
      if (error.code === "VERSION_CONFLICT") {
        message.append(button("Load the latest version", () => dialog.close()));
      }
    } finally {
      submit.disabled = false;
    }
  });
}

// Opens a form in the dialog. save gets the current values and the names of the fields
// that changed. An edit sends only those, so it cannot undo someone else's change.
function openForm({ title, fields, values, save }) {
  const form = element(
    "form",
    {},
    element("h2", { id: "dialog-title" }, title),
    fields,
    element("p", { className: "error", role: "alert" }),
    element("button", { className: "primary" }, "Save"),
    button("Cancel", () => dialog.close()),
  );
  for (const [name, value] of Object.entries(values)) {
    const field = form.elements[name];
    if (field.type === "checkbox") field.checked = value;
    else field.value = value;
  }
  const before = read(form);
  onSubmit(form, async (now) => {
    const changed = Object.keys(now).filter((name) => now[name] !== before[name]);
    await save(now, changed);
    dialog.close();
  });
  dialog.replaceChildren(form);
  dialog.showModal();
  return form;
}

// Also after Cancel or Escape, so the page is never older than the last thing you did
dialog.addEventListener("close", () => showPage());

function pick(values, names) {
  return Object.fromEntries(names.map((name) => [name, values[name]]));
}

// ---------- Choosing the page ----------

let latest = 0;

async function showPage() {
  const turn = ++latest;
  let page;
  try {
    me ??= await api("GET", "/users/me");
    page = await buildPage();
  } catch (error) {
    if (error.status === 401) {
      me = null;
      page = signInPage();
    } else {
      page = element("div", {}, element("p", { className: "error" }, describe(error)));
      page.append(button("Try again", showPage));
      if (error.status === 404) {
        page.append(element("p", {}, element("a", { href: "/#/" }, "Go to your trips")));
      }
    }
  }
  if (turn !== latest) return; // the user has moved on while this was loading
  document.getElementById("user").hidden = !me;
  document.getElementById("user-name").textContent = me?.name ?? "";
  main.replaceChildren(page);
}

function buildPage() {
  if (location.pathname === "/invite") return invitePage();
  const tripId = /^#\/trips\/([\w-]+)$/.exec(location.hash)?.[1];
  return tripId ? tripPage(tripId) : tripsPage();
}

// ---------- Signing in ----------

function signInPage() {
  const invited = location.pathname === "/invite";
  const page = copy("sign-in-page", {
    hint: invited
      ? "To join the trip, sign in or register with the email address that was invited."
      : "Plan trips together and split what they cost.",
  });
  onSubmit(page.querySelector("[name=login]"), async ({ email, password }) => {
    await logIn(email, password);
    await showPage();
  });
  onSubmit(page.querySelector("[name=register]"), async (details) => {
    await register(details);
    await logIn(details.email, details.password);
    await showPage();
  });
  return page;
}

document.getElementById("sign-out").onclick = () =>
  run(async () => {
    await logOut();
    me = null;
  });

// ---------- Accepting an invitation ----------

function invitePage() {
  const page = copy("invite-page", { email: me.email });
  onSubmit(page.querySelector("form"), async () => {
    const token = new URLSearchParams(location.hash.slice(1)).get("token") ?? "";
    const trip = await api("POST", "/invitations/accept", { token });
    // replace: the Back button should not return to a used link
    history.replaceState(null, "", `/#/trips/${trip.id}`);
    await showPage();
  });
  return page;
}

// ---------- List of trips ----------

async function tripsPage() {
  const trips = await getAll("/trips");
  const page = copy("trips-page");
  const items = trips.map((trip) =>
    element(
      "li",
      {},
      element("a", { href: `/#/trips/${trip.id}` }, trip.name),
      element("div", { className: "note" }, tripInfo(trip)),
    ),
  );
  fillList(page.querySelector("#trips"), items, "No trips yet. Create your first one.");
  page.querySelector("#new-trip").onclick = () => openTripForm(null);
  return page;
}

function tripInfo(trip) {
  const dates = `${formatDay(trip.start_date)} to ${formatDay(trip.end_date)}`;
  return trip.destination ? `${trip.destination}, ${dates}` : dates;
}

function openTripForm(trip) {
  const fields = copy("trip-form");
  const suggest = (id, names) =>
    fields
      .querySelector(id)
      .append(...names.map((value) => element("option", { value })));
  suggest("#timezones", Intl.supportedValuesOf("timeZone"));
  suggest("#currencies", Intl.supportedValuesOf("currency"));
  fields.querySelector("[name=currency]").disabled = trip !== null; // it cannot change

  const names = ["name", "destination", "start_date", "end_date", "timezone"];
  openForm({
    title: trip ? "Edit trip" : "New trip",
    fields,
    values: trip
      ? { ...pick(trip, [...names, "currency"]), destination: trip.destination ?? "" }
      : { timezone: Intl.DateTimeFormat().resolvedOptions().timeZone },
    async save(now, changed) {
      const data = { ...now, destination: now.destination || null };
      if (!trip) {
        const created = await api("POST", "/trips", data);
        history.pushState(null, "", `/#/trips/${created.id}`);
      } else if (changed.length) {
        const changes = { version: trip.version, ...pick(data, changed) };
        await api("PATCH", `/trips/${trip.id}`, changes);
      }
    },
  });
}

// ---------- One trip ----------

async function tripPage(tripId) {
  const url = `/trips/${tripId}`;
  const [trip, summary, expenses, members] = await Promise.all([
    api("GET", url),
    api("GET", `${url}/summary`),
    getAll(`${url}/expenses`),
    getAll(`${url}/members`),
  ]);
  const isOwner = members.some((m) => m.user_id === me.id && m.role === "owner");
  const page = copy("trip-page", {
    name: trip.name,
    info: tripInfo(trip),
    timezone: trip.timezone,
    total: formatMoney(summary.total_cents, trip.currency),
  });

  if (isOwner) {
    page
      .querySelector("#trip-actions")
      .append(
        button("Edit trip", () => openTripForm(trip)),
        deleteButton(url, `the trip "${trip.name}" with everything in it`, "Delete trip"),
      );
  }
  showActivities(page, url, trip, summary.days);
  showExpenses(page, url, trip, expenses, members, isOwner);
  showBalances(page, trip, summary.balances);
  showMembers(page, url, members, isOwner);
  return page;
}

function deleteButton(url, what, text = "Delete") {
  return button(text, () => {
    if (!confirm(`Delete ${what}? This cannot be undone.`)) return;
    run(async () => {
      await api("DELETE", url);
      if (text === "Delete trip") history.replaceState(null, "", "/#/");
    });
  });
}

function showActivities(page, url, trip, days) {
  const all = days.flatMap((day) => day.activities);
  const list = page.querySelector("#days");
  for (const { date, activities } of days) {
    const items = activities.map((activity) => {
      const starts = toWallClock(activity.starts_at, trip.timezone);
      const ends = toWallClock(activity.ends_at, trip.timezone);
      const [endDay, endTime] = ends.split("T");
      const until = endDay === date ? endTime : `${formatDay(endDay)}, ${endTime}`;
      return element(
        "li",
        { className: "row" },
        element(
          "div",
          {},
          element("strong", {}, activity.title),
          element("div", { className: "note" }, `${starts.split("T")[1]} to ${until}`),
          element("div", { className: "note" }, activity.location ?? ""),
        ),
        element(
          "span",
          {},
          button("Edit", () => openActivityForm(url, trip, all, activity)),
          deleteButton(`${url}/activities/${activity.id}`, `"${activity.title}"`),
        ),
      );
    });
    list.append(element("h3", {}, formatDay(date)), element("ul", {}, ...items));
  }
  if (!days.length) list.append(element("p", { className: "note" }, "Nothing planned yet."));
  page.querySelector("#add-activity").onclick = () =>
    openActivityForm(url, trip, all, null);
}

function openActivityForm(url, trip, all, activity) {
  openForm({
    title: activity ? "Edit activity" : "Add activity",
    fields: copy("activity-form"),
    values: activity
      ? {
          title: activity.title,
          location: activity.location ?? "",
          starts_at: toWallClock(activity.starts_at, trip.timezone),
          ends_at: toWallClock(activity.ends_at, trip.timezone),
          allow_overlap: activity.allow_overlap,
        }
      : {
          starts_at: `${trip.start_date}T09:00`,
          ends_at: `${trip.start_date}T10:00`,
        },
    async save(now, changed) {
      const data = {
        ...now,
        location: now.location || null,
        starts_at: fromWallClock(now.starts_at, trip.timezone),
        ends_at: fromWallClock(now.ends_at, trip.timezone),
      };
      try {
        if (!activity) {
          await api("POST", `${url}/activities`, data);
        } else if (changed.length) {
          const changes = { version: activity.version, ...pick(data, changed) };
          await api("PATCH", `${url}/activities/${activity.id}`, changes);
        }
      } catch (error) {
        if (error.code === "ACTIVITY_OVERLAP") {
          const names = error.details.conflicts.map((id) => {
            const other = all.find((item) => item.id === id);
            return other ? `"${other.title}"` : "an activity someone just added";
          });
          error.message =
            `This overlaps with ${names.join(", ")}. ` +
            "Change the time, or allow the overlap below the times.";
        }
        throw error;
      }
    },
  });
}

function showExpenses(page, url, trip, expenses, members, isOwner) {
  const nameOf = Object.fromEntries(members.map((m) => [m.user_id, m.name]));
  const money = (cents) => formatMoney(cents, trip.currency);
  const items = expenses.map((expense) => {
    const shares = expense.splits
      .map((split) => `${nameOf[split.user_id]} ${money(split.share_cents)}`)
      .join(", ");
    const actions = element("span", {});
    if (isOwner || expense.paid_by === me.id) {
      actions.append(
        button("Edit", () => openExpenseForm(url, trip, members, expense)),
        deleteButton(`${url}/expenses/${expense.id}`, `"${expense.description}"`),
      );
    }
    return element(
      "li",
      { className: "row" },
      element(
        "div",
        {},
        element("strong", {}, `${expense.description}: ${money(expense.amount_cents)}`),
        element(
          "div",
          { className: "note" },
          `${formatDay(expense.spent_on)}, paid by ${nameOf[expense.paid_by]}`,
        ),
        element("div", { className: "note" }, `Shares: ${shares}`),
      ),
      actions,
    );
  });
  fillList(page.querySelector("#expenses"), items, "No expenses yet.");
  page.querySelector("#add-expense").onclick = () =>
    openExpenseForm(url, trip, members, null);
}

function openExpenseForm(url, trip, members, expense) {
  const decimals = decimalsOf(trip.currency);
  const fields = copy("expense-form", { currency: trip.currency });
  const values = expense
    ? {
        ...pick(expense, ["description", "paid_by", "spent_on"]),
        amount: toDecimal(expense.amount_cents, decimals),
        // The API keeps the final shares, not the percentages they came from
        split_type: expense.split_type === "equal" ? "equal" : "exact",
      }
    : {
        paid_by: me.id,
        spent_on: toWallClock(Date.now(), trip.timezone).slice(0, 10),
        split_type: "equal",
      };

  for (const { user_id: id, name } of members) {
    fields
      .querySelector("[name=paid_by]")
      .append(element("option", { value: id }, name));
    const included = element("input", { type: "checkbox", name: `in ${id}` });
    const share = element("input", { name: `share ${id}`, inputMode: "decimal" });
    share.className = "share";
    share.setAttribute("aria-label", `Share of ${name}`);
    fields
      .querySelector("#shares")
      .append(
        element("div", { className: "row" }, element("label", { className: "inline" }, included, name), share),
      );
    const split = expense?.splits.find((s) => s.user_id === id);
    values[`in ${id}`] = !expense || split !== undefined;
    values[`share ${id}`] = split ? toDecimal(split.share_cents, decimals) : "";
  }

  const form = openForm({
    title: expense ? "Edit expense" : "Add expense",
    fields,
    values,
    async save(now, changed) {
      const plain = ["description", "paid_by", "spent_on"];
      if (!expense) {
        const data = { ...pick(now, plain), ...readSplit(now, members, decimals) };
        await api("POST", `${url}/expenses`, data);
      } else if (changed.length) {
        const changes = {
          version: expense.version,
          ...pick(now, plain.filter((name) => changed.includes(name))),
        };
        // The rest is about the split. The API wants all of that together or none.
        if (changed.some((name) => !plain.includes(name))) {
          Object.assign(changes, readSplit(now, members, decimals));
        }
        await api("PATCH", `${url}/expenses/${expense.id}`, changes);
      }
    },
  });

  // Shares are only typed in when the split is not equal
  const showShares = () => {
    const equal = form.elements.split_type.value === "equal";
    for (const input of form.querySelectorAll(".share")) input.hidden = equal;
  };
  form.elements.split_type.onchange = showShares;
  showShares();
}

function readSplit(values, members, decimals) {
  const type = values.split_type;
  const included = members.filter(({ user_id: id }) => values[`in ${id}`]);
  if (!included.length) throw new Error("Choose at least one person to split between.");
  const splits = included.map(({ user_id: id }) => {
    if (type === "equal") return { user_id: id };
    // The API counts percentages in hundredths, so 25.5 becomes 2550
    const share = values[`share ${id}`] || "0";
    return { user_id: id, value: parseDecimal(share, type === "percent" ? 2 : decimals) };
  });
  const sum = splits.reduce((total, split) => total + split.value, 0);
  if (type === "percent" && sum !== 10000) {
    throw new Error("The percentages must add up to 100.");
  }
  return {
    amount_cents: parseDecimal(values.amount, decimals),
    split_type: type,
    splits,
  };
}

function showBalances(page, trip, balances) {
  const money = (cents) => formatMoney(cents, trip.currency);
  const items = balances.map((balance) => {
    let result = "is settled";
    if (balance.balance_cents > 0) result = `gets back ${money(balance.balance_cents)}`;
    if (balance.balance_cents < 0) result = `owes ${money(-balance.balance_cents)}`;
    return element(
      "li",
      {},
      element("strong", {}, `${balance.name} ${result}`),
      element(
        "div",
        { className: "note" },
        `Paid ${money(balance.paid_cents)}, share ${money(balance.share_cents)}`,
      ),
    );
  });
  fillList(page.querySelector("#balances"), items, "");
}

function showMembers(page, url, members, isOwner) {
  const items = members.map((member) => {
    const isMe = member.user_id === me.id;
    const item = element(
      "li",
      { className: "row" },
      element(
        "div",
        {},
        element("strong", {}, member.name),
        element("div", { className: "note" }, `${member.email}, ${member.role}`),
      ),
    );
    // The owner can remove others but not leave. Members can only leave.
    if (isOwner !== isMe) {
      const question = isMe ? "Leave this trip?" : `Remove ${member.name} from this trip?`;
      item.append(
        button(isMe ? "Leave trip" : "Remove", () => {
          if (!confirm(question)) return;
          run(async () => {
            await api("DELETE", `${url}/members/${member.user_id}`);
            if (isMe) history.replaceState(null, "", "/#/");
          });
        }),
      );
    }
    return item;
  });
  fillList(page.querySelector("#members"), items, "");

  const form = page.querySelector("#invite");
  form.hidden = !isOwner;
  onSubmit(form, async ({ email }) => {
    const status = form.querySelector("[role=status]");
    status.textContent = "";
    try {
      await api("POST", `${url}/invitations`, { email });
    } catch (error) {
      if (error.code !== "INVITE_EXISTS") throw error;
      const question = `${email} is already invited. Send a new link? The old one stops working.`;
      if (!confirm(question)) return;
      await api("POST", `${url}/invitations/${error.details.invitation_id}/resend`);
    }
    status.textContent = `Sending the link to ${email}.`;
    form.reset();
  });
}

// ---------- Start ----------

window.addEventListener("hashchange", () => {
  if (dialog.open) dialog.close(); // this also shows the page
  else showPage();
});

// Fires only in the other tabs. Without it, a tab could stay signed in after signing out,
// or turn into someone else at its next refresh.
window.addEventListener("storage", (event) => {
  if (event.key === SIGNED_IN) location.reload();
});

showPage();
