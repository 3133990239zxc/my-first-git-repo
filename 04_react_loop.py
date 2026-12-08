# 导入需要的库
import os
import requests
from dotenv import load_dotenv
from pydantic import BaseModel, Field
import json
import re

# 加载 .env 文件中的环境变量
load_dotenv()

API_KEY = os.getenv("doubao_API_KEY")
BASE_URL = os.getenv("doubao_BASE_URL")
MODEL = os.getenv("doubao_NAME")


def helloworld():
    print("hello!world!nice to meet to you!")

# ============================================================
# 第一部分：工具本体（真正的Python函数，程序执行它）
# ============================================================
def calculator(expr:str):
    """安全计算器：只允许数字和四则运算符，防止代码注入"""
    try:
        #白名单：只允许这些字符出现
        allowed_chars = set("0123456789/*+-=(). ")
        if not set(expr).issubset(allowed_chars):
            return f"【工具报错】表达式包含非法字符，只允许数字和+-*/()空格：{expr}"
        #白名单进行过滤后eval,就安全了
        result = eval(expr)
        return f"计算结果：{result}"
    except Exception as e:
        return f"【工具报错】计算失败:{str(e)}"


# ============================================================
# 第二部分：工具描述（这段文字是给大模型看的说明书！）
# ============================================================
TOOLS = [
    {
        "name": "calculator",
        "description": "数学计算器。当用户的问题涉及数学计算时调用。参数expr是数学表达式字符串，例如 '1+2*3'",
        "parameters": {
            "type": "object",
            "properties": {
                "expr": {
                    "type": "string",
                    "description": "数学表达式字符串，例如 '(100+25)*4'"
                }
            },
            "required": ["expr"]
        }
    }
]

# ============================================================
# 第三部分：把工具描述发给大模型，测试它能不能看懂说明书
# ============================================================
SYSTEM_PROMPT = """你是一个助手机器人，可以使用工具。
可用的工具列表（JSON格式）如下：
{tools}

规则：
1. 每次输出必须严格是下面两种格式之一：
格式A（需要调用工具）：
Action: {{"name":"工具名","parameters":{{参数名:参数值}}}}
Thought: 一句话说明为什么要调这个工具

格式B（不需要工具，直接回答）：
FinalAnswer: 你的回答

2. 涉及数学计算必须调用calculator，
- **禁止自己做任何数学计算**，哪怕很简单
- 只要问题里出现数字、运算符，**必须**先输出 `Action` 调用 calculator
- 只有工具把结果返回给你之后，你才允许在 `FinalAnswer` 里写答案。
3. 严格遵守格式，不要输出其他内容。

正确示范：【正确示例】
用户：1+2等于几
你：
Action: {"name":"calculator","parameters":{"expr":"1+2"}}
Thought: 用户需要计算1+2，这是数学题，必须调用计算器。

（然后等工具返回结果后，你再输出：）
FinalAnswer: 1+2 等于 3
""".replace("{tools}", json.dumps(TOOLS, ensure_ascii=False))


# ---------------------- 复用Day1的LLM调用函数 ----------------------
def call_llm(messages):

    # 请求头带上鉴权apikey
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    # 请求体
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": 0.1
    }

    try:    
        # 发送post请求，设置30s超时，防止卡死
        resp = requests.post(
            url=BASE_URL,
            headers=headers,
            json=payload,
            timeout=3000
        )

        # 如果状态码不是200，直接抛出异常
        resp.raise_for_status()
        # 解析返回json，取出模型回答（注意：是 choices，不是 choice）
        result_json = resp.json()
        answer = result_json["choices"][0]["message"]["content"]
        return answer

    except requests.exceptions.Timeout:
        return "【错误】请求超时，网络太慢"
    except requests.exceptions.RequestException as e:
        return f"【请求错误】{str(e)}"


def run_react_agent(user_query:str,max_round:int = 5):
    messages=[
        {"role":"system","content":SYSTEM_PROMPT},
        {"role":"user","content":user_query}
    ]
    for item in range(max_round):
        result = call_llm(messages)
        # ① 先解析 result，判断是哪种分支
        if result.lower().startswith("finalanswer:"):
            # 检查：如果问题里有数字和运算符，模型却直接给了答案 → 偷懒了，打回去重跑
            import re as _re
            has_math = bool(_re.search(r'\d+.*[+\-*/]', user_query))
            if has_math and item == 0:
                print(f"⚠️  第{item+1}轮模型偷懒直接回答了，打回去让它调用工具...")
                messages.append({"role": "assistant", "content": result})
                messages.append({"role": "user", "content": "你没有调用calculator工具！涉及计算必须先调用工具，请重新输出Action。"})
                continue
            return result.split("FinalAnswer:")[-1].strip()
        action_match = re.search(r'Action:\s*(.*?)(?=\nThought:|$)', result, re.DOTALL)
        if action_match:
            #1.Json 字符串 -> 字典
            action = json.loads(action_match.group(1))
            tool_name = action["name"]
            params = action["parameters"]

            #2.分发执行工具
            if tool_name == "calculator":
                tool_result = calculator(params["expr"])
            else:
                tool_result = "不存在这个工具"

            #3.追加历史：先 assistant,在user 回填结果
            messages.append({"role":"assistant","content":result})
            messages.append({"role":"user","content":f"工具返回结果：{tool_result}"})
        



if __name__ == "__main__":
    helloworld()
    user_query = input("请输入你的问题：")
    answer = run_react_agent(user_query)
    print("\n✅ 最终答案：", answer)