// Service and state tests without a live Home Assistant instance.
const assert = require("node:assert/strict");
const elements = new Map();
global.HTMLElement = class {
  attachShadow() {
    this.shadowRoot = {
      set innerHTML(html) {
        this.markup = html;
        this.buttons = Array.from(html.matchAll(/<button[^>]* id="(\w+)"/g), m => m[1]);
        for (const [,id] of html.matchAll(/id="(\w+)"/g)) {
          elements.set(id, Object.assign(new EventTarget(), {id, style:{}, classList:{toggle(){}}, setAttribute(){}}));
        }
      },
      querySelectorAll(selector) {
        assert.equal(selector, "button");
        return [...this.buttons].map(id => elements.get(id));
      },
      getElementById: id => elements.get(id)
    };
  }
};
let Card;
global.customElements = {get(){}, define(name, cls){ Card = cls; }};
global.window = {confirm: () => false};
require("../dashboard/wps11k-card.js");

async function test() {
  const calls = [];
  const card = new Card();
  const room = {state:"20", attributes:{unit_of_measurement:"°C", confirmed_celsius:20}};
  const boost = {state:"0", attributes:{boost_target_celsius:60, boost_request:0}};
  card.setConfig({room:"number.room", boost:"number.boost"});
  assert.match(card.shadowRoot.markup, /<header>Buderus Heatpump /);
  for (const token of ["--card-background-color", "--primary-text-color", "--primary-color"]) {
    assert.ok(card.shadowRoot.markup.includes(token), token);
  }
  card.hass = {
    states: {"number.room":room, "number.boost":boost},
    callService: (...args) => calls.push(args)
  };
  async function click(id) {
    const button = elements.get(id);
    assert.ok(!button.disabled);
    button.dispatchEvent(new Event("click"));
    await Promise.resolve();
  }
  room.attributes.confirmed_celsius = 20.5;
  card.render();
  await click("plus");
  assert.equal(elements.get("target").textContent, "20.8 °C");
  assert.equal(elements.get("changes").hidden, false);
  assert.equal(elements.get("apply").hidden, false);
  await click("cancel");
  await click("minus");
  assert.equal(elements.get("target").textContent, "20.2 °C");
  await click("cancel");
  assert.equal(elements.get("target").textContent, "20.5 °C");
  assert.equal(calls.length, 0);
  room.attributes.confirmed_celsius = 20;
  card.render();
  for (let i=0; i<4; i++) await click("plus");
  assert.equal(calls.length, 0);
  assert.equal(elements.get("target").textContent, "21.2 °C");
  await click("apply");
  assert.deepEqual(calls.pop(), ["number","set_value",{entity_id:"number.room",value:21.2}]);
  room.attributes.requested_celsius = 21.2;
  room.attributes.confirmed_celsius = 20.3;
  card.render();
  await click("cancel");
  assert.equal(calls.pop()[2].value, 20.3);
  await click("h2");
  await click("boost");
  assert.equal(calls.length,0);
  window.confirm = () => true;
  await click("boost");
  assert.deepEqual(calls.pop(), ["number","set_value",{entity_id:"number.boost",value:2}]);
  boost.state = "2";
  card.render();
  await click("boost");
  assert.equal(calls.pop()[2].value, 0);
  room.state = boost.state = "unavailable";
  card.render();
  for (const id of ["minus","plus","boost"]) assert.equal(elements.get(id).disabled,true);
  console.log("Compact card controls passed");
}
test().catch(error => {console.error(error); process.exitCode = 1;});
