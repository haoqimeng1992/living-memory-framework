"""
反思器 Reflector
职责：从记忆中提炼规律，将隐性知识显性化
永不删除原则：反思过程和结论全部记录
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

BASE = Path.home() / ".hermes" / "living-memory"
EXPERIENCE_DIR = BASE / "experience"
MEMORY_DIR = BASE / "memory"
GRAPH_DIR = BASE / "graph"


class Reflector:
    """反思器：从经验中提炼规律"""

    def __init__(self):
        self.pattern_dir = EXPERIENCE_DIR / "patterns"
        self.pattern_dir.mkdir(parents=True, exist_ok=True)

    def reflect(
        self,
        trigger: str,
        context: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """
        触发反思

        Args:
            trigger: 反思触发原因（如"correction"/"failure"/"success"/"pattern_detected"）
            context: 反思上下文

        Returns:
            反思结果（含提炼出的规律/规则）
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        reflect_id = f"reflect_{trigger}_{timestamp}"

        # 收集相关经验
        related_experiences = self._collect_related_experiences(trigger, context)

        # 分析模式
        patterns = self._detect_patterns(related_experiences)

        # 提炼隐性知识
        tacit_knowledge = self._extract_tacit_knowledge(patterns, context)

        # 生成反思结论
        conclusions = self._generate_conclusions(tacit_knowledge, patterns)

        # 持久化反思记录
        reflect_record = {
            "reflect_id": reflect_id,
            "trigger": trigger,
            "context": context,
            "related_experiences_count": len(related_experiences),
            "patterns_detected": patterns,
            "tacit_knowledge": tacit_knowledge,
            "conclusions": conclusions,
            "timestamp": timestamp,
        }

        self._persist_reflection(reflect_record)

        return reflect_record

    def reflect_on_correction(
        self,
        user_feedback: str,
        original_content: str,
        context: Dict,
    ) -> Dict[str, Any]:
        """
        专门反思用户纠正
        这是Harness闭环的核心：提炼"哪里不对"背后的隐性标准
        """
        # 收集同类纠正
        correction_history = self._get_correction_history(context.get("task_type"))

        # 分析纠正模式
        patterns = self._analyze_correction_patterns(
            user_feedback, correction_history
        )

        # 提炼隐性规则
        implicit_rules = self._infer_implicit_rules(
            user_feedback, original_content, patterns
        )

        # 更新经验层
        experience = {
            "type": "correction",
            "user_feedback": user_feedback,
            "original_content": original_content,
            "context": context,
            "patterns": patterns,
            "inferred_rules": implicit_rules,
            "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
        }

        self._save_experience(experience, "correction")

        return {
            "type": "correction_reflection",
            "patterns": patterns,
            "inferred_rules": implicit_rules,
            "harness_update": True,
            "next_action": "update_guides_and_sensors",
        }

    def reflect_on_failure(
        self,
        task: str,
        error: str,
        context: Optional[Dict],
    ) -> Dict[str, Any]:
        """反思失败：提炼教训"""
        # 收集同类失败
        related_failures = self._get_related_failures(task)

        # 分析失败模式
        patterns = self._analyze_failure_patterns(error, related_failures)

        # 提炼教训
        lessons = self._extract_lessons(task, error, patterns)

        # 更新经验层
        experience = {
            "type": "failure",
            "task": task,
            "error": error,
            "context": context,
            "patterns": patterns,
            "lessons": lessons,
            "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
        }

        self._save_experience(experience, "failure")

        # 生成"永不重复"规则
        never_rules = self._generate_never_rules(task, error, lessons)

        return {
            "type": "failure_reflection",
            "patterns": patterns,
            "lessons": lessons,
            "never_rules": never_rules,
            "next_action": "update_skill_or_method",
        }

    def reflect_on_success(
        self,
        task: str,
        result: str,
        context: Optional[Dict],
    ) -> Dict[str, Any]:
        """反思成功：提炼成功因素"""
        # 收集同类成功
        related_successes = self._get_related_successes(task)

        # 分析成功模式
        patterns = self._analyze_success_patterns(result, related_successes)

        # 提炼成功因素
        factors = self._extract_success_factors(task, result, patterns)

        # 更新经验层
        experience = {
            "type": "success",
            "task": task,
            "result": result,
            "context": context,
            "patterns": patterns,
            "success_factors": factors,
            "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
        }

        self._save_experience(experience, "success")

        return {
            "type": "success_reflection",
            "patterns": patterns,
            "success_factors": factors,
            "next_action": "strengthen_skill_or_method",
        }

    def _collect_related_experiences(
        self,
        trigger: str,
        context: Optional[Dict],
    ) -> List[Dict]:
        """收集相关经验"""
        experiences = []

        for case_type in ["correction", "failure", "success"]:
            case_dir = EXPERIENCE_DIR / "cases" / case_type
            if not case_dir.exists():
                continue

            for exp_file in case_dir.glob("*.json"):
                try:
                    with open(exp_file, "r", encoding="utf-8") as f:
                        exp = json.load(f)

                    # 简单过滤：同类型
                    if exp.get("type") == trigger or exp.get("type") == case_type:
                        experiences.append(exp)

                except Exception:
                    continue

        return experiences[-10:]  # 取最近10条

    def _detect_patterns(self, experiences: List[Dict]) -> List[str]:
        """从经验中检测模式"""
        patterns = []

        if not experiences:
            return patterns

        # 统计标签出现频率
        tag_counts = {}
        for exp in experiences:
            for tag in exp.get("tags", []):
                tag_counts[tag] = tag_counts.get(tag, 0) + 1

        # 高频标签作为模式
        for tag, count in tag_counts.items():
            if count >= 2:
                patterns.append(f"高频标签模式：{tag}（出现{count}次）")

        # 统计上下文关键词
        context_keywords = {}
        for exp in experiences:
            ctx = exp.get("context", {})
            for key, value in ctx.items():
                if isinstance(value, str):
                    context_keywords[f"context.{key}"] = value

        return patterns

    def _extract_tacit_knowledge(
        self,
        patterns: List[str],
        context: Optional[Dict],
    ) -> List[Dict[str, str]]:
        """
        提炼隐性知识
        核心：从用户"说不清楚"的行为中反推判断标准
        """
        tacit_knowledge = []

        # Polanyi原则：我们知道的远多于我们能表达的
        # 用户说"不对"，但说不清哪里不对
        # 需要从行为模式中反推

        if patterns:
            tacit_knowledge.append({
                "type": "inferred_standard",
                "pattern": " ".join(patterns[:2]),
                "inferred_meaning": "从重复出现的模式中推断的标准",
                "confidence": "medium",
                "source": "pattern_analysis",
            })

        return tacit_knowledge

    def _generate_conclusions(
        self,
        tacit_knowledge: List[Dict],
        patterns: List[str],
    ) -> List[Dict[str, Any]]:
        """生成反思结论"""
        conclusions = []

        for tk in tacit_knowledge:
            conclusions.append({
                "rule": tk.get("inferred_meaning", ""),
                "type": "inferred_rule",
                "confidence": tk.get("confidence", "low"),
                "action": f"更新Harness {tk.get('source', 'unknown')} 标准",
            })

        return conclusions

    def _get_correction_history(self, task_type: Optional[str]) -> List[Dict]:
        """获取纠正历史"""
        corrections = []
        case_dir = EXPERIENCE_DIR / "cases" / "correction"
        if case_dir.exists():
            for f in case_dir.glob("*.json"):
                try:
                    with open(f, "r", encoding="utf-8") as fp:
                        corrections.append(json.load(fp))
                except:
                    continue
        return corrections[-5:]

    def _analyze_correction_patterns(
        self,
        feedback: str,
        history: List[Dict],
    ) -> List[str]:
        """分析纠正模式"""
        patterns = []

        # 检查是否是重复纠正
        for past in history:
            if feedback == past.get("user_feedback"):
                patterns.append("重复纠正：同一反馈出现多次")
                break

        # 检查反馈类型关键词
        correction_keywords = {
            "不对": "标准偏离",
            "不对": "判断错误",
            "太平": "节奏问题",
            "太快": "节奏问题",
            "太慢": "节奏问题",
            "没感觉": "调性不匹配",
            "不对": "语气问题",
        }
        for kw, pattern in correction_keywords.items():
            if kw in feedback:
                patterns.append(f"反馈类型：{pattern}")

        return patterns

    def _infer_implicit_rules(
        self,
        feedback: str,
        original: str,
        patterns: List[str],
    ) -> List[Dict[str, str]]:
        """从纠正中推断隐性规则"""
        rules = []

        # 这是一个简化版，实际应该结合LLM做更深度分析
        rule = {
            "feedback": feedback,
            "inferred_standard": f"用户期望的标准（从反馈'{feedback[:20]}...'推断）",
            "confidence": "medium" if patterns else "low",
            "action": "记录到Harness guides",
        }
        rules.append(rule)

        return rules

    def _get_related_failures(self, task: str) -> List[Dict]:
        """获取相关失败记录"""
        failures = []
        case_dir = EXPERIENCE_DIR / "cases" / "failure"
        if case_dir.exists():
            for f in case_dir.glob("*.json"):
                try:
                    with open(f, "r", encoding="utf-8") as fp:
                        failures.append(json.load(fp))
                except:
                    continue
        return failures[-5:]

    def _analyze_failure_patterns(
        self,
        error: str,
        history: List[Dict],
    ) -> List[str]:
        """分析失败模式"""
        patterns = []

        # 错误类型分类
        error_types = {
            "RPM": "限流错误：需要调整请求频率",
            "usage limit": "额度耗尽：需要等待重置",
            "invalid params": "参数错误：需要检查模型参数",
            "timeout": "超时错误：需要增加超时时间",
        }
        for err_type, pattern in error_types.items():
            if err_type in error:
                patterns.append(pattern)

        # 历史重复检查
        for past in history:
            if error == past.get("error"):
                patterns.append("重复错误：同一错误多次出现")

        return patterns

    def _extract_lessons(
        self,
        task: str,
        error: str,
        patterns: List[str],
    ) -> List[str]:
        """提炼教训"""
        lessons = []

        for pattern in patterns:
            if "限流" in pattern:
                lessons.append("下次遇到RPM限制改用串行+间隔")
            elif "额度" in pattern:
                lessons.append("下次提前规划额度使用")
            elif "参数" in pattern:
                lessons.append("下次先测试默认参数再自定义")
            elif "超时" in pattern:
                lessons.append("下次增加超时时间")

        return lessons or ["记录错误，等待进一步分析"]

    def _generate_never_rules(
        self,
        task: str,
        error: str,
        lessons: List[str],
    ) -> List[str]:
        """生成永不重复规则"""
        never_rules = []

        never_rules.append(f"永不：对{task}使用导致'{error[:30]}'的参数")

        return never_rules

    def _get_related_successes(self, task: str) -> List[Dict]:
        """获取相关成功记录"""
        successes = []
        case_dir = EXPERIENCE_DIR / "cases" / "success"
        if case_dir.exists():
            for f in case_dir.glob("*.json"):
                try:
                    with open(f, "r", encoding="utf-8") as fp:
                        successes.append(json.load(fp))
                except:
                    continue
        return successes[-5:]

    def _analyze_success_patterns(
        self,
        result: str,
        history: List[Dict],
    ) -> List[str]:
        """分析成功模式"""
        patterns = []

        for past in history:
            if result == past.get("result"):
                patterns.append("成功模式重复：同一结果再次出现")

        return patterns

    def _extract_success_factors(
        self,
        task: str,
        result: str,
        patterns: List[str],
    ) -> List[str]:
        """提炼成功因素"""
        factors = []

        # 简化：成功因素 = 任务完成 + 有正面反馈
        if patterns:
            factors.append("成功因素：成功模式可重复")

        return factors or ["待进一步分析成功原因"]

    def _persist_reflection(self, record: Dict):
        """持久化反思记录"""
        reflect_dir = EXPERIENCE_DIR / "reflections"
        reflect_dir.mkdir(parents=True, exist_ok=True)

        reflect_path = reflect_dir / f"{record['reflect_id']}.json"
        with open(reflect_path, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)

    def _save_experience(self, experience: Dict, case_type: str):
        """保存经验"""
        case_dir = EXPERIENCE_DIR / "cases" / case_type
        case_dir.mkdir(parents=True, exist_ok=True)

        exp_id = f"exp_{case_type}_{experience['timestamp']}"
        exp_path = case_dir / f"{exp_id}.json"

        with open(exp_path, "w", encoding="utf-8") as f:
            json.dump(experience, f, ensure_ascii=False, indent=2)

    # =============================================================================
    # Lint检查工具（LLM Wiki借鉴，确保知识图谱质量）
    # =============================================================================

    def lint_node(self, node: Dict) -> Dict[str, Any]:
        """
        对节点进行质量Lint检查
        返回问题列表和Lint评分（0-100）
        """
        issues = []
        warnings = []
        score = 100

        # 1. 必填字段检查
        required_fields = ["node_id", "node_type", "content", "created_at"]
        for field in required_fields:
            if field not in node or not node[field]:
                issues.append(f"缺少必填字段: {field}")
                score -= 15

        # 2. 内容长度检查
        content = node.get("content", "")
        if len(content) < 20:
            issues.append(f"内容过短（{len(content)}字），可能无意义")
            score -= 10
        elif len(content) > 50000:
            warnings.append(f"内容过长（{len(content)}字），建议分块")

        # 3. 标签检查
        tags = node.get("tags", [])
        if not tags:
            warnings.append("缺少标签，建议添加≥2个标签")
            score -= 5
        elif len(tags) > 20:
            warnings.append(f"标签过多（{len(tags)}个），建议精简到≤10个")
            score -= 3

        # 4. 重要性检查
        importance = node.get("importance", 0)
        if not isinstance(importance, int) or importance < 1 or importance > 10:
            issues.append(f"重要性字段值无效: {importance}（应为1-10整数）")
            score -= 10

        # 5. 摘要检查
        if not node.get("summary"):
            warnings.append("缺少摘要，建议添加摘要字段")
            score -= 3

        # 6. 节点一致性检查
        node_id = node.get("node_id", "")
        if node_id and node_id != node.get("raw_id", "").replace("_raw", ""):
            # 允许不一致，但记录
            pass

        # 7. 向量化检查
        if not node.get("embedding") and not node.get("vector_id"):
            warnings.append("节点未向量化，建议执行向量索引")

        # 8. 关联边检查
        from .associate import get_associator
        associator = get_associator()
        neighbors = associator.get_neighbors(node.get("node_id", ""))
        total_neighbors = len(neighbors.get("from", [])) + len(neighbors.get("to", []))
        if total_neighbors == 0:
            warnings.append("节点没有任何关联边，建议创建≥1条边")
            score -= 5

        # 9. 版本链检查
        if node.get("migrated_to") and node.get("version_of"):
            issues.append("节点同时是旧版本和新版本，数据可能不一致")
            score -= 20

        # 10. AAAK压缩质量检查（长内容应该有压缩）
        if len(content) >= 500 and not node.get("aaak_compressed"):
            warnings.append("长内容（≥500字）缺少AAAK压缩版本")
            score -= 2

        score = max(0, score)

        return {
            "node_id": node.get("node_id", "unknown"),
            "score": score,
            "issues": issues,
            "warnings": warnings,
            "lint_passed": len(issues) == 0,
        }

    def lint_batch(self, node_ids: List[str]) -> Dict[str, Any]:
        """
        批量Lint检查多个节点
        """
        from .retrieve import get_retriever
        retriever = get_retriever()

        results = []
        for node_id in node_ids:
            node = retriever.retrieve_by_node_id(node_id)
            if node:
                results.append(self.lint_node(node))
            else:
                results.append({
                    "node_id": node_id,
                    "score": 0,
                    "issues": [f"节点不存在: {node_id}"],
                    "warnings": [],
                    "lint_passed": False,
                })

        total_score = sum(r["score"] for r in results)
        avg_score = total_score / len(results) if results else 0
        total_issues = sum(len(r["issues"]) for r in results)
        total_warnings = sum(len(r["warnings"]) for r in results)

        return {
            "total_nodes": len(results),
            "avg_score": round(avg_score, 1),
            "total_issues": total_issues,
            "total_warnings": total_warnings,
            "passed": sum(1 for r in results if r["lint_passed"]),
            "failed": sum(1 for r in results if not r["lint_passed"]),
            "details": results,
        }

    def lint_all(self) -> Dict[str, Any]:
        """
        对整个知识图谱执行全量Lint检查
        返回整体评分和所有问题
        """
        from .retrieve import get_retriever
        retriever = get_retriever()

        all_nodes = []
        for search_dir in [MEMORY_DIR, EXPERIENCE_DIR, BASE / "knowledge"]:
            if not search_dir.exists():
                continue
            for node_file in search_dir.rglob("*.json"):
                if node_file.stem.startswith("node_") or node_file.stem.startswith("exp_"):
                    try:
                        with open(node_file, "r", encoding="utf-8") as f:
                            node = json.load(f)
                            all_nodes.append(node)
                    except Exception:
                        continue

        results = []
        for node in all_nodes:
            results.append(self.lint_node(node))

        total_score = sum(r["score"] for r in results)
        avg_score = total_score / len(results) if results else 0

        return {
            "total_nodes": len(results),
            "avg_score": round(avg_score, 1),
            "total_issues": sum(len(r["issues"]) for r in results),
            "total_warnings": sum(len(r["warnings"]) for r in results),
            "nodes_with_issues": sum(1 for r in results if r["issues"]),
            "lint_passed": sum(1 for r in results if r["lint_passed"]),
            "lint_failed": sum(1 for r in results if not r["lint_passed"]),
            "critical_issues": [r for r in results if r["score"] < 50],
        }


# 单例
_reflector = None

def get_reflector() -> Reflector:
    global _reflector
    if _reflector is None:
        _reflector = Reflector()
    return _reflector
