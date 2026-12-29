// Service and state tests without a live Home Assistant instance.
const assert = require("node:assert/strict");
const elements = new Map();
global.HTMLElement = class {
  attachShadow() {
    this.shadowRoot = {
      set innerHTML(html) {
        for (const [,id] of html.matchAll(/id="(\w+)"/g)) {
          elements.set(id, {style:{}, classList:{toggle(){}}, setAttribute(){}});
        }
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
  card.hass = {
    states: {"number.room":room, "number.boost":boost},
    callService: (...args) => calls.push(args)
  };
  for (let i=0; i<4; i++) await card.handle("plus");
  assert.equal(calls.length, 0);
  assert.equal(elements.get("target").textContent, "21.2 °C");
  await card.handle("apply");
  assert.deepEqual(calls.pop(), ["number","set_value",{entity_id:"number.room",value:21.2}]);
  room.attributes.requested_celsius = 21.2;
  room.attributes.confirmed_celsius = 20.3;
  card.render();
  await card.handle("cancel");
  assert.equal(calls.pop()[2].value, 20.3);
  await card.handle("h2");
  await card.handle("boost");
  assert.equal(calls.length,0);
  window.confirm = () => true;
  await card.handle("boost");
  assert.deepEqual(calls.pop(), ["number","set_value",{entity_id:"number.boost",value:2}]);
  boost.state = "2";
  card.render();
  await card.handle("boost");
  assert.equal(calls.pop()[2].value, 0);
  room.state = boost.state = "unavailable";
  card.render();
  for (const id of ["minus","plus","boost"]) assert.equal(elements.get(id).disabled,true);
  console.log("Compact card controls passed");
}
test().catch(error => {console.error(error); process.exitCode = 1;});
