"""HTTP contract tests: no provider calls and no credential printing."""
import json
import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from api.index import app
from farraz.gateway import Gateway

class ApiTests(unittest.TestCase):
    def setUp(self):self.client=TestClient(app)
    def test_frontend_and_knowledge(self):
        page=self.client.get('/')
        self.assertEqual(page.status_code,200)
        self.assertIn('فرّاز',page.text)
        self.assertEqual(len(self.client.get('/api/knowledge').json()['documents']),11)
    def test_missing_key_is_explicit(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'','FARRAZ_ACCESS_TOKEN':''}):
            response=self.client.post('/api/chat',json={'message':'هلا'})
            self.assertEqual(response.status_code,503)
    @patch.dict(os.environ, {'VERCEL':'', 'GEMINI_API_KEY':'', 'AI_GATEWAY_API_KEY':'',
                             'VERCEL_OIDC_TOKEN':'', 'FARRAZ_ACCESS_TOKEN':''})
    def test_local_client_cannot_supply_platform_identity(self):
        response = self.client.post('/api/chat', json={'message':'hello'},
                                    headers={'x-vercel-oidc-token':'untrusted'})
        self.assertEqual(response.status_code,503)

    @patch.dict(os.environ, {'VERCEL':'1','FARRAZ_EMBEDDED':'0', 'GEMINI_API_KEY':'', 'AI_GATEWAY_API_KEY':'',
                             'VERCEL_OIDC_TOKEN':'', 'FARRAZ_ACCESS_TOKEN':''})
    def test_platform_gateway_uses_ticket_tool(self):
        headers = {'x-vercel-oidc-token':'test-only'}
        health = self.client.get('/api/health',headers=headers)
        self.assertTrue(health.json()['gateway_configured'])
        self.assertNotIn('test-only',health.text)
        fn = {'name':'ticket_status','arguments':json.dumps({'ticket_id':'FR-1001'})}
        answer = dict(answer='قيد المعالجة',category='vpn',priority='unknown',
                      steps=[], sources=[],needs_person=False,follow_up=[])
        messages = [{'tool_calls':[{'id':'call1','function':fn}]},
                    {'content':'done'}, {'content':json.dumps(answer)}]
        responses = [{'choices':[{'message':m}]} for m in messages]
        with patch.object(Gateway,'request',side_effect=responses) as mock:
            response = self.client.post('/api/chat',headers=headers,json={'message':'وش حالة FR-1001؟'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['trace'][0]['tool'],'ticket_status')
        self.assertNotIn('test-only',response.text)
        tool_reply = mock.call_args_list[1].args[1]['messages'][-1]
        self.assertEqual(tool_reply['role'],'tool')
        self.assertEqual(tool_reply['tool_call_id'],'call1')
        self.assertTrue(mock.call_args.args[1]['response_format']['json_schema']['strict'])

    def test_gateway_orders_embedding_results(self):
        rows = [{'index':1,'embedding':[0,1]}, {'index':0,'embedding':[1,0]}]
        with patch.object(Gateway,'request',return_value={'data':rows}):
            self.assertEqual(Gateway('test').embed(['a','b'],'RETRIEVAL_DOCUMENT'),[[1,0],[0,1]])

    @patch.dict(os.environ, {'FARRAZ_EMBEDDED':'1','GEMINI_API_KEY':'','FARRAZ_ACCESS_TOKEN':''})
    def test_embedded_dispatch(self):
        with patch('farraz.embedded.route',return_value=('NET',{'prompt_tokens':20,'completion_tokens':1})):
            response=self.client.post('/api/chat',json={'message':'الإنترنت مقطوع عن 12 موظف. جهز مسودة بلاغ'})
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertEqual(data['result']['priority'],'P1')
        self.assertFalse(data['drafts'][0]['sent'])
        self.assertEqual([t['tool'] for t in data['trace']],['lookup_guide','assess_priority','prepare_ticket'])
        self.assertIsNone(data['embedding_model'])

    def test_health_does_not_claim_live(self):
        health=self.client.get('/api/health').json()
        self.assertNotIn('live',health)
        self.assertNotIn('key',health)
    def test_invalid_input(self):
        self.assertEqual(self.client.post('/api/chat',json={'message':''}).status_code,422)
    def test_reject_cross_origin(self):
        self.assertEqual(self.client.post('/api/chat',headers={'origin':'https://wrong.example'},json={'message':'هلا'}).status_code,403)
    def test_security_headers(self):
        response=self.client.get('/')
        self.assertEqual(response.headers['x-content-type-options'],'nosniff')
        self.assertIn("script-src 'self'",response.headers['content-security-policy'])
    def test_large_request(self):
        response=self.client.post('/api/chat',content='x'*33000)
        self.assertEqual(response.status_code,413)

if __name__=='__main__':unittest.main()
