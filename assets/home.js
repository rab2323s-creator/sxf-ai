// The compact model index contains reviewed, effective standard rates per million tokens.
(() => {
  const byId = id => document.getElementById(id);
  const picker = byId('cost-model');
  const input = byId('cost-input');
  const output = byId('cost-output');
  const currency = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'});
  const rate = new Intl.NumberFormat('en-US', {maximumFractionDigits: 6});
  const requests = 10000;

  // Each wire represents 1/200 of the bill. Draw once, then recolor on input.
  function drawRing() {
    const group = byId('strands');
    return Array.from({length: 200}, (_, i) => {
      const angle = i * 1.8;
      const t = angle * Math.PI / 180;
      const wire = document.createElementNS('http://www.w3.org/2000/svg', 'ellipse');
      const tilt = 38 + 28 * Math.sin(3 * t + 0.4);
      const width = 76 + 21 * Math.cos(2 * t - 0.9);
      wire.setAttribute('rx', width);
      wire.setAttribute('ry', 34 + 14 * Math.sin(3 * t));
      wire.setAttribute('transform', `rotate(${-90 - angle}) translate(194) rotate(${tilt})`);
      group.append(wire);
      return wire;
    });
  }

  function tokens(slider, label) {
    const value = slider.valueAsNumber;
    const percent = 100 * (value - slider.min) / (slider.max - slider.min);
    slider.style.setProperty('--fill', percent + '%');
    byId(label).textContent = value.toLocaleString('en-US');
    return value;
  }

  function start({models}) {
    const choices = models.filter(model => {
      const rates = model.standard_rate;
      return model.calculator_eligible && model.lifecycle.status === 'current' &&
        model.pricing_basis.meter === 'tokens' && model.pricing_status === 'official-paid' &&
        Number.isFinite(rates?.input) && Number.isFinite(rates?.output) &&
        rates.input >= 0 && rates.output >= 0 && rates.input + rates.output > 0;
    }).sort((a, b) => a.provider.localeCompare(b.provider) || a.model.localeCompare(b.model));
    if (!choices.length) throw new Error('No current token rates');

    for (const model of choices) {
      picker.add(new Option(model.provider + ' / ' + model.model, model.model_id));
    }
    const preferred = choices.find(model => model.model_id === 'gpt-6-sol');
    if (preferred) picker.value = preferred.model_id;
    const wires = drawRing();

    function update() {
      const model = choices[picker.selectedIndex];
      const rates = model.standard_rate;
      const workload = {
        model: model.model_id, input: tokens(input, 'input-amount'), output: tokens(output, 'output-amount'),
        cached: 0, requests, date: new Date().toISOString().slice(0, 10)
      };
      const incoming = workload.input * requests * rates.input / 1e6;
      const outgoing = workload.output * requests * rates.output / 1e6;
      const total = incoming + outgoing;
      const share = Math.round(wires.length * incoming / total);
      wires.forEach((wire, i) => wire.classList.toggle('incoming', i < share));
      const price = currency.format(total);
      byId('monthly-total').textContent = price;
      byId('monthly-total').classList.toggle('long-price', price.length > 8);
      byId('input-cost').textContent = currency.format(incoming);
      byId('output-cost').textContent = currency.format(outgoing);
      byId('rate-source').href = model.sxf_url;
      byId('rates').textContent = `$${rate.format(rates.input)} in · $${rate.format(rates.output)} out per 1M tokens`;
      byId('calculate').href = '/tools/ai-model-cost-calculator/?' + SXFWorkloadPrefill.query(workload);
    }

    update();
    document.querySelector('.workload').addEventListener('input', update);
    document.querySelector('.workload').hidden = false;
    document.querySelector('.orbit-chart').hidden = false;
  }

  fetch('./data/model-index.json', {priority: 'low'})
    .then(response => {
      if (!response.ok) throw new Error('Model index unavailable');
      return response.json();
    })
    .then(start)
    .catch(() => {
      // Keep the published pricing and calculator links usable without the index.
      byId('calculate').textContent = 'Check rates in cost calculator';
    });
})();
