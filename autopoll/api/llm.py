import os
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from openai import OpenAI

# 确保项目根目录在 sys.path 中，以便导入 autopoll 其他模块
root_path = str(Path(__file__).resolve().parent.parent.parent)
if root_path not in sys.path:
    sys.path.append(root_path)

try:
    from .CONSTANT import load_env, SYSTEM_PROMPT
except (ImportError, ValueError):
    from autopoll.api.CONSTANT import load_env, SYSTEM_PROMPT

from autopoll.logger import setup_logger

load_env()
logger = setup_logger("autopoll.api.llm")

provider_url = os.environ.get('PROVIDER_URL')
provider_model = os.environ.get('PROVIDER')
api_key = os.environ.get('API_KEY')

assert provider_url is not None, "PROVIDER_URL is not set, please check .env file"
assert provider_model is not None, "PROVIDER is not set, please check .env file"
assert api_key is not None, "API_KEY is not set, please check .env file"

logger.info(f"PROVIDER_URL: {provider_url}")
logger.info(f"PROVIDER_MODEL: {provider_model}")
logger.info(f"API_KEY: {'*' * (len(api_key) - 5)}{api_key[-5:]}")

client = OpenAI(
    api_key=api_key, 
    base_url=provider_url
    )

def extract_answer(answer_long, left='(ans)', right='(/ans)'):
    try:
        answer = answer_long.split(left)[1].split(right)[0].strip()
    except:
        answer = answer_long.split(left)[-1].strip()
        logger.warning("The answer might be too long to be truncated (missing closing tag?)")
    return answer

def get_response(client, prompt, answer_truncate=False):
    response = client.chat.completions.create(
        model=provider_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        stream=False,
        # extra_body={"thinking":{"type": "enabled"}}
    )
    answer = response.choices[0].message.content
    if answer_truncate:
        answer = extract_answer(answer)
    return answer

import concurrent.futures

def get_n_responses(client, prompt, n_responses=5, answer_truncate=False):
    results = []
    required_responses = max(1, n_responses // 2 + 1)
    
    executor = ThreadPoolExecutor(max_workers=n_responses)
    futures = [executor.submit(get_response, client, prompt, answer_truncate) for _ in range(n_responses)]
    
    try:
        # 设定总超时为 160 秒，保证在 voter 的 180 秒之前返回部分结果
        for future in concurrent.futures.as_completed(futures, timeout=160):
            try:
                res = future.result()
                results.append(res)
                
                if len(results) >= required_responses:
                    from collections import Counter
                    counts = Counter(results)
                    if counts.most_common(1)[0][1] >= required_responses:
                        logger.info(f"提前得出多数派答案 ({counts.most_common(1)[0][1]}/{n_responses})")
                        break
                    elif len(results) == n_responses:
                        break
            except Exception as e:
                logger.warning(f"单次 LLM 请求失败: {e}")
    except concurrent.futures.TimeoutError:
        logger.warning(f"LLM 批处理请求超时，使用已收集 of {len(results)} 个结果继续...")
    finally:
        # 关键修复点：使用 wait=False 关闭线程池，不需要等待那些还没跑完的“慢请求”
        # 这样主流程可以立刻拿到结果并进行推荐，而慢线程会在后台慢慢结束或随进程退出
        executor.shutdown(wait=False)
            
    return results

if __name__ == "__main__":
    example_question_1 = """
6.1 Credit card ID number should be store as:
==================================================
 [1] INT
 [2] CHAR
 [3] VARCHAR
 [4] FLOAT
    """
    example_question_2="""
4.1 In One-to-Many relationships, FK should be in which side?
==================================================
[1] One side
[2] Many side
[3] Depends on minimum cardinality
[4] Both are ok
    """

    example_question_3 = """
    Which WHERE clause is correct
==================================================
  [1] WHERE OffTerm = 'FALL' AND OffYear = 2002 OR OffTerm = 'WINTER' AND OffYear = 2003
  [2] WHERE (OffTerm = 'FALL' OR OffTerm = 'WINTER') AND (OffYear = 2002 OR OffYear = 2003)
  [3] WHERE (OffTerm = 'FALL' AND OffYear = 2002} OR (OffTerm = 'WINTER' AND OffYear = 2003}
  [4] WHERE OffTerm IN ('FALL', 'WINTER') AND OffYear IN (2002, 2003)   
    """
    num_requests = 3
    logger.info(f"Starting {num_requests} concurrent requests...")
    responses = get_n_responses(client, example_question_3, num_requests, True)
    for i, res in enumerate(responses):
        logger.info(f"Response {i+1}: {res}")