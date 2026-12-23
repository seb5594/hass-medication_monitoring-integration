const CARD_VERSION = "2026.12.23";
console.info(`[medication-monitoring-card] ${CARD_VERSION} loaded`);

const DOMAIN = "medication_monitoring";
const DEFAULT_LANGUAGE = "en";
const CARD_TAG = "medication-monitoring-card";
const EDITOR_TAG = "medication-monitoring-card-editor";
// Dashboards created before the card was renamed still reference this type.
const LEGACY_CARD_TAG = "medication-tracker-card";
const VERSION_KEY = "medicationMonitoringVersion";

// Same as EARLY_DOSE_ALLOWANCE in schedule.py: an upcoming dose may be taken
// this long before it is due and still counts for that dose.
const EARLY_DOSE_MINUTES = 120;

// UI strings per language. Add a new language by copying the "en" block.
// Placeholders in {curly} braces are filled in by translate().
const TRANSLATIONS = {
  en: {
    title: "Medications",
    empty_title: "No medications found.",
    empty_hint: "Add medications via the integration settings.",
    empty_person: "No medications for {person}.",
    unassigned: "Not assigned",
    as_needed_tag: "As needed",
    priority_important: "Important",
    priority_critical: "Life-critical",
    state_overdue: "Overdue",
    state_take_now: "Take now",
    state_due_soon: "Due {when}",
    state_done: "Done for today",
    state_next: "Next dose {when}",
    state_no_dose: "No upcoming dose",
    state_available: "Can be taken now",
    state_available_again: "Possible again {when}",
    state_limit_reached: "Daily limit reached",
    detail_window: "window closes {when}",
    detail_taken: "taken {when}",
    detail_last: "last {when}",
    chip_today: "Today {taken}/{total}",
    chip_today_count: "{taken}× today",
    chip_adherence: "{percent} % in 30 days",
    chip_stock: "{count} left",
    chip_stock_low: "{count} left – running low",
    streak_days_one: "{count} day",
    streak_days_other: "{count} days",
    hint_streak: "Days in a row without a missed dose",
    hint_adherence: "Doses taken on time in the last 30 days",
    summary_today: "Doses today",
    summary_open: "Need attention",
    summary_streak: "Shortest streak",
    action_take: "Mark taken",
    action_extra: "Extra dose",
    action_skip: "Skip",
    action_top_up: "Top up stock",
    action_notify_family: "Notify family",
    notified_family: "Family notified",
    confirm_extra: "No dose of {name} is due right now. Record an extra dose anyway?",
    time_in_minutes: "in {minutes} min",
    time_in_hours: "in {hours} h",
    time_in_hours_minutes: "in {hours} h {minutes} min",
    time_minutes_ago: "{minutes} min ago",
    time_now: "now",
    day_today: "{time}",
    day_tomorrow: "tomorrow {time}",
    day_yesterday: "yesterday {time}",
    editor_title: "Title",
    editor_person: "Show medications of",
    editor_everyone: "Everyone",
    editor_show_as_needed: "Show as-needed medications",
  },
  de: {
    title: "Medikamente",
    empty_title: "Keine Medikamente gefunden.",
    empty_hint: "Füge Medikamente über die Integrationseinstellungen hinzu.",
    empty_person: "Keine Medikamente für {person}.",
    unassigned: "Ohne Zuordnung",
    as_needed_tag: "Bei Bedarf",
    priority_important: "Wichtig",
    priority_critical: "Lebenswichtig",
    state_overdue: "Überfällig",
    state_take_now: "Jetzt einnehmen",
    state_due_soon: "Fällig {when}",
    state_done: "Für heute erledigt",
    state_next: "Nächste Einnahme {when}",
    state_no_dose: "Keine anstehende Einnahme",
    state_available: "Kann jetzt eingenommen werden",
    state_available_again: "Wieder möglich {when}",
    state_limit_reached: "Tageslimit erreicht",
    detail_window: "Zeitfenster endet {when}",
    detail_taken: "eingenommen {when}",
    detail_last: "zuletzt {when}",
    chip_today: "Heute {taken}/{total}",
    chip_today_count: "Heute {taken}×",
    chip_adherence: "{percent} % in 30 Tagen",
    chip_stock: "Vorrat {count}",
    chip_stock_low: "Vorrat {count} – wird knapp",
    streak_days_one: "{count} Tag",
    streak_days_other: "{count} Tage",
    hint_streak: "Tage am Stück ohne vergessene Einnahme",
    hint_adherence: "Pünktlich eingenommene Dosen der letzten 30 Tage",
    summary_today: "Dosen heute",
    summary_open: "Offen",
    summary_streak: "Kürzeste Serie",
    action_take: "Eingenommen",
    action_extra: "Zusätzliche Einnahme",
    action_skip: "Auslassen",
    action_top_up: "Vorrat auffüllen",
    action_notify_family: "Angehörige benachrichtigen",
    notified_family: "Angehörige benachrichtigt",
    confirm_extra: "Für {name} ist gerade keine Einnahme fällig. Trotzdem eine zusätzliche Einnahme erfassen?",
    time_in_minutes: "in {minutes} Min.",
    time_in_hours: "in {hours} Std.",
    time_in_hours_minutes: "in {hours} Std. {minutes} Min.",
    time_minutes_ago: "vor {minutes} Min.",
    time_now: "jetzt",
    day_today: "{time}",
    day_tomorrow: "morgen {time}",
    day_yesterday: "gestern {time}",
    editor_title: "Titel",
    editor_person: "Medikamente anzeigen von",
    editor_everyone: "Allen",
    editor_show_as_needed: "Bedarfsmedikamente anzeigen",
  },
};

// How each dose state looks. `rank` orders the list: what needs attention first.
const STATES = {
  overdue: { icon: "mdi:alert-circle", tone: "error", rank: 0 },
  take_now: { icon: "mdi:pill", tone: "warning", rank: 1 },
  due_soon: { icon: "mdi:clock-alert-outline", tone: "warning", rank: 2 },
  upcoming: { icon: "mdi:calendar-clock", tone: "neutral", rank: 3 },
  done: { icon: "mdi:check-circle", tone: "success", rank: 4 },
  available: { icon: "mdi:hand-heart", tone: "success", rank: 5 },
  waiting: { icon: "mdi:timer-sand", tone: "neutral", rank: 6 },
  limit: { icon: "mdi:cancel", tone: "error", rank: 7 },
};

const HTML_ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

// Every value that comes from Home Assistant (names, doses, states, ids)
// goes through this before it is placed into markup.
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => HTML_ESCAPES[char]);
}

function resolveLanguage(hass) {
  const tag = hass?.language || hass?.locale?.language || DEFAULT_LANGUAGE;
  const base = tag.replace(/_/g, "-").split("-")[0].toLowerCase();
  return TRANSLATIONS[base] ? base : DEFAULT_LANGUAGE;
}

function translate(language, key, params = {}) {
  const template = TRANSLATIONS[language]?.[key] ?? TRANSLATIONS[DEFAULT_LANGUAGE][key] ?? key;
  return template.replace(/\{(\w+)\}/g, (_, name) => params[name] ?? "");
}

function isUsableState(state) {
  return !!state && state !== "unknown" && state !== "unavailable";
}

function parseDate(value) {
  if (!isUsableState(value)) return null;
  const date = new Date(value);
  return isNaN(date) ? null : date;
}

function minutesUntil(date) {
  return Math.round((date - Date.now()) / 60000);
}

function dayOffset(date) {
  const startOfDay = (value) => new Date(value.getFullYear(), value.getMonth(), value.getDate());
  return Math.round((startOfDay(date) - startOfDay(new Date())) / 86400000);
}

function versionParts(version) {
  return String(version || "0").split(".").map((part) => parseInt(part, 10) || 0);
}

function isNewer(version, than) {
  const [a, b] = [versionParts(version), versionParts(than)];
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0);
  }
  return false;
}

// Lists the persons that own at least one medication, for the editor and
// for matching the "person" option of the card.
function discoverPersons(hass) {
  const persons = new Map();
  for (const state of Object.values(hass?.states || {})) {
    const attrs = state.attributes || {};
    if (attrs.tracker_domain !== DOMAIN || !attrs.person_id) continue;
    persons.set(attrs.person_id, {
      id: attrs.person_id,
      name: attrs.person_name || attrs.person_id,
      entity_id: attrs.person_entity_id || null,
    });
  }
  return [...persons.values()].sort((a, b) => a.name.localeCompare(b.name));
}

class MedicationMonitoringCard extends HTMLElement {
  constructor() {
    super();
    this._ensureState();
  }

  // State lives here instead of the constructor, because an older copy of
  // this card may already have created elements whose class is upgraded in
  // place (see installElement) and whose constructor never ran this code.
  _ensureState() {
    if (this._state === CARD_VERSION) return;
    this._state = CARD_VERSION;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._config = { show_as_needed: true, ...(this._config || {}) };
    this._medications = [];
    this._language = DEFAULT_LANGUAGE;
    this._index = null;
    this._indexKey = null;
    this._indexEntities = null;
    this._renderKey = null;
    this._notified = new Set();
    this._listening = false;
  }

  setConfig(config) {
    this._ensureState();
    this._config = { show_as_needed: true, ...(config || {}) };
    this._renderKey = null;
    if (this._hass) this.hass = this._hass;
  }

  set hass(hass) {
    this._ensureState();
    this._hass = hass;
    this._language = resolveLanguage(hass);
    this._buildMedications();
    this._renderIfChanged();
  }

  get hass() {
    return this._hass;
  }

  _t(key, params) {
    return translate(this._language, key, params);
  }

  // ------------------------------------------------------------------
  // Discovery
  // ------------------------------------------------------------------

  // Scanning every state is the expensive part, so the entity index is only
  // rebuilt when entities are added or removed; normal state changes just
  // re-read the already known entity ids.
  _entityIndex() {
    const states = this._hass.states;
    const key = Object.keys(states).length;
    if (this._index && this._indexKey === key && this._indexEntities === this._hass.entities) {
      return this._index;
    }

    // Group the entities of each medication by their shared attributes and,
    // for entities created before those attributes existed, by device.
    const byDevice = {};
    for (const [eid, state] of Object.entries(states)) {
      const attrs = state.attributes || {};
      if (attrs.tracker_domain !== DOMAIN || !attrs.tracker_entry_id || !attrs.medication_id) continue;
      (byDevice[`med:${attrs.tracker_entry_id}:${attrs.medication_id}`] ??= []).push(eid);
    }
    for (const [eid, ent] of Object.entries(this._hass.entities || {})) {
      if (ent?.device_id) (byDevice[ent.device_id] ??= []).push(eid);
    }

    const primary = (role) => Object.entries(states)
      .filter(([id, state]) => id.startsWith("sensor.") &&
        state.attributes?.tracker_domain === DOMAIN &&
        (state.attributes.medication_role
          ? state.attributes.medication_role === role
          : new RegExp(`_${role}(?:_\\d+)?$`).test(id)))
      .map(([id]) => id);

    this._index = {
      byDevice,
      scheduled: primary("next_dose"),
      asNeeded: primary("next_available"),
    };
    this._indexKey = key;
    this._indexEntities = this._hass.entities;
    return this._index;
  }

  // Finds a sibling entity of the same medication. Prefers the role
  // attribute, then the entity id suffix, then the "<base>_<suffix>" guess
  // that older frontends without hass.entities need.
  _findEntityId(base, domain, suffix, deviceEntityIds) {
    const states = this._hass.states;
    if (deviceEntityIds) {
      const role = domain === "number" && suffix === "stock" ? "stock_number" : suffix;
      const identified = deviceEntityIds.find(
        (eid) => eid.startsWith(`${domain}.`) && states[eid]?.attributes?.medication_role === role
      );
      if (identified) return identified;
      const match = deviceEntityIds.find(
        (eid) => eid.startsWith(`${domain}.`) && eid.replace(/_\d+$/, "").endsWith(`_${suffix}`)
      );
      if (match) return match;
    }
    const guessed = `${domain}.${base}_${suffix}`;
    return states[guessed] ? guessed : null;
  }

  _buildMed(entityId, medType) {
    const states = this._hass.states;
    const state = states[entityId];
    const attrs = state.attributes || {};
    const suffix = medType === "as_needed" ? /_next_available(?:_\d+)?$/ : /_next_dose(?:_\d+)?$/;
    const base = entityId.replace("sensor.", "").replace(suffix, "");
    const registryEntry = this._hass.entities?.[entityId];
    const { byDevice } = this._entityIndex();
    const deviceEntityIds = byDevice[`med:${attrs.tracker_entry_id}:${attrs.medication_id}`] ||
      (registryEntry && byDevice[registryEntry.device_id]);
    const device = registryEntry && this._hass.devices?.[registryEntry.device_id];
    const name = attrs.medication_name || device?.name_by_user || device?.name ||
      attrs.friendly_name?.replace(/\s*(?:Next Dose|Nächste Einnahme|Next Available|Nächste mögliche Einnahme)$/i, "") ||
      base;

    const get = (domain, role) => {
      const eid = this._findEntityId(base, domain, role, deviceEntityIds);
      return eid ? states[eid] : null;
    };

    const med = {
      id: attrs.medication_id || base,
      name,
      base,
      med_type: medType,
      dose: attrs.dose || "",
      priority: attrs.medication_priority || "normal",
      person_id: attrs.person_id || null,
      person_name: attrs.person_name || null,
      person_entity_id: attrs.person_entity_id || null,
      caregivers: !!attrs.caregivers_configured,
      last_taken: get("sensor", "last_taken"),
      streak: get("sensor", "streak"),
      taken_today: get("sensor", "taken_today"),
      stock: get("sensor", "stock"),
      low_stock: get("binary_sensor", "low_stock"),
      stock_number: get("number", "stock"),
      btn_taken: get("button", "mark_taken"),
      btn_skipped: get("button", "mark_skipped"),
    };
    if (medType === "as_needed") {
      med.next_available = state;
      med.available = get("binary_sensor", "available");
    } else {
      med.next_dose = state;
      med.overdue = get("binary_sensor", "overdue");
      med.due_soon = get("binary_sensor", "due_soon");
    }
    med.state = this._doseState(med);
    return med;
  }

  // One word for where a medication stands, used for color, icon and order.
  _doseState(med) {
    if (med.med_type === "as_needed") {
      if (med.available?.state !== "off") return "available";
      return parseDate(med.next_available?.state) ? "waiting" : "limit";
    }
    const attrs = med.next_dose?.attributes || {};
    if (med.overdue?.state === "on") return "overdue";
    if (attrs.open_slot) return "take_now";
    if (med.due_soon?.state === "on") return "due_soon";
    const scheduled = Number(med.taken_today?.attributes?.doses_scheduled_today);
    if (scheduled > 0 && Number(med.taken_today?.state) >= scheduled) return "done";
    return "upcoming";
  }

  _matchesPerson(med) {
    const wanted = String(this._config.person || "").trim().toLowerCase();
    if (!wanted) return true;
    return [med.person_id, med.person_entity_id, med.person_name]
      .some((value) => value && String(value).toLowerCase() === wanted);
  }

  _buildMedications() {
    if (!this._hass?.states) return;
    const index = this._entityIndex();
    const states = this._hass.states;
    const meds = [
      ...index.scheduled.filter((id) => states[id]).map((id) => this._buildMed(id, "scheduled")),
      ...(this._config.show_as_needed === false ? [] :
        index.asNeeded.filter((id) => states[id]).map((id) => this._buildMed(id, "as_needed"))),
    ];
    const nextTime = (med) => parseDate((med.next_dose || med.next_available)?.state)?.getTime() ?? Infinity;
    this._medications = meds
      .filter((med) => this._matchesPerson(med))
      .sort((a, b) => STATES[a.state].rank - STATES[b.state].rank ||
        nextTime(a) - nextTime(b) || a.name.localeCompare(b.name));
  }

  // ------------------------------------------------------------------
  // Formatting
  // ------------------------------------------------------------------

  _clock(date) {
    return date.toLocaleTimeString(this._language, { hour: "2-digit", minute: "2-digit" });
  }

  // "08:00", "tomorrow 08:00", "Mon 08:00" or a countdown when it is close.
  _formatWhen(value, { relative = true } = {}) {
    const date = parseDate(value);
    if (!date) return "—";
    const minutes = minutesUntil(date);
    if (relative && minutes > 0 && minutes < 60) return this._t("time_in_minutes", { minutes });
    if (relative && minutes <= 0 && minutes > -60) {
      return minutes === 0 ? this._t("time_now") : this._t("time_minutes_ago", { minutes: -minutes });
    }
    const time = this._clock(date);
    const offset = dayOffset(date);
    if (offset === 0) return this._t("day_today", { time });
    if (offset === 1) return this._t("day_tomorrow", { time });
    if (offset === -1) return this._t("day_yesterday", { time });
    return date.toLocaleString(this._language, { weekday: "short", hour: "2-digit", minute: "2-digit" });
  }

  _formatCountdown(value) {
    const date = parseDate(value);
    if (!date) return "—";
    const diff = minutesUntil(date);
    if (diff <= 0) return this._t("time_now");
    if (diff < 60) return this._t("time_in_minutes", { minutes: diff });
    if (diff >= 24 * 60) return this._formatWhen(value, { relative: false });
    const hours = Math.floor(diff / 60);
    const minutes = diff % 60;
    return minutes > 0
      ? this._t("time_in_hours_minutes", { hours, minutes })
      : this._t("time_in_hours", { hours });
  }

  _days(count) {
    return this._t(count === 1 ? "streak_days_one" : "streak_days_other", { count });
  }

  // ------------------------------------------------------------------
  // Rendering
  // ------------------------------------------------------------------

  // Re-rendering on every Home Assistant state change would rebuild the
  // card for unrelated entities. Only render when one of our entities, the
  // language or the minute (for relative times) changed.
  _renderIfChanged() {
    const minute = Math.floor(Date.now() / 60000);
    const parts = [this._language, minute, JSON.stringify(this._config), [...this._notified].join()];
    for (const med of this._medications) {
      for (const value of Object.values(med)) {
        if (value && typeof value === "object" && value.entity_id) {
          parts.push(value.entity_id, value.last_updated ?? value.state);
        }
      }
    }
    const key = parts.join("|");
    if (key === this._renderKey) return;
    this._renderKey = key;
    this._render();
  }

  _chip(text, { tone = "", title = "", icon = "" } = {}) {
    const iconMarkup = icon ? `<ha-icon icon="${icon}"></ha-icon>` : "";
    const titleMarkup = title ? ` title="${escapeHtml(title)}"` : "";
    return `<span class="chip ${tone}"${titleMarkup}>${iconMarkup}${escapeHtml(text)}</span>`;
  }

  _button(cls, text, data, { icon = "", disabled = false, title = "" } = {}) {
    const attrs = Object.entries(data)
      .map(([key, value]) => `data-${key}="${escapeHtml(value)}"`).join(" ");
    const label = icon && !text ? ` aria-label="${escapeHtml(title)}"` : "";
    return `<button class="btn ${cls}" ${attrs}${label}${title ? ` title="${escapeHtml(title)}"` : ""}${disabled ? " disabled" : ""}>` +
      `${icon ? `<ha-icon icon="${icon}"></ha-icon>` : ""}${text ? `<span>${escapeHtml(text)}</span>` : ""}</button>`;
  }

  // The headline under the name: what to do and until when.
  _statusLine(med) {
    const attrs = med.next_dose?.attributes || {};
    const parts = [];
    switch (med.state) {
      case "overdue":
      case "take_now":
        parts.push(this._t(`state_${med.state}`));
        if (attrs.window_ends_at) parts.push(this._t("detail_window", { when: this._formatCountdown(attrs.window_ends_at) }));
        break;
      case "due_soon":
        parts.push(this._t("state_due_soon", { when: this._formatCountdown(med.next_dose?.state) }));
        break;
      case "done":
        parts.push(this._t("state_done"));
        if (parseDate(med.last_taken?.state)) parts.push(this._t("detail_taken", { when: this._formatWhen(med.last_taken.state) }));
        break;
      case "upcoming":
        parts.push(parseDate(med.next_dose?.state)
          ? this._t("state_next", { when: this._formatWhen(med.next_dose.state) })
          : this._t("state_no_dose"));
        break;
      case "available":
        parts.push(this._t("state_available"));
        if (parseDate(med.last_taken?.state)) parts.push(this._t("detail_last", { when: this._formatWhen(med.last_taken.state) }));
        break;
      case "waiting":
        parts.push(this._t("state_available_again", { when: this._formatWhen(med.next_available.state) }));
        break;
      default:
        parts.push(this._t("state_limit_reached"));
    }
    return parts.join(" · ");
  }

  _chips(med) {
    const chips = [];
    const taken = Number(med.taken_today?.state);
    if (Number.isFinite(taken)) {
      const total = Number(med.taken_today.attributes?.doses_scheduled_today);
      chips.push(med.med_type === "scheduled" && total > 0
        ? this._chip(this._t("chip_today", { taken, total }), { icon: "mdi:pill", tone: taken >= total ? "success" : "" })
        : this._chip(this._t("chip_today_count", { taken }), { icon: "mdi:pill" }));
    }
    const streak = Number(med.streak?.state);
    if (med.med_type === "scheduled" && Number.isFinite(streak)) {
      chips.push(this._chip(this._days(streak), {
        icon: streak >= 7 ? "mdi:fire" : "mdi:calendar-check", tone: streak >= 7 ? "streak" : "",
        title: this._t("hint_streak"),
      }));
      const adherence = med.streak.attributes?.adherence_percent;
      if (adherence != null) chips.push(this._chip(this._t("chip_adherence", { percent: adherence }), { title: this._t("hint_adherence") }));
    }
    if (med.stock_number && isUsableState(med.stock?.state)) {
      const low = med.low_stock?.state === "on";
      chips.push(this._chip(this._t(low ? "chip_stock_low" : "chip_stock", { count: med.stock.state }), {
        icon: "mdi:package-variant", tone: low ? "warning" : "",
      }));
    }
    return chips.join("");
  }

  // True when pressing "taken" applies to a scheduled dose: one is open,
  // or the next one is close enough to be taken early.
  _isDue(med) {
    if (["overdue", "take_now", "due_soon"].includes(med.state)) return true;
    const next = med.state === "upcoming" && parseDate(med.next_dose?.state);
    return !!next && minutesUntil(next) <= EARLY_DOSE_MINUTES;
  }

  // Taking a dose is only the main action when one is due. Otherwise it
  // records an extra dose, so it shrinks to an icon and asks first.
  // Returns the button markup and whether all of it are icon buttons.
  _actions(med) {
    const buttons = [];
    let iconsOnly = true;
    const add = (cls, text, data, options) => {
      if (text) iconsOnly = false;
      buttons.push(this._button(cls, text, data, options));
    };
    const due = this._isDue(med);

    if (med.btn_taken) {
      const press = med.btn_taken.entity_id;
      if (med.med_type === "as_needed") {
        add("primary", this._t("action_take"), { press }, { icon: "mdi:check", disabled: med.state !== "available" });
      } else if (due) {
        add("primary", this._t("action_take"), { press }, { icon: "mdi:check" });
      } else {
        add("icon", "", { press, confirm: this._t("confirm_extra", { name: med.name }) },
          { icon: "mdi:plus", title: this._t("action_extra") });
      }
    }
    if (med.btn_skipped && med.med_type === "scheduled" && due) {
      add("secondary", this._t("action_skip"), { press: med.btn_skipped.entity_id }, { icon: "mdi:debug-step-over" });
    }
    if (med.state === "overdue" && med.caregivers) {
      const notified = this._notified.has(med.id);
      add("alert", this._t(notified ? "notified_family" : "action_notify_family"), { notify: med.id },
        { icon: notified ? "mdi:check" : "mdi:account-alert", disabled: notified });
    }
    if (med.stock_number && isUsableState(med.stock?.state)) {
      add("icon", "", { "more-info": med.stock_number.entity_id },
        { icon: "mdi:package-variant-plus", title: this._t("action_top_up") });
    }
    return { markup: buttons.join(""), iconsOnly };
  }

  _renderMed(med, showPerson) {
    const look = STATES[med.state];
    const tags = [];
    if (med.priority === "critical") tags.push(`<span class="tag critical">${escapeHtml(this._t("priority_critical"))}</span>`);
    if (med.priority === "important") tags.push(`<span class="tag important">${escapeHtml(this._t("priority_important"))}</span>`);
    if (med.med_type === "as_needed") tags.push(`<span class="tag">${escapeHtml(this._t("as_needed_tag"))}</span>`);
    const person = showPerson && med.person_name ? `<span class="sub">${escapeHtml(med.person_name)}</span>` : "";
    const dose = med.dose ? `<span class="sub">${escapeHtml(med.dose)}</span>` : "";
    const actions = this._actions(med);
    return `
      <div class="med ${look.tone}">
        <div class="med-icon"><ha-icon icon="${look.icon}"></ha-icon></div>
        <div class="med-body">
          <div class="med-title"><span class="name">${escapeHtml(med.name)}</span>${dose}${person}${tags.join("")}</div>
          <div class="med-status">${escapeHtml(this._statusLine(med))}</div>
          <div class="chips">${this._chips(med)}</div>
        </div>
        <div class="med-actions${actions.iconsOnly ? " icons" : ""}">${actions.markup}</div>
      </div>`;
  }

  // Doses taken today across all listed medications, plus anything open.
  _renderSummary() {
    const scheduled = this._medications.filter((med) => med.med_type === "scheduled");
    if (scheduled.length === 0) return "";
    let taken = 0;
    let total = 0;
    for (const med of scheduled) {
      const planned = Number(med.taken_today?.attributes?.doses_scheduled_today);
      if (!(planned > 0)) continue;
      total += planned;
      taken += Math.min(planned, Number(med.taken_today.state) || 0);
    }
    const open = scheduled.filter((med) => ["overdue", "take_now"].includes(med.state)).length;
    const stats = [];
    if (total > 0) stats.push(this._stat(this._t("summary_today"), `${taken}/${total}`));
    stats.push(this._stat(this._t("summary_open"), String(open), open ? "warning" : ""));
    if (this._config.person) {
      const streaks = scheduled.map((med) => Number(med.streak?.state)).filter(Number.isFinite);
      if (streaks.length) stats.push(this._stat(this._t("summary_streak"), this._days(Math.min(...streaks))));
    }
    const progress = total > 0
      ? `<div class="progress"><div style="width:${Math.round((taken / total) * 100)}%"></div></div>` : "";
    return `<div class="summary"><div class="summary-stats">${stats.join("")}</div>${progress}</div>`;
  }

  _stat(label, value, tone = "") {
    return `<div class="stat"><span class="stat-value ${tone}">${escapeHtml(value)}</span><span class="stat-label">${escapeHtml(label)}</span></div>`;
  }

  // Without a person filter and with more than one person, the list is split
  // into one section per person so a household can find their own doses.
  // The person with the most urgent dose comes first.
  _renderList() {
    if (this._medications.length === 0) return this._renderEmpty();
    const groups = new Map();
    for (const med of this._medications) {
      const key = med.person_id || "";
      if (!groups.has(key)) groups.set(key, { name: med.person_name || this._t("unassigned"), meds: [] });
      groups.get(key).meds.push(med);
    }
    if (this._config.person || groups.size < 2) {
      return this._medications.map((med) => this._renderMed(med, !this._config.person)).join("");
    }
    // Medications are already sorted, so a group's first one is its most urgent.
    const urgency = (group) => STATES[group.meds[0].state].rank;
    return [...groups.entries()]
      .sort(([a, x], [b, y]) => urgency(x) - urgency(y) || (a === "") - (b === "") || x.name.localeCompare(y.name))
      .map(([, group]) => `
        <div class="group-title">${escapeHtml(group.name)}</div>
        ${group.meds.map((med) => this._renderMed(med, false)).join("")}`)
      .join("");
  }

  _renderEmpty() {
    const person = this._config.person;
    const title = person ? this._t("empty_person", { person: this._personLabel() }) : this._t("empty_title");
    return `<div class="empty"><ha-icon icon="mdi:pill-off"></ha-icon><div>${escapeHtml(title)}</div><div>${escapeHtml(this._t("empty_hint"))}</div></div>`;
  }

  _personLabel() {
    const wanted = String(this._config.person || "").toLowerCase();
    const person = discoverPersons(this._hass).find((p) =>
      [p.id, p.entity_id, p.name].some((value) => value && value.toLowerCase() === wanted));
    return person?.name || this._config.person;
  }

  _render() {
    if (!this.shadowRoot) return;
    const title = this._config.title || this._t("title");
    const subtitle = this._config.person ? `<span class="subtitle">${escapeHtml(this._personLabel())}</span>` : "";
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <ha-card>
        <div class="card">
          <div class="header"><ha-icon icon="mdi:pill-multiple"></ha-icon><span>${escapeHtml(title)}</span>${subtitle}</div>
          ${this._renderSummary()}
          <div class="list">${this._renderList()}</div>
        </div>
      </ha-card>`;
    this._listenOnce();
  }

  // One delegated listener survives re-renders, so buttons need no wiring.
  _listenOnce() {
    if (this._listening || typeof this.shadowRoot.addEventListener !== "function") return;
    this._listening = true;
    this.shadowRoot.addEventListener("click", (event) => {
      const button = event.target?.closest?.("button[data-press], button[data-more-info], button[data-notify]");
      if (!button || button.disabled || !this._hass) return;
      const { press, moreInfo, notify, confirm } = button.dataset;
      if (confirm && !window.confirm(confirm)) return;
      if (press) this._hass.callService("button", "press", { entity_id: press });
      if (moreInfo) this._openMoreInfo(moreInfo);
      if (notify) this._notifyFamily(notify);
    });
  }

  async _notifyFamily(medicationId) {
    this._notified.add(medicationId);
    this._renderIfChanged();
    try {
      await this._hass.callService(DOMAIN, "notify_caregivers", { medication_id: medicationId });
    } catch (err) {
      this._notified.delete(medicationId);
      this._renderIfChanged();
      console.error("[medication-monitoring-card] notifying caregivers failed", err);
    }
  }

  _openMoreInfo(entityId) {
    // Home Assistant's own more-info dialog already has +/- controls for
    // topping up or correcting the stock number entity.
    this.dispatchEvent(new CustomEvent("hass-more-info", {
      bubbles: true,
      composed: true,
      detail: { entityId },
    }));
  }

  getCardSize() {
    return 2 + this._medications.length * 2;
  }

  static getConfigElement() {
    return document.createElement(EDITOR_TAG);
  }

  static getStubConfig() {
    return { show_as_needed: true };
  }
}

// Minimal visual editor: pick a title, a person and whether to list
// as-needed medications. Uses Home Assistant's own ha-form element.
class MedicationMonitoringCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...(config || {}) };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    const language = resolveLanguage(this._hass);
    const t = (key) => translate(language, key);
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (field) => t(`editor_${field.name}`);
      this._form.addEventListener("value-changed", (event) => {
        const config = { ...this._config, ...event.detail.value };
        if (!config.person) delete config.person;
        if (!config.title) delete config.title;
        this._config = config;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    const options = [
      { value: "", label: t("editor_everyone") },
      ...discoverPersons(this._hass).map((person) => ({ value: person.entity_id || person.name, label: person.name })),
    ];
    this._form.hass = this._hass;
    this._form.data = { show_as_needed: true, ...this._config };
    this._form.schema = [
      { name: "title", selector: { text: {} } },
      { name: "person", selector: { select: { options, mode: "dropdown" } } },
      { name: "show_as_needed", selector: { boolean: {} } },
    ];
  }
}

const STYLE = `
  :host { display: block; }
  .card { padding: 16px; container-type: inline-size; }
  .header { display: flex; align-items: center; gap: 8px; font-size: 18px; font-weight: 500; color: var(--primary-text-color); margin-bottom: 12px; }
  .header ha-icon { color: var(--primary-color); --mdc-icon-size: 22px; }
  .subtitle { font-size: 14px; font-weight: 400; color: var(--secondary-text-color); }
  .subtitle::before { content: "· "; }

  .summary { margin-bottom: 12px; padding: 10px 12px; border-radius: 12px; background: var(--secondary-background-color, rgba(127,127,127,0.08)); }
  .summary-stats { display: flex; gap: 24px; flex-wrap: wrap; }
  .stat { display: flex; flex-direction: column; }
  .stat-value { font-size: 18px; font-weight: 600; color: var(--primary-text-color); }
  .stat-value.warning { color: var(--warning-color, #ffa600); }
  .stat-label { font-size: 12px; color: var(--secondary-text-color); }
  .progress { height: 6px; margin-top: 8px; border-radius: 3px; background: var(--divider-color, rgba(127,127,127,0.25)); overflow: hidden; }
  .progress div { height: 100%; border-radius: 3px; background: var(--success-color, #43a047); transition: width 0.3s; }

  .list { display: flex; flex-direction: column; gap: 8px; }
  .group-title { margin: 8px 0 0; font-size: 13px; font-weight: 600; letter-spacing: 0.02em; color: var(--secondary-text-color); }
  .group-title:first-child { margin-top: 0; }

  .med { --tone: var(--secondary-text-color); display: flex; flex-wrap: wrap; align-items: flex-start; gap: 10px 12px; padding: 12px; border-radius: 12px; border: 1px solid var(--divider-color, rgba(127,127,127,0.25)); }
  .med.error { --tone: var(--error-color, #db4437); border-color: var(--tone); background: color-mix(in srgb, var(--tone) 8%, transparent); }
  .med.warning { --tone: var(--warning-color, #ffa600); border-color: var(--tone); background: color-mix(in srgb, var(--tone) 8%, transparent); }
  .med.success { --tone: var(--success-color, #43a047); }
  .med-icon { flex: 0 0 auto; display: flex; align-items: center; justify-content: center; width: 40px; height: 40px; border-radius: 50%; color: var(--tone); background: color-mix(in srgb, var(--tone) 15%, transparent); }
  .med-body { flex: 1 1 0; min-width: 0; }
  .med-title { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 8px; }
  .name { font-size: 16px; font-weight: 500; color: var(--primary-text-color); }
  .sub { font-size: 13px; color: var(--secondary-text-color); }
  .tag { align-self: center; font-size: 11px; line-height: 16px; padding: 0 6px; border-radius: 8px; color: var(--secondary-text-color); border: 1px solid var(--divider-color); }
  .tag.critical { color: #fff; border-color: transparent; background: var(--error-color, #db4437); }
  .tag.important { color: #fff; border-color: transparent; background: var(--warning-color, #ffa600); }
  .med-status { margin-top: 2px; font-size: 14px; color: var(--tone); }
  .med.neutral .med-status { color: var(--secondary-text-color); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .chips:empty { display: none; }
  .chip { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; line-height: 20px; padding: 0 8px; border-radius: 10px; color: var(--secondary-text-color); background: var(--secondary-background-color, rgba(127,127,127,0.1)); }
  .chip ha-icon { --mdc-icon-size: 14px; }
  .chip.success { color: var(--success-color, #43a047); }
  .chip.warning { color: var(--warning-color, #ffa600); }
  .chip.streak { color: #ff7043; }

  .med-actions { flex: 1 1 100%; display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
  .med-actions:empty { display: none; }
  .med-actions.icons { flex: 0 0 auto; align-self: center; }
  @container (min-width: 520px) {
    .med { flex-wrap: nowrap; align-items: center; }
    .med-actions { flex: 0 0 auto; flex-wrap: nowrap; }
  }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; flex: 1 1 auto; min-height: 40px; padding: 0 14px; border-radius: 20px; border: 1px solid transparent; font: inherit; font-size: 14px; font-weight: 500; cursor: pointer; white-space: nowrap; }
  .btn ha-icon { --mdc-icon-size: 18px; }
  .btn:active { opacity: 0.7; }
  .btn.primary { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
  .btn.secondary { background: transparent; color: var(--primary-text-color); border-color: var(--divider-color, rgba(127,127,127,0.4)); }
  .btn.alert { background: var(--error-color, #db4437); color: #fff; }
  .btn.icon { flex: 0 0 40px; padding: 0; background: transparent; color: var(--secondary-text-color); border-color: var(--divider-color, rgba(127,127,127,0.4)); }
  .btn:disabled { opacity: 0.5; cursor: not-allowed; }
  .empty { display: flex; flex-direction: column; align-items: center; gap: 4px; text-align: center; color: var(--secondary-text-color); padding: 24px; font-size: 14px; }
  .empty ha-icon { --mdc-icon-size: 36px; opacity: 0.6; }
`;

// The card can be loaded more than once: by the integration, and by an old
// dashboard resource from before the card was bundled. Custom elements cannot
// be redefined, so when an older copy got there first, its class is upgraded
// in place with this version's behaviour. Whichever order the files load in,
// the newest card is the one people see.
function installElement(tag, implementation) {
  const existing = customElements.get(tag);
  if (!existing) {
    customElements.define(tag, class extends implementation {});
    customElements.get(tag)[VERSION_KEY] = CARD_VERSION;
    return;
  }
  if (!isNewer(CARD_VERSION, existing[VERSION_KEY])) return;
  for (const source of [implementation.prototype, implementation]) {
    const target = source === implementation ? existing : existing.prototype;
    for (const name of Object.getOwnPropertyNames(source)) {
      if (["constructor", "prototype", "length", "name"].includes(name)) continue;
      Object.defineProperty(target, name, Object.getOwnPropertyDescriptor(source, name));
    }
  }
  existing[VERSION_KEY] = CARD_VERSION;
  console.info(`[medication-monitoring-card] upgraded an older <${tag}> to ${CARD_VERSION}`);
}

installElement(CARD_TAG, MedicationMonitoringCard);
installElement(LEGACY_CARD_TAG, MedicationMonitoringCard);
installElement(EDITOR_TAG, MedicationMonitoringCardEditor);

window.customCards = (window.customCards || []).filter((card) => card.type !== CARD_TAG);
window.customCards.push({
  type: CARD_TAG,
  name: "Medication Monitoring",
  description: "Medications per person with dose status, streak and quick actions.",
  preview: true,
});
