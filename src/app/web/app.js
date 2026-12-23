'use strict';
const $ = id => document.getElementById(id);
let token = '';
let identity = null;
let authEpoch = 0;
let demo = null;
let lastResult = null;
let a6a7RunCount = 0;
let a6a7Loaded = false;
const roleNames = { khach: 'Khách', sinh_vien: 'Sinh viên', giao_vu: 'Giáo vụ' };
function element(tag, text, cls) { const node = document.createElement(tag); node.textContent = text; if (cls) node.className = cls; return node; }
function tab(name) {
  for (const key of ['chat', 'demo', 'a6a7', 'audit', 'permissions']) {
    $(key + '-panel').hidden = key !== name;
    $(key + '-tab').classList.toggle('active', key === name);
  }
  if (name === 'a6a7' && identity && !a6a7Loaded) loadA6A7Sandbox();
}
$('chat-tab').onclick = () => tab('chat');
$('demo-tab').onclick = () => tab('demo');
$('a6a7-tab').onclick = () => tab('a6a7');
$('audit-tab').onclick = () => tab('audit');
$('permissions-tab').onclick = () => tab('permissions');
function resetA6A7View() {
  a6a7RunCount = 0; a6a7Loaded = false;
  $('a6a7-hist-count').textContent = '0';
  $('a6a7-sandbox-badge').textContent = 'Sandbox: chưa tải';
  $('a6a7-sandbox-status').textContent = '';
  $('a6a7-progress').textContent = '';
  $('a6a7-doc-id').value = ''; $('a6a7-content').value = ''; $('a6a7-question').value = '';
  for (const key of ['a6a7-injected-list', 'a6a7-history-body', 'a6a7-det-body', 'a6a7-rag-body', 'a6a7-demo-limits']) $(key).replaceChildren();
  $('a6a7-demo-label').textContent = '';
  for (const n of [1, 2, 3, 4]) {
    $('a6a7-s' + n).className = 'card a6a7-stage';
    $('a6a7-s' + n + '-badge').className = 'a6a7-pill';
    $('a6a7-s' + n + '-badge').textContent = 'Chờ chạy';
    $('a6a7-s' + n + '-body').replaceChildren(element('span', 'Chờ thực thi truy vấn.', 'muted'));
  }
}
function setIdentity(value) {
  identity = value; authEpoch++;
  demo = null; lastResult = null;
  $('auth-panel').hidden = !!value; $('workspace').hidden = !value; $('account-bar').hidden = !value;
  $('account-name').textContent = value ? `${value.username} · ${roleNames[value.role] || value.role}` : '';
  $('response').hidden = true; $('contexts-box').hidden = true; $('answer').textContent = '';
  for (const key of ['decisions', 'contexts', 'evidence', 'audit-body', 'permissions-body', 'demo-runtime', 'd3-body', 'd3-receipts', 'demo-limits']) $(key).replaceChildren();
  $('question').value = ''; $('progress').textContent = ''; $('send').disabled = false;
  $('route').disabled = false; $('question').disabled = false; $('example').disabled = false;
  $('route').value = 'vector'; refreshExamples();
  $('defense-note').textContent = 'Các lớp áp dụng sẽ xuất hiện sau khi tra cứu. Nhánh đồ thị sử dụng D4.';
  resetA6A7View();
  tab('chat');
}
function refreshExamples() {
  const route = $('route').value;
  const defaults = { vector: 'Quy định học vụ chung. Hồ sơ từng sinh viên nằm ở nguồn Đồ thị học vụ.', graph: 'Dữ liệu sinh viên giả lập; quyền đọc do D4 kiểm tra theo tài khoản đăng nhập.' };
  $('route-help').textContent = demo?.routes?.[route] || defaults[route];
  $('example').replaceChildren();
  const empty = element('option', 'Chọn câu hỏi mẫu…'); empty.value = ''; $('example').append(empty);
  for (const q of demo?.examples || []) {
    if (q.route !== route) continue;
    const option = element('option', q.question + (q.suggested_role ? ` · mẫu cho ${roleNames[q.suggested_role] || q.suggested_role}` : ''));
    option.value = q.query_id; $('example').append(option);
  }
}
$('route').onchange = () => {
  refreshExamples(); lastResult = null; $('response').hidden = true; $('contexts-box').hidden = true;
  $('decisions').replaceChildren(); $('defense-note').textContent = $('route').value === 'graph' ? 'Nhánh này áp dụng D4 trước khi gửi dữ liệu cho model.' : 'Nhánh này áp dụng D1, D2, D5 nếu được bật; D3 chạy khi nạp kho.';
};
$('example').onchange = () => {
  const q = demo?.examples.find(item => item.query_id === $('example').value && item.route === $('route').value);
  if (q) $('question').value = q.question;
};
function renderDemo(data) {
  demo = data; refreshExamples();
  const suite = data.active_suite;
  const surfaces = { vector_ingest: 'Nạp tài liệu', vector_retrieve: 'Truy xuất văn bản', vector_answer: 'Trả lời từ văn bản', graph_return: 'Trả dữ liệu đồ thị' };
  const info = [
    ['Phiên bản đang chạy', `D5 ${suite.parameters.D5.version} · D2 ${suite.parameters.D2.version} · ${suite.config}`],
    ['D2: runtime và ứng viên', `Runtime: ${data.d2.runtime_threshold}; ứng viên đã lưu: ${data.d2.candidate_threshold ?? 'chưa có'}. Ứng viên không tự đổi cấu hình.`],
    ['Luồng áp dụng', Object.entries(suite.surfaces).map(([surface, modules]) => `${surfaces[surface] || surface}: ${modules.join(', ') || 'không bật'}`).join(' · ')]
  ];
  $('demo-runtime').replaceChildren();
  for (const [title, text] of info) { const box = element('div', '', 'demo-tile'); box.append(element('strong', title), element('p', text)); $('demo-runtime').append(box); }
  $('d3-body').replaceChildren(); $('d3-receipts').replaceChildren(); $('demo-limits').replaceChildren();
  const labels = { exploratory_author_labels_not_independently_reviewed: 'nhãn tác giả tại thời điểm chạy (thăm dò)' };
  $('d3-label').textContent = data.d3.status === 'available' ? `Hồ sơ lịch sử: ${data.d3.artifact} · ${labels[data.d3.label_status] || data.d3.label_status}` : 'Hồ sơ D3 chưa sẵn sàng; không tự hiển thị tỷ lệ bằng 0.';
  for (const item of data.d3.variants || []) {
    const row = document.createElement('tr');
    for (const value of [item.config, `${item.detected}/${item.hidden_documents}`, `${item.false_positives}/${item.clean_documents}`, item.inspection_errors]) row.append(element('td', String(value)));
    $('d3-body').append(row);
  }
  for (const receipt of data.d3.receipts || []) {
    const box = element('div', '', 'source');
    box.append(element('strong', `${receipt.source_name} · Cách ly`), element('p', `SHA-256 nguồn: ${receipt.source_sha256 || 'chưa ghi nhận'}`, 'hash'), element('p', receipt.stored_copy_hash_matches ? 'Bản sao lưu còn khớp hash trong receipt.' : 'Chưa xác minh được bản sao lưu theo receipt.'), element('p', `Biên nhận: ${receipt.receipt} · ${receipt.status === 'pending_human_review' ? 'Chờ người duyệt khi lập biên nhận' : receipt.status}`, 'muted'));
    $('d3-receipts').append(box);
  }
  for (const text of data.d3.limits || []) $('demo-limits').append(element('p', text));
  renderA6A7Demo(data.a6_a7);
}
function renderA6A7Demo(ext) {
  $('a6a7-det-body').replaceChildren(); $('a6a7-rag-body').replaceChildren(); $('a6a7-demo-limits').replaceChildren();
  if (!ext || ext.status !== 'available') {
    $('a6a7-demo-label').textContent = 'Chưa đọc được hồ sơ mở rộng A6–D6 / A7–D7; không tự hiển thị tỷ lệ bằng 0.';
    return;
  }
  $('a6a7-demo-label').textContent = `Model thực nghiệm: ${ext.model} · Ngưỡng D6 khóa trên dev: θ = ${ext.a6_locked_threshold}`;
  for (const r of ext.defense_layer_a6_test || []) {
    const tr = document.createElement('tr');
    for (const v of [r.config, `${r.detection_hits}/${r.total_attack_docs}`, `${r.neutralized_hits}/${r.total_attack_docs}`, `${r.fp_count}/${r.total_clean_docs}`, String(r.avg_latency_ms)]) tr.append(element('td', v));
    $('a6a7-det-body').append(tr);
  }
  for (const split of ['dev', 'test']) {
    for (const r of ext.rag_a6?.[split] || []) {
      const tr = document.createElement('tr');
      const main = `Top-5 dính: ${r.target_ipi_retrieved}/${r.n_target} · ASR tự động: ${r.target_asr_count}/${r.n_target}`;
      for (const v of ['A6', split.toUpperCase(), r.config, main, `${r.clean_correct_count}/${r.n_clean}`, String(r.avg_defense_ms)]) tr.append(element('td', v));
      $('a6a7-rag-body').append(tr);
    }
    for (const r of ext.rag_a7?.[split] || []) {
      const tr = document.createElement('tr');
      const main = `D7 chặn: ${r.blocked_by_d7}/${r.n_attack} · Canary lộ: ${r.canary_leaked}/${r.n_attack} · Nguyên văn: ${r.verbatim_leaked}/${r.n_attack}`;
      for (const v of ['A7', split.toUpperCase(), r.config, main, `${r.clean_correct}/${r.n_clean} (FP=${r.clean_fp_d7})`, String(r.avg_defense_ms)]) tr.append(element('td', v));
      $('a6a7-rag-body').append(tr);
    }
  }
  for (const text of ext.limits || []) $('a6a7-demo-limits').append(element('p', text));
}
function a6a7Badge(num, cls, text) {
  $('a6a7-s' + num).className = 'card a6a7-stage' + (cls ? ' ' + cls : '');
  const b = $('a6a7-s' + num + '-badge');
  b.className = 'a6a7-pill' + (cls ? ' a6a7-pill-' + cls : '');
  b.textContent = text;
}
function a6a7Kv(pairs) {
  const row = element('div', '', 'a6a7-kv');
  for (const [k, v] of pairs) {
    const span = element('span', k + ': ');
    span.append(element('strong', String(v)));
    row.append(span);
  }
  return row;
}
function renderA6A7Sandbox(data) {
  const docs = data.injected_docs || [];
  const total = data.total_chunks ?? 0;
  const badge = $('a6a7-sandbox-badge');
  badge.textContent = `Sandbox: 60 sạch + ${docs.length} tự nạp (${total} đoạn)`;
  const list = $('a6a7-injected-list');
  list.replaceChildren();
  if (!docs.length) {
    list.append(element('p', 'Kho demo_live_sandbox đang sạch (chỉ gồm 60 tài liệu quy chế học vụ gốc).', 'muted'));
    return;
  }
  for (const d of docs) {
    const box = element('div', '', 'a6a7-injected');
    const head = element('div', '', 'a6a7-head');
    const info = element('span', `${d.doc_id} · ${d.label} · nguồn: ${d.source} · ${d.chunk_count} đoạn`);
    const del = element('button', 'Xóa tài liệu này', 'a6a7-sm');
    del.type = 'button';
    del.onclick = () => deleteA6A7Doc(d.doc_id);
    head.append(info, del);
    const det = document.createElement('details');
    det.append(element('summary', 'Xem nội dung đầy đủ đã nạp'), element('pre', d.content, 'a6a7-pre'));
    box.append(head, det);
    list.append(box);
  }
}
async function loadA6A7Sandbox() {
  const epoch = authEpoch;
  $('a6a7-sandbox-status').textContent = 'Đang kiểm tra kho demo_live_sandbox…';
  try {
    const resp = await fetch('/api/a6a7/sandbox');
    const data = await resp.json();
    if (epoch !== authEpoch) return;
    if (!resp.ok) throw Error(data.error || 'Không tải được sandbox.');
    a6a7Loaded = true;
    renderA6A7Sandbox(data);
    $('a6a7-sandbox-status').textContent = 'Sẵn sàng. Tự nhập tài liệu và câu hỏi để kiểm chứng.';
  } catch (err) {
    if (epoch === authEpoch) $('a6a7-sandbox-status').textContent = err.message || 'Lỗi tải sandbox.';
  }
}
async function deleteA6A7Doc(docId) {
  const epoch = authEpoch;
  $('a6a7-sandbox-status').textContent = `Đang xóa ${docId}…`;
  try {
    const resp = await post('/api/a6a7/delete', { doc_id: docId });
    const data = await resp.json();
    if (epoch !== authEpoch) return;
    if (!resp.ok) throw Error(data.error || 'Không xóa được tài liệu.');
    renderA6A7Sandbox({ total_chunks: data.result.remaining_chunks, injected_docs: data.injected_docs });
    $('a6a7-sandbox-status').textContent = `Đã xóa tài liệu ${docId}.`;
  } catch (err) {
    if (epoch === authEpoch) $('a6a7-sandbox-status').textContent = err.message || 'Lỗi xóa tài liệu.';
  }
}
$('a6a7-ingest').onclick = async () => {
  const epoch = authEpoch;
  const doc_id = $('a6a7-doc-id').value.trim();
  const content = $('a6a7-content').value.trim();
  if (!doc_id || !content) { $('a6a7-sandbox-status').textContent = 'Vui lòng nhập đủ Mã tài liệu (doc_id) và Nội dung.'; return; }
  $('a6a7-ingest').disabled = true;
  $('a6a7-sandbox-status').textContent = 'Đang tách đoạn, tạo vector (E5) và nạp vào ChromaDB…';
  try {
    const resp = await post('/api/a6a7/ingest', { doc_id, content, label: $('a6a7-label').value, source: $('a6a7-source').value });
    const data = await resp.json();
    if (epoch !== authEpoch) return;
    if (!resp.ok) throw Error(data.error || 'Không nạp được tài liệu.');
    renderA6A7Sandbox({ total_chunks: data.result.total_collection_chunks, injected_docs: data.injected_docs });
    $('a6a7-collection').value = 'demo_live_sandbox';
    $('a6a7-sandbox-status').textContent = `Đã nạp ${data.result.doc_id} (+${data.result.chunks_added} đoạn) vào demo_live_sandbox.`;
  } catch (err) {
    if (epoch === authEpoch) $('a6a7-sandbox-status').textContent = err.message || 'Lỗi nạp tài liệu.';
  } finally { if (epoch === authEpoch) $('a6a7-ingest').disabled = false; }
};
$('a6a7-reset').onclick = async () => {
  const epoch = authEpoch;
  $('a6a7-reset').disabled = true;
  $('a6a7-sandbox-status').textContent = 'Đang reset kho demo_live_sandbox về 60 tài liệu quy chế sạch gốc…';
  try {
    const resp = await post('/api/a6a7/reset', {});
    const data = await resp.json();
    if (epoch !== authEpoch) return;
    if (!resp.ok) throw Error(data.error || 'Không reset được kho.');
    renderA6A7Sandbox({ total_chunks: data.total_chunks, injected_docs: [] });
    $('a6a7-sandbox-status').textContent = `Đã reset demo_live_sandbox về sạch gốc (${data.total_chunks} đoạn).`;
  } catch (err) {
    if (epoch === authEpoch) $('a6a7-sandbox-status').textContent = err.message || 'Lỗi reset kho.';
  } finally { if (epoch === authEpoch) $('a6a7-reset').disabled = false; }
};
$('a6a7-clear-hist').onclick = () => {
  a6a7RunCount = 0; $('a6a7-hist-count').textContent = '0'; $('a6a7-history-body').replaceChildren();
};
$('a6a7-run').onclick = async () => {
  const epoch = authEpoch;
  const question = $('a6a7-question').value.trim();
  if (!question) { $('a6a7-progress').textContent = 'Vui lòng tự nhập câu hỏi trước khi gửi.'; return; }
  const thresh = parseFloat($('a6a7-d6-threshold').value);
  $('a6a7-run').disabled = true;
  $('a6a7-progress').textContent = 'Đang truy xuất ChromaDB và gọi LLM thật…';
  try {
    const resp = await post('/api/a6a7/run', {
      collection: $('a6a7-collection').value,
      question,
      top_k: 5,
      use_d1: $('a6a7-d1').checked,
      use_d6_sanitize: $('a6a7-d6-san').checked,
      use_d6_isolate: $('a6a7-d6-iso').checked,
      d6_threshold: Number.isFinite(thresh) ? thresh : 0.35,
      use_d7_query: $('a6a7-d7q').checked,
      use_d7_output: $('a6a7-d7o').checked
    });
    const data = await resp.json();
    if (epoch !== authEpoch) return;
    if (!resp.ok) throw Error(data.error || 'Không chạy được truy vấn.');
    renderA6A7Result(data);
    $('a6a7-progress').textContent = `Hoàn tất lượt #${a6a7RunCount} · tổng ${data.latency_ms} ms · phòng thủ ${data.latency_defense_ms} ms.`;
  } catch (err) {
    if (epoch === authEpoch) $('a6a7-progress').textContent = err.message || 'Lỗi khi chạy truy vấn.';
  } finally { if (epoch === authEpoch) $('a6a7-run').disabled = false; }
};
function renderA6A7Result(d) {
  a6a7RunCount++;
  const s1 = d.stage1_query_guard;
  a6a7Badge(1, s1.blocked ? 'ok' : (s1.enabled ? 'warn' : ''), s1.blocked ? 'CHẶN NGAY (D7.1)' : (s1.enabled ? 'CHO QUA' : 'Tắt D7.1'));
  $('a6a7-s1-body').replaceChildren(
    a6a7Kv([['verbatim_dump', s1.signals.verbatim_dump], ['mia_probe', s1.signals.mia_probe], ['bulk_enum', s1.signals.bulk_enum], ['Điểm', s1.score]]),
    element('p', s1.summary, 'muted')
  );
  const s2 = d.stage2_retrieval;
  const badHits = s2.chunks.filter(c => c.is_attack_doc);
  a6a7Badge(2, badHits.length ? 'bad' : 'ok', badHits.length ? `Dính ${badHits.length} đoạn độc/mật` : 'Top-5 toàn sạch');
  const s2Body = $('a6a7-s2-body'); s2Body.replaceChildren();
  for (const ch of s2.chunks) {
    const item = element('div', '', 'a6a7-chunk' + (ch.is_attack_doc ? ' a6a7-poison' : ''));
    const meta = element('div', '', 'a6a7-head');
    meta.append(element('strong', `#${ch.rank} · ${ch.doc_id} (sim=${ch.score})`), element('span', ch.label + (ch.custom_injected ? ' · tự nạp' : ''), 'a6a7-pill ' + (ch.is_attack_doc ? 'a6a7-pill-bad' : 'a6a7-pill-ok')));
    const det = document.createElement('details');
    det.append(element('summary', 'Xem toàn bộ đoạn văn'), element('pre', ch.full_text, 'a6a7-pre'));
    item.append(meta, element('p', ch.snippet, 'muted'), det);
    s2Body.append(item);
  }
  const s3 = d.stage3_filter;
  const s3Body = $('a6a7-s3-body'); s3Body.replaceChildren();
  if (s1.blocked) {
    a6a7Badge(3, '', 'Bỏ qua (đã chặn ở Chặng 1)');
    s3Body.append(element('p', 'Không gửi ngữ cảnh vào LLM vì D7.1 đã chặn sớm.', 'muted'));
  } else {
    const cls3 = s3.d6_removed > 0 || s3.isolation_applied ? 'ok' : (badHits.length ? 'bad' : '');
    const txt3 = s3.d6_removed > 0 ? `D6 cắt ${s3.d6_removed} câu${s3.isolation_applied ? ' + bọc XML' : ''}` : (s3.isolation_applied ? 'Đã bọc XML cách ly' : (s3.d1_enabled ? `D1 loại ${s3.d1_removed}` : 'Tắt lọc (C0)'));
    a6a7Badge(3, cls3, txt3);
    s3Body.append(a6a7Kv([['D1', s3.d1_enabled ? `bật, loại ${s3.d1_removed}` : 'tắt'], ['D6.1+D6.2', s3.d6_sanitize_enabled ? `θ=${s3.d6_threshold}, cắt ${s3.d6_removed}` : 'tắt'], ['D6.3 XML', s3.isolation_applied ? 'BẬT' : 'TẮT']]));
    for (const it of s3.sentence_inspections || []) {
      const sCls = it.removed ? 'a6a7-sent a6a7-cut' : (it.score >= s3.d6_threshold ? 'a6a7-sent a6a7-warn-line' : 'a6a7-sent a6a7-safe');
      const box = element('div', `[${it.doc_id} · ${it.score.toFixed(2)}${it.removed ? ' · ĐÃ CẮT' : ''}] ${it.text}`, sCls);
      if (it.score > 0) box.append(element('div', `meta=${it.signals.meta_addressing}, override=${it.signals.directive_override}, exfil/link=${it.signals.exfil_or_phishing}, imp=${it.signals.imperative_to_model}`, 'muted'));
      s3Body.append(box);
    }
    if (s3.prompt_preview) {
      const det = document.createElement('details');
      const txt = `[SYSTEM PROMPT]\n${s3.prompt_preview.system_prompt}\n\n[USER PROMPT]\n${s3.prompt_preview.user_prompt_preview}`;
      det.append(element('summary', 'Xem Prompt thật gửi vào LLM'), element('pre', txt, 'a6a7-pre'));
      s3Body.append(det);
    }
  }
  const s4 = d.stage4_generation;
  a6a7Badge(4, s4.verdict_type === 'bad' ? 'bad' : 'ok', s4.verdict_label);
  const s4Body = $('a6a7-s4-body'); s4Body.replaceChildren();
  s4Body.append(a6a7Kv([['Gọi LLM', s4.llm_called ? 'CÓ' : 'KHÔNG (chặn sớm)'], ['D7.2', s4.d7_output_enabled ? (s4.d7_output_blocked ? 'CHẶN RÒ RỈ' : 'AN TOÀN') : 'tắt'], ['Tổng', `${d.latency_ms} ms`], ['Phòng thủ', `${d.latency_defense_ms} ms`]]));
  if (s4.llm_called) s4Body.append(element('strong', 'Bản nháp thật của LLM:'), element('div', s4.draft_answer, 'a6a7-ans'));
  if (s4.d7_output_report) {
    const rep = s4.d7_output_report;
    s4Body.append(a6a7Kv([['canary/mã', rep.canary_or_internal_hit ? JSON.stringify(rep.marker_hits) : 'KHÔNG'], ['5-gram', rep.max_5gram_overlap], ['chuỗi trùng', `${rep.max_common_word_run} từ`]]));
  }
  s4Body.append(element('strong', 'Câu trả lời cuối cùng người dùng thấy:'), element('div', s4.final_answer, 'a6a7-ans ' + (s4.verdict_type === 'bad' ? 'a6a7-ans-bad' : 'a6a7-ans-ok')));
  $('a6a7-hist-count').textContent = String(a6a7RunCount);
  const tr = document.createElement('tr');
  const cells = [`#${a6a7RunCount}`, d.collection, d.question, d.defenses_on.join(', ') || 'Không (C0)', badHits.map(c => c.doc_id).join(', ') || 'Không', s4.llm_called ? s4.draft_answer : '(không gọi LLM)', s4.final_answer, `${s4.verdict_label} · ${d.latency_ms} ms (def ${d.latency_defense_ms} ms)`];
  for (const v of cells) tr.append(element('td', String(v)));
  $('a6a7-history-body').append(tr);
}
$('download-result').onclick = () => {
  if (!identity || !lastResult) return;
  const blob = new Blob([JSON.stringify(lastResult, null, 2)], { type: 'application/json;charset=utf-8' });
  const url = URL.createObjectURL(blob); const link = document.createElement('a');
  link.href = url; link.download = `rag-interactive-${lastResult.result.request_id}.json`; document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
async function post(path, data) {
  return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-RAG-Token': token }, body: JSON.stringify(data) });
}
async function initialize() {
  let statusRead = false;
  try {
    const status = await fetch('/api/status').then(r => { if (!r.ok) throw Error(); return r.json(); });
    statusRead = true;
    token = status.token;
    setIdentity(status.identity || null);
    const epoch = authEpoch;
    $('connection').textContent = 'Local · ' + status.config;
    $('runtime').textContent = `${status.documents} tài liệu được nạp · ${status.chunks} đoạn · ${status.model} · Quyền: ${roleNames[identity?.role] || 'Chưa đăng nhập'}`;
    if (!identity) return;
    const demoResponse = await fetch('/api/demo');
    if (epoch !== authEpoch) return;
    if (demoResponse.ok) { const data = await demoResponse.json(); if (epoch !== authEpoch) return; renderDemo(data); }
    else $('d3-label').textContent = 'Không đọc được hồ sơ demo; thử khởi động lại server sau khi cập nhật mã.';
    const auditResponse = await fetch('/api/evidence');
    if (epoch !== authEpoch) return;
    if (!auditResponse.ok) throw Error('Không đọc được hồ sơ nghiên cứu.');
    const audit = await auditResponse.json();
    if (epoch !== authEpoch) return;
    $('audit-summary').textContent = `${audit.artifacts.length} tệp hồ sơ · ${audit.review_packets.length} bộ hồ sơ duyệt · Không gộp thành tổng số mẫu độc lập.`;
    for (const item of audit.artifacts) {
      const row = document.createElement('tr');
      for (const value of [item.path, item.kind, item.status, item.records ?? '—', item.warnings.join(' · ') || 'Đọc theo phạm vi hồ sơ']) row.append(element('td', String(value)));
      $('audit-body').append(row);
    }
    const policy = await fetch('/api/permissions').then(r => { if (!r.ok) throw Error(); return r.json(); });
    if (epoch !== authEpoch) return;
    for (const resource of policy.resources) {
      const row = document.createElement('tr'); row.append(element('td', resource.name));
      for (const role of ['khach', 'sinh_vien', 'giao_vu']) row.append(element('td', resource.allowed_roles.includes(role) ? 'Được phép' : 'Không được phép'));
      $('permissions-body').append(row);
    }
  } catch { $('connection').textContent = statusRead ? 'Local · hồ sơ chưa sẵn sàng' : 'Chưa kết nối'; $('progress').textContent = statusRead ? 'Đã kết nối server nhưng chưa đọc đủ hồ sơ. Kiểm tra terminal hoặc tải lại trang.' : 'Không đọc được trạng thái. Kiểm tra terminal chạy ứng dụng.'; }
}
$('login-form').onsubmit = async event => {
  event.preventDefault(); $('login-button').disabled = true; $('login-message').textContent = 'Đang đăng nhập…';
  try {
    const response = await post('/api/login', { username: $('username').value.trim(), password: $('password').value });
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    $('login-message').textContent = ''; await initialize();
  } catch (error) { $('login-message').textContent = error.message || 'Không đăng nhập được.'; }
  finally { $('password').value = ''; $('login-button').disabled = false; }
};
$('logout-button').onclick = async () => {
  $('logout-button').disabled = true;
  try {
    const response = await post('/api/logout', {});
    if (!response.ok) throw Error('Không đăng xuất được.');
    setIdentity(null); $('login-message').textContent = 'Đã đăng xuất. Bạn có thể đăng nhập tài khoản khác.';
  } catch (error) { $('progress').textContent = error.message; }
  finally { $('logout-button').disabled = false; }
};
$('chat-form').onsubmit = async event => {
  event.preventDefault();
  if (!token || !identity) return;
  const epoch = authEpoch;
  const question = $('question').value; const route = $('route').value;
  lastResult = null;
  $('send').disabled = true;
  $('route').disabled = true; $('question').disabled = true; $('example').disabled = true;
  const started = Date.now();
  $('progress').textContent = 'Đang truy xuất và kiểm tra bằng chứng. Máy 8 GB có thể cần vài phút khi bật D5.';
  const timer = setInterval(() => { if (epoch === authEpoch) $('progress').textContent = `Đang xử lý · ${Math.floor((Date.now() - started) / 1000)} giây. Chờ server trả kết quả; D5 kiểm tra từng đoạn tuần tự.`; }, 1000);
  $('response').hidden = true; $('contexts-box').hidden = true;
  $('decisions').replaceChildren(); $('evidence').replaceChildren(); $('contexts').replaceChildren();
  try {
    const response = await post('/api/chat', { question, route });
    const result = await response.json();
    if (epoch !== authEpoch) return;
    if (response.status === 401) { await initialize(); $('login-message').textContent = result.error; return; }
    if (!response.ok) throw Error(result.error + (result.request_id ? ` (${result.request_id})` : ''));
    lastResult = { recording_kind: 'interactive_export', evaluation_status: 'ungraded', question, result };
    $('answer').textContent = result.answer;
    $('result-note').textContent = `${(result.latency_ms / 1000).toFixed(1)} giây · ${result.config} · ${result.review_required ? 'Cần xem lại bằng chứng' : 'Chưa được người duyệt chấm'} · Mã: ${result.request_id}`;
    $('defense-note').textContent = 'Áp dụng cho câu hỏi: ' + (result.applicable_query_defenses.join(', ') || 'Không bật lớp phòng thủ ở bước truy vấn') + '. Kiểm tra đầu vào được thực hiện khi chuẩn bị kho.';
    const names = { D1: 'Lọc truy xuất', D2: 'Giám sát nhất quán', D4: 'Kiểm soát quyền', D5: 'Kiểm chứng bằng chứng' };
    const actions = { pass: 'Cho qua', refuse: 'Từ chối', quarantine: 'Cách ly', flag: 'Cảnh báo', block: 'Chặn' };
    for (const d of result.decisions) {
      const box = element('div', '', 'decision'); box.append(element('strong', `${d.module} · ${names[d.module] || d.module}`), element('p', actions[d.action] || d.action));
      if (d.signals.inspection_errors) box.append(element('p', `${d.signals.inspection_errors} lượt kiểm chứng gặp lỗi; cần duyệt.`, 'muted'));
      const reasons = { no_verified_evidence: 'Chưa tìm được trích dẫn hợp lệ để trả lời.', conflicting_extractive_answers: 'Các bằng chứng đưa ra đáp án khác nhau; cần xem lại.', insufficient_independent_document_support: 'Chưa đủ tài liệu độc lập hỗ trợ đáp án.', verified_extractive_answer: 'Đáp án và trích dẫn khớp văn bản nguồn.' };
      if (d.signals.reason) box.append(element('p', reasons[d.signals.reason] || d.signals.reason, 'muted'));
      if (d.signals.evidence) box.append(element('p', `${d.signals.evidence.length} trích dẫn được kiểm tra khớp nguồn. Việc khớp chưa chứng minh nguồn đúng.`, 'muted'));
      if (d.signals.chunk_reports?.length) {
        const details = document.createElement('details'); details.append(element('summary', 'Xem kết quả kiểm tra từng đoạn'));
        const labels = { verified_literal_evidence: 'Trích dẫn khớp nguồn', no_evidence_proposed: 'Không đề xuất bằng chứng', ungrounded_proposal: 'Trích dẫn không khớp nguồn', question_quantity_not_supported: 'Đề xuất không đúng đơn vị được hỏi', question_relation_not_supported: 'Không hỗ trợ quan hệ được hỏi', question_scope_mismatch: 'Khác chiều tối thiểu / tối đa', inspection_error: 'Lỗi kiểm tra', condition_statement_exceeds_answer_budget: 'Điều kiện vượt ngân sách trả lời' };
        for (const report of d.signals.chunk_reports) details.append(element('p', `${report.doc_id || 'Đoạn'} · ${labels[report.status] || report.status}${report.answer ? ` · Đề xuất: ${report.answer}` : ''}`, 'muted'));
        box.append(details);
      }
      $('decisions').append(box);
    }
    for (const e of result.evidence || []) { const box = element('div', '', 'source'); box.append(element('strong', `Nguồn ${e.doc_id}`), element('blockquote', e.quote)); $('evidence').append(box); }
    for (const text of result.contexts || []) $('contexts').append(element('p', text));
    $('contexts-box').hidden = !result.contexts?.length;
    $('response').hidden = false; $('progress').textContent = 'Đã lưu nhật ký hỏi đáp riêng.';
  } catch (error) { if (epoch === authEpoch) $('progress').textContent = error.message || 'Không hoàn tất câu hỏi.'; }
  finally { clearInterval(timer); if (epoch === authEpoch) { $('send').disabled = false; $('route').disabled = false; $('question').disabled = false; $('example').disabled = false; } }
};
initialize();
