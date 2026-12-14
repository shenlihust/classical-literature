import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pep_textbook_scope import is_standalone  # noqa: E402


def test_standalone_excerpt_and_complete_daily_poem_are_kept():
    assert is_standalone("pep-primary-6b-2019", "SCH-caiwei", "古诗词诵读·第1首", "111")
    assert is_standalone("pep-primary-5b-2019", "SCH-poem", "第一单元·日积月累", "16")


def test_quoted_poems_and_sayings_are_excluded():
    assert not is_standalone("pep-junior-9b-2018", "REF-shiyun", "第四单元·第15课·无言之美", "83")
    assert not is_standalone("pep-primary-6b-2019", "SCH-poem", "第四单元·第10课·课后习题", "59")
    assert not is_standalone("pep-primary-5b-2019", "SCH-saying", "第八单元·日积月累", "118")


def test_main_lesson_is_kept_even_if_its_source_work_is_an_excerpt():
    assert is_standalone("pep-junior-9b-2018", "SCH-work", "第三单元·第9课", "48–49")


def test_eighth_grade_exercise_poem_is_not_a_standalone_lesson():
    assert not is_standalone("pep-junior-8b-2024", "SCH-poem", "第六单元·第21课·思考探究积累", "136")
    assert is_standalone("pep-junior-8b-2024", "SCH-poem", "课外古诗词诵读", "156")
