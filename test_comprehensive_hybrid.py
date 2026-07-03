"""
Комплексное тестирование гибридного алгоритма классификации доверенностей.
Тестирование проводится без внешних зависимостей (LLM, баз данных).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

# Импортируем нужные модули
from app.customer_care_agent_pipeline.graph_ocr_hybrid import classify_document_hybrid
from app.customer_care_agent_pipeline.states import AgentState
from config.config import settings
import uuid
import json

# Настройка параметров для тестирования
settings["CONFIDENCE_KEYWORD_WEIGHT"] = 0.30
settings["CONFIDENCE_LLM_WEIGHT"] = 0.50
settings["CONFIDENCE_DOC_WEIGHT"] = 0.20
settings["CLASSIFICATION_THRESHOLD"] = 0.50

# Тестовые кейсы
test_cases = [
    {
        "name": "Test 1: False Positive - Запрос без документов",
        "description": "ПЗ-1062938: запрос без документа НЕ должен классифицироваться как 'по доверенности'",
        "input": {
            "question": "Добрый день. Обратился опекун не дееспособного клиента банка. У него есть кредитная карта, которую опекун хочет закрыть. Может ли он закрыть по предоставленных документов.",
            "documents": [],
            "pages": [],
            "classification_category": "общеправовой"
        },
        "expected": {
            "classification_category": "общеправовой",
            "ocr_route": "graph_common"
        },
        "critical": True
    },
    {
        "name": "Test 2: Consensus vs POA - Документ 'согласие'",
        "description": "ПЗ-1057003: документ 'согласие' должен отличаться от доверенности",
        "input": {
            "question": "Добрый день. Просьба предоставить правовое заключение по ситуации: к нам обращается доверенное лицо для открытия Номинальных счетов на имя детей. Из документов предоставляет соглашение, где указана фраза \"дают согласие на открытие счетов на имя моих детей в ПАО Сбербанк\".",
            "documents": ["{doc_id}"],
            "pages": ["даю согласие на открытие счетов на имя моих детей В ПАО Сбербанк"],
            "classification_category": "по доверенности"
        },
        "expected": {
            "classification_category": "общеправовой",
            "ocr_route": "graph_common"
        },
        "critical": True
    },
    {
        "name": "Test 3: Normal POA - Обычная доверенность",
        "description": "Обычная доверенность должна корректно классифицироваться",
        "input": {
            "question": "Можно ли предоставить выписку по доверенности?",
            "documents": ["{doc_id}"],
            "pages": [
                "доверенность",
                "уполномочиваю представителя...",
                "получать выписки по счетам",
            ],
            "classification_category": "по доверенности"
        },
        "expected": {
            "classification_category": "по доверенности",
            "ocr_route": "graph_poa"
        },
        "critical": True
    },
    {
        "name": "Test 4: General POA - Генеральная доверенность",
        "description": "Генеральная доверенность должна быть распознана как POA",
        "input": {
            "question": "Проверка доверенности на возможность получения наследства",
            "documents": ["{doc_id}"],
            "pages": [
                "управлять и распоряжаться всем имуществом доверителя, в чем бы оно ни заключалось и где бы ни находилось",
                "получать наследство",
            ],
            "classification_category": "по доверенности"
        },
        "expected": {
            "classification_category": "по доверенности",
            "ocr_route": "graph_poa"
        },
        "critical": False
    },
    {
        "name": "Test 5: Mixed Query - Смешанный запрос",
        "description": "Запрос с признаками и доверенности, и общего вопроса",
        "input": {
            "question": "Можно ли предоставить выписку по доверенности? Также интересует порядок оспаривания решений банка.",
            "documents": ["{doc_id}"],
            "pages": [
                "доверенность",
                "получать выписки по счетам",
            ],
            "classification_category": "смешанный"
        },
        "expected": {
            "classification_category": "по доверенности",
            "ocr_route": "graph_mixed"
        },
        "critical": False
    },
    {
        "name": "Test 6: Edge Case - Empty Question",
        "description": "Пустой вопрос не должен вызывать ошибок",
        "input": {
            "question": "",
            "documents": [],
            "pages": [],
            "classification_category": "общеправовой"
        },
        "expected": {
            "classification_category": "общеправовой",
            "ocr_route": "graph_common"
        },
        "critical": True
    },
    {
        "name": "Test 7: Edge Case - None Values",
        "description": "None значения не должны вызывать ошибок",
        "input": {
            "question": None,
            "documents": None,
            "pages": None,
            "classification_category": None
        },
        "expected": {
            "classification_category": "общеправовой",
            "ocr_route": "graph_common"
        },
        "critical": True
    },
    {
        "name": "Test 8: Edge Case - Documents without POA",
        "description": "Документы есть, но не доверенность",
        "input": {
            "question": "Проверьте приложенный договор",
            "documents": ["{doc_id}"],
            "pages": ["договор поставки", "сфера услуг"],
            "classification_category": "общеправовой"
        },
        "expected": {
            "classification_category": "общеправовой",
            "ocr_route": "graph_common"
        },
        "critical": True
    },
]

def create_test_state(test_input):
    """Создает state для теста."""
    return {
        "question": test_input.get("question", ""),
        "documents": test_input.get("documents", []),
        "pages": test_input.get("pages", []),
        "task_id": uuid.uuid4(),
        "chat_id": uuid.uuid4(),
        "message_id": uuid.uuid4(),
        "classification_category": test_input.get("classification_category", "общеправовой"),
    }

def run_single_test(test_case, test_num):
    """Запускает один тест и возвращает результат."""
    print(f"\n{'=' * 80}")
    print(f"Test {test_num}: {test_case['name']}")
    print(f"{'=' * 80}")
    print(f"Description: {test_case['description']}")
    print(f"Critical: {'⚠️  YES' if test_case['critical'] else 'NO'}")
    
    # Подготовка входных данных
    try:
        state = create_test_state(test_case["input"])
        print(f"\nInput state:")
        print(f"  Question: {str(state['question'])[:60]}...")
        print(f"  Documents: {len(state['documents']) if state['documents'] else 0}")
        print(f"  Pages: {len(state['pages']) if state['pages'] else 0}")
        
        # Запуск классификации
        print(f"\nRunning classification...")
        result = classify_document_hybrid(state)
        
        print(f"\nResult:")
        print(f"  Category: {result.get('classification_category')}")
        print(f"  Route: {result.get('ocr_route')}")
        print(f"  Pages classified: {len(result.get('pages_classes', []))}")
        if result.get('attention_note'):
            print(f"  Attention note: {result['attention_note'][:100]}...")
        
        # Проверка результатов
        category_match = result.get("classification_category") == test_case["expected"]["classification_category"]
        route_match = result.get("ocr_route") == test_case["expected"]["ocr_route"]
        
        success = category_match and route_match
        
        print(f"\nValidation:")
        print(f"  Category match: {'✅' if category_match else '❌'}")
        print(f"  Route match: {'✅' if route_match else '❌'}")
        
        if success:
            print(f"\n✅ TEST PASSED")
            return True, None
        else:
            print(f"\n❌ TEST FAILED")
            errors = []
            if not category_match:
                errors.append(f"Expected category '{test_case['expected']['classification_category']}', got '{result.get('classification_category')}'")
            if not route_match:
                errors.append(f"Expected route '{test_case['expected']['ocr_route']}', got '{result.get('ocr_route')}'")
            return False, errors
            
    except Exception as e:
        print(f"\n❌ TEST FAILED WITH EXCEPTION")
        print(f"Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False, [f"Exception: {type(e).__name__}: {e}"]

def analyze_code_quality():
    """Анализ качества кода."""
    print(f"\n{'=' * 80}")
    print("CODE QUALITY ANALYSIS")
    print(f"{'=' * 80}")
    
    issues = []
    
    # Проверка 1: Импорты
    try:
        import inspect
        source = inspect.getsource(classify_document_hybrid)
        
        # Проверка на наличие импорта AgentState
        if "from" in source and "AgentState" in source:
            if "AgentState" not in source[:source.find("def classify_document_hybrid")]:
                issues.append("⚠️  AgentState импортируется неявно, лучше добавить явный импорт")
        
        # Проверка на обработку None
        if "state.get(" not in source:
            issues.append("❌ Нет безопасного доступа к параметрам state через .get()")
            
        # Проверка на обработку исключений
        if "try:" not in source or "except" not in source:
            issues.append("❌ Нет обработки исключений")
        
    except Exception as e:
        issues.append(f"❌ Ошибка анализа кода: {e}")
    
    # Проверка 2: Конфигурация
    config_params = ["CONFIDENCE_KEYWORD_WEIGHT", "CONFIDENCE_LLM_WEIGHT", 
                     "CONFIDENCE_DOC_WEIGHT", "CLASSIFICATION_THRESHOLD"]
    
    for param in config_params:
        value = settings.get(param, None)
        if value is None:
            issues.append(f"⚠️  Параметр {param} не задан в settings")
        elif not isinstance(value, (int, float)):
            issues.append(f"⚠️  Параметр {param} имеет неверный тип: {type(value)}")
    
    if issues:
        print("\nОбнаружены проблемы:")
        for issue in issues:
            print(f"  {issue}")
    else:
        print("\n✅ Критических проблем не обнаружено")
    
    return len(issues) == 0

def main():
    """Основная функция тестирования."""
    print("=" * 80)
    print("COMPREHENSIVE TESTING OF HYBRID CLASSIFICATION ALGORITHM")
    print("=" * 80)
    
    # Анализ качества кода
    code_quality_ok = analyze_code_quality()
    
    # Запуск тестов
    print(f"\n{'=' * 80}")
    print(f"RUNNING {len(test_cases)} TEST CASES")
    print(f"{'=' * 80}")
    
    results = []
    passed = 0
    failed = 0
    critical_failed = 0
    
    for i, test_case in enumerate(test_cases, 1):
        success, errors = run_single_test(test_case, i)
        
        result = {
            "test_num": i,
            "name": test_case["name"],
            "success": success,
            "critical": test_case["critical"],
            "errors": errors
        }
        
        results.append(result)
        
        if success:
            passed += 1
        else:
            failed += 1
            if test_case["critical"]:
                critical_failed += 1
    
    # Итоговая статистика
    print(f"\n{'=' * 80}")
    print("TEST SUMMARY")
    print(f"{'=' * 80}")
    print(f"Total tests: {len(test_cases)}")
    print(f"Passed: {passed} ({passed/len(test_cases)*100:.1f}%)")
    print(f"Failed: {failed} ({failed/len(test_cases)*100:.1f}%)")
    print(f"Critical failed: {critical_failed}")
    print(f"Code quality: {'✅ OK' if code_quality_ok else '❌ ISSUES'}")
    
    # Детальный анализ по категориям
    print(f"\n{'=' * 80}")
    print("DETAILED ANALYSIS")
    print(f"{'=' * 80}")
    
    categories = {
        "False Positive Reduction": [],
        "Consensus vs POA": [],
        "Normal POA": [],
        "General POA": [],
        "Edge Cases": []
    }
    
    for result in results:
        if "False Positive" in result["name"]:
            categories["False Positive Reduction"].append(result)
        elif "Consensus" in result["name"]:
            categories["Consensus vs POA"].append(result)
        elif "Normal POA" in result["name"]:
            categories["Normal POA"].append(result)
        elif "General POA" in result["name"]:
            categories["General POA"].append(result)
        elif "Edge Case" in result["name"]:
            categories["Edge Cases"].append(result)
    
    for category, cat_results in categories.items():
        if cat_results:
            cat_passed = sum(1 for r in cat_results if r["success"])
            cat_total = len(cat_results)
            print(f"\n{category}: {cat_passed}/{cat_total} ({cat_passed/cat_total*100:.0f}%)")
    
    # Рекомендации
    print(f"\n{'=' * 80}")
    print("RECOMMENDATIONS")
    print(f"{'=' * 80}")
    
    if critical_failed > 0:
        print("❌ КРИТИЧЕСКИЕ ПРОБЛЕМЫ:")
        print("   - Необходимо исправить критические тесты перед продакшеном")
        print("   - Алгоритм может работать некорректно в важных сценариях")
    elif failed > 0:
        print("⚠️  РЕКОМЕНДАЦИИ:")
        print("   - Улучшить обработку граничных случаев")
        print("   - Добавить дополнительные тесты для проблемных сценариев")
    else:
        print("✅ РЕКОМЕНДАЦИИ:")
        print("   - Алгоритм готов к продакшену")
        print("   - Рекомендуется мониторинг в течение первой недели")
        print("   - Подготовить план отката на случай проблем")
    
    if not code_quality_ok:
        print("\n⚠️  Требуется улучшение качества кода:")
        print("   - Добавить явные импорты")
        print("   - Улучшить обработку ошибок")
        print("   - Добавить валидацию входных параметров")
    
    # Сохранение результатов в JSON
    output_file = "test_results_comprehensive.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": str(Path(__file__).stat().st_mtime),
            "total_tests": len(test_cases),
            "passed": passed,
            "failed": failed,
            "critical_failed": critical_failed,
            "code_quality_ok": code_quality_ok,
            "results": results
        }, f, ensure_ascii=False, indent=2)
    
    print(f"\n📊 Результаты сохранены в: {output_file}")
    
    # Финальный вердикт
    print(f"\n{'=' * 80}")
    if critical_failed == 0 and code_quality_ok and failed <= 1:
        print("✅ FINAL VERDICT: READY FOR PRODUCTION")
    elif critical_failed == 0:
        print("⚠️  FINAL VERDICT: READY WITH MINOR ISSUES")
    else:
        print("❌ FINAL VERDICT: NOT READY - CRITICAL ISSUES FOUND")
    print(f"{'=' * 80}")
    
    return critical_failed == 0 and code_quality_ok

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)