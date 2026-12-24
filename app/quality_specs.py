"""Run named product requirements offline. Each row points to an actual executable scenario."""
import argparse
from html import escape
from pathlib import Path
import unittest

from studio.reports import document
from test_activities import ActivitiesTest
from test_quality import QualitySpec
from test_review import ReviewTest
from test_studio import DirectorTest


SPECS = [
    ("Практика", "Условие не копирует пример дословно. Проверка замечает сразу две независимые ошибки.",
     QualitySpec.test_reused_example_and_frozen_metric_block_release),
    ("Практика", "После округления типичная ошибка отличается от верного ответа.",
     ActivitiesTest.test_reject_unsafe_expressions_and_misleading_keys),
    ("Эксперимент", "Одинаково выглядящие исходы получают одну кнопку и один ключ ответа.",
     QualitySpec.test_equivalent_labels_have_one_button_and_one_correct_answer),
    ("Эксперимент", "После правки формулы программа заново вычисляет все результаты.",
     ActivitiesTest.test_editor_must_resolve_numeric_failures_and_recheck),
    ("Тест", "Два варианта ответа нельзя различать только по лишнему пробелу.",
     QualitySpec.test_quiz_cannot_offer_visually_duplicate_answers),
    ("Анимация", "Сцена опирается на текст урока, помещается в кадр и показывает изменение.",
     DirectorTest.test_graphics_must_refer_to_content_fit_and_change),
    ("Редактор", "Одну ошибку можно исправить по фрагменту. Затем весь урок проходит проверку.",
     QualitySpec.test_numeric_task_repair_reads_only_its_dependencies_and_then_everything),
    ("Редактор", "Правка одного блока не может изменить другой.",
     QualitySpec.test_repair_cannot_edit_other_fields_and_cannot_release_an_unchecked_lesson),
    ("Редактор", "При ошибках в разных блоках редактор получает их вместе.",
     QualitySpec.test_multiple_independent_errors_are_not_silently_excluded),
    ("Редактор", "Исправляя расчёт, модель видит связанный раздел. Затем проверяет весь урок.",
     QualitySpec.test_formula_repair_includes_linked_section_and_final_gate),
    ("Эксперимент", "Если новая формула перестала зависеть от параметра, выпуск блокируется.",
     QualitySpec.test_targeted_experiment_cannot_bypass_recalculation),
    ("Сохранение", "На последнем проходе нельзя принять новые правки без следующей проверки.",
     QualitySpec.test_last_turn_cannot_save_new_edits_without_verification),
    ("Сохранение", "Одобрение модели не отменяет арифметическую ошибку.",
     ReviewTest.test_approval_cannot_override_arithmetic_or_publish_partial_data),
    ("Сохранение", "После отказа виден отчёт, а сама глава не попадает в библиотеку.",
     QualitySpec.test_no_publication_after_scope_fix_if_final_reviewer_rejects),
    ("Сохранение", "При сбое записи в библиотеке нет незаконченного урока.",
     ReviewTest.test_write_failure_does_not_publish_partial_folder),
    ("Отчёты", "В ответе Codex счётчик токенов читается отдельно от содержимого урока.",
     QualitySpec.test_codex_usage_and_structured_answer_are_read_separately),
    ("Отчёты", "Расход одного запуска не попадает в следующий.",
     QualitySpec.test_clean_review_and_repeated_usage_do_not_leak_between_builds),
    ("Отчёты", "Если провайдер не прислал счётчик, полный расход остаётся неизвестным.",
     QualitySpec.test_missing_telemetry_does_not_turn_into_zero),
    ("Отчёты", "Сбой модели виден в истории, ключ доступа в отчёт не попадает.",
     QualitySpec.test_timed_out_model_is_visible_in_failure_history_without_credentials),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path)
    args = parser.parse_args()
    passed = 0
    rows = []
    for group, rule, test in SPECS:
        name = f"{test.__module__}.{test.__qualname__}"
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromName(name).run(result)
        ok = result.wasSuccessful() and not result.skipped and result.testsRun == 1
        passed += int(ok)
        status = "Пройдено" if ok else "Не пройдено"
        print(f"{status} · {group} · {rule}")
        for _, reason in result.failures + result.errors + result.skipped:
            print(reason)
        color = "ok" if ok else "error"
        rows.append(f'<details><summary><span class="{color}">{status}</span> · {group} · {rule}</summary>'
                    f'<code>{escape(name)}</code></details>')
    title = f"Проверки продукта · {passed} из {len(SPECS)}"
    print(title)
    if args.html:
        body = (f"<h1>{title}</h1><p>Сценарии выполняются на тестовых данных без запросов к моделям. "
                "Они проверяют поведение программы. Предметную точность конкретного урока нужно оценить отдельно.</p>")
        args.html.write_text(document(title, body + "".join(rows)), encoding="utf-8")
    return int(passed != len(SPECS))


if __name__ == "__main__":
    raise SystemExit(main())
