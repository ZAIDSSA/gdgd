'use strict';
const $ = (selector) => document.querySelector(selector);
const state = {key: '', token: '', history: [], busy: false, serverKey: false, drafts: []};
try { const saved = JSON.parse(localStorage.getItem('farraz-drafts') || '[]'); state.drafts = Array.isArray(saved) ? saved.filter(x => x && typeof x.title === 'string' && typeof x.description === 'string' && typeof x.draft_id === 'string') : []; } catch { state.drafts = []; }
const toolNames = {lookup_guide:'قراءة قسم الدليل', search_documents:'البحث الدلالي في الدليل', assess_priority:'حساب أولوية البلاغ', ticket_status:'قراءة حالة التذكرة التعليمية', prepare_ticket:'تجهيز مسودة البلاغ'};
const categories = {network:'الشبكات',account:'الحسابات',vpn:'VPN',email:'البريد',printer:'الأجهزة والطابعات',application:'التطبيقات',security:'الأمن',other:'عام'};
function element(tag, className, text) { const node = document.createElement(tag); if (className) node.className = className; if (text !== undefined) node.textContent = text; return node; }
function toast(text) { $('#toast').textContent = text; $('#toast').hidden = false; setTimeout(() => $('#toast').hidden = true, 3500); }
function connection(label, ready) { $('#connection').replaceChildren(element('i'), document.createTextNode(label)); $('#connection').classList.toggle('ready', ready); }
function download(name, data) { const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:'application/json;charset=utf-8'})); const link = element('a'); link.href = url; link.download = name; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
function showView(name) { for (const view of ['chat','knowledge','drafts']) { $(`#${view}-view`).hidden = view !== name; $(`[data-view="${view}"]`).classList.toggle('active', view === name); } $('#page-title').textContent = {chat:'المساعد الذكي',knowledge:'دليل الدعم',drafts:'مسودات البلاغات'}[name]; if (name === 'knowledge') loadKnowledge(); if (name === 'drafts') renderDrafts(); }
document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => showView(button.dataset.view)));
$('#settings').addEventListener('click', () => { $('#api-key').value = state.key; $('#access-token').value = state.token; $('#settings-dialog').showModal(); });
$('#close-settings').addEventListener('click', () => $('#settings-dialog').close());
$('#connection-form').addEventListener('submit', event => { event.preventDefault(); state.key = $('#api-key').value.trim(); state.token = $('#access-token').value.trim(); $('#api-key').value = ''; $('#access-token').value = ''; $('#settings-dialog').close(); connection(state.key || state.serverKey ? 'الاتصال مجهّز · لم يُختبر بعد' : 'يحتاج ربط النموذج', Boolean(state.key || state.serverKey)); toast('حُفظت إعدادات الاتصال في ذاكرة الجلسة فقط.'); });
$('#forget-key').addEventListener('click', () => { state.key = ''; state.token = ''; $('#api-key').value = ''; $('#access-token').value = ''; connection(state.serverKey ? 'اتصال الخادم مجهّز' : 'يحتاج ربط النموذج', state.serverKey); toast('مُسحت بيانات الاتصال من الذاكرة.'); });
document.querySelectorAll('[data-example]').forEach(button => button.addEventListener('click', () => { $('#message').value = button.dataset.example; $('#message').focus(); }));
$('#message').addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); $('#composer').requestSubmit(); } });
$('#clear').addEventListener('click', () => { if (state.busy) return; state.history = []; $('#conversation').replaceChildren(); $('#welcome').hidden = false; $('.hero').hidden = false; $('#message').value = ''; });

function renderAnswer(data) {
  const result = data.result;
  const box = element('article', 'message assistant');
  const heading = element('div', 'message-heading'); heading.append(element('strong', '', '✦ فرّاز'));
  heading.append(element('span', 'badge' + (['P1','P2'].includes(result.priority) ? ' urgent' : ''), `${categories[result.category]} · ${result.priority === 'unknown' ? 'الأولوية غير محددة' : result.priority}`)); box.append(heading);
  box.append(element('p', 'answer-text', result.answer));
  if (result.steps.length) { const list = element('ol','steps'); result.steps.forEach(step => list.append(element('li','',step))); box.append(list); }
  if (result.needs_person) box.append(element('p','badge','يحتاج مراجعة مختص'));
  if (result.follow_up.length) { const follow = element('div','follow-up'); follow.append(element('strong','','عشان نكمل:')); result.follow_up.forEach(question => follow.append(element('div','',question))); box.append(follow); }
  if (data.sources.length) {
    const links = element('div','sources');
    data.sources.forEach(source => { const button = element('button','',`${source.id} · ${source.title}`); button.type = 'button'; const detail = element('div','source-content',source.text); detail.hidden = true; button.addEventListener('click', () => detail.hidden = !detail.hidden); links.append(button); box.append(detail); }); box.append(links);
  }
  const trace = element('details','trace'); trace.append(element('summary','',`سجل التنفيذ · ${data.trace.length} استدعاء أداة`));
  if (!data.trace.length) trace.append(element('p','','أجاب النموذج دون الحاجة لاستدعاء أداة.'));
  data.trace.forEach(call => { const item = element('div','trace-item'); item.append(element('strong','',`${call.step}. ${toolNames[call.tool] || call.tool}`)); item.append(element('pre','',JSON.stringify({input:call.input,result:call.result},null,2))); trace.append(item); }); box.append(trace);
  box.append(element('div','usage',`${data.model} · ${data.elapsed_seconds} ثانية · ${data.usage.input_tokens} رمز إدخال / ${data.usage.output_tokens} رمز إخراج`));
  const exportButton = element('button','text-button','تنزيل نتيجة هذه التجربة'); exportButton.addEventListener('click', () => download('farraz-run.json',data)); box.append(exportButton);
  $('#conversation').append(box);
  for (const draft of data.drafts || []) if (!state.drafts.some(saved => saved.draft_id === draft.draft_id)) state.drafts.unshift(draft);
  try { localStorage.setItem('farraz-drafts', JSON.stringify(state.drafts.slice(0,50))); } catch { toast('تعذر حفظ المسودات؛ يمكنك تنزيل نتيجة التجربة.'); }
  $('#draft-count').textContent = state.drafts.length;
}
$('#composer').addEventListener('submit', async event => {
  event.preventDefault(); if (state.busy) return;
  const message = $('#message').value.trim(); if (!message) return;
  if (!state.key && !state.serverKey) { $('#settings-dialog').showModal(); return; }
  state.busy = true; $('#send').disabled = true; $('#busy').hidden = false; $('#welcome').hidden = true; $('.hero').hidden = true;
  $('#conversation').append(element('div','message user',message)); $('#message').value = '';
  try {
    const headers = {'Content-Type':'application/json'}; if (state.key) headers['x-gemini-key'] = state.key; if (state.token) headers['x-access-token'] = state.token;
    const response = await fetch('/api/chat', {method:'POST',headers,body:JSON.stringify({message,history:state.history.slice(-12)})});
    let data; try { data = await response.json(); } catch { throw new Error('تعذر قراءة رد الخادم. تحقق من اكتمال النشر.'); }
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر إكمال الطلب.');
    renderAnswer(data); state.history.push({role:'user',content:message},{role:'assistant',content:data.result.answer.slice(0,3000)}); state.history = state.history.slice(-12); connection('متصل · '+data.model,true);
  } catch (error) { $('#conversation').append(element('div','message error',error.message)); $('#message').value = message; connection('لم يكتمل الطلب · راجع الرسالة',false); }
  finally { state.busy = false; $('#send').disabled = false; $('#busy').hidden = true; $('#message').focus(); }
});
async function loadKnowledge() {
  if ($('#knowledge-list').childElementCount) return;
  try { const response = await fetch('/api/knowledge'); if (!response.ok) throw new Error(); const data = await response.json(); for (const item of data.documents) { const card = element('article','knowledge-card'); const heading = element('h3'); heading.append(element('code','',item.id),document.createTextNode(item.title)); card.append(heading,element('p','',item.text)); $('#knowledge-list').append(card); } }
  catch { $('#knowledge-list').append(element('p','message error','تعذر تحميل دليل الدعم. أعد تحميل الصفحة.')); }
}
function renderDrafts() {
  $('#draft-list').replaceChildren(); $('#draft-count').textContent = state.drafts.length;
  if (!state.drafts.length) { $('#draft-list').append(element('div','empty-state','ما فيه مسودات للحين. اطلب من المساعد يجهز لك مسودة بلاغ.')); return; }
  state.drafts.forEach(draft => { const card = element('article','draft-card'); card.append(element('div','draft-id',draft.draft_id),element('h3','',draft.title),element('p','',draft.description),element('span','badge','مسودة محلية · لم تُرسل'));
    const actions = element('div','draft-actions'); const save = element('button','button','تنزيل JSON'); save.addEventListener('click',() => download(`${draft.draft_id}.json`,draft)); const remove = element('button','text-button','حذف المسودة'); remove.addEventListener('click', () => { state.drafts = state.drafts.filter(x => x.draft_id !== draft.draft_id); try { localStorage.setItem('farraz-drafts',JSON.stringify(state.drafts)); } catch {} renderDrafts(); }); actions.append(save,remove); card.append(actions); $('#draft-list').append(card); });
}
$('#draft-count').textContent = state.drafts.length;
fetch('/api/health').then(response => { if (!response.ok) throw new Error(); return response.json(); }).then(data => { state.serverKey = data.server_key_configured; connection(data.embedded ? 'نموذج Qwen على الخادم' : data.gateway_configured ? 'اتصال Vercel مجهّز' : state.serverKey ? 'مفتاح الخادم مجهّز' : 'يحتاج ربط النموذج',state.serverKey); }).catch(() => connection('الخادم غير متاح',false));
