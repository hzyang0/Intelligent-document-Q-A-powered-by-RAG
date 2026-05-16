"""
DocuChat 综合诊断脚本

用法：
    cd backend
    source venv/bin/activate    # Windows: venv\Scripts\activate
    python diagnose.py

这个脚本会依次检查：
1. Embedding 模型是否正常工作
2. PDF 解析质量
3. 向量库中的数据
4. 真实检索过程的分数

把完整输出复制发给我即可。
"""
import os
import sys
import traceback

# 让脚本能找到 app 模块（脚本要放在 backend 目录下）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 分隔线工具
def section(title):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def subsection(title):
    print(f"\n--- {title} ---")


# ============================================================
# 步骤 1：检查 Embedding 模型
# ============================================================
section("步骤 1：检查 Embedding 模型")

try:
    from app.services.vector_store import get_embedding_model
    import numpy as np

    print("正在加载 Embedding 模型（首次运行会下载，可能要几分钟）...")
    model = get_embedding_model()
    print("✅ 模型加载完成")

    # 测试用例：相似文本 vs 无关文本
    text_pairs = [
        ("可信虚拟机之间的安全通信", "Inter-CVM 安全通信机制", "应该高相似"),
        ("可信虚拟机之间的安全通信", "今天天气真好", "应该低相似"),
        ("Arm CCA 架构", "Arm Confidential Computing Architecture", "应该高相似"),
    ]

    texts = []
    for t1, t2, _ in text_pairs:
        texts.extend([t1, t2])

    embeddings = model.encode(texts, normalize_embeddings=True)
    print(f"\n向量维度: {embeddings.shape}")
    print(f"BGE-M3 应该是 1024 维，如果不是就是加载了错的模型\n")

    all_ok = True
    for i, (t1, t2, expected) in enumerate(text_pairs):
        sim = float(np.dot(embeddings[i * 2], embeddings[i * 2 + 1]))
        is_high = sim > 0.6
        is_low = sim < 0.3
        expected_high = "高" in expected

        if expected_high and is_high:
            status = "✅"
        elif not expected_high and is_low:
            status = "✅"
        else:
            status = "❌"
            all_ok = False

        print(f"{status} 相似度 {sim:.4f}  | {expected}")
        print(f"   文本1: {t1}")
        print(f"   文本2: {t2}\n")

    if all_ok:
        print("✅ Embedding 模型工作正常")
    else:
        print("❌ Embedding 模型异常！可能原因：")
        print("   - 模型下载不完整")
        print("   - 加载了错误的模型")
        print("   - normalize_embeddings 参数没生效")

except Exception as e:
    print(f"❌ Embedding 模型加载失败：{e}")
    traceback.print_exc()
    print("\n可能原因：")
    print("  1. 模型未下载完成（首次启动需要下载 2GB）")
    print("  2. 网络问题，可以设置镜像：export HF_ENDPOINT=https://hf-mirror.com")
    print("  3. 依赖未安装：pip install -r requirements.txt")


# ============================================================
# 步骤 2：检查 PDF 解析质量
# ============================================================
section("步骤 2：检查文档解析质量")

try:
    from app.services.document_parser import DocumentParser

    upload_dir = "./data/uploads"
    if not os.path.exists(upload_dir):
        print(f"❌ 上传目录不存在: {upload_dir}")
        print("   请先在前端上传一份文档")
    else:
        files = os.listdir(upload_dir)
        doc_files = [f for f in files if f.endswith(('.pdf', '.docx', '.md', '.txt'))]

        if not doc_files:
            print("❌ 上传目录里没有文档")
            print("   请先在前端上传一份文档")
        else:
            print(f"找到 {len(doc_files)} 个文档：")
            for f in doc_files:
                size_kb = os.path.getsize(os.path.join(upload_dir, f)) / 1024
                print(f"  - {f} ({size_kb:.1f} KB)")

            # 解析第一个
            target = doc_files[0]
            file_path = os.path.join(upload_dir, target)
            print(f"\n解析: {target}\n")

            text = DocumentParser.parse(file_path)
            print(f"解析后文本总长度: {len(text)} 字符")
            print(f"换行符占比: {text.count(chr(10)) / max(len(text), 1) * 100:.1f}%")
            print(f"空格占比: {text.count(' ') / max(len(text), 1) * 100:.1f}%")

            subsection("前 600 字符（看是否乱码、单词是否被切碎）")
            print(text[:600] if text else "（空）")

            subsection("中间 600 字符")
            if len(text) > 1200:
                mid = len(text) // 2
                print(text[mid:mid + 600])
            else:
                print("（文本太短）")

            subsection("后 600 字符")
            print(text[-600:] if len(text) > 600 else "（文本太短）")

            # 判断：单词切碎检测（中间有大量单字符空格分隔）
            sample = text[:2000]
            char_with_space = sum(
                1 for i in range(len(sample) - 2)
                if sample[i].isalnum() and sample[i + 1] == ' ' and sample[i + 2].isalnum()
            )
            if char_with_space > 200:
                print("\n⚠️  检测到大量单字符被空格分隔，PDF 解析可能有问题")
                print("   建议换用 PyMuPDF 替代 pypdf")

except Exception as e:
    print(f"❌ 文档解析失败：{e}")
    traceback.print_exc()


# ============================================================
# 步骤 3：检查向量库状态
# ============================================================
section("步骤 3：检查向量库")

try:
    from app.services.vector_store import get_vector_store

    vs = get_vector_store()
    docs = vs.list_documents()

    print(f"向量库中文档数: {len(docs)}")
    for doc in docs:
        print(f"  - {doc['doc_name']} ({doc['chunk_count']} 个分片)")

    # 看一个 chunk 长什么样
    if docs:
        all_data = vs.collection.get(limit=3)
        subsection("向量库中实际存储的 chunk 样本（前 3 个）")
        for i, (text, meta) in enumerate(zip(all_data["documents"], all_data["metadatas"])):
            print(f"\n[Chunk {i + 1}]")
            print(f"  metadata: {meta}")
            print(f"  长度: {len(text)} 字符")
            print(f"  内容: {text[:300]}{'...' if len(text) > 300 else ''}")

except Exception as e:
    print(f"❌ 向量库读取失败：{e}")
    traceback.print_exc()


# ============================================================
# 步骤 4：实际检索测试
# ============================================================
section("步骤 4：检索测试（最关键）")

try:
    from app.services.vector_store import get_vector_store
    from app.services.retriever import get_retriever

    # 测试多个 query
    queries = [
        "该论文主要讲了什么",
        "Inter-CVM 安全通信",
        "Arm CCA 架构",
    ]

    vs = get_vector_store()
    retriever = get_retriever()

    for query in queries:
        subsection(f"查询: 「{query}」")

        # 1. 纯向量检索
        print("\n【纯向量检索 Top-5】")
        vector_hits = vs.search(query=query, top_k=5)
        if not vector_hits:
            print("  ❌ 没有结果，向量库可能是空的")
            continue

        for i, hit in enumerate(vector_hits):
            print(f"\n  [{i + 1}] 余弦相似度: {hit['score']:.4f}")
            print(f"      内容: {hit['text'][:150]}{'...' if len(hit['text']) > 150 else ''}")

        # 2. 混合检索
        print("\n【混合检索（向量+BM25+RRF）Top-5】")
        hybrid_hits = retriever.retrieve(query=query, top_k=5)

        for i, hit in enumerate(hybrid_hits):
            rrf = hit.get('rrf_score', 0)
            vec = hit.get('score', 0)
            bm25 = hit.get('bm25_score', 'N/A')
            print(f"\n  [{i + 1}] RRF={rrf:.4f} | 向量={vec:.4f} | BM25={bm25}")
            print(f"      内容: {hit['text'][:150]}{'...' if len(hit['text']) > 150 else ''}")

except Exception as e:
    print(f"❌ 检索测试失败：{e}")
    traceback.print_exc()


# ============================================================
# 总结
# ============================================================
section("诊断完成")
print("""
请把以上完整输出复制发给我（包括所有 ✅ ❌ 标记和分数）

重点关注：
  1. 步骤 1 中三组相似度数字是否符合预期
  2. 步骤 2 中文本是否乱码、单词是否被切碎
  3. 步骤 4 中【纯向量检索】的 "余弦相似度" 分数
     - 0.6+ 说明检索效果好
     - 0.3-0.6 说明一般
     - < 0.3 说明很差
  4. 步骤 4 中【混合检索】的 RRF 分数（这个本来就很小，0.01-0.05 正常）

最有可能的判断：
  - 如果【纯向量检索】余弦相似度 > 0.4：
    说明检索其实是工作的，前端显示的"3% 相关度"是把 RRF 分数当百分比的 UI bug
  - 如果【纯向量检索】余弦相似度都 < 0.2：
    说明真的有问题，需要进一步排查
""")