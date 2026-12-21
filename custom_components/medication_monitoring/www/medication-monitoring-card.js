console.info("[medication-monitoring-card] script loaded");

const DOMAIN = "medication_monitoring";
const DEFAULT_LANGUAGE = "en";

// UI strings per language. Add a new language by copying the "en" block.
// Placeholders in {curly} braces are filled in by MedicationMonitoringCard._t().
const TRANSLATIONS = {
  en: {
    title: "Medications",
    empty_title: "No medications found.",
    empty_hint: "Add medications via the integration settings.",
    empty_person: "No medications for {person}.",
    as_needed_tag: "As-needed",
    priority_important: "Important",
    priority_critical: "Life-critical",
    status_on_track: "On track",
    status_take_now: "Take now",
    status_overdue: "Overdue",
    status_due_soon: "Due soon",
    status_low_stock: "Low stock",
    status_available_now: "Available now",
    status_limit_reached: "Limit reached",
    status_available_in: "Available {when}",
    availability_take_when_needed: "Take when needed",
    availability_daily_limit: "Daily limit reached",
    availability_next: "Next available {when}",
    window_closes: "Dose window closes {when}",
    label_next_dose: "Next dose",
    label_last_taken: "Last taken",
    label_streak: "Streak",
    label_adherence: "Last 30 days",
    label_taken_today: "Taken today",
    label_availability: "Availability",
    label_stock: "Stock",
    summary_streak: "Shortest streak",
    summary_open: "Open doses",
    streak_days_one: "{count} day",
    streak_days_other: "{count} days",
    action_mark_taken: "Mark taken",
    action_skip: "Skip dose",
    action_top_up: "Top up stock",
    action_notify_family: "Notify family",
    notified_family: "Family notified",
    time_in_minutes: "in {minutes} min",
    time_in_hours: "in {hours} h",
    time_in_hours_minutes: "in {hours} h {minutes} min",
    time_minutes_ago: "{minutes} min ago",
    time_now: "now",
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
    as_needed_tag: "Bei Bedarf",
    priority_important: "Wichtig",
    priority_critical: "Lebenswichtig",
    status_on_track: "Im Plan",
    status_take_now: "Jetzt einnehmen",
    status_overdue: "Überfällig",
    status_due_soon: "Bald fällig",
    status_low_stock: "Vorrat niedrig",
    status_available_now: "Jetzt verfügbar",
    status_limit_reached: "Limit erreicht",
    status_available_in: "Verfügbar {when}",
    availability_take_when_needed: "Bei Bedarf einnehmen",
    availability_daily_limit: "Tageslimit erreicht",
    availability_next: "Nächste Einnahme möglich {when}",
    window_closes: "Einnahmefenster schließt {when}",
    label_next_dose: "Nächste Einnahme",
    label_last_taken: "Zuletzt eingenommen",
    label_streak: "Serie",
    label_adherence: "Letzte 30 Tage",
    label_taken_today: "Heute eingenommen",
    label_availability: "Verfügbarkeit",
    label_stock: "Vorrat",
    summary_streak: "Kürzeste Serie",
    summary_open: "Offene Dosen",
    streak_days_one: "{count} Tag",
    streak_days_other: "{count} Tage",
    action_mark_taken: "Als eingenommen markieren",
    action_skip: "Überspringen",
    action_top_up: "Vorrat auffüllen",
    action_notify_family: "Angehörige benachrichtigen",
    notified_family: "Angehörige benachrichtigt",
    time_in_minutes: "in {minutes} Min.",
    time_in_hours: "in {hours} Std.",
    time_in_hours_minutes: "in {hours} Std. {minutes} Min.",
    time_minutes_ago: "vor {minutes} Min.",
    time_now: "jetzt",
    editor_title: "Titel",
    editor_person: "Medikamente anzeigen von",
    editor_everyone: "Allen",
    editor_show_as_needed: "Bedarfsmedikamente anzeigen",
  },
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
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._medications = [];
    this._hass = null;
    this._language = DEFAULT_LANGUAGE;
    this._index = null;
    this._indexKey = null;
    this._indexEntities = null;
    this._renderKey = null;
    this._notified = new Set();
    this._listening = false;
  }

  setConfig(config) {
    this._config = { show_as_needed: true, ...(config || {}) };
    this._renderKey = null;
    if (this._hass) this.hass = this._hass;
  }

  set hass(hass) {
    this._hass = hass;
    this._language = resolveLanguage(hass);
    this._buildMedications();
    this._renderIfChanged();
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
      return { ...med, next_available: state, available: get("binary_sensor", "available") };
    }
    return {
      ...med,
      next_dose: state,
      overdue: get("binary_sensor", "overdue"),
      due_soon: get("binary_sensor", "due_soon"),
    };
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
    this._medications = meds.filter((med) => this._matchesPerson(med));
  }

  // ------------------------------------------------------------------
  // Formatting
  // ------------------------------------------------------------------

  _formatClock(date) {
    const sameDay = date.toDateString() === new Date().toDateString();
    const options = sameDay
      ? { hour: "2-digit", minute: "2-digit" }
      : { weekday: "short", hour: "2-digit", minute: "2-digit" };
    return date.toLocaleString(this._language, options);
  }

  _formatRelative(isoStr) {
    if (!isUsableState(isoStr)) return "—";
    const date = new Date(isoStr);
    if (isNaN(date)) return "—";
    const diffMin = Math.round((date - new Date()) / 60000);
    if (diffMin > 0 && diffMin < 120) return this._t("time_in_minutes", { minutes: diffMin });
    if (diffMin <= 0 && diffMin > -120) return this._t("time_minutes_ago", { minutes: Math.abs(diffMin) });
    return this._formatClock(date);
  }

  _formatCountdown(isoStr) {
    if (!isUsableState(isoStr)) return "—";
    const date = new Date(isoStr);
    if (isNaN(date)) return "—";
    const diffMin = Math.round((date - new Date()) / 60000);
    if (diffMin <= 0) return this._t("time_now");
    if (diffMin < 60) return this._t("time_in_minutes", { minutes: diffMin });
    if (diffMin >= 24 * 60) return this._formatClock(date);
    const hours = Math.floor(diffMin / 60);
    const minutes = diffMin % 60;
    return minutes > 0
      ? this._t("time_in_hours_minutes", { hours, minutes })
      : this._t("time_in_hours", { hours });
  }

  _streakText(med) {
    const count = Number(med.streak?.state);
    if (!Number.isFinite(count)) return "—";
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

  _badge(cls, text) {
    return `<span class="status-badge ${cls}">${escapeHtml(text)}</span>`;
  }

  _stat(label, value, extraClass = "") {
    return `
      <div class="stat">
        <span class="stat-label">${escapeHtml(label)}</span>
        <span class="stat-value ${extraClass}">${escapeHtml(value)}</span>
      </div>`;
  }

  _action(cls, text, data, disabled = false) {
    const attrs = Object.entries(data)
      .map(([key, value]) => `data-${key}="${escapeHtml(value)}"`).join(" ");
    return `<button class="btn ${cls}${disabled ? " btn-disabled" : ""}" ${attrs}${disabled ? " disabled" : ""}>${escapeHtml(text)}</button>`;
  }

  _hasStock(med) {
    return !!(med.stock_number && isUsableState(med.stock?.state));
  }

  _renderHeader(med, statusBadge) {
    const tags = [];
    if (med.med_type === "as_needed") tags.push(`<span class="tag">${escapeHtml(this._t("as_needed_tag"))}</span>`);
    if (med.priority === "critical") tags.push(this._badge("badge-critical", this._t("priority_critical")));
    if (med.priority === "important") tags.push(this._badge("badge-important", this._t("priority_important")));
    const person = !this._config.person && med.person_name
      ? `<span class="person">${escapeHtml(med.person_name)}</span>` : "";
    const dose = med.dose ? `<span class="dose">${escapeHtml(med.dose)}</span>` : "";
    return `
      <div class="med-name">
        <span class="name">${escapeHtml(med.name)}</span>${dose}${person}
        ${tags.join("")}
        <span class="spacer"></span>${statusBadge}
      </div>`;
  }

  _renderStock(med) {
    if (!this._hasStock(med)) return "";
    const isLow = med.low_stock?.state === "on";
    return this._stat(this._t("label_stock"), `${med.stock.state}${isLow ? " ⚠️" : ""}`, isLow ? "stat-warning" : "");
  }

  _renderCommonActions(med, takenDisabled = false) {
    const actions = [];
    if (med.btn_taken) actions.push(this._action("btn-taken", this._t("action_mark_taken"), { press: med.btn_taken.entity_id }, takenDisabled));
    if (med.btn_skipped && med.med_type !== "as_needed") actions.push(this._action("btn-secondary", this._t("action_skip"), { press: med.btn_skipped.entity_id }));
    if (this._hasStock(med)) actions.push(this._action("btn-secondary btn-compact", this._t("action_top_up"), { "more-info": med.stock_number.entity_id }));
    return actions;
  }

  _renderScheduledMed(med) {
    const attrs = med.next_dose?.attributes || {};
    const isOverdue = med.overdue?.state === "on";
    const isOpen = !!attrs.open_slot;
    const isDueSoon = med.due_soon?.state === "on";
    const isLow = med.low_stock?.state === "on";

    let rowClass = "";
    let badge = this._badge("badge-ok", this._t("status_on_track"));
    if (isOverdue) {
      rowClass = "overdue";
      badge = this._badge("badge-error", this._t("status_overdue"));
    } else if (isOpen) {
      rowClass = "due";
      badge = this._badge("badge-warning", this._t("status_take_now"));
    } else if (isDueSoon) {
      rowClass = "due";
      badge = this._badge("badge-warning", this._t("status_due_soon"));
    } else if (isLow) {
      badge = this._badge("badge-warning", this._t("status_low_stock"));
    }

    const streakAttrs = med.streak?.attributes || {};
    const adherence = streakAttrs.adherence_percent;
    const window = isOpen && attrs.window_ends_at
      ? `<div class="window">${escapeHtml(this._t("window_closes", { when: this._formatCountdown(attrs.window_ends_at) }))}</div>`
      : "";

    const actions = this._renderCommonActions(med);
    if (isOverdue && med.caregivers) {
      const notified = this._notified.has(med.id);
      actions.push(this._action("btn-alert", this._t(notified ? "notified_family" : "action_notify_family"), { notify: med.id }, notified));
    }

    return `
      <div class="med-row ${rowClass}">
        ${this._renderHeader(med, badge)}
        ${window}
        <div class="streak">
          <span class="streak-icon">${Number(med.streak?.state) >= 7 ? "🔥" : "💊"}</span>
          <span class="streak-value">${escapeHtml(this._streakText(med))}</span>
          <span class="streak-label">${escapeHtml(this._t("label_streak"))}</span>
          ${adherence != null ? `<span class="adherence">${escapeHtml(this._t("label_adherence"))}: ${escapeHtml(adherence)} %</span>` : ""}
        </div>
        <div class="stats">
          ${this._stat(this._t("label_next_dose"), this._formatCountdown(med.next_dose?.state))}
          ${this._stat(this._t("label_last_taken"), this._formatRelative(med.last_taken?.state))}
          ${this._stat(this._t("label_taken_today"), med.taken_today?.state ?? "—")}
          ${this._renderStock(med)}
        </div>
        <div class="actions">${actions.join("")}</div>
      </div>`;
  }

  _renderAsNeededMed(med) {
    const isAvailable = med.available?.state === "on";
    const nextAvailableState = med.next_available?.state;
    const hasNext = isUsableState(nextAvailableState);

    let rowClass = "available";
    let badge = this._badge("badge-ok", this._t("status_available_now"));
    let availability = this._t("availability_take_when_needed");
    if (!isAvailable && hasNext) {
      rowClass = "due";
      badge = this._badge("badge-warning", this._t("status_available_in", { when: this._formatCountdown(nextAvailableState) }));
      availability = this._t("availability_next", { when: this._formatCountdown(nextAvailableState) });
    } else if (!isAvailable) {
      rowClass = "overdue";
      badge = this._badge("badge-error", this._t("status_limit_reached"));
      availability = this._t("availability_daily_limit");
    }

    return `
      <div class="med-row ${rowClass}">
        ${this._renderHeader(med, badge)}
        <div class="stats">
          ${this._stat(this._t("label_last_taken"), this._formatRelative(med.last_taken?.state))}
          ${this._stat(this._t("label_taken_today"), med.taken_today?.state ?? "—")}
          ${this._stat(this._t("label_availability"), availability)}
          ${this._renderStock(med)}
        </div>
        <div class="actions">${this._renderCommonActions(med, !isAvailable).join("")}</div>
      </div>`;
  }

  // Shown when the card is filtered to one person: how they are doing overall.
  _renderSummary() {
    const scheduled = this._medications.filter((med) => med.med_type === "scheduled");
    if (!this._config.person || scheduled.length === 0) return "";
    const streaks = scheduled.map((med) => Number(med.streak?.state)).filter(Number.isFinite);
    const shortest = streaks.length ? Math.min(...streaks) : null;
    const open = scheduled.filter((med) => med.next_dose?.attributes?.open_slot).length;
    return `
      <div class="summary">
        ${this._stat(this._t("summary_streak"), shortest == null ? "—"
          : this._t(shortest === 1 ? "streak_days_one" : "streak_days_other", { count: shortest }))}
        ${this._stat(this._t("summary_open"), open, open ? "stat-warning" : "")}
      </div>`;
  }

  _renderEmpty() {
    const person = this._config.person;
    const title = person ? this._t("empty_person", { person: this._personLabel() }) : this._t("empty_title");
    return `<div class="empty"><div>${escapeHtml(title)}</div><div>${escapeHtml(this._t("empty_hint"))}</div></div>`;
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
    const subtitle = this._config.person ? ` · ${this._personLabel()}` : "";
    const rows = this._medications.length === 0
      ? this._renderEmpty()
      : this._medications.map((med) => med.med_type === "as_needed"
        ? this._renderAsNeededMed(med)
        : this._renderScheduledMed(med)).join("");

    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <ha-card>
        <div class="card">
          <div class="card-header">💊 ${escapeHtml(title)}${escapeHtml(subtitle)}</div>
          ${this._renderSummary()}
          ${rows}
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
      const { press, moreInfo, notify } = button.dataset;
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
    return 1 + this._medications.length * 3;
  }

  static getConfigElement() {
    return document.createElement("medication-monitoring-card-editor");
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
  .card { padding: 16px; }
  .card-header { font-size: 16px; font-weight: 500; color: var(--primary-text-color); margin-bottom: 12px; }
  .summary { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 12px; margin-bottom: 12px; padding: 10px 12px; border-radius: 8px; background: var(--secondary-background-color, #f5f5f5); }
  .med-row { border: 1px solid var(--divider-color, #e0e0e0); border-radius: 8px; padding: 12px; margin-bottom: 10px; }
  .med-row:last-child { margin-bottom: 0; }
  .med-row.overdue { border-color: var(--error-color, #db4437); background: rgba(219,68,55,0.06); }
  .med-row.due { border-color: var(--warning-color, #ffa600); background: rgba(255,166,0,0.06); }
  .med-row.available { border-color: var(--success-color, #43a047); background: rgba(67,160,71,0.06); }
  .med-name { font-size: 15px; font-weight: 500; color: var(--primary-text-color); margin-bottom: 8px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .dose, .person { font-size: 12px; font-weight: 400; color: var(--secondary-text-color); }
  .person::before { content: "· "; }
  .spacer { flex: 1; }
  .tag { font-size: 10px; padding: 1px 6px; border-radius: 8px; color: var(--secondary-text-color); border: 1px solid var(--divider-color); }
  .status-badge { font-size: 11px; padding: 2px 8px; border-radius: 10px; font-weight: 500; color: #fff; }
  .badge-ok { background: var(--success-color, #43a047); }
  .badge-warning, .badge-important { background: var(--warning-color, #ffa600); }
  .badge-error, .badge-critical { background: var(--error-color, #db4437); }
  .window { font-size: 12px; color: var(--secondary-text-color); margin: -4px 0 8px; }
  .streak { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
  .streak-value { font-size: 20px; font-weight: 600; color: var(--primary-text-color); }
  .streak-label, .adherence { font-size: 12px; color: var(--secondary-text-color); }
  .adherence { margin-left: auto; }
  .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 12px; margin-bottom: 10px; }
  .stat { display: flex; flex-direction: column; min-width: 0; }
  .stat-label { font-size: 11px; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: 0.04em; }
  .stat-value { font-size: 13px; color: var(--primary-text-color); font-weight: 500; overflow-wrap: anywhere; }
  .stat-warning { color: var(--warning-color, #ffa600); }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .btn { flex: 1 1 auto; min-height: 36px; padding: 6px 12px; border-radius: 6px; border: none; font-size: 13px; font-weight: 500; cursor: pointer; }
  .btn:active { opacity: 0.7; }
  .btn-taken { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
  .btn-secondary { background: var(--secondary-background-color, #f5f5f5); color: var(--primary-text-color); border: 1px solid var(--divider-color, #e0e0e0); }
  .btn-compact { flex: 0 0 auto; }
  .btn-alert { background: var(--error-color, #db4437); color: #fff; }
  .btn-disabled { opacity: 0.5; cursor: not-allowed; }
  .empty { text-align: center; color: var(--secondary-text-color); padding: 24px; font-size: 14px; line-height: 1.6; }
`;

// The file may be loaded twice, e.g. by the integration and by a resource
// that was added manually in an earlier version. Registering again would throw.
if (!customElements.get("medication-monitoring-card")) {
  customElements.define("medication-monitoring-card", MedicationMonitoringCard);
  customElements.define("medication-monitoring-card-editor", MedicationMonitoringCardEditor);

  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "medication-monitoring-card",
    name: "Medication Monitoring",
    description: "Medications per person with dose status, streak and quick actions.",
    preview: false,
  });
}
