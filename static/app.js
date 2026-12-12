'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const fa = new Intl.NumberFormat('fa-IR');
const date = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {dateStyle: 'medium', timeZone: 'Asia/Tehran'});
const dateTime = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Tehran'});
const page = location.pathname === '/sources' ? 'sources' : 'announcements';
const modal = $('#modal');
const drawer = $('#drawer');
const navigation = $('#navigation');
const menuTrigger = $('#menu-trigger');
const noticeList = $('#notice-list');
const sourceList = $('#source-list');
const filters = $('#filters');
const sourceFilters = $('#source-filters');
const pendingSources = new Set();
const trackedDrafts = new Map();
const detailScroll = new Map();
let sources = [];
let settings = {has_key: false};
let latestList;
let pageNumber = 1;
let requestNumber = 0;
let item = null;
let detailRequest = 0;
let detailTab = 'reader';
let draftFormat = 'website';
let toastTimer;
let searchTimer;

const icons = {
  menu: 'M 4 6 H 20 M 4 12 H 20 M 4 18 H 20',
  code: 'M 8 6 L 2 12 L 8 18 M 16 6 L 22 12 L 16 18 M 14 4 L 10 20',
  radar: 'M 21 12 A 9 9 0 1 1 12 3 M 17 12 A 5 5 0 1 1 12 7 M 12 12 L 20 4 M 18 4 H 20 V 6 M 12 11 A 1 1 0 1 0 12 13 A 1 1 0 1 0 12 11',
  news: 'M 5 3 H 16 L 20 7 V 21 H 5 Z M 16 3 V 8 H 20 M 8 11 H 17 M 8 15 H 17 M 8 18 H 14',
  globe: 'M 21 12 A 9 9 0 1 1 3 12 A 9 9 0 1 1 21 12 M 3 12 H 21 M 12 3 C 7 7 7 17 12 21 C 17 17 17 7 12 3',
  spark: 'M 11 2 L 13.4 8.6 L 20 11 L 13.4 13.4 L 11 20 L 8.6 13.4 L 2 11 L 8.6 8.6 Z M 19 15 V 22 M 15.5 18.5 H 22.5',
  chevron: 'M 15 5 L 8 12 L 15 19',
  calendar: 'M 4 5 H 20 V 21 H 4 Z M 4 9 H 20 M 8 3 V 7 M 16 3 V 7 M 8 13 H 10 M 14 13 H 16 M 8 17 H 10',
  settings: 'M 11 3 H 13 L 14 6 L 16 7 L 19 6 L 21 9 L 19 12 L 21 15 L 19 18 L 16 17 L 14 18 L 13 21 H 11 L 10 18 L 8 17 L 5 18 L 3 15 L 5 12 L 3 9 L 5 6 L 8 7 L 10 6 Z M 15 12 A 3 3 0 1 1 9 12 A 3 3 0 1 1 15 12',
  plus: 'M 12 5 V 19 M 5 12 H 19',
  bell: 'M 6 9 A 6 6 0 1 1 18 9 V 13 L 20 17 H 4 L 6 13 Z M 10 20 C 10.8 22 13.2 22 14 20',
  history: 'M 3 11 A 9 9 0 1 1 5 18 M 3 5 V 11 H 9 M 12 7 V 12 L 15 14',
  refresh: 'M 20 7 A 8 8 0 0 0 6 5 L 3 8 M 3 3 V 8 H 8 M 4 17 A 8 8 0 0 0 18 19 L 21 16 M 16 16 H 21 V 21',
  search: 'M 17 10 A 7 7 0 1 1 3 10 A 7 7 0 1 1 17 10 M 15 15 L 21 21',
  filter: 'M 3 6 H 21 M 3 12 H 21 M 3 18 H 21 M 8 3 V 9 M 16 9 V 15 M 11 15 V 21',
  inbox: 'M 3 14 L 6 5 H 18 L 21 14 V 20 H 3 Z M 3 14 H 8 L 10 17 H 14 L 16 14 H 21 M 9 9 H 15',
  close: 'M 6 6 L 18 18 M 18 6 L 6 18',
  external: 'M 13 4 H 20 V 11 M 11 13 L 20 4 M 17 13 V 20 H 4 V 7 H 11',
  edit: 'M 5 15 L 16 4 L 20 8 L 9 19 L 4 20 Z M 14 6 L 18 10',
  check: 'M 4 12 L 9 17 L 20 6',
  copy: 'M 8 8 H 20 V 21 H 8 Z M 5 16 H 4 V 3 H 16 V 5',
  play: 'M 8 4 L 20 12 L 8 20 Z',
};

function paint(root = document) {
  for (const wrapper of $$('[data-icon]:empty', root)) {
    const path = icons[wrapper.dataset.icon];
    if (!path) continue;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 72;
    canvas.setAttribute('aria-hidden', 'true');
    wrapper.setAttribute('aria-hidden', 'true');
    const context = canvas.getContext('2d');
    context.scale(3, 3);
    context.strokeStyle = getComputedStyle(wrapper).color;
    context.lineWidth = 1.65;
    context.lineCap = context.lineJoin = 'round';
    context.stroke(new Path2D(path));
    wrapper.append(canvas);
  }
}

const icon = (name, className = '') => `<span class="${className}" data-icon="${name}"></span>`;
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[char]);
const stamp = (value, formatter = date) => value ? formatter.format(value * 1000) : '—';
const normalize = (value) => value.toLocaleLowerCase('fa').replace(/ي/g, 'ی').replace(/ك/g, 'ک').replace(/\u200c/g, ' ').trim();

function button(text, action, {style = 'secondary', glyph, id, type = 'button', disabled = false, ...rest} = {}) {
  const data = Object.entries(rest).map(([key, value]) => ` data-${key}="${esc(value)}"`).join('');
  return `<button type="${type}" class="button ${style}"${action ? ` data-action="${action}"` : ''}${id === undefined ? '' : ` data-id="${id}"`}${data}${disabled ? ' disabled' : ''}>${glyph ? icon(glyph) : ''}${esc(text)}</button>`;
}

function link(url, label, style = '', glyph = '') {
  try {
    if (!['https:', 'http:'].includes(new URL(url).protocol)) return esc(label);
  } catch {
    return esc(label);
  }
  return `<a class="${style}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${glyph ? icon(glyph) : ''}${esc(label)}</a>`;
}

function tag(text, style = '') {
  return `<span class="tag ${style}">${esc(text)}</span>`;
}

async function api(path, method = 'GET', body = null) {
  const response = await fetch('/api' + path, {
    method,
    ...(body === null ? {} : {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'درخواست انجام نشد.');
  return result;
}

function toast(message, error = false) {
  const element = $('#toast');
  element.textContent = message;
  element.classList.toggle('error', error);
  element.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { element.hidden = true; }, error ? 7000 : 4200);
}

function message(element, value, error = false) {
  if (!element) return;
  element.textContent = value;
  element.hidden = !value;
  element.classList.toggle('error', error);
}

function empty(title, copy, action = '', glyph = 'inbox') {
  return `<div class="empty">${icon(glyph, 'empty-icon')}<h3>${esc(title)}</h3><p>${esc(copy)}</p>${action}</div>`;
}

function loading(target) {
  target.setAttribute('aria-busy', 'true');
  target.innerHTML = '<p class="inline-loading">در حال بارگیری…</p>';
}

function loadFailure(target, error) {
  target.innerHTML = empty('بارگیری انجام نشد', error.message, button('تلاش دوباره', 'refresh', {glyph: 'refresh'}));
  target.setAttribute('aria-busy', 'false');
  paint(target);
}

function updateOptions(select, values, placeholder) {
  const current = select.value;
  select.innerHTML = `<option value="">${esc(placeholder)}</option>` + values.map(([value, name]) => `<option value="${esc(value)}">${esc(name)}</option>`).join('');
  if ([...select.options].some((option) => option.value === current)) select.value = current;
}

async function getSources(quiet = false) {
  const updated = await api('/sources');
  if (quiet && JSON.stringify(updated) === JSON.stringify(sources)) return;
  sources = updated;
  updateOptions(filters.elements.source, sources.map((source) => [source.id, source.name]), 'همهٔ منابع');
  const categories = [...new Set(sources.map((source) => source.category).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'fa'));
  updateOptions(filters.elements.category, categories.map((name) => [name, name]), 'همهٔ دسته‌ها');
  if (page === 'sources') renderSources();
}

async function getSettings() {
  settings = await api('/settings');
  $('#connection-label').textContent = settings.has_key ? 'کلید آمادهٔ استفاده' : 'تنظیم کلید API';
}

async function getNotices(quiet = false) {
  const number = ++requestNumber;
  if (!quiet) noticeList.setAttribute('aria-busy', 'true');
  const params = new URLSearchParams(new FormData(filters));
  params.set('page', pageNumber);
  try {
    const result = await api('/announcements?' + params);
    if (number !== requestNumber) return;
    if (result.page > 1 && (result.page - 1) * 12 >= result.total) {
      pageNumber = Math.max(1, Math.ceil(result.total / 12));
      return getNotices(quiet);
    }
    if (!quiet || JSON.stringify(latestList) !== JSON.stringify(result)) renderNotices(result);
  } catch (error) {
    if (number === requestNumber && !quiet) loadFailure(noticeList, error);
  } finally {
    if (number === requestNumber) noticeList.setAttribute('aria-busy', 'false');
  }
}

function renderNotices(result) {
  latestList = result;
  for (const control of $$('[data-action="stat"]')) control.setAttribute('aria-pressed', String(control.dataset.filter === filters.elements.status.value));
  for (const metric of ['total', 'unread', 'revised', 'active']) $('#stat-' + metric).textContent = fa.format(result.stats[metric]);
  $('#notice-count').textContent = result.stats.total ? `${fa.format(result.total)} اطلاعیه در این فهرست` : 'اطلاعیه‌ها پس از بررسی منابع در اینجا دیده می‌شوند.';
  const header = '<div class="list-header" aria-hidden="true"><span>عنوان اطلاعیه</span><span class="source">منبع</span><span class="date">تاریخ دریافت</span><span>وضعیت</span><span></span></div>';
  if (!result.items.length) {
    noticeList.innerHTML = header + (result.stats.total
      ? empty('اطلاعیه‌ای مطابق فیلترها پیدا نشد', 'جست‌وجو یا فیلترها را تغییر دهید.', button('پاک کردن فیلترها', 'clear-filters'))
      : empty('هنوز اطلاعیه‌ای ثبت نشده است', 'برای شروع، یک منبع رسمی اضافه و بررسی کنید.', '<a class="button secondary" href="/sources">رفتن به منابع</a>'));
  } else {
    noticeList.innerHTML = header + result.items.map((row) => {
      const state = row.current_version > 1 ? tag('اصلاح‌شده', 'warn') : row.is_read ? tag('خوانده‌شده') : tag('جدید', 'good');
      return `<button type="button" class="notice-row" data-action="notice" data-id="${row.id}">
        <span class="notice-title"><strong>${esc(row.title)}</strong><small>${esc(row.excerpt)}</small></span>
        <span class="notice-meta source">${esc(row.source)}</span><span class="notice-meta date">${stamp(row.captured)}</span>${state}${icon('chevron')}
      </button>`;
    }).join('');
  }
  const pagination = $('#pagination');
  const pages = Math.ceil(result.total / 12);
  pagination.hidden = pages < 2;
  pagination.innerHTML = pages > 1 ? `${button('قبلی', 'page', {id: result.page - 1, disabled: result.page === 1})}<span>صفحهٔ ${fa.format(result.page)} از ${fa.format(pages)}</span>${button('بعدی', 'page', {id: result.page + 1, disabled: result.page >= pages})}` : '';
  paint(noticeList);
}

const sourceStates = {active: ['فعال', 'good'], paused: ['متوقف', ''], pending: ['در انتظار تأیید', 'warn'], archived: ['بایگانی', '']};

function renderSources() {
  const term = normalize(sourceFilters.elements.q.value);
  const state = sourceFilters.elements.status.value;
  const visible = sources.filter((source) => {
    const ready = source.status === 'pending' && source.tested;
    const status = ready ? 'ready' : source.status;
    const matches = state === 'error' ? source.error && status !== 'archived' : state ? status === state : status !== 'archived';
    return matches && normalize(`${source.name} ${source.url} ${source.category}`).includes(term);
  });
  visible.sort((a, b) => Number(b.status === 'active') - Number(a.status === 'active') || b.tested - a.tested);
  const activeCount = sources.filter((source) => source.status === 'active').length;
  const readyCount = sources.filter((source) => source.status === 'pending' && source.tested).length;
  const summary = readyCount ? `${fa.format(activeCount)} منبع فعال · ${fa.format(readyCount)} آمادهٔ فعال‌سازی` : `${fa.format(activeCount)} منبع فعال`;
  $('#source-count').textContent = sources.length ? summary : 'منابع تأییدشده طبق زمان‌بندی بررسی می‌شوند.';
  if (!visible.length) {
    sourceList.innerHTML = sources.length
      ? empty('منبعی با این فیلتر پیدا نشد', 'جست‌وجو یا وضعیت را تغییر دهید.', button('پاک کردن فیلترها', 'clear-source-filters'), 'globe')
      : empty('هنوز منبعی اضافه نشده است', 'نشانی صفحهٔ اطلاعیه‌ها یا خوراک RSS یک سازمان را وارد کنید.', button('افزودن نخستین منبع', 'source-add', {style: 'primary', glyph: 'plus'}), 'globe');
  } else {
    sourceList.innerHTML = visible.map((source) => {
      const {id} = source;
      const disabled = pendingSources.has(id) || source.running;
      const actions = source.status === 'archived' ? button('بازیابی منبع', 'source-restore', {id}) : [
        button('تست اتصال', 'source-test', {id, disabled}),
        source.tested ? button('بررسی اکنون', 'source-crawl', {id, disabled, glyph: 'play'}) : '',
        source.status === 'active' ? button('توقف', 'source-pause', {id, disabled})
          : source.tested ? button('فعال‌سازی', 'source-activate', {id, disabled, style: 'primary'}) : '',
        button('ویرایش', 'source-edit', {id, disabled, glyph: 'edit'}),
        button('بایگانی', 'source-archive', {id, disabled, style: 'text danger'}),
      ].join('');
      const state = source.status === 'pending' && source.tested ? ['آمادهٔ فعال‌سازی', 'good'] : sourceStates[source.status];
      return `<article class="source-row"><div class="source-heading"><h3>${esc(source.name)}</h3>
        ${tag(...state)}${source.error ? tag('دارای خطا', 'bad') : ''}${disabled ? tag('در حال بررسی', 'warn') : ''}</div>
        <div dir="ltr">${link(source.url, source.url, 'source-url')}</div>
        <div class="source-meta"><span>${fa.format(source.notice_count)} اطلاعیه</span><span>هر ${fa.format(source.interval)} دقیقه</span>
        <span>آخرین بررسی ${stamp(source.last_check, dateTime)}</span>${source.category ? `<span>${esc(source.category)}</span>` : ''}</div>
        ${source.error ? `<p class="source-error">${esc(source.error)}</p>` : ''}<div class="row-actions">${actions}</div></article>`;
    }).join('');
  }
  sourceList.setAttribute('aria-busy', 'false');
  paint(sourceList);
}

function closeButton(action) {
  return `<button type="button" class="icon-button" data-action="${action}" aria-label="بستن" title="بستن">${icon('close')}</button>`;
}

function openModal(title, note, contents) {
  $('#modal-content').innerHTML = `<div class="modal-head"><div><h2 id="modal-title">${esc(title)}</h2>${note ? `<p>${esc(note)}</p>` : ''}</div>${closeButton('close-modal')}</div>${contents}`;
  if (!modal.open) modal.showModal();
  paint(modal);
}

function sourceForm(source = {}) {
  const labels = [['auto', 'تشخیص خودکار'], ['page', 'صفحهٔ یک اطلاعیه'], ['list', 'صفحهٔ فهرست اطلاعیه‌ها'], ['feed', 'خوراک RSS، Atom یا نقشهٔ سایت']];
  openModal(source.id ? 'ویرایش منبع' : 'افزودن منبع', 'نشانی رسمی یک صفحه یا خوراک را وارد کنید.', `
    <form class="modal-body" id="source-form" data-id="${source.id || ''}">
      <label class="form-field">نام منبع<input name="name" required maxlength="100" placeholder="مثلاً سازمان سنجش" value="${esc(source.name)}" autofocus></label>
      <label class="form-field">نشانی صفحه یا خوراک<input name="url" type="url" required maxlength="2048" placeholder="https://example.org/news" value="${esc(source.url)}" dir="ltr"></label>
      <label class="form-field">نوع منبع<select name="method">${labels.map(([value, label]) => `<option value="${value}"${source.method === value ? ' selected' : ''}>${label}</option>`).join('')}</select></label>
      <div class="form-grid">
        <label class="form-field">فاصلهٔ بررسی (دقیقه)<input name="interval" type="number" min="10" max="10080" required value="${source.interval || 60}"></label>
        <label class="form-field">دسته‌بندی (اختیاری)<input name="category" maxlength="45" placeholder="مثلاً آموزش" value="${esc(source.category)}"></label>
      </div>
      <details><summary>محدودهٔ خزش</summary><label class="form-field">پیشوند مسیر مجاز<input name="scope" maxlength="250" dir="ltr" value="${esc(source.scope || '/')}" placeholder="/news"><small>آفاق فقط همان دامنه و مسیرهای زیر این پیشوند را بررسی می‌کند.</small></label></details>
      <p class="form-message" role="status" hidden></p>
      <div class="form-actions">${button('ذخیرهٔ منبع', '', {style: 'primary', type: 'submit'})}${button('انصراف', 'close-modal')}</div>
    </form>`);
}

async function sourceOperation(action, id) {
  if (pendingSources.has(id)) return;
  pendingSources.add(id);
  renderSources();
  try {
    const result = await api(`/sources/${id}/${action}`, 'POST', {});
    if (action === 'test') {
      const source = sources.find((entry) => entry.id === id);
      openModal('تست منبع موفق بود', 'نمونهٔ محتوای استخراج‌شده', `<div class="modal-body">
        <div class="status-block"><strong>${esc(result.title)}</strong><p>${esc(result.excerpt)}</p>
        ${result.published ? `<p>تاریخ انتشار: <bdi>${esc(result.published)}</bdi></p>` : ''}<p>دسترسی طبق robots.txt: ${esc(result.robots)}</p>
        ${link(result.url, 'مشاهدهٔ صفحهٔ اصلی', 'button text', 'external')}</div>
        <div class="form-actions">${source?.status !== 'active' ? button('تأیید و فعال‌سازی', 'source-activate', {id, style: 'primary'}) : ''}${button('بستن', 'close-modal')}</div></div>`);
    } else if (action === 'crawl') {
      toast(`${fa.format(result.added)} اطلاعیهٔ تازه و ${fa.format(result.changed)} اصلاحیه ثبت شد.`);
    } else {
      if (modal.open) modal.close();
      toast({activate: 'منبع فعال شد و بررسی در صف زمان‌بندی قرار گرفت.', pause: 'زمان‌بندی منبع متوقف شد.', archive: 'منبع به بایگانی منتقل شد.', restore: 'منبع از بایگانی برگشت. می‌توانید دوباره اتصال را تست کنید.'}[action]);
    }
  } catch (error) {
    if (modal.open) {
      openModal('عملیات انجام نشد', error.message, `<div class="modal-body">${button('بستن', 'close-modal')}</div>`);
    } else {
      toast(error.message, true);
    }
  } finally {
    pendingSources.delete(id);
    try { await getSources(); } catch (error) { loadFailure(sourceList, error); }
  }
}

function settingsForm() {
  openModal('تنظیمات GapGPT', 'مدل و کلید حساب خود را وارد کنید.', `
    <form id="settings-form" class="modal-body" autocomplete="off">
      <label class="form-field">کلید API<input name="key" type="password" dir="ltr" maxlength="512" placeholder="${settings.has_key ? '••••••••••••••••' : 'GapGPT API Key'}" autocomplete="new-password" autofocus>
      <small>${settings.has_key ? 'کلید فعلی آمادهٔ استفاده است. برای جایگزینی، کلید تازه را وارد کنید.' : 'کلید در حافظهٔ سرور محلی می‌ماند و با بستن برنامه پاک می‌شود.'}</small></label>
      <label class="form-field">شناسهٔ مدل<input name="model" dir="ltr" maxlength="140" required list="models" value="${esc(settings.model || 'gapgpt-deepseek-v4.1-flash')}"><datalist id="models"></datalist></label>
      <label class="checkbox"><input name="automatic" type="checkbox"${settings.automatic ? ' checked' : ''}> تحلیل خودکار متن اطلاعیه‌های تازه و اصلاح‌شده</label>
      <p class="form-note">تحلیل و تولید پیش‌نویس، متن اطلاعیه را به GapGPT می‌فرستد و از اعتبار API استفاده می‌کند.</p>
      <p class="form-message" role="status" hidden></p>
      <div class="form-actions">${button('ذخیرهٔ تنظیمات', '', {style: 'primary', type: 'submit'})}${button('تست اتصال', 'api-test')}${button('آزمون مدل', 'api-smoke', {glyph: 'spark'})}${settings.has_key ? button('پاک کردن کلید', 'api-clear', {style: 'text danger'}) : ''}</div>
    </form>`);
}

function settingsData(form) {
  return {key: form.elements.key.value, model: form.elements.model.value, automatic: form.elements.automatic.checked};
}

async function testConnection(smoke = false) {
  const form = $('#settings-form');
  const info = $('.form-message', form);
  const actions = $$('button', form);
  actions.forEach((action) => { action.disabled = true; });
  message(info, smoke ? 'در حال آزمون پاسخ متنی مدل…' : 'در حال دریافت فهرست مدل‌ها…');
  try {
    const result = await api('/settings/test', 'POST', {...settingsData(form), generate: smoke});
    $('#models', form).innerHTML = result.models.map((model) => `<option value="${esc(model)}"></option>`).join('');
    message(info, result.generation_checked ? 'مدل پاسخ متنی معتبر داد.' : result.model_found ? 'اتصال برقرار شد و مدل در فهرست GapGPT وجود دارد.' : 'اتصال برقرار شد. شناسهٔ مدل را از فهرست پیشنهادی بررسی کنید.');
  } catch (error) {
    message(info, error.message, true);
  } finally {
    actions.forEach((action) => { action.disabled = false; });
  }
}

const draftFormats = {website: 'وب‌سایت', telegram: 'تلگرام', instagram: 'اینستاگرام', checklist: 'چک‌لیست'};
const draftStates = {draft: ['پیش‌نویس', ''], approved: ['تأییدشده', 'good'], rejected: ['ردشده', 'bad'], stale: ['نسخهٔ قدیمی', 'warn']};
const detailTabs = [
  {id: 'reader', panel: 'reader-section', label: 'متن اطلاعیه', glyph: 'news'},
  {id: 'analysis', panel: 'analysis-section', label: 'تحلیل GapGPT', glyph: 'spark'},
  {id: 'draft', panel: 'draft-section', label: 'پیش‌نویس', glyph: 'edit'},
];

function textBlocks(value) {
  return String(value ?? '').replace(/\r\n?/g, '\n').trim().split(/\n[\t ]*\n+/)
    .filter(Boolean).map((part) => `<p>${esc(part)}</p>`).join('');
}

function detailHeading(title, glyph, aside = '') {
  return `<div class="detail-heading"><div class="detail-heading-title">${icon(glyph, 'detail-icon')}<h3>${title}</h3></div>${aside}</div>`;
}

function panelAttrs(tab) {
  return `role="tabpanel" aria-labelledby="detail-tab-${tab}" tabindex="0"${detailTab === tab ? '' : ' hidden'}`;
}

function selectDetailTab(next) {
  if (!detailTabs.some((tab) => tab.id === next) || detailTab === next) return;
  detailScroll.set(detailTab, drawer.scrollTop);
  detailTab = next;
  for (const tab of $$('[role="tab"]', drawer)) {
    const active = tab.dataset.tab === next;
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
  }
  drawer.scrollTop = detailScroll.get(next) ?? 0;
}

function claim(entry) {
  if (!entry?.value) return '<p class="detail-muted">ذکر نشده</p>';
  const ids = (entry.evidence_ids ?? []).filter((id) => Number.isInteger(id) && id > 0);
  return `<div class="detail-prose">${textBlocks(entry.value)}</div>${ids.length ? `<div class="citations">${ids.map((id) => `<button type="button" class="citation" data-action="show-evidence" data-id="${id}">شاهد ${fa.format(id)}</button>`).join('')}</div>` : ''}`;
}

function analysisContents(analysis) {
  if (!analysis) return '';
  const groups = [['شرایط', analysis.eligibility], ['مدارک', analysis.documents]];
  const evidence = analysis.evidence ?? [];
  return `<div class="analysis-layout">
    <section class="analysis-summary"><h4>خلاصه</h4>${claim(analysis.summary)}</section>
    <dl class="analysis-grid">
      <div class="analysis-card"><dt>مهلت</dt><dd>${claim(analysis.deadline)}</dd></div>
      <div class="analysis-card"><dt>هزینه</dt><dd>${claim(analysis.fee)}</dd></div>
    </dl>
    <div class="analysis-grid">${groups.map(([label, claims]) => `<section class="analysis-card"><h4>${label}</h4>${claims?.length
      ? `<ul class="analysis-list">${claims.map((entry) => `<li>${claim(entry)}</li>`).join('')}</ul>`
      : '<p class="detail-muted">ذکر نشده</p>'}</section>`).join('')}</div>
    ${analysis.opportunity?.value ? `<section class="analysis-card"><h4>پیشنهاد محتوا</h4>${claim(analysis.opportunity)}</section>` : ''}
    ${evidence.length ? `<details class="evidence" id="analysis-evidence"><summary>شواهد تحلیل</summary><ol class="evidence-list">${evidence.map((entry) => `<li id="evidence-${esc(entry.id)}" tabindex="-1"><bdi class="evidence-label">شاهد ${fa.format(entry.id)}${entry.page ? ` · صفحهٔ ${fa.format(entry.page)}` : ''}</bdi><div class="detail-prose">${textBlocks(entry.text)}</div></li>`).join('')}</ol></details>` : ''}
  </div>`;
}

function rememberDrafts() {
  for (const editor of $$('.draft-editor', drawer)) {
    trackedDrafts.set(Number(editor.dataset.id), {body: editor.elements.body.value, status: editor.elements.status?.value});
  }
}

function draftEditor(draft) {
  const locked = draft.status === 'stale';
  const local = trackedDrafts.get(draft.id);
  const title = draftFormats[draft.format];
  return `<form class="draft-editor" data-id="${draft.id}">
    <div class="draft-meta"><h4>${title}</h4>${tag(...draftStates[draft.status])}${draft.model ? `<bdi class="draft-model" dir="ltr">${esc(draft.model)}</bdi>` : ''}</div>
    <label class="form-field">متن پیش‌نویس<textarea name="body" dir="rtl" maxlength="16000" required${locked ? ' readonly' : ''}>${esc(local?.body ?? draft.body)}</textarea></label>
    <p class="form-message" role="status" hidden></p>
    <div class="draft-actions">
      ${locked ? '' : `<label class="form-field">وضعیت پیش‌نویس<select name="status">${['draft', 'approved', 'rejected'].map((state) => `<option value="${state}"${state === (local?.status ?? draft.status) ? ' selected' : ''}>${draftStates[state][0]}</option>`).join('')}</select></label>${button('ذخیرهٔ پیش‌نویس', '', {type: 'submit', style: 'primary', glyph: 'check'})}`}
      ${button('کپی متن', 'draft-copy', {glyph: 'copy'})}
    </div>
  </form>`;
}

function renderDrawer() {
  if (!item || !drawer.open) return;
  const scroll = drawer.scrollTop;
  const historical = item.version !== item.current_version;
  const readLabel = item.is_read ? 'خوانده‌نشده' : 'خوانده‌شده';
  const versions = item.versions.map((version) => `<option value="${version.version}"${version.version === item.version ? ' selected' : ''}>نسخهٔ ${fa.format(version.version)} · ${stamp(version.captured, dateTime)}</option>`).join('');
  const states = {review: ['نیاز به بازبینی', 'warn'], failed: ['خطا در تحلیل', 'bad'], analyzed: ['تحلیل‌شده', 'good']};
  const analysisAction = settings.has_key
    ? button(item.analysis ? 'تحلیل دوباره' : 'تحلیل اطلاعیه', 'notice-analyze', {style: item.analysis ? 'secondary' : 'primary', glyph: 'spark'})
    : button('تنظیم کلید GapGPT', 'settings', {glyph: 'settings'});
  $('#drawer-content').innerHTML = `
    <div class="drawer-nav">
      <div class="detail-tabs" role="tablist" aria-label="بخش‌های اطلاعیه">${detailTabs.map(({id, panel, label, glyph}) => `<button type="button" role="tab" data-action="detail-tab" data-tab="${id}" id="detail-tab-${id}" aria-selected="${detailTab === id}" aria-controls="${panel}" tabindex="${detailTab === id ? 0 : -1}">${icon(glyph)}<span>${label}</span></button>`).join('')}</div>
      ${closeButton('close-drawer')}
    </div>
    <header class="notice-header">
      <p class="notice-origin">${icon('globe')}<span>${esc(item.source)}</span></p>
      <h2 id="drawer-title">${esc(item.title)}</h2>
      <div class="notice-meta-line"><span>${icon('calendar')} دریافت ${stamp(item.captured, dateTime)}</span>${item.published ? `<span>انتشار <bdi>${esc(item.published)}</bdi></span>` : ''}${historical ? tag('نسخهٔ قبلی', 'warn') : ''}</div>
      <div class="drawer-tools">
        ${link(item.url, 'منبع اصلی', 'button secondary', 'external')}
        <button type="button" class="button secondary" data-action="notice-read" aria-label="علامت‌گذاری به‌عنوان ${readLabel}">${icon('check')}علامت ${readLabel}</button>
        <select class="version-select" id="version-select" aria-label="تاریخچهٔ نسخه‌ها">${versions}</select>
      </div>
    </header>
    <div class="drawer-body">
      <section id="reader-section" class="detail-panel" ${panelAttrs('reader')}>
        ${detailHeading('متن استخراج‌شده', 'news')}
        <div class="notice-text detail-prose" dir="rtl">${textBlocks(item.text)}</div>
        ${item.attachments.length ? `<div class="reader-files"><h4>پیوست‌ها</h4><ul>${item.attachments.map((file) => `<li>${link(file.url, file.name, 'file-link', 'external')}</li>`).join('')}</ul></div>` : ''}
      </section>
      <section id="analysis-section" class="detail-panel" ${panelAttrs('analysis')}>
        ${detailHeading('تحلیل با GapGPT', 'spark', states[item.ai_state] ? tag(...states[item.ai_state]) : '')}
        ${item.analysis ? analysisContents(item.analysis) : `<p class="detail-muted">${item.ai_error ? 'برای دریافت تحلیل می‌توانید دوباره تلاش کنید.' : 'هنوز تحلیلی برای این نسخه ثبت نشده است.'}</p>`}
        <p class="form-message detail-feedback${item.ai_error ? ' error' : ''}" role="status"${item.ai_error ? '' : ' hidden'}>${esc(item.ai_error)}</p>
        <div class="detail-actions">${analysisAction}</div>
      </section>
      <section id="draft-section" class="detail-panel" ${panelAttrs('draft')}>
        ${detailHeading('پیش‌نویس محتوا', 'edit')}
        <p class="detail-muted">پیش‌نویس را با متن منبع تطبیق دهید و سپس تأیید کنید.</p>
        ${!historical && settings.has_key ? `<form class="draft-create" id="draft-form"><label class="form-field">قالب محتوا<select name="format">${Object.entries(draftFormats).map(([key, label]) => `<option value="${key}"${key === draftFormat ? ' selected' : ''}>${label}</option>`).join('')}</select></label>${button('تولید پیش‌نویس', '', {style: 'primary', type: 'submit', glyph: 'spark'})}</form>` : ''}
        ${!historical && !settings.has_key ? `<div class="detail-actions">${button('تنظیم کلید GapGPT', 'settings', {glyph: 'settings'})}</div>` : ''}
        ${historical ? '<p class="detail-muted">برای تولید پیش‌نویس، نسخهٔ فعلی اطلاعیه را انتخاب کنید.</p>' : ''}
        <p class="form-message detail-feedback" id="draft-message" role="status" hidden></p>
        ${item.drafts.length ? `<div class="drafts">${item.drafts.map(draftEditor).join('')}</div>` : '<p class="draft-empty detail-muted">هنوز پیش‌نویسی برای این نسخه ثبت نشده است.</p>'}
      </section>
    </div>`;
  paint(drawer);
  drawer.scrollTop = scroll;
}

async function showNotice(id, version) {
  const current = ++detailRequest;
  if (!drawer.open) {
    trackedDrafts.clear();
    detailScroll.clear();
    detailTab = 'reader';
    draftFormat = 'website';
    $('#drawer-content').innerHTML = `<div class="drawer-head"><h2 id="drawer-title">جزئیات اطلاعیه</h2>${closeButton('close-drawer')}</div><p class="inline-loading">در حال بارگیری…</p>`;
    drawer.showModal();
    paint(drawer);
  } else {
    rememberDrafts();
  }
  try {
    const loaded = await api(`/announcements/${id}${version ? `?version=${version}` : ''}`);
    if (current !== detailRequest || !drawer.open) return;
    const changed = !item || loaded.id !== item.id || loaded.version !== item.version;
    if (changed) detailScroll.clear();
    item = loaded;
    renderDrawer();
    if (changed) {
      drawer.scrollTop = 0;
      $(`#detail-tab-${detailTab}`, drawer).focus({preventScroll: true});
    }
  } catch (error) {
    if (current !== detailRequest || !drawer.open) return;
    $('#drawer-content').innerHTML = `<div class="drawer-head"><h2 id="drawer-title">جزئیات اطلاعیه</h2>${closeButton('close-drawer')}</div><p class="inline-loading" role="alert">${esc(error.message)}</p>`;
    paint(drawer);
  }
}

async function analyzeNotice(target) {
  const {id, version, analysis} = item;
  const info = $('#analysis-section .form-message');
  target.disabled = true;
  message(info, 'در حال تحلیل اطلاعیه…');
  try {
    const result = await api(`/announcements/${id}/analysis`, 'POST', {version, force: !!analysis});
    if (drawer.open && item?.id === id && item?.version === version) {
      rememberDrafts();
      item = result;
      renderDrawer();
    }
    await getNotices(true);
  } catch (error) {
    message(info, error.message, true);
  } finally {
    target.disabled = false;
  }
}

async function refresh(quiet = false) {
  if (page === 'announcements') return getNotices(quiet);
  try { await getSources(quiet); } catch (error) { if (!quiet) loadFailure(sourceList, error); }
}

document.addEventListener('click', async (event) => {
  const target = event.target.closest('button[data-action]');
  if (!target || target.disabled) return;
  const {action, id} = target.dataset;
  try {
    if (action === 'open-menu') {
      navigation.showModal();
      menuTrigger.setAttribute('aria-expanded', 'true');
    } else if (action === 'close-menu') {
      navigation.close();
    } else if (action === 'settings') {
      if (navigation.open) navigation.close();
      settingsForm();
    } else if (action === 'close-modal') {
      modal.close();
    } else if (action === 'close-drawer') {
      drawer.close();
    } else if (action === 'detail-tab') {
      selectDetailTab(target.dataset.tab);
    } else if (action === 'show-evidence') {
      const evidence = document.getElementById(`evidence-${id}`);
      if (evidence) {
        $('#analysis-evidence', drawer).open = true;
        evidence.scrollIntoView({block: 'center'});
        evidence.focus({preventScroll: true});
      }
    } else if (action === 'refresh') {
      await refresh();
    } else if (action === 'filters') {
      const more = $('#advanced-filters');
      more.hidden = !more.hidden;
      target.setAttribute('aria-expanded', String(!more.hidden));
    } else if (action === 'stat' || action === 'clear-filters') {
      filters.reset();
      if (action === 'stat') filters.elements.status.value = target.dataset.filter;
      pageNumber = 1;
      await getNotices();
    } else if (action === 'clear-source-filters') {
      sourceFilters.reset();
      renderSources();
    } else if (action === 'page') {
      pageNumber = Number(id);
      await getNotices();
    } else if (action === 'source-add') {
      sourceForm();
    } else if (action === 'source-edit') {
      sourceForm(sources.find((source) => source.id === Number(id)));
    } else if (action.startsWith('source-')) {
      await sourceOperation(action.slice(7), Number(id));
    } else if (action === 'api-test' || action === 'api-smoke') {
      await testConnection(action === 'api-smoke');
    } else if (action === 'api-clear') {
      settings = await api('/settings', 'POST', {clear: true});
      modal.close();
      await getSettings();
      rememberDrafts();
      renderDrawer();
      toast('کلید API از حافظهٔ این اجرا پاک شد.');
    } else if (action === 'notice') {
      await showNotice(Number(id));
    } else if (action === 'notice-read' && item) {
      target.disabled = true;
      const notice = item;
      await api(`/announcements/${notice.id}/read`, 'PATCH', {read: !notice.is_read});
      notice.is_read = !notice.is_read;
      if (item === notice && drawer.open) {
        rememberDrafts();
        renderDrawer();
      }
      await getNotices(true);
    } else if (action === 'notice-analyze' && item) {
      await analyzeNotice(target);
    } else if (action === 'draft-copy') {
      const editor = target.closest('form');
      await navigator.clipboard.writeText(editor.elements.body.value);
      message($('.form-message', editor), 'متن کپی شد.');
    }
  } catch (error) {
    target.disabled = false;
    const info = $('.form-message', target.closest('form') || document);
    if (info && info.closest('dialog[open]')) message(info, error.message, true);
    else toast(error.message, true);
  }
});

document.addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.target;
  if (form === filters || form === sourceFilters) return;
  const submit = event.submitter || $('button[type="submit"]', form);
  submit.disabled = true;
  const info = $('.form-message', form) || $('#draft-message');
  message(info, form.id === 'draft-form' ? 'در حال تولید متن…' : 'در حال ذخیره…');
  try {
    if (form.id === 'source-form') {
      const id = form.dataset.id;
      await api(`/sources${id ? `/${id}` : ''}`, id ? 'PATCH' : 'POST', Object.fromEntries(new FormData(form)));
      modal.close();
      await getSources();
      toast(id ? 'تنظیمات منبع ذخیره شد.' : 'منبع ذخیره شد. حالا اتصال آن را تست کنید.');
    } else if (form.id === 'settings-form') {
      settings = await api('/settings', 'POST', settingsData(form));
      modal.close();
      await getSettings();
      rememberDrafts();
      renderDrawer();
      toast('تنظیمات GapGPT ذخیره شد.');
    } else if (form.id === 'draft-form' && item) {
      const {id, version} = item;
      const draft = await api(`/announcements/${id}/drafts`, 'POST', {version, format: form.elements.format.value});
      if (drawer.open && item?.id === id && item?.version === version) {
        rememberDrafts();
        item.drafts.unshift(draft);
        renderDrawer();
        message($('#draft-message'), 'پیش‌نویس آماده است.');
      }
    } else if (form.classList.contains('draft-editor') && item) {
      const versionItem = item;
      const updated = await api(`/drafts/${form.dataset.id}`, 'PATCH', {body: form.elements.body.value, status: form.elements.status.value});
      if (drawer.open && item === versionItem) {
        rememberDrafts();
        trackedDrafts.delete(updated.id);
        item.drafts = item.drafts.map((draft) => draft.id === updated.id ? updated : draft);
        renderDrawer();
        message($(`.draft-editor[data-id="${updated.id}"] .form-message`), 'پیش‌نویس ذخیره شد.');
      }
    }
  } catch (error) {
    if (form.isConnected) message(info, error.message, true);
    else toast(error.message, true);
  } finally {
    submit.disabled = false;
  }
});

filters.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { pageNumber = 1; getNotices(); }, 230);
});
sourceFilters.addEventListener('input', renderSources);
drawer.addEventListener('change', (event) => {
  if (event.target.id === 'version-select' && item) showNotice(item.id, Number(event.target.value));
  if (event.target.form?.id === 'draft-form' && event.target.name === 'format') draftFormat = event.target.value;
});
drawer.addEventListener('keydown', (event) => {
  const current = event.target.closest('[role="tab"]');
  if (!current || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  event.preventDefault();
  const index = detailTabs.findIndex((tab) => tab.id === current.dataset.tab);
  const last = detailTabs.length - 1;
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? last
    : event.key === 'ArrowLeft' ? (index + 1) % detailTabs.length : (index + last) % detailTabs.length;
  const name = detailTabs[next].id;
  selectDetailTab(name);
  $(`#detail-tab-${name}`, drawer).focus({preventScroll: true});
});
drawer.addEventListener('close', () => { detailRequest++; item = null; trackedDrafts.clear(); detailScroll.clear(); });
navigation.addEventListener('close', () => menuTrigger.setAttribute('aria-expanded', 'false'));
navigation.addEventListener('click', (event) => {
  if (event.target === navigation) navigation.close();
});

$('#announcements-page').hidden = page !== 'announcements';
$('#sources-page').hidden = page !== 'sources';
$(`#nav-${page}`).setAttribute('aria-current', 'page');
document.title = `${page === 'sources' ? 'منابع' : 'اطلاعیه‌ها'} | آفاق`;
$('#today').textContent = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {weekday: 'long', month: 'long', day: 'numeric', timeZone: 'Asia/Tehran'}).format(new Date());
paint();
if (page === 'sources' && new URLSearchParams(location.search).get('new') === '1') {
  history.replaceState(null, '', '/sources');
  sourceForm();
}
getSettings().catch((error) => toast(error.message, true));
getSources().catch((error) => { if (page === 'sources') loadFailure(sourceList, error); });
if (page === 'announcements') getNotices();
setInterval(() => {
  if (!document.hidden && !modal.open && !drawer.open && !navigation.open && !pendingSources.size) refresh(true);
}, 12000);
