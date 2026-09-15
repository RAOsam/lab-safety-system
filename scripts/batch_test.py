
import requests, sys, time, json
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

results = []
for i, q in enumerate(questions, 1):
    try:
        start = time.time()
        r = requests.post(f'{base}/api/qa/ask',
            json={'question': q, 'user_id': 1}, timeout=180)
        ans = r.json().get('answer', '')
        elapsed = time.time() - start
        is_hazard = '隐患类型' in ans
        results.append({
            'num': i, 'question': q, 'len': len(ans),
            'is_hazard': is_hazard, 'elapsed': round(elapsed, 1),
            'preview': ans[:60]
        })
    except Exception as e:
        results.append({
            'num': i, 'question': q, 'error': str(e)[:60]
        })

# 写结果到文件
with open('E:/lab-safety-system/scripts/test_result.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

# 同时打印
for r in results:
    if 'error' in r:
        print(f'{r["num"]}. ERROR: {r["error"]}')
    else:
        label = '❌隐患格式' if r['is_hazard'] else '✅知识科普'
        print(f'{r["num"]}. {r["question"]} | {r["len"]}字 | {label} | {r["elapsed"]}s')
        print(f'   开头: {r["preview"]}')
        print()
