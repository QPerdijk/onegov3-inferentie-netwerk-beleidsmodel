// Beleidsmodel-dashboard. Leest drie bestanden die beleidsmodel/dashboard_data.py maakt:
// kpi (netwerkmetrics per scenario en combinatie), org (per organisatie) en tijd (per uur).
// Berekende waarden (zichtbaar in Sources).
dash.calc('extern_totaal', {
  inputs: ['tijd'],
  title: 'Extern ingekocht per week',
  description: 'Som over de uren van de extern ingekochte referentie-GPU\'s, alle organisaties samen, per scenario en variant.',
  fn: (tijd) => {
    const m = d3.rollup(tijd.filter((r) => r.organisatie === 'alle overheden'),
      (v) => d3.sum(v, (r) => +r.extern_ref_gpus), (r) => r.sid, (r) => r.variant);
    const out = [];
    m.forEach((byV, sid) => byV.forEach((tot, variant) => out.push({ sid, variant, totaal_ref_gpu_uur: Math.round(tot * 10) / 10 })));
    return out;
  },
});
dash.calc('score_gem', {
  inputs: ['kpi'],
  title: 'Gemiddelde totaalscore',
  description: 'Gemiddelde van de totaalscore over de vier scenario\'s, per hefboomcombinatie.',
  fn: (kpi) => Array.from(d3.rollup(kpi, (v) => d3.mean(v, (r) => +r.totaalscore), (r) => r.beleid),
    ([beleid, gemiddeld]) => ({ beleid, gemiddeld: Math.round(gemiddeld * 1000) / 1000 })),
});

(function () {
  const ORGS = ['ministerie', 'uitvoering', 'provincie', 'gemeenten'];
  const state = { sc: 'S0', variant: 'beste' };
  const DRAWINGS = ['takeaway', 'bestname', 'kv', 'kd', 'load', 'stack', 'orgload', 'extern', 'exttot', 'orgtable', 'geentable', 'rank'];
  const num = (v) => (v === null || v === undefined || v === '' ? NaN : +v);
  const fmt = (v, d) => (isNaN(v) ? '—' : v.toLocaleString('nl-NL', { minimumFractionDigits: d, maximumFractionDigits: d }));
  const parseT = d3.timeParse('%Y-%m-%dT%H:%M');
  const fmtT = d3.timeFormat('%a %d-%m %H:%M');
  const enc = (s) => encodeURIComponent(s);
  const orgColor = (o) => dash.colors[ORGS.indexOf(o) % dash.colors.length];
  const swatch = { nul: 'var(--cds-chart-muted)', beste: () => 'var(--color-fg)', extern: () => dash.colors[4 % dash.colors.length] };

  // Kleur van de legenda's (alleen stijl).
  document.querySelectorAll('[data-sw]').forEach((el) => {
    const k = el.getAttribute('data-sw');
    el.style.background = k === 'nul' ? swatch.nul : k === 'beste' ? swatch.beste() : k === 'extern' ? swatch.extern() : orgColor(k);
  });

  // Keuzes: alleen luisteren en tekenen.
  const redraw = () => DRAWINGS.forEach((n) => dash.draw(n));
  document.querySelectorAll('#bm-scenario').forEach((sel) => {
    sel.value = state.sc;
    sel.addEventListener('change', () => { state.sc = sel.value; redraw(); });
  });
  document.querySelectorAll('#bm-variant').forEach((sel) => {
    sel.value = state.variant;
    sel.addEventListener('change', () => { state.variant = sel.value; dash.draw('orgload'); });
  });

  const kpiRow = (flag) => {
    const k = dash.data('kpi');
    if (k.status !== 'ok') return null;
    return k.data.find((r) => r.sid === state.sc && r[flag] === 'ja') || null;
  };

  dash.draw('bestname', (el) => {
    const b = kpiRow('is_beste');
    el.textContent = b ? b.beleid : '—';
    if (b) { el.setAttribute('data-field', 'beleid'); el.setAttribute('data-where', `sid=${enc(b.sid)}&is_beste=ja`); }
  });

  dash.draw('kv', (el) => {
    const k = el.getAttribute('data-k');
    const flag = el.getAttribute('data-v') === 'nul' ? 'is_nul' : 'is_beste';
    const r = kpiRow(flag);
    const d = el.hasAttribute('data-d') ? +el.getAttribute('data-d') : 1;
    el.textContent = r ? fmt(num(r[k]), d) : '—';
    el.setAttribute('data-source', 'kpi');
    el.setAttribute('data-field', k);
    el.setAttribute('data-where', `sid=${enc(state.sc)}&${flag}=ja`);
  });

  dash.draw('kd', (el) => {
    const k = el.getAttribute('data-k');
    const dir = +el.getAttribute('data-dir');
    const eps = +el.getAttribute('data-eps');
    const n = kpiRow('is_nul'), b = kpiRow('is_beste');
    el.classList.remove('bm-good', 'bm-bad', 'bm-same');
    if (!n || !b) { el.textContent = '—'; return; }
    const diff = num(b[k]) - num(n[k]);
    if (Math.abs(diff) <= eps) { el.textContent = 'gelijk'; el.classList.add('bm-same'); return; }
    const beter = diff * dir > 0;
    el.textContent = beter ? 'beter' : 'slechter';
    el.classList.add(beter ? 'bm-good' : 'bm-bad');
  });

  dash.draw('takeaway', (el) => {
    const n = kpiRow('is_nul'), b = kpiRow('is_beste');
    el.replaceChildren();
    if (!n || !b) { el.textContent = '—'; return; }
    const span = (row, flag, field, d, suffix) => {
      const s = document.createElement('span');
      s.textContent = fmt(num(row[field]), d) + (suffix || '');
      s.setAttribute('data-source', 'kpi');
      s.setAttribute('data-field', field);
      s.setAttribute('data-where', `sid=${enc(state.sc)}&${flag}=ja`);
      return s;
    };
    const t = (s) => document.createTextNode(s);
    const p95 = num(b.p95_belasting_pct) < num(n.p95_belasting_pct) - 0.5;
    el.append(
      t(`${n.scenario}: met ${b.beleid} `),
      t(p95 ? 'daalt de P95-belasting van ' : 'blijft de P95-belasting '),
      ...(p95 ? [span(n, 'is_nul', 'p95_belasting_pct', 0, '%'), t(' naar '), span(b, 'is_beste', 'p95_belasting_pct', 0, '%')]
        : [span(b, 'is_beste', 'p95_belasting_pct', 0, '%')]),
      t(', zit een organisatie nog '), span(b, 'is_beste', 'kwartieren_zonder_headroom_pct', 0, '%'),
      t(' van de kwartieren boven 90% (was '), span(n, 'is_nul', 'kwartieren_zonder_headroom_pct', 0, '%'),
      t(') en is '), span(b, 'is_beste', 'interactief_binnen_10s_pct', 0, '%'),
      t(' van de chat binnen 10 seconden klaar (was '), span(n, 'is_nul', 'interactief_binnen_10s_pct', 0, '%'), t(').'),
    );
  });

  // ---- lijngrafiek met tooltip --------------------------------------------------------------
  function lines(el, series, opt) {
    el.replaceChildren();
    const W = Math.max(280, el.clientWidth), H = 260;
    const m = { t: 10, r: 12, b: 28, l: 44 };
    const all = series.flatMap((s) => s.points);
    if (!all.length) { el.textContent = '—'; return; }
    const x = d3.scaleTime().domain(d3.extent(all, (p) => p.t)).range([m.l, W - m.r]);
    const ymax = opt.ymax || Math.max(1, d3.max(all, (p) => p.v)) * 1.1;
    const y = d3.scaleLinear().domain([0, ymax]).nice().range([H - m.b, m.t]);
    const svg = d3.select(el).append('svg').attr('width', W).attr('height', H)
      .attr('role', 'img').attr('aria-label', opt.label);
    svg.append('g').attr('transform', `translate(0,${H - m.b})`)
      .call(d3.axisBottom(x).ticks(W < 520 ? 4 : 7).tickFormat(d3.timeFormat('%a %d-%m')))
      .call((g) => g.select('.domain').style('stroke', 'var(--cds-chart-axis)'))
      .call((g) => g.selectAll('line').style('stroke', 'var(--cds-chart-axis)'));
    svg.append('g').attr('transform', `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(5).tickSize(-(W - m.l - m.r)))
      .call((g) => g.select('.domain').remove())
      .call((g) => g.selectAll('line').style('stroke', 'var(--cds-chart-grid)'));
    if (opt.ref !== undefined && opt.ref <= ymax) {
      svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(opt.ref)).attr('y2', y(opt.ref))
        .style('stroke', 'var(--cds-chart-reference)').style('stroke-dasharray', '3 3');
    }
    const line = d3.line().x((p) => x(p.t)).y((p) => y(p.v));
    series.forEach((s) => {
      svg.append('path').datum(s.points).attr('d', line).style('fill', 'none')
        .style('stroke', s.color).style('stroke-width', s.width || 1.5)
        .style('stroke-dasharray', s.dash || null).style('opacity', s.opacity || 1);
    });
    const tip = document.createElement('div');
    tip.className = 'bm-tip';
    tip.hidden = true;
    el.append(tip);
    const times = series[0].points.map((p) => p.t);
    const cursor = svg.append('line').attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--cds-chart-axis)').style('visibility', 'hidden');
    svg.append('rect').attr('x', m.l).attr('y', m.t).attr('width', W - m.l - m.r).attr('height', H - m.t - m.b)
      .style('fill', 'transparent')
      .on('pointermove', (ev) => {
        const [px] = d3.pointer(ev);
        const i = Math.max(0, Math.min(times.length - 1, d3.bisectCenter(times, x.invert(px))));
        cursor.attr('x1', x(times[i])).attr('x2', x(times[i])).style('visibility', 'visible');
        tip.replaceChildren();
        const h = document.createElement('div'); h.className = 'bm-tip-h'; h.textContent = fmtT(times[i]); tip.append(h);
        series.forEach((s) => {
          const p = s.points[i]; if (!p) return;
          const row = document.createElement('div');
          const sw = document.createElement('i'); sw.className = 'bm-sw'; sw.style.background = s.color; sw.style.marginRight = '6px';
          row.append(sw, document.createTextNode(`${s.name}: ${fmt(p.v, opt.digits ?? 0)}${opt.unit || ''}`));
          tip.append(row);
        });
        tip.hidden = false;
        const left = x(times[i]) + 12;
        tip.style.left = (left + tip.offsetWidth > W ? x(times[i]) - tip.offsetWidth - 12 : left) + 'px';
        tip.style.top = m.t + 'px';
      })
      .on('pointerleave', () => { tip.hidden = true; cursor.style('visibility', 'hidden'); });
  }

  const tijdRows = () => {
    const t = dash.data('tijd');
    return t.status === 'ok' ? t : null;
  };
  const pts = (rows, field) => rows.map((r) => ({ t: parseT(r.tijd), v: num(r[field]) }));
  function chartState(el, t) {
    const st = dash.data('tijd').status;
    if (st !== 'loading') el.classList.remove('dash-skeleton');
    if (!t) { el.replaceChildren(); el.textContent = st === 'error' ? 'Deze grafiek kon niet laden.' : '—'; return false; }
    return true;
  }

  dash.draw('load', (el) => {
    const t = tijdRows();
    if (!chartState(el, t)) return;
    const sel = (v) => t.data.filter((r) => r.sid === state.sc && r.variant === v && r.organisatie === 'alle overheden');
    lines(el, [
      { name: 'nulmeting', color: swatch.nul, dash: '4 3', points: pts(sel('nulmeting'), 'bezetting_pct') },
      { name: 'beste', color: swatch.beste(), width: 2, points: pts(sel('beste'), 'bezetting_pct') },
    ], { ymax: 100, ref: 90, unit: '%', label: 'GPU-belasting van alle overheden per uur, nulmeting en beste combinatie' });
  });

  // ---- gestapeld vlak: GPU's in gebruik per organisatie + extern -----------------------------
  function stacked(el, layers, opt) {
    el.replaceChildren();
    const W = Math.max(280, el.clientWidth), H = 260;
    const m = { t: 10, r: 12, b: 28, l: 44 };
    const n = layers[0] ? layers[0].points.length : 0;
    if (!n) { el.textContent = '—'; return; }
    const times = layers[0].points.map((p) => p.t);
    const tops = [];
    let acc = new Array(n).fill(0);
    layers.forEach((L) => {
      const lo = acc, hi = acc.map((a, i) => a + (isNaN(L.points[i]?.v) ? 0 : L.points[i].v));
      tops.push({ ...L, lo, hi }); acc = hi;
    });
    const x = d3.scaleTime().domain(d3.extent(times)).range([m.l, W - m.r]);
    const y = d3.scaleLinear().domain([0, Math.max(opt.ymax || 0, opt.ref || 0, d3.max(acc)) * 1.05]).nice().range([H - m.b, m.t]);
    const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img').attr('aria-label', opt.label);
    svg.append('g').attr('transform', `translate(0,${H - m.b})`)
      .call(d3.axisBottom(x).ticks(W < 520 ? 4 : 7).tickFormat(d3.timeFormat('%a %d-%m')))
      .call((g) => g.select('.domain').style('stroke', 'var(--cds-chart-axis)'))
      .call((g) => g.selectAll('line').style('stroke', 'var(--cds-chart-axis)'));
    svg.append('g').attr('transform', `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(5).tickSize(-(W - m.l - m.r)))
      .call((g) => g.select('.domain').remove())
      .call((g) => g.selectAll('line').style('stroke', 'var(--cds-chart-grid)'));
    tops.forEach((L) => {
      const area = d3.area().x((_, i) => x(times[i])).y0((_, i) => y(L.lo[i])).y1((_, i) => y(L.hi[i]));
      svg.append('path').datum(times).attr('d', area).style('fill', L.color).style('opacity', 0.85)
        .style('stroke', 'var(--color-panel)').style('stroke-width', 0.5);
    });
    if (opt.ref !== undefined) {
      svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(opt.ref)).attr('y2', y(opt.ref))
        .style('stroke', 'var(--cds-chart-reference)').style('stroke-dasharray', '3 3');
    }
    const tip = document.createElement('div'); tip.className = 'bm-tip'; tip.hidden = true; el.append(tip);
    const cursor = svg.append('line').attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--cds-chart-axis)').style('visibility', 'hidden');
    svg.append('rect').attr('x', m.l).attr('y', m.t).attr('width', W - m.l - m.r).attr('height', H - m.t - m.b)
      .style('fill', 'transparent')
      .on('pointermove', (ev) => {
        const [px] = d3.pointer(ev);
        const i = Math.max(0, Math.min(n - 1, d3.bisectCenter(times, x.invert(px))));
        cursor.attr('x1', x(times[i])).attr('x2', x(times[i])).style('visibility', 'visible');
        tip.replaceChildren();
        const h = document.createElement('div'); h.className = 'bm-tip-h'; h.textContent = fmtT(times[i]); tip.append(h);
        tops.slice().reverse().forEach((L) => {
          const row = document.createElement('div');
          const sw = document.createElement('i'); sw.className = 'bm-sw'; sw.style.background = L.color; sw.style.marginRight = '6px';
          row.append(sw, document.createTextNode(`${L.name}: ${fmt(L.hi[i] - L.lo[i], 1)} GPU`));
          tip.append(row);
        });
        const tot = document.createElement('div'); tot.className = 'bm-tip-h';
        tot.textContent = `totaal: ${fmt(acc[i], 1)} GPU (eigen capaciteit ${fmt(opt.ref, 0)})`; tip.append(tot);
        tip.hidden = false;
        const left = x(times[i]) + 12;
        tip.style.left = (left + tip.offsetWidth > W ? x(times[i]) - tip.offsetWidth - 12 : left) + 'px';
        tip.style.top = m.t + 'px';
      })
      .on('pointerleave', () => { tip.hidden = true; cursor.style('visibility', 'hidden'); });
  }

  dash.draw('stack', (el) => {
    const t = tijdRows();
    if (!chartState(el, t)) return;
    const v = el.getAttribute('data-variant');
    const rows = (o) => t.data.filter((r) => r.sid === state.sc && r.variant === v && r.organisatie === o);
    // Zelfde y-as voor alle varianten (nulmeting, beste, geen delen): hoogste totaal in dit scenario.
    const tot = d3.rollup(t.data.filter((r) => r.sid === state.sc && r.organisatie !== 'alle overheden'),
      (g) => d3.sum(g, (r) => num(r.gpus_in_gebruik) + num(r.extern_ref_gpus)), (r) => r.variant, (r) => r.tijd);
    const ymax = d3.max(Array.from(tot.values()).flatMap((mp) => Array.from(mp.values())));
    const layers = ORGS.map((o) => ({ name: o, color: orgColor(o), points: pts(rows(o), 'gpus_in_gebruik') }));
    layers.push({ name: 'extern ingekocht', color: swatch.extern(), points: pts(rows('alle overheden'), 'extern_ref_gpus') });
    stacked(el, layers, { ref: 27, ymax, label: `Opgeteld GPU-gebruik per organisatie, gestapeld, met externe inkoop (${v})` });
  });

  dash.draw('orgload', (el) => {
    const t = tijdRows();
    if (!chartState(el, t)) return;
    lines(el, ORGS.map((o) => ({
      name: o, color: orgColor(o),
      points: pts(t.data.filter((r) => r.sid === state.sc && r.variant === state.variant && r.organisatie === o), 'bezetting_pct'),
    })), { ymax: 100, ref: 90, unit: '%', label: `GPU-belasting per organisatie per uur (${state.variant})` });
  });

  dash.draw('extern', (el) => {
    const t = tijdRows();
    if (!chartState(el, t)) return;
    const s = [];
    ORGS.forEach((o) => ['nulmeting', 'beste'].forEach((v) => s.push({
      name: `${o} (${v})`, color: orgColor(o), dash: v === 'nulmeting' ? '4 3' : null, opacity: v === 'nulmeting' ? 0.7 : 1,
      points: pts(t.data.filter((r) => r.sid === state.sc && r.variant === v && r.organisatie === o), 'extern_ref_gpus'),
    })));
    lines(el, s, { unit: ' GPU', digits: 2, label: 'Extern ingekochte referentie-GPU\'s per organisatie per uur' });
  });

  dash.draw('exttot', (el) => {
    const c = dash.data('extern_totaal');
    const v = el.getAttribute('data-variant');
    const row = c.status === 'ok' ? c.data.find((r) => r.sid === state.sc && r.variant === v) : null;
    el.textContent = row ? fmt(row.totaal_ref_gpu_uur, 0) : '—';
    el.setAttribute('data-source', 'extern_totaal');
    el.setAttribute('data-field', 'totaal_ref_gpu_uur');
    el.setAttribute('data-where', `sid=${enc(state.sc)}&variant=${enc(v)}`);
  });

  dash.draw('orgtable', (tbody) => {
    const o = dash.data('org');
    tbody.replaceChildren();
    if (o.status !== 'ok') {
      const tr = document.createElement('tr'); const td = document.createElement('td'); td.colSpan = 12;
      td.textContent = o.status === 'error' ? 'Deze tabel kon niet laden.' : '—'; tr.append(td); tbody.append(tr); return;
    }
    const fields = ['bezetting_gem_pct', 'bezetting_p95_pct', 'kwartieren_vol_pct', 'chat_binnen_10s_pct', 'kritiek_binnen_5s_pct',
      'gemiste_deadlines', 'tokens_bij_andere_overheid_pct', 'tokens_extern_pct', 'netto_uitgeleend_gpu_uur', 'kosten_eur'];
    const digits = { gemiste_deadlines: 0, kosten_eur: 0, netto_uitgeleend_gpu_uur: 0 };
    ORGS.forEach((org) => [['is_nul', 'nulmeting'], ['is_beste', 'beste']].forEach(([flag, label]) => {
      const r = o.data.find((x) => x.sid === state.sc && x.organisatie === org && x[flag] === 'ja');
      if (!r) return;
      const tr = document.createElement('tr');
      tr.setAttribute('data-key', enc(r.rij));
      const c0 = document.createElement('td'); c0.textContent = label === 'nulmeting' ? org : '';
      const c1 = document.createElement('td'); c1.textContent = label;
      if (label === 'beste') c1.style.fontWeight = 'var(--cds-font-weight-medium)';
      else c1.style.color = 'var(--color-fg-muted)';
      tr.append(c0, c1);
      fields.forEach((f) => { const td = document.createElement('td'); td.textContent = fmt(num(r[f]), digits[f] ?? 1); tr.append(td); });
      tbody.append(tr);
    }));
  });

  dash.draw('geentable', (tbody) => {
    const g = dash.data('geen');
    tbody.replaceChildren();
    if (g.status !== 'ok') {
      const tr = document.createElement('tr'); const td = document.createElement('td'); td.colSpan = 9;
      td.textContent = g.status === 'error' ? 'Deze tabel kon niet laden.' : '—'; tr.append(td); tbody.append(tr); return;
    }
    // [veld, decimalen, richting: +1 hoger is beter, -1 lager is beter]
    const fields = [['p95_belasting_pct', 0, -1], ['kwartieren_zonder_headroom_pct', 0, -1], ['interactief_binnen_10s_pct', 1, 1],
      ['chat_gemeenten_binnen_10s_pct', 1, 1], ['kritiek_binnen_5s_pct', 1, 1], ['gemiste_batch_deadlines', 0, -1],
      ['aandeel_extern_tokens_pct', 1, -1], ['kosten_totaal_eur', 0, -1]];
    const ref = g.data.find((x) => x.sid === state.sc && x.variant === 'geen delen');
    ['geen delen', 'nulmeting', 'beste'].forEach((v) => {
      const r = g.data.find((x) => x.sid === state.sc && x.variant === v);
      if (!r) return;
      const tr = document.createElement('tr');
      tr.setAttribute('data-key', enc(r.rij));
      const c0 = document.createElement('td');
      c0.textContent = v === 'geen delen' ? 'geen delen (ieder voor zich)' : v === 'nulmeting' ? 'nulmeting (delen zonder regels)' : `beste (${r.beleid})`;
      if (v === 'beste') c0.style.fontWeight = 'var(--cds-font-weight-medium)';
      tr.append(c0);
      fields.forEach(([f, d, dir]) => {
        const td = document.createElement('td');
        td.textContent = fmt(num(r[f]), d);
        if (ref && v !== 'geen delen') {
          const diff = (num(r[f]) - num(ref[f])) * dir;
          const eps = f === 'kosten_totaal_eur' ? 25 : 0.5;
          if (Math.abs(diff) > eps) td.classList.add(diff > 0 ? 'bm-good' : 'bm-bad');
        }
        tr.append(td);
      });
      tbody.append(tr);
    });
  });

  dash.draw('rank', (el) => {
    const k = dash.data('kpi'), g = dash.data('score_gem');
    el.replaceChildren();
    if (k.status !== 'ok' || g.status !== 'ok') { el.textContent = k.status === 'error' ? 'De ranglijst kon niet laden.' : '—'; return; }
    const sids = ['S0', 'S1', 'S2', 'S3'];
    const namen = { S0: 'S0 gewone week', S1: 'S1 uitval ministerie', S2: 'S2 aangifte', S3: 'S3 vraag ×2' };
    const pols = g.data.slice().sort((a, b) => b.gemiddeld - a.gemiddeld).map((r) => r.beleid);
    const grid = document.createElement('div');
    grid.className = 'bm-rank';
    grid.style.gridTemplateColumns = `minmax(190px, 1.4fr) repeat(${sids.length + 1}, minmax(80px, 1fr))`;
    const cell = (txt, cls) => { const d = document.createElement('div'); d.className = cls; d.textContent = txt; grid.append(d); return d; };
    cell('Combinatie (headroom | venster | grootte)', 'bm-rh');
    sids.forEach((s) => { const d = cell(namen[s], 'bm-rh bm-rc'); if (s === state.sc) d.style.textDecoration = 'underline'; });
    cell('gemiddeld', 'bm-rh bm-rc');
    const bg = (v) => `color-mix(in srgb, ${v >= 0 ? 'var(--color-ok)' : 'var(--color-bad)'} ${Math.min(70, Math.abs(v) / 0.6 * 70)}%, transparent)`;
    pols.forEach((p) => {
      const nul = k.data.find((r) => r.beleid === p && r.is_nul === 'ja');
      cell(p + (nul ? '  (nulmeting)' : ''), 'bm-rl');
      sids.forEach((s) => {
        const r = k.data.find((x) => x.sid === s && x.beleid === p);
        if (!r) { cell('—', 'bm-rc'); return; }
        const v = num(r.totaalscore);
        const d = document.createElement('div');
        d.className = 'bm-rc' + (r.is_beste === 'ja' && s === state.sc ? ' bm-sel' : '');
        d.style.background = bg(v);
        const sp = document.createElement('span');
        sp.textContent = (v > 0 ? '+' : '') + fmt(v, 2);
        sp.setAttribute('data-source', 'kpi'); sp.setAttribute('data-field', 'totaalscore');
        sp.setAttribute('data-where', `sid=${enc(s)}&beleid=${enc(p)}`);
        d.append(sp, document.createTextNode((r.toelaatbaar === 'nee' ? ' ✕' : '') + (r.is_beste === 'ja' ? ' ★' : '')));
        grid.append(d);
      });
      const gr = g.data.find((r) => r.beleid === p);
      const d = document.createElement('div'); d.className = 'bm-rc'; d.style.background = bg(gr.gemiddeld);
      const sp = document.createElement('span'); sp.textContent = (gr.gemiddeld > 0 ? '+' : '') + fmt(gr.gemiddeld, 2);
      sp.setAttribute('data-source', 'score_gem'); sp.setAttribute('data-field', 'gemiddeld'); sp.setAttribute('data-where', `beleid=${enc(p)}`);
      d.append(sp); grid.append(d);
    });
    el.append(grid);
  });
})();
