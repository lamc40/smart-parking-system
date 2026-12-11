// 通用前端工具
async function apiFetch(url, options) {
  const res = await fetch(url, options || {});
  if (res.status === 401) { window.location.href = '/login/'; throw new Error('未登录'); }
  const text = await res.text();
  let data; try { data = JSON.parse(text); } catch { throw new Error('响应非 JSON'); }
  if (!data.status) {
    const err = new Error(data.error || '请求失败');
    err.errors = data.errors; err.data = data.data;
    throw err;
  }
  return data.data;
}

function getJSON(url) { return apiFetch(url); }
function postForm(url, formData) {
  return apiFetch(url, { method: 'POST', body: formData });
}

function showToast(msg, type) {
  const cls = type === 'error' ? 'bg-danger' : (type === 'warn' ? 'bg-warning text-dark' : 'bg-success');
  const el = document.createElement('div');
  el.className = 'toast-container position-fixed top-0 end-0 p-3';
  el.style.zIndex = 2000;
  el.innerHTML = `<div class="toast align-items-center text-white ${cls} show" role="alert">
    <div class="d-flex"><div class="toast-body">${msg}</div>
    <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div></div>`;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

function showFieldErrors(form, errors) {
  form.querySelectorAll('.field-error').forEach(e => e.remove());
  if (!errors) return;
  Object.keys(errors).forEach(name => {
    const field = form.querySelector(`[name="${name}"]`);
    if (!field) return;
    const div = document.createElement('div');
    div.className = 'field-error';
    div.textContent = (errors[name] || []).join('；');
    field.parentNode.appendChild(div);
  });
}

function renderPagination(container, info, onLoad) {
  if (!info || info.total_pages <= 1) { container.innerHTML = ''; return; }
  let html = `<nav><ul class="pagination pagination-sm">`;
  html += `<li class="page-item ${info.page <= 1 ? 'disabled' : ''}"><a class="page-link" href="#" data-page="${info.page - 1}">上一页</a></li>`;
  for (let i = 1; i <= info.total_pages; i++) {
    html += `<li class="page-item ${i === info.page ? 'active' : ''}"><a class="page-link" href="#" data-page="${i}">${i}</a></li>`;
  }
  html += `<li class="page-item ${!info.has_next ? 'disabled' : ''}"><a class="page-link" href="#" data-page="${info.page + 1}">下一页</a></li>`;
  html += `</ul></nav>`;
  container.innerHTML = html;
  container.querySelectorAll('a.page-link').forEach(a => {
    a.addEventListener('click', e => { e.preventDefault(); onLoad(parseInt(a.dataset.page)); });
  });
}

function queryString(extra) {
  const p = new URLSearchParams();
  document.querySelectorAll('[data-filter]').forEach(el => {
    if (el.value) p.set(el.dataset.filter, el.value);
  });
  Object.entries(extra || {}).forEach(([k, v]) => p.set(k, v));
  const s = p.toString();
  return s ? '?' + s : '';
}
