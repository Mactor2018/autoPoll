# Please install OpenAI SDK first: `pip3 install openai`
import os
from openai import OpenAI
from CONSTANT import load_env, SYSTEM_PROMPT

load_env()

provider_url = os.environ.get('PROVIDER_URL')
provider_model = os.environ.get('PROVIDER')
api_key = os.environ.get('API_KEY')

assert provider_url is not None, "PROVIDER_URL is not set, please check .env file"
assert provider_model is not None, "PROVIDER is not set, please check .env file"
assert api_key is not None, "API_KEY is not set, please check .env file"

print(f"""
PROVIDER_URL: {provider_url}
PROVIDER_MODEL: {provider_model}
API_KEY: {'*' * (len(api_key) - 5)}{api_key[-5:]}
""")

client = OpenAI(
    api_key=api_key, 
    base_url=provider_url
    )

def get_response(client, prompt):
    response = client.chat.completions.create(
        model=provider_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        stream=False,
        extra_body={"thinking":{"type": "enabled"}}
    )
    return response.choices[0].message.content

if __name__ == "__main__":
    example_question = """
6.1 Credit card ID number should be store as:
==================================================
 [1] INT
 [2] CHAR
 [3] VARCHAR
 [4] FLOAT
    """
    print(get_response(client, example_question))