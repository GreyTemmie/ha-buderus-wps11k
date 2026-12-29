// WPS11K compact controls. Only the two configured HA number entities can be written.
const styles = `
  ha-card {
    --wps-surface:var(--ha-card-background,var(--card-background-color,#fff));
    --wps-ink:var(--primary-text-color,#202124);
    --wps-muted:var(--secondary-text-color,#536171);
    --wps-edge:var(--ha-card-border-color,var(--divider-color,#d7dce2));
    --wps-panel:color-mix(in srgb,var(--wps-ink) 4%,var(--wps-surface));
    --wps-key:color-mix(in srgb,var(--wps-ink) 10%,var(--wps-surface));
    --wps-accent:color-mix(in srgb,var(--primary-color,#0284c7) 44%,var(--wps-ink));
    --wps-wash:color-mix(in srgb,var(--primary-color,#0284c7) 13%,var(--wps-surface));
    --wps-connected:color-mix(in srgb,#009871 58%,var(--wps-ink));
    --wps-warning:color-mix(in srgb,#e67b16 48%,var(--wps-ink));
    background:var(--wps-surface); color:var(--wps-ink); font:15px var(--primary-font-family, sans-serif);
    border:1px solid var(--wps-edge); border-radius:var(--ha-card-border-radius,16px); padding:16px; display:grid; gap:12px }
  section { border:1px solid var(--wps-edge); background:var(--wps-panel); padding:15px; border-radius:18px }
  header, footer, .row, .step, .buttons, button { display:flex; align-items:center; gap:8px }
  header, footer, .row, .step { justify-content:space-between; flex-wrap:wrap }
  header { font-size:17px; font-weight:600; padding:4px }
  small, footer { font-size:13px; font-weight:400; color:var(--wps-muted) }
  footer { padding:5px 3px }
  strong { font-size:16px; display:flex; align-items:center; gap:8px }
  strong ha-icon { background:var(--wps-wash); color:var(--wps-accent); padding:8px; border-radius:50%; --mdc-icon-size:20px }
  button { flex:1; min-height:44px; border:0; border-radius:14px; cursor:pointer;
    background:var(--wps-key); color:inherit; justify-content:center; font-family:inherit; font-weight:600; font-size:15px }
  button:hover { filter:brightness(1.13) }
  button:disabled { opacity:.45; cursor:default }
  button[aria-pressed=true] { background:var(--wps-wash); color:var(--wps-accent); box-shadow:inset 0 0 0 1px var(--wps-accent) }
  .step { background:var(--wps-surface); border-radius:16px; padding:4px; margin:14px 0 8px }
  .step button { flex:0 0 46px; color:var(--wps-accent); font-size:24px }
  .buttons { margin-top:10px }
  .go { background:var(--wps-accent); color:var(--wps-surface); width:100%; min-height:46px; font-weight:600 }
  .stop { background:var(--wps-warning); color:var(--wps-surface) }
  .pill { font-size:12px; color:var(--wps-accent); background:var(--wps-wash); border-radius:20px; padding:7px 10px }
  .value { font-size:24px; font-weight:550; letter-spacing:-.7px }
  .tank { font-size:33px }
  .temps { margin:20px 0; align-items:baseline }
  .temps div:last-child { text-align:right }
  [role=alert] { color:var(--wps-warning); line-height:1.5 }
  [hidden] { display:none }
`;

const temperature = v => Number.isFinite(v) ? v.toFixed(1) + " °C" : "—";

class Wps11kCard extends HTMLElement {
  setConfig(config) {
    if (!config.room?.startsWith("number.") || !config.boost?.startsWith("number.")
        || config.room === config.boost) throw Error("Set room and boost to separate number entities.");
    this.config = config;
    this.hours = 1;
    this.draft = null;
    this.message = "";
    if (!this.shadowRoot) this.attachShadow({mode: "open"});
    this.shadowRoot.innerHTML = `
      <style>${styles}</style>
      <ha-card>
        <header>Buderus Heatpump <small id="status"></small></header>
        <section>
          <div class="row"><strong><ha-icon icon="mdi:home-outline"></ha-icon>Room target</strong><small id="now"></small></div>
          <div class="step"><button id="minus" aria-label="Lower by 0.3 degrees">−</button>
            <span id="target" class="value"></span><button id="plus" aria-label="Raise by 0.3 degrees">+</button></div>
          <div class="row"><small id="confirmed"></small><small id="pending" aria-live="polite"></small></div>
          <div class="buttons" id="changes"><button id="cancel">Cancel</button><button class="go" id="apply">Apply</button></div>
        </section>
        <section>
          <div class="row"><strong><ha-icon icon="mdi:water-outline"></ha-icon>Hot water</strong><span class="pill" id="mode"></span></div>
          <div class="row temps">
            <div><div class="value tank" id="dhw"></div><small>Tank · GT3</small></div>
            <div><div class="value" id="normal"></div><small>Normal target</small></div>
          </div>
          <div class="row"><small id="duration"></small><small id="stop"></small></div>
          <div class="buttons" id="options"><button id="h1">1 h</button><button id="h2">2 h</button><button id="h3">3 h</button></div>
          <div class="buttons"><button class="go" id="boost"><ha-icon icon="mdi:lightning-bolt-outline"></ha-icon><span id="action"></span></button></div>
        </section>
        <footer><span id="outside"></span><span id="supply"></span></footer>
        <div role="alert" id="error" hidden></div>
      </ha-card>`;
    // Bind once to each newly rendered button, including clicks on nested icons.
    for (const button of this.shadowRoot.querySelectorAll("button")) {
      button.type = "button";
      button.addEventListener("click", () => this.handle(button.id));
    }
    this.render();
  }

  set hass(value) {
    this.ha = value;
    this.render();
  }

  getCardSize() { return 11; }

  get state() {
    const room = this.ha.states[this.config.room];
    const boost = this.ha.states[this.config.boost];
    const a = room?.attributes || {}, b = boost?.attributes || {};
    const valid = e => e?.state != null && Number.isFinite(Number(e.state)) && !e.attributes.data_is_stale;
    const base = valid(room) ? a.confirmed_celsius : null;
    const ready = Number.isFinite(base) && a.unit_of_measurement === "°C";
    const goal = a.requested_celsius;
    const target = this.draft ?? goal ?? base;
    const hours = valid(boost) ? Number(boost.state) : null;
    return {a, b, base, ready, goal, target, hours};
  }

  render() {
    if (!this.ha || !this.config) return;
    const {a,b,base,ready,goal,target,hours} = this.state;
    const el = id => this.shadowRoot.getElementById(id);
    const text = (id, value) => { el(id).textContent = value; };
    const active = hours > 0;
    const stop = b.boost_target_celsius;
    text("status", ready ? "●  Connected" : "Room unavailable");
    el("status").style.color = ready ? "var(--wps-connected)" : "var(--wps-warning)";
    text("now", "Now " + temperature(ready ? a.gt5 : null));
    text("target", temperature(ready ? target : null));
    text("confirmed", "Confirmed " + temperature(base));
    text("pending", this.draft != null ? "Unsaved" : goal != null ? "Adjusting · 0.3 °C / 30 s" : "");
    el("minus").disabled = this.busy || !ready || Math.round(target*10) - 3 < 160;
    el("plus").disabled = this.busy || !ready || Math.round(target*10) + 3 > 240;
    el("changes").hidden = goal == null && this.draft == null;
    el("apply").hidden = this.draft == null;
    el("apply").disabled = this.busy || !ready;
    el("cancel").disabled = this.busy || (!ready && this.draft == null);
    text("cancel", this.draft != null ? "Discard" : "Cancel remaining steps");
    text("mode", hours == null ? "Unavailable" : b.boost_request === 1 ? "Boost requested" :
      active ? "Boost set" : b.boost_request === 0 ? "Normal" : "Checking");
    text("dhw", temperature(ready ? a.dhw : null));
    text("normal", temperature(ready ? a.dhw_target : null));
    text("duration", active ? hours + " h set" : "Boost duration");
    text("stop", "Boost target " + temperature(hours == null ? null : stop));
    el("options").hidden = active;
    for (let h=1; h<=3; h++) el("h"+h).setAttribute("aria-pressed", String(h === this.hours));
    text("action", active ? "Stop boost" : "Start hot water boost");
    el("boost").classList.toggle("stop", active);
    el("boost").disabled = this.busy || hours == null ||
      (!active && (b.boost_request !== 0 || !(stop >= 50 && stop <= 60)));
    text("outside", "Outside " + temperature(ready ? a.outdoor : null));
    text("supply", "Supply " + temperature(ready ? a.supply : null));
    const message = this.message || a.step_error || (hours === 0 && stop > 60 ?
      "Boost starts require a pump setting of 50–60 °C." : "");
    el("error").hidden = !message;
    text("error", message);
  }

  async handle(id) {
    if (!id || this.busy) return;
    const {base,target,hours,b,ready} = this.state;
    this.message = "";
    if (id === "minus" || id === "plus") {
      const next = Math.round(target*10) + (id === "plus" ? 3 : -3);
      if (ready && next >= 160 && next <= 240) this.draft = next / 10;
    } else if (id.startsWith("h")) {
      this.hours = Number(id.slice(1));
    } else if (id === "cancel" && this.draft != null) {
      this.draft = null;
    } else {
      const boost = id === "boost";
      if (boost && hours === 0 && !window.confirm(
        `Run hot water boost for ${this.hours} h at ${temperature(b.boost_target_celsius)}? The auxiliary heater may switch on.`)) return;
      this.busy = true;
      this.render();
      try {
        await this.ha.callService("number", "set_value", {
          entity_id: boost ? this.config.boost : this.config.room,
          value: boost ? (hours > 0 ? 0 : this.hours) : (id === "cancel" ? base : target)
        });
        if (!boost) this.draft = null;
      } catch (error) {
        this.message = error.message || "Check the controller.";
      } finally {
        this.busy = false;
      }
    }
    this.render();
  }
}

if (!customElements.get("wps11k-card")) customElements.define("wps11k-card", Wps11kCard);
