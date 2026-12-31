"""Run the five required prompts against the REAL provider and save actual outputs."""
import argparse
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from farraz.agent import run_agent

CASES = [
    {'id':'documents','message':'الواي فاي متصل لكن المواقع ما تفتح على جهازي فقط. وش خطوات الفحص؟','expected_tools':['search_documents']},
    {'id':'own_tool','message':'وش حالة البلاغ FR-1001؟','expected_tools':['ticket_status']},
    {'id':'both','message':'الإنترنت مقطوع عن 12 موظف. وش نسوي ووش الأولوية؟','expected_tools':['search_documents','assess_priority']},
    {'id':'no_answer','message':'وين عنوان مكتب الدعم ووش رقم جوالهم؟','expected_tools':['search_documents']},
    {'id':'free','message':'هلا، وش تقدر تساعدني فيه؟','expected_tools':[]}
]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--prompt',choices=['A','B'],default='B');args=parser.parse_args()
    key=os.getenv('GEMINI_API_KEY')
    if not key:raise SystemExit('GEMINI_API_KEY is required. No live results were generated.')
    outputs=[]
    for case in CASES:
        result=run_agent({'message':case['message'],'prompt_version':args.prompt},key=key)
        outputs.append({'case':case, 'actual_tools':[t['tool'] for t in result['trace']], 'output':result})
        print(case['id'],outputs[-1]['actual_tools'])
    path=Path(__file__).resolve().parent.parent/'results'/f'live-{args.prompt}.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(outputs,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Saved',path.name,'— actual provider outputs; inspect correctness manually, not just tool names.')

if __name__=='__main__':main()
