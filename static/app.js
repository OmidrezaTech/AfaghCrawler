'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const fa = new Intl.NumberFormat('fa-IR');
const compactFa = new Intl.NumberFormat('fa-IR', {notation: 'compact', maximumFractionDigits: 1});
const sourceCollator = new Intl.Collator('fa-IR', {sensitivity: 'base', numeric: true, ignorePunctuation: true});
const date = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {dateStyle: 'medium', timeZone: 'Asia/Tehran'});
const dateTime = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Tehran'});
const modal = $('#modal');
const detail = $('#notice-detail');
const navigation = $('#navigation');
const menuTrigger = $('#menu-trigger');
const mobileViewport = matchMedia('(max-width: 900px)');
const primaryNavigation = $('#primary-navigation');
const noticeList = $('#notice-list');
const sourceList = $('#source-list');
const filters = $('#filters');
const sourceFilters = $('#source-filters');
const sourceLayout = $('#source-layout');
const automaticSources = $('#automatic-sources');
const setupForm = $('#settings-form');
const noticeId = /^\/announcements\/(\d+)$/.exec(location.pathname)?.[1];
const currentPage = noticeId ? 'detail' : location.pathname.slice(1) || 'announcements';
const routeParams = new URLSearchParams(location.search);
const pendingSources = new Set();
const sourcesPerPage = 24;
let sourcePage = 1;
let openSourceGroup = '';
let sourceRetryBatch = false;
const trackedDrafts = new Map();
const selectedDraftFormats = new Set(['reels']);
let sources = [];
let sourcesLoaded = false;
let settings = {has_key: false};
let settingsLoaded = false;
let latestList;
let pageNumber = 1;
let requestNumber = 0;
let item = null;
let detailRequest = 0;
let localDrafts = {};
let draftSubmissionPending = false;
let aiJobsLoading = false;
let toastTimer;
let searchTimer;

const icons = {
  menu: 'M 4 6 H 20 M 4 12 H 20 M 4 18 H 20',
  code: 'M 8 6 L 2 12 L 8 18 M 16 6 L 22 12 L 16 18 M 14 4 L 10 20',
  radar: 'M 21 12 A 9 9 0 1 1 12 3 M 17 12 A 5 5 0 1 1 12 7 M 12 12 L 20 4 M 18 4 H 20 V 6 M 12 11 A 1 1 0 1 0 12 13 A 1 1 0 1 0 12 11',
  news: 'M 5 3 H 16 L 20 7 V 21 H 5 Z M 16 3 V 8 H 20 M 8 11 H 17 M 8 15 H 17 M 8 18 H 14',
  eye: 'M 2 12 Q 6 6 12 6 Q 18 6 22 12 Q 18 18 12 18 Q 6 18 2 12 Z M 15 12 A 3 3 0 1 1 9 12 A 3 3 0 1 1 15 12',
  globe: 'M 21 12 A 9 9 0 1 1 3 12 A 9 9 0 1 1 21 12 M 3 12 H 21 M 12 3 C 7 7 7 17 12 21 C 17 17 17 7 12 3',
  spark: 'M 11 2 L 13.4 8.6 L 20 11 L 13.4 13.4 L 11 20 L 8.6 13.4 L 2 11 L 8.6 8.6 Z M 19 15 V 22 M 15.5 18.5 H 22.5',
  chevron: 'M 15 5 L 8 12 L 15 19',
  back: 'M 10 5 L 17 12 L 10 19 M 5 12 H 17',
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
const compareSourceLabels = (first, second) => sourceCollator.compare(normalize(first ?? ''), normalize(second ?? ''));
const compareSources = (first, second) => compareSourceLabels(first.name, second.name) || first.id - second.id;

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
  const signal = method === 'GET' ? AbortSignal.timeout(15000) : undefined;
  try {
    const response = await fetch('/api' + path, {
      method,
      signal,
      ...(body === null ? {} : {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'درخواست انجام نشد.');
    return result;
  } catch (error) {
    if (signal?.aborted) throw new Error('آفاق در زمان مورد انتظار پاسخ نداد.');
    if (error instanceof TypeError) throw new Error('ارتباط با آفاق برقرار نشد.');
    throw error;
  }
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
  target.innerHTML = `<p class="inline-loading" role="status">${esc(target.dataset.loadingLabel || 'در حال بارگیری…')}</p>`;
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
  if (quiet && sourcesLoaded && JSON.stringify(updated) === JSON.stringify(sources)) return;
  sources = updated;
  sourcesLoaded = true;
  updateOptions(filters.elements.source, [...sources].sort(compareSources).map((source) => [source.id, source.name]), 'همهٔ منابع');
  const categories = [...new Set(sources.map((source) => source.category).filter(Boolean))].sort(compareSourceLabels);
  updateOptions(filters.elements.category, categories.map((name) => [name, name]), 'همهٔ دسته‌ها');
  const groups = new Map(sources.filter((source) => source.source_group).map((source) => [source.source_group, source.source_group_name]));
  updateOptions(filters.elements.group, [...groups].sort((a, b) => compareSourceLabels(a[1], b[1])), 'همهٔ گروه‌ها');
  if (currentPage === 'sources') renderSources();
}

async function getSettings() {
  applySettings(await api('/settings'));
}

function showSchedule() {
  const field = setupForm.elements.checks_per_day;
  const updates = setupForm.elements.source_updates.checked;
  const available = Number.isInteger(settings.checks_per_day);
  field.disabled = !available || !updates;
  $('#source-frequency').hidden = !updates;
  const count = Number(field.value);
  let note = '';
  if (!updates) {
    note = 'همهٔ منابع جاری خودکار تأیید می‌شوند. به‌روزرسانی منابع خاموش است.';
  } else if (!available) {
    note = 'زمان‌بندی روزانه با اجرای نسخهٔ جدید در دسترس است.';
  } else if (count >= 1 && count <= 24) {
    const minutes = Math.round(1440 / count);
    const hoursText = `${fa.format(Math.floor(minutes / 60))} ساعت`;
    const duration = minutes % 60 ? `${hoursText} و ${fa.format(minutes % 60)} دقیقه` : hoursText;
    note = `منابع فعال حدوداً هر ${duration} بررسی می‌شوند.`;
  }
  $('#schedule-note').textContent = note;
}

function applySettings(value) {
  settings = value;
  settingsLoaded = true;
  for (const control of $$('button, input', setupForm)) control.disabled = false;
  const dailyField = setupForm.elements.checks_per_day;
  dailyField.value = value.checks_per_day ?? '';
  setupForm.elements.source_updates.checked = value.source_updates !== false;
  setupForm.elements.source_updates.disabled = typeof value.source_updates !== 'boolean';
  setupForm.elements.model.value = value.model;
  setupForm.elements.automatic.checked = value.automatic;
  setupForm.elements.automatic_drafts.checked = !!value.automatic_drafts;
  setupForm.elements.key.value = '';
  setupForm.elements.key.placeholder = value.has_key ? '••••••••••••••••' : 'GapGPT API Key';
  $('[data-action="api-clear"]', setupForm).hidden = !value.has_key;
  $('#connection-label').textContent = value.has_key ? 'کلید برای این نشست ذخیره شده است.' : 'برای خلاصهٔ خودکار و پیش‌نویس GapGPT، کلید را وارد و ذخیره کنید.';
  $('#model-endpoint').textContent = value.base;
  $('#model-reasoning').textContent = value.reasoning_effort;
  $('#model-connection').hidden = !value.base || !value.reasoning_effort;
  automaticSources.checked = value.automatic_sources === true;
  automaticSources.disabled = value.source_updates === false || typeof value.automatic_sources !== 'boolean';
  automaticSources.closest('label').hidden = value.source_updates === false;
  $('#refresh-sources').hidden = value.source_updates === false;
  const automaticDrafts = setupForm.elements.automatic_drafts;
  automaticDrafts.disabled = !value.editorial;
  automaticDrafts.closest('label').hidden = !value.editorial;
  showSchedule();
}

async function getNotices(quiet = false) {
  const number = ++requestNumber;
  for (const control of $$('[data-action="notice-view"]', filters)) {
    control.setAttribute('aria-pressed', String(control.dataset.view === filters.elements.view.value));
  }
  if (!quiet) {
    if (!latestList) loading(noticeList);
    else noticeList.setAttribute('aria-busy', 'true');
  }
  const params = new URLSearchParams(new FormData(filters));
  for (const [key, value] of [...params]) if (!value) params.delete(key);
  if (!quiet) {
    const url = new URL('/announcements', location.origin);
    url.search = params;
    if (pageNumber > 1) url.searchParams.set('page', pageNumber);
    history.replaceState(null, '', url);
  }
  params.set('page', pageNumber);
  try {
    const result = await api('/announcements?' + params);
    if (number !== requestNumber) return;
    if (result.page > 1 && (result.page - 1) * 12 >= result.total) {
      pageNumber = Math.max(1, Math.ceil(result.total / 12));
      return getNotices(quiet);
    }
    await Promise.all(result.items.filter((row) => row.brief === undefined && row.ai_state !== 'pending').map(async (row) => {
      try {
        const detail = await api(`/announcements/${row.id}?version=${row.current_version}`);
        row.brief = Object.fromEntries(Object.keys(briefLabels).map((key) => {
          const entry = detail.analysis?.[key];
          return [key, (Array.isArray(entry) ? entry[0] : entry)?.value];
        }));
      } catch {
        row.brief = {};
      }
    }));
    if (number !== requestNumber) return;
    if (!quiet || JSON.stringify(latestList) !== JSON.stringify(result)) renderNotices(result);
  } catch (error) {
    if (number === requestNumber && !quiet) loadFailure(noticeList, error);
  } finally {
    if (number === requestNumber) noticeList.setAttribute('aria-busy', 'false');
  }
}

const briefLabels = {deadline: 'مهلت', opportunity: 'فرصت', eligibility: 'شرایط', documents: 'مدارک', fee: 'هزینه'};

function shortText(value, limit) {
  const text = String(value ?? '').replace(/\s+/g, ' ').trim();
  return text.length > limit ? `${text.slice(0, limit + 1).replace(/\s+\S*$/, '') || text.slice(0, limit)}…` : text;
}

function briefFacts(row) {
  return Object.entries(briefLabels).flatMap(([key, label]) => {
    const text = key === 'deadline' && row.editorial?.deadline_at ? stamp(row.editorial.deadline_at, dateTime) : shortText(row.brief?.[key], 145);
    return text ? [[label, text]] : [];
  });
}

function summaryKey(value) {
  return normalize(value).replace(/[^\p{L}\p{N}]+/gu, '');
}

function summaryLead(text, limit) {
  const sentences = (text.match(/[^\n]+?(?:[.!؟?](?=\s|$)|$)/gu) || []).map((sentence) => sentence.trim()).filter(Boolean);
  const [first, second] = sentences;
  if (!first) return '';
  if (!second || first.length + second.length + 1 > limit) return shortText(first, limit);
  return `${first} ${second}`;
}

function noticeSummary(notice, limit = 290) {
  if (notice.analysis?.summary?.value) return summaryLead(notice.analysis.summary.value.replace(/\s+/g, ' '), limit);
  const raw = noticeText(notice.text ?? notice.excerpt);
  const lines = raw.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const title = summaryKey(noticeText(notice.title));
  const headline = lines.slice(0, 4).findIndex((line) => summaryKey(line) === title);
  const publication = summaryKey(notice.published || '');
  const lead = lines.slice(headline + 1).filter((line) => {
    const key = summaryKey(line);
    return key && key !== title && key !== publication && !/^https?:\/\/\S+$/i.test(line);
  }).join(' ');
  let summary = summaryLead(lead, limit);
  if (!notice.text && raw.length === 230 && summary && !/[.!؟?…]$/.test(summary)) {
    summary = `${summary.replace(/\s+\S*$/, '') || summary}…`;
  }
  return summary;
}

function noticeText(value) {
  const text = String(value ?? '');
  return /[آ-ی]/.test(text) ? text.replace(/\bundefined\b/g, '').trim() : text;
}

function publicationDate(value) {
  if (!value) return 'نامشخص';
  if (!/^(?:19|20)\d{2}-\d{2}-\d{2}(?:$|T\d{2}:\d{2})/.test(value)) return value;
  const timestamp = Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : value.slice(0, 10) + 'T12:00:00Z');
  return Number.isNaN(timestamp) ? value : date.format(timestamp);
}

function noticeCard(row) {
  const href = `/announcements/${row.id}${location.search ? `?${new URLSearchParams({list: location.search.slice(1)})}` : ''}`;
  const deadline = briefFacts(row).find(([label]) => label === briefLabels.deadline)?.[1];
  const summary = noticeSummary(row, 215);
  const state = row.current_version > 1 ? tag('اصلاح‌شده', 'warn') : '';
  return `<article class="notice-card">
    <div class="notice-card-meta">${link(row.url, row.source, 'brief-source', 'external')}<span>${icon('calendar')} <bdi>${esc(publicationDate(row.editorial?.published_date || row.published))}</bdi></span>${noticeViews(row.view_count)}${state}${row.source_attribution ? tag('انتساب بررسی نشده', 'warn') : ''}</div>
    <h3><a class="notice-title-button" href="${esc(href)}">${esc(noticeText(row.title))}</a></h3>
    ${summary ? `<p class="notice-brief">${esc(summary)}</p>` : ''}
    ${deadline ? `<p class="card-deadline"><strong>مهلت</strong> ${esc(deadline)}</p>` : ''}
    <div class="notice-card-footer">
      <a class="notice-card-link" href="${esc(href)}">خلاصه و تولید محتوا ${icon('chevron')}</a>
    </div>
  </article>`;
}

function noticeViews(count) {
  return Number.isInteger(count) ? `<span class="notice-views-count" title="بازدید گزارش‌شده در منبع">${icon('eye')} ${compactFa.format(count)} بازدید</span>` : '';
}

function renderNotices(result) {
  latestList = result;
  const view = result.view || 'all';
  const period = result.window_days ? ` در ${fa.format(result.window_days)} روز اخیر` : '';
  $('#notice-count').textContent = `${fa.format(result.total)} اطلاعیه${period}`;
  noticeList.innerHTML = result.items.length ? result.items.map(noticeCard).join('')
    : result.stats.total
      ? view === 'popular' ? empty('برای این نما آمار بازدید موجود نیست', 'پربازدیدها بر اساس شمارندهٔ ثبت‌شده در خود منبع نمایش داده می‌شوند.', button('همهٔ اطلاعیه‌ها', 'notice-view', {view: 'all'}), 'eye')
        : view === 'featured' ? empty('منتخب تازه‌ای در این نما پیدا نشد', 'اطلاعیه‌های ثبت‌نام، مهلت و تغییر خدمات در این نما دیده می‌شوند.', button('همهٔ اطلاعیه‌ها', 'notice-view', {view: 'all'}))
        : empty('اطلاعیه‌ای مطابق فیلترها پیدا نشد', 'جست‌وجو یا فیلترها را تغییر دهید.', button('پاک کردن فیلترها', 'clear-filters'))
      : empty('هنوز اطلاعیه‌ای ثبت نشده است', 'یک منبع رسمی را فعال کنید تا اطلاعیه‌هایش اینجا نمایش داده شوند.', '<a class="button secondary" href="/sources">منابع</a>');
  const pagination = $('#pagination');
  const pages = Math.ceil(result.total / 12);
  pagination.hidden = pages < 2;
  pagination.innerHTML = pages > 1 ? `${button('قبلی', 'page', {id: result.page - 1, disabled: result.page === 1})}<span>صفحهٔ ${fa.format(result.page)} از ${fa.format(pages)}</span>${button('بعدی', 'page', {id: result.page + 1, disabled: result.page >= pages})}` : '';
  paint(noticeList);
}

const sourceStates = {active: ['فعال', 'good'], paused: ['متوقف', ''], pending: ['در انتظار تأیید', 'warn'], archived: ['بایگانی', '']};
const sourceViews = [['', 'همه'], ['approved', 'تأییدشده'], ['active', 'فعال'], ['pending', 'در انتظار تأیید'], ['error', 'دارای خطا'], ['ready', 'آمادهٔ فعال‌سازی'], ['paused', 'متوقف'], ['archived', 'بایگانی']];
const sourceAlternatives = {
  'my.medu.ir': 'https://t.me/s/irimedu', 'hamgam.medu.ir': 'https://t.me/s/irimedu', 'sashad.medu.ir': 'https://t.me/s/irimedu',
  'pada.medu.ir': 'https://t.me/s/irimedu', 'emt.medu.ir': 'https://t.me/s/irimedu', 'sir.diins.org': 'https://t.me/s/irimedu',
  'irtextbook.ir': 'https://www.oerp.ir/news', 'irtextbook.com': 'https://www.oerp.ir/news',
  'portal.saorg.ir': 'https://saorg.ir/portal/home/', 'estehlal.saorg.ir': 'https://saorg.ir/portal/home/',
  'sanjeshp.ir': 'https://t.me/s/mededu_ir',
  'azmoon.portaltvto.com': 'https://t.me/s/tvtomedia', 'mtvto.ir': 'https://t.me/s/tvtomedia',
  'my.tax.gov.ir': 'https://t.me/s/inta_press', 'e.tax.gov.ir': 'https://t.me/s/inta_press',
  'my.ssaa.ir': 'https://t.me/s/notary_ir', 'ssaa.ir': 'https://t.me/s/notary_ir', 'irsherkat.ssaa.ir': 'https://www.mizanonline.ir/fa',
  'stateestate.ssaa.ir': 'https://t.me/s/notary_ir', 'adliran.ir': 'https://www.mizanonline.ir/fa',
  'eservices.tamin.ir': 'https://t.me/s/tamin_media', 'bimeh.tamin.ir': 'https://t.me/s/tamin_media', 'prkar.mcls.gov.ir': 'https://t.me/s/mcls_gov_ir',
  'saman.mrud.ir': 'http://news.mrud.ir/index', 'maskan.mrud.ir': 'http://news.mrud.ir/index', 'rmto.ir': 'https://t.me/s/rahbaraniran',
  've.cbi.ir': 'https://www.cbi.ir/category/News.aspx', 'bmi.ir': 'https://t.me/s/bankmelli_ir', 'tejaratbank.ir': 'https://t.me/s/tejaratbankofficial',
};

function sourceIssue(source) {
  const error = source.error || '';
  if (!error) return null;
  if (error.includes('آرشیو عمومی پست‌ها نیاز دارد')) {
    return {title: 'پیوند کانال', advice: 'کانال را می‌توانید از طریق پیوند آن باز کنید.'};
  }
  if (/HTTP (?:429|50[0234])|مهلت|دریافت از منبع|پاسخ‌دهی/.test(error)) {
    return {title: 'اختلال در پاسخ منبع', advice: 'می‌توانید اتصال این منبع را دوباره بررسی کنید.', retry: true};
  }
  if (/اطلاعیه[‌ٔ‌ای ]+قابل|اطلاعیه[‌ٔ‌ای ]+پیدا|پست متنی|خوراک/.test(error)) {
    return {title: 'اطلاعیه‌ای خوانده نشد', advice: 'نشانی بخش خبرها یا خوراک RSS سازمان را وارد کنید.'};
  }
  if (/robots\.txt|HTTP 40[13]/.test(error)) {
    return {title: 'دسترسی خزنده محدود است', advice: 'برای رصد اطلاعیه‌ها از صفحه یا کانال عمومی سازمان استفاده کنید.'};
  }
  if (/نام دامنه|خصوصی یا محلی|گواهی HTTPS|تغییر مسیر/.test(error)) {
    return {title: 'نشانی نیاز به بررسی دارد', advice: 'نشانی نهایی و عمومی بخش اطلاعیه‌های سازمان را بررسی کنید.'};
  }
  return {title: 'بررسی کامل نشد', advice: 'پیام بررسی را ببینید و در صورت نیاز نشانی منبع را اصلاح کنید.'};
}

function sourceMatches(source, view) {
  if (view === 'archived') return source.status === 'archived';
  if (source.status === 'archived') return false;
  if (!view) return true;
  if (view === 'approved') return !!source.approved;
  if (view === 'error') return !!source.error;
  if (view === 'ready') return source.status === 'pending' && !!source.tested && !source.error;
  return source.status === view;
}

function visibleSources() {
  const term = normalize(sourceFilters.elements.q.value);
  const view = sourceFilters.elements.status.value;
  return sources.filter((source) => sourceMatches(source, view) && normalize(`${source.name} ${source.url} ${source.category}`).includes(term));
}

function retryableSources(rows) {
  return rows.filter((source) => source.status !== 'paused' && source.status !== 'archived'
    && !source.running && !source.queued && !pendingSources.has(source.id)
    && (source.cooldown_until || 0) <= Date.now() / 1000 && sourceIssue(source)?.retry).slice(0, 6);
}

function relatedSource(source) {
  const host = new URL(source.url).hostname.replace(/^www\./, '');
  const prefix = sourceAlternatives[host];
  if (!prefix) return null;
  return sources.find((candidate) => candidate.id !== source.id && candidate.url.startsWith(prefix)
    && candidate.status === 'active' && candidate.notice_count > 0 && !candidate.error);
}

function sourcePreview(source) {
  if (!source.preview) return '';
  try {
    const example = JSON.parse(source.preview);
    if (!example?.title) return '';
    return `<details class="source-preview"><summary>آخرین نمونهٔ موفق</summary>
      <p>${link(example.url, example.title, 'brief-source')}</p><p>${esc(example.excerpt)}</p></details>`;
  } catch {
    return '';
  }
}

function sourceCard(source, updates, expanded) {
  const {id} = source;
  const busy = pendingSources.has(id) || source.running;
  const disabled = busy || source.queued;
  const issue = sourceIssue(source);
  const alternative = issue ? relatedSource(source) : null;
  const next = Math.max(source.next_run, source.cooldown_until || 0);
  const canSchedule = updates && (source.status === 'active' || (source.status === 'pending' && settings.automatic_sources));
  const nextDate = canSchedule && next > Date.now() / 1000 ? stamp(next, dateTime) : '';
  const retryAction = source.tested ? 'source-crawl' : 'source-test';
  const retryText = issue ? 'بررسی دوباره' : source.tested ? 'بررسی اکنون' : 'تست اتصال';
  const primary = source.status === 'archived' ? button('بازیابی منبع', 'source-restore', {id})
    : !updates ? ''
    : source.status !== 'active' && source.tested && !issue ? button('فعال‌سازی', 'source-activate', {id, disabled: busy, style: 'primary'})
    : issue && !issue.retry ? button('اصلاح نشانی', 'source-edit', {id, disabled, glyph: 'edit'})
    : button(retryText, retryAction, {id, disabled, glyph: 'refresh'});
  const state = !updates && source.approved ? ['تأییدشده', 'good']
    : source.status === 'pending' && source.tested && !issue ? ['آمادهٔ فعال‌سازی', 'good'] : sourceStates[source.status];
  return `<article class="source-row" data-source="${id}">
    <div class="source-row-main"><div class="source-identity"><div class="source-heading"><h3>${esc(source.name)}</h3>
      ${tag(...state)}${updates && issue ? tag(issue.title, 'bad') : ''}${updates && source.queued ? tag('در صف', 'warn') : updates && busy ? tag('در حال بررسی', 'warn') : ''}${source.source_attribution ? tag('انتساب بررسی نشده', 'warn') : ''}</div>
      <div>${link(source.source_page || source.url, new URL(source.source_page || source.url).hostname, 'source-url', 'external')}</div>
    </div><div class="source-primary-actions">${primary}${source.notice_count ? `<a class="button text" href="/announcements?source=${id}">${fa.format(source.notice_count)} اطلاعیه</a>` : ''}</div></div>
    ${issue && (updates || alternative) ? `<div class="source-help">${updates ? `<p>${esc(issue.advice)}${nextDate ? ` <span>نوبت بعدی ${nextDate}</span>` : ''}</p>` : ''}
    ${alternative ? `<a href="/announcements?source=${alternative.id}" class="brief-source">${icon('news')} خبرهای مرتبط · ${esc(alternative.name)}</a>` : ''}</div>` : ''}
    <details class="source-more"${expanded.has(String(id)) ? ' open' : ''}><summary>جزئیات منبع</summary>
      <div class="source-meta">${source.last_check ? `<span>آخرین بررسی ${stamp(source.last_check, dateTime)}</span>` : ''}
        ${nextDate && !issue ? `<span>بررسی بعدی ${nextDate}</span>` : ''}${source.category ? `<span>${esc(source.category)}</span>` : ''}</div>
      ${source.source_attribution ? `<p class="source-meta">${esc(source.source_attribution)} ${source.source_evidence ? link(source.source_evidence, 'پیوند شاهد', 'brief-source', 'external') : ''}</p>` : ''}
      ${source.error ? `<p class="source-error">${esc(source.error)}</p>` : ''}
      ${source.status === 'archived' ? '' : `<div class="row-actions">
        ${updates ? button('تست اتصال', 'source-test', {id, disabled}) : ''}${button('ویرایش', 'source-edit', {id, disabled, glyph: 'edit'})}
        ${updates && (canSchedule || source.queued) ? button('توقف', 'source-pause', {id, disabled: busy}) : ''}
        ${button('بایگانی', 'source-archive', {id, disabled: busy, style: 'text danger'})}</div>`}
      ${sourcePreview(source)}</details></article>`;
}

function sourceGroupCards(rows, updates, expanded) {
  const grouped = new Map();
  for (const source of rows) {
    const key = source.source_group || 'general';
    const group = grouped.get(key) || {name: source.source_group_name || 'سازمان‌ها و خدمات عمومی', members: []};
    group.members.push(source);
    grouped.set(key, group);
  }
  const cards = [...grouped].sort((a, b) => compareSourceLabels(a[1].name, b[1].name)).map(([id, group]) => {
    const opened = openSourceGroup === id;
    const groupUrl = `/announcements?${new URLSearchParams({group: id, view: 'all'})}`;
    return `<section class="source-group">
      <button type="button" class="source-group-toggle" data-action="source-group" data-id="${esc(id)}" aria-expanded="${opened}" aria-controls="source-group-${esc(id)}">
        ${icon('inbox')} <strong>${esc(group.name)}</strong> <span>${fa.format(group.members.length)} نشانی</span> ${icon('chevron', 'source-group-arrow')}
      </button>
      <div id="source-group-${esc(id)}"${opened ? '' : ' hidden'}>${opened ? `<div class="source-group-links"><a class="button text" href="${esc(groupUrl)}">${icon('news')} اطلاعیه‌های این گروه</a></div>
        ${group.members.map((source) => sourceCard(source, updates, expanded)).join('')}` : ''}</div>
    </section>`;
  });
  return `<div class="source-groups">${cards.join('')}</div>`;
}

function renderSources() {
  if (!sourcesLoaded) return;
  const updates = settings.source_updates !== false;
  const shownViews = updates ? sourceViews.filter(([value]) => value !== 'approved')
    : [['', 'همه'], ['approved', 'تأییدشده'], ['error', 'خطای قبلی'], ['archived', 'بایگانی']];
  if (!shownViews.some(([value]) => value === sourceFilters.elements.status.value)) sourceFilters.elements.status.value = '';
  const view = sourceFilters.elements.status.value;
  const visible = visibleSources().sort(compareSources);
  const canGroup = !view && !sourceFilters.elements.q.value.trim();
  sourceLayout.closest('label').hidden = !canGroup || !visible.length;
  const grouped = canGroup && sourceLayout.value === 'grouped';
  const pages = grouped ? 1 : Math.ceil(visible.length / sourcesPerPage);
  sourcePage = Math.max(1, Math.min(sourcePage, pages));
  const start = (sourcePage - 1) * sourcesPerPage;
  const pageItems = visible.slice(start, start + sourcesPerPage);
  const filters = $('#source-status-filters');
  const filterButtons = shownViews.map(([value, name]) => `<button type="button" class="source-filter-chip" data-action="source-filter" data-view="${value}" aria-pressed="${view === value}">
    ${name} <span>${fa.format(sources.filter((source) => sourceMatches(source, value)).length)}</span></button>`).join('');
  if (filters.innerHTML !== filterButtons) {
    const active = filters.contains(document.activeElement) ? document.activeElement.dataset.view : undefined;
    filters.innerHTML = filterButtons;
    if (active !== undefined) $(`[data-view="${active}"]`, filters)?.focus({preventScroll: true});
  }
  const runningCount = sources.filter((source) => source.running).length;
  const queuedCount = sources.filter((source) => source.queued).length;
  const summary = updates
    ? [`${fa.format(sources.filter((source) => source.status === 'active' && source.notice_count > 0).length)} منبع فعال دارای اطلاعیه`]
    : [`${fa.format(sources.filter((source) => source.approved).length)} منبع تأییدشده`, 'به‌روزرسانی خاموش است'];
  if (updates && runningCount) summary.push(`${fa.format(runningCount)} در حال بررسی`);
  if (updates && queuedCount) summary.push(`${fa.format(queuedCount)} در صف`);
  $('#source-count').textContent = summary.join(' · ');
  $('.source-results-head').hidden = false;
  $('#source-results-count').textContent = pages > 1
    ? `${fa.format(start + 1)} تا ${fa.format(start + pageItems.length)} از ${fa.format(visible.length)} منبع`
    : `${fa.format(visible.length)} منبع در این نما`;
  const pagination = $('#source-pagination');
  pagination.hidden = pages < 2;
  const pageButtons = pages > 1
    ? `${button('قبلی', 'source-page', {id: sourcePage - 1, disabled: sourcePage === 1})}<span>صفحهٔ ${fa.format(sourcePage)} از ${fa.format(pages)}</span>${button('بعدی', 'source-page', {id: sourcePage + 1, disabled: sourcePage === pages})}`
    : '';
  if (pagination.innerHTML !== pageButtons) pagination.innerHTML = pageButtons;
  const retry = $('#retry-source-errors');
  const retryCount = updates && ['error', 'pending'].includes(view) ? retryableSources(visible).length : 0;
  retry.hidden = !retryCount && !sourceRetryBatch;
  retry.disabled = sourceRetryBatch;
  retry.textContent = sourceRetryBatch ? 'در حال بررسی منابع…' : `بررسی دوبارهٔ ${fa.format(retryCount)} خطای اتصال`;
  const expanded = new Set($$('.source-more[open]', sourceList).map((element) => element.closest('[data-source]').dataset.source));
  if (!visible.length) {
    const title = view === 'ready' && !sourceFilters.elements.q.value ? 'منبع آمادهٔ فعال‌سازی وجود ندارد' : 'منبعی با این فیلتر پیدا نشد';
    const explanation = view === 'ready' && settings.automatic_sources
      ? 'با اتصال خودکار، منابع پس از خواندن اطلاعیه به بخش «فعال» می‌روند.' : 'جست‌وجو یا وضعیت را تغییر دهید.';
    sourceList.innerHTML = sources.length
      ? empty(title, explanation, button('همهٔ منابع', 'clear-source-filters'), 'globe')
      : empty('هنوز منبعی اضافه نشده است', 'نشانی صفحهٔ اطلاعیه‌ها یا خوراک RSS یک سازمان را وارد کنید.', button('افزودن نخستین منبع', 'source-add', {style: 'primary', glyph: 'plus'}), 'globe');
  } else {
    sourceList.innerHTML = grouped
      ? sourceGroupCards(visible, updates, expanded)
      : pageItems.map((source) => sourceCard(source, updates, expanded)).join('');
  }
  sourceList.setAttribute('aria-busy', 'false');
  paint(sourceList);
}

async function retryVisibleSources() {
  if (sourceRetryBatch || settings.source_updates === false) return;
  const rows = retryableSources(visibleSources());
  if (!rows.length) return;
  const results = {checked: 0, queued: 0, failed: 0};
  sourceRetryBatch = true;
  for (const source of rows) pendingSources.add(source.id);
  renderSources();
  try {
    for (let index = 0; index < rows.length; index += 2) {
      await Promise.all(rows.slice(index, index + 2).map(async (source) => {
        try {
          const result = await api(`/sources/${source.id}/${source.tested ? 'crawl' : 'test'}`, 'POST', {});
          results[result.queued ? 'queued' : 'checked'] += 1;
        } catch {
          results.failed += 1;
        }
      }));
    }
    toast(`موفق ${fa.format(results.checked)} · در صف ${fa.format(results.queued)} · ناموفق ${fa.format(results.failed)}`);
  } finally {
    for (const source of rows) pendingSources.delete(source.id);
    sourceRetryBatch = false;
    await getSources().catch((error) => { renderSources(); toast(error.message, true); });
  }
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
      <input type="hidden" name="interval" value="${source.interval || 60}">
      <details class="settings-extra"><summary>جزئیات منبع</summary>
        <label class="form-field">نوع منبع<select name="method">${labels.map(([value, label]) => `<option value="${value}"${source.method === value ? ' selected' : ''}>${label}</option>`).join('')}</select></label>
        <label class="form-field">دسته‌بندی (اختیاری)<input name="category" maxlength="45" placeholder="مثلاً آموزش" value="${esc(source.category)}"></label>
        <label class="form-field">پیشوند مسیر مجاز<input name="scope" maxlength="250" dir="ltr" value="${esc(source.scope || '/')}" placeholder="/news"><small>آفاق همان دامنه و مسیرهای زیر این پیشوند را بررسی می‌کند.</small></label>
      </details>
      <p class="form-message" role="status" hidden></p>
      <div class="form-actions">${button('ذخیرهٔ منبع', '', {style: 'primary', type: 'submit'})}${button('انصراف', 'close-modal')}</div>
    </form>`);
}

async function sourceOperation(action, id) {
  if (pendingSources.has(id)) return;
  pendingSources.add(id);
  const startingModal = modal.open ? $('#modal-content').firstElementChild : null;
  renderSources();
  try {
    const result = await api(`/sources/${id}/${action}`, 'POST', {});
    if (result.queued) {
      toast('درخواست در صف بررسی قرار گرفت.');
    } else if (action === 'test' && !modal.open && pendingSources.size === 1) {
      const source = sources.find((entry) => entry.id === id);
      openModal('تست منبع موفق بود', 'نمونهٔ محتوای استخراج‌شده', `<div class="modal-body">
        <div class="status-block"><strong>${esc(result.title)}</strong><p>${esc(result.excerpt)}</p>
        ${result.published ? `<p>تاریخ انتشار: <bdi>${esc(publicationDate(result.published))}</bdi></p>` : ''}<p>دسترسی طبق robots.txt: ${esc(result.robots)}</p>
        ${link(result.url, 'مشاهدهٔ صفحهٔ اصلی', 'button text', 'external')}</div>
        <div class="form-actions">${source?.status !== 'active' ? button('تأیید و فعال‌سازی', 'source-activate', {id, style: 'primary'}) : ''}${button('بستن', 'close-modal')}</div></div>`);
    } else if (action === 'test') {
      toast('اتصال موفق بود. نمونه کنار منبع نمایش داده می‌شود.');
    } else if (action === 'crawl') {
      toast(`${fa.format(result.added)} اطلاعیهٔ تازه و ${fa.format(result.changed)} اصلاحیه ثبت شد.`);
    } else {
      if (startingModal && startingModal === $('#modal-content').firstElementChild) modal.close();
      toast({activate: 'منبع فعال شد و بررسی در صف زمان‌بندی قرار گرفت.', pause: 'زمان‌بندی منبع متوقف شد.', archive: 'منبع به بایگانی منتقل شد.', restore: 'منبع از بایگانی برگشت.'}[action]);
    }
  } catch (error) {
    if (startingModal && modal.open && startingModal === $('#modal-content').firstElementChild) {
      openModal('عملیات انجام نشد', error.message, `<div class="modal-body">${button('بستن', 'close-modal')}</div>`);
    } else {
      toast(error.message, true);
    }
  } finally {
    pendingSources.delete(id);
    try { await getSources(); } catch (error) { loadFailure(sourceList, error); }
  }
}

function settingsData() {
  const {key, model, automatic, source_updates: updates, checks_per_day: rate} = setupForm.elements;
  const data = {key: key.value, model: model.value, automatic: automatic.checked};
  if (!updates.disabled) data.source_updates = updates.checked;
  if (!rate.disabled) data.checks_per_day = Number(rate.value);
  if (settings.editorial) data.automatic_drafts = setupForm.elements.automatic_drafts.checked;
  return data;
}

async function testConnection(smoke = false) {
  const form = setupForm;
  const info = $('.form-message', form);
  const actions = $$('button', form);
  actions.forEach((action) => { action.disabled = true; });
  message(info, smoke ? 'در حال آزمون پاسخ متنی مدل…' : 'در حال دریافت فهرست مدل‌ها…');
  try {
    const {key, model} = settingsData();
    const result = await api('/settings/test', 'POST', {key, model, generate: smoke});
    if (result.generation_checked) {
      message(info, result.output_text || 'مدل پاسخ متنی معتبر داد.');
    } else {
      $('#models', form).innerHTML = result.models.map((model) => `<option value="${esc(model)}"></option>`).join('');
      message(info, result.model_found ? 'اتصال برقرار شد و مدل در فهرست GapGPT وجود دارد.' : 'اتصال برقرار شد. شناسهٔ مدل را از فهرست پیشنهادی بررسی کنید.');
    }
  } catch (error) {
    message(info, error.message, true);
  } finally {
    actions.forEach((action) => { action.disabled = false; });
  }
}

const draftFormats = {website: 'وب‌سایت', telegram: 'تلگرام', instagram: 'کپشن اینستاگرام', checklist: 'چک‌لیست', story: 'استوری فوری', reels: 'سناریوی ریلز و کپشن'};
const draftStates = {draft: ['پیش‌نویس', ''], approved: ['تأییدشده', 'good'], rejected: ['ردشده', 'bad'], stale: ['نسخهٔ قدیمی', 'warn']};
const stages = {queued: 'در صف تولید', design: 'در طراحی', editing: 'در تدوین', ready: 'آمادهٔ انتشار', published: 'منتشرشده'};
const channels = {instagram: 'اینستاگرام', telegram: 'تلگرام', website: 'وب‌سایت', other: 'سایر'};
const localInputTime = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Asia/Tehran', dateStyle: 'short', timeStyle: 'short', hourCycle: 'h23'});

function options(entries, current) {
  return entries.map(([value, name]) => `<option value="${esc(value)}"${value === current ? ' selected' : ''}>${esc(name)}</option>`).join('');
}

async function refreshEditorial(quiet = false) {
  const report = $('#editorial-report');
  if (!quiet) loading(report);
  try {
    const result = await api('/editorial');
    $('#editorial-count').textContent = `${fa.format(result.production.length)} در صف · ${fa.format(result.published)} منتشرشده`;
    const tasks = result.production.map((task) => `<a class="queue-task" href="/announcements/${task.announcement_id}?tab=draft">
      <bdi dir="ltr" class="priority-chip">${esc(task.priority)}</bdi> <span>${esc(stages[task.stage])}</span>
      ${task.target_at && task.target_at < Date.now() / 1000 ? tag('هدف گذشته', 'warn') : ''}
      <strong>${esc(task.title)}</strong><small>${esc(draftFormats[task.format])}${task.target_at ? ` · هدف ${stamp(task.target_at, dateTime)}` : ''}</small></a>`).join('');
    const performance = result.performance.map((row) => `<div class="performance-row"><strong>${esc(draftFormats[row.format] || row.format)}</strong>
      <small>${fa.format(row.measured)} محتوا · ${fa.format(row.views)} بازدید · ${fa.format(row.interactions)} تعامل${row.rate !== null ? ` · ${fa.format(row.rate)}٪` : ''}</small></div>`).join('');
    const measured = result.performance.filter((row) => row.rate !== null && row.measured >= 2);
    const tip = measured.length > 1
      ? `در آمار ثبت‌شده، ${draftFormats[measured[0].format] || measured[0].format} بیشترین نرخ تعامل را دارد. سهم این قالب را در چرخهٔ بعدی آزمایش کنید.`
      : 'با ثبت آمار چند انتشار در قالب‌های مختلف، بازدید و تعامل آن‌ها را مقایسه کنید.';
    report.innerHTML = `<h3>صف تولید</h3>${tasks ? `<div class="production-queue">${tasks}</div>` : '<p class="detail-muted">پیش‌نویس‌های تأییدشده اینجا دیده می‌شوند.</p>'}
      <h3>عملکرد انتشار</h3>${performance ? `<div class="performance-list">${performance}</div>` : '<p class="detail-muted">پس از انتشار، بازدید، ذخیره، اشتراک‌گذاری و اقدام را ثبت کنید.</p>'}
      ${performance ? `<p class="detail-muted">${esc(tip)}</p>` : ''}`;
  } catch (error) {
    $('#editorial-count').textContent = 'خطا در گرفتن گزارش';
    loadFailure(report, error);
  } finally {
    report.setAttribute('aria-busy', 'false');
  }
}

function productionPanel(draft) {
  const state = draft.production;
  if (!state?.approved_at) return '';
  const form = (action, contents, label) => `<form class="production-form" data-action="${action}" data-id="${draft.id}">${contents}
    ${button(label, '', {type: 'submit'})}<p class="form-message" role="status" hidden></p></form>`;
  if (state.published_at) {
    const measures = [['views', 'بازدید'], ['saves', 'ذخیره'], ['shares', 'اشتراک‌گذاری'], ['actions', 'اقدام']];
    return `<section class="production-panel"><h4>عملکرد انتشار</h4>
      <p class="detail-muted">${esc(channels[state.channel])} · ${stamp(state.published_at, dateTime)} ${state.url ? link(state.url, 'پیوند انتشار', 'brief-source', 'external') : ''}</p>
      ${form('metrics', `<div class="metrics-grid">${measures.map(([id, label]) => `<label class="form-field">${label}<input type="number" name="${id}" value="${state[id] ?? 0}" required min="0" max="1000000000"></label>`).join('')}</div>`, 'ذخیرهٔ آمار')}
    </section>`;
  }
  if (draft.status !== 'approved') return '';
  const target = state.target_at ? `هدف انتشار ${stamp(state.target_at, dateTime)}` : 'زمان هدف را در تقویم تعیین کنید.';
  const date = state.planned_at ? ` · تقویم ${stamp(state.planned_at, dateTime)}` : '';
  const planned = state.planned_at ? localInputTime.format(state.planned_at * 1000).replace(' ', 'T') : '';
  return `<section class="production-panel"><h4>تولید و انتشار ${tag(stages[state.stage], 'good')}</h4>
    <p class="detail-muted">${target}${date}</p>
    ${form('stage', `<label class="form-field">مرحلهٔ تولید<select name="stage">${options(Object.entries(stages).filter(([key]) => key !== 'published'), state.stage)}</select></label>`, 'ثبت مرحله')}
    ${form('plan', `<label class="form-field">زمان در تقویم به وقت تهران<input type="datetime-local" name="planned_at" dir="ltr" value="${planned}"></label>`, 'ذخیرهٔ تقویم')}
    <details class="settings-extra"><summary>ثبت انتشار انجام‌شده</summary>
      ${form('publish', `<label class="form-field">کانال<select name="channel" required><option value="">انتخاب کانال</option>${options(Object.entries(channels))}</select></label>
        <label class="form-field">پیوند انتشار (اختیاری)<input name="url" type="url" dir="ltr" maxlength="2048"></label>`, 'ثبت انتشار')}
    </details>
  </section>`;
}

function rememberDrafts() {
  for (const editor of $$('form.draft-editor', detail)) {
    trackedDrafts.set(Number(editor.dataset.id), {body: editor.elements.body.value, status: editor.elements.status?.value});
  }
}

function draftEditor(draft) {
  const locked = draft.status === 'stale' || !!draft.production?.published_at;
  const local = trackedDrafts.get(draft.id);
  const canApprove = !item.editorial || item.editorial.validity === 'verified';
  const choices = canApprove ? ['draft', 'approved', 'rejected'] : ['draft', 'rejected'];
  return `<details class="draft-work saved-draft" data-draft="${draft.id}">
    <summary><span>${draftFormats[draft.format]}</span>${tag(...draftStates[draft.status])}</summary>
    <form class="draft-editor" data-id="${draft.id}">
      <label class="form-field">متن پیش‌نویس<textarea name="body" dir="rtl" maxlength="16000" required${locked ? ' readonly' : ''}>${esc(local?.body ?? draft.body)}</textarea></label>
      <p class="form-message" role="status" hidden></p>
      <div class="draft-actions">
        ${locked ? '' : `<label class="form-field">وضعیت پیش‌نویس<select name="status">${options(choices.map((state) => [state, draftStates[state][0]]), local?.status ?? draft.status)}</select></label>${button('ذخیرهٔ پیش‌نویس', '', {type: 'submit', style: 'primary', glyph: 'check'})}`}
        ${button('کپی متن', 'draft-copy', {glyph: 'copy'})}
      </div>
    </form>${productionPanel(draft)}
  </details>`;
}

function overviewFacts(notice) {
  const analysis = notice.analysis || {};
  const brief = Object.fromEntries(Object.keys(briefLabels).map((key) => {
    const value = analysis[key];
    return [key, (Array.isArray(value) ? value[0] : value)?.value];
  }));
  return briefFacts({...notice, brief});
}

function overviewPanel() {
  const summary = noticeSummary(item, 330);
  const facts = overviewFacts(item);
  return `<div class="studio-section-head"><h2 id="overview-title">خلاصه</h2>
    ${button('کپی خلاصه', 'brief-copy', {style: 'text', glyph: 'copy'})}</div>
    <p class="studio-summary" dir="rtl">${esc(summary || 'جزئیات بیشتری برای خلاصه در دسترس نیست.')}</p>
    ${facts.length ? `<dl class="overview-facts">${facts.map(([label, text]) => `<div><dt>${label}</dt><dd>${esc(text)}</dd></div>`).join('')}</dl>` : ''}`;
}

function draftStorageKey() {
  return `afagh.previews.${item.id}.${item.version}`;
}

function readLocalDrafts() {
  try {
    const stored = JSON.parse(localStorage.getItem(draftStorageKey()) || '{}');
    return Object.fromEntries(Object.keys(draftFormats).filter((format) => typeof stored?.[format] === 'string').map((format) => [format, stored[format]]));
  } catch {
    return {};
  }
}

function saveLocalDrafts() {
  try {
    localStorage.setItem(draftStorageKey(), JSON.stringify(localDrafts));
    return true;
  } catch {
    return false;
  }
}

function draftForNotice(format) {
  const title = noticeText(item.title);
  const summary = noticeSummary(item, 260);
  const facts = overviewFacts(item);
  const deadline = facts.find(([label]) => label === briefLabels.deadline)?.[1];
  const dateLine = item.editorial?.published_date || item.published;
  const details = [summary, deadline ? `مهلت اعلام‌شده: ${deadline}` : '', dateLine ? `تاریخ انتشار: ${publicationDate(dateLine)}` : ''].filter(Boolean);
  const source = `${item.source_attribution ? 'منبع' : 'منبع رسمی'}: ${item.source}\n${item.url}`;
  const action = item.source_attribution ? 'پیش از اقدام، خبر را با مرجع رسمی تطبیق دهید.' : 'برای جزئیات و پیگیری، اطلاعیهٔ رسمی را ببینید.';
  const caption = [title, ...details, source].join('\n\n');

  switch (format) {
    case 'reels':
      return [
        `۰ تا ۷ ثانیه\nگفتار: ${title}\nروی تصویر: ${shortText(title, 95)}`,
        `۷ تا ۲۵ ثانیه\nگفتار: ${summaryLead(summary, 210) || 'جزئیات در اطلاعیهٔ رسمی آمده است.'}\nروی تصویر: ${deadline ? `مهلت: ${deadline}` : 'جزئیات اطلاعیه'}`,
        '۲۵ تا ۳۵ ثانیه\nگفتار: برای بررسی جزئیات و پیگیری، به پیوند منبع در کپشن بروید.\nروی تصویر: پیوند منبع در کپشن',
        `کپشن\n${caption}`,
      ].join('\n\n');
    case 'story':
      return [`اسلاید ۱\n${title}`, summary ? `اسلاید ۲\n${summaryLead(summary, 180)}` : '',
        `اسلاید ${summary ? '۳' : '۲'}\n${[deadline ? `مهلت اعلام‌شده: ${deadline}` : '', source].filter(Boolean).join('\n')}`].filter(Boolean).join('\n\n');
    case 'checklist':
      return [title, ...facts.map(([label, text]) => `• ${label}: ${text}`), `• ${action}`, source].join('\n\n');
    case 'instagram':
      return [title, ...details, action, source].join('\n\n');
    case 'telegram':
      return [title, summaryLead(summary, 210), deadline ? `مهلت: ${deadline}` : '', source].filter(Boolean).join('\n');
    default:
      return caption;
  }
}

function localDraftEditor(format, body, open = false) {
  return `<details class="draft-work local-draft" data-local-format="${format}"${open ? ' open' : ''}>
    <summary><span>${draftFormats[format]}</span>${tag('پیش‌نویس سریع', 'good')}</summary>
    <div class="draft-editor">
      <label class="form-field">متن پیش‌نویس<textarea data-local-body="${format}" dir="rtl" maxlength="16000">${esc(body)}</textarea></label>
      <div class="draft-actions">${button('کپی متن', 'draft-copy', {glyph: 'copy'})}</div>
      <p class="form-message" role="status" hidden></p>
    </div>
  </details>`;
}

function prepareLocalDrafts(formats) {
  const area = $('#local-drafts', detail);
  for (const format of formats) {
    const existing = $(`[data-local-format="${format}"]`, area);
    if (existing) {
      existing.open = true;
      continue;
    }
    localDrafts[format] = draftForNotice(format);
    area.insertAdjacentHTML('afterbegin', localDraftEditor(format, localDrafts[format], true));
  }
  paint(area);
  message($('#draft-message'), saveLocalDrafts() ? 'پیش‌نویس آماده شد.' : 'پیش‌نویس آماده است. برای نگه‌داری آن، متن را کپی کنید.');
}

function aiJobActive(job) {
  return job.state === 'queued' || job.state === 'running';
}

function draftJobs() {
  return (item.ai_jobs || []).filter((job) => job.action === 'drafts');
}

function draftJobList() {
  const latest = new Map(draftJobs().map((job) => [job.format, job]));
  const states = {queued: 'در صف', running: 'در حال اجرا', done: 'آماده', failed: 'خطا'};
  return [...latest.values()].map((job) =>
    `<li><strong>${esc(draftFormats[job.format])}</strong> ${tag(states[job.state], job.state === 'failed' ? 'bad' : job.state === 'done' ? 'good' : 'warn')}${job.error ? `<p>${esc(job.error)}</p>` : ''}</li>`
  ).join('');
}

function draftForm() {
  const formats = ['reels', 'instagram', 'story', 'website', 'telegram', 'checklist'];
  return `<form class="studio-create" id="draft-form">
    <details class="studio-formats"><summary><span>قالب محتوا</span><strong id="selected-formats"></strong></summary>
      <fieldset aria-label="قالب‌های محتوا" class="draft-format-options">
        ${formats.map((key) => `<label class="draft-format"><input name="format" type="checkbox" value="${key}"${selectedDraftFormats.has(key) ? ' checked' : ''}><span>${draftFormats[key]}</span></label>`).join('')}
      </fieldset>
    </details>
    <div class="studio-create-actions">
      <button type="submit" class="button primary" value="local">${icon('edit')} ساخت پیش‌نویس</button>
      ${settings.has_key ? `<button type="submit" class="button secondary" value="gapgpt">${icon('spark')} با GapGPT</button>` : ''}
    </div>
  </form>`;
}

function renderDetail() {
  if (!item) return;
  const scroll = window.scrollY;
  const historical = item.version !== item.current_version;
  const openDrafts = new Set($$('.saved-draft[open]', detail).map((body) => body.dataset.draft));
  const openPreviews = new Set($$('.local-draft[open]', detail).map((body) => body.dataset.localFormat));
  const currentLink = new URL(location.href);
  currentLink.searchParams.delete('version');
  document.title = `${noticeText(item.title)} | آفاق`;
  detail.innerHTML = `
    <header class="studio-header">
      <div class="studio-meta">${link(item.url, item.source, 'studio-source', 'external')}
        <span>${icon('calendar')} <span>انتشار</span> <bdi>${esc(publicationDate(item.editorial?.published_date || item.published))}</bdi></span>
        ${noticeViews(item.view_count)}
        ${item.source_attribution ? tag('انتساب بررسی نشده', 'warn') : ''}
        ${historical ? `${tag('نسخهٔ قبلی', 'warn')} <a class="studio-source" href="${esc(currentLink.pathname + currentLink.search)}">اطلاعیهٔ جاری</a>` : ''}
      </div>
      <h1 id="notice-title">${esc(noticeText(item.title))}</h1>
    </header>
    <section class="studio-card overview-card" id="overview-section" aria-labelledby="overview-title">${overviewPanel()}</section>
    <section class="studio-card" id="draft-section" aria-labelledby="draft-title">
      <div class="studio-section-head"><h2 id="draft-title">تولید محتوا</h2></div>
      ${historical ? `<a class="button secondary" href="${esc(currentLink.pathname + currentLink.search)}">باز کردن اطلاعیهٔ جاری</a>` : draftForm()}
      <p class="form-message" id="draft-message" role="status" hidden></p>
      <details class="studio-job-status" id="draft-status"${draftJobs().some(aiJobActive) ? ' open' : ''} ${draftJobs().length ? '' : 'hidden'}>
        <summary>وضعیت درخواست‌های GapGPT</summary>
        <ul class="ai-jobs" id="draft-jobs" aria-live="polite">${draftJobList()}</ul>
      </details>
      <div class="drafts" id="local-drafts">${Object.entries(localDrafts).map(([format, body]) => localDraftEditor(format, body, openPreviews.has(format))).join('')}</div>
      <div class="drafts" id="draft-results">${item.drafts.map(draftEditor).join('')}</div>
    </section>`;
  for (const draft of $$('.saved-draft', detail)) draft.open = openDrafts.has(draft.dataset.draft);
  updateAiControls();
  paint(detail);
  window.scrollTo(0, scroll);
}

async function showNotice(id, version) {
  const current = ++detailRequest;
  const firstView = !item;
  if (item) rememberDrafts();
  if (firstView) loading(detail);
  else detail.setAttribute('aria-busy', 'true');
  try {
    const [loaded] = await Promise.all([
      api(`/announcements/${id}${version ? `?version=${version}` : ''}`),
      settingsLoaded ? undefined : getSettings().catch(() => {}),
    ]);
    if (current !== detailRequest) return;
    const changed = !item || loaded.id !== item.id || loaded.version !== item.version;
    item = loaded;
    if (changed) localDrafts = readLocalDrafts();
    renderDetail();
    if (changed) window.scrollTo(0, 0);
    if (firstView && (routeParams.get('tab') === 'draft' || location.hash === '#draft-section')) {
      $('#draft-section', detail).scrollIntoView();
    }
  } catch (error) {
    if (current !== detailRequest) return;
    loadFailure(detail, error);
  } finally {
    if (current === detailRequest) detail.setAttribute('aria-busy', 'false');
  }
}

function updateAiControls() {
  const list = $('#draft-jobs', detail);
  const html = draftJobList();
  if (list && list.innerHTML !== html) list.innerHTML = html;
  const status = $('#draft-status', detail);
  if (status) status.hidden = !draftJobs().length;
  const form = $('#draft-form', detail);
  if (!form) return;
  const busy = new Set(draftJobs().filter(aiJobActive).map((job) => job.format));
  const choices = $$('input[name="format"]:checked', form).map((input) => input.value);
  $('#selected-formats', form).textContent = choices.length > 1 ? `${fa.format(choices.length)} قالب` : draftFormats[choices[0]] || 'انتخاب قالب';
  $('button[value="local"]', form).disabled = !choices.length;
  const generate = $('button[value="gapgpt"]', form);
  if (generate) generate.disabled = draftSubmissionPending || !choices.some((format) => !busy.has(format));
}

function acceptAiJobs(jobs) {
  const existing = new Map((item.ai_jobs || []).map((job) => [job.id, job]));
  for (const job of jobs) existing.set(job.id, aiJobActive(job) ? job : {...job, state: 'running'});
  item.ai_jobs = [...existing.values()];
  updateAiControls();
  refreshAiJobs();
}

function applyAiResults(updated) {
  if (JSON.stringify(item.analysis) !== JSON.stringify(updated.analysis)) {
    item.analysis = updated.analysis;
    const overview = $('#overview-section', detail);
    const copying = document.activeElement?.dataset.action === 'brief-copy';
    overview.innerHTML = overviewPanel();
    paint(overview);
    if (copying) $('[data-action="brief-copy"]', overview)?.focus({preventScroll: true});
  }
  const known = new Set(item.drafts.map((draft) => draft.id));
  const newDrafts = updated.drafts.filter((draft) => !known.has(draft.id));
  if (newDrafts.length) {
    item.drafts.unshift(...newDrafts);
    const results = $('#draft-results', detail);
    results.insertAdjacentHTML('afterbegin', newDrafts.map(draftEditor).join(''));
    for (const draft of newDrafts) $(`[data-draft="${draft.id}"]`, results).open = true;
    paint(results);
  }
}

async function refreshAiJobs() {
  if (!item || aiJobsLoading) return;
  aiJobsLoading = true;
  const current = item;
  try {
    const jobs = await api(`/ai/jobs?notice_id=${current.id}&version=${current.version}`);
    if (current !== item) return;
    const previous = new Map((current.ai_jobs || []).map((job) => [job.id, job.state]));
    if (jobs.some((job) => !aiJobActive(job) && previous.get(job.id) !== job.state)) {
      const updated = await api(`/announcements/${current.id}?version=${current.version}`);
      if (current !== item) return;
      current.ai_jobs = updated.ai_jobs || jobs;
      applyAiResults(updated);
    } else {
      current.ai_jobs = jobs;
    }
    updateAiControls();
  } catch {
    // The following poll will retry the update.
  } finally {
    aiJobsLoading = false;
  }
}

async function refresh(quiet = false) {
  if (currentPage === 'announcements') {
    await Promise.all([getNotices(quiet), getSources(quiet).catch(() => {})]);
  } else if (currentPage === 'sources') {
    if (!quiet) {
      if (!sourcesLoaded) loading(sourceList);
      else sourceList.setAttribute('aria-busy', 'true');
    }
    const jobs = [getSources(quiet).catch((error) => {
      if (quiet) return;
      if (sourcesLoaded) {
        sourceList.setAttribute('aria-busy', 'false');
        toast(error.message, true);
      } else {
        loadFailure(sourceList, error);
      }
    })];
    if (!settingsLoaded) jobs.push(getSettings().then(renderSources).catch((error) => { if (!quiet) toast(error.message, true); }));
    await Promise.all(jobs);
  } else if (currentPage === 'settings') {
    if (!settingsLoaded) await getSettings().catch((error) => {
      $('#connection-label').textContent = 'بارگیری تنظیمات انجام نشد.';
      message($('.form-message', setupForm), error.message, true);
    });
  } else if (currentPage === 'production') {
    await refreshEditorial(quiet);
  } else if (noticeId && !quiet) {
    await showNotice(noticeId, /^\d+$/.test(routeParams.get('version') || '') ? Number(routeParams.get('version')) : undefined);
  }
}

document.addEventListener('click', async (event) => {
  const target = event.target.closest('button[data-action]');
  if (!target || target.disabled) return;
  const {action, id} = target.dataset;
  try {
    if (action === 'open-menu') {
      if (!mobileViewport.matches || navigation.open) return;
      navigation.showModal();
      menuTrigger.setAttribute('aria-expanded', 'true');
    } else if (action === 'close-menu') {
      navigation.close();
    } else if (action === 'close-modal') {
      modal.close();
    } else if (action === 'refresh') {
      await refresh();
    } else if (action === 'filters') {
      const more = $('#advanced-filters');
      more.hidden = !more.hidden;
      target.setAttribute('aria-expanded', String(!more.hidden));
    } else if (action === 'clear-filters') {
      const currentView = filters.elements.view.value;
      filters.reset();
      filters.elements.view.value = currentView;
      pageNumber = 1;
      await getNotices();
    } else if (action === 'notice-view') {
      if (filters.elements.view.value === target.dataset.view) return;
      filters.elements.view.value = target.dataset.view;
      pageNumber = 1;
      loading(noticeList);
      await getNotices();
    } else if (action === 'clear-source-filters') {
      sourceFilters.reset();
      sourceFilters.elements.status.value = '';
      sourcePage = 1;
      renderSources();
    } else if (action === 'source-filter') {
      sourceFilters.elements.status.value = target.dataset.view;
      sourcePage = 1;
      renderSources();
    } else if (action === 'source-page') {
      sourcePage = Number(id);
      renderSources();
      $('.source-results-head').scrollIntoView({block: 'start'});
    } else if (action === 'source-group') {
      openSourceGroup = openSourceGroup === id ? '' : id;
      renderSources();
      $(`[data-action="source-group"][data-id="${id}"]`, sourceList)?.focus({preventScroll: true});
    } else if (action === 'retry-source-errors') {
      await retryVisibleSources();
    } else if (action === 'page') {
      pageNumber = Number(id);
      await getNotices();
      $('#notices').scrollIntoView({block: 'start'});
    } else if (action === 'source-add') {
      sourceForm();
    } else if (action === 'source-edit') {
      sourceForm(sources.find((source) => source.id === Number(id)));
    } else if (action.startsWith('source-')) {
      await sourceOperation(action.slice(7), Number(id));
    } else if (action === 'api-test' || action === 'api-smoke') {
      await testConnection(action === 'api-smoke');
    } else if (action === 'api-clear') {
      applySettings(await api('/settings', 'POST', {clear: true}));
      message($('.form-message', setupForm), 'کلید API از حافظهٔ این نشست پاک شد.');
    } else if (action === 'brief-copy' && item) {
      const published = item.editorial?.published_date || item.published;
      const lines = [noticeText(item.title), noticeSummary(item, 330), ...overviewFacts(item).map(([label, text]) => `${label} — ${text}`), published ? `انتشار — ${publicationDate(published)}` : '', `منبع — ${item.source}`, item.url];
      await navigator.clipboard.writeText(lines.filter(Boolean).join('\n'));
      toast('خلاصه و لینک منبع کپی شد.');
    } else if (action === 'draft-copy') {
      const editor = target.closest('.draft-editor');
      await navigator.clipboard.writeText($('textarea', editor).value);
      message($('.form-message', editor), 'متن کپی شد.');
    }
  } catch (error) {
    target.disabled = false;
    const info = $('.form-message', target.closest('form') || document);
    if (info && (info.closest('dialog[open]') || info.closest('#settings-form'))) message(info, error.message, true);
    else toast(error.message, true);
  }
});

document.addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.target;
  if (form === filters || form === sourceFilters) return;
  const submit = event.submitter || $('button[type="submit"]', form);
  if (form.id === 'draft-form' && item && submit.value !== 'gapgpt') {
    const formats = new FormData(form).getAll('format');
    if (formats.length) {
      $('.studio-formats', form).open = false;
      prepareLocalDrafts(formats);
    }
    return;
  }
  submit.disabled = true;
  const info = $('.form-message', form) || $('#draft-message');
  message(info, form.id === 'draft-form' ? 'در حال ثبت درخواست…' : 'در حال ذخیره…');
  try {
    if (form.id === 'source-form') {
      const id = form.dataset.id;
      await api(`/sources${id ? `/${id}` : ''}`, id ? 'PATCH' : 'POST', Object.fromEntries(new FormData(form)));
      modal.close();
      await getSources();
      toast(id ? 'تنظیمات منبع ذخیره شد.'
        : settings.source_updates === false ? 'منبع ذخیره و تأیید شد.'
        : settings.automatic_sources ? 'منبع ذخیره شد و اتصال آن خودکار بررسی می‌شود.' : 'منبع ذخیره شد. حالا اتصال آن را تست کنید.');
    } else if (form.id === 'settings-form') {
      applySettings(await api('/settings', 'POST', settingsData()));
      message(info, 'تنظیمات ذخیره شد.');
    } else if (form.id === 'draft-form' && item) {
      const {id, version} = item;
      const busy = new Set(draftJobs().filter(aiJobActive).map((job) => job.format));
      const formats = new FormData(form).getAll('format').filter((format) => !busy.has(format));
      if (!formats.length) throw new Error('دست‌کم یک قالب آمادهٔ اجرا را انتخاب کنید.');
      draftSubmissionPending = true;
      const replies = await Promise.allSettled(formats.map((format) =>
        api(`/announcements/${id}/drafts`, 'POST', {version, format, async: true})
      ));
      if (item?.id === id && item?.version === version) {
        const accepted = replies.filter((reply) => reply.status === 'fulfilled').map((reply) => reply.value.job);
        if (accepted.length) {
          acceptAiJobs(accepted);
          $('#draft-status', detail).open = true;
        }
        const errors = [...new Set(replies.filter((reply) => reply.status === 'rejected').map((reply) => reply.reason.message))];
        message($('#draft-message'), errors.join(' '), errors.length > 0);
      }
    } else if (form.classList.contains('production-form') && item) {
      const current = item;
      const draftId = form.dataset.id;
      const action = form.dataset.action;
      const updated = await api(`/drafts/${draftId}/production`, 'PATCH', {action, ...Object.fromEntries(new FormData(form))});
      if (item === current) {
        rememberDrafts();
        item.drafts = item.drafts.map((draft) => draft.id === updated.id ? updated : draft);
        renderDetail();
        const line = $(`.production-form[data-id="${draftId}"][data-action="${action}"] .form-message`);
        message(line, action === 'publish' ? 'انتشار ثبت شد.' : 'تغییر ذخیره شد.');
      }
    } else if (form.classList.contains('draft-editor') && item) {
      const versionItem = item;
      const updated = await api(`/drafts/${form.dataset.id}`, 'PATCH', {body: form.elements.body.value, status: form.elements.status.value});
      if (item === versionItem) {
        rememberDrafts();
        trackedDrafts.delete(updated.id);
        item.drafts = item.drafts.map((draft) => draft.id === updated.id ? updated : draft);
        renderDetail();
        message($(`.draft-editor[data-id="${updated.id}"] .form-message`), 'پیش‌نویس ذخیره شد.');
      }
    }
  } catch (error) {
    if (form.isConnected) message(info, error.message, true);
    else toast(error.message, true);
  } finally {
    if (form.id === 'draft-form') {
      draftSubmissionPending = false;
      if (item) updateAiControls();
    } else {
      submit.disabled = false;
    }
  }
});

filters.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { pageNumber = 1; getNotices(); }, 230);
});
sourceFilters.addEventListener('input', () => {
  sourcePage = 1;
  renderSources();
});
sourceLayout.addEventListener('change', () => {
  sourcePage = 1;
  const url = new URL(location.href);
  if (sourceLayout.value === 'alphabetical') url.searchParams.set('layout', 'alphabetical');
  else url.searchParams.delete('layout');
  history.replaceState(null, '', url);
  renderSources();
});
automaticSources.addEventListener('change', async () => {
  const previous = settings.automatic_sources;
  automaticSources.disabled = true;
  try {
    applySettings(await api('/settings', 'POST', {automatic_sources: automaticSources.checked}));
    renderSources();
    toast('تنظیم اتصال منابع ذخیره شد.');
  } catch (error) {
    automaticSources.checked = previous;
    automaticSources.disabled = false;
    toast(error.message, true);
  }
});
setupForm.elements.checks_per_day.addEventListener('input', showSchedule);
setupForm.elements.source_updates.addEventListener('change', showSchedule);
detail.addEventListener('input', (event) => {
  const format = event.target.dataset.localBody;
  if (!item || !format) return;
  localDrafts[format] = event.target.value;
  if (!saveLocalDrafts()) message($('#draft-message'), 'برای نگه‌داری ویرایش، متن را کپی کنید.');
});
detail.addEventListener('change', (event) => {
  if (event.target.form?.id !== 'draft-form' || event.target.name !== 'format') return;
  if (event.target.checked) selectedDraftFormats.add(event.target.value);
  else selectedDraftFormats.delete(event.target.value);
  updateAiControls();
});
navigation.addEventListener('close', () => menuTrigger.setAttribute('aria-expanded', 'false'));
navigation.addEventListener('click', (event) => {
  if (event.target !== navigation) return;
  const {left, top, right, bottom} = navigation.getBoundingClientRect();
  if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) navigation.close();
});
function syncNavigation() {
  const container = mobileViewport.matches ? $('#mobile-menu') : $('#desktop-menu');
  if (!mobileViewport.matches && navigation.open) navigation.close();
  if (primaryNavigation.parentElement !== container) container.append(primaryNavigation);
}
mobileViewport.addEventListener('change', syncNavigation);
syncNavigation();

$('#today').textContent = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {weekday: 'long', month: 'long', day: 'numeric', timeZone: 'Asia/Tehran'}).format(new Date());
const activePage = currentPage === 'detail' ? 'announcements' : currentPage;
for (const link of $$('[data-nav]')) {
  if (link.dataset.nav === activePage) link.setAttribute('aria-current', 'page');
}
const page = document.querySelector(`[data-page="${currentPage}"]`);
page.hidden = false;
if (currentPage === 'detail') {
  const list = routeParams.get('list');
  if (list && list.length <= 1500) {
    const previous = new URL('/announcements', location.origin);
    previous.search = list;
    $('.back-link').href = previous;
  }
} else if (currentPage === 'sources') {
  sourceLayout.value = routeParams.get('layout') === 'alphabetical' ? 'alphabetical' : 'grouped';
  document.title = 'منابع اطلاع‌رسانی | آفاق';
} else if (currentPage === 'announcements') {
  const requestedView = routeParams.get('view');
  filters.elements.view.value = ['all', 'featured', 'popular'].includes(requestedView)
    ? requestedView : [...routeParams].some(([name]) => name !== 'view') ? 'all' : 'featured';
  for (const [name, value] of routeParams) {
    if (name === 'view') continue;
    const field = filters.elements.namedItem(name);
    if (!field) continue;
    if (['source', 'category', 'group'].includes(name)) field.add(new Option(value, value));
    field.value = value;
  }
  pageNumber = Math.max(1, Math.min(100000, Math.floor(Number(routeParams.get('page')) || 1)));
  if (['status', 'category', 'group', 'ai', 'priority', 'validity', 'from', 'to', 'sort'].some((name) => filters.elements[name].value)) {
    $('#advanced-filters').hidden = false;
    $('[data-action="filters"]').setAttribute('aria-expanded', 'true');
  }
} else {
  document.title = `${$('h1', page).textContent} | آفاق`;
}
paint();
const movedPage = { '#sources': '/sources', '#editorial-panel': '/production', '#settings': '/settings' }[location.hash];
if (currentPage === 'announcements' && movedPage) {
  location.replace(movedPage);
} else {
  if (currentPage === 'sources' && routeParams.get('new') === '1') sourceForm();
  refresh();
}
if (['announcements', 'sources', 'production'].includes(currentPage)) {
  setInterval(() => {
    if (document.hidden || modal.open || navigation.open || $('[data-page]:not([hidden]) [aria-busy="true"]')) return;
    if (currentPage === 'sources' && settings.source_updates === false) return;
    refresh(true);
  }, currentPage === 'sources' ? 4000 : 12000);
}
if (currentPage === 'detail') {
  setInterval(() => { if (!document.hidden) refreshAiJobs(); }, 3000);
}
