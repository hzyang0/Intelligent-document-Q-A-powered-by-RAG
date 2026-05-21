"""一键创建针对 Arm CCA 论文的高质量测试集

用法：
    cd D:\\User\\Desktop\\project\\docuchat\\backend
    python seed_eval_dataset.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlmodel import Session as DBSession, select
from app.models.chat import get_engine
from app.models.eval import EvalDataset, EvalSample


# ============================================
# 测试集设计：针对 Arm CCA / CAEC 论文
# 覆盖三种类型，让不同配置展现差异
# ============================================

SAMPLES = [
    # ========== 事实型（3 题）：Baseline 也应该答得不错 ==========
    {
        "category": "事实型",
        "question": "What is CAEC?",
        "expected_answer": (
            "CAEC stands for Confidential, Attestable, and Efficient Communication. "
            "It is a framework for inter-CVM communication built on Arm CCA, providing "
            "secure memory sharing between Confidential Virtual Machines."
        ),
        "expected_keywords": ["CAEC", "Confidential", "communication", "CVM", "Arm CCA"],
    },
    {
        "category": "事实型",
        "question": "What is the performance improvement of CAEC compared to baseline?",
        "expected_answer": (
            "CAEC achieves up to 209x reduction in CPU cycles during communication "
            "compared to traditional encryption-based methods."
        ),
        "expected_keywords": ["209", "CPU cycles", "reduction"],
    },
    {
        "category": "事实型",
        "question": "What hardware architecture does CAEC build upon?",
        "expected_answer": (
            "CAEC builds upon Arm CCA (Confidential Compute Architecture), which is "
            "a series of hardware and software extensions for Armv9-A architecture. "
            "It uses the Realm Management Monitor (RMM)."
        ),
        "expected_keywords": ["Arm CCA", "Armv9", "RMM", "Realm"],
    },

    # ========== 概念型（4 题）：Hybrid / Multi-Query 应该显著好于 Baseline ==========
    {
        "category": "概念型",
        "question": "什么是 CSM？它解决了什么问题？",
        "expected_answer": (
            "CSM (Confidential Shared Memory) 是 CAEC 提出的核心机制，"
            "允许多个 CVM 之间共享一块受保护的内存区域。"
            "它解决了传统 CVM 模型下跨 VM 通信必须经过 hypervisor 加解密的低效问题。"
        ),
        "expected_keywords": ["CSM", "shared memory", "CVM", "hypervisor"],
    },
    {
        "category": "概念型",
        "question": "Realm Management Monitor (RMM) 在 CAEC 中扮演什么角色？",
        "expected_answer": (
            "RMM 是 Arm CCA 中负责管理 Realm（即 CVM）的固件组件。"
            "在 CAEC 中，RMM 被扩展以执行 CSM 区域的访问控制检查，"
            "确保只有授权的 Realm 才能访问共享内存区域。"
        ),
        "expected_keywords": ["RMM", "Realm", "access control", "CSM"],
    },
    {
        "category": "概念型",
        "question": "What is attestation and why is it important in CAEC?",
        "expected_answer": (
            "Attestation is a mechanism that allows a verifier to cryptographically prove "
            "the identity and configuration of a Realm. In CAEC, attestation is integrated "
            "with the CSM mechanism, so realms can verify each other's identity before sharing memory."
        ),
        "expected_keywords": ["attestation", "verifier", "identity", "cryptograph"],
    },
    {
        "category": "概念型",
        "question": "CAEC 如何防止恶意 Realm 窃取共享内存数据？",
        "expected_answer": (
            "CAEC 通过两个机制防止恶意 Realm：(1) attestation-integrated realm identifier，"
            "在共享内存前验证对方身份；(2) RMM 强制的访问控制，只有注册过的 Realm 才能映射 CSM 区域。"
        ),
        "expected_keywords": ["attestation", "RMM", "access control", "realm identifier"],
    },

    # ========== 推理型（3 题）：Agent 应该显著优于其他配置 ==========
    {
        "category": "推理型",
        "question": "对比 CAEC 和 AMD SEV-SNP / Intel TDX 在 inter-VM 通信上的差异",
        "expected_answer": (
            "AMD SEV-SNP 和 Intel TDX 实现的是 intra-CVM 隔离，没有专门的 inter-CVM 通信机制，"
            "通常需要通过 hypervisor 中转或加密。CAEC 基于 Arm CCA 提供了 first-class 的 "
            "inter-CVM 共享内存机制（CSM），避免了加解密开销，效率显著更高（达到 209x 提升）。"
        ),
        "expected_keywords": ["SEV-SNP", "TDX", "inter-CVM", "hypervisor", "CSM"],
    },
    {
        "category": "推理型",
        "question": "为什么 CAEC 比传统加密通信快 209 倍？请解释技术原理",
        "expected_answer": (
            "传统方案中 CVM 之间通信需要：(1) 加密发送方数据 (2) 经过 hypervisor 中转 "
            "(3) 接收方解密。这三步在数据量大时累积成显著 CPU 开销。"
            "CAEC 通过 CSM 让两个 Realm 直接共享 plaintext 内存，由 RMM 硬件保证隔离性，"
            "无需加解密。因此节省了大量 CPU 周期。"
        ),
        "expected_keywords": ["encryption", "hypervisor", "plaintext", "RMM", "CPU cycles"],
    },
    {
        "category": "推理型",
        "question": "CAEC 设计在未来 Arm CCA 扩展中需要哪些改进？综合论文中提到的局限性",
        "expected_answer": (
            "论文 8.1 节讨论了未来扩展方向，包括：(1) 支持更细粒度的 CSM 权限控制；"
            "(2) 支持 device 直接访问 CSM（避免 CPU 中介）；(3) 与 virtio 等成熟抽象更好集成；"
            "(4) 改进 attestation 协议以支持更复杂的信任拓扑。"
        ),
        "expected_keywords": ["future", "extension", "virtio", "device", "attestation"],
    },
]


def seed():
    engine = get_engine()
    with DBSession(engine) as db:
        # 检查是否已存在同名 dataset
        dataset_name = "Arm CCA 论文标准测试集"
        existing = db.exec(
            select(EvalDataset).where(EvalDataset.name == dataset_name)
        ).first()

        if existing:
            print(f"⚠️  数据集 '{dataset_name}' 已存在 (ID={existing.id})")
            ans = input("是否清空并重建？(y/N): ").strip().lower()
            if ans != "y":
                print("已取消")
                return
            # 删除旧 samples
            old_samples = db.exec(
                select(EvalSample).where(EvalSample.dataset_id == existing.id)
            ).all()
            for s in old_samples:
                db.delete(s)
            db.commit()
            dataset = existing
        else:
            dataset = EvalDataset(
                name=dataset_name,
                description=(
                    "针对 Confidential, Attestable, and Efficient Inter-CVM "
                    "Communication with Arm CCA 论文设计的 10 题标准测试集，"
                    "覆盖事实型/概念型/推理型 3 类问题"
                ),
            )
            db.add(dataset)
            db.commit()
            db.refresh(dataset)
            print(f"✓ 创建数据集 (ID={dataset.id})")

        # 插入样本
        for i, sample_data in enumerate(SAMPLES):
            sample = EvalSample(
                dataset_id=dataset.id,
                question=sample_data["question"],
                expected_answer=sample_data["expected_answer"],
            )
            sample.expected_keywords = sample_data["expected_keywords"]
            sample.doc_ids = []  # 不限定，在所有文档中搜
            db.add(sample)
            print(f"  + [{sample_data['category']}] {sample_data['question'][:50]}")

        db.commit()
        print(f"\n✓ 共导入 {len(SAMPLES)} 个样本")
        print(f"\n下一步：")
        print(f"  1. 打开前端 → 评测面板 → 测试集管理")
        print(f"  2. 选中「{dataset_name}」")
        print(f"  3. 进入「评测运行」依次跑 4 种配置")
        print(f"  4. 进入「配置对比」看结果对比")


if __name__ == "__main__":
    seed()
