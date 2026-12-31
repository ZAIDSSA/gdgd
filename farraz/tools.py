"""Allowlisted tools: these functions run, not the model's claimed actions."""
import json
import uuid
from datetime import datetime, timezone
from .knowledge import ROOT, search_documents
from .models import SearchInput, PriorityInput, TicketInput, DraftInput

def assess_priority(affected_users, service_down, security_incident, information_only):
    if security_incident or (service_down and affected_users >= 10):
        priority, response = 'P1', '15 دقيقة'
    elif service_down and affected_users >= 2:
        priority, response = 'P2', 'ساعة'
    elif information_only:
        priority, response = 'P4', 'يوم عمل'
    else:
        priority, response = 'P3', '4 ساعات عمل'
    return {'priority': priority, 'initial_response': response, 'source': 'SLA-01',
            'note': 'أولوية محسوبة وفق سياسة تعليمية، وليست موعد حل أو التزام جهة فعلية.'}

def ticket_status(ticket_id):
    tickets = json.loads((ROOT / 'data/tickets.json').read_text(encoding='utf-8'))
    return next((t for t in tickets if t['id'] == ticket_id),
                {'found': False, 'ticket_id': ticket_id, 'fictional': True,
                 'message': 'هذا الرقم غير موجود في مجموعة التذاكر التعليمية.'})

def prepare_ticket(title, description, category):
    return {'draft_id': 'DRAFT-' + uuid.uuid4().hex[:8].upper(), 'title': title,
            'description': description, 'category': category, 'status': 'draft',
            'created_at': datetime.now(timezone.utc).isoformat(), 'sent': False,
            'note': 'مسودة جاهزة للتنزيل فقط؛ لم تُرسل إلى أي نظام خارجي.'}

TOOL_SPEC = {
    'search_documents': (SearchInput, 'ابحث دلاليًا في دليل الدعم التعليمي عن إجراء أو قاعدة. استدعِها قبل تقديم خطوات فحص أو تفسير سياسة.'),
    'assess_priority': (PriorityInput, 'احسب الأولوية وفق سياسة الجهة الافتراضية. استخدم فقط عددًا ذكره المستخدم، ولا تفترض عدد المتأثرين.'),
    'ticket_status': (TicketInput, 'اقرأ حالة تذكرة تعليمية برقم FR-1001 إلى FR-1003. استخدمها عند السؤال عن حالة بلاغ؛ ليست حالة الشبكة الحية.'),
    'prepare_ticket': (DraftInput, 'جهز مسودة بلاغ قابلة للتنزيل عندما يطلب المستخدم ذلك. لا ترسلها ولا تنشئ تذكرة في نظام خارجي.')}

def declarations():
    return [{'name': name, 'description': desc, 'parametersJsonSchema': model.model_json_schema()}
            for name, (model, desc) in TOOL_SPEC.items()]

def execute(name, arguments, provider):
    if name not in TOOL_SPEC:
        raise ValueError('Unknown tool')
    validated = TOOL_SPEC[name][0].model_validate(arguments).model_dump()
    if name == 'search_documents':
        return search_documents(validated['query'], provider)
    functions = {'assess_priority': assess_priority, 'ticket_status': ticket_status, 'prepare_ticket': prepare_ticket}
    return functions[name](**validated)
