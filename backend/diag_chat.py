"""诊断脚本：定位"问题和答案混在一起"的根因

直接调 agent.run_stream，打印每个 event 的原始内容，
看 delta 累加出来的答案开头是否包含了用户的问题。

用法：
    cd D:\\User\\Desktop\\project\\docuchat\\backend
    python diag_chat.py
"""
import sys
import asyncio
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


async def main():
    from app.services.agent import get_agent

    query = "所选文档具体做了什么"
    print("=" * 60)
    print(f"测试问题: {query}")
    print("=" * 60)

    agent = get_agent()

    full_answer = ""
    event_count = 0
    tool_calls = 0
    delta_count = 0

    async for event in agent.run_stream(query=query, history=None, doc_ids=None):
        event_count += 1
        etype = event.get("type")

        if etype == "tool_call":
            tool_calls += 1
            print(f"\n🔧 [事件{event_count}] 工具调用: {event['data']['name']}")
            print(f"   参数: {event['data']['args']}")
        elif etype == "tool_result":
            preview = event["data"]["result"][:100]
            print(f"✅ [事件{event_count}] 工具结果: {preview}...")
        elif etype == "sources":
            print(f"📎 [事件{event_count}] sources: {len(event['data'])} 条")
        elif etype == "delta":
            delta_count += 1
            full_answer += event["data"]
            # 只打印前 3 个 delta，看开头
            if delta_count <= 3:
                print(f"📝 [事件{event_count}] delta #{delta_count}: {repr(event['data'])}")
        elif etype == "done":
            print(f"\n🏁 [事件{event_count}] done")
        elif etype == "error":
            print(f"\n❌ [事件{event_count}] error: {event['data']}")

    print("\n" + "=" * 60)
    print("诊断结果")
    print("=" * 60)
    print(f"总事件数: {event_count}")
    print(f"工具调用次数: {tool_calls}")
    print(f"delta 数量: {delta_count}")
    print(f"\n完整答案开头 100 字:\n{full_answer[:100]}")
    print()

    # 关键判断
    if tool_calls == 0:
        print("⚠️  问题1确认：Agent 没有调用任何工具 → 所以前端看不到「思考过程」")
        print("   原因：tool_choice 没生效，或 agent.py 是旧版本")
    else:
        print(f"✓ Agent 调用了 {tool_calls} 次工具，思考过程应该正常")

    if full_answer.startswith(query):
        print("⚠️  问题2确认：答案以用户问题开头 → 字符串拼接 bug！")
        print("   说明 agent.py 的 _emit_text 或最终答案逻辑把 query 拼进去了")
    elif query in full_answer[:50]:
        print("⚠️  问题2确认：答案前 50 字内包含用户问题 → 拼接 bug")
    else:
        print("✓ 答案没有复读问题，正常")


if __name__ == "__main__":
    asyncio.run(main())
