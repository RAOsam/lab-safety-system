import requests, sys, time
sys.stdout.reconfigure(encoding='utf-8')

base = 'http://localhost:8001'

questions = [
    '实验室有哪些基本安全规范？',
    '发生化学品泄漏应该如何处理？',
    '如何正确使用灭火器？',
    '气瓶存放有哪些安全要求？',
    '实验室用电安全注意事项？',
    '化学品泄漏应急处理流程？'
]

for i, q in enumerate(questions, 1):
    try:
        r = requests.post(f'{base}/api/qa/ask',
            json={'question': q, 'user_id': 1}, timeout=180)
        ans = r.json().get('answer', '')
        is_hazard = '隐患类型' in ans
        label = '隐患格式' if is_hazard else '知识科普'
        print(f'{i}. {q[:25]}... {len(ans)}字 {label}')
    except Exception as e:
        print(f'{i}. ERROR: {str(e)[:40]}')
