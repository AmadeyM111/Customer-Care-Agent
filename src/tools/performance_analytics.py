import time
import uuid
from typing import Dict, List, Optional
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

from tools.logger import LOGGER as logging


class MetricType(Enum):
    """Тип метрики производительности"""
    PIPELINE_LATENCY = "pipeline_latency"
    TOKEN_USAGE = "token_usage"
    QUERY_CLASSIFICATION = "query_classification"
    SEARCH_QUALITY = "search_quality"
    OCR_PROCESSING = "ocr_processing"
    ERROR_RATE = "error_rate"


@dataclass
class PerformanceMetric:
    """Модель данных для метрики производительности"""
    task_id: uuid.UUID
    metric_type: MetricType
    value: float
    timestamp: datetime
    metadata: Optional[Dict] = None
    user_id: Optional[str] = None
    chat_id: Optional[uuid.UUID] = None
    query_text: Optional[str] = None


class PerformanceAnalytics:
    """Класс для сбора и анализа метрик производительности пайплайнов"""
    
    def __init__(self):
        self.metrics: List[PerformanceMetric] = []
        
    def record_pipeline_latency(
        self, 
        task_id: uuid.UUID, 
        latency: float, 
        user_id: Optional[str] = None,
        chat_id: Optional[uuid.UUID] = None,
        query_text: Optional[str] = None
    ) -> PerformanceMetric:
        """Запись метрики времени выполнения пайплайна"""
        metric = PerformanceMetric(
            task_id=task_id,
            metric_type=MetricType.PIPELINE_LATENCY,
            value=latency,
            timestamp=datetime.utcnow(),
            metadata={
                "unit": "seconds"
            },
            user_id=user_id,
            chat_id=chat_id,
            query_text=query_text
        )
        
        self.metrics.append(metric)
        self._save_metric(metric)
        return metric
    
    def record_token_usage(
        self, 
        task_id: uuid.UUID, 
        input_tokens: int, 
        output_tokens: int,
        model_name: str,
        user_id: Optional[str] = None,
        chat_id: Optional[uuid.UUID] = None
    ) -> PerformanceMetric:
        """Запись метрики использования токенов"""
        metric = PerformanceMetric(
            task_id=task_id,
            metric_type=MetricType.TOKEN_USAGE,
            value=input_tokens + output_tokens,
            timestamp=datetime.utcnow(),
            metadata={
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "model_name": model_name,
                "unit": "tokens"
            },
            user_id=user_id,
            chat_id=chat_id
        )
        
        self.metrics.append(metric)
        self._save_metric(metric)
        return metric
    
    def record_query_classification(
        self, 
        task_id: uuid.UUID, 
        query: str, 
        classification: str,
        confidence_score: Optional[float] = None,
        user_id: Optional[str] = None,
        chat_id: Optional[uuid.UUID] = None
    ) -> PerformanceMetric:
        """Запись метрики классификации запроса"""
        metric = PerformanceMetric(
            task_id=task_id,
            metric_type=MetricType.QUERY_CLASSIFICATION,
            value=confidence_score or 1.0,
            timestamp=datetime.utcnow(),
            metadata={
                "query": query,
                "classification": classification,
                "confidence_score": confidence_score
            },
            user_id=user_id,
            chat_id=chat_id
        )
        
        self.metrics.append(metric)
        self._save_metric(metric)
        return metric
    
    def record_search_quality(
        self, 
        task_id: uuid.UUID, 
        relevance_score: float,
        retrieved_docs_count: int,
        relevant_docs_count: int,
        user_id: Optional[str] = None,
        chat_id: Optional[uuid.UUID] = None
    ) -> PerformanceMetric:
        """Запись метрики качества поиска"""
        metric = PerformanceMetric(
            task_id=task_id,
            metric_type=MetricType.SEARCH_QUALITY,
            value=relevance_score,
            timestamp=datetime.utcnow(),
            metadata={
                "retrieved_docs_count": retrieved_docs_count,
                "relevant_docs_count": relevant_docs_count,
                "precision": relevant_docs_count / retrieved_docs_count if retrieved_docs_count > 0 else 0,
                "unit": "score"
            },
            user_id=user_id,
            chat_id=chat_id
        )
        
        self.metrics.append(metric)
        self._save_metric(metric)
        return metric
    
    def record_ocr_processing(
        self, 
        task_id: uuid.UUID, 
        processing_time: float,
        pages_count: int,
        success: bool,
        user_id: Optional[str] = None,
        chat_id: Optional[uuid.UUID] = None
    ) -> PerformanceMetric:
        """Запись метрики обработки OCR"""
        metric = PerformanceMetric(
            task_id=task_id,
            metric_type=MetricType.OCR_PROCESSING,
            value=processing_time,
            timestamp=datetime.utcnow(),
            metadata={
                "pages_count": pages_count,
                "success": success,
                "unit": "seconds"
            },
            user_id=user_id,
            chat_id=chat_id
        )
        
        self.metrics.append(metric)
        self._save_metric(metric)
        return metric
    
    def record_error(
        self, 
        task_id: uuid.UUID, 
        error_type: str,
        error_message: str,
        severity: str = "medium",
        user_id: Optional[str] = None,
        chat_id: Optional[uuid.UUID] = None
    ) -> PerformanceMetric:
        """Запись метрики ошибки"""
        metric = PerformanceMetric(
            task_id=task_id,
            metric_type=MetricType.ERROR_RATE,
            value=1.0,  # Счетчик ошибок
            timestamp=datetime.utcnow(),
            metadata={
                "error_type": error_type,
                "error_message": error_message,
                "severity": severity
            },
            user_id=user_id,
            chat_id=chat_id
        )
        
        self.metrics.append(metric)
        self._save_metric(metric)
        return metric
    
    def _save_metric(self, metric: PerformanceMetric) -> None:
        """Сохранение метрики в хранилище"""
        try:
            from tools.db_logging import save_performance_metric
            save_performance_metric(metric)
        except Exception as e:
            logging.error(f"Failed to save performance metric: {e}")
    
    def get_metrics_summary(self, days: int = 7) -> Dict:
        """Получение сводки метрик за последние N дней"""
        from datetime import timedelta
        
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        recent_metrics = [m for m in self.metrics if m.timestamp >= cutoff_date]
        
        summary = {
            "period_days": days,
            "total_requests": len([m for m in recent_metrics if m.metric_type == MetricType.PIPELINE_LATENCY]),
            "avg_latency": self._calculate_avg_for_type(recent_metrics, MetricType.PIPELINE_LATENCY),
            "total_tokens_used": sum(m.value for m in recent_metrics if m.metric_type == MetricType.TOKEN_USAGE),
            "avg_tokens_per_request": self._calculate_avg_for_type(recent_metrics, MetricType.TOKEN_USAGE),
            "classification_distribution": self._get_classification_stats(recent_metrics),
            "error_count": len([m for m in recent_metrics if m.metric_type == MetricType.ERROR_RATE]),
            "successful_requests": len([m for m in recent_metrics if m.metric_type == MetricType.PIPELINE_LATENCY]) - 
                                    len([m for m in recent_metrics if m.metric_type == MetricType.ERROR_RATE])
        }
        
        return summary
    
    def _calculate_avg_for_type(self, metrics: List[PerformanceMetric], metric_type: MetricType) -> float:
        """Рассчитать среднее значение для типа метрики"""
        filtered_metrics = [m for m in metrics if m.metric_type == metric_type]
        if not filtered_metrics:
            return 0.0
        return sum(m.value for m in filtered_metrics) / len(filtered_metrics)
    
    def _get_classification_stats(self, metrics: List[PerformanceMetric]) -> Dict[str, int]:
        """Получить статистику по классификациям запросов"""
        stats = {}
        for m in metrics:
            if m.metric_type == MetricType.QUERY_CLASSIFICATION and m.metadata:
                classification = m.metadata.get("classification")
                if classification:
                    stats[classification] = stats.get(classification, 0) + 1
        return stats


# Глобальный экземпляр для использования в приложении
analytics = PerformanceAnalytics()


def measure_pipeline_performance(func):
    """Декоратор для измерения производительности пайплайнов"""
    def wrapper(*args, **kwargs):
        task_id = kwargs.get('task_id') or getattr(args[0] if args else None, 'task_id', None)
        start_time = time.perf_counter()
        
        try:
            result = func(*args, **kwargs)
            latency = time.perf_counter() - start_time
            
            # Запись метрики времени выполнения
            analytics.record_pipeline_latency(
                task_id=task_id,
                latency=latency
            )
            
            return result
        except Exception as e:
            # Запись метрики ошибки
            analytics.record_error(
                task_id=task_id,
                error_type=type(e).__name__,
                error_message=str(e)
            )
            raise
    
    return wrapper