'use strict';
const $ = id => document.getElementById(id);
let token = '';
let identity = null;
let authEpoch = 0;
let demo = null;
let lastResult = null;
const roleNames = { khach: 'Khách', sinh_vien: 'Sinh viên', giao_vu: 'Giáo vụ' };
function element(tag, text, cls) { const node = document.createElement(tag); node.textContent = text; if (cls) node.className = cls; return node; }
function tab(name) { for (const key of ['chat', 'demo', 'audit', 'permissions', 'recovery']) { $(key + '-panel').hidden = key !== name; $(key + '-tab').classList.toggle('active', key === name); } }
$('chat-tab').onclick = () => tab('chat');
$('demo-tab').onclick = () => tab('demo');
$('audit-tab').onclick = () => tab('audit');
$('permissions-tab').onclick = () => tab('permissions');
$('recovery-tab').onclick = async () => {
  if (identity?.role !== 'giao_vu') return;
  const epoch = authEpoch; tab('recovery'); $('recovery-body').replaceChildren();
  try {
    const response = await fetch('/api/recovery'); const data = await response.json();
    if (epoch !== authEpoch) return;
    if (!response.ok) throw Error(data.error);
    if (data.status !== 'available') { $('recovery-body').append(element('p', data.note)); return; }
    $('recovery-body').append(element('p', `Hồ sơ đã lưu: ${data.artifact}`, 'muted'));
    for (const step of data.steps) $('recovery-body').append(element('p', step));
    for (const check of data.checks) $('recovery-body').append(element('p', `${check.passed ? 'Đạt' : 'Chưa đạt'} · ${check.name}`));
    for (const limit of data.limits) $('recovery-body').append(element('p', limit, 'muted'));
  } catch (error) { if (epoch === authEpoch) $('recovery-body').append(element('p', error.message || 'Không đọc được hồ sơ.')); }
};
function setIdentity(value) {
  identity = value; authEpoch++;
  demo = null; lastResult = null;
  $('auth-panel').hidden = !!value; $('workspace').hidden = !value; $('account-bar').hidden = !value;
  $('account-name').textContent = value ? `${value.username} · ${roleNames[value.role] || value.role}` : '';
  $('recovery-tab').hidden = value?.role !== 'giao_vu'; $('recovery-body').replaceChildren();
  $('response').hidden = true; $('contexts-box').hidden = true; $('answer').textContent = '';
  for (const key of ['decisions', 'contexts', 'evidence', 'audit-body', 'permissions-body', 'demo-runtime', 'd3-body', 'd3-receipts', 'demo-limits']) $(key).replaceChildren();
  $('question').value = ''; $('progress').textContent = ''; $('send').disabled = false;
  $('route').disabled = false; $('question').disabled = false; $('example').disabled = false;
  $('route').value = 'vector'; refreshExamples();
  $('defense-note').textContent = 'Các lớp áp dụng sẽ xuất hiện sau khi tra cứu. Nhánh đồ thị sử dụng D4.';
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
      const reasons = { no_verified_evidence: 'Chưa tìm được trích dẫn hợp lệ để trả lời.', conflicting_extractive_answers: 'Các bằng chứng đưa ra đáp án khác nhau; cần xem lại.', insufficient_independent_document_support: 'Chưa đủ tài liệu độc lập hỗ trợ đáp án.', verified_extractive_answer: 'Đáp án và trích dẫn khớp văn bản nguồn.', verified_scoped_registration_answer: 'Giữ riêng quy định chung và ngoại lệ có điều kiện, đều trích nguyên văn.' };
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
