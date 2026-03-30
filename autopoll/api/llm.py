import os
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from openai import OpenAI

# 确保项目根目录在 sys.path 中，以便导入 autopoll 其他模块
root_path = str(Path(__file__).resolve().parent.parent.parent)
if root_path not in sys.path:
    sys.path.append(root_path)

from CONSTANT import load_env, SYSTEM_PROMPT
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
        extra_body={"thinking":{"type": "enabled"}}
    )
    answer = response.choices[0].message.content
    if answer_truncate:
        answer = extract_answer(answer)
    return answer

def get_n_responses(client, prompt, n_responses=5, answer_truncate=False):
    with ThreadPoolExecutor(max_workers=n_responses) as executor:
        futures = [executor.submit(get_response, client, prompt, answer_truncate) for _ in range(n_responses)]
        results = [future.result() for future in futures]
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
    num_requests = 8
    logger.info(f"Starting {num_requests} concurrent requests...")
    responses = get_n_responses(client, example_question_2, num_requests, False)
    for i, res in enumerate(responses):
        logger.info(f"Response {i+1}: {res}")