<!-- header:begin (generated from project metadata) -->
<h1 align="center">
  <img src="https://raw.githubusercontent.com/seb5594/hass-medication_monitoring-integration/main/custom_components/medication_monitoring/brand/icon@2x.png" alt="Medication Monitoring" width="160" height="160">
  <br>
  Medication Monitoring
</h1>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=seb5594&amp;repository=hass-medication_monitoring-integration&amp;category=integration"><img src="https://img.shields.io/static/v1?label=HACS%20%C2%B7%20Marketplace&amp;message=Add%20integration&amp;color=41BDF5&amp;logo=homeassistantcommunitystore&amp;logoColor=white&amp;style=for-the-badge" alt="HACS · Marketplace" height="28"></a>
  <a href="https://github.com/seb5594/hass-medication_monitoring-integration/actions/workflows/compat.yml"><img src="https://img.shields.io/static/v1?label=home%20assistant&amp;message=%E2%89%A5%202022.8.0&amp;color=1877A5&amp;style=for-the-badge" alt="home assistant" height="28"></a><br>
  <a href="https://github.com/seb5594/hass-medication_monitoring-integration/releases/tag/2026.12.21"><img src="https://img.shields.io/static/v1?label=integration%20version&amp;message=2026.12.21&amp;color=1877A5&amp;style=for-the-badge" alt="integration version" height="28"></a>
  <a href="https://github.com/seb5594/hass-medication_monitoring-integration/releases"><img src="https://img.shields.io/github/downloads/seb5594/hass-medication_monitoring-integration/2026.12.21/total?label=downloads&amp;color=1877A5&amp;style=for-the-badge" alt="downloads" height="28"></a><br>
  <a href="https://github.com/seb5594/hass-medication_monitoring-integration/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/seb5594/hass-medication_monitoring-integration/ci.yml?branch=main&amp;label=checks&amp;style=flat" alt="checks" height="20"></a>
  <img src="https://img.shields.io/static/v1?label=tests&amp;message=40%20passed&amp;color=2F855A&amp;style=flat" alt="tests" height="20">
  <a href="https://github.com/seb5594/hass-medication_monitoring-integration/issues"><img src="https://img.shields.io/github/issues/seb5594/hass-medication_monitoring-integration?label=issues&amp;style=flat" alt="issues" height="20"></a><br>
  <a href="https://paypal.me/seb5594"><img src="https://img.shields.io/static/v1?label=Support&amp;message=PayPal&amp;color=0070BA&amp;logo=paypal&amp;logoColor=white&amp;style=for-the-badge" alt="PayPal" height="24"></a>
  <a href="https://buymeacoffee.com/seb5594"><img src="https://raw.githubusercontent.com/seb5594/Home-Assistant-Apps/473dc258f963096745aac327df54950eb9b59066/.github/assets/support-beer.svg" alt="Buy me a beer" height="24"></a><br>
  <a href="https://github.com/seb5594/hass-medication_monitoring-integration#license"><img src="https://img.shields.io/github/license/seb5594/hass-medication_monitoring-integration?label=license&amp;style=flat" alt="license" height="20"></a>
</p>
<!-- header:end -->

Medication adherence for the whole household: every person gets their own medications,
reminders that escalate as long as a dose stays open, and family members who are alerted
when an important dose is late or missed — entirely local, no cloud, no extra app.

---

## Features

- **Persons** — assign each medication to a person with their own phones, reminder intensity and caregivers
- **Dose windows instead of a midnight reset** — every dose has its own window (24 hours by default) before it counts as missed, so a late evening dose taken after midnight still counts
- **Honest streaks** — the streak counts days without a missed dose window, survives midnight and long-term log pruning, and reports the adherence of the last 30 days
- **Caregiver alerts** — mark medications as *important* or *life-critical*; family members are notified when such a dose is late, when it was missed, and with an all-clear once it was taken — or on demand from the card
- **Reminder intensity per person** — *Standard*, *Persistent* (every 15 minutes, gets loud) or *Relentless* (every 5 minutes, always loud) for people who need more than one nudge
- **Long intervals** — every N days (e.g. monthly or quarterly treatments) besides fixed weekdays
- **Two medication types** — scheduled (fixed times of day) and as-needed/PRN (dose-limit tracking)
- **Sensors** for next dose time, last taken timestamp, streak (days without a missed dose), and doses taken today
- **Binary sensors** for overdue detection (with configurable grace period) and due-soon alerts (within 60 minutes) for scheduled meds; availability tracking for PRN meds
- **Button entities** to mark doses as taken or skipped — appear automatically on the device page
- **Optional stock tracking** — record a current stock level per medication and it's automatically decremented each time a dose is taken, with a low-stock sensor and alert so you never run out
- **Built-in notifications** — configure due, repeating overdue reminders, due soon, taken confirmation, and low stock alerts directly from the integration, with an actionable **Mark taken** button on iOS and Android that also auto-clears any pending reminder
- **Per-medication notification overrides** — enable or disable individual alert types per medication, overriding the global settings
- **Services** to mark doses taken or skipped, reset today's log, and adjust stock (e.g. after a refill)
- **Full UI configuration** — add, edit, and remove medications via the Home Assistant UI (no YAML required)
- **Lovelace card** — shows everyone or a single person, with streak, dose window and action buttons; registered automatically and editable in the visual card editor
- **Persistent storage** — survives restarts; the dose log keeps the last 90 days

---

## Installation

Medication Monitoring supports Home Assistant Core 2021.12.10 and newer.
Use the manual installation below on Core versions older than 2024.4.1. The current
[HACS installation requirements](https://www.hacs.xyz/docs/use/download/prerequisites/)
start at Core 2024.4.1.

### Via HACS or Marketplace

1. Search for **Medication Monitoring** in HACS (Home Assistant 2026.10 and older) or in
   **Settings → Marketplace** (2026.11 and newer), or use the *HACS · Marketplace* badge above.
   If the search does not find it, add `https://github.com/seb5594/hass-medication_monitoring-integration`
   as a custom repository (category **Integration**) in the same place first.
2. Download **Medication Monitoring** and restart Home Assistant.

The Community edition uses the Home Assistant domain `medication_monitoring`. The
[upstream project](https://github.com/calebgab/medication_tracker) and releases through
`v2026.11.16.0` use `medication_tracker`.

### Upgrade from the previous fork release or import from upstream

1. Install or update **Medication Monitoring** from this repository and restart Home Assistant.
2. Open **Settings → Devices & Services → Add Integration → Medication Monitoring**.
   The setup detects profiles from both the original **Medication Tracker** and the previous fork,
   including active profiles, disabled profiles, and remaining local stores from removed installations.
   A single available profile is preselected; with multiple profiles, choose the one to import.
   Clear the optional source field to create an empty tracker instead.
3. Review the medication list and confirm the import. A running source is disabled automatically
   before its data is copied, so you do not have to find and disable it first. Cancelling the preview
   leaves it running. Repeat setup for any other profiles you want to move.
4. Verify medications, schedules, doses, notes, stock, recent dose history (up to 90 days), and
   notification settings. Medication IDs and custom notification templates are preserved. An imported
   source is no longer offered, and restarting the integration never overwrites its new data with
   the old snapshot. The previous tracker's local store is kept for rollback.
5. Update automations to use the new entities and `medication_monitoring.*` actions.
   Existing `custom:medication-tracker-card` cards keep working and show the new card; for new
   dashboards use `custom:medication-monitoring-card` or pick **Medication Monitoring** in the card picker.

The import works without the old integration's code being installed. Former users can recover a
profile only if its `medication_tracker_data_<entry_id>` store still exists in Home Assistant's
`.storage` directory; deleted stores require a Home Assistant backup. No storage-file editing is
needed. Back up Home Assistant before migrating.

Home Assistant creates new devices and entities for the imported tracker; old entity history,
automation references, and dashboards are not renamed automatically. Old mobile notification
buttons are tied to the old tracker. Keep it disabled for imported profiles to avoid duplicate
reminders. To roll back, disable Medication Monitoring before re-enabling the original.
If an old tracker cannot unload, setup stops with an error instead of starting a second notifier;
restart Home Assistant before retrying. A source already disabled during a failed import stays
disabled until you explicitly re-enable it.

### Manual

1. Copy the `custom_components/medication_monitoring/` folder into your HA `custom_components/` directory
2. Restart Home Assistant

---

## Setup

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **Medication Monitoring**
3. Give it a name, e.g. your household
4. Click **Configure**, add the people under **Persons and caregivers**, then add their medications

---

## Configuration

### Adding a medication

Click **Configure** on the integration card, choose **Add new medication**, and fill in:

| Field | Description | Example |
|-------|-------------|---------|
| Name | Medication name | `Aspirin` |
| Dose | Optional dose description | `100mg` |
| Medication type | Scheduled or as-needed | `Scheduled` |
| Notes | Optional reminder notes | `Take with food` |
| Person | Who takes it (leave empty for household medications) | `Oma` |
| Priority | *Normal*, *Important* or *Life-critical* — decides when caregivers are told | `Life-critical` |

Depending on the type selected, you will then be prompted for type-specific settings (see below).

### Scheduled medications

| Field | Description | Example |
|-------|-------------|---------|
| Scheduled times | Comma-separated HH:MM (24-hour) | `08:00, 20:00` |
| Days | Days of week (leave blank = every day) | `mon, wed, fri` |

| Dose window (hours) | How long a dose may stay open before it counts as missed | `24` |
| Repeat every N days | `1` = daily (or on the chosen days); `30` = monthly, `90` = quarterly | `1` |
| First day | Start date for every-N-days schedules (`YYYY-MM-DD`, empty = today) | `2026-12-01` |

Days can be entered as `mon`, `tue`, `wed`, `thu`, `fri`, `sat`, `sun`.

### Dose windows and streaks

Older versions judged every dose by the calendar day: at midnight everything reset, and a
dose taken at 00:30 for the evening before broke the streak. Now every dose has its own
**dose window**. It starts at the scheduled time and lasts for the configured hours, but
never reaches past the next scheduled dose of the same medication — so there is never more
than one open dose and a late dose cannot be confused with the next one.

- While the window is open, the dose shows as **Take now** and later as **Overdue**.
- When the window closes without the dose, it counts as **missed** and the streak breaks.
- Skipping a dose is a conscious decision and neither breaks nor extends the streak.
- Tapping **Mark taken** up to two hours early counts for the upcoming dose.
- A forgotten dose can be logged later with the `slot` parameter of `mark_taken`.

The **streak** counts the days since the first taken dose after the most recent miss,
including today. It is remembered separately, so it keeps growing after 90 days even
though older log entries are removed. Its attributes show when the streak started, the
last missed dose and the adherence of the last 30 days. After upgrading, existing streaks
are carried over and the dose windows are judged from the upgrade on.

### Persons and caregivers

Under **Configure → Persons and caregivers** you add the people in your household:

| Field | Description |
|-------|-------------|
| Name | Shown on the card and in notifications |
| Home Assistant person | Optional link to a `person.*` entity, which the card can filter by |
| Send reminders to | The person's own phones. Without any, the global notify service is used |
| Reminder intensity | See below |
| Caregivers to alert | Phones of family members who should know when something is wrong |

**Reminder intensity**

| Intensity | Overdue reminders | Loud (bypasses silent mode) | Caregivers after (normal / important / life-critical) |
|-----------|-------------------|-----------------------------|-------------------------------------------------------|
| Standard | As configured under Notifications | Only life-critical medications | — / 2 h / 1 h |
| Persistent | Every 15 min, up to 16 times | From the 3rd reminder | 3 h / 90 min / 45 min |
| Relentless | Every 5 min until taken, skipped or the window closes | Always | 2 h / 1 h / 30 min |

Choosing *Persistent* or *Relentless* turns overdue reminders on for that person even if
they are off globally; per-medication overrides still win. When an *important* or
*life-critical* dose is missed, caregivers get a separate message, and whenever they were
alerted they also get an all-clear once the dose is marked taken.

### As-needed (PRN) medications

As-needed medications have no fixed schedule. Instead you configure dose limits and the integration tracks availability and usage.

| Field | Description | Example |
|-------|-------------|---------|
| Max doses per day | Calendar-day maximum | `4` |
| Max doses per 24 hours | Rolling 24-hour window maximum | `4` |
| Minimum hours between doses | Minimum gap between any two doses | `4` |

When any limit is reached the `available` binary sensor turns `off` and the `next_available` sensor shows when the medication can next be taken.

### Stock tracking (optional)

Stock tracking is off by default. To turn it on for a medication, click **Edit** on it, fill in the first screen (name/dose/type/notes) and continue — the stock fields are on the *next* screen, alongside the scheduled times/days (or as-needed dose limits):

| Field | Description | Example |
|-------|-------------|---------|
| Track stock for this medication | Enables stock tracking for this medication | *(toggle)* |
| Current stock | Starting quantity on hand | `30` |
| Units used per dose | How much to subtract from stock each time a dose is marked taken | `1` |
| Alert when stock falls to or below | Threshold at which the medication is considered low on stock | `5` |

Once enabled, stock decrements automatically every time a dose is marked taken, and the `stock` sensor / `low_stock` binary sensor start reporting real values instead of `unknown`.

**Restocking:** once tracking is on, don't re-edit the medication to change the stock count — the edit form ignores the Current stock field after the first time (to avoid a stale form value silently overwriting stock that changed while the form was open). Instead, top up stock one of these ways:

- **Device page** — open the medication's device (Settings → Devices & Services → Medication Monitoring → the medication), and set the **Stock** control under Controls directly to a new value
- **Lovelace card** — click **Top up stock** on the medication's card, which opens the same Stock control
- **Service** — call `medication_monitoring.adjust_stock` (see [Services](#services)) to add or subtract an amount, handy for automations (e.g. after scanning a barcode)

### Notifications

Click **Configure** on the integration card, then choose **Notifications** to set up alerts. No automations required — notifications are fired directly by the integration.

| Setting | Description |
|---------|-------------|
| Notify service | The HA notify service to use (e.g. `notify.mobile_app_your_phone`) — select from the dropdown of detected devices |
| Alert when due | Send a notification once, right at the scheduled time |
| Repeat reminder every N minutes until taken or skipped | Once a dose goes overdue, keep re-notifying every N minutes until you mark it taken or skipped |
| Overdue after / repeat every (minutes) | Single global setting used both ways: how long past the scheduled time before a dose is treated as overdue, and how often the reminder then repeats (default 30) — lower it for medications that need to be taken right on time |
| Stop repeating after this many reminders | Caps how many times it repeats before giving up (default 5) — the overdue state itself doesn't clear, it just stops notifying |
| Alert when due soon | Send a notification once, when a dose is due within 60 minutes |
| Taken confirmation | Send a notification when a dose is marked as taken |
| Alert when stock is low | Send a notification when a medication's stock falls to or below its configured threshold (applies to both scheduled and as-needed medications; requires [stock tracking](#stock-tracking-optional) to be enabled for that medication) |

Notifications on iOS and Android include a **Mark taken** action button — tapping it updates the sensors immediately without opening the app. Marking a dose taken or skipped from *anywhere* (button, dashboard, service call, or the notification action) automatically clears any pending due/overdue reminder still sitting on your phone, so you're not left with a stale "have you taken this?" notification after you've already dealt with it.

**Android note:** clearing a notification in the background is a known-unreliable operation on Android unless it's delivered with high priority — this integration always requests high-priority delivery for the clear itself, but if it's still not clearing reliably for you, check that battery optimization is disabled for the Home Assistant app (Settings → Apps → Home Assistant → Battery → Unrestricted) and consider setting that alert type's Android sound (in [Notifications](#notifications)) to **Critical**, which is the most reliable delivery path on Android.

**iOS note:** clearing a notification remotely (e.g. marking a dose taken from the dashboard on a computer, rather than tapping **Mark taken** on your phone) relies on a background push, and per [Apple's push rules as documented by the Home Assistant iOS app](https://companion.home-assistant.io/docs/notifications/notifications-basic/), iOS can delay or drop background pushes if the app hasn't been used recently — this is a platform limitation, not something a payload can override. If stale reminders aren't clearing on your iPhone, check that **Background App Refresh** is enabled for Home Assistant (Settings → General → Background App Refresh) and that Low Power Mode isn't active, and open the Home Assistant app occasionally so iOS treats it as active. Tapping the notification's own **Mark taken** action always dismisses it immediately, since that's a local, in-app interaction rather than a remote clear.

The low stock alert fires once when stock crosses the threshold and won't repeat until you restock above it (via the `adjust_stock` service) and it drops low again.

After the global settings, you can also customise the notification title and message templates for each alert type — and, alongside each template, a **Notification Sounds** section with separate iOS and Android options (they control sound differently, so each platform has its own settings). Everything defaults to **Default** — today's plain device notification tone — until you actively change it, so upgrading changes nothing until you visit this screen.

**iOS:**

| Option | Behavior |
|--------|----------|
| Default | The device's normal notification sound (unchanged from today) |
| Critical | Bypasses mute and Do Not Disturb. ⚠️ Only works if you've granted the Home Assistant app **Critical Alerts** permission in iOS Settings → Notifications → Home Assistant — a separate opt-in from normal notification permission |
| Time-sensitive | Plays a sound and is flagged "Time Sensitive" on the lock screen. You can set a custom sound name (defaults to `default`) — it must be `"default"` or the exact filename (with extension) of a sound already bundled with or imported into the Home Assistant iOS app; an unrecognized name just plays nothing, so verify it works before relying on it |
| No sound | Silences that alert type entirely on iOS |

**Android:**

| Option | Behavior |
|--------|----------|
| Default | The device's normal notification sound (unchanged from today) |
| Critical | Routes to a dedicated **Critical Medication** notification channel (with an Importance you choose: Min/Low/Default/High/Max) and requests high-priority FCM delivery, the most reliable way to get through Android's background/battery restrictions |
| No sound | Routes to a dedicated silent channel |

Android sound isn't controllable per-notification — it's tied to the notification *channel*, and Android locks a channel's sound/importance the first time it's created. If you need to change it later, do so in your phone's own notification settings (Settings → Apps → Home Assistant → Notifications → the relevant channel), not from this integration.

#### Per-medication notification overrides

After configuring global notification settings, choose **Per-medication overrides** from the Notifications menu and select a medication. You can then enable or disable each alert type individually for that medication, overriding whatever the global setting is.

Notification titles, messages, and the **Mark taken** action follow the Home Assistant
system language (English or German; other languages fall back to English). This is
the server's language, rather than the language of an individual user's profile.
Previously saved, unchanged default templates follow this language automatically;
custom titles and messages are kept as entered. The template editor shows the same
localized defaults that are used when sending notifications.

**Available placeholders in message templates:**

| Placeholder | Description |
|-------------|-------------|
| `{medication}` | Medication name |
| `{dose}` | Dose description |
| `{time}` | Scheduled time |
| `{overdue_since}` | Time the dose became overdue |
| `{person}` | Name of the person the medication belongs to |
| `{window_end}` | Time the dose window closes |
| `{stock}` | Remaining stock quantity (low stock message only) |

---

## Entities

### Scheduled medications

| Entity | Description |
|--------|-------------|
| `sensor.<name>_next_dose` | Datetime of the next scheduled dose |
| `sensor.<name>_last_taken` | Datetime the medication was last marked taken |
| `sensor.<name>_streak` | Days without a missed dose window (see [Dose windows and streaks](#dose-windows-and-streaks)) |
| `sensor.<name>_taken_today` | Number of doses taken today |
| `binary_sensor.<name>_overdue` | `on` when a scheduled dose is past its grace period with no entry |
| `binary_sensor.<name>_due_soon` | `on` when the next dose is within 60 minutes |
| `sensor.<name>_stock` | Current stock level (`unknown` unless [stock tracking](#stock-tracking-optional) is enabled) |
| `binary_sensor.<name>_low_stock` | `on` when stock is at or below the low-stock threshold |
| `number.<name>_stock` | Editable stock control — set directly to top up or correct stock; unavailable unless stock tracking is enabled |
| `button.<name>_mark_taken` | Mark the current dose as taken |
| `button.<name>_mark_skipped` | Mark the current dose as skipped |

### As-needed (PRN) medications

| Entity | Description |
|--------|-------------|
| `sensor.<name>_next_available` | Datetime when the medication can next be taken (absent if available now) |
| `sensor.<name>_last_taken` | Datetime the medication was last marked taken |
| `sensor.<name>_streak` | Consecutive days with at least one dose taken |
| `sensor.<name>_taken_today` | Number of doses taken today |
| `binary_sensor.<name>_available` | `on` when the medication is within all dose limits and can be taken |
| `sensor.<name>_stock` | Current stock level (`unknown` unless [stock tracking](#stock-tracking-optional) is enabled) |
| `binary_sensor.<name>_low_stock` | `on` when stock is at or below the low-stock threshold |
| `number.<name>_stock` | Editable stock control — set directly to top up or correct stock; unavailable unless stock tracking is enabled |
| `button.<name>_mark_taken` | Record a dose taken now |
| `button.<name>_mark_skipped` | Mark a dose as skipped |

### State Attributes

The `next_dose` sensor includes:
- `times` — all scheduled times
- `scheduled_time` — the specific upcoming slot
- `dose` — dose description
- `notes` — any notes

The `overdue` binary sensor includes:
- `overdue_since` — ISO datetime of the missed scheduled slot

The `next_available` sensor includes:
- `as_needed_max_per_day` — configured daily maximum
- `as_needed_max_per_24h` — configured 24-hour rolling maximum
- `as_needed_min_hours` — configured minimum gap between doses

The `stock` sensor includes:
- `stock_tracking_enabled` — whether tracking is on for this medication
- `stock_per_dose` — configured units subtracted per dose
- `stock_low_threshold` — configured low-stock threshold

The `low_stock` binary sensor includes:
- `current_stock` — the current stock quantity
- `stock_low_threshold` — configured low-stock threshold

---

## Services

### `medication_monitoring.mark_taken`

Record that a dose was taken.

| Parameter | Required | Description |
|-----------|----------|-------------|
| `medication_id` | ✅ | The medication's unique ID (see below) |
| `scheduled_time` | ❌ | Which scheduled slot this applies to (HH:MM) |
| `slot` | ❌ | The exact dose, e.g. `2026-12-20T20:00` (see the `open_slot` attribute) |
| `taken_at` | ❌ | When it was taken (ISO datetime, defaults to now) |

Without `slot` or `scheduled_time` the open dose is used, or the next dose when it is less
than two hours away.

### `medication_monitoring.mark_skipped`

Record that a scheduled dose was intentionally skipped (prevents overdue alert for that slot).

| Parameter | Required | Description |
|-----------|----------|-------------|
| `medication_id` | ✅ | The medication's unique ID |
| `scheduled_time` | ❌ | Which scheduled slot is being skipped |
| `slot` | ❌ | The exact dose being skipped |

### `medication_monitoring.reset_today`

Clear all taken/skipped entries for today for a given medication.

| Parameter | Required | Description |
|-----------|----------|-------------|
| `medication_id` | ✅ | The medication's unique ID |

### `medication_monitoring.adjust_stock`

Add to or subtract from a medication's current stock level — handy for automations (e.g. after scanning a barcode). For manual restocking, it's usually quicker to set the `number.<name>_stock` control directly from the device page or the **Top up stock** button on the Lovelace card (see [Stock tracking](#stock-tracking-optional)). Only works for medications with stock tracking enabled.

| Parameter | Required | Description |
|-----------|----------|-------------|
| `medication_id` | ✅ | The medication's unique ID |
| `amount` | ✅ | Quantity to add (positive) or remove (negative), e.g. `30` after a refill |

### `medication_monitoring.notify_caregivers`

Send an alert to the caregivers of the person a medication belongs to — the card offers
the same as a **Notify family** button on overdue doses.

| Parameter | Required | Description |
|-----------|----------|-------------|
| `medication_id` | ✅ | The medication's unique ID |
| `message` | ❌ | Custom text instead of the default alert |

---

## Lovelace Dashboard Card

A custom card is included that shows what needs to be taken at a glance:

- **Sorted by urgency** — overdue and open doses come first, then upcoming ones, then everything already done for today
- **One line that says what to do** — "Take now · window closes in 2 h 30 min", "Next dose tomorrow 08:00" or "Done for today"
- **Household view** — without a person filter the list is split into one section per person, the person with the most urgent dose first; a summary shows how many of today's doses are taken
- **Streak, 30-day adherence, doses today and stock** as compact chips
- **Buttons only when they make sense** — *Mark taken* and *Skip* while a dose is due, *Notify family* when an important dose is overdue; an extra dose outside the schedule sits behind a small **+** and asks before it is recorded
- Follows your Home Assistant language (English and German included) and theme

![Medication Monitoring Lovelace Card](docs/lovelace-card.png)

The card is registered automatically when Home Assistant starts with the integration installed — there is nothing to copy and no dashboard resource to add. It is served from the integration itself, so it is updated together with the integration through HACS.

After installing or updating the integration, restart Home Assistant and reload your browser tab (`Ctrl+Shift+R` / `Cmd+Shift+R`) once so the frontend picks up the new file.

### Upgrading from the manual installation

Earlier versions required copying `medication-tracker-card.js` to `config/www` and adding it under **Settings → Dashboards → Resources**. That is no longer necessary: the bundled card also answers to the old `custom:medication-tracker-card` type, so existing dashboards show the current card without changes. If an old copy is still loaded, the newer card replaces it automatically. You can still remove the `/local/medication-tracker-card.js` resource and delete the copied file to save a download.

### Adding the card to a dashboard

1. Edit any dashboard
2. Click **Add card**
3. Scroll to the bottom and select **Custom: Medication Monitoring**
4. The card automatically discovers all your medications — no configuration needed

Options (all optional, also available in the visual editor):

| Option | Description | Example |
|--------|-------------|---------|
| `person` | Only show one person's medications: a person entity, name or id | `person.oma` |
| `title` | Card title | `Oma's medication` |
| `show_as_needed` | Include as-needed medications (default `true`) | `false` |

```yaml
type: custom:medication-monitoring-card
person: person.oma
```

With a person selected the card also shows that person's shortest streak and how many
doses are open right now.

---

## Automation Examples

### Mark taken via NFC tap

```yaml
automation:
  - alias: "NFC tag - mark aspirin taken"
    trigger:
      - platform: tag
        tag_id: "your-nfc-tag-id"
    action:
      - service: medication_monitoring.mark_taken
        data:
          medication_id: "your-medication-id-here"
```

### Morning briefing — show streak

```yaml
automation:
  - alias: "Morning medication briefing"
    trigger:
      - platform: time
        at: "07:50:00"
    condition:
      - condition: numeric_state
        entity_id: sensor.aspirin_streak
        above: 0
    action:
      - service: notify.mobile_app_your_phone
        data:
          title: "Good morning!"
          message: >
            Aspirin due at 08:00. Current streak:
            {{ states('sensor.aspirin_streak') }} days. Keep it up!
```

### Dashboard button to mark taken (tap-action)

```yaml
type: button
name: Mark Aspirin Taken
icon: mdi:pill
tap_action:
  action: call-service
  service: button.press
  target:
    entity_id: button.aspirin_mark_taken
```

---

## Overdue Grace Period

A scheduled dose is not considered overdue until the **Overdue after / repeat every (minutes)** setting has elapsed past its scheduled time (default 30, configurable in **Configure → Notifications**) — the same setting then controls how often it repeats once overdue. Lower it for medications that need to be taken right on time. The due-soon window is **60 minutes** before a scheduled dose.

---

## Troubleshooting

**I can't find the medication_id**
Open Developer Tools → States, find any entity for your medication (e.g. `sensor.aspirin_next_dose`), and look in the **Attributes** panel. You can also use a template:
```yaml
{{ state_attr('sensor.aspirin_next_dose', 'medication_id') }}
```

**The overdue sensor isn't triggering**
Check that your scheduled times are in `HH:MM` 24-hour format and that your HA timezone is set correctly (**Settings → System → General**).

**Entities disappeared after a restart**
This should not happen — medications are persisted in HA's `.storage` directory. If it does, check the HA logs for errors from the `medication_monitoring` domain.

**Notifications aren't working**
Check that you have selected a notify target in **Configure → Notifications** and that the relevant toggles (overdue, due soon) are enabled. The notify service name must exactly match a service listed in Developer Tools → Services under `notify.`.

**The Lovelace card isn't appearing in the card picker**
Restart Home Assistant after installing or updating the integration and do a full page reload (`Ctrl+Shift+R` / `Cmd+Shift+R`). If it still doesn't show up, check that the file is reachable at `/api/medication_monitoring/medication-monitoring-card.js` in your browser.

---

## License

MIT

<!-- support:begin (generated, shared text) -->
## Say thanks ☕

I spend a lot of my free time building these projects because I genuinely enjoy turning new Home Assistant ideas into something useful and sharing them with the community. Many of the smart home gadgets I buy end up here sooner or later – preferably local and cloud-free! As much as I enjoy it, there is still a lot of time and work behind each project.

If you like one of my projects or it makes your everyday life a little easier, a GitHub star ⭐, feedback or a hot drink for my next sleepless night would mean a lot to me. Every bit of support keeps me motivated to bring more ideas to life!

[![PayPal](https://img.shields.io/static/v1?label=Support&message=PayPal&color=0070BA&logo=paypal&logoColor=white&style=for-the-badge)](https://paypal.me/seb5594) [![Buy me a beer](https://raw.githubusercontent.com/seb5594/Home-Assistant-Apps/473dc258f963096745aac327df54950eb9b59066/.github/assets/support-beer.svg)](https://buymeacoffee.com/seb5594)
<!-- support:end -->

<!-- license:begin (generated from the license file) -->
## License

[![license](https://img.shields.io/static/v1?label=license&message=MIT&color=5B6770&style=flat)](LICENSE)

Published under the [MIT License](LICENSE).
<!-- license:end -->
