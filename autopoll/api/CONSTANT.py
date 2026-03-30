import os

ENV_PATH=".env"

QUESTION_TEMPLATE="""
<No.> <Question Content>
==================================================
  [1] <Option 1>
  [2] <Option 2>
  [3] <Option 3>
  [4] <Option 4>
"""

SYSTEM_PROMPT=f"""
## Role:
You are a helpful expert in Database. 

## Task:
Please use your knowledge to answer the following question, among which there is ONLY one correct answer. 
Your answer should be concise and accurate.
If you find the question is ambiguous or missing information, please choose the most probable one.
The question looks like this: {QUESTION_TEMPLATE}

## Output Format:
Do not call external tools.
After outputing your thinking process and other analysis, you MUST output the final answer option in the following format (do not only reply the option number):
'[a] <option> [/a]'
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