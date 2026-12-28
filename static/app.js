'use strict';
const $ = id => document.getElementById(id);
let examples = [];
let checkpoint = null;
let checkpointText = null;
let busy = false;
const readable = s => String(s).replace(/_/g, ' ');
const addText = (parent, tag, value, className) => {
  const element = document.createElement(tag);
  element.textContent = value;
  if (className) element.className = className;
  parent.append(element);
  return element;
};
function refreshButtons() {
  $('run').disabled = busy;
  $('resume').disabled = busy || !checkpoint || checkpointText !== $('document').value;
}
function resetCheckpoint() { checkpoint = null; checkpointText = null; refreshButtons(); }
$('document').addEventListener('input', resetCheckpoint);
$('example').addEventListener('change', () => {
  const selected = examples.find(e => e.case_id === $('example').value);
  if (selected) $('document').value = selected.text;
  resetCheckpoint();
});
function render(result) {
  $('status').textContent = result.status.toUpperCase();
  $('outcome').textContent = result.routing ? readable(result.routing.outcome) : (result.status === 'paused' ? 'Paused at checkpoint' : 'Stopped');
  $('reason').textContent = result.routing ? result.routing.reasons.map(readable).join(' • ') : 'No route has been produced. Resume the paused workflow to continue.';
  $('kind').textContent = result.classification ? readable(result.classification.kind) : '—';
  $('steps').textContent = String(result.trace.length) + ' / 4';
  $('fallbacks').textContent = result.trace.filter(e => ['rejected','adapter_error'].includes(e.proposal)).length;
  $('fields').replaceChildren();
  const fields = Object.entries(result.extraction?.fields || {});
  if (!fields.length) addText($('fields'), 'div', 'No structured fields.', 'muted');
  for (const [key,val] of fields) {
    const div = document.createElement('div');
    addText(div, 'dt', readable(key)); addText(div, 'dd', val || '(empty)');
    $('fields').append(div);
  }
  $('diagnostics').replaceChildren();
  if (!result.validation) addText($('diagnostics'), 'span', 'Validation not reached.', 'muted');
  else {
    for (const error of result.validation.errors) addText($('diagnostics'), 'span', readable(error), 'badge error');
    for (const review of result.validation.review_reasons) addText($('diagnostics'), 'span', readable(review), 'badge warn');
    if (!result.validation.errors.length && !result.validation.review_reasons.length) addText($('diagnostics'), 'span','All demo checks passed', 'badge');
  }
  $('trace').replaceChildren();
  for (const event of result.trace) {
    const tr = document.createElement('tr');
    for (const v of [event.step, readable(event.stage), readable(event.proposal), event.guard_reason ? readable(event.guard_reason) : '—', readable(event.result_summary), event.duration_ms.toFixed(3)]) addText(tr,'td',v);
    $('trace').append(tr);
  }
  $('json').textContent = JSON.stringify(result, null, 2);
}
async function perform(resume = false) {
  const text = $('document').value;
  if (!text.length) { $('message').textContent = 'Provide an example document first.'; return; }
  if (resume && (!checkpoint || text !== checkpointText)) { $('message').textContent='Document changed. Run a new workflow.'; return; }
  busy = true; refreshButtons();
  $('message').textContent = resume ? 'Replaying and resuming…' : 'Running…';
  const mode = $('mode').value;
  const payload = {text, mode};
  if (resume) payload.resume_from = checkpoint;
  else if ($('pause').value) payload.pause_after = Number($('pause').value);
  try {
    const response = await fetch('/api/run', {method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const result = await response.json();
    if (!response.ok) throw new Error('Workflow input rejected.');
    render(result);
    checkpoint = result.checkpoint;
    checkpointText = result.checkpoint ? text : null;
    $('message').textContent = result.status === 'paused' ? 'Checkpoint retained in this tab. Resume with the unchanged document.' : 'Run complete. No external action occurred.';
  } catch (err) {
    $('message').textContent = 'Could not complete the local request. Check the server and input.';
  } finally { busy=false; refreshButtons(); }
}
$('run').addEventListener('click', () => perform(false));
$('resume').addEventListener('click', () => perform(true));
async function load() {
  try {
    const response = await fetch('/api/examples');
    if (!response.ok) throw new Error();
    examples = await response.json();
    for (const example of examples) {
      const option = document.createElement('option');
      option.value = example.case_id;
      option.textContent = example.case_id.replace(/-/g,' ');
      $('example').append(option);
    }
    if (examples.length) {
      $('example').value = examples[0].case_id;
      $('document').value = examples[0].text;
    }
  } catch (_) { $('message').textContent='Examples unavailable. Enter a synthetic document manually.'; }
}
load();

async function loadEvaluation() {
  try {
    const response=await fetch('/api/evaluation');
    if (!response.ok) throw new Error();
    const report=await response.json();
    $('eval-cases').textContent=report.cases;
    $('eval-runs').textContent=report.runs;
    $('eval-baseline').textContent=(100*report.comparison_header_only_routing_accuracy).toFixed(2)+'%';
    $('eval-table').replaceChildren();
    for (const [mode, row] of Object.entries(report.per_mode)) {
      const tr=document.createElement('tr');
      for (const v of [readable(mode), (100*row.routing_accuracy).toFixed(1)+'%',row.unexpected_ready_count,row.fallback_steps,row.max_steps]) addText(tr,'td',v);
      $('eval-table').append(tr);
    }
  } catch (_) { $('eval-note').textContent='Evaluation snapshot unavailable. Run python -m agentlab evaluate locally.'; }
}
loadEvaluation();
