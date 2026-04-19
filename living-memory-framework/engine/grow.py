"""
成长器 Grower
职责：将反思结果转化为实际的系统更新
感知 → 存储 → 关联 → 反思 → 成长 循环的最后一环
永不删除原则：所有成长记录永久保留
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

BASE = Path.home() / ".hermes" / "living-memory"
MEMORY_DIR = BASE / "memory"
L0_DIR = BASE / "L0-core"
HARNESS_DIR = BASE / "harness"
SKILLS_DIR = BASE / "skills"


class Grower:
    """成长器：反思 → 更新的桥梁"""

    def __init__(self):
        self.update_counter = 0

    def grow(
        self,
        reflect_result: Dict,
    ) -> Dict[str, Any]:
        """
        将反思结果转化为系统更新

        Args:
            reflect_result: reflect.py的输出

        Returns:
            更新结果（含具体更新内容）
        """
        update_results = []
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        update_id = f"update_{timestamp}_{self.update_counter}"
        self.update_counter += 1

        trigger = reflect_result.get("type", "unknown")
        conclusions = reflect_result.get("conclusions", [])

        # 根据反思类型执行不同更新
        if trigger == "correction_reflection":
            # 用户纠正 → 更新Harness guides
            update = self._grow_harness_guides(reflect_result)
            update_results.append(update)

        elif trigger == "failure_reflection":
            # 失败 → 更新技能方法或添加警告
            update = self._grow_skill_method(reflect_result)
            update_results.append(update)

        elif trigger == "success_reflection":
            # 成功 → 强化技能
            update = self._grow_strengthen_skill(reflect_result)
            update_results.append(update)

        # 通用：更新判断标准
        if conclusions:
            update = self._grow_judgment_standards(conclusions)
            update_results.append(update)

        # 更新动态分层（活跃度）
        self._grow_layer_adjustment(reflect_result)

        # 持久化更新记录
        growth_record = {
            "update_id": update_id,
            "reflect_type": trigger,
            "updates": update_results,
            "timestamp": timestamp,
        }
        self._persist_growth(growth_record)

        return {
            "update_id": update_id,
            "trigger": trigger,
            "updates": update_results,
            "growth_record": growth_record,
        }

    def _grow_harness_guides(self, reflect_result: Dict) -> Dict:
        """从纠正反思中更新Harness guides"""
        inferred_rules = reflect_result.get("inferred_rules", [])
        patterns = reflect_result.get("patterns", [])

        if not inferred_rules:
            return {"status": "no_rules_to_update"}

        # 读取现有guides
        guides_path = HARNESS_DIR / "guides" / "active_guides.json"
        guides = {}
        if guides_path.exists():
            with open(guides_path, "r", encoding="utf-8") as f:
                guides = json.load(f)

        # 添加新规则
        for rule in inferred_rules:
            rule_text = rule.get("feedback", "")[:50]
            guide_key = f"guide_{len(guides) + 1}"
            guides[guide_key] = {
                "type": "correction_inferred",
                "source": "user_correction",
                "rule": rule_text,
                "inferred_standard": rule.get("inferred_standard", ""),
                "confidence": rule.get("confidence", "low"),
                "created_at": datetime.now().strftime("%Y%m%d_%H%M%S"),
            }

        # 持久化
        guides_path.parent.mkdir(parents=True, exist_ok=True)
        with open(guides_path, "w", encoding="utf-8") as f:
            json.dump(guides, f, ensure_ascii=False, indent=2)

        return {
            "action": "updated_harness_guides",
            "new_rules_count": len(inferred_rules),
            "total_guides_now": len(guides),
        }

    def _grow_skill_method(self, reflect_result: Dict) -> Dict:
        """从失败反思中更新技能方法"""
        never_rules = reflect_result.get("never_rules", [])
        lessons = reflect_result.get("lessons", [])

        if not never_rules and not lessons:
            return {"status": "no_updates"}

        # 读取技能注册表
        registry_path = SKILLS_DIR / "registry.json"
        registry = {}
        if registry_path.exists():
            with open(registry_path, "r", encoding="utf-8") as f:
                registry = json.load(f)

        # 添加失败警告
        warnings = registry.get("warnings", [])
        for lesson in lessons:
            warnings.append({
                "type": "failure_lesson",
                "lesson": lesson,
                "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
            })

        # 添加永不规则
        nevers = registry.get("never_rules", [])
        for rule in never_rules:
            nevers.append({
                "rule": rule,
                "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
            })

        registry["warnings"] = warnings[-20:]  # 保留最近20条
        registry["never_rules"] = nevers[-50:]  # 保留最近50条

        registry_path.parent.mkdir(parents=True, exist_ok=True)
        with open(registry_path, "w", encoding="utf-8") as f:
            json.dump(registry, f, ensure_ascii=False, indent=2)

        return {
            "action": "updated_skill_registry",
            "new_lessons": len(lessons),
            "new_never_rules": len(never_rules),
        }

    def _grow_strengthen_skill(self, reflect_result: Dict) -> Dict:
        """从成功反思中强化技能"""
        success_factors = reflect_result.get("success_factors", [])

        if not success_factors:
            return {"status": "no_factors"}

        # 读取技能注册表
        registry_path = SKILLS_DIR / "registry.json"
        registry = {}
        if registry_path.exists():
            with open(registry_path, "r", encoding="utf-8") as f:
                registry = json.load(f)

        # 添加成功模式
        successes = registry.get("success_patterns", [])
        for factor in success_factors:
            successes.append({
                "type": "success_factor",
                "factor": factor,
                "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
            })

        registry["success_patterns"] = successes[-20:]

        registry_path.parent.mkdir(parents=True, exist_ok=True)
        with open(registry_path, "w", encoding="utf-8") as f:
            json.dump(registry, f, ensure_ascii=False, indent=2)

        return {
            "action": "strengthened_skill",
            "new_factors": len(success_factors),
        }

    def _grow_judgment_standards(self, conclusions: List[Dict]) -> Dict:
        """更新判断标准"""
        # 读取L0铁律
        iron_laws_path = L0_DIR / "identity.iron-laws"
        if not iron_laws_path.exists():
            return {"status": "no_iron_laws_file"}

        # 添加新的判断标准到文件
        with open(iron_laws_path, "r", encoding="utf-8") as f:
            content = f.read()

        for conclusion in conclusions[:3]:  # 最多添加3条
            rule = conclusion.get("rule", "")
            if rule and rule not in content:
                content += f"\n=== 判断标准更新 ({datetime.now().strftime('%Y%m%d')}) ===\n"
                content += f"- {rule}\n"

        with open(iron_laws_path, "w", encoding="utf-8") as f:
            f.write(content)

        return {
            "action": "updated_judgment_standards",
            "standards_added": len(conclusions),
        }

    def _grow_layer_adjustment(self, reflect_result: Dict):
        """
        动态调整记忆分层（Ebbinghaus遗忘曲线驱动）
        
        核心逻辑：
        - 活力分数 > 0.7 → 保持在L1或提升到L0
        - 活力分数 0.3-0.7 → 保持在L2
        - 活力分数 < 0.3 → 降级到L3，最终归档到L4（永不删除）
        - 每次访问节点 → access_count++，活力分数回升
        
        层定义：
        - L0: 核心身份/铁律（永不打磨，importance=10）
        - L1: 7天内高频使用（vitality>0.7）
        - L2: 30天内使用过（vitality 0.3-0.7）
        - L3: 90天以上未访问（vitality<0.3）
        - L4: 历史归档（永不删除，只进不出）
        """
        from .encode import compute_vitality_score
        
        related_nodes = reflect_result.get("related_nodes", [])
        trigger_type = reflect_result.get("type", "unknown")
        
        for node_data in related_nodes:
            node = node_data.get("node", {})
            if not node:
                continue
            
            node_id = node.get("node_id", "")
            
            # 1. 计算当前活力分数
            vitality = compute_vitality_score(node)
            
            # 2. 访问计数++
            node["access_count"] = node.get("access_count", 0) + 1
            node["last_accessed_at"] = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # 3. 重新计算活力（Ebbinghaus回升）
            new_vitality = compute_vitality_score(node)
            
            # 4. 根据活力决定层级
            current_layer = self._get_current_layer(node)
            target_layer = self._decide_target_layer(new_vitality, node)
            
            if current_layer != target_layer:
                self._migrate_to_layer(node, current_layer, target_layer)
            
            # 5. 保存更新后的节点
            self._save_node(node)
            
            # 6. 记录成长
            self._log_layer_change(node_id, current_layer, target_layer, new_vitality, trigger_type)
    
    def _get_current_layer(self, node: Dict) -> str:
        """从节点路径推断当前层"""
        return node.get("layer", "L1")
    
    def _decide_target_layer(self, vitality: float, node: Dict) -> str:
        """
        根据活力分数决定目标层
        
        优先级规则：
        1. importance=10的节点 → L0（永不降级）
        2. vitality > 0.7 → L1
        3. vitality 0.3-0.7 → L2
        4. vitality < 0.3 → L3（90天以上）
        5. 特别老的节点 → L4归档（永不删除）
        """
        importance = node.get("importance", 5)
        
        # L0铁律节点永不降级
        if importance >= 10:
            return "L0"
        
        if vitality > 0.7:
            return "L1"
        elif vitality >= 0.3:
            return "L2"
        elif vitality >= 0.1:
            return "L3"
        else:
            return "L4"
    
    def _migrate_to_layer(self, node: Dict, from_layer: str, to_layer: str):
        """
        将节点迁移到新层
        注意：文件移动，但node_id不变，关联边不变
        """
        node_id = node.get("node_id", "")
        node_type = node.get("node_type", "memory")
        
        # 确定源和目标路径
        if from_layer == "L0":
            from_dir = L0_DIR
        elif from_layer.startswith("L"):
            from_dir = MEMORY_DIR / from_layer / node_type
        else:
            from_dir = MEMORY_DIR / "L1-core" / node_type
        
        if to_layer == "L0":
            to_dir = L0_DIR
        elif to_layer.startswith("L"):
            to_dir = MEMORY_DIR / to_layer / node_type
        else:
            to_dir = MEMORY_DIR / "L1-core" / node_type
        
        # 移动文件
        from_path = from_dir / f"{node_id}.json"
        to_dir.mkdir(parents=True, exist_ok=True)
        to_path = to_dir / f"{node_id}.json"
        
        if from_path.exists() and not to_path.exists():
            import shutil
            shutil.move(str(from_path), str(to_path))
            node["layer"] = to_layer
    
    def _save_node(self, node: Dict):
        """保存节点到当前层"""
        node_id = node.get("node_id", "")
        layer = node.get("layer", "L1")
        node_type = node.get("node_type", "memory")
        
        if layer == "L0":
            save_dir = L0_DIR
        else:
            save_dir = MEMORY_DIR / layer / node_type
        
        save_dir.mkdir(parents=True, exist_ok=True)
        save_path = save_dir / f"{node_id}.json"
        
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(node, f, ensure_ascii=False, indent=2)
    
    def _log_layer_change(
        self,
        node_id: str,
        from_layer: str,
        to_layer: str,
        vitality: float,
        trigger: str,
    ):
        """记录层级变化（永不删除）"""
        growth_dir = MEMORY_DIR / "L1-core" / "growth_records"
        growth_dir.mkdir(parents=True, exist_ok=True)
        
        log_entry = {
            "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
            "node_id": node_id,
            "from_layer": from_layer,
            "to_layer": to_layer,
            "vitality": round(vitality, 4),
            "trigger": trigger,
        }
        
        log_file = growth_dir / f"layer_changes_{datetime.now().strftime('%Y%m%d')}.jsonl"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")

    def consolidate_all_nodes(self) -> Dict[str, Any]:
        """
        全量consolidate：扫描所有节点，更新活力分数和层级
        每日凌晨cron调用此方法
        """
        all_nodes = []
        
        # 扫描所有层
        for layer in ["L0", "L1", "L2", "L3", "L4"]:
            if layer == "L0":
                search_dirs = [L0_DIR]
            else:
                search_dirs = list((MEMORY_DIR / layer).glob("*"))
        
        from .encode import compute_vitality_score
        
        adjusted = []
        for search_dir in [MEMORY_DIR]:
            for node_file in search_dir.rglob("*.json"):
                if not node_file.stem.startswith("node_"):
                    continue
                try:
                    with open(node_file, "r", encoding="utf-8") as f:
                        node = json.load(f)
                    
                    old_vitality = node.get("vitality_score", 0.5)
                    new_vitality = compute_vitality_score(node)
                    
                    old_layer = node.get("layer", "L1")
                    target_layer = self._decide_target_layer(new_vitality, node)
                    
                    if old_layer != target_layer:
                        self._migrate_to_layer(node, old_layer, target_layer)
                        adjusted.append({
                            "node_id": node.get("node_id"),
                            "from_layer": old_layer,
                            "to_layer": target_layer,
                            "vitality_change": round(new_vitality - old_vitality, 4),
                        })
                    
                    node["vitality_score"] = new_vitality
                    self._save_node(node)
                    
                except Exception:
                    continue
        
        return {
            "total_adjusted": len(adjusted),
            "adjustments": adjusted[:20],  # 最多返回20条
            "timestamp": datetime.now().isoformat(),
        }

    def _persist_growth(self, record: Dict):
        """持久化成长记录"""
        growth_dir = MEMORY_DIR / "L1-core" / "growth_records"
        growth_dir.mkdir(parents=True, exist_ok=True)

        growth_path = growth_dir / f"{record['update_id']}.json"
        with open(growth_path, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)

    def apply_all_pending_updates(self) -> Dict[str, Any]:
        """
        批量应用所有待处理的更新
        用于启动时加载所有成长
        """
        results = []

        # 加载所有活跃guides
        guides_path = HARNESS_DIR / "guides" / "active_guides.json"
        active_guides = {}
        if guides_path.exists():
            with open(guides_path, "r", encoding="utf-8") as f:
                active_guides = json.load(f)

        # 加载所有永不规则
        registry_path = SKILLS_DIR / "registry.json"
        registry = {"never_rules": [], "warnings": [], "success_patterns": []}
        if registry_path.exists():
            with open(registry_path, "r", encoding="utf-8") as f:
                registry = json.load(f)

        return {
            "active_guides_count": len(active_guides),
            "never_rules_count": len(registry.get("never_rules", [])),
            "warnings_count": len(registry.get("warnings", [])),
            "success_patterns_count": len(registry.get("success_patterns", [])),
        }


# 单例
_grower = None

def get_grower() -> Grower:
    global _grower
    if _grower is None:
        _grower = Grower()
    return _grower
