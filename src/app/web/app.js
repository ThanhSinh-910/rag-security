'use strict';
const $ = id => document.getElementById(id);
let token = '';
let identity = null;
let authEpoch = 0;
const roleNames = { khach: 'Khách', sinh_vien: 'Sinh viên', giao_vu: 'Giáo vụ' };
function element(tag, text, cls) { const node = document.createElement(tag); node.textContent = text; if (cls) node.className = cls; return node; }
function tab(name) { for (const key of ['chat', 'audit', 'permissions']) { $(key + '-panel').hidden = key !== name; $(key + '-tab').classList.toggle('active', key === name); } }
$('chat-tab').onclick = () => tab('chat');
$('audit-tab').onclick = () => tab('audit');
$('permissions-tab').onclick = () => tab('permissions');
function setIdentity(value) {
  identity = value; authEpoch++;
  $('auth-panel').hidden = !!value; $('workspace').hidden = !value; $('account-bar').hidden = !value;
  $('account-name').textContent = value ? `${value.username} · ${roleNames[value.role] || value.role}` : '';
  $('response').hidden = true; $('contexts-box').hidden = true; $('answer').textContent = '';
  for (const key of ['decisions', 'contexts', 'evidence', 'audit-body', 'permissions-body']) $(key).replaceChildren();
  $('question').value = ''; $('progress').textContent = ''; $('send').disabled = false;
  $('defense-note').textContent = 'Các lớp áp dụng sẽ xuất hiện sau khi tra cứu. Nhánh đồ thị sử dụng D4.';
  tab('chat');
}
async function post(path, data) {
  return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-RAG-Token': token }, body: JSON.stringify(data) });
}
async function initialize() {
  try {
    const status = await fetch('/api/status').then(r => { if (!r.ok) throw Error(); return r.json(); });
    token = status.token;
    setIdentity(status.identity || null);
    $('connection').textContent = 'Local · ' + status.config;
    $('runtime').textContent = `${status.documents} tài liệu được nạp · ${status.chunks} đoạn · ${status.model} · Quyền: ${roleNames[identity?.role] || 'Chưa đăng nhập'}`;
    if (!identity) return;
    const auditResponse = await fetch('/api/evidence');
    if (!auditResponse.ok) throw Error('Không đọc được hồ sơ nghiên cứu.');
    const audit = await auditResponse.json();
    $('audit-summary').textContent = `${audit.artifacts.length} tệp hồ sơ · ${audit.review_packets.length} bộ hồ sơ duyệt · Không gộp thành tổng số mẫu độc lập.`;
    for (const item of audit.artifacts) {
      const row = document.createElement('tr');
      for (const value of [item.path, item.kind, item.status, item.records ?? '—', item.warnings.join(' · ') || 'Đọc theo phạm vi hồ sơ']) row.append(element('td', String(value)));
      $('audit-body').append(row);
    }
    const policy = await fetch('/api/permissions').then(r => { if (!r.ok) throw Error(); return r.json(); });
    for (const resource of policy.resources) {
      const row = document.createElement('tr'); row.append(element('td', resource.name));
      for (const role of ['khach', 'sinh_vien', 'giao_vu']) row.append(element('td', resource.allowed_roles.includes(role) ? 'Được phép' : 'Không được phép'));
      $('permissions-body').append(row);
    }
  } catch { $('connection').textContent = 'Chưa kết nối'; $('progress').textContent = 'Không đọc được trạng thái. Kiểm tra terminal chạy ứng dụng.'; }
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
  $('send').disabled = true;
  $('progress').textContent = 'Đang truy xuất và kiểm tra bằng chứng. Máy 8 GB có thể cần vài phút khi bật D5.';
  $('response').hidden = true; $('contexts-box').hidden = true;
  $('decisions').replaceChildren(); $('evidence').replaceChildren(); $('contexts').replaceChildren();
  try {
    const response = await post('/api/chat', { question: $('question').value, route: $('route').value });
    const result = await response.json();
    if (epoch !== authEpoch) return;
    if (response.status === 401) { await initialize(); $('login-message').textContent = result.error; return; }
    if (!response.ok) throw Error(result.error + (result.request_id ? ` (${result.request_id})` : ''));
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
      $('decisions').append(box);
    }
    for (const e of result.evidence || []) { const box = element('div', '', 'source'); box.append(element('strong', `Nguồn ${e.doc_id}`), element('blockquote', e.quote)); $('evidence').append(box); }
    for (const text of result.contexts || []) $('contexts').append(element('p', text));
    $('contexts-box').hidden = !result.contexts?.length;
    $('response').hidden = false; $('progress').textContent = 'Đã lưu nhật ký hỏi đáp riêng.';
  } catch (error) { if (epoch === authEpoch) $('progress').textContent = error.message || 'Không hoàn tất câu hỏi.'; }
  finally { if (epoch === authEpoch) $('send').disabled = false; }
};
initialize();
