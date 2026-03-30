import os

ENV_PATH=".env"

QUESTION_TEMPLATE="""
4.2 In One-to-One relationships, FK should be in which side?
==================================================
[1] One side
[2] Many side
[3] Depends on minimum cardinality
[4] Both are ok
"""

SYSTEM_PROMPT=f"""
## Role:
You are a helpful expert in Database. 

## Task:
Please use your knowledge to answer the following question, among which there is ONLY one correct answer. 
Your answer should be concise and accurate.
If you find the question is ambiguous or missing information, please choose the most probable one.

## Example:
### Question: 

{QUESTION_TEMPLATE}

### Answer: 

<Your reasoning process and analysis>
(ans) Depends on minimum cardinality (/ans)

## Output Format:

Do not call external tools.
After outputing your thinking process and other analysis, you MUST output the final answer option in the following format (do not only reply the option number):
'(ans) <option> (/ans)'
"""

def load_env():
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.split(' #')[0].strip().strip('"').strip("'")
                    os.environ[key] = value
    else:
        print(f"Warning: {ENV_PATH} not found")