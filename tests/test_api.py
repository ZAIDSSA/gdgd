"""HTTP contract tests: no provider calls and no credential printing."""
import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from api.index import app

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
