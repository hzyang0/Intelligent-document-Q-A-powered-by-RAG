"""同步评测调试脚本

绕过 BackgroundTasks，直接同步跑评测，能看到完整堆栈。

用法：
    cd D:\\User\\Desktop\\project\\docuchat\\backend
    python debug_eval.py [run_id]

不带参数会列出所有 run，让你选一个跑。
"""
import sys
import asyncio
import logging
import sqlite3
from pathlib import Path

# 加 backend 到 path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# 详细日志
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
# 屏蔽一些噪音
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)


def show_db_state():
    """先看数据库状态"""
    db_path = Path("./data/chat.db")
    if not db_path.exists():
        print(f"❌ 数据库不存在: {db_path}")
        sys.exit(1)

    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    print("\n=== Datasets ===")
    for row in c.execute("SELECT id, name FROM eval_datasets").fetchall():
        print(f"  ID={row[0]} | {row[1]}")

    print("\n=== Samples ===")
    for row in c.execute(
        "SELECT id, dataset_id, substr(question, 1, 50) FROM eval_samples"
    ).fetchall():
        print(f"  ID={row[0]} | dataset={row[1]} | Q: {row[2]}")

    print("\n=== Runs ===")
    for row in c.execute(
        "SELECT id, dataset_id, config_name, status, total_samples, completed_samples FROM eval_runs"
    ).fetchall():
        print(
            f"  ID={row[0]} | dataset={row[1]} | config={row[2]} | "
            f"status={row[3]} | {row[5]}/{row[4]}"
        )

    print("\n=== Results 数量 ===")
    count = c.execute("SELECT COUNT(*) FROM eval_results").fetchone()[0]
    print(f"  共 {count} 条结果")
    conn.close()


async def run_eval_sync(run_id: int):
    """同步跑某个 run，看完整堆栈"""
    from app.services.eval_engine import get_eval_engine
    from app.models.chat import get_engine
    from app.models.eval import EvalRun
    from sqlmodel import Session as DBSession

    print(f"\n=== 开始同步跑 Run #{run_id} ===\n")

    # 重置状态
    with DBSession(get_engine()) as db:
        run = db.get(EvalRun, run_id)
        if not run:
            print(f"❌ Run {run_id} 不存在")
            return
        run.status = "pending"
        run.completed_samples = 0
        db.add(run)
        db.commit()
        print(f"已重置 Run #{run_id} 状态为 pending")

    # 清理旧 results
    with DBSession(get_engine()) as db:
        from sqlmodel import select, delete
        from app.models.eval import EvalResult
        results = db.exec(select(EvalResult).where(EvalResult.run_id == run_id)).all()
        for r in results:
            db.delete(r)
        db.commit()
        print(f"已清理 {len(results)} 条旧结果")

    # 同步跑
    engine = get_eval_engine()
    try:
        await engine.run_eval(run_id)
    except Exception as e:
        print(f"\n❌ 评测异常: {e}")
        import traceback
        traceback.print_exc()


async def main():
    show_db_state()

    if len(sys.argv) > 1:
        run_id = int(sys.argv[1])
    else:
        print("\n用法: python debug_eval.py <run_id>")
        print("从上面的 Runs 列表里选一个 ID 跑")
        return

    await run_eval_sync(run_id)
    print("\n=== 跑完后再看数据库 ===")
    show_db_state()


if __name__ == "__main__":
    asyncio.run(main())
