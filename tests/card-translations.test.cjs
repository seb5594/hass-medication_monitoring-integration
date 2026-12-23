const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const CARD_FILE = path.join(__dirname,
  "../custom_components/medication_monitoring/www/medication-monitoring-card.js");

// Loads the card into a fresh fake browser. `registered` may already hold
// elements, like a dashboard resource that defined them first.
function load(registered = new Map()) {
  class HTMLElement {
    attachShadow() { this.shadowRoot = { innerHTML: "", addEventListener() {} }; }
  }
  vm.runInNewContext(fs.readFileSync(CARD_FILE, "utf8"), {
    HTMLElement, window: {}, console: { info() {} }, Date, Intl,
    customElements: { get: name => registered.get(name), define: (name, type) => registered.set(name, type) },
  });
  return registered;
}

function card(tag = "medication-monitoring-card") {
  return new (load().get(tag))();
}

test("card follows profile language and normalizes regional tags", () => {
  const c = card();
  for (const language of ["de", "de-AT", "de_CH", "DE-de"]) {
    c.hass = { language, locale: { language: "en" }, states: {} };
    assert.equal(c._language, "de");
    assert.match(c.shadowRoot.innerHTML, /Keine Medikamente gefunden/);
  }
  c.hass = { language: "fr", states: {} };
  assert.match(c.shadowRoot.innerHTML, /No medications found/);
});

test("translated and renamed entities keep their medication and actions", () => {
  const c = card();
  const states = {};
  function add(id, role, entry = "profile1") {
    states[id] = { entity_id: id, state: role === "next_dose" ? "2026-11-20T08:00:00+01:00" : "2",
      attributes: { tracker_domain: "medication_monitoring", tracker_entry_id: entry,
        medication_id: "same-medication-id", medication_name: "Vitamin D", medication_role: role,
        friendly_name: "Vitamin D Nächste Einnahme" } };
  }
  add("sensor.vollstaendig_umbenannt", "next_dose");
  add("button.einnahme_bestaetigen", "mark_taken");
  add("button.einnahme_auslassen", "mark_skipped");
  add("sensor.vorratsmenge", "stock");
  add("number.vorrat_auffuellen", "stock_number");
  add("sensor.andere_person", "next_dose", "profile2");
  add("button.andere_person", "mark_taken", "profile2");
  c.hass = { language: "de", states };
  assert.equal(c._medications.length, 2);
  assert.equal(c._medications[0].name, "Vitamin D");
  assert.equal(c._medications[0].btn_taken.entity_id, "button.einnahme_bestaetigen");
  assert.equal(c._medications[1].btn_taken.entity_id, "button.andere_person");
  assert.match(c.shadowRoot.innerHTML, />Eingenommen</);
  assert.match(c.shadowRoot.innerHTML, /data-more-info="number.vorrat_auffuellen"/);
});

test("old entity ids still work without new metadata", () => {
  const c = card();
  c.hass = { language: "de", states: {
    "sensor.aspirin_next_dose": { entity_id: "sensor.aspirin_next_dose", state: "unknown",
      attributes: { tracker_domain: "medication_monitoring", friendly_name: "Aspirin Next Dose" } },
    "button.aspirin_mark_taken": { entity_id: "button.aspirin_mark_taken", state: "unknown", attributes: {} },
  } };
  assert.equal(c._medications[0].name, "Aspirin");
  assert.equal(c._medications[0].btn_taken.entity_id, "button.aspirin_mark_taken");
});

function medicationStates(meds) {
  const states = {};
  for (const med of meds) {
    const attributes = { tracker_domain: "medication_monitoring", tracker_entry_id: "entry",
      medication_id: med.id, medication_name: med.name, person_id: med.person_id,
      person_name: med.person_name, person_entity_id: med.person_entity_id,
      caregivers_configured: !!med.caregivers, ...med.extra };
    states[`sensor.${med.id}_next_dose`] = { entity_id: `sensor.${med.id}_next_dose`,
      state: "2026-11-20T08:00:00+01:00", attributes: { ...attributes, medication_role: "next_dose", ...med.next } };
    states[`sensor.${med.id}_streak`] = { entity_id: `sensor.${med.id}_streak`, state: String(med.streak ?? 0),
      attributes: { ...attributes, medication_role: "streak", adherence_percent: 93 } };
    states[`binary_sensor.${med.id}_overdue`] = { entity_id: `binary_sensor.${med.id}_overdue`,
      state: med.overdue ? "on" : "off", attributes: { ...attributes, medication_role: "overdue" } };
  }
  return states;
}

test("medication names and states are escaped before rendering", () => {
  const c = card();
  c.setConfig({});
  c.hass = { language: "en", states: medicationStates([
    { id: "evil", name: '<img src=x onerror="alert(1)">', extra: { dose: "<b>5 mg</b>" } },
  ]) };
  assert.doesNotMatch(c.shadowRoot.innerHTML, /<img/);
  assert.doesNotMatch(c.shadowRoot.innerHTML, /<b>5 mg/);
  assert.match(c.shadowRoot.innerHTML, /&lt;img src=x onerror=&quot;alert\(1\)&quot;&gt;/);
});

test("person filter accepts person entity, name or id and shows the streak", () => {
  const states = medicationStates([
    { id: "a", name: "Insulin", person_id: "p1", person_name: "Oma", person_entity_id: "person.oma", streak: 12 },
    { id: "b", name: "Vitamin D", person_id: "p2", person_name: "Seb", person_entity_id: "person.seb", streak: 3 },
  ]);
  for (const person of ["person.oma", "Oma", "oma", "p1"]) {
    const c = card();
    c.setConfig({ person });
    c.hass = { language: "de", states };
    assert.equal(Array.from(c._medications, (med) => med.name).join(), "Insulin", person);
    assert.match(c.shadowRoot.innerHTML, /12 Tage/);
    assert.match(c.shadowRoot.innerHTML, /Kürzeste Serie/);
  }
  const everyone = card();
  everyone.setConfig({});
  everyone.hass = { language: "en", states };
  assert.equal(everyone._medications.length, 2);
});

test("overdue medications offer to notify family only when caregivers exist", () => {
  const c = card();
  c.setConfig({});
  c.hass = { language: "en", states: medicationStates([
    { id: "a", name: "Insulin", overdue: true, caregivers: true, next: { open_slot: "2026-11-20T08:00" } },
    { id: "b", name: "Vitamin D", overdue: true, caregivers: false, next: { open_slot: "2026-11-20T08:00" } },
  ]) };
  assert.equal((c.shadowRoot.innerHTML.match(/data-notify=/g) || []).length, 1);
  assert.match(c.shadowRoot.innerHTML, /data-notify="a"/);
});

test("unchanged states do not re-render the card", () => {
  const c = card();
  c.setConfig({});
  const states = medicationStates([{ id: "a", name: "Insulin" }]);
  c.hass = { language: "en", states };
  c.shadowRoot.innerHTML = "untouched";
  c.hass = { language: "en", states: { ...states } };
  assert.equal(c.shadowRoot.innerHTML, "untouched");
});

test("dashboards using the old card type get the current card", () => {
  const registered = load();
  const legacy = new (registered.get("medication-tracker-card"))();
  legacy.setConfig({});
  legacy.hass = { language: "de", states: {} };
  assert.match(legacy.shadowRoot.innerHTML, /Keine Medikamente gefunden/);
});

test("an older copy loaded first is upgraded in place", () => {
  class OldCard {
    constructor() { this.shadowRoot = { innerHTML: "", addEventListener() {} }; this._config = { title: "Alt" }; }
    set hass(_hass) { this.shadowRoot.innerHTML = "Medications (old)"; }
    setConfig(config) { this._config = config; }
  }
  const registered = new Map([["medication-tracker-card", OldCard]]);
  const created = new OldCard();
  load(registered);
  assert.equal(registered.get("medication-tracker-card"), OldCard);
  created.hass = { language: "de", states: {} };
  assert.match(created.shadowRoot.innerHTML, /Keine Medikamente gefunden/);
  assert.match(created.shadowRoot.innerHTML, /Alt/);

  // A second, identical copy must not touch the already current class.
  const before = OldCard.prototype._render;
  load(registered);
  assert.equal(OldCard.prototype._render, before);
});

test("the card version follows the integration version", () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(__dirname,
    "../custom_components/medication_monitoring/manifest.json"), "utf8"));
  const source = fs.readFileSync(CARD_FILE, "utf8");
  assert.match(source, new RegExp(`const CARD_VERSION = "${manifest.version.replace(/\./g, "\\.")}"`));
});

test("doses that need attention come first and nothing due asks before an extra dose", () => {
  const soon = new Date(Date.now() + 20 * 60000).toISOString();
  const later = new Date(Date.now() + 8 * 3600000).toISOString();
  const c = card();
  c.setConfig({});
  c.hass = { language: "de", states: medicationStates([
    { id: "calm", name: "Vitamin D", next: { } },
    { id: "late", name: "Insulin", overdue: true, next: { open_slot: "2026-11-20T08:00" } },
  ]) };
  // Give the calm medication a dose far in the future.
  const states = { ...c._hass.states };
  states["sensor.calm_next_dose"] = { ...states["sensor.calm_next_dose"], state: later };
  states["button.calm_mark_taken"] = { entity_id: "button.calm_mark_taken", state: "unknown",
    attributes: { tracker_domain: "medication_monitoring", tracker_entry_id: "entry", medication_id: "calm", medication_role: "mark_taken" } };
  c.hass = { language: "de", states };
  assert.equal(Array.from(c._medications, (med) => med.name).join(), "Insulin,Vitamin D");
  assert.match(c.shadowRoot.innerHTML, /Überfällig/);
  assert.match(c.shadowRoot.innerHTML, /aria-label="Zusätzliche Einnahme"/);
  assert.match(c.shadowRoot.innerHTML, /data-confirm="Für Vitamin D ist gerade keine Einnahme fällig/);

  states["sensor.calm_next_dose"] = { ...states["sensor.calm_next_dose"], state: soon };
  c.hass = { language: "de", states: { ...states } };
  assert.doesNotMatch(c.shadowRoot.innerHTML, /data-confirm=/);
});

test("a household is split into one section per person", () => {
  const c = card();
  c.setConfig({});
  c.hass = { language: "de", states: medicationStates([
    { id: "a", name: "Insulin", person_id: "p1", person_name: "Oma" },
    { id: "b", name: "Vitamin D", person_id: "p2", person_name: "Anna" },
    { id: "c", name: "Magnesium" },
  ]) };
  const titles = [...c.shadowRoot.innerHTML.matchAll(/class="group-title">([^<]+)</g)].map((m) => m[1]);
  assert.deepEqual(titles, ["Anna", "Oma", "Ohne Zuordnung"]);
});

test("the person with an overdue dose is listed first", () => {
  const c = card();
  c.setConfig({});
  c.hass = { language: "en", states: medicationStates([
    { id: "a", name: "Vitamin D", person_id: "p1", person_name: "Alex" },
    { id: "b", name: "Insulin", person_id: "p2", person_name: "Grandma", overdue: true },
  ]) };
  const titles = [...c.shadowRoot.innerHTML.matchAll(/class="group-title">([^<]+)</g)].map((m) => m[1]);
  assert.deepEqual(titles, ["Grandma", "Alex"]);
});
