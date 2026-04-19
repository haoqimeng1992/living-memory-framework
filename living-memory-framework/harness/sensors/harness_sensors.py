"""
Harness感知器 - 传感器定义
定义所有"检测点"，用于自动感知用户反馈和系统状态
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Callable

BASE = Path.home() / ".hermes" / "living-memory"
HARNESS_DIR = BASE / "harness"
SENSORS_DIR = HARNESS_DIR / "sensors"


class SensorType:
    """传感器类型"""
    USER_FEEDBACK = "user_feedback"      # 用户反馈感知
    TASK_RESULT = "task_result"          # 任务结果感知
    PATTERN_DETECT = "pattern_detect"    # 模式检测
    METRIC = "metric"                   # 指标检测
    SYSTEM_STATE = "system_state"        # 系统状态检测


class HarnessSensor:
    """Harness传感器基类"""

    def __init__(self, name: str, sensor_type: str):
        self.name = name
        self.sensor_type = sensor_type
        self.readings = []

    def detect(self, context: Dict) -> Optional[Dict]:
        """执行检测，返回检测结果"""
        raise NotImplementedError

    def record(self, reading: Dict):
        """记录检测结果"""
        reading["timestamp"] = datetime.now().strftime("%Y%m%d_%H%M%S")
        reading["sensor"] = self.name
        self.readings.append(reading)

        # 持久化
        self._persist_reading(reading)

    def _persist_reading(self, reading: Dict):
        """持久化记录"""
        sensor_file = SENSORS_DIR / f"{self.name}_readings.jsonl"
        sensor_file.parent.mkdir(parents=True, exist_ok=True)

        with open(sensor_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(reading, ensure_ascii=False) + "\n")


class UserFeedbackSensor(HarnessSensor):
    """用户反馈传感器"""

    def __init__(self):
        super().__init__("user_feedback", SensorType.USER_FEEDBACK)

    def detect(self, context: Dict) -> Optional[Dict]:
        """
        检测用户反馈
        触发词：不对、不是、错、重新写、换一下、不好...
        """
        user_input = context.get("user_input", "")
        feedback_keywords = [
            "不对", "不是", "错", "重新", "换", "不好",
            "不太对", "差点意思", "不对", "有问题",
            "感觉不对", "不对", "不是这样", "重写",
        ]

        detected = any(kw in user_input for kw in feedback_keywords)

        if detected:
            return {
                "type": "user_feedback",
                "feedback_detected": True,
                "feedback_text": user_input[:200],
                "trigger_keyword": next(kw for kw in feedback_keywords if kw in user_input),
                "action": "trigger_correction_loop",
            }

        return None


class TaskSuccessSensor(HarnessSensor):
    """任务成功率传感器"""

    def __init__(self):
        super().__init__("task_success", SensorType.TASK_RESULT)
        self.success_count = 0
        self.failure_count = 0

    def detect(self, context: Dict) -> Optional[Dict]:
        """检测任务执行结果"""
        task = context.get("task", "")
        success = context.get("success", None)

        if success is None:
            return None

        if success:
            self.success_count += 1
        else:
            self.failure_count += 1

        total = self.success_count + self.failure_count
        success_rate = self.success_count / total if total > 0 else 0

        result = {
            "type": "task_result",
            "task": task,
            "success": success,
            "success_rate": success_rate,
            "total_tasks": total,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
        }

        # 成功率低于阈值触发警告
        if success_rate < 0.5 and total >= 5:
            result["alert"] = "success_rate_below_50%"
            result["action"] = "review_failure_patterns"

        return result


class RPMLimitSensor(HarnessSensor):
    """RPM限制传感器"""

    def __init__(self):
        super().__init__("rpm_limit", SensorType.SYSTEM_STATE)
        self.violations = []

    def detect(self, context: Dict) -> Optional[Dict]:
        """检测RPM限制触发"""
        error = context.get("error", "")

        if "RPM" in error or "rate limit" in error or "限流" in error:
            violation = {
                "type": "rpm_violation",
                "error": error,
                "task": context.get("task", ""),
                "action": "increase_delay",
                "recommended_delay_seconds": 65,
            }
            self.violations.append(violation)
            return violation

        return None


class VideoQuotaSensor(HarnessSensor):
    """视频额度传感器"""

    def __init__(self):
        super().__init__("video_quota", SensorType.SYSTEM_STATE)
        self.quota_exhausted = False

    def detect(self, context: Dict) -> Optional[Dict]:
        """检测视频额度状态"""
        error = context.get("error", "")

        if "usage limit" in error or "quota" in error:
            if "video" in error.lower():
                self.quota_exhausted = True
                return {
                    "type": "video_quota_exhausted",
                    "action": "wait_for_reset",
                    "reset_time": self._get_next_reset(),
                }

        return None


class QualityThresholdSensor(HarnessSensor):
    """质量阈值传感器"""

    def __init__(self):
        super().__init__("quality_threshold", SensorType.METRIC)
        self.thresholds = {
            "min_length": 100,
            "min_words": 50,
        }

    def detect(self, context: Dict) -> Optional[Dict]:
        """检测内容质量是否达标"""
        content = context.get("content", "")

        if not content:
            return None

        length = len(content)
        words = len(content.split())

        issues = []
        if length < self.thresholds["min_length"]:
            issues.append(f"内容过短({length} < {self.thresholds['min_length']})")
        if words < self.thresholds["min_words"]:
            issues.append(f"词语过少({words} < {self.thresholds['min_words']})")

        if issues:
            return {
                "type": "quality_warning",
                "issues": issues,
                "length": length,
                "words": words,
                "action": "request_expansion",
            }

        return None


class HarnessSensors:
    """Harness传感器管理器"""

    def __init__(self):
        self.sensors = {
            "user_feedback": UserFeedbackSensor(),
            "task_success": TaskSuccessSensor(),
            "rpm_limit": RPMLimitSensor(),
            "video_quota": VideoQuotaSensor(),
            "quality_threshold": QualityThresholdSensor(),
        }

    def sense(self, context: Dict) -> List[Dict]:
        """
        运行所有传感器，返回触发结果列表
        """
        results = []

        for name, sensor in self.sensors.items():
            try:
                result = sensor.detect(context)
                if result:
                    sensor.record(result)
                    results.append(result)
            except Exception as e:
                print(f"[HarnessSensor] {name} error: {e}")

        return results

    def get_sensor_readings(
        self,
        sensor_name: str,
        limit: int = 10,
    ) -> List[Dict]:
        """获取某个传感器的最近记录"""
        sensor_file = SENSORS_DIR / f"{sensor_name}_readings.jsonl"
        if not sensor_file.exists():
            return []

        readings = []
        with open(sensor_file, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    readings.append(json.loads(line.strip()))
                except:
                    continue

        return readings[-limit:]

    def get_all_violations(self) -> Dict[str, List]:
        """获取所有违规记录"""
        return {
            "rpm_violations": self.sensors["rpm_limit"].violations,
            "quality_warnings": self.get_sensor_readings("quality_threshold", 20),
        }

    def _get_next_reset(self) -> str:
        """估算下次额度重置时间（假设每日00:00 UTC）"""
        from datetime import timedelta
        now = datetime.now()
        next_reset = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return next_reset.strftime("%Y-%m-%d 00:00 UTC")


# 单例
_harness_sensors = None

def get_harness_sensors() -> HarnessSensors:
    global _harness_sensors
    if _harness_sensors is None:
        _harness_sensors = HarnessSensors()
    return _harness_sensors
